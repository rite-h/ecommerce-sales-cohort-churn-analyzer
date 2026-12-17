"""Data cleaning pipeline with transparent, reproducible row accounting.

Every rule is a small function: DataFrame -> DataFrame. `clean_orders` applies
them in a fixed order and records rows-before / rows-dropped / rows-after for
each one, so the final report always reconciles:

    rows_in - sum(rows_dropped) == rows_out
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from src.config import CANCELED_STATUSES, CLEANING_REPORT, RAW_COLUMNS

logger = logging.getLogger(__name__)

TS_FORMATS = ("%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d", "%d-%m-%Y")


@dataclass
class RuleResult:
    rule: str
    description: str
    rows_before: int
    rows_dropped: int
    rows_after: int


@dataclass
class CleaningReport:
    rows_in: int = 0
    rows_out: int = 0
    rules: list[RuleResult] = field(default_factory=list)
    values_modified: dict[str, int] = field(default_factory=dict)

    @property
    def total_dropped(self) -> int:
        return sum(r.rows_dropped for r in self.rules)

    def reconciles(self) -> bool:
        return self.rows_in - self.total_dropped == self.rows_out

    def to_dict(self) -> dict:
        d = asdict(self)
        d["total_dropped"] = self.total_dropped
        d["reconciles"] = self.reconciles()
        return d

    def log(self) -> None:
        logger.info("Cleaning report: %s rows in", f"{self.rows_in:,}")
        for r in self.rules:
            logger.info("  %-26s dropped %7s  (%s -> %s)  | %s",
                        r.rule, f"{r.rows_dropped:,}", f"{r.rows_before:,}",
                        f"{r.rows_after:,}", r.description)
        for k, v in self.values_modified.items():
            logger.info("  [normalized] %-20s %s values changed", k, f"{v:,}")
        logger.info("Cleaning report: %s rows out (reconciles=%s)",
                    f"{self.rows_out:,}", self.reconciles())

    def save(self, path: Path = CLEANING_REPORT) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2))


# --------------------------------------------------------------------------- #
# Normalization (changes values, never drops rows)
# --------------------------------------------------------------------------- #
def parse_timestamps(s: pd.Series) -> pd.Series:
    """Parse strings in several known formats; unparseable -> NaT."""
    s = s.astype("string").str.strip()
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    for fmt in TS_FORMATS:
        todo = out.isna() & s.notna()
        if not todo.any():
            break
        out.loc[todo] = pd.to_datetime(s[todo], format=fmt, errors="coerce")
    return out


def normalize_types(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    df = df.copy()

    # Strings: trim whitespace
    str_cols = ["order_id", "customer_id", "product_id", "product_name",
                "category", "order_status", "country"]
    for c in str_cols:
        before = df[c].astype("string")
        after = before.str.strip()
        report.values_modified[f"strip:{c}"] = int((before != after).fillna(False).sum())
        df[c] = after

    # Status: lowercase; Category: canonical title case via mode-mapping
    before = df["order_status"].copy()
    df["order_status"] = df["order_status"].str.lower()
    report.values_modified["lower:order_status"] = int((before != df["order_status"]).fillna(False).sum())

    before = df["category"].copy()
    lower_to_canon = (df.dropna(subset=["category"])
                        .assign(k=lambda d: d["category"].str.lower())
                        .groupby("k")["category"]
                        .agg(lambda x: x.value_counts().index[0]))
    df["category"] = df["category"].str.lower().map(lower_to_canon)
    report.values_modified["canon:category"] = int((before != df["category"]).fillna(False).sum())

    # Numerics
    for c in ("quantity", "unit_price", "unit_cost"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # Timestamps
    df["order_timestamp"] = parse_timestamps(df["order_timestamp"])
    return df


# --------------------------------------------------------------------------- #
# Drop rules
# --------------------------------------------------------------------------- #
def rule_missing_timestamp(df):  return df[df["order_timestamp"].notna()]
def rule_missing_keys(df):       return df.dropna(subset=["order_id", "customer_id", "product_id"])
def rule_duplicates(df):         return df.drop_duplicates(keep="first")
def rule_invalid_quantity(df):   return df[df["quantity"].fillna(0) > 0]
def rule_invalid_price(df):      return df[df["unit_price"].fillna(0) > 0]
def rule_canceled(df):           return df[~df["order_status"].isin(CANCELED_STATUSES)]


RULES: list[tuple[str, str, Callable[[pd.DataFrame], pd.DataFrame]]] = [
    ("missing_or_bad_timestamp", "timestamp null or unparseable", rule_missing_timestamp),
    ("missing_keys", "null order_id / customer_id / product_id", rule_missing_keys),
    ("duplicate_rows", "exact duplicate rows (after normalization)", rule_duplicates),
    ("invalid_quantity", "quantity <= 0 or non-numeric", rule_invalid_quantity),
    ("invalid_price", "unit_price <= 0 or non-numeric", rule_invalid_price),
    ("canceled_orders", "status in canceled/returned/void", rule_canceled),
]


def clean_orders(raw: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Run the full pipeline. Returns (clean_df, report)."""
    missing = set(RAW_COLUMNS) - set(raw.columns)
    if missing:
        raise ValueError(f"Raw data is missing required columns: {sorted(missing)}")

    report = CleaningReport(rows_in=len(raw))
    df = normalize_types(raw[RAW_COLUMNS], report)

    # Invalid unit_cost is not fatal: null it out so margin math skips it.
    bad_cost = df["unit_cost"].lt(0) | df["unit_cost"].eq(0)
    report.values_modified["nulled:unit_cost"] = int(bad_cost.sum())
    df.loc[bad_cost, "unit_cost"] = np.nan

    for name, desc, fn in RULES:
        before = len(df)
        df = fn(df)
        report.rules.append(RuleResult(name, desc, before, before - len(df), len(df)))

    df = df.reset_index(drop=True)
    df["quantity"] = df["quantity"].astype("int64")
    report.rows_out = len(df)
    report.log()
    return df, report


def load_and_clean(csv_path: Path) -> tuple[pd.DataFrame, CleaningReport]:
    raw = pd.read_csv(csv_path, dtype=str)  # read all as str; we control parsing
    return clean_orders(raw)