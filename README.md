# DemandSense AI

**Intelligent Demand Forecasting & Inventory Analytics Platform**

DemandSense AI turns historical sales data into validated datasets, exploratory insights, backtested demand forecasts and inventory planning suggestions, all in a warm, minimal analytics dashboard.

> **Status:** Phase 3 of 10 complete (exploratory data analysis). Pages for modules not yet built state which phase delivers them and show no numbers until then.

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
- [ ] Phase 4 — Forecasting engine
- [ ] Phase 5 — Forecasting interface
- [ ] Phase 6 — Inventory intelligence
- [ ] Phase 7 — Product intelligence & reports
- [ ] Phase 8 — UI/UX polish
- [ ] Phase 9 — Testing & performance
- [ ] Phase 10 — Documentation

## Disclaimer

Forecasts are statistical estimates evaluated on held-out history. They are planning aids, not guarantees.
