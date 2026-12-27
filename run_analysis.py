"""Run the full Zippto Night Owl analysis without SQL Server.

Usage: python run_analysis.py
Optional: python run_analysis.py --dataset-dir PATH
"""
from __future__ import annotations
import argparse
import json
import math
import sys
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
LAUNCH = pd.Timestamp("2026-09-28")
CITY = {
    "blr": "Bengaluru", "bangalore": "Bengaluru", "bengaluru": "Bengaluru",
    "bombay": "Mumbai", "mumbai": "Mumbai",
    "gurgaon": "Gurugram", "gurugram": "Gurugram",
    "hyd": "Hyderabad", "hyderabad": "Hyderabad",
}
BANDS = ["Night 00-04", "Early 04-06", "Morning 06-12", "Afternoon 12-18", "Evening 18-22", "Late 22-24"]
FILES = {"orders.csv", "customers.csv", "stores.csv", "riders.csv", "experiment_assignment.csv", "cost_sheet.json", "cost_rider_by_hour.csv"}


def city_names(s):
    return s.astype("string").str.strip().str.casefold().map(CITY)


def get_data(arg):
    if arg:
        p = Path(arg).expanduser().resolve()
        if p.is_file() and p.suffix.lower() == ".zip":
            dest = ROOT / "data" / "raw"
            dest.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(p) as z:
                root = dest.resolve()
                for item in z.infolist():
                    target = (dest / item.filename).resolve()
                    if target != root and root not in target.parents:
                        raise ValueError("Unsafe path in dataset zip")
                z.extractall(dest)
            p = dest
        if all((p / f).is_file() for f in FILES):
            return p
        raise FileNotFoundError(f"Dataset files not found in {p}")
    dest = ROOT / "data" / "raw"
    if all((dest / f).is_file() for f in FILES):
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / "zippto_night_owl_v1.1.zip"
    if not archive.exists():
        print("Downloading the dataset...")
        req = urllib.request.Request(URL, headers={"User-Agent": "Zippto-Night-Owl-analysis/1.0"})
        with urllib.request.urlopen(req, timeout=90) as src:
            archive.write_bytes(src.read())
    with zipfile.ZipFile(archive) as z:
        root = dest.resolve()
        for item in z.infolist():
            target = (dest / item.filename).resolve()
            if target != root and root not in target.parents:
                raise ValueError("Unsafe path in dataset zip")
        z.extractall(dest)
    if not all((dest / f).is_file() for f in FILES):
        raise FileNotFoundError(f"Dataset zip did not contain all required files: {dest}")
    return dest


def clean_orders(folder):
    raw = pd.read_csv(folder / "orders.csv")
    raw_n = len(raw)
    q10 = int(raw["order_id"].duplicated().sum())
    utc_n = int(raw["source_system"].astype("string").str.casefold().eq("legacy_pos").sum())
    raw_test = int(raw["is_test"].astype("string").str.strip().str.casefold().isin({"true", "1", "yes"}).sum())

    exact_n = int(raw.duplicated().sum())
    x = raw.drop_duplicates().copy()
    after_exact = len(x)
    is_test = x["is_test"].astype("string").str.strip().str.casefold().isin({"true", "1", "yes"})
    test_n = int(is_test.sum())
    x = x.loc[~is_test].copy()
    after_test = len(x)

    old_city = x["city"].astype("string")
    x["city"] = city_names(x["city"])
    if x["city"].isna().any():
        raise ValueError("Unknown city spelling: " + ", ".join(old_city[x["city"].isna()].unique()))
    city_n = int(old_city.ne(x["city"]).sum())

    source = x["source_system"].astype("string").str.casefold()
    app = source.eq("app")
    legacy = source.eq("legacy_pos")
    if not (app | legacy).all():
        raise ValueError("Unexpected source_system value in orders.csv")
    ist = pd.Series(pd.NaT, index=x.index, dtype="datetime64[ns]")
    ist.loc[app] = pd.to_datetime(x.loc[app, "created_at"], format="mixed", errors="coerce").to_numpy()
    utc = pd.to_datetime(x.loc[legacy, "created_at"], format="mixed", utc=True, errors="coerce")
    ist.loc[legacy] = utc.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None).to_numpy()
    if ist.isna().any():
        raise ValueError(f"Unparsed timestamps: {int(ist.isna().sum())}")
    x["created_ist"] = ist
    x["ist_hour"] = ist.dt.hour
    x["order_date_ist"] = ist.dt.normalize()
    x["is_night"] = ist.dt.hour.lt(4).astype("int8")
    x["since_launch"] = ist.ge(LAUNCH).astype("int8")

    x["_rank"] = (~app.reindex(x.index)).astype("int8")
    x = x.sort_values(["_rank", "created_ist"], kind="stable")
    before_key_dedup = len(x)
    cross_n = int(x.duplicated(["order_id", "status"]).sum())
    x = x.drop_duplicates(["order_id", "status"]).drop(columns="_rank").copy()
    status = {str(k): int(v) for k, v in x["status"].value_counts().items()}

    refunds = x.loc[x["status"].eq("REFUNDED")].copy()
    refunds["parent_order_id"] = refunds["order_id"].astype("string").str.replace(r"-R$", "", regex=True)
    delivered = x.loc[x["status"].eq("DELIVERED")].copy()
    parent_ids = set(delivered["order_id"].astype("string"))
    unmatched = int((~refunds["parent_order_id"].isin(parent_ids)).sum())
    if unmatched:
        raise ValueError(f"{unmatched} cleaned refund rows have no delivered parent")
    refund_map = refunds.groupby("parent_order_id")["gmv"].sum()
    delivered["refund_gmv"] = delivered["order_id"].astype("string").map(refund_map).fillna(0.0)

    log = pd.DataFrame([
        [1, "Identical rows", raw_n, after_exact, exact_n],
        [2, "Test orders", after_exact, after_test, test_n],
        [3, "City spelling fixes", after_test, after_test, city_n],
        [4, "legacy_pos UTC to IST", after_test, after_test, utc_n],
        [5, "Duplicate order_id + status after normalization", before_key_dedup, len(x), cross_n],
    ], columns=["step_no", "step", "rows_before", "rows_after", "rows_affected"])
    meta = {
        "raw_rows": raw_n, "raw_duplicate_id_rows": q10, "exact_duplicate_rows": exact_n,
        "raw_test_rows": raw_test, "test_rows_removed": test_n, "city_rows_fixed": city_n,
        "utc_rows": utc_n, "normalized_duplicate_rows": cross_n, "final_rows": len(x),
        "status_counts": status, "refund_rows": len(refunds), "unmatched_refunds": unmatched,
    }
    return x, delivered, log, meta


def export_clean_tables(cleaned, log):
    """Write CSV equivalents of dbo.orders_final, dbo.refunds_final and dbo.clean_log."""
    out = ROOT / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(out / "orders_final.csv.gz", index=False, compression="gzip")
    refunds = cleaned.loc[cleaned["status"].eq("REFUNDED"), ["order_id", "gmv"]].copy()
    refunds["parent_order_id"] = refunds["order_id"].astype("string").str.replace(r"-R$", "", regex=True)
    refunds = refunds.rename(columns={"gmv": "refund_gmv"})[["parent_order_id", "refund_gmv"]]
    refunds.to_csv(out / "refunds_final.csv.gz", index=False, compression="gzip")
    log.to_csv(out / "clean_log.csv", index=False)


def p_normal(z):
    return math.erfc(abs(float(z)) / math.sqrt(2))


def diff_stats(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    m1, m0 = float(a.mean()), float(b.mean())
    se = math.sqrt(float(a.var(ddof=1))/len(a) + float(b.var(ddof=1))/len(b))
    d = m1 - m0
    return {"free": m1, "control": m0, "difference": d, "lo": d-1.96*se, "hi": d+1.96*se, "p": p_normal(d/se if se else 0)}


def ratio_stats(values, counts):
    values, counts = np.asarray(values, float), np.asarray(counts, float)
    mc = float(counts.mean())
    ratio = float(values.mean()/mc)
    residual = values-ratio*counts
    se = float(residual.std(ddof=1)/(math.sqrt(len(values))*mc))
    return ratio, se


def analysis(folder, cleaned, delivered, clean_log, meta):
    costs = json.loads((folder / "cost_sheet.json").read_text(encoding="utf-8"))
    rider = pd.read_csv(folder / "cost_rider_by_hour.csv").set_index("hour")["rider_cost_per_order"]
    stores = pd.read_csv(folder / "stores.csv")
    stores["city"] = city_names(stores["city"])
    customers = pd.read_csv(folder / "customers.csv")
    customers["city"] = city_names(customers["city"])
    assign = pd.read_csv(folder / "experiment_assignment.csv")
    if assign["customer_id"].duplicated().any():
        raise ValueError("Duplicate customer_id in experiment assignment")
    since = delivered.loc[delivered["created_ist"].ge(LAUNCH)].copy()
    since["order_date_ist"] = since["created_ist"].dt.normalize()
    since["ist_hour"] = since["created_ist"].dt.hour
    since["is_night"] = since["ist_hour"].lt(4).astype("int8")
    since["week"] = ((since["order_date_ist"]-LAUNCH).dt.days//7+1).astype(int)

    def band(h):
        if h < 4: return BANDS[0]
        if h < 6: return BANDS[1]
        if h < 12: return BANDS[2]
        if h < 18: return BANDS[3]
        if h < 22: return BANDS[4]
        return BANDS[5]
    since["hour_band"] = since["ist_hour"].map(band)
    if set(range(24)) - set(rider.index):
        raise ValueError("Rider cost file must contain all 24 hours")
    since["rider_cost"] = since["ist_hour"].map(rider).astype(float)
    packaging = float(costs["packaging_cost_per_order"])
    store_cost_each = float(costs["night_store_cost_per_store_per_night_inr"])
    since["net_rev"] = float(costs["gross_margin_on_goods"])*(since["gmv"]-since["discount"])+since["delivery_fee"]
    since["margin_before_store"] = since["net_rev"]-since["rider_cost"]-packaging
    since["on_time"] = since["delivered_minutes"].le(since["promised_minutes"]).astype(int)

    end = since["order_date_ist"].max()
    dates = pd.date_range(LAUNCH, end, freq="D")
    night_stores = stores.loc[stores["night_enabled"].astype("string").str.casefold().isin({"true","1","yes"})]
    sn = night_stores.assign(_k=1).merge(pd.DataFrame({"night_date": dates, "_k": 1}), on="_k").drop(columns="_k")
    occ = since.loc[since["is_night"].eq(1)].groupby(["store_id","order_date_ist"]).size().rename("night_orders").reset_index().rename(columns={"order_date_ist":"night_date"})
    sn = sn.merge(occ, on=["store_id","night_date"], how="left")
    sn["night_orders"] = sn["night_orders"].fillna(0).astype(int)
    sn["store_cost"] = store_cost_each
    sn["week"] = ((sn["night_date"]-LAUNCH).dt.days//7+1).astype(int)
    per_store_date = occ.rename(columns={"night_date":"order_date_ist"})
    since = since.merge(per_store_date, on=["store_id","order_date_ist"], how="left")
    since["night_orders"] = since["night_orders"].fillna(0).astype(int)
    since["store_cost_alloc"] = np.where(since["is_night"].eq(1), store_cost_each/since["night_orders"].clip(lower=1), 0)
    since = since.merge(assign[["customer_id","experiment_group"]], on="customer_id", how="left")
    since["experiment_group"] = since["experiment_group"].fillna("unassigned")

    night, day = since.loc[since.is_night.eq(1)], since.loc[since.is_night.eq(0)]
    store_total = float(sn["store_cost"].sum())
    nmargin = float(night["margin_before_store"].sum())
    dmargin = float(day["margin_before_store"].sum())
    city_cost = sn.groupby("city")["store_cost"].sum()
    city_n = night.groupby("city").agg(orders=("order_id","size"), before_store=("margin_before_store","sum"))
    city_n["store_cost"] = city_n.index.map(city_cost).fillna(0)
    city_n["margin_per_order"] = (city_n["before_store"]-city_n["store_cost"])/city_n["orders"]
    city_n = city_n.sort_values("margin_per_order")

    q2 = since.groupby("city").agg(gmv=("gmv","sum"), refunds=("refund_gmv","sum"))
    q2["net_gmv"] = q2["gmv"]+q2["refunds"]
    q2 = q2.sort_values("net_gmv", ascending=False)
    repeat = night.groupby("customer_id").size()
    refund_rate = {
        "night": float(-night.refund_gmv.sum()/night.gmv.sum()),
        "day": float(-day.refund_gmv.sum()/day.gmv.sum()),
    }

    users = assign[["customer_id","experiment_group"]].copy()
    nu = night.groupby("customer_id").size().rename("n")
    gu = night.groupby("customer_id").gmv.sum().rename("gmv")
    mu = night.groupby("customer_id").margin_before_store.sum().rename("margin")
    users = users.merge(nu,on="customer_id",how="left").merge(gu,on="customer_id",how="left").merge(mu,on="customer_id",how="left").fillna({"n":0,"gmv":0,"margin":0})
    users["n"] = users["n"].astype(int)
    f, c = users.loc[users.experiment_group.eq("free_delivery")], users.loc[users.experiment_group.eq("control")]
    freq = diff_stats(f["n"], c["n"])
    lift = freq["free"]/freq["control"]-1
    se_log = math.sqrt(float(f["n"].var(ddof=1))/(len(f)*freq["free"]**2)+float(c["n"].var(ddof=1))/(len(c)*freq["control"]**2))
    lift_lo, lift_hi = math.exp(math.log(1+lift)-1.96*se_log)-1, math.exp(math.log(1+lift)+1.96*se_log)-1
    pf, pc = float((f.n>0).mean()), float((c.n>0).mean())
    conv_diff=pf-pc
    conv_se=math.sqrt(pf*(1-pf)/len(f)+pc*(1-pc)/len(c))
    pooled=(float((f.n>0).sum())+float((c.n>0).sum()))/(len(f)+len(c))
    conv_zse=math.sqrt(pooled*(1-pooled)*(1/len(f)+1/len(c)))
    conversion={"free":pf,"control":pc,"difference":conv_diff,"lo":conv_diff-1.96*conv_se,"hi":conv_diff+1.96*conv_se,"p":p_normal(conv_diff/conv_zse if conv_zse else 0)}
    af, saf=ratio_stats(f.gmv,f.n)
    ac, sac=ratio_stats(c.gmv,c.n)
    ase=math.sqrt(saf**2+sac**2)
    aov={"free":af,"control":ac,"difference":af-ac,"lo":af-ac-1.96*ase,"hi":af-ac+1.96*ase,"p":p_normal((af-ac)/ase if ase else 0)}
    margin=diff_stats(f.margin,c.margin)

    pre=delivered.loc[delivered.created_ist.lt(LAUNCH)].groupby("customer_id").size().rename("pre")
    base=assign.merge(pre,on="customer_id",how="left").fillna({"pre":0})
    basecheck=diff_stats(base.loc[base.experiment_group.eq("free_delivery"),"pre"],base.loc[base.experiment_group.eq("control"),"pre"])
    weekly=[]
    nweeks=int((end-LAUNCH).days//7+1)
    for w in range(1,nweeks+1):
        counts=night.loc[night.week.eq(w)].groupby("customer_id").size().rename("n")
        wu=assign.merge(counts,on="customer_id",how="left").fillna({"n":0})
        wf=wu.loc[wu.experiment_group.eq("free_delivery"),"n"].to_numpy()
        wc=wu.loc[wu.experiment_group.eq("control"),"n"].to_numpy()
        st=diff_stats(wf,wc)
        r=st["free"]/st["control"]
        sl=math.sqrt(float(np.var(wf,ddof=1))/(len(wf)*st["free"]**2)+float(np.var(wc,ddof=1))/(len(wc)*st["control"]**2))
        weekly.append({"week":w,"free":st["free"],"control":st["control"],"lift_pct":100*(r-1),"lo_pct":100*(math.exp(math.log(r)-1.96*sl)-1),"hi_pct":100*(math.exp(math.log(r)+1.96*sl)-1)})
    weekly=pd.DataFrame(weekly)

    balance=assign.merge(customers[["customer_id","city"]].drop_duplicates("customer_id"),on="customer_id",how="left")
    city_diffs=[]
    for city in sorted(balance.city.dropna().unique()):
        shf=float((balance.loc[balance.experiment_group.eq("free_delivery"),"city"]==city).mean())
        shc=float((balance.loc[balance.experiment_group.eq("control"),"city"]==city).mean())
        city_diffs.append(abs(100*(shf-shc)))
    max_city=max(city_diffs,default=0)

    night_city=city_n.reset_index()
    band=since.groupby(["city","hour_band"],observed=True).agg(orders=("order_id","size"),net_rev=("net_rev","mean"),rider=("rider_cost","mean"),margin_before_store=("margin_before_store","mean")).reset_index()
    band["store_cost"]=np.where(band.hour_band.eq("Night 00-04"),band.city.map(city_cost),0)
    band["store_cost_per_order"]=band.store_cost/band.orders
    band["contribution_margin_per_order"]=band.margin_before_store-band.store_cost_per_order
    band["hour_band"]=pd.Categorical(band.hour_band,BANDS,ordered=True)
    band=band.sort_values(["city","hour_band"])

    q={
        "q1":int(delivered.shape[0]),
        "q2":[{"city":i,"gmv":float(r.gmv),"refunds":float(r.refunds),"net":float(r.net_gmv)} for i,r in q2.iterrows()],
        "q3_night":int(len(night)),"q3_total":int(len(since)),"q3_share":float(len(night)/len(since)),
        "q4_night":float(night.gmv.mean()),"q4_day":float(day.gmv.mean()),
        "q5_night":float(night.on_time.mean()),"q5_day":float(day.on_time.mean()),
        "q6_night":float((nmargin-store_total)/len(night)),"q6_day":float(dmargin/len(day)),
        "q6_before_store":nmargin,"q6_store":store_total,
        "q7":[{"city":r.city,"orders":int(r.orders),"margin":float(r.margin_per_order)} for r in night_city.itertuples(index=False)],
        "q8_rate":float(repeat.ge(2).mean()),"q8_repeat":int(repeat.ge(2).sum()),"q8_customers":int(len(repeat)),
        "q9_night":refund_rate["night"],"q9_day":refund_rate["day"],
        "q10":meta["raw_duplicate_id_rows"],"q11":meta["utc_rows"],
        "q12_free":float(f.n.mean()),"q12_control":float(c.n.mean()),"q12_lift":float(lift),
        "dates":len(dates),"store_nights":len(sn),"empty_store_nights":int(sn.night_orders.eq(0).sum()),
    }

    query_dir = ROOT / "analysis" / "query_tables"
    query_dir.mkdir(parents=True, exist_ok=True)
    query_outputs = {
        "q01_delivered_orders": pd.DataFrame([{"delivered_orders": q["q1"]}]),
        "q02_net_gmv_by_city": q2.reset_index().rename(columns={"net_gmv": "net_gmv"}),
        "q03_night_share": pd.DataFrame([{"orders_since_launch": q["q3_total"], "night_orders": q["q3_night"], "night_share_pct": 100*q["q3_share"]}]),
        "q04_aov": pd.DataFrame([{"period": "Night", "orders": len(night), "avg_gmv": q["q4_night"]}, {"period": "Day", "orders": len(day), "avg_gmv": q["q4_day"]}]),
        "q05_on_time": pd.DataFrame([{"period": "Night", "orders": len(night), "on_time_pct": 100*q["q5_night"]}, {"period": "Day", "orders": len(day), "on_time_pct": 100*q["q5_day"]}]),
        "q06_contribution_margin": pd.DataFrame([{"period": "Night", "orders": len(night), "margin_before_store": nmargin, "store_cost": store_total, "contribution_margin_total": nmargin-store_total, "margin_per_order": q["q6_night"]}, {"period": "Day", "orders": len(day), "margin_before_store": dmargin, "store_cost": 0.0, "contribution_margin_total": dmargin, "margin_per_order": q["q6_day"]}]),
        "q07_night_margin_by_city": city_n.reset_index(),
        "q08_night_repeat": pd.DataFrame([{"night_customers": q["q8_customers"], "repeat_customers": q["q8_repeat"], "repeat_rate_pct": 100*q["q8_rate"]}]),
        "q09_refund_rate": pd.DataFrame([{"period": "Night", "gmv": night.gmv.sum(), "refunded_gmv": -night.refund_gmv.sum(), "refund_rate_pct": 100*q["q9_night"]}, {"period": "Day", "gmv": day.gmv.sum(), "refunded_gmv": -day.refund_gmv.sum(), "refund_rate_pct": 100*q["q9_day"]}]),
        "q10_duplicate_rows": pd.DataFrame([{"raw_rows": meta["raw_rows"], "distinct_order_ids": meta["raw_rows"]-meta["raw_duplicate_id_rows"], "duplicate_order_id_rows": meta["raw_duplicate_id_rows"]}]),
        "q11_utc_rows": pd.DataFrame([{"raw_rows": meta["raw_rows"], "utc_rows": meta["utc_rows"]}]),
        "q12_experiment": pd.DataFrame([{"experiment_group": g, "assigned_users": len(users.loc[users.experiment_group.eq(g)]), "users_with_night_order": int((users.loc[users.experiment_group.eq(g), "n"] > 0).sum()), "night_orders": int(users.loc[users.experiment_group.eq(g), "n"].sum()), "night_orders_per_user": float(users.loc[users.experiment_group.eq(g), "n"].mean()), "lift_pct_vs_control": 100*q["q12_lift"] if g == "free_delivery" else 0.0} for g in ["free_delivery", "control"]]),
    }
    for name, table in query_outputs.items():
        table.to_csv(query_dir / f"{name}.csv", index=False)

    out=ROOT/"dashboard"/"data"; out.mkdir(parents=True,exist_ok=True)
    cols=["order_id","customer_id","store_id","city","order_date_ist","week","ist_hour","hour_band","is_night","gmv","discount","delivery_fee","net_rev","rider_cost","margin_before_store","store_cost_alloc","on_time","refund_gmv","experiment_group"]
    export=since[cols].rename(columns={"order_date_ist":"order_date"}).copy()
    export["order_date"]=export["order_date"].dt.strftime("%Y-%m-%d")
    export.to_csv(out/"orders_since_launch.csv.gz",index=False,compression="gzip")
    sn[["store_id","city","night_date","week","night_orders","store_cost"]].assign(night_date=lambda d:d.night_date.dt.strftime("%Y-%m-%d")).to_csv(out/"store_nights.csv.gz",index=False,compression="gzip")
    assign[["customer_id","experiment_group"]].to_csv(out/"experiment_users.csv.gz",index=False,compression="gzip")
    clean_log.to_csv(out/"clean_log.csv.gz",index=False,compression="gzip")
    (ROOT/"analysis").mkdir(exist_ok=True)
    q2.reset_index().to_csv(ROOT/"analysis"/"net_gmv_by_city.csv",index=False)
    night_city.to_csv(ROOT/"analysis"/"night_margin_by_city.csv",index=False)
    band.to_csv(ROOT/"analysis"/"unit_economics_by_city_hour.csv",index=False)
    weekly.to_csv(ROOT/"analysis"/"experiment_weekly_lift.csv",index=False)

    answers_md(q)
    quality_md(q,meta,clean_log)
    experiment_md(q,freq,lift_lo,lift_hi,conversion,aov,margin,basecheck,max_city,weekly,night_city,len(f),len(c))
    (ROOT/"analysis"/"results.json").write_text(json.dumps({"answers":q,"data_quality":meta},indent=2,ensure_ascii=False),encoding="utf-8")
    return q


def cash(x):
    return f"₹{x:,.2f}"


def answers_md(q):
    city_text="; ".join(f"{x['city']} {cash(x['net'])}" for x in q["q2"])
    worst=q["q7"][0]
    questions = [
        "Delivered orders after cleaning (all 16 weeks)", "Net GMV by city since launch, ranked", "Share of orders since launch that are night orders", "Average GMV of night and day orders since launch", "On-time percentage for night and day orders since launch", "Contribution margin per order for night and day", "City with the most negative night contribution margin per order", "Night repeat rate (two or more night orders)", "Refunded GMV as a share of GMV, night and day", "Raw duplicate order rows", "Raw rows stamped in UTC", "Night orders per assigned user by experiment group and lift",
    ]
    queries = [
        "sql/05_answers_q01_q12.sql Q1 — COUNT delivered rows in orders_final.",
        "sql/05_answers_q01_q12.sql Q2 — SUM(GMV + linked refund GMV) by city, descending.",
        "sql/05_answers_q01_q12.sql Q3 — night orders / delivered orders since launch.",
        "sql/05_answers_q01_q12.sql Q4 — AVG(GMV) grouped by is_night.",
        "sql/05_answers_q01_q12.sql Q5 — AVG(delivered_minutes <= promised_minutes) by is_night.",
        "sql/06_unit_economics.sql Q6 — (net revenue - rider - packaging - all store-night costs) / orders.",
        "sql/06_unit_economics.sql Q7 — apply each city's store-night cost to its night margin, then divide by orders.",
        "sql/05_answers_q01_q12.sql Q8 — customers with 2+ night orders / customers with 1+.",
        "sql/05_answers_q01_q12.sql Q9 — -SUM(refund_gmv) / SUM(GMV) by parent order's night flag.",
        "sql/05_answers_q01_q12.sql Q10 — raw row count - distinct raw order_id count.",
        "sql/05_answers_q01_q12.sql Q11 — COUNT raw legacy_pos rows (UTC source).",
        "sql/05_answers_q01_q12.sql Q12 — assigned-user left join, mean night-order count; free / control - 1.",
    ]
    answers = [
        f"{q['q1']:,}", city_text, f"{100*q['q3_share']:.2f}% ({q['q3_night']:,} / {q['q3_total']:,})", f"Night {cash(q['q4_night'])}; day {cash(q['q4_day'])}", f"Night {100*q['q5_night']:.2f}%; day {100*q['q5_day']:.2f}%", f"Night {cash(q['q6_night'])}; day {cash(q['q6_day'])} per order", f"{worst['city']} ({cash(worst['margin'])} per night order)", f"{100*q['q8_rate']:.2f}% ({q['q8_repeat']:,} / {q['q8_customers']:,})", f"Night {100*q['q9_night']:.3f}%; day {100*q['q9_day']:.3f}%", f"{q['q10']:,}", f"{q['q11']:,}", f"Free {q['q12_free']:.4f}; control {q['q12_control']:.4f}; lift +{100*q['q12_lift']:.2f}%",
    ]
    rows = list(zip(range(1, 13), questions, answers, queries))
    answer_df = pd.DataFrame(rows, columns=["Q", "Question", "Answer", "SQL query / calculation"])
    answer_df.to_csv(ROOT / "analysis" / "answer_table.csv", index=False)
    answer_df.to_csv(ROOT / "dashboard" / "data" / "answer_table.csv", index=False)
    text=["# Zippto Night Owl: the 12 answers","","Night = 00:00–04:00 IST. Since launch = 28 September 2026 onward. Order metrics use cleaned delivered orders only; refunds are negative rows attached to the parent order.","","| Q | Question | Answer | SQL query / calculation |","|---:|---|---|---|"]
    text.extend(f"| {n} | {question} | {answer} | {query} |" for n,question,answer,query in rows)
    text.extend(["","Margin uses the cost sheet's 22% goods margin, order discount, delivery fee, rider cost by IST hour, ₹7 packaging, and ₹2,300 per enabled store-night. Empty store-nights are included.","","run_analysis.py writes these results and dashboard data without SQL Server."])
    (ROOT/"docs"/"answers.md").write_text("\n".join(text)+"\n",encoding="utf-8")


def quality_md(q,meta,log):
    details=["Identical rows across all 15 parsed fields; keep one.","Remove rows flagged as test orders.","Trim/case-fold and map 13 city spellings to four canonical cities.","Treat app timestamps as IST; shift legacy_pos UTC timestamps by +05:30.","After city/time normalization, keep one row per order_id and status; prefer app."]
    text=["# Data quality log","","Raw input remains unchanged. run_analysis.py creates cleaned data and dashboard exports.","",f"- Raw rows: **{meta['raw_rows']:,}**; raw repeated order IDs beyond the first: **{meta['raw_duplicate_id_rows']:,}**.",f"- Raw test rows: **{meta['raw_test_rows']:,}**; test rows remaining after exact deduplication: **{meta['test_rows_removed']:,}**.",f"- Final cleaned rows: **{meta['final_rows']:,}**; delivered **{meta['status_counts'].get('DELIVERED',0):,}**, refunds **{meta['status_counts'].get('REFUNDED',0):,}**, cancelled **{meta['status_counts'].get('CANCELLED',0):,}**.",f"- Clean refund rows: **{meta['refund_rows']:,}**; unmatched delivered parents: **{meta['unmatched_refunds']:,}**.","","| Step | Issue and fix | Rows before | Rows after | Rows affected |","|---:|---|---:|---:|---:|"]
    for i,r in enumerate(log.itertuples(index=False)):
        text.append(f"| {r.step_no} | {details[i]} | {r.rows_before:,} | {r.rows_after:,} | {r.rows_affected:,} |")
    text.extend(["","Q10 counts raw rows beyond the first occurrence of each order ID, including repeated IDs on test rows. The pipeline removes test orders in step 2, so that answer is broader than the later cross-system duplicate step.","",f"- Raw UTC rows corrected to IST: **{meta['utc_rows']:,}**.",f"- City values standardized after removing test rows: **{meta['city_rows_fixed']:,}**.",f"- Q6 includes **{q['dates']} dates × {q['store_nights']//max(q['dates'],1)} enabled stores × ₹2,300 = {cash(q['q6_store'])}**, including **{q['empty_store_nights']:,}** store-nights with no orders.","","Refund rows have negative GMV and an order ID ending in -R. Remove the suffix to link each refund to its delivered parent; the parent's IST hour and launch date define night/day and launch inclusion."])
    (ROOT/"docs"/"data_quality_log.md").write_text("\n".join(text)+"\n",encoding="utf-8")
    summary = {**meta, "launch_dates": q["dates"], "store_nights": q["store_nights"], "empty_store_nights": q["empty_store_nights"], "night_store_cost": q["q6_store"]}
    (ROOT / "dashboard" / "data" / "data_quality_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (ROOT / "analysis" / "data_quality_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


def experiment_md(q,freq,lo,hi,conv,aov,margin,base,max_city,weekly,city_night,nf,nc):
    text=["# Experiment readout: free night delivery","","Intent-to-treat denominator is every assigned user. Outcomes use cleaned delivered orders from 28 September 2026 onward. Fixed store-night costs are shared by both groups and excluded from treatment-level margin; Q6 includes those costs.","","## Randomization and baseline","",f"- Assigned users: free delivery **{nf:,}**, control **{nc:,}**.",f"- Pre-launch delivered orders per assigned user: **{base['free']:.4f}** vs **{base['control']:.4f}**; difference {base['difference']:+.4f} (95% CI {base['lo']:+.4f} to {base['hi']:+.4f}, p={base['p']:.3f}).",f"- Largest city-share gap between assigned groups: **{max_city:.2f} percentage points**.","","## Treatment effect","","| Outcome | Free delivery | Control | Effect (95% CI) | p-value |","|---|---:|---:|---:|---:|",f"| Night orders / assigned user | {freq['free']:.4f} | {freq['control']:.4f} | {100*(freq['free']/freq['control']-1):+.2f}% lift ({100*lo:+.2f}%, {100*hi:+.2f}%) | {freq['p']:.4g} |",f"| Night conversion | {100*conv['free']:.2f}% | {100*conv['control']:.2f}% | {100*conv['difference']:+.2f} pp ({100*conv['lo']:+.2f}, {100*conv['hi']:+.2f} pp) | {conv['p']:.4g} |",f"| Night-order AOV | {cash(aov['free'])} | {cash(aov['control'])} | {cash(aov['difference'])} ({cash(aov['lo'])} to {cash(aov['hi'])}) | {aov['p']:.4g} |",f"| Variable contribution / assigned user | {cash(margin['free'])} | {cash(margin['control'])} | {cash(margin['difference'])} ({cash(margin['lo'])} to {cash(margin['hi'])}) | {margin['p']:.4g} |","","Intervals and p-values use user-level outcomes with large-sample normal approximations. AOV is conditional on ordering and is therefore descriptive; its standard error is clustered by assigned user.","","## Novelty by week","","| Week | Free orders/user | Control orders/user | Lift (approx. 95% CI) |","|---:|---:|---:|---:|"]
    text.extend(f"| {r.week} | {r.free:.4f} | {r.control:.4f} | {r.lift_pct:+.1f}% ({r.lo_pct:+.1f}%, {r.hi_pct:+.1f}%) |" for r in weekly.itertuples(index=False))
    text.extend(["","Weekly denominators include all assigned users, including those with no night orders. Later-week intervals crossing zero are not proof that the treatment effect is exactly zero.","","## Night contribution by city","","| City | Night orders | Margin / night order |","|---|---:|---:|"])
    text.extend(f"| {r.city} | {int(r.orders):,} | {cash(r.margin_per_order)} |" for r in city_night.itertuples(index=False))
    (ROOT/"docs"/"experiment_readout.md").write_text("\n".join(text)+"\n",encoding="utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser(description="Run the full Zippto Night Owl analysis locally.")
    parser.add_argument("--dataset-dir",help="Dataset folder or ZIP; defaults to automatic download.")
    args=parser.parse_args()
    folder=get_data(args.dataset_dir)
    cleaned,delivered,log,meta=clean_orders(folder)
    export_clean_tables(cleaned, log)
    q=analysis(folder,cleaned,delivered,log,meta)
    print("\nAnalysis complete.")
    print(f"Delivered orders: {q['q1']:,}")
    print(f"Night share since launch: {100*q['q3_share']:.2f}%")
    print(f"Contribution/order: night {cash(q['q6_night'])}; day {cash(q['q6_day'])}")
    print(f"Experiment lift: +{100*q['q12_lift']:.2f}%")
    print(f"Answers: {ROOT/'docs'/'answers.md'}")
    print(f"Dashboard exports: {ROOT/'dashboard'/'data'}")


if __name__=="__main__":
    main()

