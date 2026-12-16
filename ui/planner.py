"""Plan a village: pick a project, set the key assumptions, run, and read the recommendation."""
from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from core.io import example_data, load_inputs
from core.io.input_schemas import ENGINEERING_PARAMETER_DEFAULTS, normalize_engineering_parameters
from core.viz.charts import (
    annual_cost_breakdown_chart,
    annual_cost_share_chart,
    case_headroom_html,
    parallel_coordinates_chart,
    shs_decision_chart,
)
from core.viz.maps import LEGEND, case_map, input_map, peak_demand_map
from core.viz.narrative import (
    GLOSSARY,
    OPTIONS,
    fmt_money,
    option_card,
    option_label,
    option_status,
    recommendation_summary,
)
from core.viz.tables import (
    annual_cost_components,
    cost_parameters_table,
    customer_type_summary,
    shs_screening_table,
)
from core.workflow.exports import build_exports
from core.workflow.mvp_runner import run_simplified_mvp

CANDIDATES = list(OPTIONS)
MAP_HEIGHT = 500


def _clamp(value: float, lo: float, hi: float) -> float:
    """Keep a project's default inside a widget's range (sliders reject out-of-range values)."""
    return min(max(float(value), lo), hi)


# ==========================================================================================
# Data loading
# ==========================================================================================

@st.cache_data(show_spinner="Loading project…")
def _load_example(key: str) -> Dict[str, Any]:
    return example_data.load_example_inputs(key)


def _load_uploaded(files: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "customers": load_inputs.load_customers(files["customers"]),
        "source": load_inputs.load_source(files["source"]),
        "lv_conductors": load_inputs.load_lv_conductors(files["lv_conductors"]),
        "mv_conductors": load_inputs.load_mv_conductors(files["mv_conductors"]),
        "transformers": load_inputs.load_transformers(files["transformers"]),
        "standalone_packages": load_inputs.load_standalone_packages(files["standalone_packages"]),
        "cost_parameters": load_inputs.load_cost_parameters(files["cost_parameters"]),
        "roads": load_inputs.load_roads(files["roads"]) if files.get("roads") else None,
        "engineering": (load_inputs.load_engineering_parameters(files["engineering_parameters"])
                        if files.get("engineering_parameters") else normalize_engineering_parameters(None)),
        "readme": None, "dataset_key": "uploaded", "dataset_label": "Uploaded project",
    }


# ==========================================================================================
# Sidebar: 1 project · 2 assumptions · 3 run
# ==========================================================================================

with st.sidebar:
    st.header("1 · Project")
    mode = st.radio("Data source", ["Example project", "My own files"], horizontal=True,
                    label_visibility="collapsed")
    inputs: Optional[Dict[str, Any]] = None
    if mode == "Example project":
        datasets = example_data.discover_example_datasets()
        keys = list(datasets)
        if keys:
            default = keys.index(example_data.FEATURED_DATASET) if example_data.FEATURED_DATASET in keys else 0
            chosen = st.selectbox("Example project", keys, index=default,
                                  format_func=lambda k: datasets[k]["label"])
            inputs = _load_example(chosen)
        else:
            st.warning("No example projects found in `examples/`.")
    else:
        with st.expander("Upload input files", expanded=True):
            up = {
                "customers": st.file_uploader("customers.csv", type=["csv"]),
                "source": st.file_uploader("source.csv", type=["csv"]),
                "lv_conductors": st.file_uploader("lv_conductors.csv", type=["csv"]),
                "mv_conductors": st.file_uploader("mv_conductors.csv", type=["csv"]),
                "transformers": st.file_uploader("transformers.csv", type=["csv"]),
                "standalone_packages": st.file_uploader("standalone_packages.csv", type=["csv"]),
                "cost_parameters": st.file_uploader("cost_parameters.csv / .yaml", type=["csv", "yaml", "yml"]),
                "engineering_parameters": st.file_uploader("engineering_parameters.csv (optional)", type=["csv", "yaml", "yml"]),
                "roads": st.file_uploader("roads.geojson / .gpkg (optional)", type=["geojson", "json", "gpkg"]),
            }
            st.caption("Use any folder in `examples/` as a template for the columns.")
        required = ("customers", "source", "lv_conductors", "mv_conductors", "transformers",
                    "standalone_packages", "cost_parameters")
        if all(up[k] is not None for k in required):
            try:
                inputs = _load_uploaded(up)
            except Exception as exc:  # shown to the user, never swallowed
                st.error(f"Could not read the files: {exc}")

    dkey = (inputs or {}).get("dataset_key", "none")
    cp = (inputs or {}).get("cost_parameters", {})
    eng0 = (inputs or {}).get("engineering") or dict(ENGINEERING_PARAMETER_DEFAULTS)

    def _k(name: str) -> str:  # widget key per project, so each project starts from its own values
        return f"{dkey}:{name}"

    st.header("2 · Key assumptions")
    generation_lcoe_per_kwh = st.number_input(
        "Generation cost [€/kWh]", 0.0, 2.0, float(cp.get("generation_lcoe_per_kwh", 0.25)), 0.01,
        format="%.2f", key=_k("lcoe"),
        help="Cost of producing one kWh in the mini-grid plant. Usually the biggest cost item, and what "
             "solar home systems compete against.")
    discount_rate = st.number_input(
        "Discount rate", 0.0, 0.30, float(cp.get("discount_rate", 0.08)), 0.01, format="%.2f", key=_k("r"),
        help="Cost of capital, used to spread each investment over its lifetime.")
    coincidence_factor = st.slider(
        "Coincidence factor", 0.1, 1.0, _clamp(cp.get("coincidence_factor", 0.6), 0.1, 1.0), 0.05, key=_k("cf"),
        help="Share of all customers' peaks that happen at the same time. The network is sized for "
             "(sum of peaks) × this factor.")
    voltage_min_pu = st.slider(
        "Minimum voltage [pu]", 0.80, 0.98, _clamp(cp.get("voltage_min_pu", 0.90), 0.80, 0.98), 0.01, key=_k("vmin"),
        help="Lowest acceptable voltage at any customer (0.90 = 10 % below nominal).")

    with st.expander("Advanced settings"):
        st.markdown("**Network layout**")
        road_pole_spacing_m = st.number_input("Pole spacing along roads [m]", 10.0, 150.0,
                                              float(eng0["road_pole_spacing_m"]), 5.0, key=_k("spacing"))
        max_pole_span_m = st.number_input("Max span between poles [m]", 10.0, 200.0,
                                          float(eng0["max_pole_span_m"]), 5.0, key=_k("span"))
        max_user_connection_radius_m = st.number_input("Max customer-to-pole distance [m]", 5.0, 200.0,
                                                       float(eng0["max_user_connection_radius_m"]), 5.0, key=_k("drop"))
        max_users_per_pole = st.number_input("Max customers per pole", 1, 60, int(eng0["max_users_per_pole"]), 1,
                                             key=_k("upp"))
        st.markdown("**Limits**")
        voltage_max_pu = st.number_input("Maximum voltage [pu]", 1.0, 1.15, float(cp.get("voltage_max_pu", 1.05)),
                                         0.01, format="%.2f", key=_k("vmax"))
        max_line_loading_percent = st.number_input("Max line loading [%]", 20.0, 150.0,
                                                   float(cp.get("max_line_loading_percent", 100.0)), 5.0, key=_k("ll"))
        max_transformer_loading_percent = st.number_input("Max transformer loading [%]", 20.0, 150.0,
                                                          float(cp.get("max_transformer_loading_percent", 100.0)),
                                                          5.0, key=_k("tl"))
        st.markdown("**Economics**")
        grid_asset_lifetime_years = st.number_input("Grid asset lifetime [years]", 1, 60,
                                                    int(cp.get("grid_asset_lifetime_years", 25)), key=_k("life"))
        st.markdown("**MV/LV zones (options C, D)**")
        crit_opts = ["voltage_cap", "distance_cap", "capacity"]
        crit0 = str(cp.get("clustering_criterion", "voltage_cap"))
        clustering_criterion = st.selectbox(
            "How to choose the number of transformers", crit_opts,
            index=crit_opts.index(crit0) if crit0 in crit_opts else 0, key=_k("crit"),
            format_func={"voltage_cap": "Fewest that keep voltage in limits (recommended)",
                         "distance_cap": "Zones no wider than a diameter",
                         "capacity": "Greedy packing (legacy)"}.get)
        max_cluster_diameter_m = st.number_input("Zone diameter [m] (diameter rule)", 100.0, 3000.0,
                                                 float(cp.get("max_cluster_diameter_m", 500.0)), 50.0, key=_k("diam"))
        max_transformers = st.number_input("Max transformers", 1, 50, int(cp.get("max_transformers", 12)), 1,
                                           key=_k("maxtx"))
        source_vm_pu = st.number_input("Plant sending voltage [pu]", 0.95, 1.10, float(cp.get("source_vm_pu", 1.0)),
                                       0.01, format="%.2f", key=_k("vsrc"))

    eng = {
        "max_user_connection_radius_m": max_user_connection_radius_m, "max_users_per_pole": int(max_users_per_pole),
        "max_pole_span_m": max_pole_span_m, "road_pole_spacing_m": road_pole_spacing_m,
        "discount_rate": discount_rate, "grid_asset_lifetime_years": grid_asset_lifetime_years,
        "generation_lcoe_per_kwh": generation_lcoe_per_kwh, "coincidence_factor": coincidence_factor,
        "voltage_min_pu": voltage_min_pu, "voltage_max_pu": voltage_max_pu,
        "max_line_loading_percent": max_line_loading_percent,
        "max_transformer_loading_percent": max_transformer_loading_percent,
        "clustering_criterion": clustering_criterion, "max_cluster_diameter_m": max_cluster_diameter_m,
        "max_transformers": int(max_transformers), "source_vm_pu": source_vm_pu,
    }
    run_key = (dkey, tuple(sorted((k, str(v)) for k, v in eng.items())))

    st.header("3 · Run")
    run_clicked = st.button("▶ Run analysis", type="primary", width="stretch", disabled=inputs is None)
    st.caption("Builds and checks the four options. Small villages take seconds, Mafa about a minute.")


# ==========================================================================================
# Main area
# ==========================================================================================

st.title("⚡ Plan a village")
st.caption("Compare four ways to electrify a settlement and find the cheapest one that works electrically — "
           "designed for one typical year.")

if inputs is None:
    st.info("Choose an example project or upload your files in the sidebar.")
    st.stop()

customers, source, roads = inputs["customers"], inputs["source"], inputs.get("roads")
st.subheader(inputs.get("dataset_label", "Project"))
if inputs.get("readme"):
    with st.expander("📘 About this project", expanded=False):
        st.markdown(inputs["readme"])

runs: Dict[Any, Dict[str, Any]] = st.session_state.setdefault("runs", {})
if run_clicked:
    with st.status("Building and checking the four options…", expanded=True) as status:
        try:
            result = run_simplified_mvp(
                customers, roads, source, inputs["lv_conductors"], inputs["mv_conductors"], inputs["transformers"],
                inputs["standalone_packages"], inputs["cost_parameters"], eng, progress=status.write,
            )
            runs[run_key] = {"result": result, "exports": build_exports(result, customers, source)}
            st.session_state["active_run"] = run_key
            status.update(label="Done — results below.", state="complete", expanded=False)
        except Exception as exc:
            status.update(label="The run failed.", state="error")
            st.exception(exc)

active = st.session_state.get("active_run")
run = runs.get(active) if active and active[0] == dkey else None
result = run["result"] if run else None
constraints = result.inputs.get("params", {}) if result else {}

tab_names = (["🏆 Results", "🔍 Option details", "🧪 Engineering checks", "🏘️ Village data", "⬇️ Downloads"]
             if result else ["🏘️ Village data", "🏆 Results", "🔍 Option details", "🧪 Engineering checks", "⬇️ Downloads"])
tabs = dict(zip(tab_names, st.tabs(tab_names)))


def _need_result() -> bool:
    if result is None:
        st.info("Press **▶ Run analysis** in the sidebar to see this section.")
        return True
    return False


# ------------------------------------------------------------------------------------------
# Village data
# ------------------------------------------------------------------------------------------
with tabs["🏘️ Village data"]:
    m = st.columns(5)
    m[0].metric("Customers", f"{len(customers):,}")
    m[1].metric("Priority (must connect)", int(customers["must_connect_flag"].sum()))
    m[2].metric("Sum of peaks", f"{customers['peak_kw'].sum():,.0f} kW")
    m[3].metric("Annual energy", f"{customers['annual_kwh'].sum() / 1000:,.0f} MWh")
    m[4].metric("Road segments", f"{len(roads):,}" if roads is not None else "none")

    view = st.radio("Map", ["Customer types", "Peak demand"], horizontal=True, key="village_map")
    try:
        fmap = input_map(customers, source, roads) if view == "Customer types" else peak_demand_map(customers, source, roads)
        st_folium(fmap, height=MAP_HEIGHT, use_container_width=True, key=f"village_{view}", returned_objects=[])
    except Exception as exc:
        st.warning(f"Map unavailable: {exc}")

    st.markdown("**Customers by type**")
    st.dataframe(customer_type_summary(customers), width="stretch", hide_index=True)
    with st.expander("All input tables"):
        st.markdown("Customers"); st.dataframe(customers, width="stretch", hide_index=True, height=250)
        c1, c2 = st.columns(2)
        c1.markdown("LV conductors"); c1.dataframe(inputs["lv_conductors"], width="stretch", hide_index=True)
        c2.markdown("MV conductors"); c2.dataframe(inputs["mv_conductors"], width="stretch", hide_index=True)
        c1.markdown("Transformers"); c1.dataframe(inputs["transformers"], width="stretch", hide_index=True)
        c2.markdown("Solar home system packages"); c2.dataframe(inputs["standalone_packages"], width="stretch", hide_index=True)
        st.markdown("Parameters"); st.dataframe(cost_parameters_table(inputs["cost_parameters"]), width="stretch", hide_index=True)


# ------------------------------------------------------------------------------------------
# Results
# ------------------------------------------------------------------------------------------
with tabs["🏆 Results"]:
    if result is None:
        st.info("Press **▶ Run analysis** in the sidebar. The tool will build these four options:")
        cols = st.columns(4)
        for col, cid in zip(cols, CANDIDATES):
            with col.container(border=True):
                st.markdown(f"**{option_label(cid)}**")
                st.caption(OPTIONS[cid]["what"])
    else:
        if active != run_key:
            st.warning("You changed settings since this run — press **▶ Run analysis** to update.")
        rec = result.cases[result.recommended]
        if result.any_feasible:
            st.success(f"### Recommended: {option_label(result.recommended)}")
        else:
            st.error(f"### No option works — least-bad: {option_label(result.recommended)}")
        for line in recommendation_summary(result):
            st.markdown(f"- {line}")

        k = st.columns(5)
        n_cust = rec.n_grid_customers + rec.n_standalone_customers
        total = rec.cost.total_annual_cost
        k[0].metric("Annual cost", fmt_money(total))
        k[1].metric("Per customer", fmt_money(total / n_cust if n_cust else float("nan")))
        k[2].metric("On the mini-grid", rec.n_grid_customers)
        k[3].metric("Solar home systems", rec.n_standalone_customers)
        k[4].metric("Transformers", rec.n_transformers)

        st.markdown("#### The four options")
        cols = st.columns(4)
        for col, cid in zip(cols, CANDIDATES):
            card = option_card(result.cases[cid], constraints, result.recommended)
            with col.container(border=True):
                st.markdown(f"**{card['label']}**")
                st.caption(card["what"])
                (st.success if card["works"] else st.error)(("✅ " if card["works"] else "❌ ") + card["status"])
                delta = None
                if card["works"] and cid != result.recommended and pd.notna(card["annual_cost"]) and pd.notna(total):
                    delta = f"+{fmt_money(card['annual_cost'] - total)}"
                st.metric("Annual cost", fmt_money(card["annual_cost"]), delta=delta, delta_color="inverse")
                st.caption(f"Grid {card['grid']} · SHS {card['shs']} · Transformers {card['transformers']}"
                           + (f" · Lowest V {card['min_voltage']:.3f} pu" if card["min_voltage"] else ""))

        left, right = st.columns([1, 1])
        with left:
            st.markdown("#### Where the money goes")
            feasible = [c for c in CANDIDATES if result.cases[c].feasible]
            if feasible:
                st.altair_chart(annual_cost_breakdown_chart(result.cost_breakdown_table, result.recommended,
                                                            {c: option_label(c) for c in CANDIDATES}, feasible),
                                width="stretch")
                st.caption("Cost of one typical year. Grid investments are spread over their lifetime.")
            else:
                st.info("No option works, so no cost comparison is shown.")
        with right:
            st.markdown(f"#### Map of {option_label(result.recommended)}")
            try:
                st_folium(case_map(rec, customers, source, stress_scenario="design", scenario_label="design peak",
                                   constraints=constraints),
                          height=430, use_container_width=True, key="rec_map", returned_objects=[])
                st.caption("Customers: green = on the grid, red = solar home system, grey = not served. "
                           "Lines and dots: green = comfortable, amber/red = close to or over a limit.")
            except Exception as exc:
                st.warning(f"Map unavailable: {exc}")

        with st.expander("📖 What do these terms mean?"):
            for term, meaning in GLOSSARY.items():
                st.markdown(f"**{term}** — {meaning}")


# ------------------------------------------------------------------------------------------
# Option details
# ------------------------------------------------------------------------------------------
with tabs["🔍 Option details"]:
    if not _need_result():
        cid = st.radio("Option", CANDIDATES, index=CANDIDATES.index(result.recommended), horizontal=True,
                       format_func=lambda c: option_label(c, star=c == result.recommended), key="detail_option")
        case = result.cases[cid]
        level, text = option_status(case, constraints)
        (st.success if level == "ok" else st.error)(("✅ " if level == "ok" else "❌ ") + text)
        st.caption(OPTIONS[cid]["what"] + "  " + case.decision_summary)

        mm = st.columns(6)
        mm[0].metric("Annual cost", fmt_money(case.cost.total_annual_cost))
        mm[1].metric("Grid investment", fmt_money(case.cost.grid_capex, ""))
        mm[2].metric("LV lines", f"{case.lv_length_m / 1000:,.2f} km")
        mm[3].metric("MV lines", f"{case.mv_length_m / 1000:,.2f} km")
        mm[4].metric("Poles", f"{case.n_poles:,}")
        mm[5].metric("Transformers", case.n_transformers)

        scen = st.radio("Network state on the map", ["Design peak", "Everyone at peak (stress)"], horizontal=True,
                        key="detail_scenario")
        scenario = "design" if scen == "Design peak" else "stress"
        try:
            st_folium(case_map(case, customers, source, stress_scenario=scenario, scenario_label=scen.lower(),
                               constraints=constraints),
                      height=MAP_HEIGHT, use_container_width=True, key=f"map_{cid}_{scenario}", returned_objects=[])
            st.caption(LEGEND)
        except Exception as exc:
            st.warning(f"Map unavailable: {exc}")

        h1, h2 = st.columns(2)
        with h1:
            st.markdown("**How close to the limits — design peak**")
            st.markdown(case_headroom_html(case.outcome_design, constraints) or "—", unsafe_allow_html=True)
        with h2:
            st.markdown("**How close to the limits — everyone at peak**")
            s = case.outcome_stress
            if s is not None and not s.converged:
                st.error("The network could not supply everyone at once (power flow does not converge).")
            else:
                st.markdown(case_headroom_html(s, constraints) or "—", unsafe_allow_html=True)
            st.caption("Informative only — feasibility is judged at the design peak.")

        comp = annual_cost_components(result.cost_breakdown_table, cid)
        if not comp.empty:
            st.markdown("**Annual cost breakdown**")
            p1, p2 = st.columns([2, 1])
            share = annual_cost_share_chart(comp)
            if share is not None:
                p1.altair_chart(share, width="stretch")
            p2.dataframe(comp.rename(columns={"component": "Component", "annual_cost": "Per year",
                                              "share_%": "Share %"}), width="stretch", hide_index=True)

        secondary = (case.extra or {}).get("zone_secondary_vm") or {}
        if secondary:
            st.markdown("**Transformer zones and voltage budget**")
            zones = pd.DataFrame([{
                "zone": z["zone_id"], "customers": len(z["customer_ids"]),
                "transformer": z["transformer_spec"]["transformer_id"], "zone load [kVA]": round(z["s_zone_kva"], 1),
                "voltage at transformer [pu]": round(secondary.get(z["zone_id"], float("nan")), 4),
            } for z in case.plan.zones])
            st.dataframe(zones, width="stretch", hide_index=True)
            st.caption("The step-up transformer, MV line and zone transformer already lower the voltage, so each "
                       "zone's LV network is sized for the voltage that actually reaches its transformer.")

        if cid in ("B_LV_plus_standalone", "D_MVLV_plus_standalone"):
            st.markdown("**Solar home system screening — leaf branches**")
            screen = shs_screening_table(result.decision_log, cid)
            if screen.empty:
                st.info("No leaf branch was screened.")
            else:
                n_sel = int((screen["outcome"] == "selected").sum())
                st.caption(f"{len(screen)} branches checked, {n_sel} moved to solar home systems. A branch goes "
                           "off-grid when its solar kits cost less per year than the grid cost they avoid "
                           "(green bars > 0).")
                chart = shs_decision_chart(screen)
                if chart is not None:
                    st.altair_chart(chart, width="stretch")
                with st.expander("Branch table"):
                    st.dataframe(screen, width="stretch", hide_index=True)


# ------------------------------------------------------------------------------------------
# Engineering checks
# ------------------------------------------------------------------------------------------
with tabs["🧪 Engineering checks"]:
    if not _need_result():
        comp = result.comparison_table.copy()
        comp.insert(0, "option", comp["candidate_id"].map(lambda c: option_label(c, star=c == result.recommended)))

        st.markdown("#### Electrical checks (design peak)")
        st.dataframe(comp[["option", "feasible", "converged", "min_voltage", "max_line_loading",
                           "max_transformer_loading", "losses_percent", "bottleneck"]],
                     width="stretch", hide_index=True)

        st.markdown("#### Stress test: everyone at peak at once")
        st.caption("A tougher, informative check. It shows how much each design relies on customers not all "
                   "using power at the same time.")
        st.dataframe(comp[["option", "coincident_within_limits", "coincident_min_voltage",
                           "coincident_max_line_loading", "coincident_max_transformer_loading",
                           "coincident_bottleneck"]], width="stretch", hide_index=True)

        feas = [c for c in CANDIDATES if result.cases[c].feasible]
        if len(feas) >= 2:
            st.markdown("#### Trade-offs between the working options")
            st.caption("Each coloured line is one criterion, scaled across the options so that **up = better**.")
            pcp = comp[comp["candidate_id"].isin(feas)].copy()
            n_tot = (pcp["n_grid_customers"] + pcp["n_standalone_customers"]).clip(lower=1)
            pcp["grid_share"] = 100.0 * pcp["n_grid_customers"] / n_tot
            pcp["coincident_min_voltage"] = pcp["coincident_min_voltage"].fillna(0.0)
            chart = parallel_coordinates_chart(pcp, [
                {"col": "annual_cost_total", "label": "Annual cost", "higher_is_better": False},
                {"col": "grid_share", "label": "Customers on the grid %", "higher_is_better": True},
                {"col": "losses_percent", "label": "Losses %", "higher_is_better": False},
                {"col": "coincident_min_voltage", "label": "Voltage if everyone peaks", "higher_is_better": True},
            ], candidate_col="option", candidate_order=list(pcp["option"]))
            if chart is not None:
                st.altair_chart(chart, width="stretch")

        st.markdown("#### What each customer gets (recommended option)")
        strat = result.customer_strategy_table
        f = st.multiselect("Show", sorted(strat["recommended_status"].unique()),
                           default=sorted(strat["recommended_status"].unique()), key="strategy_filter")
        st.dataframe(strat[strat["recommended_status"].isin(f)], width="stretch", hide_index=True, height=300)

        with st.expander("Full comparison and cost tables"):
            st.dataframe(comp, width="stretch", hide_index=True)
            st.dataframe(result.cost_breakdown_table, width="stretch", hide_index=True)
        with st.expander("Decision log (every step and why)"):
            st.dataframe(result.decision_log, width="stretch", hide_index=True, height=320)


# ------------------------------------------------------------------------------------------
# Downloads
# ------------------------------------------------------------------------------------------
with tabs["⬇️ Downloads"]:
    if not _need_result():
        exports = run["exports"]
        st.download_button("⬇️ Everything (ZIP)", data=exports["all_outputs.zip"], file_name="all_outputs.zip",
                           mime="application/zip", type="primary", key="dl_zip")
        st.caption("Tables as CSV, networks as GeoJSON (open them in QGIS).")
        cols = st.columns(3)
        for i, (name, data) in enumerate(n for n in exports.items() if n[0] != "all_outputs.zip"):
            mime = "application/geo+json" if name.endswith(".geojson") else "text/csv"
            cols[i % 3].download_button(name, data=data, file_name=name, mime=mime, key=f"dl_{name}")
