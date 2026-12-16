"""Streamlit page: Simplified LV/MV + Stand-alone MVP (end-to-end pipeline)."""
from __future__ import annotations

import streamlit as st
from streamlit_folium import st_folium

from core.io import load_inputs, example_data
from core.workflow.mvp_runner import run_simplified_mvp
from core.workflow.exports import build_exports
from core.viz.maps import case_map, input_map, peak_demand_map, LEGEND
from core.viz.charts import (
    annual_cost_breakdown_chart,
    annual_cost_share_chart,
    case_headroom_html,
    parallel_coordinates_chart,
    shs_decision_chart,
)
from core.viz.tables import (
    annual_cost_components,
    cost_parameters_table,
    customer_type_summary,
    highlight_recommended,
    roads_preview_table,
    roads_summary_table,
    shs_screening_table,
    source_table,
)

st.set_page_config(page_title="LV/MV + Stand-alone MVP", layout="wide")
st.title("Simplified LV/MV + Stand-alone MVP")
st.caption(
    "A sequential diagnostic workflow (not a co-optimization model) comparing **Full LV**, "
    "**LV + Stand-alone**, **MV/LV service zones**, and **MV/LV + Stand-alone** by least-feasible "
    "**typical-year cost** (investments annualised over their lifetime + annual running costs). "
    "Design for one representative year — no demand growth. Validation uses pandapower (balanced three-phase)."
)

CANDIDATES = {
    "A_full_LV": "A · Full LV",
    "B_LV_plus_standalone": "B · LV + Stand-alone",
    "C_MVLV": "C · MV/LV zones",
    "D_MVLV_plus_standalone": "D · MV/LV + Stand-alone",
}

# --------------------------------------------------------------------------
# Section 1 — Inputs
# --------------------------------------------------------------------------
st.header("1 · Inputs")
mode = st.radio("Data source", ["Use example dataset", "Upload my own files"], horizontal=True)

inputs = None
if mode == "Use example dataset":
    datasets = example_data.discover_example_datasets()
    labels = {k: v["label"] for k, v in datasets.items()}
    if labels:
        chosen = st.selectbox("Example project", list(labels), format_func=lambda k: labels[k])
        if st.button("Load example project", type="primary"):
            st.session_state["mvp_inputs"] = example_data.load_example_inputs(chosen)
            st.session_state["mvp_dataset"] = chosen
            st.success(f"Loaded: {labels[chosen]}")
    else:
        st.warning("No loadable project folders found in examples/.")
    inputs = st.session_state.get("mvp_inputs")
else:
    cols = st.columns(2)
    up = {
        "customers": cols[0].file_uploader("customers.csv", type=["csv"]),
        "source": cols[0].file_uploader("source.csv", type=["csv"]),
        "lv_conductors": cols[0].file_uploader("lv_conductors.csv", type=["csv"]),
        "mv_conductors": cols[0].file_uploader("mv_conductors.csv", type=["csv"]),
        "transformers": cols[1].file_uploader("transformers.csv", type=["csv"]),
        "standalone_packages": cols[1].file_uploader("standalone_packages.csv", type=["csv"]),
        "cost_parameters": cols[1].file_uploader("cost_parameters.csv / .yaml", type=["csv", "yaml", "yml"]),
        "roads": cols[1].file_uploader("roads.geojson / .gpkg (optional)", type=["geojson", "json", "gpkg"]),
    }
    required = ("customers", "source", "lv_conductors", "mv_conductors", "transformers", "standalone_packages", "cost_parameters")
    if all(up[k] is not None for k in required):
        try:
            st.session_state["mvp_inputs"] = {
                "customers": load_inputs.load_customers(up["customers"]),
                "source": load_inputs.load_source(up["source"]),
                "lv_conductors": load_inputs.load_lv_conductors(up["lv_conductors"]),
                "mv_conductors": load_inputs.load_mv_conductors(up["mv_conductors"]),
                "transformers": load_inputs.load_transformers(up["transformers"]),
                "standalone_packages": load_inputs.load_standalone_packages(up["standalone_packages"]),
                "cost_parameters": load_inputs.load_cost_parameters(up["cost_parameters"]),
                "roads": load_inputs.load_roads(up["roads"]) if up["roads"] else None,
            }
            st.session_state["mvp_dataset"] = "uploaded"
            st.success("Uploaded inputs parsed successfully.")
        except Exception as exc:
            st.error(f"Could not parse inputs: {exc}")
    inputs = st.session_state.get("mvp_inputs")

if inputs is not None:
    customers = inputs["customers"]
    roads = inputs.get("roads")
    source = inputs["source"]

    st.subheader("Loaded input overview")
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Customers", f"{len(customers):,}")
    k2.metric("Types", customers["customer_type"].nunique())
    k3.metric("Sum of customer peaks", f"{customers['peak_kw'].sum():,.1f} kW")
    k4.metric("Annual energy", f"{customers['annual_kwh'].sum() / 1000:,.1f} MWh")
    k5.metric("Road features", f"{len(roads):,}" if roads is not None else "not provided")

    try:
        st_folium(
            input_map(customers, source, roads),
            height=520,
            use_container_width=True,
            key="input_overview_map",
            returned_objects=[],
        )
    except Exception as exc:
        st.warning(f"Input map unavailable: {exc}")

    try:
        st_folium(
            peak_demand_map(customers, source, roads),
            height=520,
            use_container_width=True,
            key="input_peak_demand_map",
            returned_objects=[],
        )
    except Exception as exc:
        st.warning(f"Peak demand map unavailable: {exc}")

    with st.expander("Customer summary and preview", expanded=False):
        st.dataframe(customer_type_summary(customers), width="stretch", hide_index=True)
        st.dataframe(customers.head(100), width="stretch", hide_index=True)

    with st.expander("Source", expanded=False):
        st.dataframe(source_table(source), width="stretch", hide_index=True)

    with st.expander("Conductor catalogues", expanded=False):
        lv_col, mv_col = st.columns(2)
        lv_col.dataframe(inputs["lv_conductors"], width="stretch", hide_index=True)
        mv_col.dataframe(inputs["mv_conductors"], width="stretch", hide_index=True)

    with st.expander("Transformers and stand-alone packages", expanded=False):
        tx_col, sa_col = st.columns(2)
        tx_col.dataframe(inputs["transformers"], width="stretch", hide_index=True)
        sa_col.dataframe(inputs["standalone_packages"], width="stretch", hide_index=True)

    with st.expander("Cost and engineering parameters", expanded=False):
        st.dataframe(cost_parameters_table(inputs["cost_parameters"]), width="stretch", hide_index=True)

    with st.expander("Road input", expanded=False):
        st.dataframe(roads_summary_table(roads), width="stretch", hide_index=True)
        roads_preview = roads_preview_table(roads)
        if not roads_preview.empty:
            st.dataframe(roads_preview, width="stretch", hide_index=True)

# --------------------------------------------------------------------------
# Section 2 — Engineering assumptions
# --------------------------------------------------------------------------
st.header("2 · Engineering & economic assumptions")
st.caption(
    "The inputs that drive the workflow, grouped by role — defaults load from the dataset; change any value "
    "to re-run under a different design or economic scenario."
)
cp = (inputs or {}).get("cost_parameters", {})
topo_col, econ_col, pf_col = st.columns(3)

with topo_col.container(border=True):
    st.markdown("**🕸️ Topology heuristics**")
    st.caption("Road-pole placement and customer attachment.")
    max_user_connection_radius_m = st.number_input("Max user→pole radius [m]", 5.0, 200.0, 40.0, 5.0)
    max_users_per_pole = st.number_input("Max users per pole", 1, 60, 12, 1)
    max_pole_span_m = st.number_input("Max LV pole span [m]", 10.0, 200.0, 45.0, 5.0)
    road_pole_spacing_m = st.number_input("Road pole spacing [m]", 10.0, 150.0, 35.0, 5.0)

with econ_col.container(border=True):
    st.markdown("**💶 Economics (typical year)**")
    st.caption("Investments are annualised over their lifetime with the capital recovery factor.")
    discount_rate = st.number_input("Discount rate", 0.0, 0.30, float(cp.get("discount_rate", 0.08)), 0.01, format="%.2f")
    grid_asset_lifetime_years = st.number_input(
        "Grid asset lifetime [years]", 1, 60, int(cp.get("grid_asset_lifetime_years", 25)),
        help="Economic life of lines, poles, transformers and connections. Grid CAPEX enters the comparison "
             "as CAPEX × CRF(discount rate, lifetime); each SHS package uses its own lifetime.",
    )
    generation_lcoe_per_kwh = st.number_input(
        "Generation LCOE [€/kWh]", 0.0, 2.0, float(cp.get("generation_lcoe_per_kwh", 0.25)), 0.01, format="%.2f",
        help="Levelised cost of the mini-grid electricity, applied to the grid-served annual energy so grid "
             "architectures are compared fairly against SHS (whose generation is already in the package cost).",
    )

with pf_col.container(border=True):
    st.markdown("**⚡ Load-flow limits**")
    st.caption("Electrical limits enforced by the power flow, plus the design coincidence factor.")
    voltage_min_pu = st.number_input("Voltage min [pu]", 0.80, 1.0, float(cp.get("voltage_min_pu", 0.90)), 0.01, format="%.2f")
    voltage_max_pu = st.number_input("Voltage max [pu]", 1.0, 1.15, float(cp.get("voltage_max_pu", 1.05)), 0.01, format="%.2f")
    max_line_loading_percent = st.number_input("Max line loading [%]", 20.0, 120.0, float(cp.get("max_line_loading_percent", 100.0)), 5.0)
    max_transformer_loading_percent = st.number_input("Max transformer loading [%]", 20.0, 120.0, float(cp.get("max_transformer_loading_percent", 100.0)), 5.0)
    coincidence_factor = st.number_input(
        "Coincidence factor (design)", 0.1, 1.0, float(cp.get("coincidence_factor", 0.6)), 0.05, format="%.2f",
        help="Fraction of the summed individual customer peaks that coincides at the network peak; used to "
             "SIZE and validate the network. The coincident-peak stress test always uses 1.0 (everyone at once).",
    )

    st.markdown("**MV/LV transformer zoning (Case C)**")
    _crit_opts = ["voltage_cap", "distance_cap", "capacity"]
    _crit_default = str(cp.get("clustering_criterion", "voltage_cap"))
    clustering_criterion = st.selectbox(
        "Transformer-count criterion",
        _crit_opts,
        index=_crit_opts.index(_crit_default) if _crit_default in _crit_opts else 0,
        help="voltage_cap: iterate the transformer count and let the power flow pick the MINIMUM that holds "
             "the LV voltage drop (backtracked). distance_cap: complete-linkage clusters guaranteed ≤ max "
             "diameter. capacity: legacy greedy packing. All three respect the transformer kVA cap.",
    )
    max_cluster_diameter_m = st.number_input(
        "Max cluster diameter [m] (distance_cap)", 100.0, 3000.0,
        float(cp.get("max_cluster_diameter_m", 500.0)), 50.0,
    )
    max_transformers = st.number_input(
        "Max transformers (safety cap)", 1, 50, int(cp.get("max_transformers", 12)), 1,
    )
    source_vm_pu = st.number_input(
        "Sending voltage at plant slack [pu]", 0.95, 1.10,
        float(cp.get("source_vm_pu", 1.0)), 0.01, format="%.2f",
        help="Slack voltage on the plant LV bus (also the sending voltage of the flat LV cases). In MV/LV "
             "cases an explicit step-up transformer produces the MV drop, and each zone's LV network is sized "
             "with the voltage actually delivered at its transformer secondary.",
    )

eng = {
    # Topology heuristics
    "max_user_connection_radius_m": max_user_connection_radius_m,
    "max_users_per_pole": max_users_per_pole,
    "max_pole_span_m": max_pole_span_m,
    "road_pole_spacing_m": road_pole_spacing_m,
    # Economics (typical year)
    "discount_rate": discount_rate,
    "grid_asset_lifetime_years": grid_asset_lifetime_years,
    "generation_lcoe_per_kwh": generation_lcoe_per_kwh,
    # Load-flow limits
    "voltage_min_pu": voltage_min_pu,
    "voltage_max_pu": voltage_max_pu,
    "max_line_loading_percent": max_line_loading_percent,
    "max_transformer_loading_percent": max_transformer_loading_percent,
    "coincidence_factor": coincidence_factor,
    # MV/LV transformer zoning (Case C)
    "clustering_criterion": clustering_criterion,
    "max_cluster_diameter_m": max_cluster_diameter_m,
    "max_transformers": max_transformers,
    "source_vm_pu": source_vm_pu,
}

# --------------------------------------------------------------------------
# Section 3 — Run
# --------------------------------------------------------------------------
st.header("3 · Run workflow")
if st.button("Run simplified LV/MV + stand-alone MVP", type="primary", disabled=inputs is None):
    status = st.status("Running pipeline...", expanded=True)
    try:
        result = run_simplified_mvp(
            inputs["customers"], inputs["roads"], inputs["source"], inputs["lv_conductors"],
            inputs["mv_conductors"], inputs["transformers"], inputs["standalone_packages"],
            inputs["cost_parameters"], eng, progress=lambda m: status.write(m),
        )
        st.session_state["mvp_result"] = result
        st.session_state["mvp_exports"] = build_exports(result, inputs["customers"], inputs["source"])
        status.update(label="Done.", state="complete")
    except Exception as exc:
        status.update(label="Failed.", state="error")
        st.exception(exc)

# --------------------------------------------------------------------------
# Section 4 — Results
# --------------------------------------------------------------------------
result = st.session_state.get("mvp_result")
if result is not None:
    st.header("4 · Results dashboard")
    rec = result.cases[result.recommended]
    rec_cost = rec.cost.total_annual_cost
    a, b, c = st.columns(3)
    if result.any_feasible:
        a.metric("Recommended architecture", rec.architecture)
        b.metric("Annual cost (recommended)", f"{rec_cost:,.0f} /yr")
        c.metric("Feasible candidates", int(result.comparison_table["feasible"].sum()))
        st.success(result.recommendation_note)
    else:
        a.metric("Least-infeasible (not buildable)", rec.architecture)
        b.metric("Annual cost", f"{rec_cost:,.0f} /yr" if rec_cost == rec_cost else "unknown")
        c.metric("Feasible candidates", 0)
        st.error("⛔ " + result.recommendation_note)

    st.subheader("Candidate comparison (A · B · C · D)")
    st.dataframe(highlight_recommended(result.comparison_table, result.recommended), width="stretch")
    feasible_ids = [k for k, case in result.cases.items() if case.feasible]
    if feasible_ids:
        st.caption("Typical-year cost by component (grid investment annualised) — feasible candidates only, "
                   "recommended starred.")
        st.altair_chart(
            annual_cost_breakdown_chart(result.cost_breakdown_table, result.recommended, CANDIDATES, feasible_ids),
            width="stretch",
        )

    # Enforced electrical limits, reused by the headroom bars and the stress map below.
    constraints = result.inputs.get("params", (inputs or {}).get("cost_parameters", {}))

    # ----- Per-candidate detail: every option visualized, not just the optimal -----
    st.subheader("Per-candidate detail")
    st.caption(LEGEND)
    coincidence = float(result.inputs.get("params", {}).get("coincidence_factor", 0.6))
    stress_options = {
        "Design peak": "design",
        "Coincident peak": "stress",
    }
    selected_stress_label = st.select_slider(
        "Electrical stress map scenario",
        options=list(stress_options),
        value="Design peak",
        help=(
            f"Design peak = diversified typical-year peak (coincidence {coincidence:.2f}); the coincident-peak "
            "snapshot puts every customer at their peak simultaneously (factor 1.0)."
        ),
    )
    selected_stress = stress_options[selected_stress_label]
    tabs = st.tabs([f"{'⭐ ' if k == result.recommended else ''}{lbl}" for k, lbl in CANDIDATES.items()])
    for tab, key in zip(tabs, CANDIDATES):
        case = result.cases[key]
        with tab:
            badge = "✅ feasible" if case.feasible else "❌ infeasible"
            rec_tag = " · **recommended**" if key == result.recommended else ""
            st.markdown(f"**{case.architecture}** — {badge}{rec_tag}  \n*{case.decision_summary}*")

            oh = case.outcome_design
            loss_txt = f"{oh.losses_kw:,.1f} kW" if (oh is not None and oh.losses_kw == oh.losses_kw) else "—"
            tot = case.cost.total_annual_cost

            m = st.columns(4)
            m[0].metric("Annual cost", f"{tot:,.0f} /yr" if tot == tot else "unknown (diverged)")
            m[1].metric("Grid / stand-alone", f"{case.n_grid_customers} / {case.n_standalone_customers}")
            m[2].metric("Transformers", case.n_transformers)
            m[3].metric("Losses (design peak)", loss_txt)

            m2 = st.columns(4)
            m2[0].metric("Poles", f"{case.n_poles:,}")
            m2[1].metric("Service-drop length [m]", f"{case.service_drop_total_m:,.0f}")
            m2[2].metric("LV branch length [m]", f"{case.lv_length_m:,.0f}")
            m2[3].metric("MV length [m]", f"{case.mv_length_m:,.0f}")

            if oh is not None:
                st.markdown(f"**Headroom at the design peak** — diversified typical-year peak (coincidence {coincidence:.2f})")
                st.markdown(case_headroom_html(oh, constraints), unsafe_allow_html=True)
                if not case.feasible:
                    st.warning(f"Active bottleneck: {oh.active_bottleneck}")

            os_ = case.outcome_stress
            if os_ is not None:
                st.markdown("**Coincident-peak stress** — all customers at their peak at once (factor 1.0)")
                st.markdown(case_headroom_html(os_, constraints), unsafe_allow_html=True)
                if not os_.converged:
                    st.error("⚡ Coincident peak: power flow did not converge (network cannot supply everyone at once).")
                elif not os_.feasible:
                    st.warning(f"⚡ Coincident-peak limits exceeded: {os_.active_bottleneck} (informational — does not gate feasibility).")
                else:
                    st.caption("✓ Survives the coincident peak within all limits.")
            if case.must_connect_violations:
                st.error(f"⛔ {case.must_connect_violations} must-connect customer(s) left off-grid → candidate infeasible")
            if case.service_tier_violations:
                st.warning(f"⚠ {case.service_tier_violations} customer(s) receive no service (grid or stand-alone)")

            secondary = (case.extra or {}).get("zone_secondary_vm") or {}
            if secondary:
                st.caption(
                    "Voltage budget: each zone's LV network is sized with the voltage delivered at its transformer "
                    f"secondary (lowest {min(secondary.values()):.3f} pu), so the step-up + MV + transformer drop "
                    "is taken out of the LV allowance."
                )

            comp = annual_cost_components(result.cost_breakdown_table, key)
            if not comp.empty:
                st.caption("Annual cost composition (typical year)")
                pcol, vcol = st.columns([2, 1])
                share = annual_cost_share_chart(comp)
                if share is not None:
                    pcol.altair_chart(share, width="stretch")
                vcol.dataframe(comp, width="stretch", hide_index=True)

            try:
                st_folium(
                    case_map(
                        case,
                        inputs["customers"],
                        inputs["source"],
                        stress_scenario=selected_stress,
                        scenario_label=selected_stress_label,
                        constraints=constraints,
                    ),
                    height=520,
                    use_container_width=True,
                    key=f"map_{key}_{selected_stress}",
                    returned_objects=[],
                )
            except Exception as exc:
                st.warning(f"Map unavailable: {exc}")

    # ----- SHS screening: the economic leaf-branch decision behind Cases B and D -----
    st.subheader("SHS screening — economics per leaf branch")
    st.caption(
        "Each candidate terminal subtree (leaf branch) stays on the grid unless its stand-alone annual cost "
        "is below the annual grid cost it would avoid. Bars show the margin (avoided − SHS cost): green = "
        "stand-alone selected, grey = kept on grid; branches blocked before costing (must-connect or "
        "no feasible package) are listed in the table only."
    )
    sb, sd = st.tabs(["B · LV leaf branches", "D · MV/LV leaf branches"])
    for stab, cand in ((sb, "B_LV_plus_standalone"), (sd, "D_MVLV_plus_standalone")):
        with stab:
            screen = shs_screening_table(result.decision_log, cand)
            if screen.empty:
                st.info("No leaf-branch candidates were screened for this case.")
                continue
            n_sel = int((screen["outcome"] == "selected").sum())
            n_blocked = int((screen["outcome"] == "blocked").sum())
            st.caption(f"{len(screen)} candidate branches · {n_sel} selected for stand-alone · {n_blocked} blocked before costing.")
            chart = shs_decision_chart(screen)
            if chart is not None:
                st.altair_chart(chart, width="stretch")
            st.dataframe(screen, width="stretch", hide_index=True)

    # ----- Coincident-peak stress test: robustness when everyone peaks at once -----
    st.subheader("Coincident-peak stress test — all users at their peak simultaneously")
    st.caption(
        f"Feasibility is decided at the **diversified design peak** (coincidence {coincidence:.2f}). This table "
        "re-solves each candidate with **every customer at their peak at once** (factor 1.0). "
        "It is a robustness check and does **not** change the recommendation."
    )
    comp = result.comparison_table
    stress_cols = [
        "candidate_id", "architecture", "coincident_within_limits", "coincident_min_voltage",
        "coincident_max_line_loading", "coincident_max_transformer_loading", "coincident_bottleneck",
    ]
    st.dataframe(
        comp[[c for c in stress_cols if c in comp.columns]],
        width="stretch", hide_index=True,
    )

    # ----- Parallel coordinates: the feasible solutions on x, one line per key metric -----
    st.subheader("Solution trade-offs — parallel coordinates")
    st.caption(
        "**Feasible** solutions only (an unbuildable option can't win a trade-off), so the recommended ⭐ tops "
        "the annual-cost line. Each **metric is a line** across the solutions, min-max normalized *across the shown "
        "solutions* and oriented so **up = better**. Metrics: **annual cost** (cheapest wins), **grid-served share** "
        "(customers on the mini-grid rather than a capped SHS), **losses %** at the design peak (lower wins), and "
        "**coincident-peak min voltage** (stability when all users peak at once; a non-converged case scores 0). "
        "Raw values are in the tooltip."
    )
    feasible_ids_pcp = [k for k in CANDIDATES if k in set(result.comparison_table.loc[result.comparison_table["feasible"], "candidate_id"])]
    if len(feasible_ids_pcp) < 2:
        only = feasible_ids_pcp[0] if feasible_ids_pcp else None
        st.info(
            f"Only one feasible solution ({CANDIDATES.get(only, only)}) — nothing to compare across solutions."
            if only else "No feasible solution to compare."
        )
    else:
        comp = result.comparison_table
        pcp_df = comp[comp["candidate_id"].isin(feasible_ids_pcp)][
            ["candidate_id", "annual_cost_total", "n_grid_customers", "n_standalone_customers",
             "losses_percent", "coincident_min_voltage"]
        ].copy()
        n_tot = (pcp_df["n_grid_customers"] + pcp_df["n_standalone_customers"]).clip(lower=1)
        pcp_df["grid_share"] = 100.0 * pcp_df["n_grid_customers"] / n_tot
        pcp_df["coincident_min_voltage"] = pcp_df["coincident_min_voltage"].fillna(0.0)
        pcp_df["candidate"] = pcp_df["candidate_id"].map(
            lambda k: ("⭐ " if k == result.recommended else "") + CANDIDATES.get(k, k)
        )
        order = [("⭐ " if k == result.recommended else "") + CANDIDATES[k] for k in feasible_ids_pcp]
        metrics = [
            {"col": "annual_cost_total", "label": "Annual cost", "higher_is_better": False},
            {"col": "grid_share", "label": "Grid-served share %", "higher_is_better": True},
            {"col": "losses_percent", "label": "Losses % (design peak)", "higher_is_better": False},
            {"col": "coincident_min_voltage", "label": "Coincident-peak min voltage", "higher_is_better": True},
        ]
        pcp = parallel_coordinates_chart(pcp_df, metrics, candidate_col="candidate", candidate_order=order)
        if pcp is not None:
            st.altair_chart(pcp, width="stretch")

    st.subheader("Customer strategy (recommended architecture)")
    st.dataframe(result.customer_strategy_table, width="stretch", height=300)
    st.subheader("Decision log")
    st.dataframe(result.decision_log, width="stretch", height=260)

    # --------------------------------------------------------------------------
    # Section 5 — Downloads
    # --------------------------------------------------------------------------
    st.header("5 · Downloads")
    exports = st.session_state.get("mvp_exports", {})
    dl = st.columns(3)
    for i, (name, data) in enumerate(exports.items()):
        mime = "application/zip" if name.endswith(".zip") else ("application/geo+json" if name.endswith(".geojson") else "text/csv")
        dl[i % 3].download_button(name, data=data, file_name=name, mime=mime, key=f"dl_{name}")

st.divider()
st.caption(
    "**Limitations:** balanced three-phase only; fixed source; heuristic road-pole + MST topology; "
    "branch/cluster-level (not per-customer) stand-alone decisions; heuristic capacity-based transformer "
    "zoning and placement; a single flat coincidence factor for the design peak (no size-dependent ADMD); "
    "typical-year design (no demand growth); generation costed with one flat mini-grid LCOE (no hourly "
    "dispatch); illustrative cost values."
)
