-- =============================================================================
-- 03_cohort_retention.sql : monthly cohort retention
-- A customer's COHORT is the month of their first purchase. Retention for
-- "month N" = % of that cohort who bought again N months after the first one.
-- =============================================================================

-- name: cohort_retention
-- Long format: one row per (cohort_month, months_since_first).
-- Month 0 is always 100% by definition.
WITH customer_months AS (
    -- each customer's distinct active months
    SELECT DISTINCT customer_id, order_month
    FROM    orders
),
first_purchase AS (
    SELECT  customer_id,
            order_month,
            MIN(order_month) OVER (PARTITION BY customer_id) AS cohort_month
    FROM    customer_months
),
activity AS (
    SELECT  cohort_month,
            customer_id,
            (CAST(strftime('%Y', order_month) AS INTEGER)
               - CAST(strftime('%Y', cohort_month) AS INTEGER)) * 12
          + (CAST(strftime('%m', order_month) AS INTEGER)
               - CAST(strftime('%m', cohort_month) AS INTEGER)) AS months_since_first
    FROM    first_purchase
),
counts AS (
    SELECT  cohort_month,
            months_since_first,
            COUNT(DISTINCT customer_id) AS active_customers
    FROM    activity
    GROUP BY cohort_month, months_since_first
)
SELECT  cohort_month,
        months_since_first,
        active_customers,
        FIRST_VALUE(active_customers) OVER (
            PARTITION BY cohort_month ORDER BY months_since_first) AS cohort_size,
        ROUND(100.0 * active_customers / FIRST_VALUE(active_customers) OVER (
            PARTITION BY cohort_month ORDER BY months_since_first), 1) AS retention_pct
FROM    counts
ORDER BY cohort_month, months_since_first;

-- name: cohort_summary
-- One row per cohort: size, and retention at months 1, 3 and 6.
WITH customer_months AS (
    SELECT DISTINCT customer_id, order_month FROM orders
),
first_purchase AS (
    SELECT  customer_id, order_month,
            MIN(order_month) OVER (PARTITION BY customer_id) AS cohort_month
    FROM    customer_months
),
activity AS (
    SELECT  cohort_month, customer_id,
            (CAST(strftime('%Y', order_month) AS INTEGER)
               - CAST(strftime('%Y', cohort_month) AS INTEGER)) * 12
          + (CAST(strftime('%m', order_month) AS INTEGER)
               - CAST(strftime('%m', cohort_month) AS INTEGER)) AS m
    FROM    first_purchase
)
SELECT  cohort_month,
        COUNT(DISTINCT CASE WHEN m = 0 THEN customer_id END) AS cohort_size,
        ROUND(100.0 * COUNT(DISTINCT CASE WHEN m = 1 THEN customer_id END)
              / COUNT(DISTINCT CASE WHEN m = 0 THEN customer_id END), 1) AS retention_m1,
        ROUND(100.0 * COUNT(DISTINCT CASE WHEN m = 3 THEN customer_id END)
              / COUNT(DISTINCT CASE WHEN m = 0 THEN customer_id END), 1) AS retention_m3,
        ROUND(100.0 * COUNT(DISTINCT CASE WHEN m = 6 THEN customer_id END)
              / COUNT(DISTINCT CASE WHEN m = 0 THEN customer_id END), 1) AS retention_m6
FROM    activity
GROUP BY cohort_month
ORDER BY cohort_month;