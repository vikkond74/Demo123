"""
Forecast Bias Monitor — Lag-0 Forecast vs Shipped Units
Identifies SKUs breaching a bias threshold (X%) for Y consecutive months.
"""

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ------------------------------------------------------------------ page setup
st.set_page_config(
    page_title="Forecast Bias Monitor",
    page_icon="🍫",
    layout="wide",
)

st.markdown(
    """
    <style>
      .metric-card {background:#faf6f1;border-radius:10px;padding:4px 0;}
      div[data-testid="stMetricValue"] {font-size:1.6rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🍫 Forecast Bias Monitor")
st.caption(
    "Lag-0 Forecast vs Shipped Units · flag SKUs breaching **X% bias** for "
    "**Y consecutive months**"
)

REQUIRED_COLS = [
    "Month", "SKU", "SKU_Description", "Brand", "Cluster", "Sub_Cluster",
    "Country", "Customer_Group", "Forecast_Lag0", "Shipped_Units",
]

# ------------------------------------------------------------------ data load
@st.cache_data(show_spinner=False)
def load_csv(file) -> pd.DataFrame:
    df = pd.read_csv(file)
    df.columns = [c.strip() for c in df.columns]
    return df


@st.cache_data(show_spinner=False)
def load_sample() -> pd.DataFrame:
    return pd.read_csv("sample_data.csv")


with st.sidebar:
    st.header("1 · Data")
    uploaded = st.file_uploader(
        "Upload CSV (Lag-0 forecast & shipments)",
        type=["csv"],
        help="Expected columns: " + ", ".join(REQUIRED_COLS),
    )
    use_sample = st.toggle("Use sample dataset", value=uploaded is None)

if uploaded is not None and not use_sample:
    df = load_csv(uploaded)
else:
    try:
        df = load_sample()
    except FileNotFoundError:
        st.error("sample_data.csv not found. Run `python generate_data.py` first or upload a file.")
        st.stop()

missing = [c for c in REQUIRED_COLS if c not in df.columns]
if missing:
    st.error(f"Missing required columns: {', '.join(missing)}")
    st.info("Expected columns: " + ", ".join(REQUIRED_COLS))
    st.stop()

df = df.copy()
df["Month"] = df["Month"].astype(str)
df["Forecast_Lag0"] = pd.to_numeric(df["Forecast_Lag0"], errors="coerce")
df["Shipped_Units"] = pd.to_numeric(df["Shipped_Units"], errors="coerce")
df = df.dropna(subset=["Forecast_Lag0", "Shipped_Units"])
months_sorted = sorted(df["Month"].unique())

# ------------------------------------------------------------------ sidebar controls
with st.sidebar:
    st.header("2 · Bias rule")
    bias_basis = st.radio(
        "Bias formula (denominator)",
        ["Shipped Units (Actuals)", "Forecast"],
        help="Bias% = (Forecast − Shipped) ÷ denominator × 100",
    )
    direction = st.radio(
        "Flag direction",
        ["Absolute |bias| > X%", "Over-forecast only (bias > +X%)", "Under-forecast only (bias < −X%)"],
    )
    x_threshold = st.slider("X — bias threshold (%)", 1, 100, 20, step=1)
    y_consec = st.slider(
        "Y — consecutive months", 1, len(months_sorted), min(3, len(months_sorted)), step=1
    )
    st.header("3 · Aggregation level")
    agg_level = st.selectbox(
        "Evaluate bias at",
        ["SKU (total)", "SKU × Cluster", "SKU × Sub-Cluster", "SKU × Country", "SKU × Customer Group"],
        help="Bias is computed after summing volumes to this level, then the X/Y rule is applied per series.",
    )
    st.header("4 · Filters")
    f_cluster = st.multiselect("Cluster", sorted(df["Cluster"].unique()))
    sub_pool = df[df["Cluster"].isin(f_cluster)] if f_cluster else df
    f_sub = st.multiselect("Sub-Cluster", sorted(sub_pool["Sub_Cluster"].unique()))
    ctry_pool = sub_pool[sub_pool["Sub_Cluster"].isin(f_sub)] if f_sub else sub_pool
    f_country = st.multiselect("Country", sorted(ctry_pool["Country"].unique()))
    f_brand = st.multiselect("Brand", sorted(df["Brand"].unique()))
    f_group = st.multiselect("Customer Group", sorted(df["Customer_Group"].unique()))

# apply filters
mask = pd.Series(True, index=df.index)
if f_cluster:
    mask &= df["Cluster"].isin(f_cluster)
if f_sub:
    mask &= df["Sub_Cluster"].isin(f_sub)
if f_country:
    mask &= df["Country"].isin(f_country)
if f_brand:
    mask &= df["Brand"].isin(f_brand)
if f_group:
    mask &= df["Customer_Group"].isin(f_group)
fdf = df[mask]

if fdf.empty:
    st.warning("No data after filters — relax your selections.")
    st.stop()

# ------------------------------------------------------------------ bias engine
GROUP_MAP = {
    "SKU (total)": ["SKU", "SKU_Description", "Brand"],
    "SKU × Cluster": ["SKU", "SKU_Description", "Brand", "Cluster"],
    "SKU × Sub-Cluster": ["SKU", "SKU_Description", "Brand", "Cluster", "Sub_Cluster"],
    "SKU × Country": ["SKU", "SKU_Description", "Brand", "Cluster", "Sub_Cluster", "Country"],
    "SKU × Customer Group": ["SKU", "SKU_Description", "Brand", "Customer_Group"],
}
gcols = GROUP_MAP[agg_level]

agg = (
    fdf.groupby(gcols + ["Month"], as_index=False)[["Forecast_Lag0", "Shipped_Units"]]
    .sum()
)
denom = agg["Shipped_Units"] if bias_basis.startswith("Shipped") else agg["Forecast_Lag0"]
agg["Bias_%"] = np.where(
    denom == 0, np.nan,
    (agg["Forecast_Lag0"] - agg["Shipped_Units"]) / denom * 100,
)

if direction.startswith("Absolute"):
    agg["Breach"] = agg["Bias_%"].abs() > x_threshold
elif direction.startswith("Over"):
    agg["Breach"] = agg["Bias_%"] > x_threshold
else:
    agg["Breach"] = agg["Bias_%"] < -x_threshold
agg["Breach"] = agg["Breach"].fillna(False)


def max_consecutive(series_by_month: pd.Series) -> tuple[int, int]:
    """Return (max run of breaches anywhere, current run ending at latest month)."""
    vals = series_by_month.tolist()
    max_run = run = 0
    for v in vals:
        run = run + 1 if v else 0
        max_run = max(max_run, run)
    cur = 0
    for v in reversed(vals):
        if v:
            cur += 1
        else:
            break
    return max_run, cur


results = []
for keys, g in agg.groupby(gcols):
    g = g.set_index("Month").reindex(months_sorted)
    breaches = g["Breach"].fillna(False)
    max_run, cur_run = max_consecutive(breaches)
    rec = dict(zip(gcols, keys if isinstance(keys, tuple) else (keys,)))
    rec.update(
        {
            "Max_Consecutive_Breaches": max_run,
            "Current_Streak": cur_run,
            "Months_Breached": int(breaches.sum()),
            "Avg_Bias_%": g["Bias_%"].mean(),
            "Latest_Bias_%": g["Bias_%"].iloc[-1],
            "Total_Forecast": g["Forecast_Lag0"].sum(),
            "Total_Shipped": g["Shipped_Units"].sum(),
            "Flagged": max_run >= y_consec,
        }
    )
    results.append(rec)

res = pd.DataFrame(results)
flagged = res[res["Flagged"]].sort_values(
    ["Current_Streak", "Max_Consecutive_Breaches", "Avg_Bias_%"],
    ascending=[False, False, False],
)

# ------------------------------------------------------------------ KPIs
total_series = len(res)
n_flagged = len(flagged)
overall_denom = fdf["Shipped_Units"].sum() if bias_basis.startswith("Shipped") else fdf["Forecast_Lag0"].sum()
overall_bias = (fdf["Forecast_Lag0"].sum() - fdf["Shipped_Units"].sum()) / overall_denom * 100

c1, c2, c3, c4 = st.columns(4)
c1.metric("Series evaluated", f"{total_series:,}", help=f"At level: {agg_level}")
c2.metric(
    f"Flagged (≥{y_consec} consec. months > {x_threshold}%)",
    f"{n_flagged:,}",
    f"{n_flagged / total_series * 100:.0f}% of series" if total_series else None,
    delta_color="inverse",
)
c3.metric("Portfolio bias (period)", f"{overall_bias:+.1f}%")
c4.metric("Flagged SKUs (unique)", f"{flagged['SKU'].nunique():,}" if n_flagged else "0")

st.divider()

# ------------------------------------------------------------------ tabs
tab1, tab2, tab3, tab4 = st.tabs(
    ["🚩 Flagged SKUs", "🔍 SKU drill-down", "🌍 Regional heatmap", "📄 Data preview"]
)

with tab1:
    if flagged.empty:
        st.success(
            f"No series breach {x_threshold}% bias for {y_consec}+ consecutive months "
            "with the current filters. 🎉"
        )
    else:
        show = flagged.drop(columns=["Flagged"]).copy()
        for col in ["Avg_Bias_%", "Latest_Bias_%"]:
            show[col] = show[col].round(1)
        st.dataframe(
            show,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Avg_Bias_%": st.column_config.NumberColumn(format="%.1f%%"),
                "Latest_Bias_%": st.column_config.NumberColumn(format="%.1f%%"),
                "Total_Forecast": st.column_config.NumberColumn(format="%d"),
                "Total_Shipped": st.column_config.NumberColumn(format="%d"),
            },
        )
        st.download_button(
            "⬇️ Download flagged list (CSV)",
            show.to_csv(index=False).encode(),
            file_name=f"flagged_bias_gt{x_threshold}pct_{y_consec}consec.csv",
            mime="text/csv",
        )

        # top offenders chart
        top = flagged.head(15).copy()
        label_cols = [c for c in gcols if c not in ("SKU_Description", "Brand")]
        top["Label"] = top[label_cols].astype(str).agg(" · ".join, axis=1)
        fig = px.bar(
            top.sort_values("Avg_Bias_%"),
            x="Avg_Bias_%", y="Label", orientation="h",
            color="Current_Streak", color_continuous_scale="OrRd",
            title="Top flagged series by average bias",
            labels={"Avg_Bias_%": "Avg bias %", "Label": "", "Current_Streak": "Current streak"},
        )
        fig.update_layout(height=max(350, 30 * len(top)), margin=dict(l=10, r=10, t=50, b=10))
        st.plotly_chart(fig, use_container_width=True)

with tab2:
    sku_pick = st.selectbox(
        "Select SKU",
        sorted(res["SKU"].unique()),
        format_func=lambda s: f"{s} — {res.loc[res['SKU'] == s, 'SKU_Description'].iloc[0]}",
    )
    sku_rows = agg[agg["SKU"] == sku_pick]
    trend = (
        sku_rows.groupby("Month", as_index=False)[["Forecast_Lag0", "Shipped_Units"]]
        .sum()
        .set_index("Month")
        .reindex(months_sorted)
        .reset_index()
    )
    d2 = trend["Shipped_Units"] if bias_basis.startswith("Shipped") else trend["Forecast_Lag0"]
    trend["Bias_%"] = (trend["Forecast_Lag0"] - trend["Shipped_Units"]) / d2 * 100

    fig = go.Figure()
    fig.add_bar(x=trend["Month"], y=trend["Forecast_Lag0"], name="Forecast (Lag 0)", marker_color="#c08a52")
    fig.add_bar(x=trend["Month"], y=trend["Shipped_Units"], name="Shipped Units", marker_color="#5a3825")
    fig.update_layout(barmode="group", title=f"{sku_pick}: Forecast vs Shipped", height=380,
                      margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig, use_container_width=True)

    fig2 = go.Figure()
    fig2.add_scatter(x=trend["Month"], y=trend["Bias_%"], mode="lines+markers",
                     name="Bias %", line=dict(color="#8b1e3f", width=3))
    fig2.add_hline(y=x_threshold, line_dash="dash", line_color="grey",
                   annotation_text=f"+{x_threshold}%")
    fig2.add_hline(y=-x_threshold, line_dash="dash", line_color="grey",
                   annotation_text=f"−{x_threshold}%")
    fig2.add_hline(y=0, line_color="black", line_width=1)
    fig2.update_layout(title="Monthly bias % vs threshold", height=320,
                       margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig2, use_container_width=True)

with tab3:
    dim = st.radio("Rows", ["Cluster", "Sub_Cluster", "Country", "Brand", "Customer_Group"],
                   horizontal=True)
    hm = fdf.groupby([dim, "Month"], as_index=False)[["Forecast_Lag0", "Shipped_Units"]].sum()
    d3 = hm["Shipped_Units"] if bias_basis.startswith("Shipped") else hm["Forecast_Lag0"]
    hm["Bias_%"] = (hm["Forecast_Lag0"] - hm["Shipped_Units"]) / d3 * 100
    pivot = hm.pivot(index=dim, columns="Month", values="Bias_%").reindex(columns=months_sorted)
    fig = px.imshow(
        pivot, text_auto=".0f", aspect="auto",
        color_continuous_scale="RdBu_r", zmin=-40, zmax=40,
        title=f"Bias % heatmap by {dim.replace('_', ' ')}",
        labels=dict(color="Bias %"),
    )
    fig.update_layout(height=max(320, 32 * len(pivot)), margin=dict(l=10, r=10, t=50, b=10))
    st.plotly_chart(fig, use_container_width=True)

with tab4:
    st.write(f"**{len(fdf):,} rows** after filters · months: {months_sorted[0]} → {months_sorted[-1]}")
    st.dataframe(fdf.head(500), use_container_width=True, hide_index=True)
    st.download_button(
        "⬇️ Download filtered data (CSV)",
        fdf.to_csv(index=False).encode(),
        file_name="filtered_bias_data.csv",
        mime="text/csv",
    )

st.divider()
st.caption(
    "Bias% = (Forecast − Shipped) ÷ "
    + ("Shipped" if bias_basis.startswith("Shipped") else "Forecast")
    + " × 100 · Positive = over-forecast · A series is flagged when it breaches "
    f"{x_threshold}% for {y_consec}+ consecutive months."
)
