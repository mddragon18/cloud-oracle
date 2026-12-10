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

| stretch | candidates | scored on |
|---|---|---|
| 2 days or more | `arima` (ARIMA, daily Fourier terms) and `arima+seasonal-naive` (stitched) | the same held-out last day |
| 27 h to under 2 days | `arima-short` (ARIMA, no daily cycle or trend) and `arima-short+seasonal-naive` | the same last 3 h (`holdout_minutes` 180) |
| 6 h to under 27 h | `arima-short` only | the last 3 h |
| under 6 h | `naive`: flat recent average (last 30 min) | not scored |

**Seasonal-naive** is "same time yesterday" on the 15-minute grid, moved toward today's level:
forecast(t + h) = yesterday(t + h) x (1 + (r - 1) e^(-h/tau)), where r = last hour / same hour yesterday (1 when
yesterday is about zero, clipped to 0.5 to 2) and tau is picked from 0, 30, 60, 120, 240 or 480 minutes by error on
the held-out span (0 = no correction). Its 80% band is the 10th to 90th percentile of its held-out residuals.

**Stitched candidate:** ARIMA up to 1 h ahead, a linear blend from 1 h to 2 h, seasonal-naive after. ARIMA is
better at the first hour on the traces we have; same time yesterday is better further out.

**Selection rule:** the candidate with the lower held-out MAPE wins (ties go to plain ARIMA), and its name is the
model label in C2. Any candidate whose fit or scoring raises an exception is rejected; if ARIMA is rejected or
diverges (non-finite, or over 3x the busiest load seen), seasonal-naive alone answers when it has a day to look
back on, otherwise `naive`. `forecast()` never raises for a bad fit. Daily Fourier terms stay at K = 3
(`results/harmonics_sweep.md`).

Keep the window above 48 h: the daily model needs 2 days, so a 48 h window never reaches it. Final numbers:
`results/backtest.md`, section "After the seasonal-naive candidate".

An empty window, or one where every minute is idle (0 requests), raises `NoDataError` ("no data yet"), a
`ValueError`. The service reports it as "no data yet" instead of failing.

## Results

- `results/accuracy.md`: one held-out day per dataset (`python -m forecasting.evaluate`), plus dated notes.
- `results/backtest.md`: walk-forward backtests, with every origin seeing only the past, at 1 h, 6 h and
  24 h against the same-time-yesterday baseline. One `results/backtest/<dataset>-w<window>.json/.png` per run.
  Reproduce with the commands at the top of `backtest.py`; `--until` and `--drop-idle` cut idle tails.

Hand-written sections below the `<!-- notes: ... -->` marker in both files are kept when they are rebuilt.
