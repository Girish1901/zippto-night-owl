-- 01_profiling.sql
-- Look at the raw data before changing anything. dbo.orders is never modified.

SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT order_id) AS distinct_ids FROM dbo.orders;      -- 340,249 / 336,547

SELECT status, source_system, COUNT(*) AS n FROM dbo.orders GROUP BY status, source_system ORDER BY 1, 2;

SELECT city, COUNT(*) AS n FROM dbo.orders GROUP BY city ORDER BY city;                     -- 13 spellings of 4 cities

SELECT is_test, COUNT(*) AS n FROM dbo.orders GROUP BY is_test;                             -- 917 test rows

-- Which source system is UTC? Compare the busy hours: legacy_pos peaks ~5.5 h earlier than app.
SELECT DATEPART(HOUR, CAST(created_at AS datetime2)) AS hr,
       SUM(CASE WHEN source_system = 'app' THEN 1 ELSE 0 END) AS app_orders,
       SUM(CASE WHEN source_system = 'legacy_pos' THEN 1 ELSE 0 END) AS pos_orders
FROM dbo.orders WHERE status = 'DELIVERED'
GROUP BY DATEPART(HOUR, CAST(created_at AS datetime2)) ORDER BY hr;

-- What a refund row looks like (order_id carries a '-R' suffix, amount is negative)
SELECT TOP 5 order_id, customer_id, created_at, source_system, status, gmv FROM dbo.orders WHERE status = 'REFUNDED';
