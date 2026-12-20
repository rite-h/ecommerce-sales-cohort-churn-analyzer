# E-Commerce Sales, Cohort & Churn Analyzer

An end-to-end analytics project: it cleans messy order data, loads it into a relational SQLite database, answers business questions with SQL (CTEs and window functions), and presents the results in an interactive Streamlit dashboard with retention and upsell recommendations.

> **Data note:** the repo ships with a **synthetic data generator** so anyone can clone and run it immediately. The generator deliberately injects realistic data-quality problems (duplicates, missing timestamps, invalid quantities and prices, canceled orders). All numbers shown below come from that synthetic sample, not from a real business. The pipeline accepts any CSV with the same columns.

## Features

- **Data cleaning with full accountability:** six cleaning rules, each logging rows before, rows dropped and rows after. The report always reconciles (`rows in - rows dropped = rows out`) and the load aborts if it does not.
- **Relational SQLite database:** `customers`, `products`, `orders` and `order_items` tables with primary keys, foreign keys, CHECK constraints and indexes.
- **Analytical SQL layer:** 12 named, documented queries using CTEs, `LAG`, `FIRST_VALUE`, `DENSE_RANK`, `NTILE`, `MIN() OVER` and moving-average windows.
- **Cohort retention matrix:** monthly cohorts with retention percentages by months since first purchase.
- **Churn risk tiers:** Active, Watchlist / At-Risk and Dormant / Churned, with thresholds you can change from the dashboard.
- **Streamlit dashboard:** filters, KPI cards, charts, a customer and cohort lookup, and prioritised retention and upsell recommendations per segment, with CSV export.
- **Automated tests:** 30 tests, including SQL tests that check results against a tiny hand-verifiable dataset.

## Screenshots

![Dashboard overview](docs/dashboard.png)

| Cohort retention heatmap | Category revenue vs margin |
|---|---|
| ![Cohort heatmap](docs/cohort_retention_heatmap.png) | ![Category breakdown](docs/category_breakdown.png) |

| Revenue and AOV trend | Churn distribution |
|---|---|
| ![Revenue trend](docs/revenue_aov_trend.png) | ![Churn distribution](docs/churn_distribution.png) |

## Architecture

```mermaid
flowchart LR
    A[Raw CSV or synthetic generator] --> B[cleaning.py<br/>6 rules + row accounting]
    B --> C[loader.py<br/>normalise into 4 tables]
    C --> D[(SQLite<br/>ecommerce.db)]
    D --> E[sql/*.sql<br/>12 named queries]
    E --> F[queries.py<br/>run_query]
    F --> G[charts.py<br/>Matplotlib / Seaborn]
    F --> H[recommendations.py]
    G --> I[app.py<br/>Streamlit dashboard]
    H --> I
```

## Quick start

```bash
# 1. Clone and enter the project
git clone https://github.com/rite-h/ecommerce-sales-cohort-churn-analyzer.git
cd ecommerce-sales-cohort-churn-analyzer

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Generate sample data, clean it and build the database
python -m src.generate_data --customers 2000 --seed 42
python -m src.loader

# 5. Launch the dashboard
streamlit run app.py
```

The dashboard builds the database automatically on first launch if it does not exist, so step 4 can be skipped.

Other useful commands:

```bash
python -m src.charts      # save the four charts as PNGs in reports/figures/
python -m pytest -q       # run the test suite
python -m src.loader --csv path/to/your_orders.csv   # use your own data
```

### Input format

A CSV with these columns: `order_id, customer_id, order_timestamp, product_id, product_name, category, quantity, unit_price, unit_cost, order_status, country`.

## Data cleaning

Rules run in a fixed order. Results on the default synthetic sample (seed 42):

| # | Rule | Rows dropped |
|---|------|-------------:|
| 1 | Missing or unparseable timestamp | 246 |
| 2 | Missing order, customer or product ID | 162 |
| 3 | Exact duplicate rows (after trimming and case normalisation) | 401 |
| 4 | Quantity <= 0 | 313 |
| 5 | Unit price <= 0 | 252 |
| 6 | Canceled, returned or void orders | 1,221 |
| | **Rows in / out** | **16,630 / 14,035** |

Values are also normalised without dropping rows: whitespace trimmed, statuses lowercased, category casing unified, and four timestamp formats parsed. Invalid `unit_cost` values are set to NULL rather than dropping the row, so revenue stays correct. The full report is written to `logs/cleaning_report.json`.

## SQL metrics

| File | Query | What it computes | Techniques |
|------|-------|------------------|------------|
| `01_revenue_trends.sql` | `daily_revenue` | Revenue, orders, AOV, 7-day moving average | CTE, `AVG() OVER (ROWS BETWEEN ...)` |
| | `monthly_revenue` | Revenue, orders, customers, AOV, month-over-month growth | CTE, `LAG() OVER` |
| `02_customer_ltv.sql` | `customer_summary` | Lifetime spend, orders, AOV, average days between orders, spend rank and decile | `LAG() OVER (PARTITION BY ...)`, `DENSE_RANK`, `NTILE` |
| | `purchase_frequency` | Customers and revenue by number of orders (1, 2, 3, 4, 5+) | `SUM(COUNT(*)) OVER ()` |
| `03_cohort_retention.sql` | `cohort_retention` | Cohort month, months since first purchase, active customers, retention % | `MIN() OVER`, `FIRST_VALUE() OVER`, `strftime` |
| | `cohort_summary` | Cohort size and retention at months 1, 3 and 6 | Conditional aggregation |
| `04_products.sql` | `category_performance` | Revenue, gross margin %, revenue share, ranks, segment label | `DENSE_RANK`, `NTILE(2)`, conditional `SUM` |
| | `product_performance` | Same per product, with rank inside its category | `DENSE_RANK() OVER (PARTITION BY ...)` |
| `05_churn_tiers.sql` | `customer_churn_tiers` | Days since last order and churn tier per customer | CTE, `COALESCE` parameters, `julianday` |
| | `churn_tier_summary` | Customers and revenue share per tier | Window percentages |
| | `repeat_purchase_rate` | Share of customers with 2+ orders, overall and per cohort | `UNION ALL` |
| `06_customer_lookup.sql` | `customer_orders` | Full order history for one customer | Parameterised query |

**Churn tiers** (defaults, adjustable in the dashboard): Active = last order within 60 days, Watchlist / At-Risk = 61 to 120 days, Dormant / Churned = more than 120 days. Days are counted back from the last order date in the data.

## Dashboard

A KPI strip (revenue, orders, customers, AOV, repeat buyers) sits above six tabs:

1. **Sales:** monthly revenue and AOV trend with month-over-month growth.
2. **Cohorts:** retention heatmap and a summary table (months 1, 3 and 6).
3. **Products:** revenue vs margin by category with segment labels, and the top 10 products.
4. **Churn:** tier cards and the recency distribution, driven by the sidebar thresholds.
5. **Lookup:** order history and tier for any customer, and the retention curve for any cohort.
6. **Actions:** six segments (churn tier x value band) ranked by priority, each with a retention action and a category upsell hint, plus CSV export.

Sidebar filters: date range, category and the two inactivity thresholds.

## Project structure

```
.
├── app.py                      # Streamlit dashboard
├── requirements.txt
├── data/raw/                   # generated CSV (git-ignored)
├── sql/
│   ├── 00_schema.sql           # tables, indexes, v_order_lines view
│   └── 01 ... 06_*.sql         # analytical queries
├── src/
│   ├── config.py               # paths and constants
│   ├── generate_data.py        # synthetic dirty-data generator
│   ├── cleaning.py             # cleaning rules + row accounting
│   ├── loader.py               # normalise and load into SQLite
│   ├── queries.py              # loads named queries from sql/ files
│   ├── charts.py               # Matplotlib / Seaborn chart functions
│   └── recommendations.py      # segment playbook
└── tests/                      # pytest suite (30 tests)
```

## Design decisions

- **Named SQL files over inline strings:** queries live in `.sql` files with `-- name:` markers, so they are readable, reviewable and reusable by both the dashboard and the tests.
- **Dates stored as ISO text:** keeps SQLite's date functions and string sorting correct without a native date type.
- **Margin uses only lines with a known cost:** unknown costs are excluded from margin but still counted in revenue.
- **Cohorts use the full history:** a cohort is defined by a customer's first purchase ever, so date and category filters do not apply to the cohort section.
- **Rule-based recommendations:** simple, explainable rules rather than a trained model. The thresholds (top 30% as high value, 60 and 120 days) are starting points that should be validated with an A/B test.

## Limitations

- Results come from synthetic data; the cohort curves and churn rate reflect the generator's assumptions, not real customer behaviour.
- Churn is defined by inactivity only; there is no predictive model.
- Everything runs on a local SQLite file, which suits a single-user analysis, not a multi-user production database.

## Possible improvements

- Run the pipeline on a public dataset (for example UCI Online Retail II) with a column-mapping step.
- Add a customer-level churn prediction model and compare it to the rule-based tiers.
- Add a revenue forecast and basket analysis.

## License

MIT. See [LICENSE](LICENSE).

---
Built by Ritesh.