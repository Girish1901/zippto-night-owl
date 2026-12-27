# Zippto Night Owl: are late-night orders making or losing money?

Solo submission for India AI Open Round 2 (Data Analyst, Build).

## Headline
- Night orders earn about ₹49 each before store cost but **lose ₹21.52 each after the ₹20.6 lakh night store cost** (day orders: +₹97.17).
- The loss is a **volume problem**: stores need about 47 orders per night to break even; Bengaluru gets 45, Mumbai 40, Gurugram 23, Hyderabad 23.
- **Free delivery** raised night orders per user by 14.9%, but the lift faded from +37% in week 1 to about 0 by week 8, and it cost roughly ₹2.6 lakh of margin.

## Repo layout
| Path | What it is |
|---|---|
| `run_analysis.py` | Rebuild the SQL-equivalent clean tables and all result exports from the supplied CSVs |
| `sql/01_profiling.sql` | Look at raw data (SQL Server) |
| `sql/02_cleaning_pipeline.sql` | Raw to `orders_final`, with a row-count log |
| `sql/03_refunds.sql` | Link refund rows to their orders |
| `sql/04_validation_checks.sql` | Proof the cleaning and cost assumptions hold |
| `sql/05_answers_q01_q12.sql` | The 12 questions, expected results in comments |
| `sql/06_unit_economics.sql` | Margin build-up by night/day, city, hour band |
| `sql/07_experiment.sql` | Experiment aggregates, novelty, randomisation checks |
| `sql/08_dashboard_exports.sql` | The four result sets the dashboard reads |
| `dashboard/` | Streamlit app (`app.py`), shared calculations (`lib.py`), data folder |
| `notebook/zippto_analysis.ipynb` | Python cross-check of the SQL answers and the experiment |
| `report/` | Report PDF (CFO memo on page 1) and the script that builds it |
| `analysis/experiment_stats.py` | Significance tests and confidence intervals |
| `analysis/query_tables/` | One CSV result table for each of the 12 verified SQL questions |
| `docs/` | Data quality log, answer table, experiment readout and AI judgment |

## Reproduce
1. Install Python 3.10+ and `uv`.
2. From the project root, run `uv run --with-requirements requirements.txt python run_analysis.py --dataset-dir csv_files`. The supplied CSVs are the input; Python writes the SQL-equivalent clean tables, 12 query-result CSVs, answer table, report inputs, and compressed dashboard exports.
3. Run `uv run --with-requirements requirements.txt python report/build_report.py` to rebuild the PDF from the generated analysis.

`analysis/orders_final.csv.gz`, `analysis/refunds_final.csv.gz`, and `analysis/clean_log.csv` mirror the SQL Server tables. Each `analysis/query_tables/qNN_*.csv` is the corresponding result set. The SQL files remain unchanged as the verified query reference.

Margin: net revenue = 22% x (GMV - discount) + delivery fee; minus rider cost by IST hour (₹58 at 00-04, ₹42 at 04-06 and 22-24, ₹34 otherwise), ₹7 packaging, and ₹2,300 per night-enabled store per night (16 stores x 56 nights, including empty store-nights).

## Dashboard
Public live link: deploy this repository through Render using the included `render.yaml`. The local app runs at `http://127.0.0.1:8501`.

Run locally after the analysis: `uv run --with-requirements requirements.txt streamlit run dashboard/app.py`.
Deploy: Render Blueprint from this repository; `render.yaml` installs dashboard dependencies, starts Streamlit on Render's `$PORT`, and checks `/_stcore/health`.
The app reads only generated exports in `dashboard/data/`; its data-quality and answer tables come from this CSV-backed run.

For a static, browser-side deployment without an always-on Python server, use `cloudflare_site/` on Cloudflare Pages or Vercel. That version keeps the same filters, charts, and drill-down; deployment steps are in `cloudflare_site/README.md`.

## Submission files
- [Report PDF](report/Zippto_Night_Owl_Report.pdf) (CFO memo on page 1)
- [CFO memo](docs/cfo_memo.md)
- [12 answers and SQL references](docs/answers.md)
- [Data quality log](docs/data_quality_log.md)
- [Experiment readout](docs/experiment_readout.md)
- [AI judgment](docs/ai_judgment.md)

## Status
- [x] Data quality, 12 questions, unit economics, experiment
- [x] Dashboard app, report PDF, CFO memo, answer table, data-quality and experiment readouts, AI judgment
- [ ] Public dashboard URL (created by the Render Blueprint deploy)
- [ ] Bonus analyses (not done)
