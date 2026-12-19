-- =============================================================================
-- 04_products.sql : category and product performance (revenue vs margin)
-- Optional filters (pass None to skip): :start_date, :end_date, :category
-- Margin uses only lines where the unit cost is known (line_cost IS NOT NULL).
-- =============================================================================

-- name: category_performance
-- Revenue, profit, margin, revenue share, ranks and a quadrant label.
-- 'High' = top half of categories by that measure (NTILE(2)).
WITH cat AS (
    SELECT  category,
            SUM(line_revenue)                                         AS revenue,
            SUM(quantity)                                             AS units,
            COUNT(DISTINCT order_id)                                  AS orders,
            SUM(CASE WHEN line_cost IS NOT NULL
                     THEN line_revenue - line_cost END)               AS gross_profit,
            SUM(CASE WHEN line_cost IS NOT NULL
                     THEN line_revenue END)                           AS revenue_with_cost
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY category
),
scored AS (
    SELECT  category,
            ROUND(revenue, 2)                                AS revenue,
            units,
            orders,
            ROUND(gross_profit, 2)                           AS gross_profit,
            ROUND(100.0 * gross_profit / revenue_with_cost, 1) AS margin_pct,
            ROUND(100.0 * revenue / SUM(revenue) OVER (), 1) AS revenue_share_pct,
            DENSE_RANK() OVER (ORDER BY revenue DESC)        AS revenue_rank,
            DENSE_RANK() OVER (ORDER BY 1.0 * gross_profit / revenue_with_cost DESC) AS margin_rank,
            NTILE(2) OVER (ORDER BY revenue DESC)            AS revenue_half,  -- 1 = top half
            NTILE(2) OVER (ORDER BY 1.0 * gross_profit / revenue_with_cost DESC) AS margin_half
    FROM    cat
)
SELECT  category, revenue, units, orders, gross_profit, margin_pct,
        revenue_share_pct, revenue_rank, margin_rank,
        CASE
            WHEN revenue_half = 1 AND margin_half = 1 THEN 'Star (high revenue, high margin)'
            WHEN revenue_half = 1                     THEN 'Volume driver (high revenue, low margin)'
            WHEN margin_half = 1                      THEN 'Niche earner (low revenue, high margin)'
            ELSE 'Underperformer'
        END AS segment
FROM    scored
ORDER BY revenue DESC;

-- name: product_performance
-- One row per product with its rank inside its own category.
WITH prod AS (
    SELECT  product_id,
            product_name,
            category,
            SUM(line_revenue)  AS revenue,
            SUM(quantity)      AS units,
            SUM(CASE WHEN line_cost IS NOT NULL
                     THEN line_revenue - line_cost END) AS gross_profit,
            SUM(CASE WHEN line_cost IS NOT NULL
                     THEN line_revenue END)             AS revenue_with_cost
    FROM    v_order_lines
    WHERE   (:start_date IS NULL OR order_date >= :start_date)
      AND   (:end_date   IS NULL OR order_date <= :end_date)
      AND   (:category   IS NULL OR category = :category)
    GROUP BY product_id, product_name, category
)
SELECT  product_id,
        product_name,
        category,
        ROUND(revenue, 2)      AS revenue,
        units,
        ROUND(gross_profit, 2) AS gross_profit,
        ROUND(100.0 * gross_profit / revenue_with_cost, 1) AS margin_pct,
        DENSE_RANK() OVER (PARTITION BY category ORDER BY revenue DESC) AS rank_in_category,
        DENSE_RANK() OVER (ORDER BY revenue DESC)                       AS overall_rank
FROM    prod
ORDER BY revenue DESC;