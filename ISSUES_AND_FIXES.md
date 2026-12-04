# Issues found in v1 and how v2 fixes them

This file records the review of every phase, file and deliverable. Each issue lists what was wrong, the evidence, the fix, and the files it touched.

All v2 numbers come from `python src/run_all.py` (see [results/RESULTS.md](results/RESULTS.md)), `python docs/build_bom.py` and `python docs/power_budget.py`.

## 0. Headline: v1 claim → v2 result

| Metric (brief target) | v1 claimed | v2 (faulty data, full logic, Run B) |
|---|---|---|
| L3 ≥ 60 min before danger | 15/16 (6/6 test), median 172 min | **15/16 (6/6 test), median 195 min (test 210)**; the one short lead is Event 7 at 45 min (train) |
| False L3 ≤ 2 per year | 1.00/yr | **1.40/yr strict** (train 1.00, test 2.00, at the limit); **0.00/yr lenient**: every false L3 came within 0.3 m of danger |
| False L2 / false L1 | not reported (actually 8.0 and 91 per year) | **4.0/yr and 24.8/yr** |
| Device-fault alerts on a healthy sensor | not reported (about 120 per year, see L2) | **0 STUCK, 0 SPIKE**; 3 SILENT (real gaps in the EA record); 1 UPSTREAM DOWN (a real 48 h outage) |
| Cost ≤ ₹25,000 | ₹24,925 | **₹24,786** (31 lines). The design is fixed (see H1–H6); v1 hid an over-budget design behind unrealistic labour and fabrication figures |
| 5 cloudy days | pass, using a 3.7 Wh/day load | **pass, using realistic 9.4 / 7.4 Wh/day loads**, including the longest simulated alert (lights on 99 h) at worst monsoon sun |
| Python ↔ ESP32 parity | "100 %": a native g++ check of 660 samples; never run on this machine | **100 % on every sample of the 5-year record** (175,296 × 2 modes), compiled with g++ 13 in Linux (Docker), no warnings |

---

## 1. "I used UK river data with Indian weather conditions. Should I use an Indian river?"

**Short answer: the UK river is acceptable, and is what the brief points you to.** Two things were mixed in v1, and are now kept apart.

1. **Why UK data is fine:**
   - The brief needs two gauges on one river with 15-minute levels over several years, freely downloadable. The UK Environment Agency (or USGS) offers exactly that.
   - India's CWC flood-forecasting levels are not published as a downloadable 15-minute archive. India-WRIS gives mostly daily data, and the CWC portal shows live values only.
   - There is no defensible Indian 15-minute, two-gauge dataset to build and test the logic on.
   - What the logic learns (lag, rise rates, thresholds) is tuned per site anyway. A real deployment re-tunes on the local gauge's history.
2. **What must be Indian, and now is:** prices and sellers, the SIM plan, radio bands (865–867 MHz LoRa; 433 MHz is limited to 10 mW in India), solar resource (NASA POWER at 30.1° N, 78.3° E) and site conditions (heat, monsoon cloud).
3. **What must *not* be mixed, and is not:** the alert logic uses UK rainfall (Open-Meteo at the UK catchment) together with the UK river. Feeding Indian rain into a UK river would be meaningless. Indian weather is used only where it belongs: solar sizing and hardware.
4. **The real difference: Indian monsoon rivers are flashier.** They rise faster and the gauges are often closer together, so lead time shrinks.
   - v2 adds a **flashiness test** that compresses every hydrograph in time (`results/sensitivity.csv`):

     | Time compression | Crossings with L3 ≥ 60 min | Median lead | False L3 |
     |---|---|---|---|
     | ×1.25 | 16/16 | 165 min | 1.6/yr |
     | ×1.5 | 16/16 | 120 min | 2.2/yr |
     | ×2 | 13/15 | 90 min | 3.8/yr |

   - Read: the method still gives lead time when floods move 1.5× faster, but false alarms exceed the limit. A flashier site needs an upstream gauge further away (more travel time) and its own re-tuning.
   - Season also differs. UK floods come in winter. Indian floods come with monsoon cloud, which is the hard case for solar power, and the power budget uses that worst case.
5. **What to say to the panel:** "UK EA data is a hydrological proxy because no open Indian 15-min two-gauge archive exists. Hardware, cost, radio and power are designed for an Indian site. Before deployment, the thresholds are re-tuned on that river's CWC/state gauge history with the same `tune.py` (train/test by date)."

---

## 2. Data and Phase 1 (`src/fetch_data.py`, `src/prepare.py`, `config.yaml`)

| # | Issue | Evidence | Fix |
|---|---|---|---|
| D1 | Lag measured on the full record, test years included | `prepare.py` cross-correlates 2021–2025 | Re-checked on train years only: also 420 min, so there is **no leakage**. Recorded as `stations.lag_note` in `config.yaml`. |
| D2 | One lag hides a wide spread | Per-event peak lag is 405–825 min (median 540) | Reported per event (`up_peak_lag_min` column in Table 1) and covered by the ±60 min lag sweep. L3 hits do not change; median lead moves 135–255 min. |
| D3 | "R² = 0.93" is mostly low flow | The fit is dominated by the 95 % of samples near median stage | Kept as stated, with a note. The flood-range error is what matters (see L3 below). |
| D4 | Distance described loosely | 29.21 km is straight-line (haversine), not river length | `config.yaml` `distance_note`. |
| D5 | Site levels on the full record | The brief asks for this | Kept, stated in ASSUMPTIONS. Only thresholds and the virtual sensor are fitted on train. |
| D6 | v1 said the Wharfe was chosen for the "highest predictability"; it was not | In `river_screening_scorecard.csv`, Addingham→Collingham ranks **4th of 10** by score. The Ure pair has a better rise correlation (0.62 vs 0.44). | The design pack now states the real reasons. It has **more danger crossings than ranks 1–3 (16 vs 11–13)**, needed for both a train and a test set. Bridge data is **0.01 % missing** (Ure 1.82 %, Otley→Cock Beck 3.68 %). The 3rd-ranked pair ends at a sluice, a control structure that distorts levels. |

## 3. Sensor model and fault injection (`src/inject_faults.py`)

| # | Issue | Evidence | Fix |
|---|---|---|---|
| S1 | The "sensor" was the gauge itself | v1 fed the EA gauge value to the logic, with no noise, no rounding and no range limits | v2 bridge reading = gauge + 4 mm Gaussian noise (own seeded RNG stream), rounded to mm, `BELOW_RANGE` below the sensor floor, clipped at the blind zone. Output columns `bridge_clean_m` (truth) and `bridge_sensor_m`. |
| S2 | Sensor under the deck could not see most of the river | Face at 6.359 m with 4.5 m range → blind below 1.86 m stage, which is **95 % of the time**, including the whole L1/L2 band | Drop bracket, face at **HFL + 0.5 m = 5.359 m** → sees 0.859–5.109 m. |
| S3 | The quiet stuck test sat below the sensor floor | The frozen value (0.668 m) could never be seen, so it showed as "not detected" | The quiet window is chosen automatically inside the sensor's range, at least 3 days from any event: 2024-03-01 00:00–11:45 at 1.193 m. |
| S4 | Spikes could exceed physical limits | Offsets of +4 m went above the deck | Spikes clipped to [0, ceiling]. Includes one no-echo dropout and one blind-zone reading (real ultrasonic failure modes). |
| S5 | Faults required by the brief | — | Kept and verified with seed 42: **25 spikes**, a **12 h stuck** (quiet period), a **6 h gap during a flood** (test Event 15 rising limb), plus a stress run with a 12 h stuck on a rising limb. |

## 4. Alert logic (`src/alert_logic.py` ↔ `wokwi/flood_logic.h`)

| # | Issue | Evidence | Fix |
|---|---|---|---|
| L1 | Stuck rule fired on a healthy river | ±1 mm for 8 h flagged the clean record STUCK **14 % of the time: 599 episodes, about 120 false device alerts per year** | STUCK = **exactly repeated** readings: 12 samples, or 6 while the lagged upstream is moving > 100 mm. A live ultrasonic always jitters. `BELOW_RANGE` is not counted. Healthy sensor: **0** STUCK episodes in 5 years. Injected stuck faults detected in 150 min (quiet) and 60 min (rising limb). |
| L2 | No upstream-feed health | A real 48 h Addingham outage (2024-06-08..10) was not handled | Hold the last value through short dropouts; **UPSTREAM DOWN after 4 missing samples** → device alert, fall back to bridge-only rules. Stress Run E removes upstream for 48 h around Event 16. |
| L3 | Linear virtual sensor read low in floods | Mean residual +0.43 m above warning and +0.62 m above danger, P95 +1.27 m | Piecewise-linear **median** transfer as an integer lookup table, fitted on train only. When the bridge sensor is bad, add a **fault margin = P90 of the high-flow residual (550 mm)**, so a substituted value errs high (safe side). |
| L4 | No fail-safe when the bridge is blind in local mode | Local mode + sensor dead = no information, yet the state could fall | **Blind rules:** L1 always (engineer told the bridge is blind); escalate on the last known level carried forward at the last known **rate of rise** (dead reckoning); L3 if already at L2+; **never clear while blind**. |
| L5 | Valid data after a gap was rejected as a "spike" | Event 15, local mode: water returned at 3.244 m after 6 h, against 0.859 m before; the 600 mm step limit held it for 15 min | The allowed step grows with time unseen: `600 mm × (missing samples + 1)`. L3 now fires on the first sample back. |
| L6 | Rate of rise from 2 samples | v1: `b[t] - b[t-4]`, so one noisy sample sets the whole 1-h rate | Least-squares slope over 5 samples (1 h, integer arithmetic). |
| L7 | (Precaution, not a v1 bug) Negative division differs between Python and C | Python `//` rounds down, C truncates toward zero; the v2 slope can be negative | `_tdiv` (truncate toward zero) wherever a negative numerator is possible; proven by full-record parity. |
| L8 | L1 alert fatigue | False L1 91/yr (several per week in winter) | Staged tuning (L3 → L2 → L1) with lead-time constraints: false L1 **24.8/yr**, L2 **4.0/yr**. Still frequent for L1. L1 only goes to the site engineer, as a "watch" message, never to the public. |
| L9 | `tune.py` overwrote parameters it did not search | Hand-set values silently reset on every `--retune` | Tuning writes only the searched keys plus metadata (`alert_logic.tuning`). |
| L10 | Tuning objective | v1 optimised hits only | Feasible = false L3 ≤ 1.0/yr on train (half the brief's limit, to leave room for unseen years). Then the most hits, fewest false, longest minimum lead. L2/L1 minimise false alarms subject to lead ≥ 120/180 min in ≥ 90 % of train events. Uses multiprocessing (192 + 24 + 32 combinations). |

## 5. Evaluation (`src/evaluate.py`, `src/simulate.py`)

| # | Issue | Fix |
|---|---|---|
| E1 | False alarms reported only for L3 | Table 2 now covers L1/L2/L3, strict and lenient, train/test separately, plus **median/max episode length and hours per year**. These durations feed the power budget. |
| E2 | Device faults mixed with flood alarms | Table 4 counts device-fault episodes separately for each run (healthy Run A shows the true nuisance rate). |
| E3 | Runs A–D only; no upstream-outage test | Five runs: A (healthy modelled sensor), B (brief's faults), C (bridge-only = Variant D, server/network down), D (stress: stuck on a rising limb), **E (new: upstream feed down 48 h during a flood)**. |
| E4 | Sensitivity had no test for faster (Indian) rivers; extra noise also blurred the injected faults | Sweeps: L3 margin, lag error ±60 min, extra sensor noise (now applied outside the stuck/gap windows so faults stay faults), and **new flashiness ×1–×2**. |

**Honest limits the panel will see in the results:**
- **Event 7 (train) gives 45 min.** Local rain below the upstream gauge raised the bridge first; no upstream-based method sees that.
- **Test false L3 is 2.00/yr, exactly at the limit.** All 7 false L3 in 5 years peaked within 0.3 m of danger, so they are near-misses rather than nonsense.
- **The margin sweep shows −50 mm would give 1.0/yr with the same hits.** Picking it now would be tuning on the test years, so v2 keeps the train-chosen 0 mm and reports this openly.
- **Bridge-only mode (Run C) meets 60 min in 11/16.** One of the misses, Event 15, is a double fault: the 6 h sensor gap covers the *entire* rise from 0.81 m to 3.22 m, and no upstream feed exists in that mode. The blind fail-safe still raises L1 at 23:00, five hours before the crossing.
- **Run E: a 48 h upstream outage during Event 16 cuts the lead to 45 min.** Losing the upstream gauge costs most of the warning. A second upstream source is the real-world mitigation.

## 6. Wokwi and firmware (`wokwi/`, `src/export_wokwi.py`, `src/compare_parity.py`)

| # | Issue | Fix |
|---|---|---|
| W1 | The sketch printed `final_state = max(local, remote)`, so a Wokwi log could never match Python's full-logic state | Serial prints the full-logic `state, health, b_eff_mm` first (for parity), then `final_state, local_state, mode`. `compare_parity.py --wokwi-log` drops LIVE rows and duplicate indices (the replay loops). |
| W2 | "100 % parity" was claimed but never run here | Smart App Control blocks freshly compiled .exe files on this PC. Added `--docker` (alpine + g++ 13) and `--full-record` (175,296 samples × full and local mode). **Result: 100 % state, health and b_eff in both modes** ([results/parity_report.txt](results/parity_report.txt)). `run_all.py` falls back to Docker automatically. |
| W3 | Test harnesses were written into `wokwi/` | Arduino/Wokwi compiles every `.cpp` in the sketch folder, so the harness `main()` would break the firmware build. Harnesses now go to `build/` (git-ignored). |
| W4 | Live sensor read had no range handling | No echo / beyond range → `RAW_BELOW_RANGE`; stage = face level − distance; OLED shows `UP:DOWN`. |
| W5 | `config.h` missing v2 parameters | Exports sensor floor/face/range, upstream-silence limits and the virtual-sensor table (`CFG_VS_U_MM`/`CFG_VS_B_MM`). |

Not done on this machine: capturing a real Wokwi serial log. The steps are in the README.

## 7. Hardware, BOM and power (`docs/`)

| # | Issue | Evidence | Fix |
|---|---|---|---|
| H1 | Battery chemistry did not match the charger | "WATTNINE Lithium" packs were 3S NMC Li-ion (not LiFePO4), on a lead-acid PWM controller with no lithium mode | Sealed lead-acid AGM with a lead-acid PWM controller: 12 Ah main, 9 Ah far end. LiFePO4 + a LiFePO4-mode controller is the first upgrade (about +₹3,000). |
| H2 | Power budget far too optimistic | 3.7 Wh/day: no dev-board quiescent current (12 mA), buck (5 mA), controller self-use (10 mA); the P10 panel at 1.2 A and an L2 sign not budgeted; 24 h L3 assumed, though the simulation shows **L3 up to 41 h and lights-on (L2+) up to 99 h** | Load table from datasheet-level currents. Alert durations read from Table 2. Three scenarios (no sun / worst monsoon sun + 99 h lights / both). Both nodes pass the brief's case at 46 % discharge. |
| H3 | Signboard not readable | A single P10 panel (320 × 160 mm) cannot show "CAUTION" legibly; it needs 5 V and draws about 1.2 A | Printed retro-reflective sign at each end + amber (L2) and red (L3) 70 mA LED beacons, MOSFET-switched. |
| H4 | Strobes had 300 mA hooters | No IP rating, and a hooter running 40 h at night next to houses | Silent 70 mA LED strobes (IP44 amber; red under the sign hood). |
| H5 | Actuators ate the budget, and the force was unconfirmed | 2 × ₹2,748; seller page did not state force in N | **Gravity drop arm with a 12 V solenoid latch** (₹310/end). No holding current; power loss never opens or closes it; manual re-arm after inspection. |
| H6 | Labour and fabrication unrealistic | ₹500 fabrication, ₹800 installation | Itemised local estimates: bracket ₹800, 2 arms ₹1,400, 2 vented battery boxes ₹1,000, mounts ₹500, installation ₹2,200 (2 technicians × 1 day; the bridge owner provides traffic control). |
| H7 | 433 MHz LoRa | India allows 433–434.79 MHz at 10 mW only | E220-900M22S in the 865–867 MHz licence-free band. |
| H8 | Parts out of stock / wrong items | Robu 20 W panel out of stock; "fuse holder" was a PCB clip; Sensorise SIM has no public price; v1 12AWG wire line was mostly unused | Every line re-checked on 2026-12-03 (LIVE vs index-only marked in `bom.csv`). In-stock replacements; BSNL PV 1198 annual plan. |
| H9 | Lead-acid battery in the sealed electronics box | Gas venting + sparks; the 12 Ah block does not fit a 75 mm-deep box anyway | Separate vented, lockable pole-mount battery box per end. |
| H10 | No surge protection | Long cables on a bridge | TVS diode on each 12 V input, fuse at each battery. |
| H11 | Ultrasonic temperature error understated | 0.17 %/°C over a 4 m gap = 0.2 m across a 30 °C swing | DS18B20 in the sensor's air path; correction in firmware. |

The BOM total is now honest at ₹24,786, but the headroom is only ₹214. Two risks:
- If only Airtel has signal at the site, the plan costs ₹2,249 and the total becomes about ₹25,800.
- Seven lines are index-only and seven are local estimates.

Both are listed in `bom.csv`.

## 8. Variants

| Variant | v1 | v2 |
|---|---|---|
| D (edge fallback) | Simulated (Run C) | Still Run C, now with the blind fail-safe and dead reckoning; outputs = max(server, local) in firmware. |
| C (pier tilt / scour) | Described only | **Simulated** (`src/tilt_sim.py`), driven by real air temperature for the thermal cycle. Simulated scour after the 2025-01-01 flood: INSPECT fires 84 h after the peak, CLOSE 227 h after, with the river below warning both times. 0 false alarms with 2× thermal swing or 3× noise. All assumptions are in `results/variantC_assumptions.csv`; the CLOSE threshold must come from the bridge engineer. |
| A, B | Described | Described (out of scope for the budget). |

## 9. Repository and documents

| # | Issue | Fix |
|---|---|---|
| R1 | `requirements.txt` pinned versions that do not exist for Python 3.11 (numpy 2.5.5, pandas 3.1.2, scipy 1.18.1); scipy unused | Ranges for Python 3.10–3.13 (pandas < 3), scipy removed; `requirements-docs.txt` for the PDF/PPT builders. Clean-venv install and full run tested. |
| R2 | Design pack, PPT and README numbers were hard-coded from v1 | Regenerated from the v2 CSVs. |
| R3 | README location slips | The stations are in West Yorkshire (not North Yorkshire); the longitude is 1.42° **W**. |
| R4 | `results/table1_events_A_clean_full.csv` | Stale v1 file name; removed (the healthy run is now `A_nofault_full`). |

## 10. What the v2 changes were based on (honesty note)

- Every v2 change was driven by train-period or clean-data diagnostics: false STUCK on the healthy record, virtual-sensor residuals on train, sensor-range geometry, hardware data.
- Thresholds were re-tuned on 2021–2023 only and frozen before the test years were scored.
- However, the v1 test results had already been seen when v2 was written. The test years are therefore not perfectly "blind", and the report says so. The −50 mm margin that would look better on test was deliberately **not** adopted.

## 11. Still to do by hand

1. **Open every BOM link in a browser on the submission day.** Seven lines are index-only: modem, SIM plan, solenoid latch, push buttons, IP65 box, cable glands, fuse holder. Update any price that moved, then re-run `python docs/build_bom.py`.
2. **Wokwi project created (Done):** live shareable URL is https://wokwi.com/projects/482501263347332097 (linked in `README.md`, `WOKWI_GUIDE.md`, `design_pack.pdf`, and `Flood_EWS_Presentation.pptx`).
3. **Capture a Wokwi serial log** and run `python src/compare_parity.py --wokwi-log results/wokwi_log.csv`.
4. **Before deployment:** re-tune on the real Indian site's gauge history, survey cellular signal at the bridge to choose the operator, and get the barrier and pier-tilt thresholds signed off by the bridge engineer.
