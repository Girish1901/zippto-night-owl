Run `uv run --with-requirements requirements.txt python run_analysis.py --dataset-dir csv_files` from the project root. Python rebuilds these SQL-equivalent dashboard exports from the supplied CSVs:

- `orders_since_launch` (173,726 rows)
- `store_nights` (896 rows)
- `experiment_users` (42,000 rows)
- `clean_log` (5 rows)
- `answer_table.csv` (12 answers and verified SQL query references)
- `data_quality_summary.json` (raw and cleaned row counts, issue counts, and store-night costs)
