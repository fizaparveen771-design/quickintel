-- Run any query independently against the loaded snapshot.
SELECT extract(isodow FROM order_date) AS weekday, extract(hour FROM order_date) AS hour,
       count(*) AS orders
FROM quickintel.order_facts GROUP BY 1, 2 ORDER BY 1, 2;

SELECT category, count(*) AS orders, sum(order_total) FILTER (WHERE delivered) AS delivered_sales
FROM quickintel.order_facts GROUP BY 1 ORDER BY 3 DESC NULLS LAST;

SELECT store_id, count(*) AS orders, count(duration_minutes) AS timed_deliveries,
       avg(duration_minutes) AS mean_duration_minutes,
       sum(order_total) FILTER (WHERE delivered) AS delivered_sales
FROM quickintel.order_facts GROUP BY 1 ORDER BY 5 DESC NULLS LAST;

SELECT area, count(*) AS orders, count(*) FILTER (WHERE cancelled) AS cancelled_orders
FROM quickintel.order_facts GROUP BY 1 ORDER BY 2 DESC, 1;

WITH customer_orders AS (
    SELECT customer_id, count(*) AS orders FROM quickintel.order_facts GROUP BY 1
)
SELECT count(*) AS ordering_customers, count(*) FILTER (WHERE orders > 1) AS repeat_customers
FROM customer_orders;

SELECT channel, sum(impressions) AS impressions, sum(clicks) AS clicks,
       sum(conversions) AS conversions, sum(spend) AS spend, sum(revenue_generated) AS revenue,
       sum(revenue_generated) / nullif(sum(spend), 0) AS roas
FROM quickintel.marketing GROUP BY 1 ORDER BY roas DESC NULLS LAST;
