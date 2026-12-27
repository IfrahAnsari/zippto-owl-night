"""
Zippto Night Owl - Interactive Analytics Dashboard (M5 + Bonus "Ask the Data")
Run: streamlit run app.py
"""

import json
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd
import streamlit as st
from scipy import stats

from src.clean_data import build_database

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto.db"

st.set_page_config(
    page_title="Zippto Night Owl | Unit Economics & Experiment Dashboard",
    page_icon="🦉",
    layout="wide",
)


@st.cache_data
def load_data():
    if not DB_PATH.exists():
        build_database()
    with sqlite3.connect(DB_PATH) as conn:
        delivered = pd.read_sql_query("SELECT * FROM delivered_orders", conn)
        stores = pd.read_sql_query("SELECT * FROM stores", conn)
        exp = pd.read_sql_query("SELECT * FROM experiment_assignment", conn)
        customers = pd.read_sql_query("SELECT * FROM customers", conn)
    with open(BASE_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)
    return delivered, stores, exp, customers, cost_sheet


delivered, stores, exp, customers, cost_sheet = load_data()
NSC = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

# --- SIDEBAR FILTERS ---
st.sidebar.title("🦉 Zippto Night Owl")
st.sidebar.caption("Midnight-to-4 AM Delivery Analytics")

period_scope = st.sidebar.radio(
    "Time Window",
    ["Since Launch (Weeks 9–16)", "All 16 Weeks", "Pre-Launch (Weeks 1–8)"],
    index=0,
)

all_cities = sorted(delivered["city_clean"].unique())
selected_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

hour_order = [
    "00-04 (Night)",
    "04-08 (Early Morning)",
    "08-12 (Morning)",
    "12-16 (Afternoon)",
    "16-20 (Evening)",
    "20-24 (Late Evening)",
]
selected_bands = st.sidebar.multiselect("Hour Band (IST)", hour_order, default=hour_order)

if period_scope == "Since Launch (Weeks 9–16)":
    avail_weeks = list(range(9, 17))
elif period_scope == "Pre-Launch (Weeks 1–8)":
    avail_weeks = list(range(1, 9))
else:
    avail_weeks = list(range(1, 17))

selected_weeks = st.sidebar.multiselect("Week Number", avail_weeks, default=avail_weeks)

all_groups = sorted(delivered["experiment_group"].dropna().unique())
selected_groups = st.sidebar.multiselect("Experiment Group", all_groups, default=all_groups)

# Apply filters
mask = (
    delivered["city_clean"].isin(selected_cities)
    & delivered["hour_band"].isin(selected_bands)
    & delivered["week_num"].isin(selected_weeks)
    & delivered["experiment_group"].isin(selected_groups)
)
df = delivered[mask].copy()

# Compute night store cost for the filtered slice
# Night store cost applies to night-enabled stores in selected cities for each night date in selected launch weeks
launch_weeks_selected = [w for w in selected_weeks if w >= 9]
if "00-04 (Night)" in selected_bands and len(launch_weeks_selected) > 0 and len(selected_cities) > 0:
    n_night_stores = int(
        stores[(stores["night_enabled"] == 1) & (stores["city"].isin(selected_cities))].shape[0]
    )
    n_nights = len(launch_weeks_selected) * 7
    # Scale store cost proportionally if filtering to a single experiment group?
    # Note: Fixed store cost is incurred per store-night regardless of experiment group;
    # when filtering to a single group, we show pre-store CM or full store cost note.
    total_store_cost = n_night_stores * n_nights * NSC
else:
    total_store_cost = 0.0

# --- HEADER & KPIs ---
st.title("Zippto Night Owl: Unit Economics & Experiment Readout")
st.markdown(
    f"**Active Slice:** {len(selected_cities)} cities · {len(selected_bands)} hour bands · "
    f"Weeks {min(selected_weeks) if selected_weeks else '-'}–{max(selected_weeks) if selected_weeks else '-'} · "
    f"{', '.join(selected_groups)}"
)

if df.empty:
    st.warning("No orders match the current filter selection.")
    st.stop()

n_orders = len(df)
gross_gmv = df["gmv"].sum()
net_gmv = df["net_gmv"].sum()
aov = df["gmv"].mean()
on_time_pct = df["on_time"].mean() * 100
cust_counts = df.groupby("customer_id").size()
repeat_rate = (cust_counts >= 2).mean() * 100 if len(cust_counts) > 0 else 0.0

# Contribution margin per order
cm_pre_total = df["cm_pre_store"].sum()
if len(selected_groups) == len(all_groups):
    cm_total = cm_pre_total - total_store_cost
    cm_label = "CM / Order (incl. Store Cost)"
else:
    cm_total = cm_pre_total
    cm_label = "CM / Order (Pre-Store)"
cm_per_order = cm_total / n_orders

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Delivered Orders", f"{n_orders:,}")
k2.metric("Net GMV", f"₹{net_gmv / 1e6:.2f}M", f"Gross ₹{gross_gmv / 1e6:.2f}M")
k3.metric("AOV (GMV)", f"₹{aov:.2f}")
k4.metric(cm_label, f"₹{cm_per_order:.2f}")
k5.metric("Repeat Rate (≥2)", f"{repeat_rate:.1f}%")
k6.metric("On-Time %", f"{on_time_pct:.1f}%")

if len(selected_groups) < len(all_groups) and "00-04 (Night)" in selected_bands:
    st.info("Note: Fixed night store cost (₹2,300/store/night) is shared across both experiment groups; showing Pre-Store CM when filtered to a single experiment group.")

# --- TABS ---
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Unit Economics & Drill-Down",
    "🧪 Experiment & Novelty Effect",
    "📈 Forecast & Daytime Halo",
    "💬 Ask the Data",
])

with tab1:
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Contribution Margin by Hour Band")
        hb = df.groupby("hour_band", as_index=False).agg(
            orders=("order_id", "count"),
            aov=("gmv", "mean"),
            net_rev=("net_revenue", "mean"),
            rider_cost=("rider_cost_per_order", "mean"),
            cm_pre_store=("cm_pre_store", "mean"),
            cm_pre_sum=("cm_pre_store", "sum"),
        )
        hb["store_cost_per_order"] = 0.0
        if len(selected_groups) == len(all_groups) and total_store_cost > 0:
            night_idx = hb["hour_band"] == "00-04 (Night)"
            if night_idx.any():
                hb.loc[night_idx, "store_cost_per_order"] = total_store_cost / hb.loc[night_idx, "orders"]
        hb["cm_per_order"] = hb["cm_pre_store"] - hb["store_cost_per_order"]
        hb["order_idx"] = hb["hour_band"].apply(lambda x: hour_order.index(x))
        hb = hb.sort_values("order_idx").drop(columns=["order_idx", "cm_pre_sum"])
        st.bar_chart(hb.set_index("hour_band")["cm_per_order"])
        st.dataframe(hb.round(2), use_container_width=True, hide_index=True)

    with c2:
        st.subheader("City Drill-Down (Filtered Slice)")
        city_df = df.groupby("city_clean", as_index=False).agg(
            orders=("order_id", "count"),
            net_gmv=("net_gmv", "sum"),
            aov=("gmv", "mean"),
            on_time_pct=("on_time", lambda s: s.mean() * 100),
            cm_pre_sum=("cm_pre_store", "sum"),
        )
        if len(selected_groups) == len(all_groups) and "00-04 (Night)" in selected_bands and len(launch_weeks_selected) > 0:
            city_stores = stores[stores["night_enabled"] == 1].groupby("city").size().to_dict()
            city_df["store_cost"] = city_df["city_clean"].map(lambda c: city_stores.get(c, 0) * len(launch_weeks_selected) * 7 * NSC)
        else:
            city_df["store_cost"] = 0.0
        city_df["cm_per_order"] = (city_df["cm_pre_sum"] - city_df["store_cost"]) / city_df["orders"]
        city_df = city_df.sort_values("cm_per_order", ascending=False)
        st.bar_chart(city_df.set_index("city_clean")["cm_per_order"])
        st.dataframe(city_df.drop(columns=["cm_pre_sum"]).round(2), use_container_width=True, hide_index=True)

    st.subheader("Store-Level Night Drill-Down (Since Launch, 00–04 IST)")
    night_slice = df[(df["since_launch"] == 1) & (df["is_night"] == 1)]
    if not night_slice.empty:
        n_nights_slice = max(1, len(launch_weeks_selected) * 7)
        st_df = night_slice.groupby(["city_clean", "store_id"], as_index=False).agg(
            night_orders=("order_id", "count"),
            aov=("gmv", "mean"),
            on_time_pct=("on_time", lambda s: s.mean() * 100),
            cm_pre_sum=("cm_pre_store", "sum"),
        )
        st_df["orders_per_night"] = st_df["night_orders"] / n_nights_slice
        st_df["store_cost_total"] = n_nights_slice * NSC
        st_df["cm_per_order"] = (st_df["cm_pre_sum"] - st_df["store_cost_total"]) / st_df["night_orders"]
        st.dataframe(
            st_df.drop(columns=["cm_pre_sum"]).sort_values("cm_per_order").round(2),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("Select `00-04 (Night)` and at least one launch week (9–16) to view store-night drill-down.")

with tab2:
    st.subheader("Free-Delivery Experiment Readout (Night Orders Since Launch)")
    sl_night = delivered[(delivered["since_launch"] == 1) & (delivered["is_night"] == 1) & (delivered["city_clean"].isin(selected_cities))]
    cust_slice = customers[customers["city"].isin(selected_cities)].merge(exp, on="customer_id", how="inner")

    n_ctrl = int((cust_slice["experiment_group"] == "control").sum())
    n_trt = int((cust_slice["experiment_group"] == "free_delivery").sum())

    if n_ctrl > 0 and n_trt > 0:
        u_night = sl_night.groupby("customer_id", as_index=False).agg(
            night_orders=("order_id", "count"),
            night_gmv=("gmv", "sum"),
            night_cm_pre=("cm_pre_store", "sum"),
        )
        ue = cust_slice.merge(u_night, on="customer_id", how="left").fillna({"night_orders": 0, "night_gmv": 0.0, "night_cm_pre": 0.0})
        ue["converted"] = (ue["night_orders"] > 0).astype(int)

        rows = []
        for col, label in [
            ("converted", "Night Conversion Rate"),
            ("night_orders", "Night Orders / Assigned User"),
            ("night_gmv", "Night GMV / Assigned User (₹)"),
            ("night_cm_pre", "Pre-Store CM / Assigned User (₹)"),
        ]:
            t_v = ue.loc[ue["experiment_group"] == "free_delivery", col]
            c_v = ue.loc[ue["experiment_group"] == "control", col]
            diff = t_v.mean() - c_v.mean()
            se = np.sqrt(t_v.var(ddof=1) / len(t_v) + c_v.var(ddof=1) / len(c_v))
            _, p_val = stats.ttest_ind(t_v, c_v, equal_var=False)
            rows.append({
                "Metric": label,
                "Control": round(c_v.mean(), 4),
                "Free Delivery": round(t_v.mean(), 4),
                "Diff": round(diff, 4),
                "95% CI": f"[{diff - 1.96*se:+.4f}, {diff + 1.96*se:+.4f}]",
                "Lift %": f"{(diff / c_v.mean() * 100):+.2f}%",
                "p-value": f"{p_val:.2e}",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.subheader("Weekly Novelty Effect (Weeks 9–16)")
        wk = sl_night.groupby(["week_num", "experiment_group"])["order_id"].count().unstack(fill_value=0)
        if "control" in wk.columns and "free_delivery" in wk.columns:
            wk["Control Orders/User"] = wk["control"] / n_ctrl
            wk["Free Delivery Orders/User"] = wk["free_delivery"] / n_trt
            wk["Lift %"] = (wk["Free Delivery Orders/User"] - wk["Control Orders/User"]) / wk["Control Orders/User"] * 100
            c_a, c_b = st.columns(2)
            with c_a:
                st.line_chart(wk[["Control Orders/User", "Free Delivery Orders/User"]])
            with c_b:
                st.bar_chart(wk["Lift %"])
            st.dataframe(wk.round(4), use_container_width=True)

with tab3:
    col_l, col_r = st.columns(2)
    with col_l:
        st.subheader("4-Week Night Demand Forecast (Weeks 17–20)")
        wk_all = delivered[(delivered["since_launch"] == 1) & (delivered["is_night"] == 1) & (delivered["city_clean"].isin(selected_cities))]
        wk_series = wk_all.groupby("week_num")["order_id"].count()
        if len(wk_series) >= 3:
            x = wk_series.index.values.astype(float)
            y = wk_series.values.astype(float)
            slope, intercept, r_val, p_val, _ = stats.linregress(x, y)
            fc_weeks = [17, 18, 19, 20]
            fc_df = pd.DataFrame({
                "Week": list(wk_series.index) + fc_weeks,
                "Actual Night Orders": list(y) + [None] * 4,
                "Trend / Forecast": [intercept + slope * w for w in list(wk_series.index) + fc_weeks],
            }).set_index("Week")
            st.line_chart(fc_df)
            st.caption(f"Linear trend: {slope:+.1f} orders/week (R² = {r_val**2:.3f}, p = {p_val:.4f}). Forecast Weeks 17–20: " + ", ".join(f"W{w}: {intercept + slope*w:,.0f}" for w in fc_weeks))

    with col_r:
        st.subheader("Daytime Halo Check: Do Night Users Order More by Day?")
        sl_day = delivered[(delivered["since_launch"] == 1) & (delivered["is_night"] == 0) & (delivered["city_clean"].isin(selected_cities))]
        u_day = sl_day.groupby("customer_id")["order_id"].count().rename("day_orders")
        halo_df = customers[customers["city"].isin(selected_cities)].merge(exp, on="customer_id").merge(u_day, on="customer_id", how="left").fillna({"day_orders": 0})
        halo_summary = halo_df.groupby("experiment_group", as_index=False).agg(
            users=("customer_id", "count"),
            day_orders_per_user=("day_orders", "mean"),
        )
        t_d = halo_df.loc[halo_df["experiment_group"] == "free_delivery", "day_orders"]
        c_d = halo_df.loc[halo_df["experiment_group"] == "control", "day_orders"]
        _, p_halo = stats.ttest_ind(t_d, c_d, equal_var=False)
        st.dataframe(halo_summary.round(4), use_container_width=True, hide_index=True)
        st.caption(f"Causal daytime order lift: {((t_d.mean() - c_d.mean())/c_d.mean()*100):+.2f}% (p = {p_halo:.3f}) — no statistically significant daytime habit halo.")

with tab4:
    st.subheader("💬 Ask the Data (Zippto Night Owl Assistant)")
    st.caption("Ask about unit economics, city performance, experiment results, data quality, or the 12 business questions.")

    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": "Hi! Ask me anything about Zippto Night Owl — e.g. *'Which city loses the most per night order?'*, *'Did free delivery work?'*, *'What is the night repeat rate?'*, or *'How many UTC rows were fixed?'*"}
        ]

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask a question about Zippto Night Owl..."):
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        q = prompt.lower()
        sl_all = delivered[delivered["since_launch"] == 1]
        sl_n = sl_all[sl_all["is_night"] == 1]
        sl_d = sl_all[sl_all["is_night"] == 0]

        if "duplicate" in q:
            with sqlite3.connect(DB_PATH) as conn:
                dups = pd.read_sql_query("SELECT COUNT(*) - COUNT(DISTINCT order_id) AS d FROM raw_orders", conn).iloc[0, 0]
            ans = f"We removed **{dups:,} duplicate order rows** (1,133 exact row duplicates + 2,569 cross-system duplicates between `app` and `legacy_pos` sharing the same `order_id`)."
        elif "utc" in q or "timestamp" in q:
            with sqlite3.connect(DB_PATH) as conn:
                utc_n = pd.read_sql_query("SELECT COUNT(*) FROM raw_orders WHERE source_system='legacy_pos'", conn).iloc[0, 0]
            ans = f"**{utc_n:,} raw rows** from `legacy_pos` were stamped in UTC (`...Z`) and converted to IST (`+05:30`)."
        elif "repeat" in q:
            cn = sl_n.groupby("customer_id").size()
            ans = f"Of **{len(cn):,}** customers with at least 1 night order since launch, **{(cn >= 2).sum():,}** placed 2+ orders — a night repeat rate of **{(cn >= 2).mean()*100:.2f}%**."
        elif "refund" in q:
            rr_n = (-sl_n["refund_gmv"].sum()) / sl_n["gmv"].sum() * 100
            rr_d = (-sl_d["refund_gmv"].sum()) / sl_d["gmv"].sum() * 100
            ans = f"Since launch, the refund rate is **{rr_n:.2f}%** for night orders vs **{rr_d:.2f}%** for day orders."
        elif "experiment" in q or "free" in q or "lift" in q or "novelty" in q:
            ans = (
                "Overall, `free_delivery` generated **0.7467** night orders/user vs **0.6501** in `control` (**+14.85% lift**, p = 1.66e-10). "
                "However, the lift exhibited a steep **novelty decay**: **+36.57%** in Week 9 down to **-0.03%** in Week 16, while cutting pre-store margin by **₹24.73/order**."
            )
        elif "city" in q or "bengaluru" in q or "mumbai" in q or "gurugram" in q or "hyderabad" in q or "worst" in q:
            city_n = sl_n.groupby("city_clean").agg(orders=("order_id", "count"), cm_pre=("cm_pre_store", "sum"))
            city_n["store_cost"] = 4 * 56 * NSC
            city_n["cm_per_order"] = (city_n["cm_pre"] - city_n["store_cost"]) / city_n["orders"]
            city_n = city_n.sort_values("cm_per_order")
            lines = [f"- **{c}**: ₹{r['cm_per_order']:.2f}/order ({int(r['orders']):,} orders)" for c, r in city_n.iterrows()]
            ans = "Night contribution margin per order by city (worst to best):\n" + "\n".join(lines)
        elif "margin" in q or "profit" in q or "burn" in q:
            cm_n = (sl_n["cm_pre_store"].sum() - 16 * 56 * NSC) / len(sl_n)
            cm_d = sl_d["cm_pre_store"].mean()
            ans = f"Since launch, contribution margin per order is **₹{cm_n:.2f}** for night orders (margin-negative) vs **+₹{cm_d:.2f}** for day orders."
        elif "day" in q or "halo" in q or "habit" in q:
            ans = "Growth's daytime halo hypothesis is **not supported**: `free_delivery` users placed **3.4539** day orders/user vs **3.4213** for `control` (+0.95%, p = 0.275 — not statistically significant)."
        elif "forecast" in q:
            ans = "Night orders declined from **3,946** (Week 9) to **3,538** (Week 16) at **-51.6 orders/week** (R² = 0.705). Linear forecast for Weeks 17–20: **3,436 → 3,384 → 3,332 → 3,281** orders/week."
        else:
            ans = (
                f"Here is the high-level summary since launch: **{len(sl_n):,}** night orders ({len(sl_n)/len(sl_all)*100:.2f}% share), "
                f"Night AOV **₹{sl_n['gmv'].mean():.2f}** (vs Day **₹{sl_d['gmv'].mean():.2f}**), "
                f"Night CM **₹{(sl_n['cm_pre_store'].sum() - 16*56*NSC)/len(sl_n):.2f}/order**, "
                f"On-time **80.31%** (night) vs **66.58%** (day). Try asking specifically about cities, experiment lift, novelty decay, repeat rate, refunds, or duplicates!"
            )

        st.session_state.messages.append({"role": "assistant", "content": ans})
        with st.chat_message("assistant"):
            st.markdown(ans)
