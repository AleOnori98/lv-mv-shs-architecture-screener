"""Entry point: ``streamlit run app.py``.

Three pages: Home, Plan a village (the full workflow) and IEEE standards & validation.
"""
from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="Mini-Grid Screener", page_icon="⚡", layout="wide",
                   initial_sidebar_state="expanded")

pages = st.navigation([
    st.Page("ui/home.py", title="Home", icon="🏠", default=True),
    st.Page("ui/planner.py", title="Plan a village", icon="⚡"),
    st.Page("ui/standards.py", title="IEEE standards & validation", icon="📐"),
])
pages.run()
