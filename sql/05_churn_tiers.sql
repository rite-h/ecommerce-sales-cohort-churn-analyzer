-- =============================================================================
-- 05_churn_tiers.sql : recency, repeat purchase rate and churn risk tiers
-- Optional parameters (pass None to use the default):
--   :snapshot_date   'YYYY-MM-DD'  "today" for the analysis (default: last order date in data)
--   :watchlist_days  default 60    days since last order before a customer is At-Risk
--   :dormant_days    default 120   days since last order before a customer is Dormant
-- Tiers:  Active (<= watchlist_days) | Watchlist / At-Risk | Dormant / Churned (> dormant_days)
-- =============================================================================

-- name: customer_churn_tiers
-- One row per customer with recency (days since last order) and a risk tier.
WITH params AS (
    SELECT  COALESCE(:snapshot_date, (SELECT MAX(order_date) FROM orders)) AS snapshot_date,
            COALESCE(:watchlist_days, 60)                                  AS watchlist_days,
            COALESCE(:dormant_days, 120)                                   AS dormant_days
),
per_customer AS (
    SELECT  o.customer_id,
            COUNT(DISTINCT o.order_id) AS orders,
            MIN(o.order_date)          AS first_order_date,
            MAX(o.order_date)          AS last_order_date,
            SUM(oi.line_revenue)       AS total_spend
    FROM    orders o
    JOIN    order_items oi ON oi.order_id = o.order_id
    GROUP BY o.customer_id
)
SELECT  pc.customer_id,
        pc.orders,
        ROUND(pc.total_spend, 2)                                   AS total_spend,
        pc.first_order_date,
        pc.last_order_date,
        CAST(julianday(p.snapshot_date) - julianday(pc.last_order_date) AS INTEGER) AS days_since_last_order,
        CASE WHEN pc.orders > 1 THEN 1 ELSE 0 END                  AS is_repeat_customer,
        CASE
            WHEN julianday(p.snapshot_date) - julianday(pc.last_order_date) <= p.watchlist_days THEN 'Active'
            WHEN julianday(p.snapshot_date) - julianday(pc.last_order_date) <= p.dormant_days   THEN 'Watchlist / At-Risk'
            ELSE 'Dormant / Churned'
        END                                                        AS churn_tier,
        NTILE(10) OVER (ORDER BY pc.total_spend DESC)              AS spend_decile
FROM    per_customer pc
CROSS JOIN params p
ORDER BY days_since_last_order DESC;

-- name: churn_tier_summary
-- Customers and revenue by tier (counts + share), repeat buyers inside each tier.
WITH params AS (
    SELECT  COALESCE(:snapshot_date, (SELECT MAX(order_date) FROM orders)) AS snapshot_date,
            COALESCE(:watchlist_days, 60)                                  AS watchlist_days,
            COALESCE(:dormant_days, 120)                                   AS dormant_days
),
per_customer AS (
    SELECT  o.customer_id,
            COUNT(DISTINCT o.order_id) AS orders,
            MAX(o.order_date)          AS last_order_date,
            SUM(oi.line_revenue)       AS total_spend
    FROM    orders o
    JOIN    order_items oi ON oi.order_id = o.order_id
    GROUP BY o.customer_id
),
tiered AS (
    SELECT  pc.*,
            CASE
                WHEN julianday(p.snapshot_date) - julianday(pc.last_order_date) <= p.watchlist_days THEN 'Active'
                WHEN julianday(p.snapshot_date) - julianday(pc.last_order_date) <= p.dormant_days   THEN 'Watchlist / At-Risk'
                ELSE 'Dormant / Churned'
            END AS churn_tier
    FROM    per_customer pc CROSS JOIN params p
)
SELECT  churn_tier,
        COUNT(*)                                                    AS customers,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)          AS pct_of_customers,
        ROUND(SUM(total_spend), 2)                                  AS lifetime_revenue,
        ROUND(100.0 * SUM(total_spend) / SUM(SUM(total_spend)) OVER (), 1) AS pct_of_revenue,
        SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END)                 AS repeat_customers
FROM    tiered
GROUP BY churn_tier
ORDER BY CASE churn_tier WHEN 'Active' THEN 1 WHEN 'Watchlist / At-Risk' THEN 2 ELSE 3 END;

-- name: repeat_purchase_rate
-- Share of customers with 2+ orders, overall and by first-purchase month cohort.
WITH per_customer AS (
    SELECT  customer_id,
            MIN(order_month)         AS cohort_month,
            COUNT(DISTINCT order_id) AS orders
    FROM    orders
    GROUP BY customer_id
)
SELECT  cohort_month,
        COUNT(*)                                            AS customers,
        SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END)         AS repeat_customers,
        ROUND(100.0 * SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END) / COUNT(*), 1) AS repeat_rate_pct
FROM    per_customer
GROUP BY cohort_month
UNION ALL
SELECT  'ALL', COUNT(*),
        SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END),
        ROUND(100.0 * SUM(CASE WHEN orders > 1 THEN 1 ELSE 0 END) / COUNT(*), 1)
FROM    per_customer
ORDER BY cohort_month;