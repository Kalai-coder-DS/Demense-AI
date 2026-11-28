# Forecast model evaluation

How DemandSense AI's default forecasting strategy was chosen, and how to reproduce it.

## Data

- **Dataset:** UCI Online Retail II sample. These are the 50 products sold on the most days, with real transactions Dec 2009 – Dec 2011 (see `data/sample/README.md`).
- **Cleaning:** app defaults. Exact duplicates are dropped, returns (negative quantities) are excluded, and unit totals are reconciled.
- **Weekly patterns:** 26 products are *smooth* and 24 are *erratic* (Syntetos–Boylan). Large wholesale orders make demand noisy.

## Method

- **Backtest:** rolling-origin with 3 folds. Each fold trains on all history before a cutoff and forecasts the next *h* periods. Models are re-fitted in every fold, and the data is never shuffled.
- **Candidates:**
  - Naive
  - Seasonal naive
  - Moving average (window chosen on training data)
  - ETS (simple or damped trend; seasonal when the season is ≤ 24 periods; chosen by AICc)
  - Ridge regression on trend, calendar, lag and rolling-mean features (recursive forecasts)
  - Random forest (optional)
  - Combination: equal-weight average of naive, moving average and ETS
- **Metric:** WAPE = Σ|error| / Σ|actual|. The median is reported across products.

### Why a separate "last fold" check

The leaderboard WAPE of whichever model wins is **optimistic**, because the same folds are used both to pick the model and to score it.

To get an honest number, the model is picked using folds 1–2 only and scored on fold 3, which played no part in any choice.

## Results (median WAPE on the last fold, 50 products)

| Setting | Naive | Per-product best (chosen on folds 1–2) | **Combination (fixed)** |
|---|---|---|---|
| Weekly, 12-week horizon | 0.481 | 0.434, beats naive on 54% | **0.420, beats naive on 72%** |
| Weekly, 8-week horizon | 0.462 | 0.455, beats naive on 48% | **0.447, beats naive on 64%** |
| Monthly, 3-month horizon | 0.354 | 0.336, beats naive on 46% | **0.327, beats naive on 56%** |
| Daily, 28-day horizon | 0.889 | 0.800, beats naive on 72% | **0.770, beats naive on 82%** |

## Findings

1. **Picking a "best" model per product overfits short backtests.**
   - With 2–3 folds per product, the winner is partly whichever model got lucky.
   - On unseen data, it beat naive on only about half of the products in three of the four settings.
2. **A simple forecast combination is more robust.**
   - Averaging naive, moving average and ETS had the lowest median WAPE in every setting.
   - It also beat naive most consistently. This matches a long-standing result from the M forecasting competitions.
3. **How the combination was chosen, and how it was checked.**
   - Several averages were compared on the weekly 12-week final fold. The *simplest* standard trio, with no machine learning, was chosen on principle rather than by taking the top score.
   - It was then checked on three settings not used in that comparison (weekly 8, monthly 3, daily 28).
4. **ETS alone has a slightly lower *mean* WAPE than the combination.**
   - Naive's occasional very large misses pull the combination's average up.
   - Both are reasonable defaults, and the app lets users switch strategy.
5. **Machine learning did not help much on this data.**
   - Ridge regression and random forest gain little, because each product has only about 2 years of noisy weekly history.
   - Random forest also cannot extrapolate trends.
6. **Expect large errors.**
   - Forecast errors of 40–50% of weekly volume are typical for this wholesale data.
   - Forecasts are planning aids, and inventory buffers in Phase 6 must reflect that uncertainty.

## Reproduce

```bash
python scripts/run_backtest.py                      # weekly, 12-week horizon
python scripts/run_backtest.py --freq W --horizon 8
python scripts/run_backtest.py --freq M --horizon 3
python scripts/run_backtest.py --freq D --horizon 28
python scripts/run_backtest.py --with-rf            # include random forest
```

Per-product results are written to `data/processed/` (git-ignored). Results are deterministic, because random seeds are fixed in `demandsense/config.py`.
