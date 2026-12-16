"""Validate the screener's LV network model against the IEEE European LV Test Feeder.

The IEEE PES European LV Test Feeder is a published benchmark: a 0.416 kV radial network of
906 buses and 905 line segments, fed by an 11/0.416 kV 800 kVA transformer, with 55
single-phase residential loads (three IEEE load snapshots). pandapower bundles the official
IEEE data (``pandapower.networks.ieee_european_lv_asymmetric``).

Two comparisons are made, both starting at the transformer's LV busbar:

1. **Model construction (exact check).** The feeder is translated into the screener's own
   inputs — an ``LVTopology``-like object, a customers table and a ``conductor_by_line``
   catalogue — and rebuilt from scratch with :func:`build_lv_net`. It is solved and compared
   with the same IEEE network solved directly by pandapower with the same balanced loads.
   Agreement proves that the screener's translation (lengths, impedances, P/Q from power
   factor, load aggregation, slack) reproduces the benchmark.
2. **Balanced-model limitation (characterisation).** The screener models a balanced
   three-phase network. The IEEE loads are single-phase and unbalanced, so the official
   feeder is also solved with a three-phase unbalanced power flow and the voltage drops are
   compared. This quantifies how optimistic the balanced assumption is.

The official OpenDSS solution files are not bundled; the unbalanced reference here is
pandapower's three-phase power flow on the official IEEE input data.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any, Dict

import networkx as nx
import numpy as np
import pandas as pd
import pandapower as pp
import pandapower.networks as pn

from .pandapower_builder import build_lv_net
from .validation import run_powerflow

IEEE_EUROPEAN_LV_SCENARIOS = ("on_peak_566", "off_peak_1", "off_peak_1440")


@dataclass
class FeederComparison:
    """Screener vs IEEE European LV feeder for one load scenario (voltages in pu)."""

    scenario: str
    n_buses: int
    n_lines: int
    n_customers: int
    total_load_kw: float
    busbar_vm_pu: float               # transformer LV busbar voltage (screener slack)
    max_abs_dv_pu: float              # max |V_screener - V_reference| over all LV buses
    min_vm_screener_pu: float
    min_vm_reference_pu: float
    losses_screener_kw: float
    losses_reference_kw: float
    balanced_max_drop_pu: float       # busbar -> worst bus, balanced screener model
    unbalanced_max_drop_pu: float     # busbar -> worst bus, worst phase, 3-phase power flow
    screener_outcome: Any = None      # PFOutcome of the screener model

    @property
    def unbalance_drop_ratio(self) -> float:
        """How many times larger the real (worst-phase) drop is than the balanced one."""
        return self.unbalanced_max_drop_pu / self.balanced_max_drop_pu if self.balanced_max_drop_pu > 0 else float("nan")


def _load_totals(net) -> pd.DataFrame:
    """Per-load total P / Q [kW, kvar] of the in-service single-phase loads."""
    al = net.asymmetric_load[net.asymmetric_load.in_service]
    return pd.DataFrame({
        "name": al["name"].astype(str),
        "bus": al["bus"].astype(int),
        "p_kw": (al.p_a_mw + al.p_b_mw + al.p_c_mw) * 1000.0,
        "q_kvar": (al.q_a_mvar + al.q_b_mvar + al.q_c_mvar) * 1000.0,
    })


def ieee_european_lv_screener_inputs(net) -> Dict[str, Any]:
    """Translate the IEEE European LV feeder into the screener's network inputs.

    Returns ``topology`` (poles = LV buses, edges = lines, slack = transformer LV bus,
    loads tied to their bus), ``customers`` (one customer per IEEE load, carrying the sum of
    its phase powers and its power factor), ``conductor_by_line`` and ``lv_kv``.
    """
    lv_bus = int(net.trafo.lv_bus.iloc[0])
    source_bus = int(net.ext_grid.bus.iloc[0])
    lv_buses = [int(b) for b in net.bus.index if int(b) != source_bus]

    graph = nx.Graph()
    edges, conductor_by_line = [], {}
    for idx, ln in net.line.iterrows():
        lid = f"L{idx}"
        length_m = float(ln.length_km) * 1000.0
        edges.append({"line_id": lid, "u": int(ln.from_bus), "v": int(ln.to_bus), "length_m": length_m})
        graph.add_edge(int(ln.from_bus), int(ln.to_bus), line_id=lid, length_m=length_m)
        conductor_by_line[lid] = {
            "conductor_id": str(ln.std_type), "r_ohm_per_km": float(ln.r_ohm_per_km),
            "x_ohm_per_km": float(ln.x_ohm_per_km), "max_i_ka": float(ln.max_i_ka), "cost_per_m": 0.0,
        }

    loads = _load_totals(net)
    pole_customers: Dict[int, list] = {}
    for r in loads.itertuples(index=False):
        pole_customers.setdefault(int(r.bus), []).append(r.name)
    s = np.hypot(loads.p_kw, loads.q_kvar)
    customers = pd.DataFrame({
        "customer_id": loads.name.values,
        "peak_kw": loads.p_kw.values,
        "power_factor": np.where(s > 0, loads.p_kw / s.where(s > 0, 1.0), 1.0),
    })
    topology = SimpleNamespace(
        pole_xy={b: (0.0, 0.0) for b in lv_buses}, edges_4326=pd.DataFrame(edges), graph=graph,
        slack_pole_id=lv_bus, pole_customers=pole_customers,
    )
    return {"topology": topology, "customers": customers, "conductor_by_line": conductor_by_line,
            "lv_kv": float(net.bus.vn_kv[lv_bus]), "lv_buses": lv_buses}


def _balanced_reference(scenario: str):
    """The official IEEE network with each single-phase load replaced by a balanced load of the
    same total P and Q, solved by pandapower (transformer and 11 kV source included)."""
    net = pn.ieee_european_lv_asymmetric(scenario)
    for r in _load_totals(net).itertuples(index=False):
        pp.create_load(net, bus=r.bus, p_mw=r.p_kw / 1000.0, q_mvar=r.q_kvar / 1000.0, name=r.name)
    net.asymmetric_load["in_service"] = False
    pp.runpp(net)
    return net


def compare_with_ieee_european_lv(scenario: str = "on_peak_566",
                                  constraints: Dict[str, float] | None = None) -> FeederComparison:
    """Rebuild the IEEE European LV feeder with the screener and compare it with the references."""
    constraints = constraints or {"voltage_min_pu": 0.90, "voltage_max_pu": 1.05,
                                  "max_line_loading_percent": 100.0, "max_transformer_loading_percent": 100.0}
    official = pn.ieee_european_lv_asymmetric(scenario)
    inp = ieee_european_lv_screener_inputs(official)
    topo, lv_buses = inp["topology"], inp["lv_buses"]

    # Reference 1: same network + balanced loads, solved directly by pandapower.
    ref = _balanced_reference(scenario)
    busbar = float(ref.res_bus.vm_pu[topo.slack_pole_id])

    # Screener model, rebuilt from its own inputs; slack held at the reference busbar voltage.
    model = build_lv_net(topo, inp["customers"], inp["conductor_by_line"], lv_kv=inp["lv_kv"],
                         coincidence_factor=1.0, slack_vm_pu=busbar)
    outcome = run_powerflow(model, constraints)
    v_scr = pd.Series({b: float(model.net.res_bus.vm_pu[model.bus_by_pole[b]]) for b in lv_buses})
    v_ref = ref.res_bus.vm_pu[lv_buses]

    # Reference 2: the official unbalanced feeder, three-phase power flow.
    pp.runpp_3ph(official)
    phases = ["vm_a_pu", "vm_b_pu", "vm_c_pu"]
    v3 = official.res_bus_3ph.loc[lv_buses, phases]
    v3_busbar = official.res_bus_3ph.loc[topo.slack_pole_id, phases].to_numpy()
    unbalanced_drop = float((v3_busbar - v3.min().to_numpy()).max())

    return FeederComparison(
        scenario=scenario, n_buses=len(lv_buses), n_lines=len(official.line),
        n_customers=len(inp["customers"]), total_load_kw=float(outcome.total_load_kw),
        busbar_vm_pu=busbar, max_abs_dv_pu=float((v_scr - v_ref).abs().max()),
        min_vm_screener_pu=float(v_scr.min()), min_vm_reference_pu=float(v_ref.min()),
        losses_screener_kw=float(outcome.losses_kw), losses_reference_kw=float(ref.res_line.pl_mw.sum() * 1000.0),
        balanced_max_drop_pu=busbar - float(v_scr.min()), unbalanced_max_drop_pu=unbalanced_drop,
        screener_outcome=outcome,
    )
