"""Shared calculations for the dashboard and the notebook (single source of truth)."""
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

NIGHT = "Night 00-04"
BANDS = ["Night 00-04", "Early 04-06", "Morning 06-12", "Afternoon 12-18", "Evening 18-22", "Late 22-24"]
STORE_COST_PER_NIGHT = 2300.0


def load_data(data_dir):
    d = Path(data_dir)
    def read(name):
        csv, gz, xlsx = d / f"{name}.csv", d / f"{name}.csv.gz", d / f"{name}.xlsx"
        if csv.exists():
            return pd.read_csv(csv)
        if gz.exists():
            return pd.read_csv(gz)
        if xlsx.exists():
            return pd.read_excel(xlsx)
        raise FileNotFoundError(f"{name}.csv, .csv.gz or .xlsx not found in {d}")
    orders = read("orders_since_launch")
    orders["experiment_group"] = orders["experiment_group"].fillna("unassigned")
    nights = read("store_nights")
    users = read("experiment_users")
    try:
        log = read("clean_log")
    except FileNotFoundError:
        log = pd.DataFrame()
    return orders, nights, users, log


def load_answer_table(data_dir):
    return pd.read_csv(Path(data_dir) / "answer_table.csv")


def load_quality_summary(data_dir):
    return json.loads((Path(data_dir) / "data_quality_summary.json").read_text(encoding="utf-8"))


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def idle_cost(nights, cities=None, weeks=None):
    n = nights
    if cities is not None:
        n = n[n.city.isin(cities)]
    if weeks is not None:
        n = n[(n.week >= weeks[0]) & (n.week <= weeks[1])]
    return float(n.loc[n.night_orders == 0, "store_cost"].sum())


def kpis(df, idle=0.0):
    n = len(df)
    if n == 0:
        return dict(orders=0, gmv=0, net_gmv=0, aov=np.nan, margin_pre=0, store_cost=0, contribution=0,
                    margin_per_order=np.nan, repeat=np.nan, on_time=np.nan, refund_rate=np.nan, night_customers=0)
    gmv = df.gmv.sum(); refunds = -df.refund_gmv.sum()
    margin_pre = df.margin_before_store.sum(); store = df.store_cost_alloc.sum() + idle
    night = df[df.is_night == 1]
    if len(night):
        c = night.groupby("customer_id").size()
        repeat, nc = (c >= 2).mean(), len(c)
    else:
        repeat, nc = np.nan, 0
    return dict(orders=n, gmv=gmv, net_gmv=gmv - refunds, aov=gmv / n, margin_pre=margin_pre, store_cost=store,
                contribution=margin_pre - store, margin_per_order=(margin_pre - store) / n,
                repeat=repeat, on_time=df.on_time.mean(), refund_rate=refunds / gmv if gmv else np.nan,
                night_customers=nc)


def weekly(df, nights, include_idle=True):
    rows = []
    for (wk, is_night), g in df.groupby(["week", "is_night"]):
        idle = 0.0
        if is_night == 1 and include_idle:
            idle = float(nights.loc[(nights.week == wk) & (nights.city.isin(g.city.unique())) & (nights.night_orders == 0), "store_cost"].sum())
        k = kpis(g, idle)
        rows.append(dict(week=wk, period="Night" if is_night == 1 else "Day", orders=k["orders"],
                         margin_per_order=k["margin_per_order"], aov=k["aov"], on_time=k["on_time"]))
    return pd.DataFrame(rows)


def margin_by_city_band(df, nights, include_idle=True):
    rows = []
    for (city, band), g in df.groupby(["city", "hour_band"]):
        idle = 0.0
        if band == NIGHT and include_idle:
            idle = idle_cost(nights, [city])
        k = kpis(g, idle)
        rows.append(dict(city=city, hour_band=band, orders=k["orders"], margin_before_store=g.margin_before_store.mean(),
                         store_cost_per_order=k["store_cost"] / k["orders"], margin_per_order=k["margin_per_order"]))
    out = pd.DataFrame(rows)
    out["hour_band"] = pd.Categorical(out.hour_band, BANDS, ordered=True)
    return out.sort_values(["city", "hour_band"])


def breakeven(df, nights):
    rows = []
    for city, g in df[df.is_night == 1].groupby("city"):
        sn = nights[nights.city == city]
        per_night = g.shape[0] / max(len(sn), 1)
        mb = g.margin_before_store.mean()
        rows.append(dict(city=city, orders_per_store_night=per_night, breakeven=STORE_COST_PER_NIGHT / mb, margin_before_store=mb))
    return pd.DataFrame(rows)


def scenario(df, nights, users, keep_cities, end_free):
    night = df[df.is_night == 1]
    base = night[night.city.isin(keep_cities)].margin_before_store.sum()
    store = nights[nights.city.isin(keep_cities)].store_cost.sum()
    factor = 1.0
    if end_free:
        f = night[night.experiment_group == "free_delivery"]; c = night[night.experiment_group == "control"]
        nf = (users.experiment_group == "free_delivery").sum(); nc = (users.experiment_group == "control").sum()
        proj_orders = nf * len(c) / nc + len(c)
        proj_margin = proj_orders * c.margin_before_store.mean()
        factor = proj_margin / night.margin_before_store.sum()
    return base * factor - store


def experiment(orders, users):
    night = orders[orders.is_night == 1]
    per_user = night.groupby("customer_id").size()
    u = users.assign(n=users.customer_id.map(per_user).fillna(0).astype(int))
    f = u.loc[u.experiment_group == "free_delivery", "n"].values.astype(float)
    c = u.loc[u.experiment_group == "control", "n"].values.astype(float)
    mf, mc = f.mean(), c.mean(); vf, vc = f.var(ddof=1), c.var(ddof=1)
    se = math.sqrt(vf / len(f) + vc / len(c)); diff = mf - mc
    lr = math.log(mf / mc); selr = math.sqrt(vf / (len(f) * mf**2) + vc / (len(c) * mc**2))
    lift = math.exp(lr) - 1
    lift_ci = (math.exp(lr - 1.96 * selr) - 1, math.exp(lr + 1.96 * selr) - 1)
    z = diff / se
    pf, pc = (f > 0).mean(), (c > 0).mean(); pp = ((f > 0).sum() + (c > 0).sum()) / (len(f) + len(c))
    zc = (pf - pc) / math.sqrt(pp * (1 - pp) * (1 / len(f) + 1 / len(c)))
    sed = math.sqrt(pf * (1 - pf) / len(f) + pc * (1 - pc) / len(c))
    nf_users, nc_users = len(f), len(c)
    wk = night.groupby(["week", "experiment_group"]).size().unstack(fill_value=0)
    disp = (vf / mf + vc / mc) / 2
    weeks = []
    for w, r in wk.iterrows():
        a, b = r.get("free_delivery", 0), r.get("control", 0)
        if a > 0 and b > 0:
            ratio = (a / nf_users) / (b / nc_users); s = math.sqrt(disp * (1 / a + 1 / b))
            weeks.append(dict(week=w, lift=ratio - 1, lo=math.exp(math.log(ratio) - 1.96 * s) - 1, hi=math.exp(math.log(ratio) + 1.96 * s) - 1))
    grp = night.groupby("experiment_group")
    per_user_margin = grp.margin_before_store.sum() / pd.Series({"free_delivery": nf_users, "control": nc_users})
    return dict(
        users=dict(free_delivery=nf_users, control=nc_users),
        orders_per_user=dict(free_delivery=mf, control=mc), diff=diff, diff_ci=(diff - 1.96 * se, diff + 1.96 * se),
        lift=lift, lift_ci=lift_ci, z=z, p=2 * (1 - norm_cdf(abs(z))),
        conv=dict(free_delivery=pf, control=pc), conv_diff=pf - pc, conv_ci=(pf - pc - 1.96 * sed, pf - pc + 1.96 * sed),
        conv_p=2 * (1 - norm_cdf(abs(zc))),
        per_buyer=dict(free_delivery=f[f > 0].mean(), control=c[c > 0].mean()),
        aov=grp.gmv.mean().to_dict(), fee=grp.delivery_fee.mean().to_dict(),
        margin_per_user=per_user_margin.to_dict(), weekly=pd.DataFrame(weeks),
        split_p=2 * (1 - norm_cdf(abs((nf_users - (nf_users + nc_users) / 2) / math.sqrt((nf_users + nc_users) / 4)))),
    )


def answers(orders, nights, users):
    """The 12-question answers that can be recomputed from the since-launch export."""
    a = {}
    since = orders
    net = since.groupby("city").apply(lambda g: g.gmv.sum() + g.refund_gmv.sum(), include_groups=False).sort_values(ascending=False)
    a["Q2"] = net
    night, day = since[since.is_night == 1], since[since.is_night == 0]
    a["Q3"] = 100 * len(night) / len(since)
    a["Q4"] = (night.gmv.mean(), day.gmv.mean())
    a["Q5"] = (100 * night.on_time.mean(), 100 * day.on_time.mean())
    kn = kpis(night, idle_cost(nights)); kd = kpis(day)
    a["Q6"] = (kn["margin_per_order"], kd["margin_per_order"])
    by_city = {c: kpis(g, idle_cost(nights, [c]))["margin_per_order"] for c, g in night.groupby("city")}
    a["Q7"] = pd.Series(by_city).sort_values()
    cc = night.groupby("customer_id").size(); a["Q8"] = 100 * (cc >= 2).mean()
    a["Q9"] = (100 * -night.refund_gmv.sum() / night.gmv.sum(), 100 * -day.refund_gmv.sum() / day.gmv.sum())
    e = experiment(orders, users)
    a["Q12"] = (e["orders_per_user"]["free_delivery"], e["orders_per_user"]["control"], 100 * e["lift"])
    return a
