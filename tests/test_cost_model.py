"""Typical-year cost model: annualisation (CRF), annual running costs, avoided-cost gate."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pandas as pd

from core.economics.annualization import annualized_capex, capital_recovery_factor, standalone_annual_cost
from core.economics import cost_model as cm
from core.workflow.mvp_runner import _avoided_lv_cost


def test_crf_matches_closed_form():
    # r(1+r)^n / ((1+r)^n - 1) at r=10 %, n=10 -> 0.162745
    assert abs(capital_recovery_factor(0.10, 10) - 0.162745) < 1e-6


def test_crf_zero_rate_is_straight_line():
    assert capital_recovery_factor(0.0, 20) == 1.0 / 20


def test_crf_repays_the_capital():
    # The PV of n annual CRF payments equals the original capital (1 unit).
    r, n = 0.08, 25
    crf = capital_recovery_factor(r, n)
    pv = sum(crf / (1 + r) ** t for t in range(1, n + 1))
    assert abs(pv - 1.0) < 1e-9
    assert abs(annualized_capex(1000.0, r, n) - 1000.0 * crf) < 1e-9


def test_standalone_annual_cost_is_annualised_capex_plus_om():
    pkg = {"capex": 700.0, "lifetime_years": 8, "annual_om_fraction": 0.04}
    expected = 700.0 * capital_recovery_factor(0.08, 8) + 0.04 * 700.0
    assert abs(standalone_annual_cost(pkg, 0.08) - expected) < 1e-9


def test_cost_breakdown_totals():
    c = cm.CostBreakdown(lv_line_cost=1000, mv_line_cost=500, pole_cost=300, transformer_cost=2000,
                         connection_metering_cost=400, grid_crf=0.1, standalone_annual_cost=600,
                         loss_annual_cost=250, generation_annual_cost=1500)
    assert c.grid_capex == 1000 + 500 + 300 + 2000 + 400
    assert abs(c.grid_annualized_capex - 0.1 * c.grid_capex) < 1e-9
    assert abs(c.total_annual_cost - (c.grid_annualized_capex + 600 + 250 + 1500)) < 1e-9


def test_unknown_losses_make_the_total_unknown_not_cheaper():
    """C1: a diverged network has unknown losses (NaN) — never priced as zero."""
    params = {"loss_load_factor": 0.3, "loss_value_per_kwh": 0.2}
    assert math.isnan(cm.loss_annual_cost(float("nan"), params))
    c = cm.CostBreakdown(lv_line_cost=1000, grid_crf=0.1, loss_annual_cost=float("nan"))
    assert math.isnan(c.total_annual_cost)


def test_generation_annual_cost_is_lcoe_times_grid_energy():
    params = {"generation_lcoe_per_kwh": 0.25}
    assert cm.generation_annual_cost(10000.0, params) == 0.25 * 10000.0
    assert cm.generation_annual_cost(10000.0, {"generation_lcoe_per_kwh": 0.0}) == 0.0
    assert cm.generation_annual_cost(0.0, params) == 0.0


def test_loss_annual_cost_scales_design_peak_losses_to_a_year():
    params = {"loss_load_factor": 0.3, "loss_value_per_kwh": 0.2}
    assert abs(cm.loss_annual_cost(5.0, params) - 5.0 * 8760 * 0.3 * 0.2) < 1e-9


def test_line_cost_uses_length_and_civil_multiplier():
    cond = {"L0": {"cost_per_m": 10.0}}
    length = {"L0": 100.0}
    assert cm.line_cost(cond, length, 1.2) == 100.0 * 10.0 * 1.2


def test_avoided_lv_cost_includes_service_drops_and_losses():
    params = {
        "lv_connection_cost_per_customer": 100.0,
        "metering_protection_cost_per_customer": 50.0,
        "pole_cost": 120.0,
        "civil_logistics_multiplier": 1.2,
        "loss_load_factor": 0.3,
        "loss_value_per_kwh": 0.2,
        "generation_lcoe_per_kwh": 0.25,
        "discount_rate": 0.08,
        "grid_asset_lifetime_years": 25,
    }
    # Service drops are precomputed onto the candidate (metadata["service_drop_m"]); all poles in
    # the subtree are avoided (the boundary pole is upstream of the subtree, so it is not counted).
    cluster = SimpleNamespace(
        customer_ids=["C1", "C2"],
        n_customers=2,
        pole_ids=[1, 2, 3],
        branch_cost=100.0,
        branch_losses_kw=1.0,
        metadata={"service_drop_m": 30.0},
    )
    crf = cm.grid_crf(params)
    ctx = {
        "lv_conductors": pd.DataFrame(
            [
                {"conductor_id": "small", "rank": 1, "cost_per_m": 2.0},
                {"conductor_id": "large", "rank": 2, "cost_per_m": 5.0},
            ]
        ),
        "params": params,
        "annual_kwh_by_id": {"C1": 1000.0, "C2": 500.0},
        "grid_crf": crf,
        "discount": float(params["discount_rate"]),
    }

    capex = (
        100.0  # branch cost (internal lines + entry edge)
        + 30.0 * 2.0 * 1.2  # service drops with cheapest LV conductor
        + 2 * (100.0 + 50.0)  # connection and metering
        + 3 * 120.0 * 1.2  # all subtree poles avoided
    )
    expected = (capex * crf
                + cm.generation_annual_cost(1500.0, params)  # avoided grid generation for C1 + C2
                + cm.loss_annual_cost(1.0, params))
    assert abs(_avoided_lv_cost(cluster, ctx) - expected) < 1e-9
