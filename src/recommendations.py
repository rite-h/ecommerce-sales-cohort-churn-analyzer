"""Rule-based retention and upsell recommendations per customer segment.

A segment = churn tier x value band:
  * churn tier  : Active / Watchlist / Dormant   (from the churn SQL, driven by
                  the dashboard's inactivity thresholds)
  * value band  : High value = top 30% of customers by lifetime spend
                  (spend_decile <= HIGH_VALUE_DECILE), otherwise Standard

Each segment gets a priority (1 = act first), customer counts, the lifetime
revenue riding on it, and a concrete action plus a category upsell hint
taken from the category margin/revenue results.
"""
from __future__ import annotations

import pandas as pd

HIGH_VALUE_DECILE = 3  # deciles 1-3 = top 30% of spenders

ACTIVE = "Active"
WATCHLIST = "Watchlist / At-Risk"
DORMANT = "Dormant / Churned"
HIGH, STD = "High value", "Standard"

# (tier, band) -> (priority, action template)
PLAYBOOK: dict[tuple[str, str], tuple[int, str]] = {
    (WATCHLIST, HIGH): (1,
        "Act now, before they lapse. Send a personal check-in email, add a small "
        "time-limited incentive (for example free shipping), and let customer support "
        "follow up with the largest accounts."),
    (DORMANT, HIGH): (2,
        "Run a reactivation campaign with a stronger offer (for example 15-20% off a "
        "returning-customer order) and a short survey on why they left. These were "
        "the most valuable customers, so a bigger win-back budget is justified."),
    (ACTIVE, HIGH): (3,
        "Protect and grow them: loyalty tier or early access, personalised "
        "recommendations, and referral or review requests. Avoid blanket discounts, "
        "since they already buy often."),
    (WATCHLIST, STD): (4,
        "Automated reminder sequence around day {watchlist_days} since the last order, "
        "with a light incentive and products related to their previous purchase."),
    (ACTIVE, STD): (5,
        "Drive the next purchase: post-purchase email series, cross-sell suggestions, "
        "and a free-shipping threshold set slightly above their average order value."),
    (DORMANT, STD): (6,
        "Low-cost automated win-back (one or two emails after {dormant_days} days). "
        "If there is no response, suppress them from paid campaigns to save budget."),
}


def value_band(decile: int) -> str:
    return HIGH if decile <= HIGH_VALUE_DECILE else STD


def _upsell_hint(categories: pd.DataFrame) -> str:
    """Build a category upsell sentence from category_performance results."""
    if categories is None or categories.empty:
        return "Recommend your highest-margin categories in campaigns."
    margin_leader = categories.sort_values("margin_pct", ascending=False).iloc[0]
    revenue_leader = categories.sort_values("revenue", ascending=False).iloc[0]
    hint = (f"Feature {margin_leader['category']} in campaigns "
            f"(highest margin, {margin_leader['margin_pct']:.1f}%).")
    if revenue_leader["category"] != margin_leader["category"]:
        hint += (f" Use {revenue_leader['category']} (largest revenue, "
                 f"{revenue_leader['revenue_share_pct']:.1f}% of sales) as the entry product.")
    return hint


def segment_recommendations(customers: pd.DataFrame, categories: pd.DataFrame,
                            watchlist_days: int = 60, dormant_days: int = 120) -> pd.DataFrame:
    """Return one row per segment, ordered by priority.

    customers : run_query('customer_churn_tiers')
    categories: run_query('category_performance')
    """
    df = customers.copy()
    df["value_band"] = df["spend_decile"].apply(value_band)
    total = len(df)
    upsell = _upsell_hint(categories)

    rows = []
    for (tier, band), (priority, template) in PLAYBOOK.items():
        sub = df[(df["churn_tier"] == tier) & (df["value_band"] == band)]
        rows.append({
            "priority": priority,
            "segment": f"{tier} | {band}",
            "churn_tier": tier,
            "value_band": band,
            "customers": len(sub),
            "pct_of_customers": round(100 * len(sub) / total, 1) if total else 0.0,
            "lifetime_revenue": round(float(sub["total_spend"].sum()), 2),
            "avg_days_since_last_order": round(float(sub["days_since_last_order"].mean()), 0)
                                          if len(sub) else 0.0,
            "action": template.format(watchlist_days=watchlist_days, dormant_days=dormant_days),
            "upsell": upsell,
        })
    return pd.DataFrame(rows).sort_values("priority").reset_index(drop=True)