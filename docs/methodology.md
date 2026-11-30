# Methodology

Every number in the app is computed from the loaded data using the methods below. Thresholds are constants in the code, so results can be reproduced.

## 1. Data handling

**Required columns:** date, product ID, quantity. **Optional:** product name, category, store, region, sales amount, unit price, inventory level, lead time, promotion. Columns are suggested from their names and confirmed by the user.

| Step | Rule |
|---|---|
| Dates | Detected as day-first or month-first using *strict* parsing on both readings. Ambiguous files are flagged and the user can choose. Values that fail are re-read one at a time, which handles files mixing date-only and date-time values. Time zones are converted to plain local times. |
| Numbers | Accepts `1,200`-style thousands separators. Text that isn't a number is flagged, never silently set to zero. |
| Product IDs | Trimmed, upper-cased, and Excel's `.0` removed. Spelling variants such as `85123A` and `85123a` are reported and merged. |
| Missing date / product / quantity | Row excluded and counted. A missing quantity is **not** treated as zero. |
| Negative quantities | Treated as returns or cancellations. The user chooses to exclude them (forecast gross demand, the default) or keep them (net off against sales). |
| Exact duplicates | Reported. The user chooses whether to drop them. |
| Zero quantities | Kept, because a recorded zero is real demand information. |
| Missing category / store | Labelled "Unknown". Nothing is guessed. |
| Reconciliation | Raw units − units removed in each logged step must equal kept units, or processing stops. |

## 2. Exploratory analysis

- **Totals over time:** periods inside the data range with no sales count as **0** demand. Weeks run Monday to Sunday. An **incomplete final period** is left off trend charts, so a half-finished week doesn't look like a sudden drop.
- **Growth KPI:** the last 28 days vs the previous 28. It's undefined, and not shown, when the earlier total is zero.
- **Unusual periods:** robust z = 0.6745 × (value − centred rolling median) ÷ MAD, flagged when |z| > 3.5. Flagged only, never removed.
- **Day-of-week and month profiles:** the average per weekday or month, divided by the overall average.
- **Product seasonality:** ratio-to-moving-average. Each month is divided by a centred 2×12 moving average, then averaged by calendar month and scaled to average 1. Needs 24 complete months. Removing the trend first stops growth from creating a fake late-year "peak".
- **Demand classes (Syntetos–Boylan):**
  - ADI is the average number of periods between sales. CV² is the squared coefficient of variation of the non-zero sale sizes.
  - **Smooth:** ADI < 1.32 and CV² < 0.49.
  - **Erratic:** ADI < 1.32 and CV² ≥ 0.49.
  - **Intermittent:** ADI ≥ 1.32 and CV² < 0.49.
  - **Lumpy:** ADI ≥ 1.32 and CV² ≥ 0.49.
- **Trend label:** a linear fit to weekly demand. It's labelled *Increasing* or *Decreasing* only if p < 0.05 **and** the fitted change is at least ±20% of the mean. Otherwise it's *Stable*.
- **A product's series starts at its first sale.** Earlier periods aren't zero demand, because the product didn't exist yet.

## 3. Forecasting

Each forecast uses one product's regular series at daily, weekly or monthly granularity.

| Model | Forecast | Prediction interval |
|---|---|---|
| Naive | last value | — |
| Seasonal naive | the value one season earlier (7 days, 52 weeks, 12 months) | — |
| Moving average | mean of the last *k*. *k* is chosen on training data only, by the rolling one-step error. | — |
| ETS | Additive-error exponential smoothing: simple, damped trend, or seasonal (season ≤ 24). The form is chosen by AICc. | **Yes:** 80% from 2,000 simulated paths |
| Croston | Smooths the non-zero order size *z* and the interval *p* between orders, updated only when demand occurs. Forecast = *z / p* (a flat rate). | — |
| SBA | Croston × (1 − α/2), the Syntetos–Boylan correction for Croston's upward bias | — |
| TSB | Smooths the probability of demand *d* every period and the size *z* when demand occurs. Forecast = *d · z*; it decays during long runs of zeros. | — |
| Ridge regression | Trend, calendar terms (weekday dummies or yearly Fourier terms), lags 1, 2 and the season, a rolling mean. Forecasts are recursive. | — |
| Random forest (optional) | The same features as ridge | — |
| **Combination (default)** | Equal-weight average of naive, moving average and ETS | — |

**ETS equations** (additive error):

```
ŷ_t = l_{t-1} + φ·b_{t-1} + s_{t-m}       e_t = y_t − ŷ_t
l_t = l_{t-1} + φ·b_{t-1} + α·e_t
b_t = φ·b_{t-1} + β·e_t
s_t = s_{t-m} + γ·e_t
```

Parameters and initial states are estimated by minimising the sum of squared one-step errors (L-BFGS-B), with β ≤ α, γ ≤ 1 − α and φ ∈ [0.80, 0.98].

**Intermittent-demand equations** (q = periods since the last demand):

```
Croston / SBA, only when y_t > 0:   z ← z + α(y_t − z)      p ← p + α(q − p)
                                     forecast = c · z / p,   c = 1 (Croston) or 1 − α/2 (SBA)
TSB, every period:                   d ← d + β(1[y_t > 0] − d)
                     when y_t > 0:   z ← z + α(y_t − z)      forecast = d · z
```

They start from the first demand. α ∈ {0.05, 0.1, 0.2, 0.3} and β ∈ {0.02, 0.05, 0.1, 0.2} are chosen on the training data only, by the mean squared one-step error. These methods forecast the average demand per period, not which period the next order falls in.

**Rules shared by all models:**
- Forecasts are clipped at zero.
- `predict()` before `fit()` raises an error.
- Seeds are fixed, so results are reproducible.
- No regression feature at time *t* uses data from *t* or later.

### Validation

- **Rolling-origin backtest** with *k* folds (3 by default) of *h* periods. Fold *i* trains on everything before its cutoff and is tested on the next *h* periods. Models are re-fitted in every fold, and the data is never shuffled.
- **The number of folds adapts** to the history available. Models needing more history than a fold provides are skipped and reported.
- **Leakage test:** every value after the first cutoff is replaced with 10⁹. Fold-1 forecasts must stay the same for every model.

### Metrics

| Metric | Definition | Note |
|---|---|---|
| MAE | mean \|error\| | in units |
| RMSE | √mean error² | punishes large misses more |
| **WAPE** | Σ\|error\| ÷ Σ\|actual\| | the main ranking metric; undefined when all actuals are 0 |
| MAPE | mean \|error\| ÷ \|actual\| over **non-zero** actuals | the number of excluded zero periods is reported |
| MASE | MAE ÷ in-sample naive MAE | < 1 means better than naive |
| Bias | Σ(forecast − actual) ÷ Σ\|actual\| | > 0 means over-forecasting |

### Strategy

- **Combination (default):** chosen from evidence ([model evaluation](model_evaluation.md)). Picking a "best" model per product overfits short backtests.
- **Best backtest model:** the lowest pooled WAPE. A simpler model within 2% is preferred. If WAPE is undefined for every model, models are ranked by MAE, and the page says so.

The chosen model is then **re-fitted on the full history** to produce the forecast.

## 4. Inventory planning

With L = lead time in days, R = review period in days, z = normal quantile of the service level, and σ = **RMSE of the recommended model's backtest errors** per period:

```
Lead-time demand   LTD = sum of the daily forecast over L days        (months use their real length)
σ over L           σ_L = σ × √(L ÷ days per period)
Safety stock       SS  = z × σ_L
Reorder point      ROP = LTD + SS
Order-up-to        OUT = forecast demand over L + R + z × σ × √((L+R) ÷ days per period)
Suggested order    OUT − (stock + on order), when stock + on order ≤ ROP; rounded up to the pack size, at least the MOQ
Days of cover      stock ÷ average daily forecast demand
Stockout risk      P(demand over L > stock + on order), normal approximation; not shown for intermittent/lumpy demand
Status             Stockout likely (position < LTD) · Reorder now (≤ ROP) · Overstock (cover > threshold) · Healthy
```

**Assumptions:**
- fixed lead time
- forecast errors roughly normal and independent between periods
- periodic review
- costs not optimised

Stock levels come from mapped columns, or are entered by the user. They are never estimated.

## 5. Reporting

- **Content and rendering are separate.** Report content is gathered from computed results, and a section is included only when its inputs exist.
- **PDF:** text is made safe for the built-in Helvetica font.
- **CSV:** text cells starting with `= + - @` are neutralised to prevent spreadsheet formula injection.
