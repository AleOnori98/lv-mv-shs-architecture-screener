# LV/MV + Stand-alone Mini-Grid MVP

A lightweight, interactive **Streamlit** tool that compares four rural electrification
architectures for a settlement and recommends one by **least-feasible typical-year cost**:

- **A — Full LV**: every customer on one low-voltage network.
- **B — LV + Stand-alone**: terminal **leaf branches** cheaper to serve off-grid become solar
  stand-alone systems; the LV grid is rebuilt and resized on the remainder.
- **C — MV/LV service zones**: the settlement is partitioned into capacity-limited transformer
  service zones (one DT each), connected by an MV trunk — the realistic answer for large villages
  where a single LV network would collapse.
- **D — MV/LV + Stand-alone**: its **own** per-zone leaf-branch stand-alone screen is applied to
  Case C's zones, then the remaining grid-served demand is re-partitioned into MV/LV zones.

It reuses a road-pole + **MST** topology engine and validates every network with **pandapower**
(balanced three-phase).

**Typical-year design.** Everything is designed and costed for **one representative year**: one peak
and one annual energy per customer, no demand growth, no planning horizon. Investments are turned into
an **equivalent annual cost** with the capital recovery factor, `CRF(r, n) = r(1+r)^n / ((1+r)^n − 1)` —
like paying off a mortgage over the asset's lifetime — and added to the annual running costs
(generation, losses, SHS O&M).

> **This MVP is a sequential diagnostic workflow, not a full co-optimization model.**

📖 **Docs:** [`docs/WORKFLOW.md`](docs/WORKFLOW.md) — plain-language, step-by-step walkthrough ·
[`docs/MODEL_REFERENCE.md`](docs/MODEL_REFERENCE.md) — exact parameters, variables & equations.

---

## How it works

```
CSV / GeoJSON ─▶ load_inputs ─▶ customers_to_engine_gdf
        │
        ▼
  lv_topology (road-pole + MST engine)
        │
        ▼
  pandapower_builder + conductor_sizing + validation ─▶ Case A (Full LV)
        │
        ├─▶ terminal-subtree screen ─▶ standalone ─▶ rebuild ─▶ Case B (LV + Stand-alone)
        └─▶ mvlv_service_zones ─▶ transformers + MV trunk ─▶ Case C (MV/LV)
             └─▶ per-zone terminal-subtree screen ─▶ rebuild ─▶ Case D (MV/LV + Stand-alone)
        │
        ▼
  cost_model + annualization (CRF) ─▶ mvp_runner compares ─▶ tables · maps · downloads
```

1. Generate a Full-LV topology connecting every customer.
2. Validate in pandapower at the **diversified design peak** (loads scaled by a **coincidence factor**,
   default 0.6) with the cheapest LV conductor, then **iteratively upgrade** conductors (by `rank`) on
   critical lines until voltage/loading limits pass.
3. Generate SHS candidates as **terminal subtrees** (leaf branches) of the LV tree — every maximal
   branch hanging off a fork. Engineering thresholds (distance, cost, voltage) are reported as
   diagnostics only; they no longer gate the decision.
4. For each eligible branch, compute the **stand-alone annual cost** (cheapest qualifying solar
   package, `capex·CRF(r, package life) + O&M`) and select it **iff** `SHS annual cost < avoided annual
   grid cost` (annualised branch lines, service drops, poles and connections, plus the avoided generation
   and — for the LV screen — losses). Case D runs the same screen **per MV/LV zone**.
5. Build the four candidate architectures and validate each at the **design peak**, plus a
   **coincident-peak stress** snapshot (every customer at their peak at once) reported for robustness.
   In MV/LV cases the step-up, MV line and zone transformers already use part of the voltage allowance,
   so each zone's LV network is **sized with the voltage actually delivered at its transformer secondary**.
6. Compare by **annual cost** — annualised grid investment + **mini-grid generation** (a levelised LCOE on
   grid-served energy) + losses + SHS — and report a recommendation, a per-customer strategy table, a
   decision log, coincident-peak stress indicators, and a **parallel-coordinates** trade-off plot of the
   feasible solutions. If **no** candidate is feasible, the least-infeasible one is reported as **not
   buildable** — a network whose power flow diverged is never preferred over one that solves.

---

## Project layout

```
app.py                         Entry point (streamlit run app.py) — navigation between the pages
ui/home.py                     Home: what the tool does, how to use it
ui/planner.py                  Plan a village: inputs, assumptions, run, results, downloads
ui/standards.py                IEEE standards catalogue + live IEEE-feeder validation
core/
  io/        input schemas, loaders, example dataset
  topology/  LV topology wrapper, graph utils, terminal-subtree + branch detection, MV/LV zones
  electrical/ pandapower builder, conductor sizing, validation, IEEE benchmark feeder check
  economics/ cost model, stand-alone, annualisation (CRF)
  workflow/  mvp_runner (orchestrator), result models, exports
  viz/       folium maps, charts, tables, plain-language result explanations (narrative)
  standards.py  IEEE standards catalogue (shared by the page and docs/IEEE_STANDARDS.md)
  distribution_{io,algos,service}.py   Reused road-pole + MST topology engine
config/settings.py             Engine constants
docs/                          MODEL_REFERENCE.md (equations) · WORKFLOW.md (walkthrough) · IEEE_STANDARDS.md
examples/mafa/                 ★ Complete case study (Mafa, Nigeria, 240 customers) — opened by default
examples/<other>/              Further example projects (auto-discovered)
scripts/                       Example generator + smoke check
tests/                         pytest suite
```

The topology engine entry point reused by the MVP is
`core.distribution_service._run_low_voltage_core`; everything else under `core/` is new.

---

## Install & run locally

Requires **Python ≥ 3.11** (tested with 3.13). From the repository folder, **either** with pip:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

**or** with conda:

```bash
conda env create -f environment.yml
conda activate lvmv-mvp
streamlit run app.py
```

The browser opens at <http://localhost:8501>. Then:

1. **Plan a village** (sidebar) — the **Mafa case study** is preselected.
2. Check the four key assumptions in the sidebar (generation cost, discount rate, coincidence factor,
   minimum voltage); everything else is under *Advanced settings*.
3. Press **▶ Run analysis** (Mafa ≈ 1 min). The **Results** tab explains the recommendation in plain
   words, with one card per option, a cost chart and a map. **Option details**, **Engineering checks**
   and **Downloads** go deeper.
4. **IEEE standards & validation** lists the related standards and re-runs the IEEE feeder check.

Maps need an internet connection (map tiles and the Leaflet library load from public CDNs).

### Example datasets

Any folder under `examples/` containing the required CSVs is auto-discovered and listed in the
page's project selector. Optional per-project files: `engineering_parameters.csv` (topology knobs used as
the page's starting values) and `README.md` (shown in the page under *About this project*).

| Dataset | Size | What it shows |
|---------|------|---------------|
| **Synthetic demo** (`examples/mvp/`) | 60 customers, ~10 s | Dense core + remote leaf branches + institutional cluster → **B (LV + Stand-alone)** wins |
| **NGA 1 compact village** (`examples/nga_1/`) | 128 customers, ~15 s | Real Nigerian customer coordinates + OSM roads, with aggregate village demand distributed across households. Compact layout — the flat-LV options are competitive |
| **NGA dense** (`examples/nga_dense/`) | 240 customers, ~15 s | Compact layout with the Mafa demand mix → **B (LV + Stand-alone)** wins with a large SHS share |
| **★ Mafa case study, Nigeria** (`examples/mafa/`) | 240 customers, ~1 min | **Complete, documented case study** ([README](examples/mafa/README.md)): field-survey coordinates + customer types + OSM roads, explicit parameters. Flat LV collapses; **D (MV/LV + Stand-alone, 3 zones)** wins |
| **Realistic SSA village** (`examples/complete/`) | 521 customers, ~2 min | Real coordinates, customer types and OSM roads. Flat LV collapses; **C** and **D** (≈6–7 transformer zones) are feasible and nearly tied |

Recommendations depend on the topology parameters chosen in the page (pole spacing, span, users per
pole) and on the illustrative cost data — treat them as indicative.

Regenerate them deterministically:

```bash
python scripts/generate_mvp_examples.py        # synthetic demo
python scripts/build_mafa_example.py           # Mafa village (from examples/mafa/raw/: survey .xlsx, load profiles, OSM roads)
python scripts/build_realistic_example.py      # realistic SSA village (from complete/users.xlsx + roads.gpkg)
```

The larger villages are heavier because the MV/LV cases search the transformer count with repeated
power flows. The raw `examples/nga_{2,3}/` folders (real Nigerian villages, coordinates + roads only)
are kept as GIS references for future use.

Smoke-test any dataset end-to-end: `python scripts/smoke_dataset.py mafa` (or `mvp` / `complete`).

Run the tests:

```bash
python -m pytest tests/ -q
```

Validate the network model against the **IEEE PES European LV Test Feeder** (906 buses, 55 single-phase
loads), as described in [`docs/MODEL_REFERENCE.md`](docs/MODEL_REFERENCE.md) §13:

```bash
python scripts/validate_ieee_european_lv.py
```

The screener reproduces the benchmark network to within 10⁻⁵ pu. Its balanced three-phase model
underestimates the worst-phase voltage drop of the real, unbalanced feeder (about 2.6× at peak).

---

## Input files

Uploaded in the page (or use the bundled example in `examples/mvp/`). Column schemas and the
applied defaults are defined in [`core/io/input_schemas.py`](core/io/input_schemas.py).

| File | Purpose |
|------|---------|
| `customers.csv` | `customer_id, latitude, longitude, customer_type, peak_kw, annual_kwh, power_factor, demand_tier, priority_weight, must_connect_flag, can_be_standalone_flag` — typical-year peak and energy (legacy `peak_kw_now` / `annual_kwh_now` are accepted; `growth_rate` is ignored) |
| `source.csv` | single injection point + LV/MV voltages |
| `lv_conductors.csv` / `mv_conductors.csv` | catalogue with `r/x_ohm_per_km, max_i_ka, cost_per_m, rank` (rank 1 = cheapest) |
| `transformers.csv` | ratings + impedances + cost + `rank` |
| `standalone_packages.csv` | solar packages by `service_tier`, peak, energy, capex, lifetime, O&M fraction |
| `cost_parameters.csv` / `.yaml` | discount rate, **grid asset lifetime**, unit costs, **generation LCOE**, **coincidence factor**, thresholds, limits |
| `roads.geojson` / `.gpkg` | optional; seeds pole placement |

---

## Outputs

The **Plan a village** page is organised in tabs:

| Tab | What you get |
|---|---|
| 🏆 **Results** | Verdict (green = recommended, red = nothing works), a plain-language explanation of *why*, key figures, one card per option (✅ works / ❌ why not, annual cost and extra cost vs the best), annual-cost-by-component chart, map of the recommended network |
| 🔍 **Option details** | For any option: map at the design peak or with everyone at peak, headroom bars for voltage and loading, annual cost breakdown, transformer zones with the voltage reaching each transformer, solar-home-system screening per leaf branch |
| 🧪 **Engineering checks** | Electrical checks of every option, coincident-peak stress test, trade-off plot of the working options, what each customer gets, full tables and the decision log |
| 🏘️ **Village data** | Customers, demand and roads (maps and tables), all input catalogues and parameters |
| ⬇️ **Downloads** | Everything as a ZIP, or single CSV / GeoJSON files (`comparison_table.csv`, `customer_strategy.csv`, `decision_log.csv`, `cost_breakdown.csv`, `*_edges.geojson`, `transformers.geojson`, `standalone_customers.geojson`, …) for QGIS |

**Interpreting it:** the recommended candidate is the **feasible** one with the lowest
`annual_cost_total`. If none is feasible, the page shows a red **"not buildable"** banner with the
**least-infeasible** candidate, ranked by: power flow converged first, then no must-connect violation,
then the smallest relative limit violation, and only then cost. A diverged network has *unknown* losses,
so its annual cost is shown as unknown (never as zero). The decision log records every leaf-branch /
customer decision with the driving metric.

---

## Assumptions & limitations

- Balanced three-phase approximation only; no unbalanced/phase allocation. On the IEEE European LV
  Test Feeder this underestimates the worst-phase voltage drop by about 2.6× at peak (single-phase loads).
- Single fixed source/injection point.
- Topology via road-pole + MST heuristic (Euclidean distances; roads seed pole locations).
- Stand-alone decisions are leaf-branch-level (a whole terminal subtree is kept or cut), not exact
  per-customer optimization.
- MV/LV uses heuristic zoning (by default the transformer count is searched with power flows,
  `voltage_cap`; `distance_cap` and greedy `capacity` packing are alternatives), always capped by the
  largest transformer rating, with transformer placement at the zone centroid (road-snapped) — not a
  facility-location optimizer. A small fraction of customers may remain unserved inside a zone
  (reported as `service_tier_violations`).
- The plant is a single slack on the LV bus (`source_vm_pu`, default 1.0) feeding an explicit LV→MV
  step-up transformer; zone LV networks are sized with the voltage delivered at their transformer
  secondary. Transformer tap changers are not modelled.
- Demand diversity is a **single flat coincidence factor** for the whole system (no size-dependent
  ADMD); the network is designed at that diversified peak and stress-tested at the coincident peak.
- **Typical-year design:** no demand growth or future evolution is modelled; a single peak-power
  snapshot is used (no hourly/time-series dispatch). Every grid asset is annualised over one
  `grid_asset_lifetime_years` (default 25); grid O&M is not modelled.
- Mini-grid generation is costed with **one flat LCOE** applied to grid-served energy — a proxy for a
  dispatch/generation model, not an hourly production simulation.
- Cost values are illustrative unless replaced with local data.

---

## Next steps

The MVP is deliberately a **single-snapshot, deterministic diagnostic**. The most valuable extensions
turn each of its current simplifications into a richer evaluation axis. Roughly in priority order:

**1. Robustness under demand uncertainty (a new evaluation criterion).**
Today every candidate is judged on one demand realisation. The natural next step is to run each
architecture across **multiple demand scenarios** (e.g. low / central / high growth, different tier
mixes, adoption timing) and score not just annual cost but **robustness** — how stable a solution's
feasibility and cost stay across scenarios (worst-case cost, regret, probability-of-feasibility). Robustness
would then join annual cost and stability as its own axis in the parallel-coordinates plot, so
the recommendation can favour solutions that are good *and* resilient to what the future actually does.

**2. Hourly load profiles per customer → time-series stress testing.**
The load model is currently a peak snapshot scaled by a flat coincidence factor. Attaching an **hourly
(8760 or representative-day) profile per customer/type** — several datasets already ship
`category_profiles.csv` — would let the power flow be evaluated not only at the coincident peak but at
**other relevant hours** (evening lighting peak, midday productive/solar-aligned load, minimum load for
over-voltage checks). This replaces the flat coincidence factor with **emergent diversity** from the
profiles and makes the stress test a true multi-hour analysis rather than a single worst case.

**3. A generation/dispatch model behind the LCOE.**
The flat `generation_lcoe_per_kwh` is a proxy. With hourly profiles in place it can be replaced by a
lightweight **generation-sizing / dispatch** step (PV + battery + backup, à la a MicroGridsPy surrogate)
whose LCOE **scales with served demand and load shape** — capturing economies of scale and the fact
that a spikier, less-diversified load costs more to generate.

**Further ideas:** size-dependent **ADMD / diversity curve** (replace the single coincidence factor with
one that depends on the number of aggregated customers); **reliability metrics** (LOLP, expected unserved
energy) once profiles exist; **unbalanced / phase-aware** power flow; **multi-source** siting instead of a
single fixed injection point; **per-customer** (not leaf-branch) stand-alone decisions moving toward true
co-optimization; and **sensitivity / tornado** analysis on the illustrative cost parameters.

---

## Contact

**Alessandro Onori** — alessandro.onori@polimi.it
Based on original topology work by **Edoardo Silvestri**.
Technical advisors: Riccardo Mereu, Emanuela Colombo (Politecnico di Milano).

## License

European Union Public Licence (EUPL v1.1).
