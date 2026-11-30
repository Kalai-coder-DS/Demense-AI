# DemandSense AI

**Intelligent demand forecasting and inventory analytics: from raw sales data to backtested forecasts and reorder decisions.**

[![CI](https://github.com/Kalai-coder-DS/Demense-AI/actions/workflows/ci.yml/badge.svg)](https://github.com/Kalai-coder-DS/Demense-AI/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-0F766E)
![Streamlit](https://img.shields.io/badge/UI-Streamlit-14B8A6)
![Tests](https://img.shields.io/badge/tests-289%20%2B%2052%20perf-0F766E)
![License](https://img.shields.io/badge/license-MIT-475569)
[![Live demo](https://img.shields.io/badge/live%20demo-Streamlit-0F766E)](https://demense-ai.streamlit.app)

DemandSense AI takes a business's sales history (CSV or Excel), checks and cleans it transparently, explores demand patterns, forecasts each product with models evaluated on held-out history, and turns those forecasts into inventory planning suggestions. All of it runs in one Streamlit app, with downloadable PDF and CSV reports.

**Try it live:** [demense-ai.streamlit.app](https://demense-ai.streamlit.app). Click *Try it with sample data* on the Overview page.

> Forecasts are statistical estimates evaluated on past data. They are planning aids, not guarantees.

![Overview](docs/screenshots/overview.png)

---

## Highlights

- **Real data, handled honestly.**
  - Upload any compatible CSV or Excel file and map its columns.
  - Get a quality report *before* anything changes.
  - Every cleaning step is logged, and unit totals must reconcile.
- **Leakage-free forecasting.**
  - A rolling-origin backtest, with models re-fitted per fold.
  - A test proves no model sees future data.
- **An evidence-based default.**
  - On 50 real products, picking a "best" model per product overfit the backtest.
  - A simple forecast combination was more reliable on unseen data, so it's the default. See the [write-up](docs/model_evaluation.md).
- **Intermittent-demand methods.**
  - Croston, SBA and TSB, for products with many weeks or days without sales, are evaluated next to the other models.
  - On the sample they did not beat the default overall. On 52 real slow movers from the full dataset, SBA estimated the average demand best (lowest scaled RMSE), and WAPE was shown to favour useless zero forecasts.
- **Inventory from forecast error.**
  - Safety stock uses the model's out-of-sample error, not just demand variability.
  - Reorder point, order quantity (MOQ and pack size), days of cover and stockout risk, with every assumption stated.
- **Fast.** The full journey on **1,000,000 rows and 4,000 products takes about 6.5 s** on a 2-core laptop.
- **Tested.**
  - 289 everyday tests (unit, UI, end-to-end) and 52 performance and randomised robustness tests.
  - CI on every push.

## Screenshots

| Data quality report | Forecast with prediction interval |
|---|---|
| ![Data quality](docs/screenshots/data_quality.png) | ![Forecast](docs/screenshots/forecast.png) |
| **Strategy evaluation on unseen data** | **Inventory planning** |
| ![Evaluation](docs/screenshots/evaluation.png) | ![Inventory](docs/screenshots/inventory.png) |
| **Product comparison** | |
| ![Products](docs/screenshots/products.png) | |

## Features

| Page | What it does |
|---|---|
| **Data** | CSV or Excel upload (fast calamine reader), or the bundled sample. Preview, column mapping, day-first/month-first date detection, a 15+ check quality report, cleaning options, a reconciled cleaning log, and daily/weekly/monthly aggregation. |
| **Overview** | KPI cards with sparklines and ▲/▼ change pills, weekly trend with moving average, top products, demand-pattern mix, products needing attention, location breakdowns. |
| **Explore** | Trends and year over year, breakdowns and Pareto concentration, distribution and robust outliers, weekday and month seasonality, a demand-pattern map, promotion uplift. |
| **Forecast** | Product, horizon and strategy controls. History, forecast, 80% interval (ETS) and backtest predictions. A plain-English explanation, the model leaderboard, CSV download. |
| **Evaluation** | Metric guide, per-fold errors, actual vs predicted, computed limitations, and an all-products evaluation on the untouched final fold. |
| **Products** | Profile with trend, variability, demand class, seasonal index and generated insights. Compare 2–4 products. |
| **Inventory** | Policy settings, single-product plan with projected stock chart and calculation breakdown, all-products plan from an editable stock table. |
| **Reports** | A PDF built only from sections that have real results, plus 8 CSV exports. |

A sidebar **Filters** panel (dates, products, region, category, store) applies to every analysis page.

## How it works

```mermaid
flowchart LR
    A[Upload / sample] --> B[Map columns] --> C[Validation report] --> D[Clean · log · reconcile]
    D --> E[Explore & KPIs]
    D --> F[Rolling backtest<br/>10 models] --> G[Strategy<br/>combination / best] --> H[Refit & forecast]
    H --> I[Inventory plan]
    E & H & I --> J[PDF / CSV reports]
```

The business logic lives in `demandsense/` and **never imports Streamlit**, which a test enforces. All of it is unit-tested and reusable from scripts. See [architecture](docs/architecture.md) and [methodology](docs/methodology.md).

## Results on real data

Data: **UCI Online Retail II**, the 50 products sold on the most days, Dec 2009 – Dec 2011 (weekly, 12-week horizon, 3 folds).

Median WAPE on the **final fold, which played no part in any choice**:

| Strategy | Median WAPE | Beats naive on |
|---|---|---|
| Naive (last value) | 0.481 | — |
| Best model per product (chosen on earlier folds) | 0.438 | 56% of products |
| **Combination: naive + moving average + ETS (default)** | **0.420** | **72%** of products |

The same ranking held at 8-week, monthly and daily horizons. Errors of 40–50% of volume are typical for this noisy wholesale data, which is why inventory buffers come from measured forecast error. Full analysis: [docs/model_evaluation.md](docs/model_evaluation.md).

## Tech stack

| Layer | Tools | Why |
|---|---|---|
| Data | pandas, NumPy, openpyxl / python-calamine | Standard tooling; calamine reads Excel about 4× faster |
| Models | NumPy + SciPy (ETS written out explicitly), scikit-learn (ridge, random forest) | Transparent equations; lightweight; CPU only |
| UI | Streamlit, Plotly | Python end to end; interactive charts with one shared theme |
| Reports | reportlab | Pure-Python PDF with tables and charts |
| Quality | pytest (+ Streamlit AppTest), ruff, GitHub Actions | Unit, UI, end-to-end and performance tests; lint and tests on every push |

## Getting started

Requires **Python 3.11+**. No GPU is needed.

```bash
git clone https://github.com/Kalai-coder-DS/Demense-AI.git
cd Demense-AI

python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# macOS / Linux:         source .venv/bin/activate

pip install -r requirements-dev.txt
streamlit run app.py
```

The app opens at http://localhost:8501. Click **Try it with sample data** on the Overview page (or go to **Data** to upload your own file), then explore the other pages.

On Windows PowerShell, if activation is blocked, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first. It applies to that terminal only.

### Deploy online

The app runs on the free **Streamlit Community Cloud** straight from this repository: no secrets or database needed. Step-by-step guide: [docs/deployment.md](docs/deployment.md).

### Sample dataset

`data/sample/online_retail_ii_sample.csv.gz` is a subset of **[UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii)** (CC BY 4.0, Daqing Chen 2012). It's built by `scripts/make_sample.py` from the original file, and the values are unchanged; details are in [data/sample/README.md](data/sample/README.md). To rebuild it, download the dataset, put `online_retail_II.xlsx` in `data/raw/`, and run `python scripts/make_sample.py`.

### Your own data

Any CSV or Excel file with **a date, a product ID and a quantity** works. Optional columns unlock more features: price or sales amount, category, store, region, inventory level, lead time, promotion flag.

## Testing

```bash
pytest                          # 289 tests: unit, UI (AppTest), end-to-end
pytest -m perf                  # 52 performance + randomised robustness tests
python scripts/benchmark.py     # time every stage on 1M rows
python scripts/run_backtest.py  # forecast accuracy across all sample products
```

**Highlights:**
- A future-poisoning leakage test for every model.
- Inventory formulas checked against hand calculations.
- Randomised histories that must never crash the pipeline. These found and fixed two real bugs.
- Static checks that every page follows the same structure.

Reference benchmark and details: [docs/testing.md](docs/testing.md).

## Project structure

```
├── app.py                  # entry: navigation, theme, filters, error boundary
├── views/                  # 8 pages (UI only)
├── ui/                     # components, charts, filters, session memo, styles
├── demandsense/            # core package, no Streamlit
│   ├── ingestion/          # loader, schema mapping
│   ├── processing/         # parsing, standardise, cleaning, aggregation, filters
│   ├── validation/         # quality checks, profiling
│   ├── analysis/           # EDA, demand classes, product insights
│   ├── forecasting/        # series prep, models, backtest, engine
│   ├── evaluation/         # metrics, portfolio evaluation
│   ├── inventory/          # planning
│   └── reporting/          # report content, PDF, CSV
├── scripts/                # make_sample, run_backtest, benchmark
├── tests/                  # unit/, ui/, perf/
├── docs/                   # architecture, methodology, model evaluation, testing, deployment, screenshots
└── data/sample/            # small CC BY 4.0 sample (raw data is git-ignored)
```

## Limitations

- **Forecasts learn from past sales only.** They don't model price changes, competitor actions or weather unless those are supplied as columns. Sales recorded during past stock-outs understate true demand.
- **Each product is forecast separately.** Totals across products or stores aren't reconciled.
- **New products with little history** get limited models and fewer backtest folds; the app warns when this happens.
- **The inventory maths uses simplifying assumptions:**
  - fixed lead time
  - roughly normal forecast errors
  - order and holding costs are not optimised (no EOQ)
- **The sample data has no stock levels,** so inventory inputs are entered by the user.
- **Single-user, local app,** with no authentication. PDF text uses Helvetica, so non-Latin product names appear as "?".

## Future enhancements

- **Hierarchical reconciliation** across product, store and total.
- **Probabilistic forecasts** for intermittent demand, and a global LightGBM model across products.
- **Price and promotion effects** (elasticity), and external drivers such as holidays and weather.
- **EOQ and cost-based service levels;** supplier lead-time variability.
- **Scheduled re-forecasting with alerts,** a FastAPI service around the core package, and Docker.
- **Multi-user deployment** with authentication and a database.

## Acknowledgements

- **Dataset:** Chen, D. (2012). *Online Retail II* [Dataset]. UCI Machine Learning Repository. CC BY 4.0.
- **Methods:**
  - Hyndman & Athanasopoulos, *Forecasting: Principles and Practice* (ETS, rolling-origin evaluation).
  - Syntetos & Boylan (2005) (demand classification).

## License

[MIT](LICENSE) © 2026 Kalai
