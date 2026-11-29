# Changelog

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
