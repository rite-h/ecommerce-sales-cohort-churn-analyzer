"""Shared test fixtures: a tiny, hand-checkable SQLite database.

Every expected number in tests/test_sql_queries.py can be verified with a
calculator from the 5 orders below.

  Order  Customer  Date        Lines
  O1     C1        2024-01-10  P1 (Books)       x2  -> revenue 20, cost 12
  O2     C1        2024-02-15  P2 (Beauty)      x1  -> revenue 20, cost  5
  O3     C2        2024-01-20  P3 (Electronics) x1  -> revenue 100, cost 90
                               P1 (Books)       x1  -> revenue 10, cost  6
  O4     C3        2024-03-05  P2 (Beauty)      x2  -> revenue 40, cost 10
  O5     C1        2024-04-01  P1 (Books)       x1  -> revenue 10, cost  6
"""
from pathlib import Path

import pandas as pd
import pytest

from src.loader import load_to_sqlite


def make_db(path: Path, customers, products, orders, items) -> Path:
    items = pd.DataFrame(items, columns=["order_id", "product_id", "quantity",
                                         "unit_price", "unit_cost"])
    items["line_revenue"] = items["quantity"] * items["unit_price"]
    items["line_cost"] = items["quantity"] * items["unit_cost"]

    orders = pd.DataFrame(orders, columns=["order_id", "customer_id", "order_date"])
    orders["order_timestamp"] = orders["order_date"] + " 12:00:00"
    orders["order_month"] = orders["order_date"].str[:7] + "-01"
    orders["order_status"] = "completed"
    orders = orders[["order_id", "customer_id", "order_timestamp",
                     "order_date", "order_month", "order_status"]]

    tables = {
        "customers": pd.DataFrame(customers, columns=["customer_id", "country"]),
        "products": pd.DataFrame(products, columns=["product_id", "product_name",
                                                    "category", "list_price", "unit_cost"]),
        "orders": orders,
        "order_items": items,
    }
    load_to_sqlite(tables, path)
    return path


@pytest.fixture
def db(tmp_path):
    return make_db(
        tmp_path / "tiny.db",
        customers=[("C1", "India"), ("C2", "India"), ("C3", "UK")],
        products=[("P1", "Book One", "Books", 10.0, 6.0),
                  ("P2", "Cream", "Beauty", 20.0, 5.0),
                  ("P3", "Laptop", "Electronics", 100.0, 90.0)],
        orders=[("O1", "C1", "2024-01-10"), ("O2", "C1", "2024-02-15"),
                ("O3", "C2", "2024-01-20"), ("O4", "C3", "2024-03-05"),
                ("O5", "C1", "2024-04-01")],
        items=[("O1", "P1", 2, 10.0, 6.0), ("O2", "P2", 1, 20.0, 5.0),
               ("O3", "P3", 1, 100.0, 90.0), ("O3", "P1", 1, 10.0, 6.0),
               ("O4", "P2", 2, 20.0, 5.0), ("O5", "P1", 1, 10.0, 6.0)],
    )