# Model Reference — Parameters, Variables & Equations

Precise, component-by-component description of **what the current workflow actually computes**.
Every equation below is taken directly from the implementation; the source module is cited in
each section. Units: power in **kW / kVAr / kVA**, energy in **kWh**, length in **m**, voltage in
**kV** (per-unit `pu` where noted), currency in generic monetary units (MU).

> For a plain-language, step-by-step walkthrough of the same pipeline (what each stage does, the
> data passed between them, the loops and the infeasibility branches), see [`WORKFLOW.md`](WORKFLOW.md).

**Typical-year design.** The model designs and costs every architecture for **one representative
year**: each customer has one peak and one annual energy, there is **no demand growth** and **no
planning horizon**. Investments are converted to an **equivalent annual cost** with the capital
recovery factor, and the comparison metric is the **total annual cost** of the typical year.

Symbols used throughout:

| Symbol | Meaning |
|--------|---------|
| `r` | discount rate [-] (`discount_rate`) |
| `n_grid` | economic lifetime of grid assets [years] (`grid_asset_lifetime_years`) |
| `cf` | coincidence factor [-] (`coincidence_factor`) |
| `pf_i` | power factor of customer `i` (`power_factor`), clamped to `[0.5, 1.0]` |
| `P_i` | typical-year peak active power of customer `i` [kW] (`peak_kw`) |
| `E_i` | typical-year energy of customer `i` [kWh/yr] (`annual_kwh`) |
| `CRF(r,n)` | capital recovery factor = `r(1+r)^n / ((1+r)^n − 1)`, or `1/n` if `r ≤ 0` |

`CRF(r, n)` is the constant yearly payment that repays 1 MU of investment over `n` years at rate
`r` (a mortgage payment): `Σ_{t=1..n} CRF/(1+r)^t = 1`. Annualising an asset over its own lifetime
already includes its periodic replacement, so no separate replacement/salvage terms exist.

---

## 1. Global conventions

- **Balanced three-phase** steady-state power flow (pandapower `runpp`, flat init, no voltage angles).
- Loads are **peak snapshots** scaled by a coincidence factor — there is no time series in the power
  flow. Two snapshots are solved per candidate:
  - **design** (decides feasibility): `P_i · cf` (default `cf = 0.6`, the diversified peak);
  - **coincident-peak stress** (informational): `P_i · 1.0` (every customer at their peak at once).
- **Feasibility** is judged on the design snapshot only; the stress snapshot never gates.

---

## 2. Customer / load model
*Source: `core/electrical/pandapower_builder.py` (`_pq_kw`), `core/io/input_schemas.py`*

```
P_i,snap = P_i · cf_snap                    cf_snap = cf (design) | 1.0 (stress)
Q_i,snap = P_i,snap · tan(arccos(pf_i))     pf_i ∈ [0.5, 1.0]
P_pole   = Σ_{i ∈ pole} P_i,snap            Q_pole = Σ_{i ∈ pole} Q_i,snap
```

A pandapower `load` is created at each pole bus with `p_mw = P_pole/1000`, `q_mvar = Q_pole/1000`.
Poles with `P_pole ≤ 0` get no load element.

**Customer input fields & defaults** (`normalize_customers`):

| Field | Default if missing | Notes |
|-------|--------------------|-------|
| `peak_kw` | `0.3` | kW, typical-year peak (legacy alias `peak_kw_now`) |
| `annual_kwh` | `peak_kw · 8760 · 0.2` | load factor 0.2 (legacy alias `annual_kwh_now`) |
| `power_factor` | `0.90`, clipped `[0.5,1.0]` | |
| `demand_tier` | `2` | integer ≥ 0 |
| `priority_weight` | `1.0` | used by topology association ranking |
| `must_connect_flag` | `False` | forces grid service |
| `can_be_standalone_flag` | `True` for households; `False` for grid-priority types¹ | `must_connect ⇒ can_be_standalone=False` |

`growth_rate` and `future_connection_candidate` columns, if present, are dropped on load.

¹ Grid-priority types: `clinic, hospital, school, productive, water_pump`.
Accepted `customer_type`: `household, shop, productive, school, clinic, hospital, mosque, public_service, water_pump, other`.

---

## 3. Conductors & lines (LV and MV)
*Source: `pandapower_builder._add_line`, `core/electrical/conductor_sizing.py`, `input_schemas.normalize_conductors`*

Each catalogue conductor carries: `r_ohm_per_km`, `x_ohm_per_km`, `max_i_ka`, `cost_per_m`,
`phase_count` (default 3), `rank` (1 = cheapest/smallest; the catalogue is sorted by rank). A line is
a pandapower `create_line_from_parameters` element:

```
length_km     = max(length_m / 1000, 1e-4)
r_ohm_per_km  = conductor.r_ohm_per_km
x_ohm_per_km  = conductor.x_ohm_per_km
c_nf_per_km   = 0                       (shunt capacitance neglected)
max_i_ka      = conductor.max_i_ka      (thermal ampacity)
```

pandapower then computes per line: current `i_ka`, **`loading_percent = i_ka / max_i_ka · 100`**,
and active loss `pl_mw`.

### 3.1 Iterative conductor sizing
*Source: `conductor_sizing.size_conductors`, `critical_lv_lines`*

Goal: cheapest conductor assignment per line such that the network passes at the design peak.

1. Initialise every line at **rank 0** (cheapest).
2. Build the network (slack held at `slack_vm_pu`, see §6), run power flow.
3. If **feasible** → stop (success).
4. Else identify **critical lines**:
   - all **overloaded** lines (`loading_percent > max_line_loading_percent`), **plus**
   - every line on the **shortest path** (weighted by `length_m`) from the slack pole to each
     **undervoltage** bus (`vm_pu < voltage_min_pu`).
   - If no critical line can be isolated → **fallback: upgrade all lines**.
5. Upgrade each critical line by one rank (bounded by the largest available conductor).
6. Repeat until: feasible, or no larger conductor exists anywhere, or `max_iters = 8`.
7. **Early bail:** if the power flow fails to converge **2 iterations in a row** (voltage collapse,
   not fixable by reconductoring) the loop stops immediately.

Output: `conductor_by_line`, iteration count, `passed` flag, full per-iteration history.

---

## 4. Poles & service drops + topology engine
*Source: `core/topology/lv_topology.py` → reuses `core.distribution_service._run_low_voltage_core`*

The pole layout, customer→pole association and the LV backbone (MST) are produced by the **reused
legacy engine**. The MVP passes it these engineering parameters:

| Engine argument | MVP parameter | Meaning |
|-----------------|---------------|---------|
| `sampling_distance` | `road_pole_spacing_m` | spacing of candidate poles seeded along roads |
| `user_distance` | `max_user_connection_radius_m` | max customer→pole service-drop radius |
| `max_associations` | `max_users_per_pole` | max customers served by one pole |
| `max_pole_span_m` | `max_pole_span_m` | max LV span between two poles |
| `edge_weight_mode` | `"euclidean"` (fixed) | MST edge weighting (roads still seed pole positions) |

```
service_drop_m[i]  = distance( building_geometry_i , pole_xy[ pole(i) ] )      [projected CRS]
total_lv_length_m  = Σ edge.length_m
```

The **slack pole** = pole nearest to the source point (projected).

---

## 5. Transformers (MV/LV)
*Source: `core/topology/mvlv_service_zones.py` (sizing), `pandapower_builder.build_mvlv_net` (model)*

Catalogue fields: `sn_kva, vn_hv_kv, vn_lv_kv, vk_percent, vkr_percent, pfe_kw, i0_percent,
cost_fixed, cost_per_kva, max_loading_percent` (default 100), `rank`.

### 5.1 Zone apparent power (coincident)
Zoning and transformer sizing use the **coincident** typical-year peak (`cf = 1.0`), so transformers
are rated for every customer at peak at once, while the LV design power flow runs at the diversified
peak. This is conservative on purpose.
```
P_zone = Σ_{i ∈ zone} P_i
Q_zone = Σ_{i ∈ zone} P_i · tan(arccos(pf_i))
S_zone = sqrt( P_zone² + Q_zone² )        [kVA]
```

### 5.2 Zone transformer selection
```
target = S_zone · 1.2                      (sizing safety factor)
choose the smallest-rank transformer with:  sn_kva · max_loading_percent/100 ≥ target
if none qualifies → choose the largest available transformer
```

### 5.3 Plant step-up transformer
One LV→MV step-up at the plant, sized on the whole grid-served settlement:
`target = S_system · 1.2`, snapped up to the next catalogue size, or rounded up to the next 50 kVA
above the catalogue (a single project-procured unit may exceed the catalogue). Per-unit impedances are
inherited from the largest catalogue unit; `pfe_kw` scales with the rating. Its cost uses the same
`cost_fixed + cost_per_kva · sn_kva` formula.

### 5.4 pandapower model
`create_transformer_from_parameters` with `sn_mva = sn_kva/1000` and the catalogue impedances. The
zone transformer's LV bus is tied to the zone's slack pole by a closed bus–bus switch. Feasibility
requires transformer `loading_percent ≤ max_transformer_loading_percent`.

---

## 6. Source, slack & the MV/LV voltage budget
*Source: `pandapower_builder`, `mvp_runner._build_mvlv_at`*

- **Flat LV networks (A, B):** one `ext_grid` at the slack pole, `vm_pu = source_vm_pu` (default 1.0),
  `vn_kv = lv_voltage_kv` (0.4).
- **MV/LV networks (C, D):** a single `ext_grid` at `source_vm_pu` on the **plant LV bus**, an explicit
  **step-up transformer** to the MV backbone (`mv_voltage_kv`, 11 kV), MV lines, and a step-down
  transformer per zone. Exactly one slack exists; the MV layer is energised only through the step-up.

**Voltage budget.** The step-up, MV line and zone transformer drop the voltage *before* the LV network
starts, so the LV network may only use what is left of the allowance `1 − voltage_min_pu`. Each zone's
LV tree is therefore sized (§3.1) with its slack held at the voltage **actually delivered at its
transformer secondary**, `V_sec,z`, read from the solved integrated network:

```
V_sized,z ← source_vm_pu                       (first guess: no upstream drop)
size every zone's LV at V_sized,z
loop (at most 2·N_mv + 5 solves):
    solve the integrated MV/LV network at the design peak
    if feasible                                        → stop
    if converged and |V_sec,z − V_sized,z| > 0.002 pu for some zones
        → V_sized,z ← V_sec,z ; re-size those zones' LV ; repeat
    else if a larger MV conductor exists               → upgrade MV conductor one rank ; repeat
    else                                               → stop (infeasible)
```

The returned network, conductors and outcome always belong to the same (last solved) state. The
delivered secondary voltages and the voltages each zone was sized at are kept on the candidate
(`extra["zone_secondary_vm"]`, `extra["zone_sized_at_vm"]`) and logged (`voltage_budget` step).
Transformer tap changers are not modelled.

---

## 7. Power flow & feasibility
*Source: `core/electrical/validation.py`*

After `runpp`:

```
min_vm_pu = min(res_bus.vm_pu)      max_vm_pu = max(res_bus.vm_pu)
max_line_loading = max(res_line.loading_percent)
max_trafo_loading = max(res_trafo.loading_percent)
losses_kw   = (Σ res_line.pl_mw + Σ res_trafo.pl_mw) · 1000
losses_%    = 100 · losses_kw / total_load_kw
```

**Feasible** iff power flow **converged** AND all of:

```
min_vm_pu ≥ voltage_min_pu
max_vm_pu ≤ voltage_max_pu
max_line_loading ≤ max_line_loading_percent
max_trafo_loading ≤ max_transformer_loading_percent
```

Non-convergence ⇒ infeasible with bottleneck `"power flow did not converge"`, and all its metrics
(including `losses_kw`) are `NaN`. Otherwise the `active_bottleneck` lists every violated limit.

**Coincident-peak stress outcome** (`outcome_stress`): the same metrics on the coincident-peak snapshot
(`cf = 1.0`) on the network already sized for the design peak. Surfaced in the dashboard (comparison
columns `coincident_*`, a second headroom bar, the map's "coincident peak" scenario) but **informational
only**: it never changes which candidate is feasible or recommended.

---

## 8. SHS candidate detection — terminal subtrees (leaf branches)
*Source: `core/topology/subtree_candidates.py`, `core/topology/branch_detection.py`*

SHS candidates are the **terminal subtrees** of a rooted radial LV tree. The same builder serves the
Full-LV tree (Case B) and **each MV/LV zone's** LV tree (Case D).

**Terminal-subtree generation** (`terminal_subtrees`): root the pole graph at the slack pole; a
**fork** is any node with ≥ 2 children. For each fork `B` and each child `c`, the candidate subtree
is every pole at/below `c`, and the single edge `(B, c)` is its **entry edge**. The un-cuttable trunk
and the whole zone are **never** candidates; subtrees **nest** and form a **laminar** family (any two
are nested or disjoint); a pure chain with no fork yields no candidate.

Per-subtree metrics (`subtree_clusters`):

```
branch_edge_ids          = internal edges + entry edge
branch_length_m          = Σ edge.length_m over branch_edge_ids
branch_cost              = Σ edge.length_m · cost_per_m · civil_logistics_multiplier      (CAPEX)
branch_cost_per_customer = branch_cost / n_customers
service_drop_m           = Σ service-drop length of the subtree's customers
branch_losses_kw         = Σ design-peak line losses on branch_edge_ids
                           (Case B: from the Full-LV PF; zone candidates: 0)
min_voltage, max_line_loading = sliced from the solved PF when supplied (Case B); NaN for zones
uses_largest_conductor   = any branch line on the largest-rank LV conductor
peak_kw                  = Σ P_i          annual_kwh = Σ E_i
```

**Diagnostic flags only — these never gate selection** (`_score`): high `branch_cost_per_customer`,
undervoltage, largest-conductor use.

**Stand-alone precheck** (subtree level): `all(¬must_connect_flag) AND all(can_be_standalone_flag)`.

---

## 9. Stand-alone (solar) systems
*Source: `core/economics/standalone.py`, `core/economics/annualization.py`*

### 9.1 Eligibility (per customer)
```
must_connect_flag      = False
can_be_standalone_flag = True
∃ package with:  service_tier ≥ demand_tier
                 max_peak_kw  ≥ P_i
                 annual_kwh   ≥ E_i
```
A **candidate subtree** is stand-alone-eligible only if **every** customer in it is eligible.

### 9.2 Package annual cost
```
SHS_annual = capex · CRF(r, lifetime_years) + annual_om_fraction · capex
```
The cheapest eligible package (min `SHS_annual`) is chosen per customer; a subtree's stand-alone annual
cost = Σ per-customer `SHS_annual`. (A `replacement_fraction` column, if present, is ignored: the CRF over
the package lifetime already represents re-purchasing it at the end of each life.)

---

## 10. Cost model & candidate annual cost
*Source: `core/economics/cost_model.py`*

```
lv_line_capex         = ( Σ_lines length_m · cost_per_m ) · civil_logistics_multiplier
mv_line_capex         = ( Σ_mv-lines length_m · cost_per_m ) · civil_logistics_multiplier
pole_capex            = n_poles · pole_cost · civil_logistics_multiplier
transformer_capex     = Σ_tx ( cost_fixed + cost_per_kva · sn_kva )          (zones + step-up)
connection_metering   = n_grid_customers · ( lv_connection_cost_per_customer
                                             + metering_protection_cost_per_customer )
grid_capex            = lv_line + mv_line + pole + transformer + connection_metering

grid_annualized_capex = grid_capex · CRF(r, n_grid)
loss_annual_cost      = losses_kw(design) · 8760 · loss_load_factor · loss_value_per_kwh
generation_annual_cost= ( Σ_{grid customers} E_i ) · generation_lcoe_per_kwh
standalone_annual_cost= Σ_{SHS customers} SHS_annual

total_annual_cost     = grid_annualized_capex + generation_annual_cost
                      + loss_annual_cost + standalone_annual_cost
```

- `generation_annual_cost` prices the **mini-grid generation** of grid-served energy. Stand-alone
  customers are excluded (their generation is inside `SHS_annual`), so grid and stand-alone are compared
  on the same footing.
- If the design power flow **did not converge**, `losses_kw` is unknown, so `loss_annual_cost` and
  `total_annual_cost` are **NaN** — never zero. A broken network can therefore not look cheap.
- The cost table reports each grid CAPEX component, its annualised value (`*_annual = *_capex · CRF`),
  the CRF used, and the annual running costs.

### 10.1 Avoided grid cost & SHS selection (Cases B and D)
*Source: `mvp_runner._avoided_grid_cost`, `_avoided_lv_cost`, `_avoided_mvlv_subtree_cost`, `_select_standalone_clusters`*

Annual grid cost avoided if a candidate subtree's customers all move to stand-alone:

```
avoided_capex = branch_cost                                         (internal lines + entry edge)
              + service_drop_m · cheapest_LV_cost_per_m · civil_logistics_multiplier
              + connection_metering(n_subtree)
              + pole_capex(n_subtree_poles)       (ALL subtree poles; the boundary pole stays)
avoided       = avoided_capex · CRF(r, n_grid)
              + generation_annual_cost(Σ_{subtree} E_i)              (both screens)
              [ + loss_annual_cost(branch_losses_kw) ]               (LV screen only; unknown → 0)
```

- **LV screen** (`_avoided_lv_cost`, Case B) **includes** the branch losses from the Full-LV power flow.
- **MV/LV screen** (`_avoided_mvlv_subtree_cost`, Case D) **omits** losses **and** the zone transformer /
  MV service drop — those savings are credited only implicitly, when a zone empties completely and is not
  rebuilt (deliberately conservative).

**Selection** (purely economic + greedy):

```
eligible candidate  ⇔  stand-alone precheck passes AND every customer has a feasible package
decision            ⇔  SHS annual cost < avoided
order               = descending avoided cost; a customer already claimed by a selected (larger,
                      nested) subtree blocks any overlapping candidate → no double counting (laminar)
```

Service drops are priced with the cheapest LV conductor (a conservative proxy; they are not separate
pandapower lines). The §8 diagnostics never gate this decision.

---

## 11. MV/LV service-zone construction
*Source: `core/topology/mvlv_service_zones.py`, `mvp_runner._build_mvlv`, `_voltage_cap_search`*

Every criterion keeps each zone procurable (kVA cap):

```
max_zone_kva = max_t( sn_kva_t · max_loading_percent_t / 100 ) / 1.2       (largest TX, derated)
```

The transformer count is chosen by `clustering_criterion`:

- **`voltage_cap`** (default): spatial k-means into `k` zones (any zone over `max_zone_kva` is bisected).
  `k` starts at the number of complete-linkage clusters of diameter `seed_diameter_m` (default 2 km, capped
  at `max_transformers`). Each `k` is built and validated with the full §6 voltage-budget loop. If the
  seed is feasible the search backtracks to fewer zones while still feasible; otherwise it climbs until
  feasible or `max_transformers` is reached. Because the kVA split can add zones, the final count can
  exceed `k`.
- **`distance_cap`**: complete-linkage clusters of diameter ≤ `max_cluster_diameter_m`, then the kVA
  split; an error is raised if more than `max_transformers` zones result.
- **`capacity`**: legacy greedy farthest-first packing — seed = unassigned customer farthest from the
  source; grow by nearest customers within `max_lv_zone_radius_m`, `< max_zone_customers` members and
  `Σ|S| ≤ max_zone_kva`.

Each zone → transformer at the zone centroid (snapped to the nearest road); a local LV tree (engine);
MV trunk = pole tree over `{source} ∪ {transformers}`. LV conductors and the MV conductor are then
chosen by the §6 loop.

---

## 12. Candidate assembly & recommendation
*Source: `core/workflow/mvp_runner.py` (`run_simplified_mvp`, `recommend`, `violation_severity`)*

Orchestration order: **A** → **C** → LV SHS screen → **B** → MV/LV SHS screen → **D** (the two screens
are independent; D never reuses B's selection).

| Candidate | Construction |
|-----------|--------------|
| **A — Full LV** | all customers on one flat LV network, conductors sized (§3.1) |
| **B — LV + Stand-alone** | LV terminal-subtree screen (§8, §10.1): leaf branches moved off-grid where `SHS annual < avoided`; LV rebuilt + resized on the remainder |
| **C — MV/LV** | all grid customers partitioned into transformer zones (§11); per-zone LV + MV sized with the voltage budget (§6) |
| **D — MV/LV + Stand-alone** | its **own** per-zone terminal-subtree screen over Case C's zones; selected leaf branches removed and the remainder MV/LV-rebuilt (D = C if none selected) |

**Service-obligation checks** (per candidate):
```
must_connect_violations = | must_connect_customers − grid_customers |   ( > 0 ⇒ infeasible )
service_tier_violations = | all_customers − (grid ∪ standalone) |        ( reported )
```

**Recommendation:**
```
if any feasible:  recommended = argmin_{feasible} total_annual_cost
else:             recommended = least-infeasible, ranked lexicographically by
                    1. power flow diverged?            (converged first)
                    2. must_connect_violations > 0?    (none first)
                    3. violation_severity              (smallest first)
                    4. total_annual_cost               (NaN ranks last)
                  and reported as NOT buildable as designed (red banner in the page)

violation_severity = max(0, v_min − min_vm)/(1 − v_min) + max(0, max_vm − v_max)/(v_max − 1)
                   + max(0, line% − line_lim)/line_lim  + max(0, trafo% − trafo_lim)/trafo_lim
```
Each term is the relative exceedance of a limit (e.g. 0.876 pu against 0.90 uses 124 % of the 0.10 pu
allowance → 0.24; a line at 124 % of a 100 % limit → 0.24), so the terms are comparable.

---

## 13. Validation against the IEEE European LV Test Feeder
*Source: `core/electrical/benchmark_feeders.py`, `tests/test_ieee_european_lv_feeder.py`,
`scripts/validate_ieee_european_lv.py`*

The **IEEE PES European LV Test Feeder** (0.416 kV, 906 buses, 905 line segments, an 11/0.416 kV 800 kVA
transformer, 55 single-phase residential loads; official data bundled in pandapower) is used as a
benchmark. Both comparisons start at the transformer's LV busbar.

1. **Model construction (exact).** The feeder is translated into the screener's own inputs (poles = buses,
   edges = lines with their `r/x/max_i`, one customer per IEEE load with its total `P` and power factor,
   slack = LV busbar) and rebuilt with `build_lv_net`. It is compared with the same IEEE network solved
   directly by pandapower with the same balanced loads.
2. **Balanced-model limitation (characterisation).** The official feeder is also solved with a
   three-phase **unbalanced** power flow, and the largest voltage drop from the busbar (worst phase) is
   compared with the balanced drop.

Results (`python scripts/validate_ieee_european_lv.py`, pandapower 3.x):

| IEEE scenario | Load [kW] | max \|ΔV\| screener vs reference | Losses screener / reference [kW] | Max drop balanced | Max drop worst phase | Ratio |
|---|---|---|---|---|---|---|
| on-peak (09:26) | 57.4 | 7.3·10⁻⁶ pu | 0.885 / 0.885 | 2.01 % | 5.30 % | **2.6×** |
| off-peak (00:01) | 2.8 | 9.5·10⁻⁷ pu | 0.0017 / 0.0017 | 0.08 % | 0.11 % | 1.4× |
| off-peak (24:00) | 9.7 | 1.2·10⁻⁶ pu | 0.018 / 0.018 | 0.27 % | 0.45 % | 1.7× |

- The screener **reproduces the benchmark network** to within 10⁻⁵ pu on every bus. The test fails on
  typical construction errors (a 10 % line-length error gives 2·10⁻³ pu, a flipped reactive-power sign
  9·10⁻⁴ pu, against a 10⁻⁴ pu limit).
- The **balanced three-phase assumption is optimistic** when loads are single-phase and unbalanced: at
  peak the real worst-phase drop is about 2.6× the balanced one. Since feasibility is judged against a
  10 % allowance, balanced results near the voltage limit should be read with this margin in mind.
- The official OpenDSS solution files are not bundled; the unbalanced reference is pandapower's
  three-phase power flow on the official IEEE input data.

## 14. Default parameter tables

### 14.1 Cost parameters (`COST_PARAMETER_DEFAULTS`, fills any missing key)

| Parameter | Default | Parameter | Default |
|-----------|---------|-----------|---------|
| `discount_rate` | 0.08 | `voltage_min_pu` | 0.90 |
| `grid_asset_lifetime_years` | 25 | `voltage_max_pu` | 1.05 |
| `lv_connection_cost_per_customer` | 100 | `max_line_loading_percent` | 100 |
| `metering_protection_cost_per_customer` | 50 | `max_transformer_loading_percent` | 100 |
| `pole_cost` | 120 | `max_lv_zone_radius_m` | 250 |
| `civil_logistics_multiplier` | 1.2 | `max_zone_customers` | 60 |
| `loss_value_per_kwh` | 0.20 | `clustering_criterion` | `voltage_cap` |
| `loss_load_factor` | 0.30 | `max_cluster_diameter_m` | 500 |
| `generation_lcoe_per_kwh` | 0.25 | `max_transformers` | 12 |
| `coincidence_factor` | 0.6 | `seed_diameter_m` | 2000 |
| `branch_cost_per_customer_threshold` | 600 (diagnostic only) | `source_vm_pu` | 1.0 |

> **Not used by the engine** (kept in defaults for backward compatibility): `dmax_lv_service_zone_m`,
> `lmax_lv_path_m`, `remote_branch_length_threshold_m`, `loss_threshold_percent`. `planning_horizon_years`
> from older parameter files is ignored.

### 14.2 Fixed engineering coefficients (in code, not user inputs)

| Coefficient | Value | Where |
|-------------|-------|-------|
| Transformer sizing safety factor | 1.2 | `select_transformer`, `build_stepup_spec` |
| Zone-capacity derating divisor | 1.2 | `_build_mvlv` |
| Secondary-voltage re-sizing tolerance | 0.002 pu | `SECONDARY_VOLTAGE_TOL_PU` |
| Power-factor clamp | [0.5, 1.0] | `_pq_kw` |
| Shunt capacitance `c_nf_per_km` | 0 | `_add_line` |
| Sizing max iterations | 8 | `size_conductors` |
| Non-convergence bail streak | 2 | `size_conductors` |
| Hours per year | 8760 | loss energy |

> **Modelling limitations** (see README): balanced 3-phase only; single fixed source; heuristic
> road-pole + MST topology; leaf-branch-level (not per-customer) stand-alone decisions; heuristic MV/LV
> zoning and transformer placement; no tap changers; typical-year design (no demand growth); one lifetime
> for all grid assets and no grid O&M; illustrative cost values.
