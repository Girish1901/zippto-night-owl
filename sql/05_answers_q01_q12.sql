-- 05_answers_q01_q12.sql  (expected results in comments)
-- Night = IST hour 0-3. Since launch = on/after 2026-09-28 00:00 IST. Delivered orders only.

-- Q1  Delivered orders after cleaning                                                      316,981
SELECT COUNT(*) AS delivered_orders FROM dbo.orders_final WHERE status = 'DELIVERED';

-- Q2  Net GMV by city since launch (refunds follow their parent order), ranked
SELECT RANK() OVER (ORDER BY SUM(d.gmv) + SUM(ISNULL(r.refund_gmv, 0)) DESC) AS city_rank, d.city,
       CAST(SUM(d.gmv) AS DECIMAL(14,2)) AS gross_gmv,
       CAST(SUM(ISNULL(r.refund_gmv, 0)) AS DECIMAL(14,2)) AS refunds,
       CAST(SUM(d.gmv) + SUM(ISNULL(r.refund_gmv, 0)) AS DECIMAL(14,2)) AS net_gmv
FROM dbo.orders_final d LEFT JOIN dbo.refunds_final r ON r.parent_order_id = d.order_id
WHERE d.status = 'DELIVERED' AND d.since_launch = 1 GROUP BY d.city ORDER BY net_gmv DESC;
-- Bengaluru 32,123,771.74 | Mumbai 29,164,027.49 | Gurugram 17,017,372.66 | Hyderabad 16,815,852.52

-- Q3  Night share of orders since launch                                                   16.89%
SELECT COUNT(*) AS orders_since_launch, SUM(is_night) AS night_orders,
       CAST(100.0 * SUM(is_night) / COUNT(*) AS DECIMAL(6,2)) AS night_share_pct
FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1;

-- Q4  Average order value                                                                  night 475.08 | day 575.30
SELECT is_night, COUNT(*) AS orders, CAST(AVG(gmv) AS DECIMAL(10,2)) AS avg_order_value
FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1 GROUP BY is_night;

-- Q5  On-time % (delivered_minutes <= promised_minutes)                                    night 80.31 | day 66.58
SELECT is_night, COUNT(*) AS orders,
       CAST(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0 END) AS DECIMAL(6,2)) AS on_time_pct
FROM dbo.orders_final WHERE status = 'DELIVERED' AND since_launch = 1 GROUP BY is_night;

-- Q6, Q7  see 06_unit_economics.sql                                                        night -21.52 | day +97.17 ; worst city Hyderabad -52.14

-- Q8  Night repeat rate (2+ night orders)                                                  85.72%
WITH c AS (SELECT customer_id, COUNT(*) AS n FROM dbo.orders_final
           WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1 GROUP BY customer_id)
SELECT COUNT(*) AS night_customers, SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) AS repeaters,
       CAST(100.0 * SUM(CASE WHEN n >= 2 THEN 1 ELSE 0 END) / COUNT(*) AS DECIMAL(6,2)) AS repeat_rate_pct
FROM c;

-- Q9  Refund rate (refunded GMV / GMV; night or day follows the parent order)              night 2.719% | day 1.810%
SELECT d.is_night, CAST(SUM(d.gmv) AS DECIMAL(14,2)) AS gmv,
       CAST(-SUM(ISNULL(r.refund_gmv, 0)) AS DECIMAL(14,2)) AS refunded_gmv,
       CAST(100.0 * -SUM(ISNULL(r.refund_gmv, 0)) / SUM(d.gmv) AS DECIMAL(6,3)) AS refund_rate_pct
FROM dbo.orders_final d LEFT JOIN dbo.refunds_final r ON r.parent_order_id = d.order_id
WHERE d.status = 'DELIVERED' AND d.since_launch = 1 GROUP BY d.is_night;

-- Q10 Duplicate order rows in raw (rows beyond the first per order_id)                     3,702 = 1,522 exact + 2,170 cross-system/spelling + 10 among test rows
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows FROM dbo.orders;

-- Q11 Raw rows stamped in UTC (legacy_pos)                                                 102,224
SELECT COUNT(*) AS utc_rows FROM dbo.orders WHERE source_system = 'legacy_pos';

-- Q12 Night orders per assigned user, by experiment group                                  free 0.7467 | control 0.6501 | lift +14.86%
SELECT e.experiment_group, COUNT(*) AS assigned_users, COUNT(n.customer_id) AS users_with_night_order,
       ISNULL(SUM(n.orders), 0) AS night_orders,
       CAST(1.0 * ISNULL(SUM(n.orders), 0) / COUNT(*) AS DECIMAL(8,5)) AS night_orders_per_user
FROM dbo.experiment_assignment e
LEFT JOIN (SELECT customer_id, COUNT(*) AS orders FROM dbo.orders_final
           WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1 GROUP BY customer_id) n
       ON n.customer_id = e.customer_id
GROUP BY e.experiment_group;
