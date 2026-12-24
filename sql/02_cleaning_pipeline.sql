-- 02_cleaning_pipeline.sql
-- Runs from the raw table to dbo.orders_final. Each step writes a new table; dbo.orders is untouched.
-- Order matters: duplicates only become visible after the city and UTC->IST fixes.

DROP TABLE IF EXISTS dbo.clean_log;
CREATE TABLE dbo.clean_log (step_no INT, step VARCHAR(120), rows_before INT, rows_after INT, rows_affected INT);

-- Step 1: exact duplicates (all 15 columns identical)                     340,249 -> 338,727 (1,522)
DROP TABLE IF EXISTS dbo.s1_dedup;
SELECT * INTO dbo.s1_dedup FROM (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY order_id, customer_id, store_id, rider_id, city, created_at, source_system, status,
                 gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test
    ORDER BY order_id) AS rn
  FROM dbo.orders) t WHERE rn = 1;
ALTER TABLE dbo.s1_dedup DROP COLUMN rn;
INSERT INTO dbo.clean_log SELECT 1, 'Remove exact duplicate rows', (SELECT COUNT(*) FROM dbo.orders), (SELECT COUNT(*) FROM dbo.s1_dedup),
       (SELECT COUNT(*) FROM dbo.orders) - (SELECT COUNT(*) FROM dbo.s1_dedup);

-- Step 2: test orders                                                      338,727 -> 337,817 (910)
DROP TABLE IF EXISTS dbo.s2_notest;
SELECT * INTO dbo.s2_notest FROM dbo.s1_dedup WHERE is_test <> 'True';
INSERT INTO dbo.clean_log SELECT 2, 'Remove test orders (is_test = True)', (SELECT COUNT(*) FROM dbo.s1_dedup), (SELECT COUNT(*) FROM dbo.s2_notest),
       (SELECT COUNT(*) FROM dbo.s1_dedup) - (SELECT COUNT(*) FROM dbo.s2_notest);

-- Step 3: city spellings (13 variants -> 4 cities)                         rows fixed: 101,798
DROP TABLE IF EXISTS dbo.s3_city;
SELECT order_id, customer_id, store_id, rider_id,
       CASE UPPER(LTRIM(RTRIM(city)))
         WHEN 'BLR' THEN 'Bengaluru' WHEN 'BANGALORE' THEN 'Bengaluru' WHEN 'BENGALURU' THEN 'Bengaluru'
         WHEN 'BOMBAY' THEN 'Mumbai' WHEN 'MUMBAI' THEN 'Mumbai'
         WHEN 'GURGAON' THEN 'Gurugram' WHEN 'GURUGRAM' THEN 'Gurugram'
         WHEN 'HYD' THEN 'Hyderabad' WHEN 'HYDERABAD' THEN 'Hyderabad'
       END AS city,
       created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes
INTO dbo.s3_city FROM dbo.s2_notest;
INSERT INTO dbo.clean_log SELECT 3, 'Fix city spellings', (SELECT COUNT(*) FROM dbo.s2_notest), (SELECT COUNT(*) FROM dbo.s3_city),
       (SELECT COUNT(*) FROM dbo.s2_notest WHERE city COLLATE Latin1_General_CS_AS NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad'));

-- Step 4: UTC -> IST for legacy_pos (+5h30m) and flags                      102,224 raw rows are UTC
DROP TABLE IF EXISTS dbo.orders_clean;
SELECT t.*,
       DATEPART(HOUR, t.created_ist) AS ist_hour,
       CAST(t.created_ist AS date) AS order_date_ist,
       CASE WHEN DATEPART(HOUR, t.created_ist) < 4 THEN 1 ELSE 0 END AS is_night,
       CASE WHEN t.created_ist >= '2026-09-28' THEN 1 ELSE 0 END AS since_launch
INTO dbo.orders_clean
FROM (SELECT *, CASE WHEN source_system = 'legacy_pos'
                     THEN DATEADD(MINUTE, 330, CAST(created_at AS datetime2))
                     ELSE CAST(created_at AS datetime2) END AS created_ist
      FROM dbo.s3_city) t;
INSERT INTO dbo.clean_log SELECT 4, 'Convert legacy_pos timestamps from UTC to IST', (SELECT COUNT(*) FROM dbo.s3_city), (SELECT COUNT(*) FROM dbo.orders_clean),
       (SELECT COUNT(*) FROM dbo.s3_city WHERE source_system = 'legacy_pos');

-- Step 5: same order logged twice (app + legacy_pos, or city-spelling variants). Keep the app copy.   337,817 -> 335,647 (2,170)
DROP TABLE IF EXISTS dbo.orders_final;
SELECT * INTO dbo.orders_final FROM (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id, status
                               ORDER BY CASE WHEN source_system = 'app' THEN 0 ELSE 1 END, created_ist) AS rn
  FROM dbo.orders_clean) t WHERE rn = 1;
ALTER TABLE dbo.orders_final DROP COLUMN rn;
INSERT INTO dbo.clean_log SELECT 5, 'Remove cross-system / spelling duplicates (same order_id + status)', (SELECT COUNT(*) FROM dbo.orders_clean), (SELECT COUNT(*) FROM dbo.orders_final),
       (SELECT COUNT(*) FROM dbo.orders_clean) - (SELECT COUNT(*) FROM dbo.orders_final);

SELECT * FROM dbo.clean_log ORDER BY step_no;
SELECT status, COUNT(*) AS n FROM dbo.orders_final GROUP BY status;     -- DELIVERED 316,981 | REFUNDED 10,005 | CANCELLED 8,661
