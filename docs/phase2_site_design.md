# Phase 2: Site Design, Sensors, Communications, BOM, and Power Budget

## 1. Site & Physical Geometry
- **Representative Deployment Context:** Two-lane, 6-span highway bridge (~150 m deck length) in a heavy-monsoon river valley (Himalayan foothills, Rishikesh/Dehradun region, ~30.1°N, 78.3°E for solar sizing) tested against 5 years of real 15-minute River Wharfe hydrographs (`Addingham` upstream → `Collingham` bridge, 29.21 km reach, 420-min lag).
- **Bridge Vertical Datum (from Phase 1):**
  - Median stage: `0.658 m`
  - Warning level (`98th pct`): `2.311 m`
  - Danger level (`99.5th pct`): `3.115 m`
  - Highest Flood Level (`HFL`): `4.859 m`
  - Bridge deck bottom (`HFL + 1.5 m`): `6.359 m`
- **Under-Deck Mounting Geometry:**
  - Sensor mounted under the deck soffit at `6.359 m` (mid-span, away from piers to avoid standing waves and pier-trapped debris).
  - Minimum air gap at `HFL` (`6.359 - 4.859`) = **`1.50 m`**, well outside the `JSN-SR04T` 0.25 m blind zone.
  - Air gap at Danger (`3.115 m`) = **`3.24 m`**; air gap at Warning (`2.311 m`) = **`4.05 m`** — both inside the `0.25–4.50 m` rated measurement envelope.
  - Below `1.86 m` stage (`air gap > 4.50 m`), loss of ultrasonic echo is classified explicitly as **`LOW_WATER_BELOW_RANGE`** (safe low flow, NOT a sensor fault), distinct from electrical timeout/disconnect (`SILENT`).

---

## 2. Sensor Selection & Rejected Alternatives

### 2.1 Primary Water Level Sensor
| Option | Approx. Cost (INR) | Pros | Cons for This Site | Verdict |
|---|---|---|---|---|
| **JSN-SR04T Waterproof Ultrasonic (separate probe)** | **₹345** | Non-contact (immune to floating logs/debris & silt); IP67 transducer face; 2.5 m shielded probe cable; trivial MCU interface | 0.25 m blind zone; 4.5 m max range; speed of sound varies with air temperature (~0.17%/°C); rain/foam echo noise | **SELECTED** (mitigated via DS18B20 temp compensation + 7-ping median filter + low-water range classification) |
| **24/80 GHz Non-Contact Radar (e.g. Vegapuls / industrial 4–20 mA)** | ₹18,000–₹45,000+ | Unaffected by air temperature, rain, or wind; 10–30 m range | Single sensor consumes 75–180% of the entire ₹25,000 budget | **REJECTED** (budget; recommended as future Phase-2 upgrade if authority increases capex) |
| **Submersible Pressure Transducer (4–20 mA)** | ₹2,500–₹6,000 | Accurate across full depth (`0–10 m`), immune to air temperature/foam | Submerged in river: high risk of impact damage from floating debris, silt burial, and cable snagging | **REJECTED** (fails debris & silt survival requirement) |
| **Float / Shaft Encoder in Stilling Well** | ₹8,000+ civil | Simple mechanical readout | Requires civil concrete stilling well on pier; silts up after floods | **REJECTED** (civil cost & silting maintenance) |

### 2.2 Supporting Sensors
- **Air Temperature (`DS18B20` waterproof stainless probe, ₹73):** Compensates ultrasonic speed of sound $c(T) = 331.3 + 0.606 \, T\text{ (m/s)}$, preventing ~1–2% stage bias across `5–45 °C` diurnal/monsoon swings. Rejected `DHT11/DHT22` due to poor outdoor condensation durability.
- **Battery Voltage Monitor (`25V` resistive divider, ₹19):** Enables 2-tier low-battery health alerts before deep-discharge cutoff.
- **Rain Gauge Decision:** Omitted local tipping-bucket rain gauge (~₹2,500–₹4,000 + funnel clogging maintenance) in favour of **upstream gauge + server rainfall API feed** for Level 1 Watch, saving budget for two-ended bridge barriers and enclosures.

---

## 3. Communication Choice (Weak Signal at Bridge)
| Option | Cost / Coverage | Pros | Cons | Verdict |
|---|---|---|---|---|
| **4G LTE Cat-1 (`SIMCom A7670C`) + External Mast Antenna + SMS Fallback** | ₹1,349 modem + ₹122 SMA ant. + ₹1,050/yr M2M SIM | Supports Indian LTE bands **B1, B3, B5, B8, B40** (Airtel & Jio); tiny MQTT payloads (~150 B); SMS fallback works when packet data drops under weak signal | Higher peak TX current (~160 mA @ 5V during bursts), mitigated by 15-min burst duty cycle | **SELECTED** |
| **2G GSM (`SIM800L`)** | ~₹350 | Very cheap | 2G/3G networks being phased out in India; zero Jio compatibility | **REJECTED** (obsolescence risk) |
| **NB-IoT** | ~₹1,500–₹2,200 | Deep indoor/rural link budget | Uneven tower activation across rural Indian highways; limited consumer M2M SIM availability | **REJECTED** (coverage uncertainty) |
| **LoRaWAN to Remote Gateway** | ~₹8,000+ | Long range | Requires a separate mains/solar gateway within line of sight (covered in Variant A if zero signal) | **Used locally** (`2 × SX1278 433 MHz`, ₹758) for bridge end-to-end link across the 150 m span |
| **Satellite (Iridium/Inmarsat)** | ₹25,000+ + monthly fee | Global coverage | Exceeds total budget | **REJECTED** (cost) |

- **Monthly/Annual Data Volume:** At 15-min normal reporting (`96` msgs/day + `24` heartbeats × `150 B`) = `17.6 KB/day`, plus `~30` storm days/year at 1-min reporting (`210.9 KB/day`) = **`11.93 MB/year`** (`< 1 MB/month` average).

---

## 4. Bill of Materials (BOM) — Strictly Under ₹25,000
Full verified table is in [`docs/bom.csv`](bom.csv) (all Indian seller links checked on **2026-12-03**):
- **Subtotal (27 line items across Sensing, Controllers, Comms + 1-yr SIM, 2× Linear Actuators, 2× Red Strobes, P10 LED Signboard, Dual Solar+Battery Banks, IP65 Boxes/Glands, Brackets/Arms, Installation):** **`₹22,659`**
- **10% Contingency Reserve:** **`₹2,266`**
- **Grand Total:** **`₹24,925`** (`₹75` below the ₹25,000 cap, with two wireless barrier ends and full 10% contingency included).

*Realism note:* Industrial highway boom barriers cost ₹45,000–₹1,20,000 per lane; this design uses **lightweight PVC/aluminium swing-arm gates driven by 12 V 1500 N linear actuators** with built-in limit switches at both bridge ends.

---

## 5. Power Budget & 5-Cloudy-Day Monsoon Sizing
Full load breakdown is in [`docs/power_budget.csv`](power_budget.csv) and simulated in [`docs/power_budget.py`](power_budget.py) (plot: [`results/phase2_battery_autonomy.png`](../results/phase2_battery_autonomy.png)).

- **Monsoon Irradiance Source:** **NASA POWER API** (`30.10°N, 78.29°E`, 2021–2024 daily `ALLSKY_SFC_SW_DWN`):
  - July–August climatological mean: `4.64 kWh/m²/day` (`p10 = 2.83 kWh/m²/day`)
  - **Worst observed 5-day rolling monsoon spell:** **`1.64 kWh/m²/day`**
- **Main Bridge Node (`20 W` PV + `12 V 10 Ah / 120 Wh` Lithium w/ BMS, 80% DoD = `96 Wh` usable):**
  - Normal daily load (incl. 25% margin): **`3.71 Wh/day`** (`18.56 Wh` over 5 days -> **5.2× reserve** even at zero sun).
  - Worst-case 24-h Level 3 Close storm (pulsed P10 sign + strobe + actuator): **`76.28 Wh/day`**.
  - Simulation over 5 cloudy days at `1.64 PSH` (with a full 24-h L3 closure on Day 4): minimum SoC = **`52.6%`** (`24.1%` even with **zero** solar input for 5 days!).
- **Far-End Bridge Node (`10 W` PV + `12 V 5 Ah / 60 Wh` Lithium w/ BMS, 80% DoD = `48 Wh` usable):**
  - Normal daily load (incl. 25% margin): **`2.92 Wh/day`**; L3 storm load: **`31.13 Wh/day`**.
  - Minimum SoC across the same 5-day `1.64 PSH` + 24-h storm scenario: **`63.3%`**.

---

## 6. Yearly Running Cost & Maintenance Schedule
Full breakdown is in [`docs/yearly_cost.csv`](yearly_cost.csv) — **Total Annual Operating Cost: `₹5,156/year`** (`~₹430/month`, including amortized battery/sensor replacement, SIM renewal, pre-monsoon servicing, and post-flood inspections).
- **Monthly:** Remote dashboard check of battery voltage trend, RSSI, and ultrasonic baseline.
- **Pre-Monsoon (May):** Clean solar panels, wipe ultrasonic transducer face, grease actuator clevis pins, verify enclosure silica gel & IP68 glands, run full L1→L2→L3 barrier test.
- **Post-Flood (after every Danger event):** Inspect under-deck bracket for debris snags, verify zero shift in mounting datum, test manual barrier reset switch.
