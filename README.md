# DemandSense AI

**Intelligent Demand Forecasting & Inventory Analytics Platform**

DemandSense AI turns historical sales data into validated datasets, exploratory insights, backtested demand forecasts and inventory planning suggestions, all in a warm, minimal analytics dashboard.

> **Status:** Phase 9 of 10 complete (testing and performance). Pages for modules not yet built state which phase delivers them and show no numbers until then.

---

## Why this project

Businesses must decide how much stock to order before they know what customers will buy. Ordering too little loses sales; ordering too much ties up cash. DemandSense AI reproduces the real planning workflow (clean → analyse → forecast → plan stock → review accuracy) with correct time-series methodology:

- chronological, rolling-origin backtesting (no random splits, no leakage)
- simple baselines always compared against more complex models
- forecast intervals shown only where the model genuinely supports them
- every data-cleaning step logged; nothing deleted silently

## Planned features

| Module | What it does | Phase |
|---|---|---|
| Data | CSV/Excel upload, column mapping, validation report, logged cleaning | 2 |
| Explore | Trends, seasonality, distributions, outliers, category/location views | 3 |
| Overview | Data-driven KPIs and products needing attention | 3 |
| Forecast | Naive, seasonal naive, moving average, exponential smoothing, regression | 4–5 |
| Evaluation | MAE, RMSE, WAPE, MAPE (where valid) on held-out data | 5 |
| Inventory | Safety stock, reorder point, days of cover, stock-risk flags | 6 |
| Products | Trend, variability and demand-pattern classification | 7 |
| Reports | CSV and PDF exports | 7 |

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| Core logic | Python, pandas, NumPy | Standard data-science tooling; UI-independent package |
| Models | statsmodels, scikit-learn | Exponential smoothing with intervals; interpretable regression |
| UI | Streamlit + Plotly | Fast, interactive, Python-native dashboard |
| Quality | pytest, ruff, GitHub Actions CI | Every push is linted and tested automatically |

## Design system

Warm ivory canvas, white rounded cards, tinted icon chips, KPI cards with smooth sparklines and rounded ▲/▼ change pills, pill-shaped ranked bars, calm tables with status pills, and one shared Plotly style (smooth lines, rounded bars, thin donuts). Components live in `ui/html.py` (pure HTML builders, unit-tested) and `ui/charts.py`; styles in `ui/styles.py`.

## Architecture

```
demandsense-ai/
├── app.py              # entry point: theme, state, navigation
├── views/              # one file per page (UI only)
├── ui/                 # theme, reusable components, session state, page registry
├── demandsense/        # all business logic (never imports Streamlit)
│   ├── ingestion/  validation/  processing/  analysis/
│   ├── forecasting/  evaluation/  inventory/  reporting/
│   ├── config.py  exceptions.py  logging_config.py
├── data/sample/        # small committed sample (Phase 2)
├── tests/              # unit/ and ui/ (Streamlit AppTest)
└── .github/workflows/  # CI
```

The core rule: **`demandsense/` never imports Streamlit.** All logic is unit-testable and could be served by a notebook, a script or an API without changes. A test enforces this rule.

## Getting started

Requires Python 3.11 or 3.12. No GPU needed.

```bash
git clone https://github.com/<your-username>/demandsense-ai.git
cd demandsense-ai

python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

pip install -r requirements-dev.txt
streamlit run app.py
```

The app opens at http://localhost:8501.

## Data workflow (Phase 2)

1. **Load** a CSV or Excel file (max 50 MB), or the bundled sample. Encoding (UTF-8 / Windows-1252) and delimiter (`,` `;` tab `|`) are detected automatically.
2. **Preview** rows, column types, missing values and duplicates.
3. **Map columns** to roles. Only *Date*, *Product ID* and *Quantity* are required; optional roles (price, sales, category, store, region, inventory, lead time, promotion) unlock extra features. Columns are suggested from their names, and the user confirms them. The date format can be detected automatically or set to day-first or month-first, and ambiguous dates are flagged.
4. **Validation report** before anything changes: missing or unparseable dates, future dates, missing or inconsistent product IDs (e.g. `85123A` vs `85123a`), missing or non-numeric quantities, negative quantities (returns), zero quantities, exact duplicates, repeated product-date rows, invalid optional values.
5. **Clean & process** with user-chosen options (drop duplicates? exclude or net returns?). Every step is logged with rows and units removed, and the totals must reconcile: *raw units − removed units = kept units*.
6. **Filter & aggregate** by date range, product, category or store into daily, weekly (Mon–Sun) or monthly demand.

The raw upload is never modified; cleaning works on a separate standardised copy holding only the mapped columns.

## Exploratory analysis (Phase 3)

**Overview** shows KPIs computed from the data, with sparklines and ▲/▼ change pills. The pills compare the last 28 days with the 28 days before. The page also has the weekly trend with a 4-week moving average, top products, demand-pattern mix, and a list of products needing attention.

**Explore** (filter by granularity, date range, products):

| View | Method |
|---|---|
| Trends | Total demand over the full calendar (periods with no sales = 0), trailing moving average, year-over-year lines |
| Breakdown | Units and share by product / category / store / region; Pareto concentration (products making up 80% of units) |
| Distribution & outliers | Histogram and summary statistics. Unusual periods are found with a robust z-score: value minus the centred rolling median, scaled by the median absolute deviation, flagged when \|z\| > 3.5. They are flagged only, never removed. |
| Seasonality | Day-of-week and month-of-year averages indexed to the overall mean; warns when only one year is available |
| Product patterns | Syntetos–Boylan classes from ADI (avg periods between sales) and CV² of non-zero sales: Smooth / Erratic / Intermittent / Lumpy. Trend is a linear fit, labelled only if p < 0.05 **and** the change is at least ±20% of the mean. |
| Promotions | Average units on promotion vs non-promotion product-days (descriptive, not causal), only if a promotion column is mapped |

Design choices worth noting:
- A product's series starts at its **first sale**, because zeros before launch aren't real demand. Zeros after its last sale are kept, because a product that stopped selling has zero demand.
- An **incomplete final week/month** is left off trend charts so it doesn't look like a sudden drop.
- Every chart caption is generated from the computed numbers, not written by hand.

## Forecasting engine (Phase 4)

Per product: prepare a regular series → backtest every candidate model → choose → re-fit on the full history → forecast.

- **Series preparation:**
  - The series starts at the product's first sale, and later periods with no sales count as 0.
  - An incomplete final period is dropped.
  - Too little history raises a clear error.
- **Models:** naive, seasonal naive, moving average, ETS (written out explicitly with AICc model choice and simulated 80% prediction intervals), ridge regression, random forest (optional), and a **combination** (average of naive, moving average and ETS).
- **Validation:**
  - Rolling-origin backtest: chronological and never shuffled, re-fitted in each fold.
  - A test *poisons* all data after the first cutoff and checks that fold-1 forecasts don't change. That proves no future leakage, for every model.
- **Metrics:** MAE, RMSE, WAPE (primary), MAPE (non-zero actuals only, with the excluded count reported), MASE and bias.
- **Default strategy: the combination.**
  - On the real sample, picking a "best" model per product overfit the short backtest. On unseen data it beat naive on only 46–72% of products.
  - The combination beat naive on 56–82%, and had the lowest median error in all four tested settings.
  - Full write-up: [`docs/model_evaluation.md`](docs/model_evaluation.md). The "best model" strategy is still available.
- Forecasts are clipped at zero, and only ETS shows prediction intervals. No interval is shown for models that cannot justify one.

## Forecast & Evaluation pages (Phase 5)

**Forecast:**
- **Inputs:** pick a product (largest first), granularity, horizon, strategy (combination or best backtest model) and, optionally, a store.
- **Model comparison:** look at any evaluated model's forecast. Switching strategy or model never re-runs the backtest; only the final refit runs.
- **KPI cards:** model, forecast total vs the last equal period, backtest WAPE and bias.
- **Chart:** history, forecast, the 80% prediction interval (ETS only, labelled), and the backtest predictions.
- **Explanation:** a plain-English *Why this forecast* section, with warnings when relevant.
- **Outputs:** the forecast table with CSV download, and the model leaderboard.

**Evaluation:**
- **This product:** the full leaderboard, actual vs predicted per fold, per-fold errors, an error-by-fold chart for every model, and limitations computed from the run (few folds, high WAPE, MAPE exclusions, bias, MASE ≥ 1).
- **All products:** backtests the top-N products with a progress bar. It compares naive, per-product best and the combination on the **untouched final fold**, the same method as `scripts/run_backtest.py`, and offers a CSV download.

CSV downloads are protected against spreadsheet formula injection: text cells starting with `= + - @` are neutralised.

## Global filters

A **Filters** panel in the sidebar covers the date range, products, and country/region, category and store when those columns are mapped. It applies to Overview, Explore, Forecast, Evaluation and Inventory.
- Each page shows a *Filtered: …* note when filters are active.
- Cached results are keyed on the live filters, so a filtered view never shows unfiltered numbers.
- Loading a new dataset resets the filters.

## Inventory intelligence (Phase 6)

**Inputs:**
- Current stock and lead time come from mapped columns if present. Otherwise the user enters them; **nothing is assumed**.
- Policy settings: service level, review period, overstock threshold, MOQ and pack size.

| Quantity | Formula |
|---|---|
| Lead-time demand (LTD) | Sum of the daily forecast over the lead time *L* (months use their real length) |
| Forecast error σ | RMSE of the recommended model's **out-of-sample backtest errors** per period |
| Safety stock | *z* × σ × √(L ÷ days per period), where *z* = normal quantile of the service level |
| Reorder point | LTD + safety stock |
| Order-up-to | Expected demand over *L + R* + *z* × σ × √((L+R) ÷ days per period) |
| Suggested order | Order-up-to − (stock + on order), when that position is ≤ the reorder point; rounded up to the pack size and at least the MOQ |
| Stockout risk | P(lead-time demand > stock + on order) under a normal approximation. **Not shown for intermittent/lumpy demand.** |
| Status | Stockout likely (position < LTD) · Reorder now (≤ ROP) · Overstock (cover > threshold) · Healthy |

**Single product view:** KPIs, the projected stock without new orders (with an uncertainty band, the reorder point and safety-stock lines), a recommendation in plain English, and the full calculation breakdown.

**All products view:** an editable stock table with a progress bar, status counts, a plan table with pills, and a CSV download.

Assumptions are listed on the page:
- fixed lead time
- roughly normal, independent errors
- periodic review
- costs are not optimised

All outputs are planning suggestions.

## Product intelligence and reports (Phase 7)

**Products page:**
- **Product profile:**
  - KPIs: units and share, trend with the last 12 weeks vs the 12 before, variability (CV), demand pattern.
  - Weekly history with a 12-week forecast.
  - A seasonal index by month.
  - Insights generated from the numbers: trend, variability, intermittency, recent change (noted as *partly seasonal* when the window holds the product's usual peak or low month), seasonal peak, and the forecast vs recent demand.
- **Compare products:** 2–4 products, in absolute units or indexed to each product's own average, with a side-by-side table.

**Seasonality method:** ratio-to-moving-average. Each month is divided by a centred 2×12 moving average before averaging by calendar month, so growth or decline isn't mistaken for seasonality. A test covers a growing series with a June peak.

**Reports page:**
- **PDF:** the user picks sections. A section is only available when its results exist: dataset, data quality and cleaning log, historical demand with chart, forecast and model evaluation, product insights, inventory plan. Built with reportlab (pure Python), with charts and tables, and the active filters listed on the first page.
- **CSV exports:** cleaned data, weekly demand by product, product patterns, validation findings, cleaning log, forecast, leaderboard and inventory plan. All are protected against formula injection.

## UI/UX polish and integration (Phase 8)

- **Consistent structure:** every page has an eyebrow, a title and a summary from one page registry. Analysis pages share one empty state (`require_dataset`) and respect the global filters. Static tests enforce all of this for every page.
- **Friendly errors:** unexpected errors show a short message with the details in an expander, and are logged. Streamlit's own page-flow signals pass through untouched.
- **Navigation:** *Next steps* links appear after processing data and on the Overview. The sidebar shows the dataset's rows, date range and number of active filters.
- **Feedback:** spinners on the first heavy calculations, readable table headers, and a confirmation when a PDF is ready.
- **Layout:** KPI cards in a row are equal height with aligned footers. On screens narrower than 768 px, spacing and type shrink and tables scroll sideways instead of squashing columns. Checked in headless Chrome at 1300 px and 420 px.
- **Integration test:** one session goes from upload to mapping, validation, processing, every page and the PDF.

## Testing and performance (Phase 9)

- **The whole pipeline on 1,000,000 rows and 4,000 products takes about 6.5 s** on a 2-core machine (load → clean → analyse → forecast → plan → PDF), with at most about 140 MB of extra memory per stage.
- **Measured optimisations, with results confirmed identical on the real sample:**
  - calamine for Excel: 3.7× faster.
  - Cleaning each distinct ID once: 3× faster standardisation.
  - Decoding CSVs while parsing: load memory down from 403 to 121 MB.
- **Tests:**
  - 232 everyday tests, plus page and integration tests on any machine with Streamlit.
  - 52 opt-in performance and randomised robustness tests (`pytest -m perf`).
  - Randomised and edge-case tests found and fixed two crashes.
- Details, the reference benchmark and how to run everything: [`docs/testing.md`](docs/testing.md).

## Sample dataset

The app's sample is a subset of **[UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)** (CC BY 4.0): real transactions from a UK online retailer, Dec 2009 – Dec 2011. To create it:

1. Open the dataset page above and click **Download** (≈ 43 MB zip).
2. Unzip it and move `online_retail_II.xlsx` into `data/raw/`.
3. With the virtual environment active, run `python scripts/make_sample.py` (takes a few minutes; reading the Excel file is slow).
4. The script writes `data/sample/online_retail_ii_sample.csv.gz` (the 50 products sold on the most days). Details and attribution: [`data/sample/README.md`](data/sample/README.md).

`data/raw/` is git-ignored; only the small sample is committed.

## Running tests

```bash
pytest                       # unit + UI smoke tests
ruff check .                 # lint
pytest --cov=demandsense     # with coverage
```

## Roadmap

- [x] Phase 0 — Requirements & feasibility
- [x] Phase 1 — Project foundation
- [x] Phase 2 — Data ingestion & validation
- [x] Phase 3 — Exploratory data analysis
- [x] Phase 4 — Forecasting engine
- [x] Phase 5 — Forecasting interface
- [x] Phase 6 — Inventory intelligence
- [x] Phase 7 — Product intelligence & reports
- [x] Phase 8 — UI/UX polish
- [x] Phase 9 — Testing & performance
- [ ] Phase 10 — Documentation

## Disclaimer

Forecasts are statistical estimates evaluated on held-out history. They are planning aids, not guarantees.
