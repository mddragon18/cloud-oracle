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
| aws-nov24 | 48 h | 132 | 1h | 5.24 (0.59) | 1.03 vs 0.29 (n=95) | seasonal-naive 90, arima-short 42 |
| aws-nov24 | 48 h | 132 | 6h | 15.46 (0.58) | 1.34 vs 0.27 (n=85) | seasonal-naive 90, arima-short 42 |
| aws-nov24 | 48 h | 132 | 24h | 19.71 (0.55) | 4.14 vs 0.28 (n=49) | seasonal-naive 90, arima-short 42 |
| aws-nov24 | 72 h | 132 | 1h | 5.24 (0.59) | 1.03 vs 0.29 (n=95) | seasonal-naive 90, arima-short 42 |
| aws-nov24 | 72 h | 132 | 6h | 15.46 (0.58) | 1.34 vs 0.27 (n=85) | seasonal-naive 90, arima-short 42 |
| aws-nov24 | 72 h | 132 | 24h | 19.71 (0.55) | 4.14 vs 0.28 (n=49) | seasonal-naive 90, arima-short 42 |
| aws-nov7 | 72 h | 34 | 1h | 4.41 (3.69) | n/a | arima-short 34 |
| aws-nov7 | 72 h | 34 | 6h | 11.42 (8.14) | n/a | arima-short 34 |
| azure | 24 h | 168 | 1h | 0.92 (0.78) | 0.92 vs 1.01 (n=168) | arima-short 168 |
| azure | 24 h | 168 | 6h | 1.06 (0.93) | 1.06 vs 1.00 (n=163) | arima-short 168 |
| azure | 24 h | 168 | 24h | 1.19 (1.16) | 1.19 vs 1.01 (n=145) | arima-short 168 |
| azure | 48 h | 168 | 1h | 0.91 (0.79) | 0.91 vs 1.01 (n=168) | arima-short 168 |
| azure | 48 h | 168 | 6h | 1.07 (0.98) | 1.07 vs 1.00 (n=163) | arima-short 168 |
| azure | 48 h | 168 | 24h | 1.16 (1.12) | 1.16 vs 1.01 (n=145) | arima-short 168 |
| azure | 72 h | 168 | 1h | 0.99 (0.85) | 0.99 vs 1.01 (n=168) | seasonal-naive 117, arima 51 |
| azure | 72 h | 168 | 6h | 1.01 (0.93) | 1.01 vs 1.00 (n=163) | seasonal-naive 117, arima 51 |
| azure | 72 h | 168 | 24h | 1.08 (0.96) | 1.08 vs 1.01 (n=145) | seasonal-naive 117, arima 51 |
| azure | 168 h | 168 | 1h | 0.85 (0.80) | 0.85 vs 1.01 (n=168) | arima 166, naive 2 |
| azure | 168 h | 168 | 6h | 0.92 (0.83) | 0.92 vs 1.00 (n=163) | arima 166, naive 2 |
| azure | 168 h | 168 | 24h | 1.05 (1.00) | 1.05 vs 1.01 (n=145) | arima 166, naive 2 |
| wikipedia | 24 h | 168 | 1h | 1.30 (1.02) | 1.30 vs 3.07 (n=168) | arima-short 168 |
| wikipedia | 24 h | 168 | 6h | 8.29 (6.67) | 8.29 vs 3.00 (n=163) | arima-short 168 |
| wikipedia | 24 h | 168 | 24h | 13.69 (13.81) | 13.69 vs 2.99 (n=145) | arima-short 168 |
| wikipedia | 48 h | 168 | 1h | 1.27 (0.99) | 1.27 vs 3.07 (n=168) | arima-short 168 |
| wikipedia | 48 h | 168 | 6h | 7.91 (6.21) | 7.91 vs 3.00 (n=163) | arima-short 168 |
| wikipedia | 48 h | 168 | 24h | 13.16 (13.46) | 13.16 vs 2.99 (n=145) | arima-short 168 |
| wikipedia | 72 h | 168 | 1h | 2.20 (1.56) | 2.20 vs 2.29 (n=168) | seasonal-naive 158, arima 10 |
| wikipedia | 72 h | 168 | 6h | 2.29 (1.95) | 2.29 vs 2.24 (n=163) | seasonal-naive 158, arima 10 |
| wikipedia | 72 h | 168 | 24h | 2.41 (2.27) | 2.41 vs 2.27 (n=145) | seasonal-naive 158, arima 10 |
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

`forecast()` now also scores `seasonal-naive` (same time yesterday) on the held-out span ARIMA already uses (the
last day from 2 days of stretch; the last 3 h from 27 h) and keeps the lower MAPE. "Before" is the same code with
that candidate switched off, rerun on the same data and origins (so it can differ slightly from older tables
here). aws-nov7 was not re-run: its data is only in S3. In the table at the top, these rows are rerun with the
new code; the other rows (aws-nov7, and Wikipedia and Azure at 24, 48 and 168 h) are still from earlier code. Like-for-like MAPE %, before → after vs baseline (n):

| dataset | window | 1 h | 6 h | 24 h |
|---|---|---|---|---|
| aws-nov24 | 24 h | 7.92 → 7.92 vs 0.29 (95) | 21.97 → 21.97 vs 0.27 (85) | 27.42 → 27.42 vs 0.28 (49) |
| aws-nov24 | 48 h | 9.09 → 1.03 vs 0.29 (95) | 18.88 → 1.34 vs 0.27 (85) | 27.54 → 4.14 vs 0.28 (49) |
| aws-nov24 | 72 h | 7.97 → 1.03 vs 0.29 (95) | 14.24 → 1.34 vs 0.27 (85) | 27.14 → 4.14 vs 0.28 (49) |
| wikipedia | 72 h | **0.87 → 2.20** vs 2.29 (168) | 2.70 → 2.29 vs 2.24 (163) | 3.54 → 2.41 vs 2.27 (145) |
| azure | 72 h | 0.95 → 0.99 vs 1.01 (168) | 1.06 → 1.01 vs 1.00 (163) | 1.17 → 1.08 vs 1.01 (145) |

Origins each model won (after):

| dataset | window | seasonal-naive | arima | arima-short |
|---|---|---|---|---|
| aws-nov24 | 24 h | 0 | 0 | 132 |
| aws-nov24 | 48 h | 90 | 0 | 42 |
| aws-nov24 | 72 h | 90 | 0 | 42 |
| wikipedia | 72 h | 158 | 10 | 0 |
| azure | 72 h | 117 | 51 | 0 |

What the numbers show:
- **aws-nov24:** where seasonal-naive won (90 origins from 2026-11-25T05:00Z), it lands near the baseline: 0.53 vs
  0.30 at 1 h, 0.52 vs 0.28 at 6 h and 24 h. The first 42 origins have under 27 h of stretch, so only arima-short
  runs there (8.40 at 1 h); they keep the overall 72 h figures at 1.03, 1.34 and 4.14, not at 0.3. The 24 h window
  never reaches 27 h of stretch, so it is unchanged.
- **Wikipedia is clearly worse at 1 h: 0.87 → 2.20, worse by 1.33 points.** It is better at 6 h (2.70 → 2.29) and
  24 h (3.54 → 2.41). Azure is slightly worse at 1 h (0.95 → 0.99, by 0.04 points) and better at 6 h and 24 h.
  The selection scores each candidate over a whole held-out day, which favours same-time-yesterday, while
  ARIMA is the better 1 h forecaster on these traces. This fails the rule that no dataset gets clearly worse.
- **On a perfectly repeating load the selection collapses to same-time-yesterday.** So aws-nov24 shows the safety
  net working, not forecasting skill beyond the baseline: the winner is the baseline itself.

Daily Fourier terms: K stays 3. See `harmonics_sweep.md`: a larger K helps aws-nov24 and Wikipedia but makes
synthetic-spike clearly worse at every K tried (1 h: 24.61 at K=3, 26.69 at K=4, up to 32.12 at K=12), makes
steady, cycle and growth slightly worse, and crashed fits at K=4, 6 and 8 (none at K=3 in 3,186 fits).
