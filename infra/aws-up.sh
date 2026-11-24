#!/usr/bin/env bash
# Bring up the real-AWS experiment: one t3.micro in ap-south-1 running the
# docker stack (3 app replicas behind nginx on :8090, C1 collector inside),
# uploading metrics.csv to S3 via the instance profile. Tagged project=oracle.
# Everything aws-up.sh creates is torn down by aws-down.sh.
#
# The load generator runs ON the box (systemd + locust against 127.0.0.1:8090),
# so the laptop can be off for the whole run. Tune with RUN_HOURS (self-stop),
# BASE_USERS/PEAK_USERS for the 24 h sine shape.
set -euo pipefail

REGION=${REGION:-ap-south-1}
BUCKET=${BUCKET:-cloud-oracle-metrics-149236595048}
KEYPAIR=${KEYPAIR:-oracle-key}
SG_NAME=oracle-sg
ROLE=oracle-ec2-role
PROFILE=oracle-ec2
RUN_HOURS=${RUN_HOURS:-72}
BASE_USERS=${BASE_USERS:-1}
PEAK_USERS=${PEAK_USERS:-3}
RUN_S=$((RUN_HOURS * 3600))
REPO=https://github.com/mddragon18/cloud-oracle.git

command -v aws >/dev/null || { echo "need aws cli"; exit 1; }

# --- EC2 key pair (kept by down.sh; free) -----------------------------------
if [ ! -f "$HOME/.ssh/$KEYPAIR.pem" ]; then
    mkdir -p "$HOME/.ssh"
    aws ec2 create-key-pair --key-name "$KEYPAIR" --region "$REGION" \
        --query 'KeyMaterial' --output text > "$HOME/.ssh/$KEYPAIR.pem"
    chmod 600 "$HOME/.ssh/$KEYPAIR.pem"
    echo "created key pair $KEYPAIR -> ~/.ssh/$KEYPAIR.pem"
fi

# --- instance profile: S3 write to the metrics bucket ------------------------
if ! aws iam get-instance-profile --instance-profile-name "$PROFILE" \
        --query 'InstanceProfile' >/dev/null 2>&1; then
    aws iam create-role --role-name "$ROLE" \
        --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ec2.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
    aws iam put-role-policy --role-name "$ROLE" --policy-name s3-metrics \
        --policy-document "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":[\"s3:PutObject\",\"s3:GetObject\"],\"Resource\":[\"arn:aws:s3:::$BUCKET\",\"arn:aws:s3:::$BUCKET/*\"]}]}"
    aws iam create-instance-profile --instance-profile-name "$PROFILE"
    aws iam add-role-to-instance-profile --instance-profile-name "$PROFILE" --role-name "$ROLE"
    echo "created instance profile $PROFILE (s3 rw on $BUCKET); sleeping 10s for propagation"
    sleep 10
fi

# --- security group: only :8090 for the load generator ----------------------
if ! aws ec2 describe-security-groups --filters Name=group-name,Values="$SG_NAME" \
        --query 'SecurityGroups[0].GroupId' --output text | grep -q '^sg-'; then
    VPC=$(aws ec2 describe-vpcs --query 'Vpcs[0].VpcId' --output text)
    aws ec2 create-security-group --group-name "$SG_NAME" \
        --description "cloud-oracle experiment" --vpc-id "$VPC"
    aws ec2 authorize-security-group-ingress --group-name "$SG_NAME" \
        --protocol tcp --port 8090 --cidr 0.0.0.0/0
fi
SG_ID=$(aws ec2 describe-security-groups --filters Name=group-name,Values="$SG_NAME" \
        --query 'SecurityGroups[0].GroupId' --output text)
aws ec2 create-tags --resources "$SG_ID" --tags Key=project,Value=oracle 2>/dev/null || true

# --- user data: docker + repo + containers with S3 upload enabled -----------
# Plain docker run instead of compose: AL2023 ships neither compose v1 nor a
# compose plugin for docker v2, so the AWS box does the same topology by hand.
USER_DATA=$(cat <<EOF
#!/bin/bash
exec > >(tee -a /var/log/user-data.log) 2>&1
set -ex
dnf install -y docker git -q
systemctl enable --now docker
git clone --quiet "$REPO" /opt/cloud-oracle
cd /opt/cloud-oracle/workload
docker network create oracle || true
docker build -q -t oracle-app .
for n in 1 2 3; do
    docker volume create data\$n || true
    docker run -d --name app\$n --network oracle \\
        -e INSTANCE_ID=i-0\$n-app -e INSTANCE_TYPE=t3.micro \\
        -e WORKLOAD_PATTERN=steady -e S3_BUCKET=$BUCKET \\
        -v data\$n:/data oracle-app
done
docker run -d --name nginx --network oracle -p 8090:80 \\
    -v /opt/cloud-oracle/workload/nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro \\
    nginx:alpine
docker ps

# --- on-box load generator: 24 h sine from localhost, self-stops at RUN_S ---
# 1 GB swap: the 3-replica stack sits ~75% of 2 GB; headroom prevents OOM-kills
# (swap also makes sustained-load replica deaths like Nov 7's i-01 far rarer).
if ! swapon --noheadings 2>/dev/null | grep -q .; then
    fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
fi
# python3.11, not the AL2023 default 3.9: gevent has no py3.9 wheels and
# building it from source needs gcc/libev, which we don't install (Nov 24 run
# failed exactly that way).
dnf install -y python3.11 python3.11-pip -q
python3.11 -m venv /opt/loadenv
/opt/loadenv/bin/pip install -q locust
cat > /etc/systemd/system/oracle-load.service <<UNIT
[Unit]
Description=cloud-oracle on-box locust (24h sine)
After=docker.service

[Service]
# docker build finishes ~3-4 min after boot; wait before first requests
ExecStartPre=/bin/sleep 240
ExecStart=/opt/loadenv/bin/locust -f /opt/cloud-oracle/workload/locust/locustfile.py -H http://127.0.0.1:8090 --headless --csv=/opt/load/locust
Environment=PATTERN=cycle CYCLE_S=86400 RUN_S=$RUN_S BASE_USERS=$BASE_USERS PEAK_USERS=$PEAK_USERS
StandardOutput=append:/var/log/oracle-load.log
StandardError=inherit

[Install]
WantedBy=multi-user.target
UNIT
mkdir -p /opt/load
systemctl enable --now oracle-load
EOF
)

AMI=$(aws ssm get-parameter \
    --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --region "$REGION" --query 'Parameter.Value' --output text)

INSTANCE_ID=$(aws ec2 run-instances \
    --image-id "$AMI" --instance-type t3.micro --region "$REGION" \
    --key-name "$KEYPAIR" --security-group-ids "$SG_ID" \
    --iam-instance-profile Name="$PROFILE" \
    --user-data "$(base64 -w0 <<<"$USER_DATA")" \
    --count 1 \
    --tag-specifications 'ResourceType=instance,Tags=[{Key=project,Value=oracle}]' \
                       'ResourceType=volume,Tags=[{Key=project,Value=oracle}]' \
    --query 'Instances[0].InstanceId' --output text)
echo "launched $INSTANCE_ID (t3.micro, $REGION); waiting for it to be running"

aws ec2 wait instance-running --instance-ids "$INSTANCE_ID"
DNS=$(aws ec2 describe-instances --instance-ids "$INSTANCE_ID" \
      --query 'Reservations[0].Instances[0].PublicIpAddress' --output text)

echo "$INSTANCE_ID" > /tmp/oracle-instance-id
echo "$DNS"         > /tmp/oracle-instance-dns
echo
echo "docker build takes ~3-4 min after boot; stack ready around: $DNS:8090"
echo "load self-generates on the box (24 h sine, $BASE_USERS->$PEAK_USERS users),"
echo "self-stops after $RUN_HOURS h — laptop not needed. Watch with:"
echo "  aws s3 ls s3://$BUCKET/metrics/ --recursive   # collector uploads every 5 min"
echo "  aws cloudwatch get-metric-statistics --region $REGION --namespace AWS/EC2 \\"
echo "    --metric-name CPUCreditBalance --dimensions Name=InstanceId,Value=$INSTANCE_ID \\"
echo "    --start-time \$(date -u -d '-2 hours' +%Y-%m-%dT%H:%M:%SZ) --end-time \$(date -u +%Y-%m-%dT%H:%M:%SZ) \\"
echo "    --period 300 --statistics Average"
echo "teardown: infra/aws-down.sh"
