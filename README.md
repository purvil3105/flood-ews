# Highway Bridge Flood Early-Warning System (Case Study 1)

Off-grid, solar-powered flood early-warning system for a two-lane, 6-span highway bridge with weak cellular signal, floating debris, and no mains power.

- **Installed Cost:** **₹24,717** (both bridge ends, incl. 1-year M2M data plan; [`docs/bom.csv`](docs/bom.csv))
- **Validation Data:** 5 years (2021–2025, 15-min) of River Wharfe levels + Open-Meteo rainfall with seeded field faults
- **Live ESP32 Simulation (Wokwi):** https://wokwi.com/projects/482501263347332097
- **Firmware Parity:** ESP32 C++ (`wokwi/flood_logic.h`) matches Python (`src/alert_logic.py`) on **100%** of the 5-year record (`175,296 × 2` modes) and all 660 Wokwi replay samples

## Headline Results (Run B: Seeded Faults, Full Logic)

| Metric | Target | Achieved |
|---|---|---|
| L3 lead time before danger (`3.115 m`) | ≥ 60 min | **195 min** median (**210 min** unseen test); **15/16** events ≥ 60 min (**6/6** test; Event 7 = 45 min) |
| False L3 closures | ≤ 2 / year | **1.40 / yr** strict (train 1.00, test 2.00); **0.00 / yr** lenient (within 0.30 m of danger) |
| Fault resilience | 20+ spikes, 12 h stuck, 6 h flood gap | **25/25** spikes rejected; 12 h stuck & 6 h flood-limb gap handled via upstream virtual sensor |
| Autonomy & budget | 5 cloudy days, < ₹25,000 | Passes worst NASA POWER monsoon spell + 99 h lights-on; **₹24,717** capex, **₹3,823/yr** opex |

---

## 1. Quick Start (< 5 Commands, Python 3.10–3.13)

```bash
git clone https://github.com/purvil3105/flood-ews && cd flood-ews
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python src/run_all.py
```

- **Offline-ready:** [`data/processed/wharfe_15min.csv`](data/processed/wharfe_15min.csv) is included, so `python src/run_all.py` runs without internet (~5–10 min) and regenerates all tables and 200-dpi plots in `results/`.
- **Optional flags:** `python src/run_all.py --fetch` (re-downloads raw UK EA & Open-Meteo data) · `python src/run_all.py --retune` (re-runs train-only grid search).
- **C++ parity check:** `run_all.py` compiles `wokwi/flood_logic.h` with `g++` (falling back to Docker on Windows if Smart App Control blocks local `.exe`). Manual full-record check: `python src/compare_parity.py --docker --full-record`.

---

## 2. Stations, Data & Definitions

| Item | Details |
|---|---|
| **River (hydrological proxy)** | River Wharfe, West Yorkshire, UK (selected from 80 UK pairs via [`src/screen_rivers.py`](src/screen_rivers.py)) |
| **Upstream gauge** | **Addingham** (`f5b37267-c78d-4e3e-9fca-0a380d46ffc8`), 53.9397° N, 1.8622° W, 427 km² |
| **Bridge gauge** | **Collingham** (`a0f7197c-79e8-4a9e-9242-5e97fc7ef471`), 53.9117° N, 1.4185° W |
| **Reach & measured lag** | 29.21 km straight-line · **420 min** cross-correlation lag (405–825 min per-event peak lag) |
| **Locked bridge levels** | Median `0.658 m` · Warning (P98) `2.311 m` · Danger (P99.5) `3.115 m` · HFL `4.859 m` · Deck `6.359 m` |
| **Train / Test split** | Chronological at `2024-01-01`: **Train 2021–2023** (10 crossings) · **Test 2024–2025** (6 crossings) |
| **Licences** | UK Environment Agency (OGL v3.0) · Open-Meteo ERA5 (CC-BY 4.0) · Indian site solar via NASA POWER (30.1° N, 78.3° E) |

**Definitions:** **Danger crossing** = first sample where clean level ≥ `3.115 m` (events ≥ 24 h apart). **Lead time** = crossing time minus start of active L3 episode. **False alarm (strict)** = episode where clean river never reaches concern level (L1: `warning − 0.5 m`, L2: `warning`, L3: `danger`) within episode + 12 h (**lenient**: within `0.30 m`). Alerts step down 1 level after **2 h** continuously clear, and never clear while blind. All assumptions: [`ASSUMPTIONS.md`](ASSUMPTIONS.md); thresholds: [`config.yaml`](config.yaml).

---

## 3. Wokwi ESP32 Simulation

- **Live Project:** https://wokwi.com/projects/482501263347332097 *(step-by-step walkthrough: [`WOKWI_GUIDE.md`](WOKWI_GUIDE.md))*
- **Controls:** **SW1** (`REPLAY / LIVE` real flood replay vs slider) · **SW2** (`NET OK / DOWN` demonstrates Variant D autonomous closure) · **Blue Reset** (engineer re-arm).
- **Stand-ins:** Wi-Fi + public MQTT for A7670C 4G, HC-SR04 for JSN-SR04T, servos for drop arms, LEDs for beacons, SSD1306 OLED for Caution/Closed sign.
- **Optional MQTT subscriber & log parity:** `pip install paho-mqtt && python wokwi/receiver.py` · `python src/compare_parity.py --wokwi-log results/wokwi_log.csv`.

---

## 4. Repository Contents

| Path | Contents |
|---|---|
| [`docs/design_pack.pdf`](docs/design_pack.pdf) | Complete 11-section engineering design report + appendices (system diagram, sensor/comms trades, BOM, power budget, algorithm, results, FMEA, variants) |
| [`docs/Flood_EWS_Presentation.pptx`](docs/Flood_EWS_Presentation.pptx) | Concise 14-slide presentation for site engineers and review panel |
| [`docs/bom.csv`](docs/bom.csv), [`power_budget.csv`](docs/power_budget.csv), [`yearly_cost.csv`](docs/yearly_cost.csv) | Verified Indian BOM (`₹24,717`), monsoon power scenarios, and annual opex (`₹3,823/yr` from yr 2) |
| [`src/`](src/) | Simulation pipeline, river screening, fault injection, integer-mm state machine (`alert_logic.py`), Variant C (`tilt_sim.py`), parity & plots |
| [`results/`](results/) | [`RESULTS.md`](results/RESULTS.md), event/false-alarm/fault/sensitivity CSVs (Runs A–E), 200-dpi PNG figures, parity report |
| [`wokwi/`](wokwi/) | ESP32 sketch (`sketch.ino`), `flood_logic.h`, `diagram.json`, generated `config.h` & `replay_data.h`, `receiver.py` |

*(Additional reference notes: [`PROJECT_EXPLAINED.md`](PROJECT_EXPLAINED.md) and [`ISSUES_AND_FIXES.md`](ISSUES_AND_FIXES.md).)*

---

## 5. Key Limitations

- **Local lower-catchment storms:** Rain falling below Addingham limits upstream warning (Event 7: `45 min` lead).
- **Upstream outages:** Losing the upstream gauge reduces warning to bridge-only rules (Run E: `45 min`; Variant D Run C: `11/16` ≥ 60 min).
- **Test-set headroom & flashiness:** Test false L3 is `2.00/yr` (`0.00/yr` lenient); at 1.5× faster hydrographs, false L3 rises to `2.2/yr` — re-tuning on local Indian CWC/state gauge data is required before field deployment.
- **BOM & demo constraints:** Budget headroom is `₹283` (7 index-only prices and 7 local estimates in `docs/bom.csv`); Wokwi uses unencrypted public MQTT while production uses TLS + auth on A7670C.
