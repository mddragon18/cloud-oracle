"""Read-only sweep: how many daily Fourier terms (K) should the full-ARIMA path use?

Measures the ARIMA path alone (the seasonal-naive candidate is switched off for the run). For each K, a walk-forward backtest (forecasting.backtest.run) at window 72 h, step 30 min, scored only on
the origins that took the full `arima` path (2 days or more of stretch). The default warmup of 48 h starts
the origins where that path becomes possible. forecast.py itself is not changed: K is set on the module for
the run. Each fit is timed; set OPENBLAS_NUM_THREADS=1 (as on Lambda) for comparable timings.

    OPENBLAS_NUM_THREADS=1 python -m forecasting.experiments.harmonics_sweep aws-nov24 \\
        data/aws-run-2026-11-24-3day.csv --until 2026-11-27T01:57:00Z
    OPENBLAS_NUM_THREADS=1 python -m forecasting.experiments.harmonics_sweep synthetic-cycle synthetic:cycle
    python -m forecasting.experiments.harmonics_sweep --table   # merge every saved result into one table

One JSON per dataset in forecasting/results/harmonics_sweep/, merged into forecasting/results/harmonics_sweep.md.
"""
import argparse
import glob
import json
import os
import time

import forecasting.forecast as fc
from forecasting.backtest import HORIZONS_H, load, run, trim

KS = (3, 4, 6, 8, 12)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(HERE, "results", "harmonics_sweep")
SYNTHETIC_DAYS = 4


def data(path, until=None):
    if path.startswith("synthetic:"):
        from forecasting.synthetic import generate
        return generate(path.split(":", 1)[1], days=SYNTHETIC_DAYS)
    return trim(load([path]), until)


def sweep(df, ks=KS, window=72, step=30, warmup=48):
    """-> {K: {"fits", "seconds_per_fit", "<h>h": {"n", "mape", "baseline"}}} on full-arima origins only."""
    real_fit, real_k, real_sn = fc._fit_predict, fc.FOURIER_K, fc._seasonal_naive
    out = {}
    for k in ks:
        timings, failed = [], []

        def timed(y, steps, period, daily=True, timings=timings, failed=failed):
            import numpy as np
            t0 = time.perf_counter()
            try:
                return real_fit(y, steps, period, daily)
            except (np.linalg.LinAlgError, ValueError) as e:  # a fit that crashes counts as rejected, not as a crash
                failed.append(type(e).__name__)
                nan = np.full(steps, np.nan)
                return nan, nan, nan  # the divergence guard turns this into a fallback, as a NaN fit would
            finally:
                if daily:
                    timings.append(time.perf_counter() - t0)
        # ARIMA alone: with the seasonal-naive candidate on, origins it wins would drop out of the arima rows
        fc._fit_predict, fc.FOURIER_K, fc._seasonal_naive = timed, k, lambda *a, **kw: None
        try:
            res = run(df, window, step, warmup)
        finally:
            fc._fit_predict, fc.FOURIER_K, fc._seasonal_naive = real_fit, real_k, real_sn
        res = res[res["model"] == "arima"]
        row = {"origins": len(res), "fits": len(timings), "failed_fits": len(failed),
               "seconds_per_fit": round(sum(timings) / len(timings), 3) if timings else None}
        for h in HORIZONS_H:
            both = res[[f"mape_{h}h", f"baseline_{h}h"]].dropna()
            row[f"{h}h"] = {"n": len(both),
                            "mape": round(float(both[f"mape_{h}h"].mean()), 2) if len(both) else None,
                            "baseline": round(float(both[f"baseline_{h}h"].mean()), 2) if len(both) else None}
        out[str(k)] = row
    return out


def table():
    lines = ["# Daily Fourier terms (K) for the full-ARIMA path", "",
             "Walk-forward, window 72 h, origin every 30 min, scored only on origins that took the full `arima`",
             "path. MAPE % of the forecast vs same time yesterday on the same origins (n). Seconds per fit with",
             "one BLAS thread, as on Lambda. Reproduce with `forecasting/experiments/harmonics_sweep.py`.", "",
             "| dataset | K | origins | 1 h: model vs baseline (n) | 6 h | 24 h | s per fit | failed fits |",
             "|---|---|---|---|---|---|---|---|"]
    for f in sorted(glob.glob(os.path.join(OUT_DIR, "*.json"))):
        with open(f) as fh:
            s = json.load(fh)
        for k, r in s["k"].items():
            cells = []
            for h in HORIZONS_H:
                v = r[f"{h}h"]
                cells.append(f"{v['mape']:.2f} vs {v['baseline']:.2f} ({v['n']})" if v["n"] else "n/a")
            lines.append(f"| {s['dataset']} | {k} | {r['origins']} | " + " | ".join(cells) + f" | {r['seconds_per_fit']} | {r.get('failed_fits', 0)} of {r['fits']} |")
    with open(os.path.join(HERE, "results", "harmonics_sweep.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("name", nargs="?")
    p.add_argument("path", nargs="?", help="C1 csv, folder, or synthetic:<pattern>")
    p.add_argument("--until")
    p.add_argument("--k", type=int, nargs="+", default=list(KS))
    p.add_argument("--table", action="store_true", help="only merge saved results into the markdown table")
    a = p.parse_args(argv)
    if not a.table:
        t0 = time.perf_counter()
        result = {"dataset": a.name, "source": a.path, "until": a.until, "k": sweep(data(a.path, a.until), a.k),
                  "wall_seconds": round(time.perf_counter() - t0, 1),
                  "blas_threads": os.environ.get("OPENBLAS_NUM_THREADS")}
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(os.path.join(OUT_DIR, f"{a.name}.json"), "w") as fh:
            json.dump(result, fh, indent=2)
    table()


if __name__ == "__main__":
    main()
