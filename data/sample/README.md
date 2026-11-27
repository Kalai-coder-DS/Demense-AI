# Sample dataset

`online_retail_ii_sample.csv.gz` is a subset of **Online Retail II**, created by `scripts/make_sample.py`.

- **Source:** UCI Machine Learning Repository, https://archive.ics.uci.edu/dataset/502/online+retail+ii
- **Creator:** Daqing Chen (2012)
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Coverage:** transactions of a UK-based online retailer (mainly gift-ware, many wholesale customers), 01 Dec 2009 – 09 Dec 2011

## Changes made to the original

- Kept merchandise rows only (stock codes starting with a 5-digit number).
- Kept the 50 products sold on the most distinct days.
- Removed the `Customer ID` column.
- All other values are unchanged, including cancellations (invoice numbers starting with `C`), negative quantities and duplicate rows. The app's validation step reports these issues instead of the sample hiding them.

## Columns

| Column | Meaning |
|---|---|
| Invoice | Invoice number (prefix `C` = cancellation) |
| StockCode | Product code |
| Description | Product name |
| Quantity | Units per invoice line (negative = return/cancellation) |
| InvoiceDate | Date and time of the invoice |
| Price | Unit price in pounds sterling |
| Country | Customer's country |

## Limitations

No stock levels, lead times, categories or store IDs. Inventory features use values entered by the user.
