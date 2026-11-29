# Architecture

## Principles

1. **The business logic never touches the UI.** `demandsense/` (data, analysis, forecasting, inventory, reporting) never imports Streamlit, and a test enforces this. Every calculation can therefore be unit-tested, scripted, or served by an API without changes.
2. **The raw data is never modified.** The upload stays as loaded. Mapping produces a separate, typed copy of only the mapped columns, and cleaning works on that copy and logs every step.
3. **Nothing is invented.** A KPI, chart, forecast interval or inventory number appears only when the data or the user provides its inputs. Report sections are skipped when their results don't exist.
4. **Honest evaluation.** Backtests are chronological, models are re-fitted per fold, a test proves there is no leakage, and the reported accuracy is measured on data that played no part in any choice.

## Layers

```mermaid
flowchart LR
    subgraph UI["UI layer (Streamlit)"]
        app[app.py<br/>navigation · theme · error boundary]
        views[views/*.py<br/>8 pages]
        ui[ui/<br/>components · charts · filters · memo · state]
    end
    subgraph Core["Core package: demandsense/ (no Streamlit)"]
        ing[ingestion<br/>loader · schema mapping]
        proc[processing<br/>parsing · standardise · cleaning · aggregation · filters]
        val[validation<br/>checks · profile]
        ana[analysis<br/>EDA · demand classes · product insights]
        fc[forecasting<br/>series prep · models · backtest · engine]
        ev[evaluation<br/>metrics · portfolio]
        inv[inventory<br/>planning]
        rep[reporting<br/>report data · PDF · CSV]
    end
    scripts[scripts/<br/>make_sample · run_backtest · benchmark]
    app --> views --> ui
    views --> Core
    scripts --> Core
    ing --> proc --> val
    proc --> ana
    proc --> fc --> ev
    fc --> inv
    ana --> rep
    fc --> rep
    inv --> rep
```

## Data flow

```mermaid
flowchart TD
    A[CSV / Excel upload<br/>or bundled sample] --> B[Loader<br/>encoding · delimiter · sheet · size checks]
    B --> C[Raw DataFrame<br/>never modified]
    C --> D[Column mapping<br/>suggested, user confirms]
    D --> E[Standardise<br/>typed columns + row flags]
    E --> F[Validation report<br/>errors · warnings · info]
    E --> G[Clean with user options<br/>logged · units reconciled]
    G --> H[Processed data]
    H --> I[Global filters<br/>dates · products · region · category · store]
    I --> J[Overview / Explore]
    I --> K[Forecast engine<br/>rolling backtest → strategy → refit]
    K --> L[Evaluation]
    K --> M[Inventory planning<br/>σ from backtest errors]
    I --> N[Products]
    J & K & M & N --> O[Reports<br/>PDF · CSV]
```

## Module map

| Module | Responsibility |
|---|---|
| `config.py` | Paths, palette, upload limits, forecasting and inventory defaults |
| `schema.py` | Column roles: 3 required (date, product, quantity), 9 optional |
| `ingestion/loader.py` | CSV with encoding/delimiter detection, decoded while parsing. Excel via calamine with an openpyxl fallback. Size limits and header checks. |
| `ingestion/schema_mapping.py` | Suggests a column for each role from its name, and validates the mapping |
| `processing/parsing.py` | Date parsing (day-first vs month-first detection, mixed formats, time zones), numbers, IDs. Distinct values are processed once. |
| `processing/standardize.py` | Typed standard columns plus one boolean flag per issue, shared by validation and cleaning |
| `validation/checks.py` | The quality report: 15+ checks with severity, counts and examples |
| `processing/cleaning.py` | Applies the user's options, logs each step, checks that unit totals reconcile |
| `processing/aggregation.py`, `processing/filters.py` | Daily/weekly/monthly totals with sum checks; the global filters |
| `analysis/eda.py` | KPIs, breakdowns, distribution, robust outliers, seasonal profiles, year over year, promotions |
| `analysis/demand_class.py` | Syntetos–Boylan demand classes, trend significance, products needing attention |
| `analysis/product_insights.py` | Product profile, ratio-to-moving-average seasonality, generated insights, comparison |
| `forecasting/` | Series preparation, the `Forecaster` interface, 7 models, rolling-origin backtest, strategy engine |
| `evaluation/` | MAE, RMSE, WAPE, MAPE, MASE, bias; the all-products evaluation with honest final-fold scoring |
| `inventory/planning.py` | Lead-time demand, safety stock from forecast error, reorder point, order-up-to level, risk, status |
| `reporting/` | Report content assembled from results; reportlab PDF; formula-injection-safe CSV |

## UI layer

- **`app.py`:** page configuration, theme, global filters, sidebar status, and an error boundary. Unexpected errors show a friendly message, while Streamlit's own page-flow signals pass through.
- **`ui/pages_registry.py`:** the single list of pages (title, icon, section, summary), used by navigation, headers and tests.
- **`ui/html.py` + `ui/styles.py`:** design-system components as pure HTML builders, unit-tested: KPI cards with smooth sparklines and change pills, ranked bars, status pills, tables.
- **Design system (v1.1):** Teal + Mist Gray + Charcoal + Soft Aqua. Colours are semantic tokens in `demandsense.config.Palette`, shared by the CSS, the Plotly template (`ui/charts.py`) and the PDF. Chart roles are fixed: history slate `#64748B`, forecast deep teal `#0F766E`, interval soft aqua `#99F6E4`, trend vibrant teal `#14B8A6`, spikes amber `#F59E0B`, anomalies coral `#F97373`, comparisons muted slate `#475569`. Amber and coral are reserved for genuine warnings and risks.
- **`ui/charts.py`:** one Plotly template (smooth lines, rounded bars, thin donuts) and chart helpers that only plot the values they're given.
- **`ui/memo.py`:** per-session result cache keyed on dataset signature + live filters + arguments, so a filtered view never shows unfiltered numbers.
- **`ui/state.py`:** named session-state keys in pipeline stages. Changing an earlier stage resets the later ones.

## Key design decisions

| Decision | Why |
|---|---|
| Streamlit, not Django/React | A single-user analytics tool. Python end to end lets the effort go into correctness, tests and evaluation. |
| ETS written out with NumPy/SciPy | Transparent equations, AICc model choice, simulated intervals, and one less heavy dependency. Cross-checked against statsmodels in an optional test. |
| Combination as the default forecast | On unseen data, picking a "best" model per product overfit short backtests. The naive + MA + ETS average was more reliable ([model evaluation](model_evaluation.md)). |
| Safety stock from backtest RMSE | It measures *forecast* uncertainty, which is what actually drives stock-outs, not just past demand variability. |
| reportlab for PDF | Pure Python, built-in charts, no browser or system libraries. |
| Session memo instead of `st.cache_data` on DataFrames | Avoids hashing a million-row frame on every rerun. |
