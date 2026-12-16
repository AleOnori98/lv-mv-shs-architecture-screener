"""Example projects: Mafa is the featured, self-contained case study."""
from __future__ import annotations

from core.io import example_data
from core.io.input_schemas import ENGINEERING_PARAMETER_DEFAULTS


def test_mafa_is_featured_and_listed_first():
    keys = list(example_data.discover_example_datasets())
    assert keys[0] == example_data.FEATURED_DATASET == "mafa"


def test_mafa_case_study_is_self_contained():
    inp = example_data.load_example_inputs("mafa")
    assert len(inp["customers"]) == 240
    assert inp["roads"] is not None and len(inp["roads"]) > 0
    assert inp["readme"] and "Mafa" in inp["readme"]
    eng = inp["engineering"]
    assert set(eng) == set(ENGINEERING_PARAMETER_DEFAULTS) and isinstance(eng["max_users_per_pole"], int)
    cp = inp["cost_parameters"]
    assert cp["generation_lcoe_per_kwh"] == 0.25 and cp["clustering_criterion"] == "voltage_cap"


def test_legacy_alias_still_loads_mafa():
    assert len(example_data.load_example_inputs("mafa case study")["customers"]) == 240


def test_projects_without_engineering_file_get_defaults():
    inp = example_data.load_example_inputs("mvp")
    assert inp["engineering"] == ENGINEERING_PARAMETER_DEFAULTS
