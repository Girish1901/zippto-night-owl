-- 08_dashboard_exports.sql
-- Four result sets for the dashboard. In SSMS: run each query, right-click the grid, "Save Results As..." CSV, and save into dashboard/data/ with the name in the comment.
-- Tip: tick "Include column headers" (Tools > Options > Query Results > SQL Server > Results to Grid).

-- 1) orders_since_launch.csv   (expect 173,726 rows)
SELECT d.order_id, d.customer_id, d.store_id, d.city,
       CONVERT(varchar(10), d.order_date_ist, 23) AS order_date,
       DATEDIFF(DAY, '2026-09-28', d.order_date_ist) / 7 + 1 AS week,
       d.ist_hour,
       CASE WHEN d.ist_hour BETWEEN 0 AND 3 THEN 'Night 00-04' WHEN d.ist_hour BETWEEN 4 AND 5 THEN 'Early 04-06'
            WHEN d.ist_hour BETWEEN 6 AND 11 THEN 'Morning 06-12' WHEN d.ist_hour BETWEEN 12 AND 17 THEN 'Afternoon 12-18'
            WHEN d.ist_hour BETWEEN 18 AND 21 THEN 'Evening 18-22' ELSE 'Late 22-24' END AS hour_band,
       d.is_night, d.gmv, d.discount, d.delivery_fee,
       CAST(0.22 * (d.gmv - d.discount) + d.delivery_fee AS DECIMAL(10,2)) AS net_rev,
       CASE WHEN d.ist_hour BETWEEN 0 AND 3 THEN 58.0 WHEN d.ist_hour IN (4,5,22,23) THEN 42.0 ELSE 34.0 END AS rider_cost,
       CAST(0.22 * (d.gmv - d.discount) + d.delivery_fee
            - CASE WHEN d.ist_hour BETWEEN 0 AND 3 THEN 58.0 WHEN d.ist_hour IN (4,5,22,23) THEN 42.0 ELSE 34.0 END - 7.0 AS DECIMAL(10,2)) AS margin_before_store,
       CAST(CASE WHEN d.is_night = 1 THEN 2300.0 / sn.n ELSE 0 END AS DECIMAL(10,4)) AS store_cost_alloc,
       CASE WHEN d.delivered_minutes <= d.promised_minutes THEN 1 ELSE 0 END AS on_time,
       CAST(ISNULL(r.refund_gmv, 0) AS DECIMAL(10,2)) AS refund_gmv,
       e.experiment_group
FROM dbo.orders_final d
LEFT JOIN dbo.refunds_final r ON r.parent_order_id = d.order_id
LEFT JOIN dbo.experiment_assignment e ON e.customer_id = d.customer_id
LEFT JOIN (SELECT store_id, order_date_ist, COUNT(*) AS n FROM dbo.orders_final
           WHERE status = 'DELIVERED' AND is_night = 1 AND since_launch = 1 GROUP BY store_id, order_date_ist) sn
       ON sn.store_id = d.store_id AND sn.order_date_ist = d.order_date_ist
WHERE d.status = 'DELIVERED' AND d.since_launch = 1;

-- 2) store_nights.csv   (expect 896 rows; SUM(store_cost) = 2,060,800)
WITH d AS (SELECT CAST('2026-09-28' AS date) AS night_date
           UNION ALL SELECT DATEADD(DAY, 1, night_date) FROM d WHERE night_date < '2026-11-22')
SELECT s.store_id, s.city, CONVERT(varchar(10), d.night_date, 23) AS night_date,
       DATEDIFF(DAY, '2026-09-28', d.night_date) / 7 + 1 AS week,
       ISNULL(o.n, 0) AS night_orders, 2300.0 AS store_cost
FROM dbo.stores s CROSS JOIN d
LEFT JOIN (SELECT store_id, order_date_ist, COUNT(*) AS n FROM dbo.orders_final
           WHERE status = 'DELIVERED' AND is_night = 1 AND since_launch = 1 GROUP BY store_id, order_date_ist) o
       ON o.store_id = s.store_id AND o.order_date_ist = d.night_date
WHERE s.night_enabled = 'True'
OPTION (MAXRECURSION 100);

-- 3) experiment_users.csv   (expect 42,000 rows)
SELECT customer_id, experiment_group FROM dbo.experiment_assignment;

-- 4) clean_log.csv   (5 rows)
SELECT step_no, step, rows_before, rows_after, rows_affected FROM dbo.clean_log ORDER BY step_no;
