"""Reusable chart functions (Matplotlib + Seaborn).

Every function takes a DataFrame (usually straight from src.queries.run_query)
and RETURNS a matplotlib Figure. That makes them usable in two places:
  * Streamlit:  st.pyplot(fig)
  * Files:      save_figure(fig, "name.png")   or   python -m src.charts

Run all charts to PNG files:
    python -m src.charts
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import pandas as pd
import seaborn as sns

from src.config import FIG_DIR

sns.set_theme(style="whitegrid", context="notebook")

TIER_COLORS = {
    "Active": "#2a9d8f",
    "Watchlist / At-Risk": "#e9c46a",
    "Dormant / Churned": "#e76f51",
}


def save_figure(fig: plt.Figure, filename: str, out_dir: Path = FIG_DIR) -> Path:
    """Save a figure as PNG into reports/figures/ and close it."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / filename
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_revenue_aov_trend(monthly: pd.DataFrame) -> plt.Figure:
    """Monthly revenue (bars) with Average Order Value (line, right axis).
    Input: run_query('monthly_revenue')."""
    fig, ax1 = plt.subplots(figsize=(11, 5))
    x = pd.to_datetime(monthly["order_month"])
    ax1.bar(x, monthly["revenue"], width=22, color="#264653", alpha=0.85, label="Revenue")
    ax1.set_ylabel("Revenue")
    ax1.yaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))
    ax1.grid(False)

    ax2 = ax1.twinx()
    ax2.plot(x, monthly["aov"], color="#e76f51", marker="o", linewidth=2, label="AOV")
    ax2.set_ylabel("Average Order Value")
    ax2.grid(False)

    ax1.set_title("Monthly Revenue and Average Order Value")
    ax1.tick_params(axis="x", rotation=45)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left")
    fig.tight_layout()
    return fig


def plot_cohort_heatmap(retention_long: pd.DataFrame, max_months: int = 12) -> plt.Figure:
    """Cohort retention heatmap (rows = cohort month, columns = months since first).
    Input: run_query('cohort_retention')."""
    matrix = retention_long.pivot(index="cohort_month", columns="months_since_first",
                                  values="retention_pct")
    matrix = matrix.loc[:, matrix.columns <= max_months]
    matrix.index = pd.to_datetime(matrix.index).strftime("%Y-%m")

    fig, ax = plt.subplots(figsize=(12, max(5, 0.38 * len(matrix))))
    sns.heatmap(matrix, annot=True, fmt=".0f", cmap="YlGnBu", vmin=0, vmax=60,
                linewidths=0.5, cbar_kws={"label": "Retention %"}, ax=ax)
    ax.set_title("Monthly Cohort Retention (%)")
    ax.set_xlabel("Months since first purchase")
    ax.set_ylabel("Cohort (first purchase month)")
    fig.tight_layout()
    return fig


def plot_category_breakdown(categories: pd.DataFrame) -> plt.Figure:
    """Two panels: revenue by category and gross margin % by category.
    Input: run_query('category_performance')."""
    df = categories.sort_values("revenue", ascending=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5), sharey=True)

    ax1.barh(df["category"], df["revenue"], color="#264653")
    ax1.set_title("Revenue by Category")
    ax1.xaxis.set_major_formatter(mtick.StrMethodFormatter("{x:,.0f}"))

    ax2.barh(df["category"], df["margin_pct"], color="#2a9d8f")
    ax2.set_title("Gross Margin % by Category")
    ax2.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    for i, v in enumerate(df["margin_pct"]):
        ax2.text(v + 0.5, i, f"{v:.1f}%", va="center", fontsize=9)

    fig.tight_layout()
    return fig


def plot_churn_distribution(customers: pd.DataFrame) -> plt.Figure:
    """Left: customers per churn tier. Right: histogram of days since last order.
    Input: run_query('customer_churn_tiers')."""
    order = ["Active", "Watchlist / At-Risk", "Dormant / Churned"]
    counts = customers["churn_tier"].value_counts().reindex(order).fillna(0)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))
    ax1.bar(counts.index, counts.values, color=[TIER_COLORS[t] for t in counts.index])
    ax1.set_title("Customers by Churn Tier")
    ax1.set_ylabel("Customers")
    for i, v in enumerate(counts.values):
        ax1.text(i, v, f"{int(v):,}", ha="center", va="bottom")
    ax1.tick_params(axis="x", rotation=10)

    sns.histplot(customers["days_since_last_order"], bins=30, color="#264653", ax=ax2)
    ax2.set_title("Days Since Last Order")
    ax2.set_xlabel("Days since last order")
    ax2.set_ylabel("Customers")
    fig.tight_layout()
    return fig


def generate_all(out_dir: Path = FIG_DIR) -> list[Path]:
    """Build every chart from the database and save PNGs."""
    from src.queries import run_query
    return [
        save_figure(plot_revenue_aov_trend(run_query("monthly_revenue")), "revenue_aov_trend.png", out_dir),
        save_figure(plot_cohort_heatmap(run_query("cohort_retention")), "cohort_retention_heatmap.png", out_dir),
        save_figure(plot_category_breakdown(run_query("category_performance")), "category_breakdown.png", out_dir),
        save_figure(plot_churn_distribution(run_query("customer_churn_tiers")), "churn_distribution.png", out_dir),
    ]


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")  # no pop-up windows; just write files
    for p in generate_all():
        print("Saved", p)