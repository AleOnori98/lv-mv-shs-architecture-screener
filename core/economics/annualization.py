"""Typical-year annualisation helpers and the stand-alone (SHS) annual cost.

The screener designs for ONE representative year (no demand growth, no planning horizon).
Every investment is converted into an **equivalent annual cost** with the capital recovery
factor, i.e. it is "paid off like a mortgage" over its own economic lifetime:

    CRF(r, n) = r (1 + r)^n / ((1 + r)^n - 1)          (= 1/n when r <= 0)
    annual cost of an asset = capex * CRF(r, lifetime)

Running costs (O&M, generation, losses) are already annual, so grid and stand-alone options
are compared on the same yearly footing.
"""
from __future__ import annotations

from typing import Any, Dict


def capital_recovery_factor(rate: float, years: float) -> float:
    """Annual payment that repays 1 unit of capital over ``years`` at discount ``rate``."""
    r = float(rate)
    n = max(float(years), 1.0)
    if r <= 0:
        return 1.0 / n
    growth = (1.0 + r) ** n
    return r * growth / (growth - 1.0)


def annualized_capex(capex: float, rate: float, lifetime_years: float) -> float:
    """Equivalent annual cost of a one-off investment over its economic lifetime."""
    return float(capex) * capital_recovery_factor(rate, lifetime_years)


def standalone_annual_cost(package: Dict[str, Any], discount_rate: float) -> float:
    """Typical-year cost of one SHS package = capex * CRF(r, lifetime) + annual O&M.

    The package is re-purchased at the end of each lifetime, which the CRF already captures,
    so there are no separate replacement or salvage terms.
    """
    capex = float(package["capex"])
    life = max(float(package.get("lifetime_years", 8) or 8), 1.0)
    om_annual = float(package.get("annual_om_fraction", 0.03)) * capex
    return annualized_capex(capex, discount_rate, life) + om_annual
