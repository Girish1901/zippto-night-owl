"""Writes SYNTHETIC data with the same columns as the real exports, only to smoke-test the dashboard.
Usage: python tests/make_sample_data.py <output_dir>   (never commit this output as real data)"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(1)
cities = ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
stores = [(f"S{c[:3].upper()}{i:02d}", c) for c in cities for i in range(4)]
users = pd.DataFrame({"customer_id": [f"C{i:06d}" for i in range(6000)]})
users["experiment_group"] = rng.choice(["free_delivery", "control"], len(users))
n = 30000
o = pd.DataFrame({"order_id": [f"O{i:07d}" for i in range(n)], "customer_id": rng.choice(users.customer_id, n)})
si = rng.integers(0, len(stores), n); o["store_id"] = [stores[i][0] for i in si]; o["city"] = [stores[i][1] for i in si]
dates = pd.to_datetime("2026-09-28") + pd.to_timedelta(rng.integers(0, 56, n), unit="D")
o["order_date"] = dates.strftime("%Y-%m-%d"); o["week"] = ((dates - pd.Timestamp("2026-09-28")).days // 7 + 1)
hour = np.where(rng.random(n) < 0.17, rng.integers(0, 4, n), rng.integers(6, 24, n)); o["ist_hour"] = hour
band = pd.cut(hour, [-1, 3, 11, 17, 21, 24], labels=["Night 00-04", "Morning 06-12", "Afternoon 12-18", "Evening 18-22", "Late 22-24"]).astype(str)
o["hour_band"] = band; o["is_night"] = (hour < 4).astype(int)
o["gmv"] = np.round(rng.gamma(4, 130, n), 2); o["discount"] = np.where(rng.random(n) < .3, 75, 0).astype(float)
o = o.merge(users, on="customer_id")
o["delivery_fee"] = np.where(o.is_night == 1, np.where(o.experiment_group == "free_delivery", 0, 25), 15).astype(float)
o["net_rev"] = np.round(.22 * (o.gmv - o.discount) + o.delivery_fee, 2)
o["rider_cost"] = np.where(o.ist_hour < 4, 58.0, np.where(o.ist_hour >= 22, 42.0, 34.0))
o["margin_before_store"] = np.round(o.net_rev - o.rider_cost - 7, 2)
sn = o[o.is_night == 1].groupby(["store_id", "order_date"]).size().rename("sn").reset_index()
o = o.merge(sn, on=["store_id", "order_date"], how="left")
o["store_cost_alloc"] = np.where(o.is_night == 1, 2300 / o.sn, 0).round(4); o = o.drop(columns="sn")
o["on_time"] = (rng.random(len(o)) < np.where(o.is_night == 1, .8, .66)).astype(int)
o["refund_gmv"] = np.where(rng.random(len(o)) < .02, -(o.gmv * .8).round(2), 0.0)
o.to_csv(out / "orders_since_launch.csv", index=False)
nights = [(s, c, (pd.Timestamp("2026-09-28") + pd.Timedelta(days=d)).strftime("%Y-%m-%d"), d // 7 + 1) for s, c in stores for d in range(56)]
nt = pd.DataFrame(nights, columns=["store_id", "city", "night_date", "week"])
cnt = o[o.is_night == 1].groupby(["store_id", "order_date"]).size().rename("night_orders").reset_index().rename(columns={"order_date": "night_date"})
nt = nt.merge(cnt, how="left").fillna({"night_orders": 0}); nt["store_cost"] = 2300.0; nt.to_csv(out / "store_nights.csv", index=False)
users.to_csv(out / "experiment_users.csv", index=False)
pd.DataFrame({"step_no": [1, 2], "step": ["sample", "sample"], "rows_before": [0, 0], "rows_after": [0, 0], "rows_affected": [0, 0]}).to_csv(out / "clean_log.csv", index=False)
print("wrote", out)
