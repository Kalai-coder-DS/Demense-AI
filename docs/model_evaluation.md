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
  - Croston, SBA and TSB intermittent-demand methods (added in v1.3; see below)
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
| Weekly, 12-week horizon | 0.481 | 0.438, beats naive on 56% | **0.420, beats naive on 72%** |
| Weekly, 8-week horizon | 0.462 | 0.478, beats naive on 46% | **0.447, beats naive on 64%** |
| Monthly, 3-month horizon | 0.354 | 0.356, beats naive on 36% | **0.327, beats naive on 56%** |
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

*Per-product best* now picks from 9 candidate models, including the three intermittent methods.

## Intermittent-demand methods (v1.3)

Croston, SBA and TSB are designed for products that sell only in some periods. They were added as candidate models and tested with the same untouched-final-fold method.

**Two metrics.** WAPE is the main metric, but for products that rarely sell it rewards forecasting zero: a zero forecast scores exactly 1.0. These methods forecast the *average* rate, which is what stock planning needs. So results also report **scaled RMSE**: the RMSE divided by the product's mean demand before the final fold. Lower is better for both.

**Median on the last fold, 50 products (WAPE · scaled RMSE):**

| Setting | Combination (default) | SBA | TSB |
|---|---|---|---|
| Weekly, 12-week horizon | **0.420 · 0.558** | 0.437 · 0.561 | 0.441 · 0.562 |
| Weekly, 8-week horizon | 0.447 · **0.548** | 0.446 · 0.549 | **0.431** · 0.560 |
| Monthly, 3-month horizon | 0.327 · **0.371** | **0.296** · 0.382 | 0.321 · **0.371** |
| Daily, 28-day horizon | **0.770 · 1.244** | 0.830 · 1.265 | 0.834 · 1.264 |
| Daily, *lumpy products only* (29) | **0.866** · 1.565 | 0.889 · 1.496 | 0.902 · **1.492** |

The combination beat naive on 72%, 64%, 56% and 82% of products in the four settings; SBA on 62%, 54%, 64% and 58%.

**Findings**

1. **No consistent winner, so the default stays the combination.**
   - The combination had the lowest scaled RMSE in every all-product setting (tied with TSB monthly) and beat naive most often.
   - SBA or TSB had the lowest median WAPE in two settings.
   - Switching the default after seeing these results would be choosing on the test data.
2. **On lumpy products the methods do what they are designed for.**
   - On the 29 lumpy daily products, SBA and TSB had a lower scaled RMSE than the combination (≈ 1.49 vs 1.57): they estimate the average rate better.
   - Their WAPE was slightly worse, because WAPE favours forecasting less.
   - Which matters more depends on the use. For stock planning the average rate matters, so for very lumpy products it is worth comparing them in the leaderboard.
3. **The sample is not a fair test of these methods, so they were also tested on real slow movers.**
   - The sample contains the 50 products sold on the *most* days. At weekly and monthly level none of them is intermittent (Syntetos–Boylan); only daily demand is lumpy.
   - So the script was run on slow movers from the **full Online Retail II file**: products sold in fewer than 1 in 4 weeks, with at least 8 weeks of sales. 52 products could be evaluated, all intermittent (21) or lumpy (31). Weekly, 12-week horizon, last fold:

     | Strategy | Median WAPE | Beats naive on | Median scaled RMSE |
     |---|---|---|---|
     | Naive | 1.000 | — | 2.520 |
     | Per-product best | 1.000 | 0% | 2.520 |
     | Combination (default) | 1.262 | 6% | 2.403 |
     | **SBA** | 1.692 | 6% | **2.343** |
     | TSB | 1.318 | 4% | 2.352 |

   - **On scaled RMSE, SBA and TSB were best**: about 7% lower than naive and 2–3% lower than the combination. They estimate the average demand rate best, which is what stock planning needs.
   - **On WAPE, naive "won" with exactly 1.000**: for these products it mostly forecasts zero. That is useless for stock planning, so WAPE alone is the wrong metric for slow movers.
   - **Per-product selection by WAPE picked naive-like forecasts everywhere** (identical to naive). This is another reason the default is not "best per product".
   - The gain over the combination is real but small. The default stays the combination, and the leaderboard shows SBA and TSB for every product.
4. **Simulated slow movers** (40 products selling on 2–5% of days, a check of behaviour, not a business result):
   - On WAPE, naive looked best (1.00), because it mostly forecasts zero.
   - On scaled RMSE, SBA was best (1.86), then the combination (1.93), with naive last (2.26).
   - Per-product selection by WAPE was worst on scaled RMSE (2.76), because it tends to pick near-zero forecasts.
5. **More candidates make per-product selection worse.**
   - With three more models to choose from, the per-product "best" got worse on unseen data in three of four settings (for example weekly 8: 0.455 → 0.478).
   - This repeats the earlier finding: with short backtests, picking among many models mostly picks noise.
6. **The methods behave as the literature says** (unit tests on simulated data):
   - SBA removes most of Croston's upward bias.
   - TSB lowers its forecast when a product stops selling, while Croston keeps forecasting the old rate.
   - Both are far more accurate than naive on truly intermittent demand.

## Reproduce

```bash
python scripts/run_backtest.py                      # weekly, 12-week horizon
python scripts/run_backtest.py --freq W --horizon 8
python scripts/run_backtest.py --freq M --horizon 3
python scripts/run_backtest.py --freq D --horizon 28
python scripts/run_backtest.py --with-rf            # include random forest

# slow movers from the full Online Retail II file (put it in data/raw/ first)
python scripts/run_backtest.py --input data/raw/online_retail_II.xlsx --select slow --n 100
```

Per-product results are written to `data/processed/` (git-ignored). Results are deterministic, because random seeds are fixed in `demandsense/config.py`.
