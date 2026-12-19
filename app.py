"""E-Commerce Sales, Cohort & Churn Analyzer - Streamlit dashboard.

Run:
    streamlit run app.py
"""
from __future__ import annotations

import datetime as dt

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src.charts import plot_revenue_aov_trend
from src.config import DB_PATH
from src.queries import run_query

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