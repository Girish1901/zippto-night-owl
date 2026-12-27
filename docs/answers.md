# Zippto Night Owl: the 12 answers

Night = 00:00–04:00 IST. Since launch = 28 September 2026 onward. Order metrics use cleaned delivered orders only; refunds are negative rows attached to the parent order.

| Q | Question | Answer | SQL query / calculation |
|---:|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | 316,981 | sql/05_answers_q01_q12.sql Q1 — COUNT delivered rows in orders_final. |
| 2 | Net GMV by city since launch, ranked | Bengaluru ₹32,123,771.74; Mumbai ₹29,164,027.49; Gurugram ₹17,017,372.66; Hyderabad ₹16,815,852.52 | sql/05_answers_q01_q12.sql Q2 — SUM(GMV + linked refund GMV) by city, descending. |
| 3 | Share of orders since launch that are night orders | 16.89% (29,343 / 173,726) | sql/05_answers_q01_q12.sql Q3 — night orders / delivered orders since launch. |
| 4 | Average GMV of night and day orders since launch | Night ₹475.08; day ₹575.30 | sql/05_answers_q01_q12.sql Q4 — AVG(GMV) grouped by is_night. |
| 5 | On-time percentage for night and day orders since launch | Night 80.31%; day 66.58% | sql/05_answers_q01_q12.sql Q5 — AVG(delivered_minutes <= promised_minutes) by is_night. |
| 6 | Contribution margin per order for night and day | Night ₹-21.52; day ₹97.17 per order | sql/06_unit_economics.sql Q6 — (net revenue - rider - packaging - all store-night costs) / orders. |
| 7 | City with the most negative night contribution margin per order | Hyderabad (₹-52.14 per night order) | sql/06_unit_economics.sql Q7 — apply each city's store-night cost to its night margin, then divide by orders. |
| 8 | Night repeat rate (two or more night orders) | 85.72% (7,687 / 8,968) | sql/05_answers_q01_q12.sql Q8 — customers with 2+ night orders / customers with 1+. |
| 9 | Refunded GMV as a share of GMV, night and day | Night 2.719%; day 1.810% | sql/05_answers_q01_q12.sql Q9 — -SUM(refund_gmv) / SUM(GMV) by parent order's night flag. |
| 10 | Raw duplicate order rows | 3,702 | sql/05_answers_q01_q12.sql Q10 — raw row count - distinct raw order_id count. |
| 11 | Raw rows stamped in UTC | 102,224 | sql/05_answers_q01_q12.sql Q11 — COUNT raw legacy_pos rows (UTC source). |
| 12 | Night orders per assigned user by experiment group and lift | Free 0.7467; control 0.6501; lift +14.85% | sql/05_answers_q01_q12.sql Q12 — assigned-user left join, mean night-order count; free / control - 1. |

Margin uses the cost sheet's 22% goods margin, order discount, delivery fee, rider cost by IST hour, ₹7 packaging, and ₹2,300 per enabled store-night. Empty store-nights are included.

run_analysis.py writes these results and dashboard data without SQL Server.
