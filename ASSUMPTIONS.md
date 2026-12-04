# Assumptions (Case 1: Highway Bridge Flood Early-Warning System)

These assumptions are kept in step with [`config.yaml`](config.yaml). The reasons behind the v2 changes are in [ISSUES_AND_FIXES.md](ISSUES_AND_FIXES.md).

## Site and hydrology
- **Hydrology:** the River Wharfe (UK EA, 15-min) is a proxy for the bridge. The Collingham gauge stands for the bridge cross-section; Addingham, 29.2 km upstream, is the upstream gauge.
- **Indian site:** hardware, prices, radio and solar data are for a site at 30.1° N, 78.3° E. A real deployment re-tunes thresholds on that river's own gauge history.
- **Site levels:** danger (P99.5), warning (P98), HFL (maximum) and deck bottom (HFL + 1.5 m) are computed on the full record, as the brief says, and locked in `config.yaml`.
- **Train-only fits:** thresholds and the virtual-sensor table are fitted on **2021–2023 only**; 2024–2025 is scored with frozen settings.
- **Flood events** are separated by ≥ 24 h below danger.
- **Rain:** Open-Meteo rain at the UK catchment feeds L1 (6-h total). It is never mixed with Indian weather.

## Sensor model (the logic never sees the clean gauge)
- **Sensor and mount:** JSN-SR04T ultrasonic on a drop bracket, face at **HFL + 0.5 m = 5.359 m**. Range 4.5 m, blind zone 0.25 m.
- **What it reports:** stage 0.859–5.109 m.
  - Below 0.859 m it reports `BELOW_RANGE`, which the logic treats as valid low water, not a fault.
  - A missing reading is `NO_DATA`.
- **Noise:** reading = true level + Gaussian noise (sd 4 mm), rounded to mm, drawn from its own RNG stream (seed 42).
- **Temperature:** speed of sound is corrected with a DS18B20 in firmware; the simulation assumes the correction works, with residual error inside the 4 mm noise.

## Faults (seed 42)
- **Required by the brief:**
  - 25 single-sample spikes (1–4 m), including a no-echo dropout and a blind-zone reading.
  - One 12 h stuck period (quiet, inside the sensor range).
  - One 6 h gap on a test flood's rising limb.
- **Stress tests:** a 12 h stuck on a rising limb (Run D), and the upstream feed removed for 48 h around a flood (Run E).

## Alert logic
- **Health priority:** SILENT > STUCK > SPIKE.
- **STUCK:** 12 exactly repeated readings, or 6 while the lagged upstream moves > 100 mm.
- **Spikes:** confirmed by 2 samples. The allowed step grows after a gap.
- **Upstream feed:** held through short dropouts; **UPSTREAM DOWN** after 4 missing samples, then bridge-only rules apply.
- **Virtual sensor:** a monotone piecewise-linear *median* transfer from the upstream level 420 min earlier. When it replaces a bad bridge reading, a 550 mm safety margin (P90 of the high-flow residual) is added.
- **Rate of rise:** least-squares slope over 5 samples (mm/h, integer).
- **Blind** (bridge unhealthy and no virtual sensor):
  - L1 always.
  - Escalate on the last level carried forward at the last fresh rate of rise.
  - L3 if already at L2 or above.
  - Never clear.
- **Clearing:** one level at a time after 2 h continuously clear.
- **Outputs at the bridge:** `max(server state, local state)` (Variant D).

## Evaluation
- **Crossing:** first sample of an event with the true level ≥ danger.
- **Lead:** crossing minus the start of the L3 episode active at the crossing. A start after the crossing is a miss.
- **False alarm (strict):** the true level does not reach the level of concern (L1: warning − 0.5 m, L2: warning, L3: danger) within max(episode end, start + 12 h). **Lenient:** not within 0.3 m of it.
- **Device-fault alerts** are reported separately (Table 4).

## Hardware and operation
- **Architecture:** the upstream gauge already exists, has mains power and posts to the agency server, as the brief states. The server cost is not in the BOM.
- **Outputs at each end:** printed retro-reflective sign + amber beacon (L2 CAUTION) + red beacon (L3 CLOSED) + gravity drop-arm barrier released by a 12 V solenoid latch.
- **Closing:** red flashes 2 min before the arm drops.
- **Reopening is manual,** after inspection. A power or network loss never opens or closes the arm.
- **Far end:** obeys the main node over 865–867 MHz LoRa. After 3 missed heartbeats it holds its outputs, turns amber on, and a device-fault alert is raised.
- **Power:** 20 W panel + lead-acid AGM (12 Ah main, 9 Ah far end) + lead-acid PWM controller per end.
  - Batteries are designed to 50 % discharge, with the controller's low-voltage disconnect as the floor.
  - Solar is derated to 60 % (PWM + dirt + heat).
  - Worst 5-day monsoon sun is 1.64 kWh/m²/day (NASA POWER, 2021–2024).
- **Load shedding:** below 11.9 V, beacons go to 50 % on-time; sensing, comms and the latch keep priority.
- **Prices** include GST, checked on 2026-12-03. Local fabrication and labour are estimates (marked in `bom.csv`).

## Variant C (pier tilt), all simulated
- **Pier and sensor:** 8 m pier; SCL3300-class inclinometer, noise 3 mdeg.
- **Thermal drift:** 1.5 mdeg/°C, lagging air temperature by 2 h, driven by the real record.
- **Scour model:** starts 12 h after the flood peak; 25 mdeg/day for 5 days, then 8 mdeg/day.
- **INSPECT:** |Δ| ≥ 50 mdeg for 6 h, or drift ≥ 20 mdeg/day.
- **CLOSE:** |Δ| ≥ 150 mdeg for 2 h, latched.
- **Who sets the thresholds:** the bridge engineer must set the real values.

## Wokwi
- **Stand-ins:** Wi-Fi + MQTT for 4G; HC-SR04 for the JSN-SR04T; servos for the drop arms; LEDs for the beacons; OLED for the sign.
