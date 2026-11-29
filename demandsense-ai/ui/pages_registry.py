"""Single source of truth for dashboard pages.

Kept free of Streamlit imports so tests can check that every registered
page file exists without starting the app.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PageSpec:
    file: str  # path relative to project root
    title: str
    icon: str  # Streamlit Material icon shortcode
    section: str
    phase: int  # phase in which the page becomes functional
    summary: str


PAGES: tuple[PageSpec, ...] = (
    PageSpec(
        "views/overview.py",
        "Overview",
        ":material/space_dashboard:",
        "Insights",
        3,
        "Data-driven KPIs, demand trends and products that need attention.",
    ),
    PageSpec(
        "views/data_management.py",
        "Data",
        ":material/database:",
        "Insights",
        2,
        "Upload CSV/Excel, map columns, validate quality and process data.",
    ),
    PageSpec(
        "views/explore.py",
        "Explore",
        ":material/query_stats:",
        "Insights",
        3,
        "Trends, seasonality, distributions, outliers and category/location views.",
    ),
    PageSpec(
        "views/forecast.py",
        "Forecast",
        ":material/trending_up:",
        "Planning",
        5,
        "Per-product forecasts with chronological backtesting and model comparison.",
    ),
    PageSpec(
        "views/products.py",
        "Products",
        ":material/inventory_2:",
        "Planning",
        7,
        "Product trend, variability and demand-pattern classification.",
    ),
    PageSpec(
        "views/inventory.py",
        "Inventory",
        ":material/warehouse:",
        "Planning",
        6,
        "Reorder points, safety stock, days of cover and stock-risk flags.",
    ),
    PageSpec(
        "views/evaluation.py",
        "Evaluation",
        ":material/rule:",
        "Quality",
        5,
        "Out-of-sample accuracy: MAE, RMSE, WAPE and MAPE where valid.",
    ),
    PageSpec(
        "views/reports.py",
        "Reports",
        ":material/description:",
        "Quality",
        7,
        "Download dataset, forecast, evaluation and inventory reports.",
    ),
)


def get_page(file: str) -> PageSpec:
    """Look up a page by its file path."""
    for page in PAGES:
        if page.file == file:
            return page
    raise KeyError(f"Unknown page: {file}")
