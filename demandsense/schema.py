"""Standard column roles.

Every dataset is different, so the user maps their own column names onto
these roles. Everything downstream (validation, forecasting, inventory)
works only with the standard role names, never with the original names.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Role:
    key: str  # standard column name used internally
    label: str  # shown in the UI
    required: bool
    kind: str  # "date" | "id" | "numeric" | "text" | "flag"
    description: str
    synonyms: tuple[str, ...]  # lower-case name fragments for auto-suggestion


ROLES: tuple[Role, ...] = (
    Role(
        "date",
        "Date",
        True,
        "date",
        "When the sale happened (date or date-time).",
        ("date", "invoicedate", "orderdate", "day", "timestamp", "datetime", "time"),
    ),
    Role(
        "product_id",
        "Product ID",
        True,
        "id",
        "Unique product / SKU code.",
        ("productid", "product_id", "stockcode", "sku", "item", "itemid", "productcode", "product"),
    ),
    Role(
        "quantity",
        "Quantity (demand)",
        True,
        "numeric",
        "Units sold per row.",
        ("quantity", "qty", "units", "unitssold", "sales", "demand", "volume"),
    ),
    Role(
        "product_name",
        "Product name",
        False,
        "text",
        "Readable product description.",
        ("description", "productname", "itemname", "name", "title"),
    ),
    Role(
        "category",
        "Category",
        False,
        "text",
        "Product category / family.",
        ("category", "family", "department", "dept", "class", "segment"),
    ),
    Role(
        "store",
        "Store / location",
        False,
        "id",
        "Store, warehouse or location ID.",
        ("store", "storeid", "shop", "outlet", "location", "warehouse", "branch"),
    ),
    Role(
        "region",
        "Region / country",
        False,
        "text",
        "Region, city or country.",
        ("region", "country", "city", "state", "market", "area"),
    ),
    Role(
        "sales_amount",
        "Sales amount",
        False,
        "numeric",
        "Revenue per row (in currency).",
        ("salesamount", "revenue", "amount", "turnover", "totalsales", "value"),
    ),
    Role(
        "unit_price",
        "Unit price",
        False,
        "numeric",
        "Price per unit; revenue = quantity × price.",
        ("unitprice", "price", "unit_price", "sellingprice"),
    ),
    Role(
        "inventory_level",
        "Inventory level",
        False,
        "numeric",
        "Stock on hand.",
        ("inventory", "stock", "onhand", "stocklevel", "inventorylevel"),
    ),
    Role(
        "lead_time",
        "Lead time (days)",
        False,
        "numeric",
        "Supplier lead time in days.",
        ("leadtime", "lead_time", "lead"),
    ),
    Role(
        "promotion",
        "Promotion flag",
        False,
        "flag",
        "1/0 or yes/no: was the item on promotion?",
        ("promotion", "promo", "onpromotion", "discountflag"),
    ),
)

ROLE_BY_KEY: dict[str, Role] = {r.key: r for r in ROLES}
REQUIRED_KEYS: tuple[str, ...] = tuple(r.key for r in ROLES if r.required)
OPTIONAL_KEYS: tuple[str, ...] = tuple(r.key for r in ROLES if not r.required)
