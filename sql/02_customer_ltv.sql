-- =============================================================================
-- 02_customer_ltv.sql : customer lifetime spend and purchase frequency
-- Optional filters (pass None to skip): :start_date, :end_date, :category
-- =============================================================================

-- name: customer_summary
-- One row per customer: spend, orders, AOV, first/last purchase, average days
-- between orders, spend rank (DENSE_RANK) and spend decile (NTILE).
WITH order_level AS (
    -- one row per (customer, order) with that order's revenue
    SELECT  customer_id,
            order_id,
            order_date,
            SUM(line_revenue) AS order_revenue
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY customer_id, order_id, order_date
),
with_gaps AS (
    -- days since the same customer's previous order (NULL for their first)
    SELECT  customer_id,
            order_date,
            order_revenue,
            julianday(order_date) - julianday(
                LAG(order_date) OVER (PARTITION BY customer_id
                                      ORDER BY order_date, order_id)
            ) AS days_since_prev
    FROM    order_level
),
per_customer AS (
    SELECT  customer_id,
            COUNT(*)                         AS orders,
            ROUND(SUM(order_revenue), 2)     AS total_spend,
            ROUND(AVG(order_revenue), 2)     AS aov,
            MIN(order_date)                  AS first_order_date,
            MAX(order_date)                  AS last_order_date,
            ROUND(AVG(days_since_prev), 1)   AS avg_days_between_orders
    FROM    with_gaps
    GROUP BY customer_id
)
SELECT  pc.*,
        DENSE_RANK() OVER (ORDER BY total_spend DESC) AS spend_rank,
        NTILE(10)    OVER (ORDER BY total_spend DESC) AS spend_decile  -- 1 = top 10%
FROM    per_customer pc
ORDER BY total_spend DESC;

-- name: purchase_frequency
-- How many customers placed 1, 2, 3, 4, 5+ orders, and how much revenue
-- each group brings in.
WITH per_customer AS (
    SELECT  customer_id,
            COUNT(DISTINCT order_id) AS orders,
            SUM(line_revenue)        AS spend
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY customer_id
),
bucketed AS (
    SELECT  CASE WHEN orders >= 5 THEN '5+' ELSE CAST(orders AS TEXT) END AS order_bucket,
            spend
    FROM    per_customer
)
SELECT  order_bucket,
        COUNT(*)                                             AS customers,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)   AS pct_of_customers,
        ROUND(SUM(spend), 2)                                 AS revenue,
        ROUND(100.0 * SUM(spend) / SUM(SUM(spend)) OVER (), 1) AS pct_of_revenue
FROM    bucketed
GROUP BY order_bucket
ORDER BY order_bucket;