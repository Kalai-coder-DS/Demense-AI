# Changelog

## 1.3.0 (2026-11-29)

Intermittent-demand forecasting.

- **New models:** Croston, SBA (bias-corrected Croston) and TSB in `demandsense/forecasting/intermittent.py`. Smoothing constants are chosen on training data only. All three are evaluated in every backtest and shown in the leaderboard.
- **Default unchanged:** on the sample they did not beat the naive + MA + ETS combination consistently. The full comparison is in `docs/model_evaluation.md`.
- **Evaluation page:** the final-fold comparison adds SBA and TSB and a **scaled RMSE** column (WAPE favours zero forecasts on sparse demand). It shows each product's demand class and can be limited to intermittent and lumpy products.
- **Forecast page:** a note when the selected product's demand is intermittent or lumpy.
- **`scripts/run_backtest.py --select slow`:** evaluates slow-moving products, for example from the full Online Retail II file.
- **Tests:** hand-worked Croston and TSB recursions, SBA bias correction, TSB obsolescence, accuracy against naive on simulated intermittent demand, and the leakage test for all three models.

## 1.2.0 (2026-11-29)

Ready for online deployment.

- **Try it with sample data:** one click on any empty page loads and processes the bundled sample with the Data page's recommended options (same pipeline, same session state), so first-time visitors see results immediately.
- Streamlit pinned to `>=1.46,<2`, as Streamlit Community Cloud recommends.
- `docs/deployment.md`: Streamlit Community Cloud guide, resource limits and update flow.
- Fix: the raw-data preview no longer fails on columns that mix numbers and text (for example Excel product codes `85123` and `79323P`).

## 1.1.0 (2026-11-29)

UI/UX redesign with the Teal + Mist Gray + Charcoal + Soft Aqua design system. No change to data processing, forecasting, metrics or inventory calculations.

- Semantic colour tokens in `demandsense/config.py` (`primary`, `accent`, `highlight`, `warning`, `danger`, chart roles `history` / `forecast` / `interval` / `trend` / `spike` / `anomaly` / `comparison`).
- Deep charcoal sidebar with a teal active page, light logo, `[theme.sidebar]` in `config.toml` plus a CSS fallback.
- White cards with a thin accent line on KPI cards; teal buttons, focus rings, inputs, tabs and multiselect tags; alerts coloured by kind (info, success, warning, error).
- Charts: slate history, deep-teal dashed forecast, aqua interval band, teal trend lines, amber spikes and coral dips, a "Forecast starts" marker, axis titles and readable date ticks on a white background.
- Tables with a tinted header, soft alternating rows and a teal hover; status pills with AA-contrast text.
- PDF report uses the same palette.
- Tests: palette and chart-role checks, a no purple / wine / navy check, and WCAG AA contrast checks for the main text pairs.

## 1.0.0 (2026-11-29)

First complete release, built in ten phases:

| Phase | Delivered |
|---|---|
| 0 | Requirements, architecture and dataset strategy |
| 1 | Project foundation: modular package, Streamlit shell, ivory design system, CI |
| 2 | Data ingestion: CSV/Excel upload, column mapping, validation report, logged and reconciled cleaning, aggregation |
| 3 | Exploratory analysis: KPIs, trends, breakdowns, outliers, seasonality, demand classes |
| 4 | Forecasting engine: 7 models, rolling-origin backtest, leakage test, evidence-based combination default |
| 5 | Forecast and Evaluation pages, all-products evaluation on the untouched final fold |
| 6 | Inventory planning (safety stock from forecast error) and global sidebar filters |
| 7 | Product intelligence and reports (reportlab PDF, safe CSV exports) |
| 8 | UI/UX polish: shared empty states, error boundary, navigation, responsive layout, end-to-end test |
| 9 | Robustness and performance: randomised tests (2 bugs fixed), calamine Excel reading, 1M-row benchmark (≈ 6.5 s) |
| 10 | Documentation and portfolio: README, architecture, methodology, screenshots, licence |
