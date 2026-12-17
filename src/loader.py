"""Split the cleaned flat frame into relational tables and load them into SQLite.

Run the whole ingestion pipeline (generate-if-missing -> clean -> load):

    python -m src.loader
    python -m src.loader --csv path/to/your_orders.csv --db data/ecommerce.db
"""
from __future__ import annotations

import argparse
import logging
import sqlite3
from pathlib import Path

import pandas as pd

from src.cleaning import load_and_clean
from src.config import DB_PATH, RAW_CSV, SQL_DIR

logger = logging.getLogger(__name__)


def build_tables(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Normalize the flat cleaned frame into customers/products/orders/order_items."""
    customers = (df.sort_values("order_timestamp")
                   .drop_duplicates("customer_id")[["customer_id", "country"]]
                   .sort_values("customer_id").reset_index(drop=True))

    products = (df.sort_values("order_timestamp")
                  .drop_duplicates("product_id")
                  [["product_id", "product_name", "category", "unit_price", "unit_cost"]]
                  .rename(columns={"unit_price": "list_price"})
                  .sort_values("product_id").reset_index(drop=True))

    # One row per order. If an order_id somehow has several statuses/timestamps,
    # keep the earliest record deterministically.
    orders = (df.sort_values("order_timestamp")
                .drop_duplicates("order_id")
                [["order_id", "customer_id", "order_timestamp", "order_status"]]
                .copy())
    ts = orders["order_timestamp"]
    orders["order_date"] = ts.dt.strftime("%Y-%m-%d")
    orders["order_month"] = ts.dt.strftime("%Y-%m-01")
    orders["order_timestamp"] = ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    orders = orders[["order_id", "customer_id", "order_timestamp",
                     "order_date", "order_month", "order_status"]]

    items = df[df["order_id"].isin(orders["order_id"])][
        ["order_id", "product_id", "quantity", "unit_price", "unit_cost"]].copy()
    items["line_revenue"] = (items["quantity"] * items["unit_price"]).round(2)
    items["line_cost"] = (items["quantity"] * items["unit_cost"]).round(2)

    return {"customers": customers, "products": products,
            "orders": orders, "order_items": items}


def load_to_sqlite(tables: dict[str, pd.DataFrame], db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = (SQL_DIR / "00_schema.sql").read_text()
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(schema)
        # Parents first so foreign keys resolve
        for name in ("customers", "products", "orders", "order_items"):
            tables[name].to_sql(name, conn, if_exists="append", index=False)
            logger.info("Loaded %-12s %s rows", name, f"{len(tables[name]):,}")
        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        if violations:
            raise RuntimeError(f"Foreign key violations after load: {violations[:5]}")


def run_pipeline(csv_path: Path = RAW_CSV, db_path: Path = DB_PATH) -> None:
    if not Path(csv_path).exists():
        logger.warning("%s not found - generating synthetic dataset", csv_path)
        from src.generate_data import generate
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        generate().to_csv(csv_path, index=False)

    clean, report = load_and_clean(Path(csv_path))
    report.save()
    if not report.reconciles():
        raise RuntimeError("Cleaning report does not reconcile - aborting load")
    load_to_sqlite(build_tables(clean), Path(db_path))
    logger.info("Database ready: %s", db_path)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", default=str(RAW_CSV))
    ap.add_argument("--db", default=str(DB_PATH))
    args = ap.parse_args()
    run_pipeline(Path(args.csv), Path(args.db))


if __name__ == "__main__":
    main()