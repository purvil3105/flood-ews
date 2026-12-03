# Highway Bridge Flood Early-Warning System (Case Study 1)

Off-grid, solar-powered flood early-warning system for a two-lane, 6-span highway bridge under **₹25,000** (`₹24,925` total incl. 10% contingency and 1-year M2M data plan), proven on **5 years (2021–2025, 15-minute resolution)** of real river-level and rainfall data with seeded field faults and **100.00% Python ↔ ESP32 C++ parity**.

**Headline Result:** Level 3 (*Close Bridge*) fired **172 minutes** (median; unseen test median **210 min**) before danger level in **15 of 16 events (6 of 6 unseen test events)**, with **1.00 false L3 alerts per year** (`0.00/yr` lenient within `0.30 m` of danger).

---

## 1. River Stations, Data Source & Licence
- **River:** River Wharfe (North Yorkshire, UK) — selected via [`src/screen_rivers.py`](src/screen_rivers.py) across 80 UK pairs (`29.21 km` reach, `420 min` measured flood-wave travel lag, level $R^2 = 0.93$).
- **Bridge (Downstream) Gauge:** **Collingham** (`station_id`: `a0f7197c-79e8-4a9e-9242-5e97fc7ef471`, WISKI `F1707`, `53.911718°N, -1.418511°E`) — 99.995% valid over 5 years (`175,296` steps).
- **Upstream Gauge:** **Addingham** (`station_id`: `f5b37267-c78d-4e3e-9fca-0a380d46ffc8`, catchment `427.0 km²`, `53.939703°N, -1.862157°E`) — 99.89% valid over 5 years.
- **Rainfall & Temperature:** Hourly ERA5 precipitation & temperature from the **Open-Meteo Historical Weather API** (`archive-api.open-meteo.com`).
- **Site Levels (computed over valid 2021–2025 samples, locked in [`config.yaml`](config.yaml)):**
  - Median stage: `0.658 m`
  - Warning level (`98th percentile`): `2.311 m`
  - Danger level (`99.5th percentile`): `3.115 m`
  - Highest Flood Level (`HFL`): `4.859 m`
  - Bridge deck bottom (`HFL + 1.5 m`): `6.359 m`
- **Chronological Split (Honest Testing):**
  - **Train (2021-01-01 to 2023-12-31, 3.00 yr):** `10` danger events — used exclusively to fit the virtual sensor and tune thresholds (`src/tune.py`).
  - **Test (2024-01-01 to 2025-12-31, 2.00 yr):** `6` unseen danger events — evaluated strictly on frozen `config.yaml`.
- **Licences:** Contains Environment Agency hydrological data licensed under the **Open Government Licence (OGL) v3.0**; weather reanalysis from **Open-Meteo (CC-BY 4.0)**.

---

## 2. Quick Start (< 5 Commands)
```bash
git clone <repo-url> && cd flood-ews
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python src/run_all.py
```
- **Offline-ready:** [`data/processed/wharfe_15min.csv`](data/processed/wharfe_15min.csv) (`10.5 MB`) is included so `python src/run_all.py` runs immediately without internet access.
- Pass `python src/run_all.py --fetch` to re-download the raw 2021–2025 CSV/JSON files from UK EA and Open-Meteo into `data/raw/`.
- Pass `python src/run_all.py --retune` to re-run the 240-point train-only grid search.

---

## 3. Expected Outputs
Running `python src/run_all.py` generates all tables and 200-dpi PNG figures in `results/`:
- [`results/RESULTS.md`](results/RESULTS.md) — Headline metrics + Tables 1–3 summary
- [`results/table1_events_B_faulty_full.csv`](results/table1_events_B_faulty_full.csv) — Per-event L1/L2/L3 times, lead times, and target status
- [`results/table1_events_C_faulty_local.csv`](results/table1_events_C_faulty_local.csv) — Variant D local-only edge fallback comparison (`11/16` met 60 min vs `15/16` full)
- [`results/table2_false_alarms.csv`](results/table2_false_alarms.csv) — Strict & lenient false alarm counts and per-year rates across Runs A–D
- [`results/table3_fault_handling.csv`](results/table3_fault_handling.csv) — Detection & alert impact for 25 debris spikes, 12-h stuck, 6-h flood gap, and rising-limb stress test
- [`results/sensitivity.csv`](results/sensitivity.csv) — Sweeps over `margin3_up_mm`, ±60 min lag error, and sensor noise
- [`results/phase4_main_record.png`](results/phase4_main_record.png), [`phase4_event_zooms.png`](results/phase4_event_zooms.png), [`phase4_fault_demo.png`](results/phase4_fault_demo.png), [`phase4_lead_time_bars.png`](results/phase4_lead_time_bars.png), [`phase4_tradeoff_curve.png`](results/phase4_tradeoff_curve.png)
- [`results/expected_states.csv`](results/expected_states.csv) & `results/cpp_parity_log.csv` — 660-sample Python ↔ C++ parity verification (`100.00%` match)

---

## 4. Metric Definitions & Assumptions
See [`ASSUMPTIONS.md`](ASSUMPTIONS.md) for the full list. Key definitions:
- **Danger crossing:** First sample of a flood event (`>= 24 h` separation below danger) where clean `bridge_m >= 3.115 m`.
- **Lead time:** `crossing_time - start_of_L3_episode_active_at_or_before_crossing` (minutes). Negative or missing = miss.
- **False L3 alarm (strict):** An L3 episode where no clean danger crossing occurs within `12 h` of episode start (`lenient`: within `0.30 m` of danger).
- **Changing thresholds:** All tunable parameters live in [`config.yaml`](config.yaml). Edit values there and re-run `python src/run_all.py`.

---

## 5. Wokwi ESP32 Simulation & Parity Reproduction
The ESP32 firmware in [`wokwi/`](wokwi/) runs the exact integer-millimetre state machine ([`wokwi/flood_logic.h`](wokwi/flood_logic.h)) exported from `config.yaml`:
1. Copy [`wokwi/sketch.ino`](wokwi/sketch.ino), [`wokwi/diagram.json`](wokwi/diagram.json), [`wokwi/libraries.txt`](wokwi/libraries.txt), [`wokwi/config.h`](wokwi/config.h), [`wokwi/replay_data.h`](wokwi/replay_data.h), and [`wokwi/flood_logic.h`](wokwi/flood_logic.h) into an ESP32 project on [Wokwi.com](https://wokwi.com). *(Note: Wokwi simulates 4G LTE via Wi-Fi + MQTT and uses `HC-SR04` + `SSD1306` as stand-ins for the `JSN-SR04T` and `P10` signboard.)*
2. Toggle **SW1 (`REPLAY / LIVE`)** for real River Wharfe event replay vs live slider testing; toggle **SW2 (`NET OK / DOWN`)** to demonstrate **Variant D** autonomous bridge closure when network/server is down; press **Auth Reset** after clearance.
3. Optional MQTT listener: `pip install paho-mqtt && python wokwi/receiver.py`.
4. To verify parity from a captured Wokwi Serial Monitor CSV (`results/wokwi_log.csv`), run:
   ```bash
   python src/compare_parity.py --wokwi-log results/wokwi_log.csv
   ```

---

## 6. Design Pack & Repository Layout
- [`docs/phase2_site_design.md`](docs/phase2_site_design.md), [`docs/bom.csv`](docs/bom.csv) (`₹24,925`), [`docs/power_budget.csv`](docs/power_budget.csv), [`docs/yearly_cost.csv`](docs/yearly_cost.csv) (`₹5,156/yr`)
- [`docs/design_pack.pdf`](docs/design_pack.pdf) — Complete 15+ page engineering design pack
- [`docs/Flood_EWS_Presentation.pptx`](docs/Flood_EWS_Presentation.pptx) — 15-slide site-engineer & panel presentation

---

## 7. Known Limitations
- **Lower-catchment local storms:** Event 7 (`2023-10-20`) gave `45 min` lead (< `60 min` target) because local rain below Addingham raised Collingham faster than the upstream gauge rose.
- **Sensor range & weather:** `JSN-SR04T` max range (`4.50 m`) means stages below `1.86 m` fall into `LOW_WATER_BELOW_RANGE`; extreme wind/rain spray can add jitter (mitigated via 7-ping median and 2-sample spike gate).
- **Wokwi cellular abstraction:** Public MQTT (`broker.hivemq.com`) without TLS is used only for simulation; field deployment requires TLS + token auth on `A7670C`.
