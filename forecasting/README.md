# Module 2: forecasting

`forecast(metrics)` turns C1 metric rows into a C2 forecast: the next 24 h of load in 15-minute steps
(`contracts/README.md`). The service calls it every pipeline run.

## Sliding window

Only recent data is used: the last `FORECAST_WINDOW_HOURS` (default 72, shared with `service/` through that
environment variable) back from the newest row. Inside the window, the forecast uses the **latest unbroken
stretch**: a gap of more than 15 minutes between minutes (`GAP_MINUTES`) starts a new stretch, and anything
before it is ignored. Shorter gaps are interpolated. When some servers stop reporting, their share of the
traffic is filled in (see `latest_stretch()`).

## Models, by length of the stretch

| stretch | model label | what it is |
|---|---|---|
| 2 days or more | `arima` | ARIMA with daily Fourier terms; accuracy scored on a held-out last day |
| 6 h to under 2 days | `arima-short` | ARIMA without a daily cycle or trend; accuracy scored on the last 3 h (`accuracy.holdout_minutes` 180) |
| under 6 h | `naive` | flat recent average (last 30 min); no accuracy |

Keep the window above 48 h: the daily model needs 2 days, so a 48 h window never reaches it.

An empty window, or one where every minute is idle (0 requests), raises `NoDataError` ("no data yet"), a
`ValueError`. The service reports it as "no data yet" instead of failing.

## Results

- `results/accuracy.md`: one held-out day per dataset (`python -m forecasting.evaluate`), plus dated notes.
- `results/backtest.md`: walk-forward backtests, with every origin seeing only the past, at 1 h, 6 h and
  24 h against the same-time-yesterday baseline. One `results/backtest/<dataset>-w<window>.json/.png` per run.
  Reproduce with the commands at the top of `backtest.py`; `--until` and `--drop-idle` cut idle tails.

Hand-written sections below the `<!-- notes: ... -->` marker in both files are kept when they are rebuilt.
