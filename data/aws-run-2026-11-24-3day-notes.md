# AWS run — Nov 24 → Nov 27, 2026 (3-day daily-cycle dataset)

**Box:** `i-0899cc7b06c34f33a` (t3.micro, ap-south-1, SG `oracle-sg` :8090 only), torn down after capture.
**Dataset:** `aws-run-2026-11-24-3day.csv` — 15,198 rows = 5,066/replica × 3 (`i-01..i-03-app`), 1 row/min, span `2026-11-24T01:46Z → 2026-11-27T14:13Z`, deduped on `(timestamp, instance_id)`.

**Load: generated ON the box** (first run of the self-contained mode — laptop not involved). systemd unit `oracle-load` ran locust against `127.0.0.1:8090` with `PATTERN=cycle CYCLE_S=86400 BASE_USERS=1 PEAK_USERS=3 RUN_S=259200`; self-stopped ~`2026-11-27T01:57Z`.

Shape note (important for M2): with 1→3 users locust's integer rounding quantizes the sine into a **two-level day/night step**, not a smooth wave — hours ~02–13 UTC sit at ~115 rpm cluster (2 users), hours ~14–01 at ~57 rpm (1 user). Three full 24 h cycles are present, so daily seasonality detection works; for graded amplitude use `BASE_USERS=2 PEAK_USERS=6` next time.

**Tail:** rows from 01:57Z to 14:13Z on Nov 27 are the idle post-stop tail (`requests_per_min = 0`) — kept, filter if your model wants only loaded hours.

`workload_pattern` column is static `steady` (container env); phases come from timestamps.

**Infra lessons (also in `infra/aws-up.sh` commits):**
- AL2023 default python3.9 can't install locust (gevent wheel missing, source build needs gcc) — use `python3.11` (commit `5e974f1`).
- 1 GB swapfile added: stack holds ~75–79% of 2 GB; this plus gentle load kept credits fully banked (288 at end) and avoided the sustained-load replica death seen on Nov 7.
- CPU stayed ~4–5% average; zero failures observed server-side (latency stable ~20–40 ms mean).

**Related:** earlier Nov 7 partial run lives in `data/aws-run-2026-11-05*.csv` + S3 `metrics/` (Nov 7 segments 09:07–11:38Z and 14:01–23:32Z; the box died when AWS froze the account for an identity review).
