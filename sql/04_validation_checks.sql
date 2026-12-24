-- 04_validation_checks.sql
-- Checks that the cleaning worked and that the cost-sheet assumptions hold.

SELECT city, COUNT(*) AS n FROM dbo.orders_final GROUP BY city ORDER BY city;                 -- exactly 4 cities
SELECT COUNT(*) AS unmapped FROM dbo.orders_final WHERE city IS NULL;                         -- 0

-- after the UTC fix both systems share one shape, with a gap at hours 4-5
SELECT ist_hour,
       SUM(CASE WHEN source_system = 'app' THEN 1 ELSE 0 END) AS app_orders,
       SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS pos_orders
FROM dbo.orders_clean WHERE status = 'DELIVERED' GROUP BY ist_hour ORDER BY ist_hour;

-- no night-hour orders before the 28 Sep launch
SELECT COUNT(*) AS night_before_launch FROM dbo.orders_clean WHERE status = 'DELIVERED' AND is_night = 1 AND since_launch = 0;   -- 0

-- near-duplicates differ only in source_system (or city spelling), never in amounts or times
WITH g AS (
  SELECT order_id, status, COUNT(*) AS n,
         COUNT(DISTINCT created_ist) AS t, COUNT(DISTINCT gmv) AS gm, COUNT(DISTINCT discount) AS di,
         COUNT(DISTINCT delivery_fee) AS fe, COUNT(DISTINCT delivered_minutes) AS dm,
         COUNT(DISTINCT customer_id) AS cu, COUNT(DISTINCT store_id) AS st, COUNT(DISTINCT rider_id) AS ri,
         COUNT(DISTINCT source_system) AS ss
  FROM dbo.orders_clean GROUP BY order_id, status HAVING COUNT(*) > 1)
SELECT status, COUNT(*) AS groups, SUM(n - 1) AS extra_rows,
       SUM(CASE WHEN ss > 1 THEN 1 ELSE 0 END) AS source_differs,
       SUM(CASE WHEN t > 1 OR gm > 1 OR di > 1 OR fe > 1 OR dm > 1 OR cu > 1 OR st > 1 OR ri > 1 THEN 1 ELSE 0 END) AS other_differs,
       SUM(CASE WHEN n > 2 THEN 1 ELSE 0 END) AS more_than_two
FROM g GROUP BY status;                                                                        -- other_differs = 0

-- night orders come only from night-enabled stores; order city = store city; 56 night dates since launch
SELECT s.night_enabled, COUNT(*) AS night_orders
FROM dbo.orders_final o JOIN dbo.stores s ON s.store_id = o.store_id
WHERE o.status = 'DELIVERED' AND o.is_night = 1 AND o.since_launch = 1 GROUP BY s.night_enabled;
SELECT (SELECT COUNT(*) FROM dbo.orders_final o JOIN dbo.stores s ON s.store_id = o.store_id WHERE o.city <> s.city) AS city_mismatch,
       (SELECT COUNT(DISTINCT order_date_ist) FROM dbo.orders_final WHERE status = 'DELIVERED' AND is_night = 1 AND since_launch = 1) AS night_dates;
