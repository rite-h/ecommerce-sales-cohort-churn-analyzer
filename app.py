"""E-Commerce Sales, Cohort & Churn Analyzer - Streamlit dashboard.

Run:
    streamlit run app.py
"""
from __future__ import annotations

import datetime as dt

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src.charts import (plot_category_breakdown, plot_churn_distribution,
 plot_cohort_heatmap, plot_revenue_aov_trend)
from src.config import DB_PATH
from src.queries import run_query
from src.recommendations import segment_recommendations, value_band
st.set_page_config(page_title="E-Commerce Analyzer", page_icon="📊", layout="wide")


# --------------------------------------------------------------------------- #
# Data access
# --------------------------------------------------------------------------- #
@st.cache_resource(show_spinner="Building database from sample data (first run only)...")
def ensure_database() -> bool:
    """If the SQLite file doesn't exist yet, generate sample data and build it."""
    if not DB_PATH.exists():
        from src.loader import run_pipeline
        run_pipeline()
    return True


@st.cache_data(show_spinner=False)
def q(name: str, **params) -> pd.DataFrame:
    """Cached wrapper around run_query so filters feel instant."""
    return run_query(name, **params)


ensure_database()

# --------------------------------------------------------------------------- #
# Sidebar filters
# --------------------------------------------------------------------------- #
st.sidebar.header("Filters")

bounds = q("daily_revenue")["order_date"]
min_date, max_date = dt.date.fromisoformat(bounds.min()), dt.date.fromisoformat(bounds.max())

date_range = st.sidebar.date_input("Date range", value=(min_date, max_date),
                                   min_value=min_date, max_value=max_date)
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_date, end_date = date_range
else:  # user is mid-selection (only one date picked so far)
    start_date, end_date = min_date, max_date

categories = ["All"] + q("category_performance")["category"].tolist()
category_choice = st.sidebar.selectbox("Category", categories)
category = None if category_choice == "All" else category_choice

st.sidebar.subheader("Inactivity thresholds (days)")
watchlist_days = st.sidebar.slider("Watchlist / At-Risk after", 15, 180, 60, step=5)
dormant_days = st.sidebar.slider("Dormant / Churned after", 30, 365, 120, step=5)
if dormant_days <= watchlist_days:
    st.sidebar.warning("Dormant threshold must be larger than the watchlist threshold.")
    dormant_days = watchlist_days + 5

filters = dict(start_date=start_date.isoformat(), end_date=end_date.isoformat(), category=category)

# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #
st.title("📊 E-Commerce Sales, Cohort & Churn Analyzer")
st.caption(f"Showing {start_date:%d %b %Y} to {end_date:%d %b %Y} | "
           f"Category: {category_choice}. Sample data is synthetic.")

# --------------------------------------------------------------------------- #
# Section 1: Overview (KPI cards + revenue trend)
# --------------------------------------------------------------------------- #
st.header("1. Overview")

monthly = q("monthly_revenue", **filters)
customers = q("customer_summary", **filters)

if monthly.empty:
    st.warning("No orders match these filters. Try a wider date range or another category.")
    st.stop()

total_revenue = monthly["revenue"].sum()
total_orders = int(monthly["orders"].sum())
total_customers = len(customers)
aov = total_revenue / total_orders
repeat_rate = 100 * (customers["orders"] > 1).mean()

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Total revenue", f"{total_revenue:,.0f}")
c2.metric("Orders", f"{total_orders:,}")
c3.metric("Customers", f"{total_customers:,}")
c4.metric("Avg order value", f"{aov:,.2f}")
c5.metric("Repeat purchase rate", f"{repeat_rate:.1f}%")

fig = plot_revenue_aov_trend(monthly)
st.pyplot(fig)
plt.close(fig)

with st.expander("Show monthly data"):
    st.dataframe(monthly, hide_index=True)


# --------------------------------------------------------------------------- #
# Section 2: Cohort retention
# --------------------------------------------------------------------------- #
st.header("2. Cohort retention")
st.caption("A cohort = customers whose first purchase was in the same month. "
           "Cohorts are always computed on the full order history, so the date "
           "and category filters above do not apply here.")

retention = q("cohort_retention")
max_months = st.slider("Months to show", 3, 24, 12)

fig = plot_cohort_heatmap(retention, max_months=max_months)
st.pyplot(fig)
plt.close(fig)

cohort_summary = q("cohort_summary").rename(columns={
    "cohort_month": "Cohort", "cohort_size": "Customers",
    "retention_m1": "Month 1 %", "retention_m3": "Month 3 %", "retention_m6": "Month 6 %"})
with st.expander("Show cohort summary table"):
    st.dataframe(cohort_summary, hide_index=True)

# --------------------------------------------------------------------------- #
# Section 3: Category and product performance
# --------------------------------------------------------------------------- #
st.header("3. Category and product performance")
st.caption("The category dropdown is ignored for the comparison below so all "
           "categories stay visible; the date range still applies.")

cat_perf = q("category_performance", start_date=filters["start_date"], end_date=filters["end_date"])

fig = plot_category_breakdown(cat_perf)
st.pyplot(fig)
plt.close(fig)

st.subheader("Revenue vs margin segments")
st.dataframe(cat_perf[["category", "revenue", "gross_profit", "margin_pct",
                       "revenue_share_pct", "segment"]], hide_index=True)

st.subheader("Top 10 products")
products = q("product_performance", **filters).head(10)
st.dataframe(products[["product_name", "category", "revenue", "units", "margin_pct"]],
             hide_index=True)


# --------------------------------------------------------------------------- #
# Section 4: Churn risk and inactivity
# --------------------------------------------------------------------------- #
st.header("4. Churn risk and inactivity")
st.caption(f"Tiers use the sidebar thresholds: Active = last order within {watchlist_days} days, "
           f"Watchlist / At-Risk = up to {dormant_days} days, Dormant / Churned = longer. "
           "Days are counted back from the last order date in the data. "
           "Date and category filters do not apply here.")

churn_params = dict(watchlist_days=watchlist_days, dormant_days=dormant_days)
tier_summary = q("churn_tier_summary", **churn_params)
churn_customers = q("customer_churn_tiers", **churn_params)

tier_order = ["Active", "Watchlist / At-Risk", "Dormant / Churned"]
by_tier = tier_summary.set_index("churn_tier").reindex(tier_order).fillna(0)

tcols = st.columns(3)
for col, tier in zip(tcols, tier_order):
    row = by_tier.loc[tier]
    col.metric(tier, f"{int(row['customers']):,}",
               f"{row['pct_of_customers']:.1f}% of customers | {row['pct_of_revenue']:.1f}% of revenue",
               delta_color="off")

fig = plot_churn_distribution(churn_customers)
st.pyplot(fig)
plt.close(fig)

with st.expander("Show tier summary table"):
    st.dataframe(tier_summary, hide_index=True)

# --------------------------------------------------------------------------- #
# Section 5: Customer and cohort lookup
# --------------------------------------------------------------------------- #
st.header("5. Customer and cohort lookup")
tab_customer, tab_cohort = st.tabs(["Customer lookup", "Cohort lookup"])

with tab_customer:
    customer_ids = sorted(churn_customers["customer_id"])
    chosen = st.selectbox("Customer ID (type to search)", customer_ids)
    row = churn_customers[churn_customers["customer_id"] == chosen].iloc[0]

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Churn tier", row["churn_tier"])
    m2.metric("Orders", int(row["orders"]))
    m3.metric("Lifetime spend", f"{row['total_spend']:,.2f}")
    m4.metric("Days since last order", int(row["days_since_last_order"]))
    st.caption(f"First order: {row['first_order_date']} | Last order: {row['last_order_date']} | "
               f"Spend decile: {int(row['spend_decile'])} (1 = top 10% of customers)")
    st.dataframe(q("customer_orders", customer_id=chosen), hide_index=True)

with tab_cohort:
    cohort_choice = st.selectbox("Cohort (first purchase month)",
                                 sorted(retention["cohort_month"].unique()))
    cohort_rows = retention[retention["cohort_month"] == cohort_choice]
    size = int(cohort_rows["cohort_size"].iloc[0])
    st.metric("Customers in cohort", f"{size:,}")
    st.line_chart(cohort_rows.set_index("months_since_first")["retention_pct"],
                  y_label="Retention %", x_label="Months since first purchase")
    st.dataframe(cohort_rows[["months_since_first", "active_customers", "retention_pct"]],
                 hide_index=True)

 
# --------------------------------------------------------------------------- #
# Section 6: Recommendations per segment
# --------------------------------------------------------------------------- #
st.header("6. Retention and upsell recommendations")
st.caption("Segments combine the churn tier (sidebar thresholds) with a value band: "
           "High value = top 30% of customers by lifetime spend. Priority 1 = act first. "
           "Upsell hints come from the category margin and revenue results above.")

recs = segment_recommendations(churn_customers, cat_perf,
                               watchlist_days=watchlist_days, dormant_days=dormant_days)

st.dataframe(
    recs[["priority", "segment", "customers", "pct_of_customers",
          "lifetime_revenue", "avg_days_since_last_order"]],
    hide_index=True)

for _, r in recs.iterrows():
    with st.expander(f"Priority {r['priority']}: {r['segment']} "
                     f"({r['customers']:,} customers)"):
        st.markdown(f"**Lifetime revenue at stake:** {r['lifetime_revenue']:,.0f}  \n"
                    f"**Average days since last order:** {r['avg_days_since_last_order']:.0f}")
        st.markdown(f"**Retention action:** {r['action']}")
        st.markdown(f"**Upsell:** {r['upsell']}")

st.subheader("Download a customer list")
segment_choice = st.selectbox("Segment", recs["segment"].tolist())
tier_name, band_name = [x.strip() for x in segment_choice.split("|")]
export = churn_customers[
    (churn_customers["churn_tier"] == tier_name)
    & (churn_customers["spend_decile"].apply(value_band) == band_name)
].sort_values("total_spend", ascending=False)
st.write(f"{len(export):,} customers in this segment")
st.download_button("Download CSV", export.to_csv(index=False).encode("utf-8"),
                   file_name="segment_customers.csv", mime="text/csv")   