"""Standards and benchmarks the screener relates to — one catalogue shared by the page and the docs.

``status`` says how each one is used today:
  * ``Validated``  — the screener is tested against it (see ``tests/``);
  * ``Applied``    — its limits or method are built into the model;
  * ``Aligned``    — the screener follows the same practice in a simplified form;
  * ``Reference``  — guidance for the method or the inputs, not checked in code;
  * ``Planned``    — a natural next step, not implemented yet;
  * ``Out of scope`` — relevant to the real project, deliberately not modelled.

Titles are abbreviated. Check the current edition of each document on IEEE Xplore (or the issuing
body) before citing it.
"""
from __future__ import annotations

from typing import Dict, List

import pandas as pd

STATUS_ORDER = ("Validated", "Applied", "Aligned", "Reference", "Planned", "Out of scope")

STANDARDS: List[Dict[str, str]] = [
    {
        "id": "IEEE PES European LV Test Feeder",
        "body": "IEEE PES Distribution Test Feeders",
        "topic": "Benchmark 0.416 kV radial network: 906 buses, 905 lines, 55 single-phase homes",
        "use": "The screener rebuilds it through its own inputs and matches every bus voltage to within "
               "1e-5 pu; the balanced simplification is measured against a 3-phase unbalanced solution.",
        "status": "Validated",
        "where": "core/electrical/benchmark_feeders.py · tests/test_ieee_european_lv_feeder.py",
    },
    {
        "id": "IEEE Std 3002.2",
        "body": "IEEE",
        "topic": "Recommended practice for load-flow studies",
        "use": "Balanced steady-state load flow at the design peak plus a coincident-peak stress case; "
               "every option is checked against voltage and thermal limits.",
        "status": "Aligned",
        "where": "core/electrical/validation.py",
    },
    {
        "id": "EN 50160 / IEC 60038",
        "body": "CENELEC / IEC (not IEEE)",
        "topic": "Supply voltage characteristics and standard voltages",
        "use": "The ±10 % steady-state voltage band behind the default 0.90 pu minimum.",
        "status": "Applied",
        "where": "voltage_min_pu / voltage_max_pu",
    },
    {
        "id": "IEEE Std 2030.9",
        "body": "IEEE",
        "topic": "Recommended practice for the planning and design of microgrids",
        "use": "Reference for the planning sequence: demand → topology → sizing → validation → "
               "economic comparison of alternatives.",
        "status": "Reference",
        "where": "docs/WORKFLOW.md",
    },
    {
        "id": "IEEE Std 1547.4",
        "body": "IEEE",
        "topic": "Guide for design and operation of distributed-resource island systems",
        "use": "Reference for an isolated mini-grid fed by one plant (the screener's single source).",
        "status": "Reference",
        "where": "source.csv / source_vm_pu",
    },
    {
        "id": "IEEE Std 1562 · IEEE Std 1013",
        "body": "IEEE",
        "topic": "Sizing of PV arrays and batteries for stand-alone PV systems",
        "use": "Guidance for building the solar-home-system package catalogue (peak, energy, lifetime).",
        "status": "Reference",
        "where": "standalone_packages.csv",
    },
    {
        "id": "IEEE Std 1366",
        "body": "IEEE",
        "topic": "Distribution reliability indices (SAIFI, SAIDI, energy not supplied)",
        "use": "Radial trees lose every customer downstream of a fault; scoring each option by the "
               "customers exposed per line outage would add reliability to the comparison.",
        "status": "Planned",
        "where": "—",
    },
    {
        "id": "IEEE Std 1547",
        "body": "IEEE",
        "topic": "Interconnection and interoperability of distributed energy resources",
        "use": "Inverter interconnection, voltage regulation and protection of the PV plant — "
               "project-design detail beyond a screening study.",
        "status": "Out of scope",
        "where": "—",
    },
]


def standards_table() -> pd.DataFrame:
    """The catalogue as a table, ordered by status (validated first)."""
    df = pd.DataFrame(STANDARDS)
    df["_order"] = df["status"].map({s: i for i, s in enumerate(STATUS_ORDER)})
    return df.sort_values(["_order", "id"]).drop(columns="_order").reset_index(drop=True)
