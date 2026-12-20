# QuickIntel

QuickIntel turns the supplied Blinkit CSV files into a reproducible analytics dashboard. Python validates and transforms the CSVs, Neon PostgreSQL stores the cleaned tables, and the static HTML site reads an aggregate snapshot exported by Python.

## Explore the dashboard

Open [site/index.html](site/index.html) in a browser. The generated snapshot covers 16 March 2023 to 4 November 2024 and was reconciled with Neon PostgreSQL.

| Orders | Delivered sales | On time | Average delivery duration |
| ---: | ---: | ---: | ---: |
| 5,000 | ₹1,10,09,308.50 | 38.04% | 19.43 minutes |

![QuickIntel dashboard on desktop](docs/overview.png)

[Mobile dashboard screenshot](docs/mobile.png)

## Run locally

From the project root in PowerShell with Python 3.11 or later:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m quickintel
.\.venv\Scripts\python.exe -m http.server 8000 --directory site
```

Open `http://localhost:8000` while the server runs. The checked-in exports can also be opened directly from the filesystem. The report runs without a server or database connection. A fallback font is used when the optional web fonts are unavailable.

The pipeline expects the input files in `Data/`. Use `--data path/to/csvs` to select another directory. Add `--plotly` to generate an interactive, self-contained report at `reports/analysis.html`.

## Migrate and load Neon

Set `DATABASE_URL` in the existing local `.env` file or as an environment variable. Start with [.env.example](.env.example) if creating the file. The connection defaults to TLS with `sslmode=require` when no SSL mode is supplied.

```powershell
# Apply pending migrations only.
.\.venv\Scripts\python.exe -m quickintel --migrate

# Apply pending migrations, load validated data, and regenerate the site assets.
.\.venv\Scripts\python.exe -m quickintel --load-neon --plotly
```

The loader uses the `quickintel` schema. The [initial migration](sql/migrations/001_initial.sql) defines the tables, foreign keys, indexes, and one-row-per-order view. The runner records filenames and checksums in `quickintel.schema_migrations` and applies only pending files. Add subsequent changes as a new numbered SQL file under `sql/migrations/` and run the migration command against the intended database.

Loading stages the validated CSVs, upserts by primary key and reconciles database facts and KPIs before committing. It rolls back if it finds extra records outside the incoming snapshot, mismatched data, or an incompatible schema. Older snapshots that omit records already loaded require an explicit data migration. Repeating the same load is safe.

[Reconciliation SQL](sql/analysis.sql) checks the main KPIs. [Exploration SQL](sql/explore.sql) includes reusable demand, sales, delivery, marketing, and customer queries.

## Data dictionary

| Supplied CSV suffix | PostgreSQL table | Grain and purpose |
| --- | --- | --- |
| `customers` | `customers` | One customer ID with area, segment and registration date |
| Derived from orders | `stores` | One observed store ID |
| `products` | `products` | One product ID with category, price, margin and stock thresholds |
| `orders` | `orders` | One order ID with status, timestamps, customer, store and order total |
| `order_items` | `order_items` | One order/product pair with quantity and unit price |
| `delivery_performance` | `deliveries` | One order ID with distance and delay reason. Timing is verified against orders |
| `customer_feedback` | `feedback` | One feedback ID with linked order, rating, category, sentiment and date |
| `inventory` | `inventory` | Daily product receipts and damaged-unit counts |
| `marketing_performance` | `marketing` | One campaign record ID with channel, spend, views, clicks, conversions and revenue |
| `inventoryNew` | Excluded | Monthly records include repeated product/month keys and have unknown aggregation rules |

The dataset was supplied as local files with `blinkit_` filename prefixes. Its publisher, license, and original download location were unavailable. Customer names, addresses, contact fields and free-text feedback are excluded from the cleaned database and dashboard exports. Git ignores the raw CSV directory and `.env`.

## Methodology and limitations

- Demand includes all recorded orders. Weekday and hour follow the source timestamps as recorded. Customer areas describe registered addresses. The source has no verified store locations or coordinates.
- Sales use recorded order totals for delivered orders. Item subtotals differ from order totals on 4,999 of 5,000 orders. Orders with several product categories go into one shared bucket. INR is assumed from the dataset context. Discount records and documented currency metadata are unavailable.
- Actual delivery time minus order time gives duration. Arrivals at or before the promise count as on time among delivered orders with both timestamps. The delivery CSV's signed minute field matches variance from the promise in this snapshot. The timestamp-based calculation classifies 1,568 arrivals as late even though the CSV labels them “On Time.”
- For repeat rate, a customer must place at least two orders within the selected period. The dataset records no cancelled orders, and the stock receipt and damage fields cannot establish stockouts.
- Each observed store ID appears on one order. Store sales show the recorded amounts, and the delivery comparison requires at least 10 timed deliveries per store.
- The delivery scatter groups observations by distance and duration. Pearson correlation uses the individual valid pairs and measures linear association. Marketing ratios use campaign-wide spending and revenue totals from the separate file.

## Static hosting

Publish the contents of `site/` to your static host after confirming the dataset’s publication rights. For GitHub Pages, use a Pages deployment workflow that uploads `site/` as the site artifact. Use the relative asset links already included in the dashboard. The raw data, database credentials, and Python environment stay local.
