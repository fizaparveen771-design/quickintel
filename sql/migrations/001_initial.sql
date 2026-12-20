CREATE TABLE quickintel.customers (
    customer_id bigint PRIMARY KEY,
    area text,
    customer_segment text,
    registration_date date
);

CREATE TABLE quickintel.stores (
    store_id bigint PRIMARY KEY
);

CREATE TABLE quickintel.products (
    product_id bigint PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL,
    brand text,
    price numeric(16,2) CHECK (price >= 0),
    mrp numeric(16,2) CHECK (mrp >= 0),
    margin_percentage numeric(8,2) CHECK (margin_percentage BETWEEN 0 AND 100),
    shelf_life_days integer CHECK (shelf_life_days >= 0),
    min_stock_level integer CHECK (min_stock_level >= 0),
    max_stock_level integer CHECK (max_stock_level >= min_stock_level)
);

CREATE TABLE quickintel.orders (
    order_id bigint PRIMARY KEY,
    customer_id bigint NOT NULL REFERENCES quickintel.customers,
    store_id bigint NOT NULL REFERENCES quickintel.stores,
    order_date timestamp NOT NULL,
    promised_delivery_time timestamp,
    actual_delivery_time timestamp,
    delivery_status text NOT NULL,
    order_total numeric(16,2) NOT NULL CHECK (order_total >= 0),
    payment_method text,
    delivery_partner_id bigint,
    CHECK (promised_delivery_time >= order_date),
    CHECK (actual_delivery_time >= order_date)
);

CREATE TABLE quickintel.order_items (
    order_id bigint NOT NULL REFERENCES quickintel.orders,
    product_id bigint NOT NULL REFERENCES quickintel.products,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(16,2) NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (order_id, product_id)
);

CREATE TABLE quickintel.deliveries (
    order_id bigint PRIMARY KEY REFERENCES quickintel.orders,
    distance_km numeric(12,3) CHECK (distance_km >= 0),
    reasons_if_delayed text
);

CREATE TABLE quickintel.feedback (
    feedback_id bigint PRIMARY KEY,
    order_id bigint NOT NULL REFERENCES quickintel.orders,
    rating integer CHECK (rating BETWEEN 1 AND 5),
    feedback_category text,
    sentiment text,
    feedback_date date
);

CREATE TABLE quickintel.inventory (
    product_id bigint NOT NULL REFERENCES quickintel.products,
    date date NOT NULL,
    stock_received integer NOT NULL CHECK (stock_received >= 0),
    damaged_stock integer NOT NULL CHECK (damaged_stock >= 0),
    PRIMARY KEY (product_id, date)
);

CREATE TABLE quickintel.marketing (
    campaign_id bigint PRIMARY KEY,
    campaign_name text NOT NULL,
    date date NOT NULL,
    target_audience text,
    channel text,
    impressions integer CHECK (impressions >= 0),
    clicks integer CHECK (clicks BETWEEN 0 AND impressions),
    conversions integer CHECK (conversions BETWEEN 0 AND clicks),
    spend numeric(16,2) CHECK (spend >= 0),
    revenue_generated numeric(16,2) CHECK (revenue_generated >= 0)
);

CREATE INDEX quickintel_orders_date_idx ON quickintel.orders (order_date);
CREATE INDEX quickintel_orders_customer_idx ON quickintel.orders (customer_id);

CREATE VIEW quickintel.order_facts AS
WITH item_summary AS (
    SELECT i.order_id, count(DISTINCT p.category) AS category_count,
           min(p.category) AS single_category, sum(i.quantity * i.unit_price) AS item_subtotal
    FROM quickintel.order_items i
    JOIN quickintel.products p USING (product_id)
    GROUP BY i.order_id
), order_status AS (
    SELECT o.*, lower(trim(delivery_status)) IN
           ('on time', 'slightly delayed', 'significantly delayed', 'delivered') AS delivered,
           lower(trim(delivery_status)) IN ('cancelled', 'canceled') AS cancelled
    FROM quickintel.orders o
)
SELECT o.order_id, o.customer_id, o.store_id, o.order_date, coalesce(c.area, 'Unknown') AS area,
       o.order_total, o.delivered, o.cancelled,
       CASE WHEN o.delivered THEN extract(epoch FROM (o.actual_delivery_time - o.order_date)) / 60 END AS duration_minutes,
       CASE WHEN o.delivered THEN o.actual_delivery_time <= o.promised_delivery_time END AS on_time,
       d.distance_km, s.item_subtotal,
       CASE WHEN s.category_count = 1 THEN s.single_category
            WHEN s.category_count > 1 THEN 'Multiple categories'
            ELSE 'Uncategorized' END AS category
FROM order_status o
JOIN quickintel.customers c USING (customer_id)
LEFT JOIN quickintel.deliveries d USING (order_id)
LEFT JOIN item_summary s USING (order_id);
