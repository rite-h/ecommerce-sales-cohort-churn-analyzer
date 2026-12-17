import sqlite3

from src.generate_data import generate
from src.cleaning import clean_orders
from src.loader import build_tables, load_to_sqlite


def test_end_to_end_small_dataset(tmp_path):
    raw = generate(n_customers=150, seed=7).astype(str).replace("nan", None)
    clean, rep = clean_orders(raw)
    assert rep.reconciles()

    db = tmp_path / "t.db"
    tables = build_tables(clean)
    load_to_sqlite(tables, db)

    with sqlite3.connect(db) as c:
        n_items = c.execute("SELECT COUNT(*) FROM order_items").fetchone()[0]
        assert n_items == len(clean)
        # revenue in SQL == revenue in pandas
        sql_rev = c.execute("SELECT ROUND(SUM(line_revenue),2) FROM order_items").fetchone()[0]
        assert abs(sql_rev - round((clean.quantity * clean.unit_price).sum(), 2)) < 0.5
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        assert c.execute("SELECT COUNT(*) FROM orders WHERE order_status IN ('cancelled','returned')").fetchone()[0] == 0