SELECT count(*) AS orders,
       count(*) FILTER (WHERE delivered) AS delivered_orders,
       count(*) FILTER (WHERE cancelled) AS cancelled_orders,
       coalesce(sum(order_total) FILTER (WHERE delivered), 0) AS delivered_sales,
       count(on_time) AS timed_deliveries,
       count(*) FILTER (WHERE on_time) AS on_time_orders,
       avg(duration_minutes) AS average_delivery_minutes
FROM quickintel.order_facts;
