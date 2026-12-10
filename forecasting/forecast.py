"""Module 2: forecast(metrics) -> C2 dict (contracts/README.md).

Only a sliding window of recent metrics is used: the last FORECAST_WINDOW_HOURS
(env, default 72) back from the newest row, and within it the latest unbroken
stretch (a gap over GAP_MINUTES starts a new one), with the cluster total scaled up
for servers that stopped reporting. Keep the window above 48 h: the daily model
needs 2 days, so a 48 h window never reaches it. On that stretch:
- >= 2 days: ARIMA with daily Fourier terms on 15-minute load (1 day to train +
  1 held-out day for accuracy), against "seasonal-naive" (same time yesterday)
  scored on the same held-out day; the lower held-out MAPE wins.
- >= 6 h: "arima-short", ARIMA with no daily cycle and no trend (both need more
  history than this; a trend term ran away to 1,119 rpm on the Nov-7 run).
  Accuracy is scored on the last 3 h, and `accuracy.holdout_minutes` says so.
  From 27 h, seasonal-naive is also scored on those 3 h and the lower one wins.
- shorter: a flat recent average that needs only the stdlib, so callers without
  pandas/statsmodels (capacity, service tests on the 2-row sample) keep working.
"""
import csv
import json
import logging
import os
from datetime import datetime, timedelta, timezone

NUMERIC = ("requests_per_min", "avg_latency_ms", "p95_latency_ms", "cpu_pct",
           "mem_pct", "net_in_kb", "net_out_kb", "disk_used_gb")
MIN_HISTORY_MINUTES = 2 * 1440
MIN_SHORT_MINUTES = 6 * 60  # arima-short needs this much; below it, naive
SHORT_HOLDOUT_MINUTES = 3 * 60
GAP_MINUTES = 15  # a longer gap ends a stretch; shorter ones are interpolated
NAIVE_WINDOW_MINUTES = 30  # short-history fallback averages the last 30 minutes
FOURIER_K = 3  # harmonics of the daily cycle; 3 fits a day/night shape without overfitting
DEFAULT_WINDOW_HOURS = 72  # 2 days to train the daily model + 1 held-out day
log = logging.getLogger(__name__)


class NoDataError(ValueError):
    """The window has nothing to forecast from: no rows, or only idle minutes (0 requests)."""


def window_hours():
    """The sliding window, shared with service/ through the FORECAST_WINDOW_HOURS env var."""
    return float(os.environ.get("FORECAST_WINDOW_HOURS", DEFAULT_WINDOW_HOURS))


def load_metrics(path):
    """C1 csv -> list of dicts (numbers converted)."""
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            row = {"timestamp": r["timestamp"], "instance_id": r["instance_id"],
                   "instance_type": r["instance_type"], "workload_pattern": r["workload_pattern"]}
            for k in NUMERIC:
                row[k] = float(r[k])
            rows.append(row)
    return rows


def _parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _per_minute_n(rows):
    """All instances -> one point per minute: (time, total rpm, mean cpu, mean mem, servers reporting)."""
    acc = {}
    for r in rows:
        a = acc.setdefault(r["timestamp"], [0.0, 0.0, 0.0, 0])
        a[0] += float(r["requests_per_min"])
        a[1] += float(r["cpu_pct"])
        a[2] += float(r["mem_pct"])
        a[3] += 1
    return sorted((_parse(ts), rpm, cpu / n, mem / n, n) for ts, (rpm, cpu, mem, n) in acc.items())


def _per_minute(rows):
    """All instances -> one point per minute: total rpm, mean cpu/mem. Sorted by time."""
    return [p[:4] for p in _per_minute_n(rows)]


def latest_stretch(rows, window_hours=None):
    """Per-minute points of the newest unbroken stretch, with missing servers' traffic filled in.
    With `window_hours`, minutes older than that before the newest one are dropped first.

    When fewer servers report than the most seen in the stretch, two things can have happened:
    - the rest still served their share but stopped reporting (Nov 7: i-01 went quiet at 16:07,
      i-02/i-03 went 138 -> 152 rpm each, demand stayed ~455): scale the total by full / reporting;
    - the survivors took over the traffic (Nov 4: one server carried ~2,100 rpm alone): keep it.
    Told apart by the survivors' per-server rpm against the full minutes just before: past
    halfway to the full / reporting jump counts as taken over.
    """
    import statistics
    points = _per_minute_n(rows)
    if window_hours and points:
        cut = points[-1][0] - timedelta(hours=window_hours)
        points = [p for p in points if p[0] > cut]
    start = 0
    for i in range(1, len(points)):
        if (points[i][0] - points[i - 1][0]).total_seconds() > GAP_MINUTES * 60:
            start = i
    points = points[start:]
    full = max((p[4] for p in points), default=1)
    out, i = [], 0
    while i < len(points):
        n, j = points[i][4], i
        while j < len(points) and points[j][4] == n:
            j += 1
        k = full / n
        if n < full:  # compare this run of minutes with the full minutes just before it
            before = [p[1] / p[4] for p in points[max(0, i - 15):i] if p[4] == full]
            after = [p[1] / n for p in points[i:min(j, i + 15)]]
            if not before or statistics.fmean(after) > statistics.fmean(before) * (1 + k) / 2:
                k = 1  # taken over, or nothing to compare with: trust the reported total
        out += [(t, rpm * k, cpu, mem) for t, rpm, cpu, mem, _ in points[i:j]]
        i = j
    return out


def forecast(metrics, horizon_minutes=1440, step_minutes=15, cpu_threshold_pct=70.0, window=None):
    """metrics: list of C1 row dicts or a C1 DataFrame -> C2 dict.
    window: hours of history to use (default: window_hours(), from FORECAST_WINDOW_HOURS)."""
    if hasattr(metrics, "to_dict"):
        metrics = metrics.to_dict("records")
    window = window or window_hours()
    points = latest_stretch(metrics, window)
    if len(points) < 2:
        raise NoDataError("no data yet: need at least 2 C1 timestamps in the latest stretch")
    if not any(p[1] for p in points):
        raise NoDataError("no data yet: every minute in the window is idle (0 requests)")
    span = (points[-1][0] - points[0][0]).total_seconds() / 60
    fitted = None
    if span >= MIN_SHORT_MINUTES:
        daily = span >= MIN_HISTORY_MINUTES
        arima = _guarded(_arima, points, horizon_minutes, step_minutes, daily=daily)
        seasonal = None
        if span >= 1440 + (1440 if daily else SHORT_HOLDOUT_MINUTES):  # a day to look back on + the scored span
            seasonal = _guarded(_seasonal_naive, points, horizon_minutes, step_minutes,
                                1440 if daily else SHORT_HOLDOUT_MINUTES)
        if arima and seasonal:  # ARIMA for the first hour, seasonal-naive after it: pick by the same held-out span
            fitted = _best([arima, _guarded(_stitch, arima, seasonal, step_minutes)])
        else:
            fitted = arima or seasonal
    series, accuracy, model = (fitted or _naive(points, horizon_minutes, step_minutes))[:3]

    exhaustion_at = next((s["timestamp"] for s in series if s["cpu_pct"] >= cpu_threshold_pct), None)
    return {
        "generated_at": _iso(datetime.now(timezone.utc)),
        "model": model,
        "horizon_minutes": horizon_minutes,
        "step_minutes": step_minutes,
        "accuracy": accuracy,
        "series": series,
        "cpu_threshold_pct": cpu_threshold_pct,
        "exhaustion_at": exhaustion_at,
        "window_hours": window,
    }


def _row(ts, rpm, cpu, mem, lower, upper):
    return {"timestamp": _iso(ts), "requests_per_min": round(max(0.0, rpm)),
            "cpu_pct": round(min(100.0, max(0.0, cpu)), 1),
            "mem_pct": round(min(100.0, max(0.0, mem)), 1),
            "lower": round(max(0.0, lower)), "upper": round(max(0.0, upper))}


def _naive(points, horizon_minutes, step_minutes):
    """Flat line at the recent average, banded by recent spread. Accuracy is null: nothing held out.

    Deliberately no trend: extrapolating minutes of noisy data over 24 h ran away
    (20 real rows -> 84,728 rpm forecast, service/PROGRESS.md).
    """
    import statistics
    recent = points[-NAIVE_WINDOW_MINUTES:]
    rpm = statistics.fmean(p[1] for p in recent)
    cpu = statistics.fmean(p[2] for p in recent)
    mem = statistics.fmean(p[3] for p in recent)
    spread = statistics.pstdev(p[1] for p in recent)
    band = max(1.28 * spread, 0.08 * rpm)  # 80% band like ARIMA's, at least +-8%
    last = points[-1][0]
    series = [_row(last + timedelta(minutes=step * step_minutes), rpm, cpu, mem, rpm - band, rpm + band)
              for step in range(1, horizon_minutes // step_minutes + 1)]
    return series, {"mape_pct": None, "rmse": None}, "naive"


STITCH_FROM_MIN, STITCH_TO_MIN = 60, 120  # ARIMA alone up to 1 h, linear blend to 2 h, seasonal-naive after


def _stitch_weight(minutes_ahead):
    """Weight on ARIMA at this many minutes ahead: 1 up to STITCH_FROM_MIN, 0 from STITCH_TO_MIN, linear between."""
    return min(1.0, max(0.0, (STITCH_TO_MIN - minutes_ahead) / (STITCH_TO_MIN - STITCH_FROM_MIN)))


def _stitch(arima, seasonal, step_minutes):
    """ARIMA's short-horizon skill with seasonal-naive's day shape: blend the two by minutes ahead, both for the
    forecast and for the held-out span (scored from the start of that span), so it is compared on equal terms."""
    import numpy as np
    (a_series, a_acc, a_model, (actual, a_pred)), (s_series, _, _, (_, s_pred)) = arima, seasonal
    w = np.array([_stitch_weight((i + 1) * step_minutes) for i in range(len(actual))])
    err = errors(actual, w * a_pred + (1 - w) * s_pred)
    series = []
    for i, (ra, rs) in enumerate(zip(a_series, s_series)):
        k = _stitch_weight((i + 1) * step_minutes)
        series.append({"timestamp": ra["timestamp"], **{f: round(k * ra[f] + (1 - k) * rs[f], 1 if f in ("cpu_pct", "mem_pct") else None)
                                                       for f in ("requests_per_min", "cpu_pct", "mem_pct", "lower", "upper")}})
    accuracy = {"mape_pct": None if err["mape_pct"] is None else round(err["mape_pct"], 2),
                "rmse": round(err["rmse"], 2), "holdout_minutes": a_acc["holdout_minutes"]}
    return series, accuracy, f"{a_model}+seasonal-naive", (actual, w * a_pred + (1 - w) * s_pred)


def _guarded(build, *args, **kwargs):
    """Run one candidate (its fit and its held-out scoring). Any exception rejects that candidate only:
    statsmodels can raise LinAlgError ("LU decomposition error") or ValueError on some histories, and
    forecast() must still answer with the next candidate, then naive."""
    try:
        return build(*args, **kwargs)
    except Exception as e:  # noqa: BLE001 - a crashed fit is a rejected candidate, never a failed forecast
        log.warning(json.dumps({"event": "candidate_rejected", "candidate": build.__name__.strip("_"),
                                "error": f"{type(e).__name__}: {str(e)[:200]}"}))
        return None


def _best(candidates):
    """The candidate with the lowest held-out MAPE (all scored on the same held-out span); earlier ones win ties.
    None candidates (a diverged fit) and ones with no MAPE are only used when nothing else is left."""
    ok = [c for c in candidates if c is not None]
    scored = [c for c in ok if c[1]["mape_pct"] is not None]
    return min(scored, key=lambda c: c[1]["mape_pct"]) if scored else (ok[0] if ok else None)


# ---- ARIMA path (pandas/statsmodels imported lazily) ----

def _frame(points, step_minutes):
    import pandas as pd
    df = pd.DataFrame(points, columns=["t", "rpm", "cpu", "mem"]).set_index("t")
    return df.resample(f"{step_minutes}min").mean().interpolate(limit_direction="both")


def _fourier(start, n, period):
    import numpy as np
    t = np.arange(start, start + n)
    cols = []
    for k in range(1, FOURIER_K + 1):
        cols += [np.sin(2 * np.pi * k * t / period), np.cos(2 * np.pi * k * t / period)]
    return np.column_stack(cols)


def _fit_predict(y, steps, period, daily=True):
    """Fit ARIMA(2,0,1) on y, with trend + daily Fourier terms if `daily`, else a constant only.
    Returns (mean, lower, upper) arrays for `steps` ahead."""
    import warnings
    import numpy as np
    from statsmodels.tsa.arima.model import ARIMA
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # convergence chatter on flat series
        if daily:
            fit = ARIMA(y, exog=_fourier(0, len(y), period), order=(2, 0, 1), trend="ct").fit()
            fc = fit.get_forecast(steps, exog=_fourier(len(y), steps, period))
        else:
            fit = ARIMA(y, order=(2, 0, 1), trend="c").fit()
            fc = fit.get_forecast(steps)
    ci = np.asarray(fc.conf_int(alpha=0.2))  # 80% band
    return np.asarray(fc.predicted_mean), ci[:, 0], ci[:, 1]


def errors(actual, predicted):
    """MAE / RMSE / MAPE (%, over non-zero actuals)."""
    import numpy as np
    a, p = np.asarray(actual, float), np.asarray(predicted, float)
    nz = a != 0
    return {"mae": float(np.mean(np.abs(a - p))),
            "rmse": float(np.sqrt(np.mean((a - p) ** 2))),
            "mape_pct": float(np.mean(np.abs((a[nz] - p[nz]) / a[nz])) * 100) if nz.any() else None}


def holdout(points, step_minutes=15, holdout_minutes=1440, daily=True):
    """Train on all but the last `holdout_minutes`, predict them. Returns (actual Series, predicted array, errors)."""
    df = _frame(points, step_minutes)
    period = 1440 // step_minutes
    n = holdout_minutes // step_minutes
    pred, _, _ = _fit_predict(df["rpm"].to_numpy()[:-n], n, period, daily)
    actual = df["rpm"].iloc[-n:]
    return actual, pred, errors(actual.to_numpy(), pred)


def _load_lines(df):
    """CPU/mem follow load: least-squares lines learned from history."""
    import numpy as np
    return np.polyfit(df["rpm"], df["cpu"], 1), np.polyfit(df["rpm"], df["mem"], 1)


LEVEL_TAUS_MIN = (0, 30, 60, 120, 240, 480)  # decay of the level correction; 0 = plain same-time-yesterday
LEVEL_R_CLIP = (0.5, 2.0)


def _level_ratio(y, end, period, steps=4):
    """Last hour actual / same hour yesterday, at grid index `end` (exclusive). 1 when yesterday is ~0."""
    import numpy as np
    now, before = y[end - steps:end], y[end - steps - period:end - period]
    den = float(np.mean(before)) if len(before) == steps else 0.0
    if den <= 1e-6 * max(1.0, float(np.mean(np.abs(y)))):  # nothing yesterday to scale by
        return 1.0
    return float(np.clip(float(np.mean(now)) / den, *LEVEL_R_CLIP))


def _sn_path(y, end, period, n, r, tau, step_minutes):
    """Yesterday's values for grid steps end..end+n-1, moved toward the current level: x * (1 + (r-1) e^(-h/tau))."""
    import numpy as np
    base = np.array([y[end - period + i % period] for i in range(n)], float)
    if tau == 0 or r == 1.0:
        return base
    h = (np.arange(n) + 1) * step_minutes
    return base * (1 + (r - 1) * np.exp(-h / tau))


def _seasonal_naive(points, horizon_minutes, step_minutes, held_minutes=1440):
    """"Same time yesterday": the forecast for t+h is the value at t+h-24h on the 15-minute grid, scaled toward
    today's level by r = last hour / same hour yesterday, with the correction fading as exp(-h/tau). tau comes from
    LEVEL_TAUS_MIN (0 = no correction), picked by error on the last `held_minutes` (the span ARIMA holds out),
    predicted from the start of that span. The 80% band is the 10th-90th percentile of those held-out residuals.
    None if the stretch is too short."""
    import numpy as np
    df = _frame(points, step_minutes)
    period, n = 1440 // step_minutes, held_minutes // step_minutes
    y = df["rpm"].to_numpy()
    if len(y) < period + n + 4:
        return None
    start = len(y) - n
    actual, r_held = y[start:], _level_ratio(y, start, period)
    scored = []
    for tau in LEVEL_TAUS_MIN:
        pred = _sn_path(y, start, period, n, r_held, tau, step_minutes)
        e = errors(actual, pred)
        scored.append((e["mape_pct"] if e["mape_pct"] is not None else float("inf"), tau, e, pred))
    _, tau, err, pred = min(scored, key=lambda x: (x[0], x[1]))  # ties go to the smaller correction
    lo_r, hi_r = np.percentile(actual - pred, [10, 90])
    (cpu_a, cpu_b), (mem_a, mem_b) = _load_lines(df)
    last = df.index[-1].to_pydatetime()
    mean = _sn_path(y, len(y), period, horizon_minutes // step_minutes, _level_ratio(y, len(y), period), tau, step_minutes)
    series = [_row(last + timedelta(minutes=(i + 1) * step_minutes), m, cpu_a * m + cpu_b, mem_a * m + mem_b,
                   m + lo_r, m + hi_r) for i, m in enumerate(mean)]
    accuracy = {"mape_pct": None if err["mape_pct"] is None else round(err["mape_pct"], 2),
                "rmse": round(err["rmse"], 2), "holdout_minutes": held_minutes}
    return series, accuracy, "seasonal-naive", (actual, pred)


def _arima(points, horizon_minutes, step_minutes, daily=True):
    import numpy as np
    held = 1440 if daily else SHORT_HOLDOUT_MINUTES
    held_actual, held_pred, err = holdout(points, step_minutes, held, daily)
    df = _frame(points, step_minutes)
    period = 1440 // step_minutes
    mean, lower, upper = _fit_predict(df["rpm"].to_numpy(), horizon_minutes // step_minutes, period, daily)
    # A fit can diverge numerically: on Azure history of 671-728 rpm one forecast 1.1 million rpm
    # while its own holdout said 1.1% error. Past 3x the busiest load seen, fall back to naive.
    # shortcut: 3x would also reject a real 3x surge inside 24 h; raise it if that's ever expected.
    if not (np.isfinite(mean).all() and np.isfinite(upper).all()
            and max(mean.max(), upper.max()) <= 3 * df["rpm"].max()):
        return None
    (cpu_a, cpu_b), (mem_a, mem_b) = _load_lines(df)
    last = df.index[-1].to_pydatetime()
    series = [_row(last + timedelta(minutes=(i + 1) * step_minutes), m,
                   cpu_a * m + cpu_b, mem_a * m + mem_b, lo, hi)
              for i, (m, lo, hi) in enumerate(zip(mean, lower, upper))]
    accuracy = {"mape_pct": None if err["mape_pct"] is None else round(err["mape_pct"], 2),
                "rmse": round(err["rmse"], 2), "holdout_minutes": held}
    return series, accuracy, "arima" if daily else "arima-short", (np.asarray(held_actual), np.asarray(held_pred))


if __name__ == "__main__":
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = os.environ.get("C1_PATH", os.path.join(here, "contracts", "C1-metrics.sample.csv"))
    out = os.environ.get("C2_OUT", os.path.join(here, "data", "forecast.out.json"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(forecast(load_metrics(src)), f, indent=2)
    print(f"wrote {out}")
