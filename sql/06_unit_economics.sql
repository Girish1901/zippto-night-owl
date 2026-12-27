-- 06_unit_economics.sql
-- net revenue = 0.22 * (gmv - discount) + delivery_fee
-- contribution margin = net revenue - rider cost (by IST hour) - 7 packaging - night store cost
-- night store cost = 16 night-enabled stores * 2,300 * 56 nights (28 Sep - 22 Nov) = 2,060,800, including store-nights with no orders

-- Q6  Margin per order, night vs day
WITH o AS (
  SELECT is_night, 0.22 * (gmv - discount) + delivery_fee AS net_rev,
         CASE WHEN ist_hour BETWEEN 0 AND 3 THEN 58.0 WHEN ist_hour IN (4,5,22,23) THEN 42.0 ELSE 34.0 END AS rider_cost
  FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1)
SELECT is_night, COUNT(*) AS orders,
       CAST(AVG(net_rev) AS DECIMAL(8,2)) AS avg_net_rev, CAST(AVG(rider_cost) AS DECIMAL(8,2)) AS avg_rider,
       CAST(SUM(net_rev) - SUM(rider_cost) - 7.0 * COUNT(*) AS DECIMAL(14,2)) AS margin_before_store,
       CASE WHEN is_night = 1 THEN (SELECT COUNT(*) FROM dbo.stores WHERE night_enabled = 'True') * 2300.0 * DATEDIFF(DAY,'2026-09-28','2026-11-23') ELSE 0 END AS store_cost
FROM o GROUP BY is_night;
-- day: 14,030,313.76 over 144,383 orders = +97.17
-- night: (1,429,286.57 - 2,060,800) / 29,343 = -21.52

-- Q7  Margin per night order by city
WITH o AS (
  SELECT city, 0.22 * (gmv - discount) + delivery_fee AS net_rev,
         CASE WHEN ist_hour BETWEEN 0 AND 3 THEN 58.0 WHEN ist_hour IN (4,5,22,23) THEN 42.0 ELSE 34.0 END AS rider_cost
  FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1),
sc AS (SELECT city, COUNT(*) * 2300.0 * DATEDIFF(DAY,'2026-09-28','2026-11-23') AS store_cost
       FROM dbo.stores WHERE night_enabled = 'True' GROUP BY city)
SELECT o.city, COUNT(*) AS night_orders,
       CAST(SUM(o.net_rev) - SUM(o.rider_cost) - 7.0 * COUNT(*) AS DECIMAL(14,2)) AS margin_before_store,
       MAX(sc.store_cost) AS store_cost,
       CAST((SUM(o.net_rev) - SUM(o.rider_cost) - 7.0 * COUNT(*) - MAX(sc.store_cost)) / COUNT(*) AS DECIMAL(8,2)) AS margin_per_night_order
FROM o JOIN sc ON sc.city = o.city GROUP BY o.city ORDER BY margin_per_night_order;
-- Hyderabad -52.14 | Gurugram -50.65 | Mumbai -9.41 | Bengaluru -1.77

-- M2  Margin by hour band and city
WITH o AS (
  SELECT city, ist_hour,
         CASE WHEN ist_hour BETWEEN 0 AND 3 THEN '1 Night 00-04' WHEN ist_hour BETWEEN 4 AND 5 THEN '2 Early 04-06'
              WHEN ist_hour BETWEEN 6 AND 11 THEN '3 Morning 06-12'
              WHEN ist_hour BETWEEN 12 AND 17 THEN '4 Afternoon 12-18' WHEN ist_hour BETWEEN 18 AND 21 THEN '5 Evening 18-22'
              WHEN ist_hour IN (22,23) THEN '6 Late 22-24' END AS hour_band,
         0.22 * (gmv - discount) + delivery_fee AS net_rev,
         CASE WHEN ist_hour BETWEEN 0 AND 3 THEN 58.0 WHEN ist_hour IN (4,5,22,23) THEN 42.0 ELSE 34.0 END AS rider_cost
  FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1),
sc AS (SELECT city, COUNT(*) * 2300.0 * DATEDIFF(DAY,'2026-09-28','2026-11-23') AS store_cost
       FROM dbo.stores WHERE night_enabled = 'True' GROUP BY city)
SELECT o.city, o.hour_band, COUNT(*) AS orders,
       CAST(AVG(o.net_rev) AS DECIMAL(8,2)) AS avg_net_rev, CAST(AVG(o.rider_cost) AS DECIMAL(8,2)) AS avg_rider,
       CAST(AVG(o.net_rev - o.rider_cost - 7.0) AS DECIMAL(8,2)) AS margin_before_store,
       CAST(CASE WHEN o.hour_band = '1 Night 00-04' THEN MAX(sc.store_cost) / COUNT(*) ELSE 0 END AS DECIMAL(8,2)) AS store_cost_per_order,
       CAST(AVG(o.net_rev - o.rider_cost - 7.0) - CASE WHEN o.hour_band = '1 Night 00-04' THEN MAX(sc.store_cost) / COUNT(*) ELSE 0 END AS DECIMAL(8,2)) AS contribution_margin
FROM o JOIN sc ON sc.city = o.city GROUP BY o.city, o.hour_band ORDER BY o.city, o.hour_band;
