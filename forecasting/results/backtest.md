# Walk-forward backtest (sliding window)

Each origin: `forecast()` sees only the rows before it, trimmed to the window, and is scored on
what came next. Baseline columns are "same time yesterday" on the same origins (they need a
day of history, so they can cover fewer origins). Reproduce with the command in
`forecasting/backtest.py`.

| dataset | window | origins | horizon | MAPE % mean (median) | where baseline exists: forecast vs baseline | models used |
|---|---|---|---|---|---|---|
| aws-nov24 | 24 h | 132 | 1h | 10.24 (4.43) | 7.92 vs 0.29 (n=95) | arima-short 132 |
| aws-nov24 | 24 h | 132 | 6h | 29.95 (22.36) | 21.97 vs 0.27 (n=85) | arima-short 132 |
| aws-nov24 | 24 h | 132 | 24h | 33.13 (28.16) | 27.42 vs 0.28 (n=49) | arima-short 132 |
| aws-nov24 | 48 h | 132 | 1h | 11.08 (7.07) | 9.09 vs 0.29 (n=95) | arima-short+seasonal-naive 87, arima-short 44, seasonal-naive 1 |
| aws-nov24 | 48 h | 132 | 6h | 17.28 (3.29) | 3.93 vs 0.27 (n=85) | arima-short+seasonal-naive 87, arima-short 44, seasonal-naive 1 |
| aws-nov24 | 48 h | 132 | 24h | 20.81 (26.36) | 6.05 vs 0.28 (n=49) | arima-short+seasonal-naive 87, arima-short 44, seasonal-naive 1 |
| aws-nov24 | 72 h | 132 | 1h | 10.28 (6.69) | 7.97 vs 0.29 (n=95) | arima+seasonal-naive 46, arima-short 44, arima-short+seasonal-naive 40, arima 2 |
| aws-nov24 | 72 h | 132 | 6h | 17.04 (3.31) | 3.59 vs 0.27 (n=85) | arima+seasonal-naive 46, arima-short 44, arima-short+seasonal-naive 40, arima 2 |
| aws-nov24 | 72 h | 132 | 24h | 20.87 (26.36) | 6.15 vs 0.28 (n=49) | arima+seasonal-naive 46, arima-short 44, arima-short+seasonal-naive 40, arima 2 |
| aws-nov7 | 72 h | 34 | 1h | 4.41 (3.69) | n/a | arima-short 34 |
| aws-nov7 | 72 h | 34 | 6h | 11.42 (8.14) | n/a | arima-short 34 |
| azure | 24 h | 168 | 1h | 0.92 (0.78) | 0.92 vs 1.01 (n=168) | arima-short 168 |
| azure | 24 h | 168 | 6h | 1.06 (0.93) | 1.06 vs 1.00 (n=163) | arima-short 168 |
| azure | 24 h | 168 | 24h | 1.19 (1.16) | 1.19 vs 1.01 (n=145) | arima-short 168 |
| azure | 48 h | 168 | 1h | 0.91 (0.79) | 0.91 vs 1.01 (n=168) | arima-short 168 |
| azure | 48 h | 168 | 6h | 1.07 (0.98) | 1.07 vs 1.00 (n=163) | arima-short 168 |
| azure | 48 h | 168 | 24h | 1.16 (1.12) | 1.16 vs 1.01 (n=145) | arima-short 168 |
| azure | 72 h | 168 | 1h | 0.95 (0.85) | 0.95 vs 1.01 (n=168) | arima+seasonal-naive 148, arima 20 |
| azure | 72 h | 168 | 6h | 0.85 (0.82) | 0.85 vs 1.00 (n=163) | arima+seasonal-naive 148, arima 20 |
| azure | 72 h | 168 | 24h | 0.99 (0.93) | 0.99 vs 1.01 (n=145) | arima+seasonal-naive 148, arima 20 |
| azure | 168 h | 168 | 1h | 0.85 (0.80) | 0.85 vs 1.01 (n=168) | arima 166, naive 2 |
| azure | 168 h | 168 | 6h | 0.92 (0.83) | 0.92 vs 1.00 (n=163) | arima 166, naive 2 |
| azure | 168 h | 168 | 24h | 1.05 (1.00) | 1.05 vs 1.01 (n=145) | arima 166, naive 2 |
| wikipedia | 24 h | 168 | 1h | 1.30 (1.02) | 1.30 vs 3.07 (n=168) | arima-short 168 |
| wikipedia | 24 h | 168 | 6h | 8.29 (6.67) | 8.29 vs 3.00 (n=163) | arima-short 168 |
| wikipedia | 24 h | 168 | 24h | 13.69 (13.81) | 13.69 vs 2.99 (n=145) | arima-short 168 |
| wikipedia | 48 h | 168 | 1h | 1.27 (0.99) | 1.27 vs 3.07 (n=168) | arima-short 168 |
| wikipedia | 48 h | 168 | 6h | 7.91 (6.21) | 7.91 vs 3.00 (n=163) | arima-short 168 |
| wikipedia | 48 h | 168 | 24h | 13.16 (13.46) | 13.16 vs 2.99 (n=145) | arima-short 168 |
| wikipedia | 72 h | 168 | 1h | 0.87 (0.67) | 0.87 vs 2.29 (n=168) | arima+seasonal-naive 168 |
| wikipedia | 72 h | 168 | 6h | 1.82 (1.63) | 1.82 vs 2.24 (n=163) | arima+seasonal-naive 168 |
| wikipedia | 72 h | 168 | 24h | 2.13 (1.98) | 2.13 vs 2.27 (n=145) | arima+seasonal-naive 168 |
| wikipedia | 168 h | 168 | 1h | 1.00 (0.72) | 1.00 vs 3.07 (n=168) | arima 168 |
| wikipedia | 168 h | 168 | 6h | 3.99 (3.30) | 3.99 vs 3.00 (n=163) | arima 168 |
| wikipedia | 168 h | 168 | 24h | 4.71 (3.85) | 4.71 vs 2.99 (n=145) | arima 168 |

<!-- notes: written by hand, kept when the table is rebuilt -->

## Live 3-day run (aws-nov24)

Written 2026-12-09, before the seasonal-naive candidate; current figures are in the next section.

Data: `data/aws-run-2026-11-24-3day.csv` (3 replicas, 1 row/min), cut at 2026-11-27T01:57:00Z where the load
stopped; the idle tail after it is not scored. Command (also with `--window 24` and `--window 48`):

    python -m forecasting.backtest data/aws-run-2026-11-24-3day.csv --name aws-nov24 \
        --until 2026-11-27T01:57:00Z --window 72 --step 30 --warmup 6

132 origins, 2026-11-24T08:00Z to 2026-11-27T01:30Z, one every 30 min. Like-for-like MAPE % (only origins
where the baseline exists; n in brackets):

| window | models used | 1 h: model vs baseline | 6 h: model vs baseline | 24 h: model vs baseline |
|---|---|---|---|---|
| 24 h | arima-short 132 | 7.92 vs 0.29 (95) | 21.97 vs 0.27 (85) | 27.42 vs 0.28 (49) |
| 48 h | arima-short 131, naive 1 | 9.09 vs 0.29 (95) | 18.88 vs 0.27 (85) | 27.54 vs 0.28 (49) |
| 72 h | arima-short 84, arima 48 | 7.97 vs 0.29 (95) | 14.24 vs 0.27 (85) | 27.14 vs 0.28 (49) |

72 h window split by model (the daily `arima` needs 2 days of stretch, so it runs only from 2026-11-26T02:00Z):

| model | origins | 1 h | 6 h | 24 h |
|---|---|---|---|---|
| arima (daily terms) | 48 | 6.28 vs 0.33 (47) | 6.95 vs 0.29 (37) | 7.78 vs 0.36 (1) |
| arima-short | 84 | 9.62 vs 0.26 (48) | 19.86 vs 0.26 (48) | 27.54 vs 0.27 (48) |

What this shows, plainly:
- **The forecast does not tie the same-time-yesterday baseline on this run; it is far worse at every horizon
  and window.** The load is a clean two-level day/night step (median 117 rpm day, 58 rpm night, by cluster total per minute) that repeats
  exactly, so "same time yesterday" is almost perfect (about 0.3%). Even the daily ARIMA is 20 or more times
  worse. Why it misses the step (for example, how sharp edges fit three daily harmonics) was not investigated.
- **This data cannot show a gain for the window over the baseline.** A perfectly repeating step leaves the
  baseline nothing to improve on.
- **Across windows, 72 h is the best of the three at 6 h** (14.24 vs 18.88 and 21.97), because only 72 h
  reaches the daily model. At 1 h and 24 h the three windows are within about 1 point of each other.
- **Evidence for the 72 h window is on the Wikipedia and Azure traces above**, and it is evidence against
  shorter windows more than against the baseline. On Wikipedia the 72 h window beats 24 h and 48 h clearly
  (24 h horizon: 3.71 vs 13.69 and 13.16) and beats the baseline at 1 h (0.91 vs 3.07), ties it at 6 h
  (2.94 vs 3.00) and loses at 24 h (3.71 vs 2.99). On Azure the baseline is ahead at 6 h and 24 h at every
  window (72 h: 1.06 vs 1.00 and 1.17 vs 1.01) and the forecast is slightly ahead at 1 h (0.95 vs 1.01).

## After the seasonal-naive candidate

Final design (2026-12-10): when ARIMA and seasonal-naive are both available, `forecast()` builds a stitched
candidate, **ARIMA for the first hour, a linear blend to 2 h, then seasonal-naive** (same time yesterday, scaled
toward the last hour's level with a correction that fades as exp(-h/tau), tau picked by held-out error). It
competes with plain ARIMA on the same held-out span, scored on the same blend, and the lower MAPE wins. Model
labels: `arima+seasonal-naive` and `arima-short+seasonal-naive`.

"Before" is the forecaster without any seasonal-naive candidate, rerun on this machine on the same data and
origins. Synthetic cases: 7 days, window 72 h, origin every 60 min, warmup 72 h. aws-nov7 was not re-run (its data
is only in S3). Like-for-like MAPE %, before → after vs baseline (n):

| dataset | window | 1 h | 6 h | 24 h | origins won (after) |
|---|---|---|---|---|---|
| aws-nov24 | 24 h | 7.92 → 7.92 vs 0.29 (95) | 21.97 → 21.97 vs 0.27 (85) | 27.42 → 27.42 vs 0.28 (49) | arima-short 132 |
| aws-nov24 | 48 h | 9.09 → 9.09 vs 0.29 (95) | 18.88 → 3.93 vs 0.27 (85) | 27.54 → 6.05 vs 0.28 (49) | arima-short+seasonal-naive 87, arima-short 44, seasonal-naive 1 |
| aws-nov24 | 72 h | 7.97 → 7.97 vs 0.29 (95) | 14.24 → 3.59 vs 0.27 (85) | 27.14 → 6.15 vs 0.28 (49) | arima+seasonal-naive 46, arima-short 44, arima-short+seasonal-naive 40, arima 2 |
| wikipedia | 72 h | 0.87 → 0.87 vs 2.29 (168) | 2.70 → 1.82 vs 2.24 (163) | 3.54 → 2.13 vs 2.27 (145) | arima+seasonal-naive 168 |
| azure | 72 h | 0.95 → 0.95 vs 1.01 (168) | 1.06 → 0.85 vs 1.00 (163) | 1.17 → 0.99 vs 1.01 (145) | arima+seasonal-naive 148, arima 20 |
| synthetic-steady | 72 h | 1.11 → 1.11 vs 1.48 (96) | 1.12 → 1.12 vs 1.48 (91) | 1.15 → 1.15 vs 1.48 (73) | arima 96 |
| synthetic-cycle | 72 h | 1.11 → 1.11 vs 1.49 (96) | 1.13 → 1.13 vs 1.48 (91) | 1.17 → 1.17 vs 1.48 (73) | arima 96 |
| synthetic-spike | 72 h | 23.72 → 23.72 vs 22.63 (96) | 27.64 → 25.33 vs 23.79 (91) | 28.97 → 26.11 vs 25.55 (73) | arima+seasonal-naive 96 |
| synthetic-growth | 72 h | 1.12 → 1.12 vs 12.74 (96) | 1.12 → 1.12 vs 12.73 (91) | 1.14 → 1.14 vs 12.67 (73) | arima 96 |

Acceptance rule: no dataset worse than before by more than max(0.25 points, 5% relative) at 1, 6 or 24 h.
**It passes everywhere**; no cell is worse at all.

What the numbers show:
- **1 h is unchanged everywhere**, because the first hour is ARIMA's. On aws-nov24 that means it stays at 7.97
  against a 0.29 baseline: ARIMA is poor at 1 h on that clean step and this design keeps it.
- **6 h and 24 h improve on every real trace:** aws-nov24 72 h 14.24 → 3.59 and 27.14 → 6.15, Wikipedia 2.70 → 1.82
  and 3.54 → 2.13, Azure 1.06 → 0.85 and 1.17 → 0.99. Wikipedia and Azure are now below the baseline at every
  horizon. synthetic-spike improves at 6 h and 24 h; steady, cycle and growth are unchanged (ARIMA wins there).
- **aws-nov24 is still above the baseline** (3.59 vs 0.27 at 6 h). Its first 44 origins have under 27 h of stretch,
  so only arima-short runs there. On a perfectly repeating load the right answer is same-time-yesterday itself,
  so this run shows the safety net working, not forecasting skill beyond the baseline.
- At the 48 h window, one origin's ARIMA fit crashed; the crash guard rejected it and seasonal-naive answered.

Two variants were tried before this one. **Seasonal-naive picked alone by held-out MAPE** made Wikipedia 1 h
clearly worse (0.87 → 2.20). **The level-corrected seasonal-naive alone** made synthetic-spike 1 h worse
(23.72 → 26.19, by 2.47 points); a spike in the last hour inflates the level carried forward. Both failed the rule.

Daily Fourier terms: K stays 3. See `harmonics_sweep.md`: a larger K helps aws-nov24 and Wikipedia but makes
synthetic-spike clearly worse at every K tried (1 h: 24.61 at K=3, 26.69 at K=4, up to 32.12 at K=12), makes
steady, cycle and growth slightly worse, and crashed fits at K=4, 6 and 8 (none at K=3 in 3,186 fits).
