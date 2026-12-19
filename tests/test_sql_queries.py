"""Tests that every SQL query returns numbers we can verify by hand.
See tests/conftest.py for the 5-order dataset these expectations come from."""
import pandas as pd
import pytest

from src.queries import list_queries, run_query
from tests.conftest import make_db


def test_all_expected_queries_are_registered():
    expected = {"daily_revenue", "monthly_revenue", "customer_summary",
                "purchase_frequency", "cohort_retention", "cohort_summary",
                "category_performance", "product_performance",
                "customer_churn_tiers", "churn_tier_summary",
                "repeat_purchase_rate", "customer_orders"}
    assert expected <= set(list_queries())


def test_unknown_query_raises(db):
    with pytest.raises(KeyError):
        run_query("does_not_exist", db_path=db)


# ---------------------------- revenue trends ------------------------------- #
def test_monthly_revenue_aov_and_growth(db):
    m = run_query("monthly_revenue", db_path=db).set_index("order_month")
    assert m["revenue"].to_dict() == {"2024-01-01": 130.0, "2024-02-01": 20.0,
                                      "2024-03-01": 40.0, "2024-04-01": 10.0}
    assert m.loc["2024-01-01", "orders"] == 2
    assert m.loc["2024-01-01", "customers"] == 2
    assert m.loc["2024-01-01", "aov"] == 65.0
    assert pd.isna(m.loc["2024-01-01", "mom_growth_pct"])       # no previous month
    assert m.loc["2024-02-01", "mom_growth_pct"] == -84.6       # (20-130)/130
    assert m.loc["2024-03-01", "mom_growth_pct"] == 100.0
    assert m.loc["2024-04-01", "mom_growth_pct"] == -75.0


def test_daily_revenue_moving_average(db):
    d = run_query("daily_revenue", db_path=db)
    assert len(d) == 5
    assert d.loc[1, "revenue"] == 110.0
    assert d.loc[1, "revenue_7d_avg"] == 65.0                   # avg(20, 110)


def test_filters_category_and_dates(db):
    books = run_query("monthly_revenue", db_path=db, category="Books")
    assert books.set_index("order_month").loc["2024-01-01", "revenue"] == 30.0
    later = run_query("monthly_revenue", db_path=db, start_date="2024-02-01")
    assert later["order_month"].tolist() == ["2024-02-01", "2024-03-01", "2024-04-01"]
    assert run_query("monthly_revenue", db_path=db, category="Nope").empty


# ------------------------------ customers ---------------------------------- #
def test_customer_summary(db):
    c = run_query("customer_summary", db_path=db).set_index("customer_id")
    assert c.loc["C2", "total_spend"] == 110.0 and c.loc["C2", "spend_rank"] == 1
    assert c.loc["C1", "total_spend"] == 50.0 and c.loc["C1", "orders"] == 3
    assert c.loc["C3", "spend_rank"] == 3
    assert c.loc["C1", "avg_days_between_orders"] == 41.0      # (36 + 46) / 2
    assert pd.isna(c.loc["C2", "avg_days_between_orders"])     # single order
    assert c.loc["C2", "spend_decile"] == 1


def test_purchase_frequency(db):
    f = run_query("purchase_frequency", db_path=db).set_index("order_bucket")
    assert f.loc["1", "customers"] == 2 and f.loc["1", "pct_of_customers"] == 66.7
    assert f.loc["3", "customers"] == 1
    assert f.loc["1", "pct_of_revenue"] == 75.0                 # 150 of 200
    assert f["revenue"].sum() == 200.0


# ------------------------------- cohorts ----------------------------------- #
def test_cohort_retention(db):
    r = run_query("cohort_retention", db_path=db)
    jan = r[r["cohort_month"] == "2024-01-01"].set_index("months_since_first")
    assert jan.loc[0, "cohort_size"] == 2 and jan.loc[0, "retention_pct"] == 100.0
    assert jan.loc[1, "active_customers"] == 1 and jan.loc[1, "retention_pct"] == 50.0
    assert 2 not in jan.index                                   # nobody active in month 2
    assert jan.loc[3, "retention_pct"] == 50.0
    mar = r[r["cohort_month"] == "2024-03-01"]
    assert mar["cohort_size"].iloc[0] == 1 and len(mar) == 1


def test_cohort_summary(db):
    s = run_query("cohort_summary", db_path=db).set_index("cohort_month")
    assert s.loc["2024-01-01", "cohort_size"] == 2
    assert s.loc["2024-01-01", "retention_m1"] == 50.0
    assert s.loc["2024-01-01", "retention_m3"] == 50.0
    assert s.loc["2024-01-01", "retention_m6"] == 0.0


# ------------------------------- products ---------------------------------- #
def test_category_performance_margin_and_segments(db):
    c = run_query("category_performance", db_path=db).set_index("category")
    assert c.loc["Books", "margin_pct"] == 40.0
    assert c.loc["Beauty", "margin_pct"] == 75.0
    assert c.loc["Electronics", "margin_pct"] == 10.0
    assert c.loc["Electronics", "revenue_share_pct"] == 50.0
    assert c.loc["Electronics", "revenue_rank"] == 1 and c.loc["Beauty", "margin_rank"] == 1
    assert c.loc["Beauty", "segment"].startswith("Star")
    assert c.loc["Electronics", "segment"].startswith("Volume driver")
    assert c.loc["Books", "segment"].startswith("Niche earner")


def test_margin_ignores_lines_with_unknown_cost(tmp_path):
    db = make_db(
        tmp_path / "nullcost.db",
        customers=[("C1", "India")],
        products=[("P1", "Known", "Books", 10.0, 6.0), ("P9", "Mystery", "Books", 50.0, None)],
        orders=[("O1", "C1", "2024-01-10")],
        items=[("O1", "P1", 2, 10.0, 6.0), ("O1", "P9", 2, 50.0, None)],
    )
    c = run_query("category_performance", db_path=db).iloc[0]
    assert c["revenue"] == 120.0          # revenue counts everything
    assert c["margin_pct"] == 40.0        # margin uses only the line with a known cost


def test_product_performance_ranks(db):
    p = run_query("product_performance", db_path=db).set_index("product_id")
    assert p.loc["P3", "overall_rank"] == 1 and p.loc["P1", "revenue"] == 40.0
    assert (p["rank_in_category"] == 1).all()                   # one product per category


# --------------------------------- churn ----------------------------------- #
def test_churn_tiers_default_thresholds(db):
    t = run_query("customer_churn_tiers", db_path=db).set_index("customer_id")
    assert t.loc["C1", "days_since_last_order"] == 0            # snapshot = last order date
    assert t.loc["C2", "days_since_last_order"] == 72
    assert t.loc["C3", "days_since_last_order"] == 27
    assert t.loc["C1", "churn_tier"] == "Active"
    assert t.loc["C2", "churn_tier"] == "Watchlist / At-Risk"
    assert t.loc["C3", "churn_tier"] == "Active"
    assert t.loc["C1", "is_repeat_customer"] == 1 and t.loc["C2", "is_repeat_customer"] == 0


def test_churn_tiers_custom_thresholds_and_snapshot(db):
    strict = run_query("customer_churn_tiers", db_path=db,
                       watchlist_days=20, dormant_days=50).set_index("customer_id")
    assert strict.loc["C3", "churn_tier"] == "Watchlist / At-Risk"   # 27 days
    assert strict.loc["C2", "churn_tier"] == "Dormant / Churned"     # 72 days
    later = run_query("customer_churn_tiers", db_path=db, snapshot_date="2024-12-31")
    assert (later["churn_tier"] == "Dormant / Churned").all()


def test_churn_tier_summary_adds_up(db):
    s = run_query("churn_tier_summary", db_path=db).set_index("churn_tier")
    assert s.loc["Active", "customers"] == 2 and s.loc["Watchlist / At-Risk", "customers"] == 1
    assert s["customers"].sum() == 3
    assert round(s["pct_of_revenue"].sum(), 1) == 100.0
    assert s["lifetime_revenue"].sum() == 200.0


def test_repeat_purchase_rate(db):
    r = run_query("repeat_purchase_rate", db_path=db).set_index("cohort_month")
    assert r.loc["ALL", "customers"] == 3 and r.loc["ALL", "repeat_customers"] == 1
    assert r.loc["ALL", "repeat_rate_pct"] == 33.3
    assert r.loc["2024-01-01", "repeat_rate_pct"] == 50.0
    assert r.loc["2024-03-01", "repeat_rate_pct"] == 0.0


def test_customer_orders_newest_first(db):
    o = run_query("customer_orders", db_path=db, customer_id="C1")
    assert o["order_date"].tolist() == ["2024-04-01", "2024-02-15", "2024-01-10"]
    assert o["line_revenue"].sum() == 50.0
    assert run_query("customer_orders", db_path=db, customer_id="NOPE").empty