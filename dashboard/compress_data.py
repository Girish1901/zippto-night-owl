"""Shrinks the exported CSVs to .csv.gz so they fit GitHub's 25 MB browser-upload limit.
Usage (from the repo root):  python dashboard/compress_data.py
Then upload the .csv.gz files in dashboard/data/ and delete the big .csv files."""
from pathlib import Path
import pandas as pd
data = Path(__file__).resolve().parent / "data"
for f in sorted(data.glob("*.csv")):
    out = f.with_suffix(".csv.gz")
    pd.read_csv(f).to_csv(out, index=False)
    print(f"{f.name}: {f.stat().st_size/1e6:.1f} MB -> {out.name}: {out.stat().st_size/1e6:.1f} MB")
