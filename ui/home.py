"""Home: what the tool does, how to use it in three steps, and the featured case study."""
from __future__ import annotations

import streamlit as st

from core.viz.narrative import OPTIONS, option_label

st.title("⚡ LV/MV + Stand-alone Mini-Grid Screener")
st.markdown(
    "For a rural settlement, this tool designs and compares **four ways to bring electricity** and "
    "recommends the **cheapest one that works electrically**. Every option gets a real network "
    "layout (poles, lines, transformers), is checked with a power-flow simulation, and is costed for "
    "**one typical year**."
)

st.markdown("#### The four options")
cols = st.columns(4)
for col, cid in zip(cols, OPTIONS):
    with col.container(border=True):
        st.markdown(f"**{option_label(cid)}**")
        st.caption(OPTIONS[cid]["what"])

st.markdown("#### How to use it")
s1, s2, s3 = st.columns(3)
with s1.container(border=True):
    st.markdown("**1 · Pick a project**")
    st.caption("Open *Plan a village*. The Mafa (Nigeria) case study is preselected; you can also upload "
               "your own CSV files.")
with s2.container(border=True):
    st.markdown("**2 · Check the key assumptions**")
    st.caption("Generation cost, discount rate, coincidence factor and voltage limit are in the sidebar. "
               "Everything else is under *Advanced settings*.")
with s3.container(border=True):
    st.markdown("**3 · Run and read**")
    st.caption("Press *Run analysis*: the recommendation is explained in plain words, with a card per option, "
               "maps and downloads.")

st.page_link("ui/planner.py", label="Start: plan a village →", icon="⚡")

with st.container(border=True):
    st.markdown("**⭐ Featured case study — Mafa, Nigeria**")
    st.caption("240 surveyed customers, two hospitals, OpenStreetMap roads. A single low-voltage network "
               "collapses; an 11 kV backbone with transformer zones works, and moving costly end branches to "
               "solar home systems saves a further ~10 % per year.")

st.page_link("ui/standards.py", label="IEEE standards & validation →", icon="📐")

st.divider()
st.caption(
    "A screening tool, not a detailed design: balanced three-phase power flow · single plant · heuristic "
    "layout and transformer placement · branch-level solar decisions · typical-year demand (no growth) · "
    "flat generation cost per kWh · illustrative unit costs. "
    "Politecnico di Milano — Alessandro Onori."
)
