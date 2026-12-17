-- =============================================================================
-- 00_schema.sql : relational schema for the E-Commerce analyzer (SQLite)
-- Dates are stored as ISO-8601 text ('YYYY-MM-DD' / 'YYYY-MM-DD HH:MM:SS'),
-- which keeps SQLite's date()/strftime() functions and string sorting correct.
-- =============================================================================

DROP VIEW  IF EXISTS v_order_lines;
DROP TABLE IF EXISTS order_items;
DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id  TEXT PRIMARY KEY,
    country      TEXT
);

CREATE TABLE products (
    product_id    TEXT PRIMARY KEY,
    product_name  TEXT,
    category      TEXT NOT NULL,
    list_price    REAL NOT NULL CHECK (list_price > 0),
    unit_cost     REAL                      -- NULL when source cost was invalid
);

CREATE TABLE orders (
    order_id         TEXT PRIMARY KEY,
    customer_id      TEXT NOT NULL REFERENCES customers(customer_id),
    order_timestamp  TEXT NOT NULL,         -- 'YYYY-MM-DD HH:MM:SS'
    order_date       TEXT NOT NULL,         -- 'YYYY-MM-DD'
    order_month      TEXT NOT NULL,         -- 'YYYY-MM-01'
    order_status     TEXT NOT NULL
);

CREATE TABLE order_items (
    order_item_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id       TEXT NOT NULL REFERENCES orders(order_id),
    product_id     TEXT NOT NULL REFERENCES products(product_id),
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    unit_price     REAL NOT NULL CHECK (unit_price > 0),
    unit_cost      REAL,
    line_revenue   REAL NOT NULL,           -- quantity * unit_price
    line_cost      REAL                     -- quantity * unit_cost (NULL if unknown)
);

CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date     ON orders(order_date);
CREATE INDEX idx_orders_month    ON orders(order_month);
CREATE INDEX idx_items_order     ON order_items(order_id);
CREATE INDEX idx_items_product   ON order_items(product_id);
CREATE INDEX idx_products_cat    ON products(category);

-- Convenience view: one row per order line with everything joined.
CREATE VIEW v_order_lines AS
SELECT  o.order_id,
        o.customer_id,
        o.order_timestamp,
        o.order_date,
        o.order_month,
        oi.product_id,
        p.product_name,
        p.category,
        oi.quantity,
        oi.unit_price,
        oi.line_revenue,
        oi.line_cost,
        c.country
FROM    order_items oi
JOIN    orders    o ON o.order_id    = oi.order_id
JOIN    products  p ON p.product_id  = oi.product_id
JOIN    customers c ON c.customer_id = o.customer_id;