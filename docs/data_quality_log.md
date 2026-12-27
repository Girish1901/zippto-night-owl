# Data quality log

Raw input remains unchanged. run_analysis.py creates cleaned data and dashboard exports.

- Raw rows: **340,249**; raw repeated order IDs beyond the first: **3,702**.
- Raw test rows: **917**; test rows remaining after exact deduplication: **911**.
- Final cleaned rows: **335,647**; delivered **316,981**, refunds **10,005**, cancelled **8,661**.
- Clean refund rows: **10,005**; unmatched delivered parents: **0**.

| Step | Issue and fix | Rows before | Rows after | Rows affected |
|---:|---|---:|---:|---:|
| 1 | Identical rows across all 15 parsed fields; keep one. | 340,249 | 339,116 | 1,133 |
| 2 | Remove rows flagged as test orders. | 339,116 | 338,205 | 911 |
| 3 | Trim/case-fold and map 13 city spellings to four canonical cities. | 338,205 | 338,205 | 102,007 |
| 4 | Treat app timestamps as IST; shift legacy_pos UTC timestamps by +05:30. | 338,205 | 338,205 | 102,224 |
| 5 | After city/time normalization, keep one row per order_id and status; prefer app. | 338,205 | 335,647 | 2,558 |

Q10 counts raw rows beyond the first occurrence of each order ID, including repeated IDs on test rows. The pipeline removes test orders in step 2, so that answer is broader than the later cross-system duplicate step.

- Raw UTC rows corrected to IST: **102,224**.
- City values standardized after removing test rows: **102,007**.
- Q6 includes **56 dates × 16 enabled stores × ₹2,300 = ₹2,060,800.00**, including **0** store-nights with no orders.

Refund rows have negative GMV and an order ID ending in -R. Remove the suffix to link each refund to its delivered parent; the parent's IST hour and launch date define night/day and launch inclusion.
