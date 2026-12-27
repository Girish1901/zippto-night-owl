"""Recompute the experiment readout from the generated CSV tables.

Run from any directory with the project environment:
    python analysis/experiment_stats.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "dashboard" / "data"


def p_normal(z: float) -> float:
    return math.erfc(abs(float(z)) / math.sqrt(2))


def diff_stats(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    diff = float(a.mean() - b.mean())
    se = math.sqrt(float(a.var(ddof=1)) / len(a) + float(b.var(ddof=1)) / len(b))
    return diff, se, p_normal(diff / se if se else 0)


def ratio_stats(values, counts):
    values, counts = np.asarray(values, float), np.asarray(counts, float)
    ratio = float(values.mean() / counts.mean())
    residual = values - ratio * counts
    se = float(residual.std(ddof=1) / (math.sqrt(len(values)) * counts.mean()))
    return ratio, se


def main():
    orders = pd.read_csv(DATA / "orders_since_launch.csv.gz")
    users = pd.read_csv(DATA / "experiment_users.csv.gz")
    night = orders.loc[orders.is_night.eq(1)].copy()
    per_user = night.groupby("customer_id").agg(
        n=("order_id", "size"), gmv=("gmv", "sum"), margin=("margin_before_store", "sum")
    )
    assigned = users.merge(per_user, left_on="customer_id", right_index=True, how="left").fillna(
        {"n": 0, "gmv": 0, "margin": 0}
    )
    free = assigned.loc[assigned.experiment_group.eq("free_delivery")]
    control = assigned.loc[assigned.experiment_group.eq("control")]
    free_n, control_n = free.n.to_numpy(float), control.n.to_numpy(float)
    mf, mc = float(free_n.mean()), float(control_n.mean())
    vf, vc = float(free_n.var(ddof=1)), float(control_n.var(ddof=1))
    diff, se, p = diff_stats(free_n, control_n)
    lift = mf / mc - 1
    log_se = math.sqrt(vf / (len(free_n) * mf**2) + vc / (len(control_n) * mc**2))
    lift_ci = (math.exp(math.log(mf / mc) - 1.96 * log_se) - 1,
               math.exp(math.log(mf / mc) + 1.96 * log_se) - 1)
    pf, pc = float((free_n > 0).mean()), float((control_n > 0).mean())
    pooled = ((free_n > 0).sum() + (control_n > 0).sum()) / (len(free_n) + len(control_n))
    conv_z = (pf - pc) / math.sqrt(pooled * (1 - pooled) * (1 / len(free_n) + 1 / len(control_n)))
    conv_se = math.sqrt(pf * (1-pf) / len(free_n) + pc * (1-pc) / len(control_n))
    conv_ci = (pf-pc-1.96*conv_se, pf-pc+1.96*conv_se)
    af, saf = ratio_stats(free.gmv, free.n)
    ac, sac = ratio_stats(control.gmv, control.n)
    aov_diff, aov_se = af-ac, math.sqrt(saf**2+sac**2)
    margin_diff, margin_se, margin_p = diff_stats(free.margin, control.margin)

    print(f"assigned users: free {len(free):,}; control {len(control):,}")
    print(f"night orders/user: free {mf:.5f}; control {mc:.5f}; difference {diff:+.5f} (95% CI {diff-1.96*se:+.5f} to {diff+1.96*se:+.5f}, p={p:.4g})")
    print(f"relative lift: {lift:+.2%} (95% CI {lift_ci[0]:+.2%} to {lift_ci[1]:+.2%})")
    print(f"night conversion: free {pf:.2%}; control {pc:.2%}; difference {pf-pc:+.2%} (95% CI {conv_ci[0]:+.2%} to {conv_ci[1]:+.2%}, p={p_normal(conv_z):.4g})")
    print(f"night AOV: free ₹{af:,.2f}; control ₹{ac:,.2f}; difference ₹{aov_diff:+,.2f} (95% CI ₹{aov_diff-1.96*aov_se:+,.2f} to ₹{aov_diff+1.96*aov_se:+,.2f})")
    print(f"variable contribution/user: free ₹{free.margin.mean():,.2f}; control ₹{control.margin.mean():,.2f}; difference ₹{margin_diff:+,.2f} (95% CI ₹{margin_diff-1.96*margin_se:+,.2f} to ₹{margin_diff+1.96*margin_se:+,.2f}, p={margin_p:.4g})")

    for week, week_orders in night.groupby("week"):
        counts = week_orders.groupby("customer_id").size().rename("n")
        wk = users.merge(counts, on="customer_id", how="left").fillna({"n": 0})
        f = wk.loc[wk.experiment_group.eq("free_delivery"), "n"].to_numpy(float)
        c = wk.loc[wk.experiment_group.eq("control"), "n"].to_numpy(float)
        ratio = float(f.mean() / c.mean())
        se_log = math.sqrt(float(f.var(ddof=1)) / (len(f)*float(f.mean())**2) + float(c.var(ddof=1)) / (len(c)*float(c.mean())**2))
        print(f"week {week}: free {f.mean():.4f}/user; control {c.mean():.4f}/user; lift {ratio-1:+.1%} (95% CI {math.exp(math.log(ratio)-1.96*se_log)-1:+.1%} to {math.exp(math.log(ratio)+1.96*se_log)-1:+.1%})")


if __name__ == "__main__":
    main()
