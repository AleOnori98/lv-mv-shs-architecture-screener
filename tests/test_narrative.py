"""Plain-language explanations shown on the results page."""
from __future__ import annotations

from types import SimpleNamespace

from core.viz.narrative import fmt_money, option_card, option_status, recommendation_summary

LIMITS = {"voltage_min_pu": 0.90, "voltage_max_pu": 1.05,
          "max_line_loading_percent": 100.0, "max_transformer_loading_percent": 100.0}


def _case(converged=True, min_vm=0.95, max_vm=1.0, line=50.0, trafo=0.0, must=0):
    o = SimpleNamespace(converged=converged, min_vm_pu=min_vm, max_vm_pu=max_vm,
                        max_line_loading_percent=line, max_trafo_loading_percent=trafo)
    return SimpleNamespace(outcome_design=o, must_connect_violations=must, candidate_id="C_MVLV",
                           cost=SimpleNamespace(total_annual_cost=1000.0), n_grid_customers=10,
                           n_standalone_customers=2, n_transformers=1)


def test_fmt_money():
    assert fmt_money(163082) == "163.1 k/yr"
    assert fmt_money(1_250_000) == "1.25 M/yr"
    assert fmt_money(float("nan")) == "unknown"


def test_option_status_explains_each_failure_in_plain_words():
    assert option_status(_case(), LIMITS)[0] == "ok"
    level, text = option_status(_case(converged=False), LIMITS)
    assert level == "fail" and "collapses" in text
    level, text = option_status(_case(min_vm=0.876), LIMITS)
    assert level == "fail" and "voltage too low" in text and "0.876" in text
    assert "overloaded" in option_status(_case(line=130.0), LIMITS)[1]
    assert "priority customer" in option_status(_case(must=2), LIMITS)[1]


def test_option_card_fields():
    card = option_card(_case(), LIMITS, recommended="C_MVLV")
    assert card["label"].startswith("⭐ C")
    assert card["works"] and card["grid"] == 10 and card["shs"] == 2 and card["min_voltage"] == 0.95


def test_recommendation_summary_on_a_real_run(mvp):
    lines = recommendation_summary(mvp)
    assert lines and "cheapest option that works" in lines[0]
    assert any("customers on the mini-grid" in line for line in lines)
