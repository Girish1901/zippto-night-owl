"""Build a compact client-side data export for Cloudflare Pages/Vercel."""
from __future__ import annotations

import csv
import gzip
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "dashboard" / "data"
OUT = Path(__file__).resolve().parent / "dashboard_data.json.gz"


def number(value: str, integer: bool = False):
    if value is None or value == "":
        return 0
    value = float(value)
    if not math.isfinite(value):
        return 0
    return int(value) if integer else value


rows = []
with gzip.open(SOURCE / "orders_since_launch.csv.gz", "rt", encoding="utf-8", newline="") as stream:
    for r in csv.DictReader(stream):
        rows.append([
            r["order_id"], r["customer_id"], r["store_id"], r["city"],
            number(r["week"], True), r["hour_band"], number(r["is_night"], True),
            number(r["gmv"]), number(r["refund_gmv"]), number(r["margin_before_store"]),
            number(r["store_cost_alloc"]), number(r["on_time"], True),
            number(r["net_rev"]), number(r["rider_cost"]), r["experiment_group"] or "unassigned",
        ])

store_nights = []
with gzip.open(SOURCE / "store_nights.csv.gz", "rt", encoding="utf-8", newline="") as stream:
    for r in csv.DictReader(stream):
        store_nights.append([
            r["store_id"], r["city"], number(r["week"], True),
            number(r["night_orders"], True), number(r["store_cost"]),
        ])

payload = {
    "rows": rows,
    "store_nights": store_nights,
    "bands": ["Night 00-04", "Early 04-06", "Morning 06-12", "Afternoon 12-18", "Evening 18-22", "Late 22-24"],
    "groups": sorted({r[14] for r in rows}),
    "cities": sorted({r[3] for r in rows}),
    "weeks": sorted({r[4] for r in rows}),
}

with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as stream:
    json.dump(payload, stream, separators=(",", ":"), ensure_ascii=False)
print(f"Wrote {OUT.name}: {len(rows):,} delivered orders, {OUT.stat().st_size:,} compressed bytes")
