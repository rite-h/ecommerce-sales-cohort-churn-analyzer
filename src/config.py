"""Central configuration: paths and tunable constants."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SQL_DIR = ROOT / "sql"
LOG_DIR = ROOT / "logs"
FIG_DIR = ROOT / "reports" / "figures"

RAW_CSV = RAW_DIR / "orders_raw.csv"
DB_PATH = DATA_DIR / "ecommerce.db"
CLEANING_REPORT = LOG_DIR / "cleaning_report.json"

# Raw column contract
RAW_COLUMNS = [
    "order_id", "customer_id", "order_timestamp", "product_id",
    "product_name", "category", "quantity", "unit_price",
    "unit_cost", "order_status", "country",
]

# Statuses treated as canceled / non-revenue
CANCELED_STATUSES = {"cancelled", "canceled", "returned", "void"}

# Churn tier defaults (days since last purchase, relative to snapshot date)
WATCHLIST_DAYS = 60
DORMANT_DAYS = 120