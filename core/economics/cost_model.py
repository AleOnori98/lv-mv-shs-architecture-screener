"""Typical-year cost of a candidate architecture.

Grid investments are reported as CAPEX (for transparency) and enter the comparison as an
equivalent annual cost: ``grid_capex * CRF(discount_rate, grid_asset_lifetime_years)``.
Generation, losses and stand-alone systems are annual costs of the same representative year.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict

from .annualization import capital_recovery_factor

HOURS_PER_YEAR = 8760.0


@dataclass
class CostBreakdown:
    # One-off grid investments (CAPEX, MU).
    lv_line_cost: float = 0.0
    mv_line_cost: float = 0.0
    pole_cost: float = 0.0
    transformer_cost: float = 0.0
    connection_metering_cost: float = 0.0
    # CRF used to annualise the grid CAPEX.
    grid_crf: float = 0.0
    # Annual costs of the typical year (MU/yr).
    standalone_annual_cost: float = 0.0
    loss_annual_cost: float = 0.0          # NaN when the power flow did not converge (unknown)
    generation_annual_cost: float = 0.0

    @property
    def grid_capex(self) -> float:
        return self.lv_line_cost + self.mv_line_cost + self.pole_cost + self.transformer_cost + self.connection_metering_cost

    @property
    def grid_annualized_capex(self) -> float:
        return self.grid_capex * self.grid_crf

    @property
    def total_annual_cost(self) -> float:
        """Equivalent annual cost of the candidate (NaN if its losses are unknown)."""
        return self.grid_annualized_capex + self.standalone_annual_cost + self.loss_annual_cost + self.generation_annual_cost


def grid_crf(cost_params: Dict[str, Any]) -> float:
    return capital_recovery_factor(float(cost_params["discount_rate"]), float(cost_params["grid_asset_lifetime_years"]))


def line_cost(conductor_by_line: Dict[str, Dict[str, Any]], length_by_line: Dict[str, float], civil_multiplier: float) -> float:
    total = 0.0
    for lid, cond in conductor_by_line.items():
        length_m = float(length_by_line.get(lid, 0.0))
        total += length_m * float(cond["cost_per_m"])
    return total * float(civil_multiplier)


def pole_capex(n_poles: int, pole_cost: float, civil_multiplier: float) -> float:
    return float(n_poles) * float(pole_cost) * float(civil_multiplier)


def connection_capex(n_grid_customers: int, cost_params: Dict[str, float]) -> float:
    per = float(cost_params["lv_connection_cost_per_customer"]) + float(cost_params["metering_protection_cost_per_customer"])
    return float(n_grid_customers) * per


def transformer_capex(transformers: list[Dict[str, Any]]) -> float:
    total = 0.0
    for tx in transformers:
        total += float(tx["cost_fixed"]) + float(tx["cost_per_kva"]) * float(tx["sn_kva"])
    return total


def generation_annual_cost(annual_kwh_total: float, cost_params: Dict[str, float]) -> float:
    """Annual mini-grid generation cost for the grid-served energy of the typical year.

    ``annual_kwh_total`` is the sum of ``annual_kwh`` over grid customers, priced at
    ``generation_lcoe_per_kwh``. Stand-alone customers are excluded — their generation is
    inside the SHS package cost — so grid and stand-alone are compared on the same footing.
    """
    lcoe = float(cost_params.get("generation_lcoe_per_kwh", 0.0) or 0.0)
    kwh = float(annual_kwh_total or 0.0)
    if lcoe <= 0.0 or kwh <= 0.0:
        return 0.0
    return lcoe * kwh


def loss_annual_cost(losses_kw: float, cost_params: Dict[str, float]) -> float:
    """Annual cost of network losses: design-peak losses scaled to a year by the loss load factor.

    Returns NaN when ``losses_kw`` is NaN (power flow did not converge): the losses of a
    collapsed network are *unknown*, never zero, so such a candidate cannot look cheap.
    """
    if losses_kw is None or (isinstance(losses_kw, float) and math.isnan(losses_kw)):
        return float("nan")
    annual_kwh = float(losses_kw) * HOURS_PER_YEAR * float(cost_params["loss_load_factor"])
    return annual_kwh * float(cost_params["loss_value_per_kwh"])
