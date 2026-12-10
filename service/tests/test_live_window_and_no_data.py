"""Follow-ups to the sliding window: replay data stays out of a live window, empty windows say "no data yet",
and every stored forecast can be scored once its actuals arrive."""
from datetime import UTC, datetime, timedelta

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from forecasting.forecast import NoDataError, forecast
from service.oracle_service import api, config, core, engine, pipeline
from service.oracle_service.config import REPO
from service.oracle_service.lambda_handlers import pipeline_handler
from service.oracle_service.sources import NoMetricsError, S3Source
from service.oracle_service.store import LocalStore, iso

HDR = (REPO / "contracts/C1-metrics.sample.csv").read_text().splitlines()[0]
NOW = datetime.now(UTC).replace(second=0, microsecond=0)


def line(t, inst="i-1", rpm=100):
    return f"{iso(t)},{inst},t3.micro,{rpm},40,80,30,50,800,6000,3.1,steady"


def key(t, inst="i-1"):
    return f"metrics/{inst}/metrics-{t.strftime('%Y%m%dT%H%M%S')}Z.csv"


def bucket(files):
    s3 = boto3.client("s3", region_name="ap-south-1")
    s3.create_bucket(Bucket="oracle-m", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    for k, times in files:
        s3.put_object(Bucket="oracle-m", Key=k, Body="\n".join([HDR, *[line(t) for t in times]]))
    return s3


# --- B1: replay (recorded) rows never enter a live window ---

@mock_aws
def test_live_window_drops_recorded_runs_kept_in_the_bucket():
    recorded = NOW - timedelta(days=20)
    s3 = bucket([(key(recorded), [recorded - timedelta(minutes=m) for m in range(5)]),
                 (key(NOW), [NOW - timedelta(minutes=m) for m in range(5)])])
    live = S3Source("oracle-m", "ap-south-1", client=s3, window_hours=72, live=True).get_rows(10_000)
    assert {r["timestamp"] for r in live} == {iso(NOW - timedelta(minutes=m)) for m in range(5)}


@mock_aws
def test_live_cumulative_file_cannot_carry_old_rows_into_the_window():
    old = NOW - timedelta(days=20)  # a fresh upload that still holds rows from a recorded run
    s3 = bucket([(key(NOW), [old, old + timedelta(minutes=1), NOW - timedelta(minutes=1), NOW])])
    rows = S3Source("oracle-m", "ap-south-1", client=s3, window_hours=72, live=True).get_rows(10_000)
    assert [r["timestamp"] for r in rows] == [iso(NOW - timedelta(minutes=1)), iso(NOW)]


@mock_aws
def test_live_with_only_recorded_data_has_no_data_yet_but_replay_uses_it():
    old = NOW - timedelta(days=20)
    s3 = bucket([(key(old), [old - timedelta(minutes=m) for m in range(5)])])
    with pytest.raises(NoMetricsError, match="no data yet"):
        S3Source("oracle-m", "ap-south-1", client=s3, window_hours=72, live=True).get_rows(10_000)
    assert len(S3Source("oracle-m", "ap-south-1", client=s3, window_hours=72, live=False).get_rows(10_000)) == 5


def test_source_is_live_unless_replay(monkeypatch):
    from service.oracle_service.sources import get_source
    monkeypatch.setenv("ORACLE_SOURCE", "s3")
    monkeypatch.setenv("METRICS_BUCKET", "b")
    monkeypatch.delenv("REPLAY_MODE", raising=False)
    assert get_source(config.load()).live is True
    monkeypatch.setenv("REPLAY_MODE", "1")
    assert get_source(config.load()).live is False


# --- B2: an empty or idle window says "no data yet" instead of crashing ---

def rows_c1(rpm, minutes=10):
    return [{"timestamp": iso(NOW - timedelta(minutes=m)), "instance_id": "i-1", "instance_type": "t3.micro",
             "workload_pattern": "steady", "requests_per_min": rpm, "avg_latency_ms": 1, "p95_latency_ms": 1,
             "cpu_pct": 5, "mem_pct": 50, "net_in_kb": 1, "net_out_kb": 1, "disk_used_gb": 3} for m in range(minutes)]


def test_forecast_no_data_yet():
    with pytest.raises(NoDataError, match="no data yet"):
        forecast([])
    with pytest.raises(NoDataError, match="idle"):
        forecast(rows_c1(0))
    assert issubclass(NoDataError, ValueError)  # callers that caught ValueError keep working
    assert forecast(rows_c1(5))["model"] == "naive"


def test_engine_turns_idle_window_into_no_metrics():
    with pytest.raises(NoMetricsError, match="no data yet"):
        engine.run_forecast(rows_c1(0))


@pytest.fixture
def idle_local(monkeypatch, tmp_path):
    metrics = tmp_path / "metrics"
    metrics.mkdir()
    (metrics / "idle.csv").write_text("\n".join([HDR, *[line(NOW - timedelta(minutes=m), rpm=0) for m in range(30)]]))
    monkeypatch.setenv("ORACLE_SOURCE", "local")
    monkeypatch.setenv("LOCAL_METRICS_DIR", str(metrics))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "store"))
    return tmp_path


def test_pipeline_on_idle_window_reports_no_data_and_stores_nothing(idle_local):
    r = pipeline_handler({}, None)
    assert r["ok"] is False and r["event"] == "pipeline_no_data" and r["error"].startswith("no data yet")
    assert LocalStore(idle_local / "store").latest("forecast") is None


def test_api_says_no_data_yet_not_500(idle_local, monkeypatch):
    c = TestClient(api.app)
    r = c.post("/plan", json={"expected_rpm": 500})  # nothing stored -> recomputes from the idle window
    assert r.status_code == 503 and r.json()["detail"].startswith("no data yet")
    monkeypatch.setenv("LOCAL_METRICS_DIR", str(idle_local / "nothing-here"))
    r = c.get("/metrics/recent")
    assert r.status_code == 503 and r.json()["detail"].startswith("no data yet")
    assert c.get("/forecast-accuracy").status_code == 200  # scoring with no actuals: rows stay null, not an error


def test_dashboard_shows_no_data_notice_not_an_error(monkeypatch):
    import service.dashboard.app  # noqa: F401 - puts service/dashboard on sys.path, as app.py does at run time
    import client  # the module app.py imports
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    monkeypatch.delenv("ORACLE_API_URL", raising=False)
    monkeypatch.setattr(client, "RECORDED", [])

    def no_data(self):
        raise client.ApiError("offline mode failed: no data yet: every minute in the window is idle (0 requests)")
    monkeypatch.setattr(client.Client, "forecast", no_data)
    st.cache_data.clear()
    at = AppTest.from_file("service/dashboard/app.py", default_timeout=60).run()
    st.cache_data.clear()
    assert not at.exception and not at.error
    assert any("No data yet" in i.value for i in at.info)


# --- B3: score as you go ---

def test_every_pipeline_run_stores_a_forecast_that_accuracy_then_lists(monkeypatch, tmp_path):
    monkeypatch.setenv("ORACLE_SOURCE", "sample")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    done = pipeline.run_once()
    stored = LocalStore(tmp_path).latest("forecast")
    assert stored["generated_at"] == done["generated_at"]
    assert [r["generated_at"] for r in core.forecast_accuracy(1)["rows"]] == [done["generated_at"]]


@mock_aws
def test_accuracy_reads_actuals_beyond_the_forecast_window(monkeypatch, tmp_path):
    """A forecast 4 days old is scored from a file outside the 72 h S3 window used for forecasting."""
    made = NOW - timedelta(days=4)
    actual_at = made + timedelta(hours=1)
    s3 = bucket([(key(actual_at), [actual_at]), (key(NOW), [NOW - timedelta(minutes=1), NOW])])
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("REPLAY_MODE", raising=False)
    monkeypatch.setattr(core, "get_source", lambda cfg: S3Source("oracle-m", "ap-south-1", client=s3, window_hours=72, live=True))
    LocalStore(tmp_path).put("forecast", {"generated_at": iso(made), "model": "arima", "step_minutes": 15, "series": [
        {"timestamp": iso(made + timedelta(minutes=15 * i)), "requests_per_min": 110} for i in range(1, 97)]})
    row = core.forecast_accuracy(7)["rows"][0]
    assert row["error_pct_1h"] == 10.0 and row["error_pct_24h"] is None  # no actual at +24 h


def test_pipeline_still_stores_a_valid_result_when_every_arima_fit_crashes(monkeypatch, tmp_path):
    import numpy as np

    import forecasting.forecast as f
    from service.oracle_service.schemas import validate

    def crash(*a, **k):
        raise np.linalg.LinAlgError("LU decomposition error.")
    monkeypatch.setattr(f, "_fit_predict", crash)
    metrics = tmp_path / "metrics"
    metrics.mkdir()
    rows = [line(NOW - timedelta(minutes=m), inst, 100 + (m % 60)) for m in range(8 * 60) for inst in ("i-1", "i-2")]
    (metrics / "a.csv").write_text("\n".join([HDR, *rows]))
    monkeypatch.setenv("ORACLE_SOURCE", "local")
    monkeypatch.setenv("LOCAL_METRICS_DIR", str(metrics))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "store"))
    r = pipeline_handler({}, None)
    assert r["ok"] is True
    c2 = LocalStore(tmp_path / "store").latest("forecast")
    assert c2["model"] == "naive" and validate("forecast", c2) and LocalStore(tmp_path / "store").latest("plan")
