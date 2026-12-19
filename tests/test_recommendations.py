import pandas as pd

from src.recommendations import (ACTIVE, DORMANT, HIGH, STD, WATCHLIST,
                                 segment_recommendations, value_band)


def _customers():
    return pd.DataFrame({
        "customer_id": ["A", "B", "C", "D", "E"],
        "churn_tier": [ACTIVE, WATCHLIST, WATCHLIST, DORMANT, DORMANT],
        "spend_decile": [1, 2, 9, 3, 10],
        "total_spend": [1000.0, 800.0, 50.0, 700.0, 20.0],
        "days_since_last_order": [10, 70, 90, 200, 300],
    })


def _categories():
    return pd.DataFrame({
        "category": ["Electronics", "Beauty"],
        "revenue": [900.0, 100.0],
        "margin_pct": [18.0, 62.0],
        "revenue_share_pct": [90.0, 10.0],
    })


def test_value_band_boundary():
    assert value_band(3) == HIGH and value_band(4) == STD


def test_one_row_per_segment_sorted_by_priority():
    out = segment_recommendations(_customers(), _categories())
    assert len(out) == 6
    assert out["priority"].tolist() == [1, 2, 3, 4, 5, 6]
    assert out.iloc[0]["churn_tier"] == WATCHLIST and out.iloc[0]["value_band"] == HIGH


def test_counts_and_revenue_add_up():
    out = segment_recommendations(_customers(), _categories())
    assert out["customers"].sum() == 5
    assert abs(out["lifetime_revenue"].sum() - 2570.0) < 1e-6
    row = out[(out.churn_tier == DORMANT) & (out.value_band == HIGH)].iloc[0]
    assert row["customers"] == 1 and row["lifetime_revenue"] == 700.0


def test_upsell_uses_margin_and_revenue_leaders():
    out = segment_recommendations(_customers(), _categories())
    hint = out.iloc[0]["upsell"]
    assert "Beauty" in hint and "Electronics" in hint


def test_thresholds_appear_in_action_text():
    out = segment_recommendations(_customers(), _categories(), watchlist_days=45, dormant_days=100)
    texts = " ".join(out["action"])
    assert "day 45" in texts and "100 days" in texts


def test_empty_categories_does_not_crash():
    out = segment_recommendations(_customers(), pd.DataFrame())
    assert "highest-margin" in out.iloc[0]["upsell"]