import pandas as pd
import pytest

from src.cleaning import clean_orders, parse_timestamps
from src.config import RAW_COLUMNS


def _row(**over):
    base = dict(order_id="O1", customer_id="C1", order_timestamp="2024-01-05 10:00:00",
                product_id="P1", product_name="Widget", category="Books", quantity="2",
                unit_price="10.0", unit_cost="6.0", order_status="completed", country="India")
    base.update(over)
    return base


def _df(*rows):
    return pd.DataFrame(rows, columns=RAW_COLUMNS)


def test_report_reconciles_and_counts_each_rule():
    raw = _df(
        _row(),                                              # good
        _row(order_id="O2", order_timestamp=None),           # missing ts
        _row(order_id="O3", order_timestamp="garbage"),      # bad ts
        _row(order_id="O4", customer_id=None),               # missing key
        _row(),                                              # exact duplicate
        _row(order_id="O5", quantity="0"),                   # zero qty
        _row(order_id="O6", quantity="-3"),                  # negative qty
        _row(order_id="O7", unit_price="-1"),                # negative price
        _row(order_id="O8", order_status="Cancelled "),      # canceled (messy)
    )
    clean, rep = clean_orders(raw)
    dropped = {r.rule: r.rows_dropped for r in rep.rules}
    assert dropped == {"missing_or_bad_timestamp": 2, "missing_keys": 1,
                       "duplicate_rows": 1, "invalid_quantity": 2,
                       "invalid_price": 1, "canceled_orders": 1}
    assert rep.rows_in == 9 and rep.rows_out == len(clean) == 1
    assert rep.reconciles()


def test_whitespace_and_case_normalized_before_dedup():
    raw = _df(_row(product_name="Widget"), _row(product_name="  Widget  "))
    clean, rep = clean_orders(raw)
    assert len(clean) == 1


def test_category_casing_canonicalized():
    raw = _df(_row(order_id="O1", category="Books"), _row(order_id="O2", category="BOOKS"),
              _row(order_id="O3", category="Books"))
    clean, _ = clean_orders(raw)
    assert set(clean["category"]) == {"Books"}


def test_mixed_timestamp_formats():
    s = pd.Series(["2024-03-01 09:30:00", "01/03/2024 09:30", "nope", None])
    out = parse_timestamps(s)
    assert out.iloc[0] == out.iloc[1] == pd.Timestamp("2024-03-01 09:30")
    assert out.iloc[2:].isna().all()


def test_invalid_cost_nulled_not_dropped():
    clean, _ = clean_orders(_df(_row(unit_cost="-5")))
    assert len(clean) == 1 and clean["unit_cost"].isna().all()


def test_missing_columns_raises():
    with pytest.raises(ValueError):
        clean_orders(pd.DataFrame({"order_id": ["O1"]}))
        