# Project Assumptions (Case 1: Highway Bridge Flood Early-Warning System)

All design and simulation assumptions are logged here from day one and kept synchronized with `config.yaml`.

## Site & Hydrological Assumptions
- The selected downstream public gauge represents the highway bridge cross-section; its water levels are used directly as the bridge water level.
- The physical ultrasonic sensor (`JSN-SR04T`, 0.25–4.50 m range) measures air-gap distance downward to the water surface from `deck_bottom = 6.359 m`. Below `1.86 m` stage (`air gap > 4.50 m`), no-echo readings are classified as valid low water (`LOW_WATER_BELOW_RANGE`), distinct from electrical timeout/disconnect (`SILENT`).
- For solar sizing, a representative high-monsoon Indian Himalayan foothill highway site (Rishikesh/Dehradun region, `30.10°N, 78.29°E`) is used, with worst-case 5-day monsoon rolling irradiance (`1.64 kWh/m²/day`) verified via the NASA POWER daily archive (2021–2024).
- Danger level (`99.5th percentile`), warning level (`98th percentile`), HFL (`max`), and bridge deck bottom (`HFL + 1.5 m`) are computed over valid samples of the full downloaded record as specified by the assignment brief, then locked in `config.yaml`.
- Alert-logic thresholds and virtual-sensor parameters are tuned **strictly on the earlier chronological training split** and frozen before evaluating on the unseen test split.
- Distinct flood events are separated by at least 24 hours below danger level.

## Evaluation Definitions
- **Danger crossing:** First sample of a flood event where the clean (ground-truth) bridge level >= `danger_level`.
- **Lead time:** `crossing_time - start_of_L3_episode_active_at_or_before_crossing` (minutes). If L3 fires after crossing, lead time is negative (counted as a miss).
- **False L3 alarm (strict):** A Level 3 episode where no clean danger crossing occurs within 12 hours after the L3 episode starts.
- **Device-fault alerts** (spike, stuck, silent) are tracked and reported separately from flood false alarms.

## Architecture & Hardware Assumptions
- Hybrid edge + cloud architecture: upstream gauge posts to the cloud server; bridge ESP32 runs local fallback logic (`final_state = max(local_state, remote_state)`) so lights and barriers operate even when network or server is down (Variant D).
- Barrier at each bridge end is a light-duty gate/arm driven by a 12 V linear actuator (full industrial highway boom barriers exceed the ₹25,000 budget).
- In Wokwi simulation, the 4G cellular link is modelled via Wi-Fi + MQTT, and the HC-SR04 part acts as a stand-in for a waterproof ultrasonic transducer (e.g., JSN-SR04T).
