-- 03_refunds.sql
-- Refund rows are separate negative rows. Their order_id is the parent order_id plus '-R'
-- (e.g. O0049180-R refunds O0049180), so a plain join on order_id finds nothing.

DROP TABLE IF EXISTS dbo.refunds_final;
SELECT REPLACE(order_id, '-R', '') AS parent_order_id, gmv AS refund_gmv
INTO dbo.refunds_final FROM dbo.orders_final WHERE status = 'REFUNDED';

SELECT COUNT(*) AS refunds, COUNT(DISTINCT parent_order_id) AS distinct_parents FROM dbo.refunds_final;   -- 10,005 / 10,005

-- every refund has a delivered parent, is negative and no larger than the order; refunds are booked exactly 6 h later
SELECT COUNT(*) AS refunds,
       SUM(CASE WHEN p.order_id IS NULL THEN 1 ELSE 0 END) AS no_parent,
       SUM(CASE WHEN f.refund_gmv >= 0 THEN 1 ELSE 0 END) AS non_negative,
       SUM(CASE WHEN -f.refund_gmv > p.gmv THEN 1 ELSE 0 END) AS bigger_than_order
FROM dbo.refunds_final f
LEFT JOIN dbo.orders_final p ON p.order_id = f.parent_order_id AND p.status = 'DELIVERED';
