"""IEEE standards the screener relates to, and the live validation against an IEEE test feeder."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from core.electrical.benchmark_feeders import IEEE_EUROPEAN_LV_SCENARIOS, compare_with_ieee_european_lv
from core.standards import STATUS_ORDER, standards_table

STATUS_ICON = {"Validated": "✅", "Applied": "🟢", "Aligned": "🔵", "Reference": "📘", "Planned": "🗓️",
               "Out of scope": "⚪"}
SCENARIO_LABEL = {"on_peak_566": "On-peak (09:26)", "off_peak_1": "Off-peak (00:01)",
                  "off_peak_1440": "Off-peak (24:00)"}

st.title("📐 IEEE standards & validation")
st.markdown(
    "Which standards and benchmark networks the screener follows, and how far it has been **checked** "
    "against them. Status: " + " · ".join(f"{STATUS_ICON[s]} {s}" for s in STATUS_ORDER) + "."
)

def _cell(text: str) -> str:  # keep markdown tables intact
    return str(text).replace("|", "\\|").replace("\n", " ")


rows = ["| Status | Standard / benchmark | Topic | How the screener uses it | In the code |",
        "|---|---|---|---|---|"]
for r in standards_table().itertuples(index=False):
    where = f"`{r.where}`" if r.where not in ("—", "") else "—"
    rows.append(f"| {STATUS_ICON.get(r.status, '')} {r.status} | **{_cell(r.id)}** | {_cell(r.topic)} | "
                f"{_cell(r.use)} | {where} |")
st.markdown("\n".join(rows))
st.caption("Titles are abbreviated — check the current edition on IEEE Xplore before citing.")

st.divider()
st.markdown("### ✅ Validation on the IEEE European LV Test Feeder")
st.markdown(
    "A published IEEE benchmark: a 0.416 kV village network with **906 buses, 905 line segments, an 800 kVA "
    "transformer and 55 single-phase homes**. The check answers two questions:\n\n"
    "1. **Does the screener build networks correctly?** The feeder is fed through the screener's own input "
    "format and rebuilt by its code, then compared bus by bus with the same IEEE network solved directly.\n"
    "2. **How much does the balanced simplification cost?** The screener spreads each load evenly over "
    "three phases. The real homes are single-phase, so the feeder is also solved phase by phase."
)


@st.cache_data(show_spinner="Running the IEEE feeder in both models (~15 s)…")
def _validation() -> pd.DataFrame:
    rows = []
    for s in IEEE_EUROPEAN_LV_SCENARIOS:
        c = compare_with_ieee_european_lv(s)
        rows.append({
            "Scenario": SCENARIO_LABEL.get(s, s), "Load [kW]": round(c.total_load_kw, 1),
            "Largest voltage difference [pu]": c.max_abs_dv_pu,
            "Losses screener [kW]": round(c.losses_screener_kw, 4), "Losses reference [kW]": round(c.losses_reference_kw, 4),
            "Drop balanced [%]": round(100 * c.balanced_max_drop_pu, 2),
            "Drop worst phase [%]": round(100 * c.unbalanced_max_drop_pu, 2),
            "Ratio": round(c.unbalance_drop_ratio, 2),
        })
    return pd.DataFrame(rows)


if st.button("▶ Run the IEEE validation", type="primary") or st.session_state.get("ieee_ran"):
    st.session_state["ieee_ran"] = True
    df = _validation()
    worst_dv = float(df["Largest voltage difference [pu]"].max())
    peak = df.iloc[0]

    a, b = st.columns(2)
    with a.container(border=True):
        st.markdown("**1 · Network model**")
        st.metric("Largest voltage difference on any bus", f"{worst_dv:.1e} pu")
        st.caption("The screener reproduces the benchmark essentially exactly (the test fails above 1e-4 pu; "
                   "a 10 % line-length mistake would give 2e-3 pu).")
    with b.container(border=True):
        st.markdown("**2 · Balanced simplification**")
        st.metric("Real worst-phase drop vs balanced, at peak", f"{peak['Ratio']:.1f}×")
        st.caption(f"{peak['Drop worst phase [%]']:.1f} % real worst phase vs {peak['Drop balanced [%]']:.1f} % balanced. ""Single-phase homes load one phase more than the balanced model assumes, so it is "
                   "optimistic. Treat results close to the voltage limit with this margin in mind.")

    # Plain field names: Vega-Lite reads "[...]" and "." in a field name as accessors.
    long = df.melt(id_vars="Scenario", value_vars=["Drop balanced [%]", "Drop worst phase [%]"],
                   var_name="model", value_name="drop_pct").rename(columns={"Scenario": "scenario"})
    long["model"] = long["model"].map({"Drop balanced [%]": "Balanced (screener)",
                                       "Drop worst phase [%]": "Worst phase (real, unbalanced)"})
    chart = (alt.Chart(long).mark_bar()
             .encode(x=alt.X("scenario:N", title=None, sort=list(df["Scenario"]), axis=alt.Axis(labelAngle=0)),
                     xOffset="model:N",
                     y=alt.Y("drop_pct:Q", title="Largest voltage drop from the transformer [%]"),
                     color=alt.Color("model:N", title=None, legend=alt.Legend(orient="top", labelLimit=300)),
                     tooltip=[alt.Tooltip("scenario:N", title="Scenario"), alt.Tooltip("model:N", title="Model"),
                              alt.Tooltip("drop_pct:Q", title="Drop [%]", format=".2f")])
             .properties(height=300))
    st.altair_chart(chart, width="stretch")
    st.dataframe(df, width="stretch", hide_index=True,
                 column_config={"Largest voltage difference [pu]": st.column_config.NumberColumn(format="%.1e")})
    st.caption("Reference for the unbalanced case: pandapower's three-phase power flow on the official IEEE data "
               "(the official OpenDSS result files are not bundled). Reproduce with "
               "`python scripts/validate_ieee_european_lv.py`.")
else:
    st.caption("Takes about 15 seconds.")

st.divider()
with st.expander("📄 Related reading: topology and cascading failures (Dey et al., IEEE Trans. Smart Grid, 2016)"):
    st.markdown(
        "The paper links graph metrics of **meshed transmission grids** (IEEE 30/57/118-bus) — average degree, "
        "path length, clustering, algebraic connectivity — to how fast line overloads **cascade**. The screener "
        "builds **radial trees** (clustering 0, connectivity ≈ 0): a fault cannot cascade through parallel paths, "
        "it simply disconnects everything downstream (15–17 % of customers on average for one random line "
        "outage in the example villages, up to 75–83 %). For radial networks the relevant measure is therefore "
        "**reliability** — IEEE Std 1366, listed above as the planned extension."
    )
