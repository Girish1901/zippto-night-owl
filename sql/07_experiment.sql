-- 07_experiment.sql   free_delivery vs control (assigned 2026-09-28, 42,000 users; denominator = ALL assigned users)

-- Q12 is in 05_answers_q01_q12.sql

-- X1  spread across users, for the significance test and confidence interval (see analysis/experiment_stats.py)
WITH u AS (
  SELECT e.experiment_group, ISNULL(n.orders, 0) AS orders
  FROM dbo.experiment_assignment e
  LEFT JOIN (SELECT customer_id, COUNT(*) AS orders FROM dbo.orders_final
             WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1 GROUP BY customer_id) n
         ON n.customer_id = e.customer_id)
SELECT experiment_group, COUNT(*) AS users, SUM(CAST(orders AS BIGINT)) AS s1,
       SUM(CAST(orders AS BIGINT) * orders) AS s2, SUM(CASE WHEN orders > 0 THEN 1 ELSE 0 END) AS buyers
FROM u GROUP BY experiment_group;
-- free_delivery 21098 15754 68132 4542 | control 20902 13589 53257 4426

-- X2  novelty effect: night orders by week since launch and group
SELECT DATEDIFF(DAY, '2026-09-28', CAST(o.created_ist AS date)) / 7 + 1 AS wk, e.experiment_group, COUNT(*) AS night_orders
FROM dbo.orders_final o JOIN dbo.experiment_assignment e ON e.customer_id = o.customer_id
WHERE o.status = 'DELIVERED' AND o.since_launch = 1 AND o.is_night = 1
GROUP BY DATEDIFF(DAY, '2026-09-28', CAST(o.created_ist AS date)) / 7 + 1, e.experiment_group ORDER BY wk, e.experiment_group;

-- X3  order value, fee and margin by group (night orders; 65 = 58 night rider + 7 packaging)
SELECT e.experiment_group, COUNT(*) AS night_orders, CAST(AVG(o.gmv) AS DECIMAL(8,2)) AS avg_gmv,
       CAST(AVG(o.delivery_fee) AS DECIMAL(8,2)) AS avg_fee,
       CAST(SUM(0.22 * (o.gmv - o.discount) + o.delivery_fee - 65.0) AS DECIMAL(14,2)) AS margin_before_store
FROM dbo.orders_final o JOIN dbo.experiment_assignment e ON e.customer_id = o.customer_id
WHERE o.status = 'DELIVERED' AND o.since_launch = 1 AND o.is_night = 1 GROUP BY e.experiment_group;
-- free_delivery 15754 475.54 0.00 586,968.58 | control 13589 474.54 25.00 842,317.99

-- X4  randomisation and cannibalisation: orders before launch, day orders after launch
SELECT e.experiment_group, COUNT(DISTINCT e.customer_id) AS users,
       SUM(CASE WHEN o.since_launch = 0 THEN 1 ELSE 0 END) AS orders_before_launch,
       SUM(CASE WHEN o.since_launch = 1 AND o.is_night = 0 THEN 1 ELSE 0 END) AS day_orders_after_launch
FROM dbo.experiment_assignment e
LEFT JOIN dbo.orders_final o ON o.customer_id = e.customer_id AND o.status = 'DELIVERED'
GROUP BY e.experiment_group;
-- free_delivery 21098 71893 72871 | control 20902 71362 71512
