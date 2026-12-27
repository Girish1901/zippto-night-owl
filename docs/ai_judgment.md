# AI judgment

## Where AI helped

AI assistance helped translate the verified SQL into a reproducible Python pipeline over the supplied CSVs, explain the UTC-to-IST correction and refund-parent join, and build the answer tables and experiment readout. It also connected the generated CSV results to the Streamlit dashboard and PDF report.

## How the results were checked

The verified SQL files were used as the specification, and Python was run against the actual `csv_files/` inputs. The generated `orders_final` equivalent has 335,647 rows: 316,981 delivered, 10,005 refunds and 8,661 cancellations. The 173,726-row since-launch export, 896 store-night rows, ₹2,060,800 store cost, and all 12 query-result exports were checked against the SQL answer comments and the documented totals. The dashboard and report read these generated files.

## One place AI was wrong

The first AI-assisted timestamp parser treated app and legacy POS timestamps with one timezone rule. The dataset mixes IST values with legacy POS UTC values, so one parser would shift the midnight window incorrectly. The final pipeline splits parsing by source system, leaves app times as IST, and converts legacy POS from UTC by +05:30 before assigning night and launch flags; the rerun reproduced the SQL night-order total.
