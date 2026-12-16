"""Print the screener-vs-IEEE European LV Test Feeder validation report.

Run:  python scripts/validate_ieee_european_lv.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.electrical.benchmark_feeders import IEEE_EUROPEAN_LV_SCENARIOS, compare_with_ieee_european_lv

print("IEEE PES European LV Test Feeder — screener validation")
print("(1) model construction: screener rebuild vs the same IEEE network solved directly, balanced loads")
print("(2) balanced-model limitation: balanced drop vs worst-phase drop of the unbalanced 3-phase power flow\n")
header = (f"{'scenario':14s} {'load kW':>8s} {'max|dV| pu':>11s} {'min V scr':>10s} {'min V ref':>10s} "
          f"{'loss scr kW':>12s} {'loss ref kW':>12s} {'drop bal %':>10s} {'drop 3ph %':>10s} {'ratio':>6s}")
print(header)
print("-" * len(header))
for s in IEEE_EUROPEAN_LV_SCENARIOS:
    c = compare_with_ieee_european_lv(s)
    print(f"{s:14s} {c.total_load_kw:8.2f} {c.max_abs_dv_pu:11.2e} {c.min_vm_screener_pu:10.5f} "
          f"{c.min_vm_reference_pu:10.5f} {c.losses_screener_kw:12.4f} {c.losses_reference_kw:12.4f} "
          f"{100 * c.balanced_max_drop_pu:10.3f} {100 * c.unbalanced_max_drop_pu:10.3f} {c.unbalance_drop_ratio:6.2f}")
