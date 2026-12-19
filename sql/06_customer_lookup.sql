-- =============================================================================
-- 06_customer_lookup.sql : drill-down for a single customer
-- Required parameter: :customer_id  (e.g. 'C10467')
-- =============================================================================

-- name: customer_orders
-- Every order line a customer has placed, newest first.
SELECT  order_date,
        order_id,
        category,
        product_name,
        quantity,
        ROUND(line_revenue, 2) AS line_revenue
FROM    v_order_lines
WHERE   customer_id = :customer_id
ORDER BY order_date DESC, order_id, product_name;