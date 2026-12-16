"""Validation against the IEEE PES European LV Test Feeder (906 buses, 55 single-phase loads).

1. The screener's network builder, fed the IEEE data through the screener's own input format,
   reproduces the benchmark network solved directly by pandapower (balanced loads).
2. The balanced three-phase assumption is characterised against a three-phase unbalanced power
   flow of the official feeder: it underestimates the worst-phase voltage drop.

See ``core/electrical/benchmark_feeders.py`` and ``scripts/validate_ieee_european_lv.py``.
"""
from __future__ import annotations

import networkx as nx
import pandapower.networks as pn
import pytest

from core.electrical.benchmark_feeders import (
    IEEE_EUROPEAN_LV_SCENARIOS,
    compare_with_ieee_european_lv,
    ieee_european_lv_screener_inputs,
)


@pytest.fixture(scope="module")
def comparisons():
    return {s: compare_with_ieee_european_lv(s) for s in IEEE_EUROPEAN_LV_SCENARIOS}


def test_feeder_translates_to_a_radial_screener_topology():
    net = pn.ieee_european_lv_asymmetric("on_peak_566")
    inp = ieee_european_lv_screener_inputs(net)
    topo = inp["topology"]
    assert len(topo.pole_xy) == 906 and len(topo.edges_4326) == 905
    assert nx.is_tree(topo.graph)                                  # radial, like the screener's LV trees
    assert topo.slack_pole_id == int(net.trafo.lv_bus.iloc[0])    # slack at the transformer LV busbar
    assert len(inp["customers"]) == 55
    assert sum(len(v) for v in topo.pole_customers.values()) == 55
    assert inp["customers"]["power_factor"].between(0.5, 1.0).all()


@pytest.mark.parametrize("scenario", IEEE_EUROPEAN_LV_SCENARIOS)
def test_screener_model_reproduces_the_ieee_feeder(comparisons, scenario):
    c = comparisons[scenario]
    net = pn.ieee_european_lv_asymmetric(scenario)
    al = net.asymmetric_load
    ieee_total_kw = float((al.p_a_mw + al.p_b_mw + al.p_c_mw).sum() * 1000.0)

    assert c.screener_outcome.converged
    assert c.total_load_kw == pytest.approx(ieee_total_kw, rel=1e-9)       # no load lost or double-counted
    assert c.max_abs_dv_pu < 1e-4                                           # every bus voltage reproduced
    assert c.min_vm_screener_pu == pytest.approx(c.min_vm_reference_pu, abs=1e-4)
    assert c.losses_screener_kw == pytest.approx(c.losses_reference_kw, rel=0.01)


def test_ieee_feeder_is_within_screener_limits_at_peak(comparisons):
    """At the IEEE on-peak snapshot the benchmark feeder passes the screener's default limits."""
    out = comparisons["on_peak_566"].screener_outcome
    assert out.feasible, out.active_bottleneck


@pytest.mark.parametrize("scenario", IEEE_EUROPEAN_LV_SCENARIOS)
def test_balanced_model_underestimates_the_worst_phase_drop(comparisons, scenario):
    """Known limitation: single-phase loads drop the voltage of their own phase more than the
    balanced model (which spreads every load over three phases) predicts."""
    c = comparisons[scenario]
    assert c.unbalanced_max_drop_pu >= c.balanced_max_drop_pu


def test_unbalance_gap_at_peak_is_material(comparisons):
    """At the on-peak snapshot the worst-phase drop is well over the balanced estimate (~2.6x with
    pandapower 3.x); a phase-aware model would be needed to close this gap."""
    c = comparisons["on_peak_566"]
    assert c.unbalance_drop_ratio > 1.5
