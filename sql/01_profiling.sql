SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT order_id) AS distinct_ids FROM dbo.orders;

SELECT status, source_system, COUNT(*) AS n FROM dbo.orders GROUP BY status, source_system ORDER BY 1, 2;

SELECT city, COUNT(*) AS n FROM dbo.orders GROUP BY city ORDER BY city;

SELECT TOP 5 order_id, created_at, source_system, status, gmv FROM dbo.orders WHERE source_system = 'app' AND status = 'DELIVERED';

SELECT TOP 5 order_id, created_at, source_system, status, gmv FROM dbo.orders WHERE source_system = 'legacy_pos' AND status = 'DELIVERED';

SELECT TOP 5 order_id, created_at, source_system, status, gmv, discount, delivery_fee FROM dbo.orders WHERE status = 'REFUNDED';

SELECT COUNT(*) AS refund_rows,
       SUM(CASE WHEN r.gmv < 0 THEN 1 ELSE 0 END) AS negative_gmv,
       SUM(CASE WHEN o.order_id IS NULL THEN 1 ELSE 0 END) AS refunds_without_parent
FROM dbo.orders r
LEFT JOIN dbo.orders o ON o.order_id = r.order_id AND o.status = 'DELIVERED'
WHERE r.status = 'REFUNDED';

SELECT is_test, COUNT(*) AS n FROM dbo.orders GROUP BY is_test;

SELECT COUNT(*) AS ids_with_copies, SUM(copies - 1) AS extra_rows
FROM (SELECT order_id, COUNT(*) AS copies FROM dbo.orders WHERE status = 'DELIVERED' GROUP BY order_id HAVING COUNT(*) > 1) d;

SELECT SUM(CASE WHEN discount > gmv THEN 1 ELSE 0 END) AS discount_more_than_gmv,
       SUM(CASE WHEN gmv <= 0 THEN 1 ELSE 0 END) AS zero_or_negative_gmv,
       SUM(CASE WHEN delivered_minutes < 0 THEN 1 ELSE 0 END) AS negative_delivery_time,
       SUM(CASE WHEN delivered_minutes IS NULL THEN 1 ELSE 0 END) AS missing_delivery_time,
       SUM(CASE WHEN promised_minutes IS NULL THEN 1 ELSE 0 END) AS missing_promise
FROM dbo.orders WHERE status = 'DELIVERED';

SELECT COUNT(*) AS orders_unknown_customer FROM dbo.orders o LEFT JOIN dbo.customers c ON c.customer_id = o.customer_id WHERE c.customer_id IS NULL;

SELECT COUNT(*) AS orders_unknown_store FROM dbo.orders o LEFT JOIN dbo.stores s ON s.store_id = o.store_id WHERE s.store_id IS NULL;


SELECT * INTO dbo.s1_dedup FROM (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY order_id, customer_id, store_id, rider_id, city, created_at, source_system, status,
                 gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test
    ORDER BY order_id) AS rn
  FROM dbo.orders) t WHERE rn = 1;
ALTER TABLE dbo.s1_dedup DROP COLUMN rn;



SELECT order_id, customer_id, store_id, rider_id,
       CASE UPPER(LTRIM(RTRIM(city)))
         WHEN 'BLR' THEN 'Bengaluru' WHEN 'BANGALORE' THEN 'Bengaluru' WHEN 'BENGALURU' THEN 'Bengaluru'
         WHEN 'BOMBAY' THEN 'Mumbai' WHEN 'MUMBAI' THEN 'Mumbai'
         WHEN 'GURGAON' THEN 'Gurugram' WHEN 'GURUGRAM' THEN 'Gurugram'
         WHEN 'HYD' THEN 'Hyderabad' WHEN 'HYDERABAD' THEN 'Hyderabad'
       END AS city,
       created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes
INTO dbo.s3_city FROM dbo.s2_notest;
