import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from forecasting.forecast import forecast, load_metrics

HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def check_c2(result):
    assert result["horizon_minutes"] == 1440
    assert result["step_minutes"] == 15
    assert len(result["series"]) == 96
    for key in ("timestamp", "requests_per_min", "cpu_pct", "mem_pct", "lower", "upper"):
        assert key in result["series"][-1], key
    assert {"mape_pct", "rmse"} <= set(result["accuracy"])
    assert result["cpu_threshold_pct"] == 70


def test_sample():
    """2-row contract sample: stdlib-only trend fallback, no accuracy (nothing held out)."""
    result = forecast(load_metrics(os.path.join(HERE, "contracts", "C1-metrics.sample.csv")))
    check_c2(result)
    assert result["model"] == "naive"
    assert result["accuracy"] == {"mape_pct": None, "rmse": None}
    assert result["series"][0]["timestamp"] == "2026-10-25T10:16:00Z"


def test_naive_does_not_run_away():
    """Regression: 20 noisy real-like minutes used to extrapolate to ~85k rpm over 24 h."""
    from forecasting.synthetic import generate
    rows = generate("steady", days=1).head(20).to_dict("records")
    rows[-1]["requests_per_min"] *= 1.5  # one noisy last minute
    result = forecast(rows)
    check_c2(result)
    assert result["model"] == "naive"
    observed_max = max(r["requests_per_min"] for r in rows)
    assert all(r["upper"] <= observed_max * 1.5 for r in result["series"]), result["series"][0]
    assert len({r["requests_per_min"] for r in result["series"]}) == 1  # flat
    assert result["exhaustion_at"] is None


def test_arima_cycle():
    from forecasting.synthetic import generate
    result = forecast(generate("cycle", days=4))  # DataFrame input
    check_c2(result)
    assert result["model"] == "arima"
    assert result["accuracy"]["mape_pct"] < 5, result["accuracy"]
    assert all(r["lower"] <= r["requests_per_min"] <= r["upper"] for r in result["series"])
    assert result["exhaustion_at"] is None  # cycle peaks ~800 rpm -> ~22% CPU


def test_growth_exhaustion():
    from forecasting.synthetic import generate
    # ends ~1000 rpm (~27% CPU at the measured 2.7%/100 rpm), +100 rpm/day -> crosses 28% next day
    result = forecast(generate("growth", days=7), cpu_threshold_pct=28)
    assert result["exhaustion_at"] is not None
    hit = next(r for r in result["series"] if r["timestamp"] == result["exhaustion_at"])
    assert hit["cpu_pct"] >= 28


def test_instances_are_summed():
    import pandas as pd
    from forecasting.synthetic import generate
    a = generate("steady", days=3, seed=1)
    b = generate("steady", days=3, seed=2).assign(instance_id="i-02")
    one, two = forecast(a), forecast(pd.concat([a, b]))
    ratio = two["series"][0]["requests_per_min"] / one["series"][0]["requests_per_min"]
    assert 1.8 < ratio < 2.2, ratio


def test_latest_stretch_with_lost_server():
    """Regression for the Nov-7 284% MAPE: an old run 2 days earlier must not count as history
    (the gap was interpolated into fake data), and a server that stops reporting is not a demand drop."""
    import pandas as pd
    from forecasting.synthetic import generate
    old = generate("steady", days=1, start="2026-11-05T00:00:00Z")
    servers = [generate("steady", days=1, start="2026-11-07T00:00:00Z", seed=s).head(10 * 60)
               .assign(instance_id=f"i-0{s}") for s in (1, 2, 3)]
    servers[0] = servers[0].head(6 * 60)  # i-01 stops reporting after 6 h; the others keep their share
    result = forecast(pd.concat([old, *servers]))
    check_c2(result)
    assert result["model"] == "arima-short", result["model"]  # 10 h stretch: no daily cycle, no 2-day ARIMA
    assert result["accuracy"]["holdout_minutes"] == 180
    assert result["accuracy"]["mape_pct"] < 10, result["accuracy"]
    level = result["series"][0]["requests_per_min"]
    assert 1350 < level < 1650, level  # 3 x ~500 rpm, not 2 x 500 after i-01 went quiet
    assert all(r["requests_per_min"] < 2000 for r in result["series"])  # no trend runaway

    # the other case (Nov 4): the one server left takes over everyone's traffic -> no scaling
    from forecasting.forecast import latest_stretch
    took_over = servers[1].head(6 * 60 + 60).copy()
    took_over.iloc[6 * 60:, took_over.columns.get_loc("requests_per_min")] *= 3
    pts = latest_stretch(pd.concat([servers[0], servers[2].head(6 * 60), took_over]).to_dict("records"))
    assert 1350 < pts[-1][1] < 1650, pts[-1][1]  # ~3 x 500, not 9 x 500


def test_sliding_window():
    """forecast() uses only the last `window` hours, and picks the model by what is left."""
    from forecasting.forecast import latest_stretch
    from forecasting.synthetic import generate
    week = generate("cycle", days=7)
    pts = latest_stretch(week.to_dict("records"), window_hours=72)
    assert (pts[-1][0] - pts[0][0]).total_seconds() / 3600 < 72 <= len(pts) / 60 + 0.1  # old rows trimmed

    r = forecast(week, window=72)
    assert r["model"] == "arima" and r["window_hours"] == 72 and r["accuracy"]["holdout_minutes"] == 1440
    w48 = forecast(week, window=48)  # 48 h can never reach the 2-day model: scored on the short 3 h span
    assert w48["model"] in ("arima-short", "arima-short+seasonal-naive") and w48["accuracy"]["holdout_minutes"] == 180
    assert forecast(week, window=7)["model"] == "arima-short"
    assert forecast(week, window=5)["model"] == "naive"

    # a gap inside the window: only the stretch after it counts (8 h -> arima-short, not 3-day arima)
    gappy = week[(week["timestamp"] < "2026-10-07T00:00:00Z") | (week["timestamp"] >= "2026-10-07T16:00:00Z")]
    assert forecast(gappy, window=72)["model"] == "arima-short"


def test_diverged_fit_falls_back():
    """Regression: an ARIMA fit on Azure (671-728 rpm) once forecast 1.1 million rpm."""
    import numpy as np
    import forecasting.forecast as f
    from forecasting.synthetic import generate
    real = f._fit_predict
    f._fit_predict = lambda y, steps, period, daily=True: (np.full(steps, 1.1e6), np.zeros(steps), np.zeros(steps))
    try:
        r = forecast(generate("steady", days=3))
        short = forecast(generate("steady", days=1).head(20 * 60))  # under 27 h: no day to look back on
    finally:
        f._fit_predict = real
    # the guard still rejects the diverged ARIMA; with a day to look back on, seasonal-naive takes over
    assert r["model"] == "seasonal-naive" and max(s["requests_per_min"] for s in r["series"]) < 1000, r["model"]
    assert short["model"] == "naive" and max(s["requests_per_min"] for s in short["series"]) < 1000, short["model"]


def test_backtest():
    """Walk-forward: each origin only sees the past; horizons beyond the data stay empty."""
    from forecasting.backtest import run, summarize
    from forecasting.synthetic import generate
    res = run(generate("steady", days=1).head(9 * 60), window=72, step_minutes=60, warmup_hours=6)
    assert list(res["origin"]) == ["2026-10-01T06:00:00Z", "2026-10-01T07:00:00Z", "2026-10-01T08:00:00Z"]
    assert list(res["model"]) == ["naive", "arima-short", "arima-short"]  # 06:00 sees 5 h 59 min
    assert res["mape_1h"].notna().all() and res["mape_1h"].max() < 10, res["mape_1h"]
    assert res["mape_6h"].isna().all() and res["baseline_1h"].isna().all()  # no future 6 h, no yesterday
    s = summarize(res, "t", 72, 60, 6)
    assert s["horizons"]["1h"]["n"] == 3 and s["horizons"]["24h"]["n"] == 0


def test_loaders():
    import pandas as pd
    from forecasting.loaders import azure_functions, wikipedia
    hourly = pd.Series([100.0, 200.0, 400.0],
                       index=pd.date_range("2026-10-01", periods=3, freq="h", tz="UTC"))
    w = wikipedia(hourly=hourly, peak_rpm=1000)
    assert len(w) == 180 and w["requests_per_min"].max() == 1000
    assert w["timestamp"].iloc[0] == "2026-10-01T00:00:00Z"

    with tempfile.TemporaryDirectory() as d:
        cols = ["HashOwner", "HashApp", "HashFunction", "Trigger"] + [str(m) for m in range(1, 1441)]
        for day in (1, 2):
            rows = [["o", "a", "f-http", "http"] + [day] * 1440,
                    ["o", "a", "f-timer", "timer"] + [999] * 1440]
            pd.DataFrame(rows, columns=cols).to_csv(
                os.path.join(d, f"invocations_per_function_md.anon.d0{day}.csv"), index=False)
        az = azure_functions(d, peak_rpm=1000)
    assert len(az) == 2880
    assert az["requests_per_min"].iloc[0] == 500 and az["requests_per_min"].iloc[-1] == 1000

    from forecasting.loaders import aws_run
    from forecasting.synthetic import generate
    sample = generate("steady", days=1).head(10)
    with tempfile.TemporaryDirectory() as d:  # collector re-uploads its growing csv: files overlap
        os.makedirs(os.path.join(d, "i-01"))
        sample.head(5).to_csv(os.path.join(d, "i-01", "metrics-1.csv"), index=False)
        sample.to_csv(os.path.join(d, "i-01", "metrics-2.csv"), index=False)
        run = aws_run(d)
    assert len(run) == 10 and run["timestamp"].is_monotonic_increasing


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"{name} OK")
    print("test_forecast OK")


def test_backtest_trim_until_and_idle_tail():
    import pandas as pd
    from forecasting.backtest import trim
    rows = []
    for m, rpm in enumerate([5, 0, 7, 0, 0, 0]):  # a zero minute mid-run, then an idle tail of 3
        for inst in ("i-1", "i-2"):
            rows.append({"timestamp": f"2026-11-27T01:{50 + m:02d}:00Z", "instance_id": inst, "requests_per_min": rpm})
    df = pd.DataFrame(rows)
    assert trim(df)["timestamp"].nunique() == 6
    assert trim(df, until="2026-11-27T01:52:00Z")["timestamp"].max() == "2026-11-27T01:52:00Z"  # inclusive
    idle = trim(df, drop_idle=True)
    assert idle["timestamp"].max() == "2026-11-27T01:52:00Z" and "2026-11-27T01:51:00Z" in set(idle["timestamp"])
    assert trim(df, until="2026-11-27T01:51:00Z", drop_idle=True)["timestamp"].max() == "2026-11-27T01:50:00Z"
    assert trim(df[df["requests_per_min"] == 0], drop_idle=True).empty  # all idle -> nothing to score


def test_backtest_cli_until_drops_rows(tmp_path, monkeypatch):
    import json

    import forecasting.backtest as bt
    src = os.path.join(os.path.dirname(__file__), "..", "..", "data", "aws-run-2026-11-24-3day.csv")
    monkeypatch.setattr(bt, "OUT_DIR", str(tmp_path))
    monkeypatch.setattr(bt, "write_index", lambda: None)
    monkeypatch.setattr(bt, "chart", lambda *a, **k: None)
    bt.main([src, "--name", "t", "--until", "2026-11-24T09:00:00Z", "--window", "24", "--step", "60", "--warmup", "6"])
    s = json.load(open(tmp_path / "t-w24.json"))
    assert s["last_origin"] <= "2026-11-24T09:00:00Z" and s["origins"] >= 1


def test_backtest_index_keeps_hand_written_notes(tmp_path, monkeypatch):
    import json

    import forecasting.backtest as bt
    out, index = tmp_path / "bt", tmp_path / "backtest.md"
    out.mkdir()
    monkeypatch.setattr(bt, "OUT_DIR", str(out))
    monkeypatch.setattr(bt, "INDEX", str(index))
    json.dump({"dataset": "d", "window_hours": 72, "origins": 1, "models": {"arima": 1}, "horizons": {"1h": {
        "n": 1, "mape_mean": 1.0, "mape_median": 1.0, "n_with_baseline": 1, "mape_mean_where_baseline": 1.0,
        "baseline_mean": 2.0}}}, open(out / "d-w72.json", "w"))
    bt.write_index()
    index.write_text(index.read_text() + "\n" + bt.NOTES_MARKER + "\n## Live run\nkeep me\n")
    bt.write_index()
    text = index.read_text()
    assert "| d | 72 h |" in text and text.count("keep me") == 1 and text.count(bt.NOTES_MARKER) == 1


def test_harmonics_sweep_restores_the_model_and_scores_arima_origins_only():
    import forecasting.forecast as f
    from forecasting.experiments.harmonics_sweep import sweep
    from forecasting.synthetic import generate
    real_fit, real_k = f._fit_predict, f.FOURIER_K
    out = sweep(generate("cycle", days=3).head(int(2.2 * 1440)), ks=(3, 6), step=120, warmup=48)
    assert f._fit_predict is real_fit and f.FOURIER_K == real_k  # read-only: nothing left changed
    assert f._seasonal_naive.__name__ == "_seasonal_naive"  # the candidate is switched back on
    assert set(out) == {"3", "6"} and out["3"]["origins"] >= 1 and out["3"]["fits"] >= 2
    assert out["3"]["1h"]["n"] >= 1 and out["3"]["seconds_per_fit"] > 0


def _step_load(days, day_rpm=117, night_rpm=58, start="2026-11-24T00:00:00Z"):
    """Three replicas on a repeating two-level day/night step, like the Nov 24-27 AWS run."""
    import pandas as pd
    t = pd.date_range(start, periods=int(days * 1440), freq="1min", tz="UTC")
    rows = []
    for ts in t:
        total = day_rpm if 2 <= ts.hour < 14 else night_rpm
        for i in range(3):
            rows.append({"timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"), "instance_id": f"i-{i}",
                         "instance_type": "t3.micro", "workload_pattern": "steady", "requests_per_min": total / 3,
                         "avg_latency_ms": 20, "p95_latency_ms": 40, "cpu_pct": 4 + total / 30, "mem_pct": 75,
                         "net_in_kb": 1, "net_out_kb": 1, "disk_used_gb": 3})
    return rows


def test_stitched_forecast_wins_a_repeating_step_and_reports_its_band():
    r = forecast(_step_load(3))
    assert r["model"] == "arima+seasonal-naive" and r["accuracy"]["holdout_minutes"] == 1440
    assert all(s["lower"] <= s["requests_per_min"] <= s["upper"] for s in r["series"])
    assert {s["requests_per_min"] for s in r["series"][8:]} == {117, 58}  # past 2 h: the step itself


def test_seasonal_naive_alone_on_a_repeating_step():
    import forecasting.forecast as f
    s = f._seasonal_naive(f.latest_stretch(_step_load(3), 72), 1440, 15)
    assert s[2] == "seasonal-naive" and s[1]["mape_pct"] < 1  # yesterday repeats exactly
    assert {row["requests_per_min"] for row in s[0]} == {117, 58}


def test_stitch_uses_arima_first_then_seasonal_naive_and_scores_the_blend():
    import numpy as np
    import forecasting.forecast as f
    assert f._stitch_weight(15) == f._stitch_weight(60) == 1 and f._stitch_weight(90) == 0.5
    assert f._stitch_weight(120) == f._stitch_weight(1440) == 0

    def rows(v):
        return [{"timestamp": f"t{i}", "requests_per_min": v, "cpu_pct": v / 10, "mem_pct": 50.0,
                 "lower": v - 1, "upper": v + 1} for i in range(12)]
    actual = np.full(12, 100.0)
    a = (rows(100), {"holdout_minutes": 180}, "arima", (actual, np.full(12, 100.0)))  # perfect early
    s = (rows(200), {"holdout_minutes": 180}, "seasonal-naive", (actual, np.full(12, 200.0)))
    series, acc, model, (_, pred) = f._stitch(a, s, 15)
    assert model == "arima+seasonal-naive" and acc["holdout_minutes"] == 180
    assert [r["requests_per_min"] for r in series[:4]] == [100] * 4 and series[5]["requests_per_min"] == 150
    assert [r["requests_per_min"] for r in series[7:]] == [200] * 5
    assert list(pred) == [100] * 4 + [125, 150, 175] + [200] * 5
    assert acc["mape_pct"] == round(float(np.mean(np.abs(pred - 100) / 100) * 100), 2)


def test_selection_takes_the_lower_held_out_mape_on_the_same_day():
    import forecasting.forecast as f
    from forecasting.synthetic import generate
    rows = generate("cycle", days=3).to_dict("records")
    points = f.latest_stretch(rows, 72)
    a = f._arima(points, 1440, 15, daily=True)
    s = f._seasonal_naive(points, 1440, 15, 1440)
    assert a[1]["holdout_minutes"] == s[1]["holdout_minutes"] == 1440
    stitched = f._stitch(a, s, 15)  # ARIMA is compared with the stitched forecast, not with seasonal-naive alone
    best = a if a[1]["mape_pct"] <= stitched[1]["mape_pct"] else stitched
    r = forecast(rows)
    assert r["model"] == best[2] and r["accuracy"] == best[1]


def test_short_stretch_scores_seasonal_naive_on_three_hours_from_27_h():
    import forecasting.forecast as f
    rows = _step_load(1.25)  # 30 h: arima-short range, past the 27 h needed for a 3 h look-back score
    r = forecast(rows)
    assert r["model"] == "arima-short+seasonal-naive" and r["accuracy"]["holdout_minutes"] == f.SHORT_HOLDOUT_MINUTES
    under = forecast(_step_load(1.0))  # 24 h: no room for seasonal-naive's 3 h score
    assert under["model"] == "arima-short"


def test_best_ignores_missing_candidates_and_breaks_ties_to_the_first():
    import forecasting.forecast as f
    a = ([], {"mape_pct": 5.0}, "arima")
    b = ([], {"mape_pct": 5.0}, "seasonal-naive")
    assert f._best([a, b])[2] == "arima" and f._best([None, b])[2] == "seasonal-naive"
    assert f._best([([], {"mape_pct": None}, "x"), b])[2] == "seasonal-naive" and f._best([None]) is None


def test_harmonics_sweep_counts_fits_that_crash():
    import numpy as np
    import forecasting.forecast as f
    from forecasting.experiments.harmonics_sweep import sweep
    from forecasting.synthetic import generate
    real = f._fit_predict

    def crashing(y, steps, period, daily=True):
        if daily and f.FOURIER_K == 6:
            raise np.linalg.LinAlgError("LU decomposition error.")
        return real(y, steps, period, daily)
    f._fit_predict = crashing
    try:
        out = sweep(generate("cycle", days=3).head(int(2.2 * 1440)), ks=(3, 6), step=120, warmup=48)
    finally:
        f._fit_predict = real
    assert out["3"]["failed_fits"] == 0 and out["6"]["failed_fits"] == out["6"]["fits"] > 0
    assert out["6"]["origins"] == 0  # every arima origin fell back, so none is scored as arima


def _raising(kind):
    import numpy as np

    def fit(*a, **k):
        if kind == "linalg":
            raise np.linalg.LinAlgError("LU decomposition error.")
        if kind == "value":
            raise ValueError("non-stationary starting autoregressive parameters")
        raise RuntimeError("statsmodels convergence failure")
    return fit


def test_crashing_arima_falls_back_to_seasonal_naive_then_naive(caplog):
    import forecasting.forecast as f
    real = f._fit_predict
    try:
        for kind in ("linalg", "value", "other"):
            f._fit_predict = _raising(kind)
            long = forecast(_step_load(3))  # a day to look back on: seasonal-naive takes over
            mid = forecast(_step_load(1.0))  # 24 h: only arima-short can run, so naive
            assert long["model"] == "seasonal-naive" and long["series"], kind
            assert mid["model"] == "naive" and mid["series"], kind
    finally:
        f._fit_predict = real
    assert "candidate_rejected" in caplog.text and "LinAlgError" in caplog.text


def test_crash_in_seasonal_naive_too_still_answers(monkeypatch):
    import forecasting.forecast as f
    monkeypatch.setattr(f, "_fit_predict", _raising("linalg"))
    monkeypatch.setattr(f, "_seasonal_naive", lambda *a, **k: (_ for _ in ()).throw(ValueError("boom")))
    r = forecast(_step_load(3))
    assert r["model"] == "naive" and len(r["series"]) == 96


def test_level_correction_moves_yesterday_toward_today_and_fades():
    import numpy as np
    import forecasting.forecast as f
    period = 96
    y = np.r_[np.full(period, 100.0), np.full(period, 120.0)]  # today runs 20% above yesterday
    r = f._level_ratio(y, len(y), period)
    assert r == 1.2
    path = f._sn_path(y, len(y), period, 96, r, 60, 15)  # "yesterday" for the next day is the 120 level
    assert abs(path[0] - 120 * (1 + 0.2 * np.exp(-15 / 60))) < 1e-9  # scaled by r at first...
    assert abs(path[-1] - 120) < 1e-3  # ...fading to plain same-time-yesterday
    assert (f._sn_path(y, len(y), period, 4, r, 0, 15) == 120).all()  # tau 0: plain same time yesterday


def test_level_ratio_guards_zero_yesterday_and_clips():
    import numpy as np
    import forecasting.forecast as f
    period = 96
    assert f._level_ratio(np.r_[np.zeros(period), np.full(period, 50.0)], 2 * period, period) == 1.0
    assert f._level_ratio(np.r_[np.full(period, 10.0), np.full(period, 500.0)], 2 * period, period) == 2.0
    assert f._level_ratio(np.r_[np.full(period, 500.0), np.full(period, 10.0)], 2 * period, period) == 0.5
