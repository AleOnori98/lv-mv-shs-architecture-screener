"""Stand-alone eligibility and package selection per customer / cluster (typical year)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from .annualization import standalone_annual_cost


@dataclass
class StandaloneChoice:
    customer_id: str
    eligible: bool
    package_id: Optional[str]
    annual_cost: float
    reason: str


def choose_package_for_customer(row: pd.Series, packages: pd.DataFrame, *, discount_rate: float) -> StandaloneChoice:
    """Cheapest package (by annual cost) covering the customer's tier, peak and annual energy."""
    cid = str(row["customer_id"])
    if bool(row["must_connect_flag"]):
        return StandaloneChoice(cid, False, None, 0.0, "must_connect_flag=True")
    if not bool(row["can_be_standalone_flag"]):
        return StandaloneChoice(cid, False, None, 0.0, "can_be_standalone_flag=False")

    peak = float(row["peak_kw"])
    tier = int(row["demand_tier"])
    akwh = float(row["annual_kwh"])

    feasible = packages[
        (packages["service_tier"] >= tier)
        & (packages["max_peak_kw"] >= peak)
        & (packages["annual_kwh"] >= akwh)
    ].copy()
    if feasible.empty:
        return StandaloneChoice(cid, False, None, 0.0, "no package satisfies tier/peak/energy requirement")

    feasible["_cost"] = feasible.apply(lambda p: standalone_annual_cost(p.to_dict(), discount_rate), axis=1)
    best = feasible.sort_values("_cost").iloc[0]
    return StandaloneChoice(cid, True, str(best["package_id"]), float(best["_cost"]), "cheapest eligible package")


def cluster_standalone(customer_ids: List[str], customers_df: pd.DataFrame, packages: pd.DataFrame, *,
                       discount_rate: float) -> Dict[str, Any]:
    """Per-customer SHS selection for a cluster; eligible only if every customer is."""
    by_id = customers_df.set_index("customer_id")
    choices: List[StandaloneChoice] = []
    for cid in customer_ids:
        if cid not in by_id.index:
            continue
        row = pd.Series({**by_id.loc[cid].to_dict(), "customer_id": cid})
        choices.append(choose_package_for_customer(row, packages, discount_rate=discount_rate))
    eligible = bool(choices) and all(c.eligible for c in choices)
    total = sum(c.annual_cost for c in choices) if eligible else float("inf")
    blockers = [c.reason for c in choices if not c.eligible]
    return {
        "eligible": eligible,
        "total_annual_cost": total,
        "choices": choices,
        "n_customers": len(choices),
        "annual_cost_per_customer": (total / len(choices)) if (eligible and choices) else float("inf"),
        "blocking_reasons": sorted(set(blockers)),
    }
