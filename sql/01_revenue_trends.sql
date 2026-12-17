-- =============================================================================
-- 01_revenue_trends.sql : revenue, order volume and Average Order Value (AOV)
-- Each query starts with a "-- name: <query_name>" marker so src/queries.py
-- can load it by name. Optional filters (pass None to skip):
--   :start_date  'YYYY-MM-DD'   :end_date  'YYYY-MM-DD'   :category  'Books'
-- =============================================================================

-- name: daily_revenue
-- Daily revenue, orders, AOV and a 7-day moving average of revenue.
WITH daily AS (
    SELECT  order_date,
            SUM(line_revenue)        AS revenue,
            COUNT(DISTINCT order_id) AS orders
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY order_date
)
SELECT  order_date,
        ROUND(revenue, 2)                      AS revenue,
        orders,
        ROUND(revenue * 1.0 / orders, 2)       AS aov,
        ROUND(AVG(revenue) OVER (
              ORDER BY order_date
              ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2) AS revenue_7d_avg
FROM    daily
ORDER BY order_date;

-- name: monthly_revenue
-- Monthly revenue, orders, unique customers, AOV and month-over-month growth.
WITH monthly AS (
    SELECT  order_month,
            SUM(line_revenue)           AS revenue,
            COUNT(DISTINCT order_id)    AS orders,
            COUNT(DISTINCT customer_id) AS customers
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY order_month
)
SELECT  order_month,
        ROUND(revenue, 2)                  AS revenue,
        orders,
        customers,
        ROUND(revenue * 1.0 / orders, 2)   AS aov,
        ROUND(100.0 * (revenue - LAG(revenue) OVER (ORDER BY order_month))
              / LAG(revenue) OVER (ORDER BY order_month), 1) AS mom_growth_pct
FROM    monthly
ORDER BY order_month;