from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lib

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("ZIPPTO_DATA_DIR", ROOT / "data"))
NAVY, BLUE, GOLD = "#123B63", "#1769AA", "#B8862B"
INK, MUTED, GRID = "#1E293B", "#64748B", "#E7EAF0"


def money(value, decimals=0):
    if pd.isna(value):
        return "—"
    sign = "−" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{decimals}f}"


def pct(value, decimals=1):
    return "—" if pd.isna(value) else f"{100 * value:.{decimals}f}%"


def section(title, caption=""):
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    if caption:
        st.markdown(f'<div class="section-caption">{caption}</div>', unsafe_allow_html=True)


def card(label, value, note=""):
    st.markdown(
        f'<div class="metric-card"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-note">{note}</div></div>',
        unsafe_allow_html=True,
    )


def styled(fig, height=300, y_title=None):
    fig.update_layout(
        height=height, margin=dict(l=12, r=12, t=38, b=12),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial", size=11, color=INK),
        title=dict(font=dict(size=13, color=INK), x=0.02, xanchor="left"),
        legend=dict(orientation="h", y=1.12, x=0.01, font=dict(size=10)),
        hoverlabel=dict(bgcolor="white", font_color=INK),
    )
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickfont=dict(color=MUTED))
    fig.update_yaxes(showgrid=True, gridcolor=GRID, zeroline=True, zerolinecolor="#C9D0D9", title=y_title, tickfont=dict(color=MUTED))
    return fig


def city_table(frame):
    out = frame.groupby("city", observed=True).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), refunds=("refund_gmv", "sum"),
        aov=("gmv", "mean"), on_time=("on_time", "mean"),
    ).reset_index()
    out["net_gmv"] = out["gmv"] + out["refunds"]
    return out


def economics_table(frame, nights, include_fixed):
    rows = []
    for (city, band), group in frame.groupby(["city", "hour_band"], observed=True):
        store_cost = 0.0
        if str(band) == lib.NIGHT and include_fixed:
            empty = nights.loc[nights["city"].eq(city) & nights["night_orders"].eq(0), "store_cost"].sum()
            store_cost = float(group["store_cost_alloc"].sum() + empty)
        before = float(group["margin_before_store"].sum())
        rows.append({
            "city": city, "hour_band": str(band), "orders": len(group),
            "net_revenue": float(group["net_rev"].mean()),
            "rider_cost": float(group["rider_cost"].mean()),
            "margin_before_store": float(group["margin_before_store"].mean()),
            "store_cost_per_order": store_cost / len(group),
            "contribution_margin": (before - store_cost) / len(group),
        })
    out = pd.DataFrame(rows)
    if len(out):
        out["hour_band"] = pd.Categorical(out["hour_band"], lib.BANDS, ordered=True)
        out = out.sort_values(["city", "hour_band"])
    return out


def exp_results(orders, users):
    night = orders.loc[orders["is_night"].eq(1)]
    outcomes = night.groupby("customer_id").agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), margin=("margin_before_store", "sum")
    )
    u = users.merge(outcomes, left_on="customer_id", right_index=True, how="left").fillna(
        {"orders": 0, "gmv": 0, "margin": 0}
    )
    f, c = u.loc[u.experiment_group.eq("free_delivery")], u.loc[u.experiment_group.eq("control")]
    fn, cn = f["orders"].to_numpy(float), c["orders"].to_numpy(float)
    mf, mc = float(fn.mean()), float(cn.mean())
    vf, vc = float(fn.var(ddof=1)), float(cn.var(ddof=1))
    se = math.sqrt(vf / len(fn) + vc / len(cn))
    diff, lift = mf - mc, mf / mc - 1
    lift_se = math.sqrt(vf / (len(fn) * mf**2) + vc / (len(cn) * mc**2))
    pf, pc = float((fn > 0).mean()), float((cn > 0).mean())
    pooled = ((fn > 0).sum() + (cn > 0).sum()) / (len(fn) + len(cn))
    conv_z = (pf - pc) / math.sqrt(pooled * (1-pooled) * (1/len(fn) + 1/len(cn)))
    conv_se = math.sqrt(pf*(1-pf)/len(fn) + pc*(1-pc)/len(cn))
    af, ac = float(f.gmv.sum()/f.orders.sum()), float(c.gmv.sum()/c.orders.sum())
    fr = f.gmv.to_numpy(float) - af * f.orders.to_numpy(float)
    cr = c.gmv.to_numpy(float) - ac * c.orders.to_numpy(float)
    aov_se = math.sqrt(fr.var(ddof=1)/(len(f)*f.orders.mean()**2) + cr.var(ddof=1)/(len(c)*c.orders.mean()**2))
    m_diff = float(f.margin.mean() - c.margin.mean())
    m_se = math.sqrt(float(f.margin.var(ddof=1)/len(f) + c.margin.var(ddof=1)/len(c)))
    weekly = []
    for week in sorted(night.week.unique()):
        counts = night.loc[night.week.eq(week)].groupby("customer_id").size().rename("n")
        wk = users.merge(counts, on="customer_id", how="left").fillna({"n": 0})
        wf, wc = wk.loc[wk.experiment_group.eq("free_delivery"), "n"].to_numpy(float), wk.loc[wk.experiment_group.eq("control"), "n"].to_numpy(float)
        ratio = float(wf.mean()/wc.mean())
        sl = math.sqrt(wf.var(ddof=1)/(len(wf)*wf.mean()**2) + wc.var(ddof=1)/(len(wc)*wc.mean()**2))
        weekly.append({"week": int(week), "lift": ratio-1, "lo": math.exp(math.log(ratio)-1.96*sl)-1, "hi": math.exp(math.log(ratio)+1.96*sl)-1})
    return {
        "f_users": len(f), "c_users": len(c), "mf": mf, "mc": mc, "diff": diff,
        "diff_ci": (diff-1.96*se, diff+1.96*se), "frequency_p": math.erfc(abs(diff/se)/math.sqrt(2)),
        "lift": lift, "lift_ci": (math.exp(math.log(mf/mc)-1.96*lift_se)-1, math.exp(math.log(mf/mc)+1.96*lift_se)-1),
        "pf": pf, "pc": pc, "conv_diff": pf-pc, "conv_ci": (pf-pc-1.96*conv_se, pf-pc+1.96*conv_se),
        "conv_p": math.erfc(abs(conv_z)/math.sqrt(2)), "af": af, "ac": ac, "aov_diff": af-ac,
        "aov_ci": (af-ac-1.96*aov_se, af-ac+1.96*aov_se),
        "aov_p": math.erfc(abs((af-ac)/aov_se)/math.sqrt(2)) if aov_se else 1.0,
        "mf_margin": float(f.margin.mean()), "mc_margin": float(c.margin.mean()), "margin_diff": m_diff,
        "margin_ci": (m_diff-1.96*m_se, m_diff+1.96*m_se),
        "margin_p": math.erfc(abs(m_diff/m_se)/math.sqrt(2)) if m_se else 1.0,
        "weekly": pd.DataFrame(weekly),
    }


def run_app():
    st.set_page_config(page_title="Zippto | Night Owl", page_icon="🌙", layout="wide", initial_sidebar_state="expanded")
    st.markdown((ROOT / "style.css").read_text(encoding="utf-8"), unsafe_allow_html=True)

    @st.cache_data(show_spinner="Loading the CSV-backed analysis...")
    def load():
        return lib.load_data(DATA)

    try:
        orders, store_nights, users, _ = load()
    except FileNotFoundError as exc:
        st.error(f"Dashboard data is missing: {exc}. Run python run_analysis.py --dataset-dir csv_files from the project root.")
        st.stop()
    orders["experiment_group"] = orders["experiment_group"].fillna("unassigned")
    cities = sorted(orders.city.dropna().unique())
    bands = [b for b in lib.BANDS if b in set(orders.hour_band.dropna())]
    groups = sorted(orders.experiment_group.dropna().unique())
    wlo, whi = int(orders.week.min()), int(orders.week.max())

    st.sidebar.markdown("## ZIPPTO")
    st.sidebar.caption("NIGHT OWL · PERFORMANCE DASHBOARD")
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Filters")
    if st.sidebar.button("Reset slicers", width="stretch"):
        for key in ("city_filter", "band_filter", "week_filter", "group_filter"):
            st.session_state.pop(key, None)
        st.rerun()
    city_choice = st.sidebar.selectbox("City", ["All cities", *cities], key="city_filter")
    selected_city = cities if city_choice == "All cities" else [city_choice]
    band_choice = st.sidebar.selectbox("IST hour band", ["All hour bands", *bands], key="band_filter")
    selected_band = bands if band_choice == "All hour bands" else [band_choice]
    selected_week = st.sidebar.slider("Week since launch", wlo, whi, (wlo, whi), key="week_filter")
    group_choice = st.sidebar.selectbox("Experiment group", ["All groups", *groups], key="group_filter")
    selected_group = groups if group_choice == "All groups" else [group_choice]
    st.sidebar.markdown("---")
    st.sidebar.caption("Night = 00:00–03:59 IST. Since launch = 28 Sep 2026 onward. Cleaned delivered orders only.")

    mask = (orders.city.isin(selected_city) & orders.hour_band.isin(selected_band)
            & orders.week.between(selected_week[0], selected_week[1]) & orders.experiment_group.isin(selected_group))
    df = orders.loc[mask].copy()
    scoped_nights = store_nights.loc[store_nights.city.isin(selected_city) & store_nights.week.between(selected_week[0], selected_week[1])].copy()
    all_groups = set(selected_group) == set(groups)
    include_fixed = all_groups and lib.NIGHT in selected_band
    idle = float(scoped_nights.loc[scoped_nights.night_orders.eq(0), "store_cost"].sum()) if include_fixed else 0.0
    if df.empty:
        st.warning("Choose at least one city, hour band, week, and experiment group.")
        st.stop()

    n = len(df)
    night = df.loc[df.is_night.eq(1)]
    customer_n = night.groupby("customer_id").size()
    repeat = float((customer_n >= 2).mean()) if len(customer_n) else np.nan
    margin = ((df.margin_before_store.sum() - df.store_cost_alloc.sum() - idle) / n) if include_fixed else float(df.margin_before_store.mean())
    day = df.loc[df.is_night.eq(0)]
    night_aov = float(night.gmv.mean()) if len(night) else np.nan
    day_aov = float(day.gmv.mean()) if len(day) else np.nan
    night_ontime = float(night.on_time.mean()) if len(night) else np.nan
    day_ontime = float(day.on_time.mean()) if len(day) else np.nan
    if len(night):
        fixed_night = idle + float(night.store_cost_alloc.sum()) if include_fixed else 0.0
        night_margin = (float(night.margin_before_store.sum()) - fixed_night) / len(night)
    else:
        night_margin = np.nan
    day_margin = float(day.margin_before_store.mean()) if len(day) else np.nan
    date_lo = pd.to_datetime(orders.loc[orders.week.eq(selected_week[0]), "order_date"]).min()
    date_hi = pd.to_datetime(orders.loc[orders.week.eq(selected_week[1]), "order_date"]).max()
    st.markdown(f'<div class="hero"><div><div class="brand">ZIPPTO · NIGHT OWL</div><h1>Are night orders worth it?</h1><p>Demand, repeat habit and contribution margin · midnight–4 AM IST</p></div><div class="range">{date_lo:%d %b} — {date_hi:%d %b %Y}</div></div>', unsafe_allow_html=True)
    cards = st.columns(7, gap="small")
    metrics = [
        ("DELIVERED ORDERS", f"{n:,}", "Selected filters"),
        ("NET GMV", money((df.gmv.sum() + df.refund_gmv.sum()) / 1e7, 2) + " cr", "After refunds"),
        ("NIGHT SHARE", pct(len(night) / n), "Of delivered orders"),
        ("AOV · NIGHT / DAY", f"{money(night_aov)} / {money(day_aov)}", "₹ per order"),
        ("MARGIN · NIGHT / DAY", f"{money(night_margin,0)} / {money(day_margin,0)}", "₹ per order"),
        ("NIGHT REPEAT", pct(repeat), "Night customers with 2+ orders"),
        ("ON-TIME · NIGHT / DAY", f"{pct(night_ontime)} / {pct(day_ontime)}", "Within promised minutes"),
    ]
    for col, values in zip(cards, metrics):
        with col:
            card(*values)

    section("Weekly demand", "Day and night trends use IST order time. Hover points to see exact values.")
    weekly = df.assign(period=np.where(df.is_night.eq(1), "Night", "Day")).groupby(["week", "period"], observed=True).agg(
        orders=("order_id", "size"), gmv=("gmv", "sum"), refunds=("refund_gmv", "sum")
    ).reset_index()
    weekly["net_gmv"] = weekly.gmv + weekly.refunds
    weekly_cols = st.columns(2, gap="medium")
    for col, field, title, ytitle in [
        (weekly_cols[0], "orders", "Delivered orders by week", "Orders"),
        (weekly_cols[1], "net_gmv", "Net GMV by week", "₹"),
    ]:
        fig = go.Figure()
        for period, color in [("Day", BLUE), ("Night", GOLD)]:
            series = weekly.loc[weekly.period.eq(period)].sort_values("week")
            if len(series):
                fig.add_trace(go.Scatter(
                    x=series.week, y=series[field], name=period, mode="lines+markers",
                    line=dict(color=color, width=2.5), marker=dict(size=7),
                    hovertemplate=f"Week %{{x}}<br>{period}: %{{y:,.0f}}<extra></extra>",
                ))
        fig.update_layout(title=title, xaxis_title="Week since launch", yaxis_title=ytitle, hovermode="x unified")
        fig.update_xaxes(tickmode="array", tickvals=list(range(selected_week[0], selected_week[1] + 1)), ticktext=[f"W{w}" for w in range(selected_week[0], selected_week[1] + 1)])
        with col:
            st.plotly_chart(styled(fig, 235, y_title=ytitle), width="stretch")

    city = city_table(df)
    city_parts = df.groupby("city", observed=True).agg(
        variable=("margin_before_store", "sum"), allocated=("store_cost_alloc", "sum")
    )
    idle_city = scoped_nights.loc[scoped_nights.night_orders.eq(0)].groupby("city", observed=True)["store_cost"].sum()
    city["contribution"] = [
        (city_parts.loc[c, "variable"] - city_parts.loc[c, "allocated"] - (idle_city.get(c, 0.0) if include_fixed else 0.0)) / orders
        for c, orders in zip(city.city, city.orders)
    ]
    if len(night):
        night_parts = night.groupby("city", observed=True).agg(
            orders=("order_id", "size"), variable=("margin_before_store", "sum"), allocated=("store_cost_alloc", "sum")
        )
        city["night_margin"] = [
            (night_parts.loc[c, "variable"] - night_parts.loc[c, "allocated"] - (idle_city.get(c, 0.0) if include_fixed else 0.0)) / night_parts.loc[c, "orders"]
            if c in night_parts.index else np.nan for c in city.city
        ]
        night_customers = night.groupby(["city", "customer_id"], observed=True).size().rename("orders").reset_index()
        repeat_city = night_customers.groupby("city", observed=True).agg(
            customers=("customer_id", "nunique"), repeaters=("orders", lambda x: int((x >= 2).sum()))
        ).reset_index()
        repeat_city["rate"] = repeat_city.repeaters / repeat_city.customers
    else:
        city["night_margin"] = np.nan
        repeat_city = pd.DataFrame(columns=["city", "customers", "repeaters", "rate"])
    city["on_time_pct"] = 100 * city.on_time
    city["net_gmv_m"] = city.net_gmv / 1e6
    day_parts = day.groupby("city", observed=True)["margin_before_store"].mean()
    city["day_margin"] = city.city.map(day_parts)

    section("City performance")
    panel = st.columns(3, gap="medium")
    with panel[0]:
        demand_metric = st.segmented_control("City demand", options=["Orders", "Net GMV"], default="Orders", key="city_demand") or "Orders"
        if demand_metric == "Orders":
            ranked = city.sort_values("orders")
            xval, label, title, axis = ranked.orders, ranked.orders.map(lambda x: f"{x:,.0f}"), "Delivered orders", "Orders"
            color = BLUE
        else:
            ranked = city.sort_values("net_gmv_m")
            xval, label, title, axis = ranked.net_gmv_m, ranked.net_gmv_m.map(lambda x: f"₹{x:.1f}M"), "Net GMV after refunds", "₹ million"
            color = GOLD
        fig = go.Figure(go.Bar(
            x=xval, y=ranked.city, orientation="h", marker_color=color,
            text=label, textposition="outside", hovertemplate="%{y}<br>%{x:,.2f}<extra></extra>",
        ))
        fig.update_layout(title=title, xaxis_title=axis, yaxis_title="", margin=dict(l=8, r=35, t=42, b=10))
        st.plotly_chart(styled(fig, 215), width="stretch")
    with panel[1]:
        service_metric = st.segmented_control("Customer / service", options=["Night repeat", "On-time"], default="Night repeat", key="city_service") or "Night repeat"
        if service_metric == "Night repeat" and len(repeat_city):
            ranked = repeat_city.sort_values("rate")
            fig = go.Figure(go.Bar(
                x=100*ranked.rate, y=ranked.city, orientation="h", marker_color=GOLD,
                text=ranked.rate.map(lambda x: f"{x:.1%}"), textposition="outside",
                hovertemplate="%{y}<br>%{x:.1f}% repeat<extra></extra>",
            ))
            fig.update_layout(title="Night repeat rate", xaxis_title="Customers with 2+ night orders (%)", yaxis_title="", xaxis=dict(range=[0, 100]), margin=dict(l=8, r=35, t=42, b=10))
            st.plotly_chart(styled(fig, 215), width="stretch")
        elif service_metric == "On-time":
            ranked = city.sort_values("on_time_pct")
            fig = go.Figure(go.Bar(
                x=ranked.on_time_pct, y=ranked.city, orientation="h", marker_color=BLUE,
                text=ranked.on_time_pct.map(lambda x: f"{x:.1f}%"), textposition="outside",
                hovertemplate="%{y}<br>%{x:.1f}% on-time<extra></extra>",
            ))
            fig.update_layout(title="Orders delivered on time", xaxis_title="On-time delivery (%)", yaxis_title="", xaxis=dict(range=[0, 100]), margin=dict(l=8, r=35, t=42, b=10))
            st.plotly_chart(styled(fig, 215), width="stretch")
        else:
            st.info("Choose a night hour band to see repeat customers.")
    with panel[2]:
        economics_metric = st.segmented_control("Contribution", options=["Night margin", "Day margin"], default="Night margin", key="city_economics") or "Night margin"
        margin_field = "night_margin" if economics_metric == "Night margin" else "day_margin"
        ranked = city.dropna(subset=[margin_field]).sort_values(margin_field)
        if len(ranked):
            fig = go.Figure(go.Bar(
                x=ranked[margin_field], y=ranked.city, orientation="h",
                marker_color=["#C94845" if x < 0 else "#23856D" for x in ranked[margin_field]],
                text=ranked[margin_field].map(lambda x: money(x, 0)), textposition="outside",
                hovertemplate=f"%{{y}}<br>₹%{{x:,.2f}} per {economics_metric.split()[0].lower()} order<extra></extra>",
            ))
            if economics_metric == "Night margin":
                fig.add_vline(x=0, line_color=MUTED, line_dash="dash")
            fig.update_layout(title=f"{economics_metric} per order", xaxis_title="₹ contribution per order", yaxis_title="", margin=dict(l=8, r=35, t=42, b=10))
            st.plotly_chart(styled(fig, 215), width="stretch")
        else:
            st.info(f"Choose a {economics_metric.split()[0].lower()} hour band to see contribution.")

    worst = city.dropna(subset=["night_margin"]).sort_values("night_margin").head(1)
    if not len(night):
        insight = "Select a night hour band to evaluate late-night economics and repeat behavior."
    else:
        priority = f"Focus on {worst.iloc[0].city} ({money(worst.iloc[0].night_margin,2)} per night order)." if len(worst) else "Review city-level night costs."
        if night_margin < 0:
            insight = f"Night orders create a repeat habit ({pct(repeat)} reorder), but lose {money(abs(night_margin),2)} per order after store costs. Day orders contribute {money(day_margin,2)}. {priority}"
        else:
            insight = f"Night orders contribute {money(night_margin,2)} per order; {pct(repeat)} of night customers reorder. {priority}"
    st.markdown('<div class="insight-card"><h4>Decision at a glance</h4><p>' + insight + '</p></div>', unsafe_allow_html=True)

    st.session_state.setdefault("show_orders", False)
    if st.button("Hide order details" if st.session_state.show_orders else "View order details", key="toggle_orders"):
        st.session_state.show_orders = not st.session_state.show_orders
    if st.session_state.show_orders:
        city_pick = st.selectbox("City", sorted(df.city.unique()), key="explorer_city")
        city_rows = df.loc[df.city.eq(city_pick)]
        store_pick = st.selectbox("Store", sorted(city_rows.store_id.unique()), key="explorer_store")
        detail = city_rows.loc[city_rows.store_id.eq(store_pick)].copy()
        query = st.text_input("Find order or customer ID", key="explorer_query")
        if query.strip():
            detail = detail.loc[detail.order_id.astype(str).str.contains(query.strip(), case=False, regex=False) | detail.customer_id.astype(str).str.contains(query.strip(), case=False, regex=False)]
        detail_cols = ["order_id", "customer_id", "store_id", "city", "order_date", "hour_band", "gmv", "net_rev", "rider_cost", "margin_before_store", "on_time", "refund_gmv", "experiment_group"]
        st.dataframe(detail[detail_cols].head(1000), hide_index=True, width="stretch")
        st.download_button("Download filtered orders", detail[detail_cols].to_csv(index=False), "zippto_filtered_orders.csv", "text/csv", width="stretch")
    st.markdown("---")
    st.markdown('<div class="small-note">Source: supplied Zippto v1.1 CSVs · cleaned delivered orders · timestamps converted to IST before launch and hour-band classification.</div>',unsafe_allow_html=True)
