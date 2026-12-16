# IEEE standards, benchmarks and validation

How the screener relates to the IEEE standards and test networks relevant to rural mini-grid
topology design and validation. The same catalogue is shown in the page **IEEE standards &
validation** (source: [`core/standards.py`](../core/standards.py)).

> Titles are abbreviated. Check the current edition of each document on IEEE Xplore (or the issuing
> body) before citing it.

## Catalogue

| Standard / benchmark | Topic | How the screener uses it | Status |
|---|---|---|---|
| **IEEE PES European LV Test Feeder** | Benchmark 0.416 kV radial network (906 buses, 55 single-phase homes) | Rebuilt through the screener's own inputs; every bus voltage matched to within 10⁻⁵ pu; balanced simplification measured against a 3-phase unbalanced solution | **Validated** |
| **IEEE Std 3002.2** | Load-flow studies (recommended practice) | Balanced steady-state load flow at the design peak + coincident-peak stress; voltage and thermal limits on every option | Aligned |
| **EN 50160 / IEC 60038** (not IEEE) | Supply voltage characteristics | ±10 % voltage band behind the default 0.90 pu minimum | Applied |
| **IEEE Std 2030.9** | Planning and design of microgrids (recommended practice) | Reference for the planning sequence demand → topology → sizing → validation → economic comparison | Reference |
| **IEEE Std 1547.4** | Distributed-resource island systems (guide) | Reference for an isolated mini-grid fed by one plant | Reference |
| **IEEE Std 1562 · IEEE Std 1013** | Sizing PV arrays and batteries for stand-alone PV systems | Guidance for the solar-home-system package catalogue | Reference |
| **IEEE Std 1366** | Distribution reliability indices (SAIFI, SAIDI, energy not supplied) | Next step: score options by customers exposed per line outage | Planned |
| **IEEE Std 1547** | DER interconnection and interoperability | PV-plant interconnection and protection — beyond a screening study | Out of scope |

## Validation against the IEEE European LV Test Feeder

Run `python scripts/validate_ieee_european_lv.py` (or the button in the page). Results with pandapower 3.x:

| IEEE scenario | Load | max \|ΔV\| screener vs reference | Max drop: balanced | Max drop: worst phase | Ratio |
|---|---|---|---|---|---|
| on-peak (09:26) | 57.4 kW | 7.3·10⁻⁶ pu | 2.01 % | 5.30 % | **2.6×** |
| off-peak (00:01) | 2.8 kW | 9.5·10⁻⁷ pu | 0.08 % | 0.11 % | 1.4× |
| off-peak (24:00) | 9.7 kW | 1.2·10⁻⁶ pu | 0.27 % | 0.45 % | 1.7× |

1. **The network model is right.** Translated into the screener's inputs and rebuilt with its builder,
   the benchmark is reproduced on every bus. Deliberate construction errors are caught (a 10 % length
   error → 2·10⁻³ pu; a flipped reactive-power sign → 9·10⁻⁴ pu; limit 10⁻⁴ pu).
2. **The balanced assumption is optimistic.** With single-phase, unevenly spread homes, the worst real
   phase drops about 2.6× more than the balanced model predicts at peak. Balanced results close to the
   0.90 pu limit should be read with that margin in mind.

The official OpenDSS solution files are not bundled; the unbalanced reference is pandapower's
three-phase power flow on the official IEEE input data. Details: [`MODEL_REFERENCE.md`](MODEL_REFERENCE.md) §13.

## Related reading: topology and cascading failures

Dey et al., *Impact of Topology on the Propagation of Cascading Failure in Power Grid*, IEEE Trans. Smart
Grid 7(4), 2016, relate graph metrics (average degree, path length, clustering, algebraic connectivity) of
the **meshed** IEEE 30/57/118-bus transmission systems to how fast line overloads cascade. The screener's
networks are **radial trees** (clustering 0, algebraic connectivity ≈ 0, average degree < 2): a fault cannot
cascade through parallel paths, it simply disconnects everything downstream (on the example villages, one
random line outage cuts off 15–17 % of customers on average, up to 75–83 % in the worst case). For radial
distribution the relevant measure is therefore reliability (IEEE Std 1366), listed above as the planned
extension.
