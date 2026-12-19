"""Load named queries from sql/*.sql files and run them against SQLite.

Usage:
    from src.queries import run_query
    df = run_query("monthly_revenue", category="Books")
"""
from __future__ import annotations

import re
import sqlite3
from functools import lru_cache

import pandas as pd

from src.config import DB_PATH, SQL_DIR

_NAME_RE = re.compile(r"^--\s*name:\s*(\w+)\s*$", re.MULTILINE)
_PARAMS = ("start_date", "end_date", "category",
           "snapshot_date", "watchlist_days", "dormant_days", "customer_id")

@lru_cache(maxsize=1)
def _load_all() -> dict[str, str]:
    """Parse every sql/*.sql file into {query_name: sql_text}."""
    queries: dict[str, str] = {}
    for path in sorted(SQL_DIR.glob("*.sql")):
        text = path.read_text()
        parts = _NAME_RE.split(text)  # [preamble, name1, body1, name2, body2, ...]
        for name, body in zip(parts[1::2], parts[2::2]):
            queries[name] = body.strip()
    return queries


def list_queries() -> list[str]:
    return sorted(_load_all())


def run_query(name: str, db_path=DB_PATH, **params) -> pd.DataFrame:
    """Run a named query. Missing optional filters default to None (no filter)."""
    queries = _load_all()
    if name not in queries:
        raise KeyError(f"Unknown query '{name}'. Available: {list_queries()}")
    sql = queries[name]
    bind = {p: None for p in _PARAMS}
    bind.update(params)
    # Only pass parameters the query actually uses
    bind = {k: v for k, v in bind.items() if f":{k}" in sql or k in params}
    with sqlite3.connect(db_path) as conn:
        return pd.read_sql_query(sql, conn, params=bind)