# Mafa, Nigeria — complete case study

A real rural settlement in **Mafa (Borno State, north-east Nigeria)** — 240 surveyed customers on a
dispersed layout (median 290 m, farthest 850 m from the village centre), with two health facilities
that dominate the demand.
It is the reference case of the screener: every input is in this folder and the page opens it ready to run.

## What is in this folder

| File | Content |
|---|---|
| `customers.csv` | 240 customers: coordinates, type, typical-year peak (`peak_kw`) and energy (`annual_kwh`), power factor, MTF demand tier, must-connect / stand-alone flags |
| `source.csv` | Generation plant (single injection point), road-snapped at the village centre; LV 0.4 kV, MV 11 kV |
| `roads.geojson` | OpenStreetMap road network (seeds the pole positions) |
| `lv_conductors.csv` / `mv_conductors.csv` | 7 aerial-bundled LV cables (25–400 mm²) and 2 ACSR MV conductors |
| `transformers.csv` | 100 / 200 / 315 / 500 kVA 11/0.4 kV distribution transformers |
| `standalone_packages.csv` | 4 solar-home-system packages (MTF tiers 1–4) |
| `cost_parameters.csv` | **every** economic, electrical and zoning parameter the model uses |
| `engineering_parameters.csv` | topology knobs (pole spacing, span, users per pole, service-drop radius) |
| `raw/` | original sources: field-survey workbook, 8760 h category load profiles, OSM roads |

The input files are produced by `python scripts/build_mafa_example.py` from `raw/` (deterministic).

## Data and assumptions

- **Customers** — coordinates and types from a Google-Maps + field survey. Types: 227 households,
  4 mosques, 2 hospitals, 2 schools, 2 productive users, 2 public services, 1 shop.
- **Demand (typical year)** — households by MTF tier (tier 2: 0.25 kW / 400 kWh; tier 3: 0.5 kW / 900 kWh;
  tier 4: 1 kW / 1,800 kWh; tier 5: 2 kW / 3,500 kWh). Hospitals and schools use their **measured** 8760 h
  profiles (peak and annual energy). Other services use typical Sub-Saharan Africa values.
  Sum of peaks **242 kW**, annual energy **532 MWh**. The two hospitals alone are 107 kW and 57 % of
  the energy.
- **Service obligations** — 10 customers must be grid-connected (hospitals, schools, …); 227 households
  may be served by a solar home system.
- **Economics** — discount rate 10 %, grid assets annualised over 25 years, mini-grid generation
  0.25 per kWh, illustrative SSA unit costs (civil/logistics multiplier 1.3).
- **Electrical** — design at the diversified peak (coincidence factor 0.6), voltage 0.90–1.05 pu, lines and
  transformers ≤ 100 %; coincident-peak stress check with every customer at peak at once.

## Expected results (current model, page defaults)

Run time ≈ 50 s.

| Option | Works? | Annual cost | Grid / SHS customers | Transformers | Lowest voltage |
|---|---|---|---|---|---|
| A · Full LV | ❌ power flow collapses | unknown | 240 / 0 | – | – |
| B · LV + Stand-alone | ❌ power flow collapses | unknown | 101 / 139 | – | – |
| C · MV/LV zones | ✅ | 180.4 k/yr | 240 / 0 | 2 | 0.909 pu |
| **D · MV/LV + Stand-alone** ⭐ | ✅ | **163.1 k/yr** | 131 / 109 | 3 | 0.901 pu |

**Reading it.** The village is too spread out and the hospital load too large for a single 0.4 kV
network: options A and B collapse electrically. An 11 kV backbone with transformer zones (C) works.
Moving 109 households on costly leaf branches to solar home systems (D) saves a further **10 %** per year.
The transformer secondaries deliver about 0.97 pu, so the LV zones are sized for the voltage that is
actually left. Generation is about 70 % of the annual cost, so the generation LCOE is the most
influential assumption. Under the coincident-peak stress the lowest voltage falls to about 0.82 pu: the
design relies on load diversity.

## Open it in the page

`streamlit run app.py` → **Plan a village** → the Mafa case study is preselected → **Run analysis**.
