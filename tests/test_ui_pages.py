"""Streamlit pages run headless (streamlit.testing.v1.AppTest) without errors."""
from __future__ import annotations

from pathlib import Path

import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
ROOT = Path(__file__).resolve().parent.parent


def test_home_via_navigation():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception
    assert "Mini-Grid Screener" in at.title[0].value


def test_planner_runs_and_explains_the_result():
    at = AppTest.from_file(str(ROOT / "ui" / "planner.py"), default_timeout=600).run()
    assert not at.exception
    sb = at.sidebar.selectbox[0]
    assert sb.value == "mafa"                          # the featured case study is preselected
    sb.set_value("mvp").run()                          # small project keeps the test fast
    at.sidebar.button[0].click().run()
    assert not at.exception
    assert any("Recommended:" in s.value for s in at.success)
    assert any("cheapest option that works" in m.value for m in at.markdown)
    at.radio(key="detail_option").set_value("C_MVLV").run()
    assert not at.exception


def test_standards_page_lists_the_catalogue():
    at = AppTest.from_file(str(ROOT / "ui" / "standards.py"), default_timeout=60).run()
    assert not at.exception
    assert any("IEEE Std 1366" in m.value for m in at.markdown)
