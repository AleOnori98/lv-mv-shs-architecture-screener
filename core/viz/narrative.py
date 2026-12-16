"""Plain-language explanations of a run, for the results page.

Everything here turns workflow objects (``MVPResult`` / ``CaseResult``) into short sentences a
non-specialist can read: what each option is, whether it works and why not, and why the
recommended option wins. No Streamlit import, so it is unit-testable.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

OPTIONS: Dict[str, Dict[str, str]] = {
    "A_full_LV": {"letter": "A", "name": "Full LV",
                  "what": "One low-voltage (0.4 kV) network connects every customer."},
    "B_LV_plus_standalone": {"letter": "B", "name": "LV + Stand-alone",
                             "what": "Low-voltage network, but costly end branches get solar home systems."},
    "C_MVLV": {"letter": "C", "name": "MV/LV zones",
               "what": "An 11 kV backbone feeds several transformer zones, each with its own LV network."},
    "D_MVLV_plus_standalone": {"letter": "D", "name": "MV/LV + Stand-alone",
                               "what": "MV/LV zones, with costly end branches moved to solar home systems."},
}


def option_label(candidate_id: str, *, star: bool = False) -> str:
    o = OPTIONS.get(candidate_id, {"letter": "?", "name": candidate_id})
    return f"{'⭐ ' if star else ''}{o['letter']} · {o['name']}"


def _finite(x: Any) -> bool:
    try:
        return x is not None and math.isfinite(float(x))
    except (TypeError, ValueError):
        return False


def fmt_money(x: Any, suffix: str = "/yr") -> str:
    """12,345 → '12.3 k/yr'; NaN → 'unknown'."""
    if not _finite(x):
        return "unknown"
    x = float(x)
    if abs(x) >= 1e6:
        return f"{x / 1e6:,.2f} M{suffix}"
    if abs(x) >= 1e3:
        return f"{x / 1e3:,.1f} k{suffix}"
    return f"{x:,.0f}{suffix}"


def option_status(case, constraints: Dict[str, float]) -> Tuple[str, str]:
    """``(level, sentence)`` with level ``ok`` / ``fail``: does this option work, and if not, why."""
    o = case.outcome_design
    if getattr(case, "must_connect_violations", 0):
        n = case.must_connect_violations
        return "fail", f"Leaves {n} priority customer{'s' if n > 1 else ''} (e.g. clinic, school) without the grid."
    if o is None:
        return "fail", "Not built: no customer is left on the grid."
    if not o.converged:
        return "fail", ("The network cannot carry the load: the power flow collapses "
                        "(too much demand over too long low-voltage lines).")
    v_min, v_max = float(constraints["voltage_min_pu"]), float(constraints["voltage_max_pu"])
    ll, tl = float(constraints["max_line_loading_percent"]), float(constraints["max_transformer_loading_percent"])
    problems: List[str] = []
    if o.min_vm_pu < v_min:
        problems.append(f"voltage too low at the far end ({o.min_vm_pu:.3f} pu, limit {v_min:.2f})")
    if o.max_vm_pu > v_max:
        problems.append(f"voltage too high ({o.max_vm_pu:.3f} pu, limit {v_max:.2f})")
    if o.max_line_loading_percent > ll:
        problems.append(f"a line is overloaded ({o.max_line_loading_percent:.0f} % of its rating)")
    if _finite(o.max_trafo_loading_percent) and o.max_trafo_loading_percent > tl:
        problems.append(f"a transformer is overloaded ({o.max_trafo_loading_percent:.0f} % of its rating)")
    if problems:
        return "fail", "Breaks a limit: " + "; ".join(problems) + "."
    parts = [f"lowest voltage {o.min_vm_pu:.3f} pu"]
    if _finite(o.max_line_loading_percent):
        parts.append(f"busiest line at {o.max_line_loading_percent:.0f} %")
    return "ok", "Works within all limits (" + ", ".join(parts) + ")."


def _structure(case) -> str:
    bits = [f"{case.n_grid_customers} customers on the mini-grid"]
    if case.n_transformers:
        bits.append(f"through {case.n_transformers} transformer zone{'s' if case.n_transformers > 1 else ''}")
    if case.n_standalone_customers:
        bits.append(f"and {case.n_standalone_customers} on solar home systems")
    return " ".join(bits)


def recommendation_summary(result) -> List[str]:
    """Bullet points (markdown) explaining the outcome of a run."""
    cases = result.cases
    constraints = (result.inputs or {}).get("params", {})
    rec_id = result.recommended
    rec = cases[rec_id]
    n_cust = rec.n_grid_customers + rec.n_standalone_customers
    out: List[str] = []

    if not result.any_feasible:
        out.append(f"**No option works with the current limits.** The least-bad one is "
                   f"**{option_label(rec_id)}**: {option_status(rec, constraints)[1]}")
        out.append("Try relaxing the voltage limit, adding larger conductors or transformers to the "
                   "catalogues, or allowing more transformers.")
        return out

    total = rec.cost.total_annual_cost
    per = f" ({fmt_money(total / n_cust, '/yr per customer')})" if n_cust and _finite(total) else ""
    out.append(f"**{option_label(rec_id)}** is the cheapest option that works: **{fmt_money(total)}**{per}.")
    out.append(f"It serves {_structure(rec)}.")

    others = sorted((k for k, c in cases.items() if c.feasible and k != rec_id),
                    key=lambda k: cases[k].cost.total_annual_cost)
    if others:
        nxt = cases[others[0]]
        gap = nxt.cost.total_annual_cost - total
        if _finite(gap) and nxt.cost.total_annual_cost > 0:
            out.append(f"The next best working option, {option_label(others[0])}, costs {fmt_money(gap)} more "
                       f"({100 * gap / nxt.cost.total_annual_cost:.0f} % above).")

    broken = [k for k, c in cases.items() if not c.feasible]
    if broken:
        names = ", ".join(option_label(k) for k in broken)
        reasons = {option_status(cases[k], constraints)[1] for k in broken}
        why = reasons.pop() if len(reasons) == 1 else "see each option below."
        out.append(f"{names} {'does' if len(broken) == 1 else 'do'} not work — {why[0].lower()}{why[1:]}")

    gen = rec.cost.generation_annual_cost
    if _finite(total) and total > 0 and gen > 0:
        share = 100 * gen / total
        if share >= 40:
            out.append(f"Electricity generation is {share:.0f} % of the annual cost, so the **generation cost "
                       f"per kWh** is the assumption that most influences the result.")

    s = rec.outcome_stress
    if s is not None:
        if not s.converged:
            out.append("If every customer peaked at the same moment the network would not cope — the design "
                       "relies on customers not all using power at once (coincidence factor).")
        elif not s.feasible:
            out.append(f"If every customer peaked at the same moment the lowest voltage would fall to "
                       f"{s.min_vm_pu:.2f} pu — the design relies on customers not all using power at once.")
        else:
            out.append("It stays within limits even if every customer peaks at the same moment.")
    return out


def option_card(case, constraints: Dict[str, float], recommended: Optional[str]) -> Dict[str, Any]:
    """Everything the compact comparison card of one option shows."""
    level, text = option_status(case, constraints)
    o = case.outcome_design
    return {
        "label": option_label(case.candidate_id, star=case.candidate_id == recommended),
        "what": OPTIONS.get(case.candidate_id, {}).get("what", ""),
        "works": level == "ok",
        "status": text,
        "annual_cost": case.cost.total_annual_cost,
        "grid": case.n_grid_customers,
        "shs": case.n_standalone_customers,
        "transformers": case.n_transformers,
        "min_voltage": o.min_vm_pu if (o is not None and o.converged) else None,
    }


GLOSSARY: Dict[str, str] = {
    "Works / feasible": "The power flow solves and every voltage, line and transformer stays within its limit "
                        "at the design peak.",
    "Annual cost": "Cost of one typical year: grid investments spread over their lifetime (like a loan "
                   "repayment) + electricity generation + network losses + solar home systems.",
    "Design peak": "The highest demand the network is sized for: the sum of all customers' peaks × the "
                   "coincidence factor (not everyone uses power at the same moment).",
    "Coincident-peak stress": "A tougher check where every customer peaks at once. Informative only — it does "
                              "not decide feasibility.",
    "SHS": "Solar home system: a stand-alone solar kit (panel + battery) instead of a grid connection.",
    "pu (per unit)": "Voltage as a fraction of its nominal value: 1.00 pu = nominal, 0.90 pu = 10 % below.",
    "MV/LV": "Medium voltage (11 kV) carries power over long distances; transformers step it down to low "
             "voltage (0.4 kV) for the homes.",
    "Leaf branch": "The end of a network branch: the stretch of line that only serves the customers beyond a "
                   "fork. These are the candidates for solar home systems.",
}
