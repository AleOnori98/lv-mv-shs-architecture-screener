"""C1: the recommendation never presents a broken network as the answer.

When nothing is feasible, candidates are ranked by how badly they fail: a network whose power
flow converged always beats one that diverged (whose losses, hence cost, are unknown), then the
smallest relative limit violation wins, and only then the cost.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

from core.economics.cost_model import CostBreakdown
from core.workflow.mvp_runner import recommend, violation_severity

LIMITS = {"voltage_min_pu": 0.90, "voltage_max_pu": 1.05,
          "max_line_loading_percent": 100.0, "max_transformer_loading_percent": 100.0}


def _outcome(converged=True, min_vm=0.95, max_vm=1.0, line=50.0, trafo=0.0):
    feasible = converged and min_vm >= 0.90 and max_vm <= 1.05 and line <= 100 and trafo <= 100
    return SimpleNamespace(converged=converged, feasible=feasible, min_vm_pu=min_vm, max_vm_pu=max_vm,
                           max_line_loading_percent=line, max_trafo_loading_percent=trafo,
                           active_bottleneck="within limits" if feasible else "violation")


def _case(outcome, annual_cost, must_connect=0):
    cost = CostBreakdown(lv_line_cost=annual_cost, grid_crf=1.0,
                         loss_annual_cost=0.0 if outcome.converged else float("nan"))
    return SimpleNamespace(feasible=outcome.feasible, outcome_design=outcome, cost=cost,
                           must_connect_violations=must_connect)


def test_violation_severity_is_relative_exceedance():
    assert violation_severity(_outcome(), LIMITS) == 0.0
    # 0.876 pu against a 0.90 floor uses 124 % of the 0.10 pu allowance -> 0.24
    assert abs(violation_severity(_outcome(min_vm=0.876), LIMITS) - 0.24) < 1e-9
    # 124 % line loading against 100 % -> 0.24
    assert abs(violation_severity(_outcome(line=124.0), LIMITS) - 0.24) < 1e-9
    assert math.isinf(violation_severity(_outcome(converged=False), LIMITS))


def test_feasible_lowest_cost_wins():
    cases = {"A": _case(_outcome(), 100.0), "B": _case(_outcome(), 80.0),
             "C": _case(_outcome(min_vm=0.85), 10.0)}
    rec, note, ok = recommend(cases, LIMITS)
    assert (rec, ok) == ("B", True)
    assert "Lowest-cost feasible" in note


def test_diverged_network_is_never_the_least_infeasible():
    """The realistic_ssa failure mode: a diverged Full LV looked cheapest because its losses were 0."""
    cases = {"A_full_LV": _case(_outcome(converged=False), 1.0),           # 'cheap' only because broken
             "C_MVLV": _case(_outcome(min_vm=0.876), 1000.0)}
    rec, note, ok = recommend(cases, LIMITS)
    assert rec == "C_MVLV" and ok is False
    assert "NOT buildable" in note
    assert math.isnan(cases["A_full_LV"].cost.total_annual_cost)


def test_least_infeasible_prefers_smaller_violation_over_lower_cost():
    cases = {"X": _case(_outcome(min_vm=0.80), 10.0), "Y": _case(_outcome(min_vm=0.89), 500.0)}
    assert recommend(cases, LIMITS)[0] == "Y"


def test_must_connect_violation_ranks_below_a_pure_electrical_violation():
    cases = {"X": _case(_outcome(min_vm=0.85), 10.0, must_connect=2),
             "Y": _case(_outcome(min_vm=0.85), 500.0)}
    assert recommend(cases, LIMITS)[0] == "Y"
