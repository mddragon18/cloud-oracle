# Daily Fourier terms (K) for the full-ARIMA path

Walk-forward, window 72 h, origin every 30 min, scored only on origins that took the full `arima`
path. MAPE % of the forecast vs same time yesterday on the same origins (n). Seconds per fit with
one BLAS thread, as on Lambda. Reproduce with `forecasting/experiments/harmonics_sweep.py`.

| dataset | K | origins | 1 h: model vs baseline (n) | 6 h | 24 h | s per fit | failed fits |
|---|---|---|---|---|---|---|---|
| aws-nov24 | 3 | 48 | 6.28 vs 0.33 (47) | 6.95 vs 0.29 (37) | 7.78 vs 0.36 (1) | 0.772 | 0 of 96 |
| aws-nov24 | 4 | 48 | 6.32 vs 0.33 (47) | 7.16 vs 0.29 (37) | 7.46 vs 0.36 (1) | 0.785 | 0 of 96 |
| aws-nov24 | 6 | 47 | 4.84 vs 0.33 (46) | 5.33 vs 0.28 (36) | 5.58 vs 0.36 (1) | 1.107 | 1 of 96 |
| aws-nov24 | 8 | 47 | 4.29 vs 0.33 (46) | 4.37 vs 0.29 (36) | 4.55 vs 0.36 (1) | 1.138 | 1 of 96 |
| aws-nov24 | 12 | 48 | 3.62 vs 0.33 (47) | 3.32 vs 0.29 (37) | 3.31 vs 0.36 (1) | 1.523 | 0 of 96 |
| azure | 3 | 575 | 0.92 vs 1.01 (574) | 1.03 vs 1.01 (564) | 1.14 vs 1.02 (528) | 0.617 | 0 of 1150 |
| azure | 4 | 573 | 0.92 vs 1.01 (572) | 1.03 vs 1.01 (562) | 1.14 vs 1.02 (526) | 0.747 | 0 of 1150 |
| azure | 6 | 575 | 0.93 vs 1.01 (574) | 1.04 vs 1.01 (564) | 1.14 vs 1.02 (528) | 1.219 | 0 of 1150 |
| azure | 8 | 575 | 0.94 vs 1.01 (574) | 1.04 vs 1.01 (564) | 1.15 vs 1.02 (528) | 1.553 | 0 of 1150 |
| azure | 12 | 574 | 0.96 vs 1.01 (573) | 1.05 vs 1.01 (563) | 1.15 vs 1.02 (527) | 1.329 | 0 of 1150 |
| synthetic-cycle | 3 | 95 | 1.06 vs 1.44 (94) | 1.01 vs 1.46 (84) | 0.98 vs 1.43 (48) | 0.543 | 0 of 190 |
| synthetic-cycle | 4 | 95 | 1.08 vs 1.44 (94) | 1.02 vs 1.46 (84) | 1.00 vs 1.43 (48) | 0.636 | 1 of 190 |
| synthetic-cycle | 6 | 95 | 1.08 vs 1.44 (94) | 1.04 vs 1.46 (84) | 1.04 vs 1.43 (48) | 0.682 | 0 of 190 |
| synthetic-cycle | 8 | 95 | 1.10 vs 1.44 (94) | 1.06 vs 1.46 (84) | 1.06 vs 1.43 (48) | 0.86 | 0 of 190 |
| synthetic-cycle | 12 | 95 | 1.12 vs 1.44 (94) | 1.08 vs 1.46 (84) | 1.06 vs 1.43 (48) | 1.328 | 0 of 190 |
| synthetic-growth | 3 | 95 | 1.00 vs 16.90 (94) | 0.97 vs 16.90 (84) | 0.95 vs 16.89 (48) | 0.492 | 0 of 190 |
| synthetic-growth | 4 | 95 | 1.00 vs 16.90 (94) | 0.97 vs 16.90 (84) | 0.96 vs 16.89 (48) | 0.632 | 0 of 190 |
| synthetic-growth | 6 | 95 | 1.05 vs 16.90 (94) | 1.01 vs 16.90 (84) | 1.00 vs 16.89 (48) | 0.716 | 0 of 190 |
| synthetic-growth | 8 | 95 | 1.05 vs 16.90 (94) | 1.02 vs 16.90 (84) | 1.02 vs 16.89 (48) | 0.956 | 0 of 190 |
| synthetic-growth | 12 | 95 | 1.06 vs 16.90 (94) | 1.03 vs 16.90 (84) | 1.02 vs 16.89 (48) | 1.222 | 0 of 190 |
| synthetic-spike | 3 | 95 | 24.61 vs 22.54 (94) | 30.06 vs 25.09 (84) | 30.44 vs 25.01 (48) | 0.404 | 0 of 190 |
| synthetic-spike | 4 | 95 | 26.69 vs 22.54 (94) | 31.46 vs 25.09 (84) | 32.76 vs 25.01 (48) | 0.559 | 0 of 190 |
| synthetic-spike | 6 | 95 | 30.20 vs 22.54 (94) | 35.49 vs 25.09 (84) | 36.07 vs 25.01 (48) | 0.601 | 0 of 190 |
| synthetic-spike | 8 | 95 | 30.98 vs 22.54 (94) | 37.33 vs 25.09 (84) | 38.03 vs 25.01 (48) | 0.787 | 0 of 190 |
| synthetic-spike | 12 | 95 | 32.12 vs 22.54 (94) | 36.80 vs 25.09 (84) | 38.35 vs 25.01 (48) | 1.039 | 0 of 190 |
| synthetic-steady | 3 | 95 | 1.00 vs 1.44 (94) | 0.98 vs 1.45 (84) | 0.96 vs 1.42 (48) | 0.472 | 0 of 190 |
| synthetic-steady | 4 | 95 | 1.02 vs 1.44 (94) | 0.98 vs 1.45 (84) | 0.97 vs 1.42 (48) | 0.646 | 0 of 190 |
| synthetic-steady | 6 | 95 | 1.07 vs 1.44 (94) | 1.04 vs 1.45 (84) | 1.04 vs 1.42 (48) | 0.695 | 0 of 190 |
| synthetic-steady | 8 | 95 | 1.08 vs 1.44 (94) | 1.06 vs 1.45 (84) | 1.06 vs 1.42 (48) | 0.917 | 0 of 190 |
| synthetic-steady | 12 | 95 | 1.09 vs 1.44 (94) | 1.07 vs 1.45 (84) | 1.06 vs 1.42 (48) | 1.365 | 0 of 190 |
| wikipedia | 3 | 575 | 0.90 vs 3.11 (574) | 3.20 vs 3.11 (564) | 4.16 vs 3.02 (528) | 0.651 | 0 of 1150 |
| wikipedia | 4 | 575 | 0.79 vs 3.11 (574) | 2.54 vs 3.11 (564) | 3.50 vs 3.02 (528) | 0.917 | 0 of 1150 |
| wikipedia | 6 | 575 | 0.73 vs 3.11 (574) | 2.44 vs 3.11 (564) | 3.48 vs 3.02 (528) | 1.487 | 0 of 1150 |
| wikipedia | 8 | 575 | 0.75 vs 3.11 (574) | 2.45 vs 3.11 (564) | 3.49 vs 3.02 (528) | 1.781 | 0 of 1150 |
| wikipedia | 12 | 575 | 0.77 vs 3.11 (574) | 2.46 vs 3.11 (564) | 3.48 vs 3.02 (528) | 0.95 | 0 of 1150 |
