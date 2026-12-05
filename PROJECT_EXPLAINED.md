# The project explained: Highway Bridge Flood Early-Warning System

This file explains the whole project from start to finish in plain language:
- what problem it solves and how the system works;
- what every step of the alert logic (pseudo-code) means, with worked examples;
- how to read every results table and every plot;
- what each document and code file contains;
- the questions a reviewer is likely to ask, with honest answers.

Read it top to bottom once; after that, use the contents list to jump.

**Companion files**
- [README.md](README.md): how to run it.
- [ASSUMPTIONS.md](ASSUMPTIONS.md): every assumption in one list.
- [ISSUES_AND_FIXES.md](ISSUES_AND_FIXES.md): what was wrong in v1 and how v2 fixed it.
- [WOKWI_GUIDE.md](WOKWI_GUIDE.md): running the ESP32 simulation.

---

## Contents

1. [The problem in one page](#1-the-problem-in-one-page)
2. [How the system works during a flood (the story)](#2-how-the-system-works-during-a-flood-the-story)
3. [Architecture: what hardware is where](#3-architecture-what-hardware-is-where)
4. [The data: why a UK river, and what the numbers mean](#4-the-data-why-a-uk-river-and-what-the-numbers-mean)
5. [From clean data to what a real sensor would see: sensor model and faults](#5-from-clean-data-to-what-a-real-sensor-would-see-sensor-model-and-faults)
6. [The alert logic: pseudo-code explained step by step](#6-the-alert-logic-pseudo-code-explained-step-by-step)
7. [How the thresholds were tuned (without cheating)](#7-how-the-thresholds-were-tuned-without-cheating)
8. [How the results are scored: definitions and the five runs](#8-how-the-results-are-scored-definitions-and-the-five-runs)
9. [The results, table by table](#9-the-results-table-by-table)
10. [Every plot explained](#10-every-plot-explained)
11. [Hardware, BOM, power and communications](#11-hardware-bom-power-and-communications)
12. [Variants A–D](#12-variants-ad)
13. [Firmware: ESP32 and Python parity](#13-firmware-esp32-and-python-parity)
14. [The documents (`docs/`) and what is in each](#14-the-documents-docs-and-what-is-in-each)
15. [The code: what each file does and how data flows](#15-the-code-what-each-file-does-and-how-data-flows)
16. [Limitations, stated honestly](#16-limitations-stated-honestly)
17. [Questions a reviewer may ask, with answers](#17-questions-a-reviewer-may-ask-with-answers)
18. [Glossary](#18-glossary)

---

## 1. The problem in one page

A highway bridge crosses a river that can rise **more than 2 m in 3 hours**. Twice, traffic was still on the bridge when floodwater reached it. The case study asks for a system that **warns people and closes the bridge in time**, at a site with **no mains power and weak mobile signal**. A gauge **upstream** of the bridge already exists, with mains and good signal.

**What the brief demands, and where this project meets it**

| Brief requirement | Target | Result in this project |
|---|---|---|
| Close (Level 3) early enough | ≥ 60 min before danger level | Median **195 min**; **15 of 16** floods ≥ 60 min (**6/6** in the unseen test years) |
| Few false closures | ≤ 2 per year | **1.40 per year** (train 1.00, test 2.00) |
| Cost | < ₹25,000 incl. installation + 1-year data | **₹24,717** for both bridge ends |
| Power | Survive 5 cloudy days | Passes with the worst real monsoon week **and** the longest simulated alert running |
| Faults to survive | ≥ 20 spikes, a 12 h stuck sensor, a 6 h gap during a flood | 25 spikes, 12 h stuck, 6 h gap: all handled, none caused a missed or false closure |
| Logic must use… | rate of rise, upstream gauge, ignore spikes, detect stuck/silent, 2 h to clear | All present (section 6) |
| Honest testing | Chronological train/test split | Tuned on 2021–2023, scored on 2024–2025 |
| Outputs | CAUTION/CLOSED sign, red lights, barrier at both ends | Printed sign + amber and red LED beacons + gravity drop-arm barrier at each end |
| Deliverables | Design pack PDF, repo + README (≤ 5 commands), 12–15 slide PPT | `docs/design_pack.pdf`, this repo (4 commands), `docs/Flood_EWS_Presentation.pptx` (14 slides) |

**The three alert levels**

| Level | Name | Who is told | What happens on the road |
|---|---|---|---|
| L0 | Normal | - | Nothing |
| L1 | Watch | Site engineer (SMS/app) | Nothing on the road; the engineer keeps an eye on it |
| L2 | Caution | Engineer + highway patrol | **Amber beacons** flash under the sign at both ends |
| L3 | Close | Engineer + patrol (SMS fallback) | **Red beacons** at both ends; **2 min later the drop arms fall** |

Reopening is **manual**: the patrol or engineer inspects the bridge and re-arms the barrier. A power or network loss never opens or closes the arms.

---

## 2. How the system works during a flood (the story)

Follow one real flood, **Event 12 (21–22 January 2024, test period)**. The numbers come from the replay data.

1. **07:15:** the upstream gauge (Addingham, 29 km upstream) starts rising at 270 mm/h. **L1 Watch**: the site engineer gets a message. At the bridge the water is so low it is below the sensor's range.
2. **14:00:** water reaches the bridge's sensor range and rises fast enough for L1 again. It briefly clears at 19:00.
3. **20:00:** the bridge is at only 1.85 m, well below warning (2.31 m). But the **forecast** (built from the upstream level 4 h ago) says the bridge will reach 2.312 m in about 3 h. **L2 Caution**: the patrol is told and the amber beacons start flashing.
4. **22:45:** the bridge is at 2.49 m. The forecast now says **3.13 m in 3 h**, above danger (3.115 m). **L3 Close**: red beacons, then the arms drop 2 minutes later.
5. **02:45 next day:** the river actually crosses danger level. The bridge closed **240 minutes earlier**.
6. **Next afternoon:** the river falls. The alert steps down one level at a time, each only after **2 hours continuously** below a clear line. The barrier stays down until a person inspects and re-arms it.

**Why the upstream gauge matters so much:** a flood wave takes about **7 hours** (420 min) to travel from Addingham to the bridge. Whatever happens upstream now tells you what the bridge will see in 7 h. The bridge sensor alone can only see the water once it arrives. That is why the bridge-only fallback gives shorter warnings (section 9, Table 1C).

---

## 3. Architecture: what hardware is where

![System diagram](results/phase2_system_diagram.png)

There are three places:

1. **Upstream gauge (already exists, not in the BOM):** mains power, good signal, already posts its level to the agency server every 15 min.
2. **Server (agency/cloud, not in the BOM):** runs the **full logic**: bridge reading + upstream level + rain + virtual sensor + forecast. It sends SMS/app alerts and the decided state back to the bridge over MQTT.
3. **The bridge (₹24,717, two ends):**
   - **End A (main node):** ESP32 + JSN-SR04T ultrasonic on a drop bracket + DS18B20 temperature probe + A7670C 4G modem + LoRa radio + sign, beacons and drop arm + 20 W panel + 12 Ah battery.
   - **End B (far node):** ESP32 + LoRa radio + sign, beacons and drop arm + 20 W panel + 9 Ah battery. It obeys end A over **865–867 MHz LoRa** across the bridge.

**The key safety idea (Variant D):** the bridge ESP32 runs its own **bridge-only copy** of the logic all the time. The outputs follow:

> **outputs = max(server state, local state)**

If 4G drops, or the server crashes, or the server is slow, the bridge still closes itself when its own sensor sees danger. The server can only make things **more** cautious, never less.

---

## 4. The data: why a UK river, and what the numbers mean

### 4.1 Why a UK river for an Indian site?
The logic needs **two gauges on the same river, 15-minute readings, several years, and several real floods**, so it can be trained on some years and tested on others. No open Indian archive offers that: CWC and state data are mostly hourly or daily, gappy, or not public. The UK Environment Agency publishes exactly this, free, under the Open Government Licence.

So the **River Wharfe is a hydrological stand-in** for "a river with an upstream gauge 7 h away". Everything **physical** is Indian:
- prices from Indian sellers, with GST;
- the 865–867 MHz licence-free radio band;
- an Indian SIM plan;
- NASA solar data for an Indian site (30.1° N, 78.3° E, Uttarakhand foothills).

UK rain is used **only** with the UK river; Indian weather is never mixed into the river logic.

The honest limit: Indian monsoon rivers are often **flashier** (they rise faster, with shorter travel times). Section 9.5 tests 1.25×, 1.5× and 2× faster rivers. A real Indian bridge must **re-tune the thresholds on its own gauge history**, using the same `tune.py`.

### 4.2 Which gauges
- **Upstream:** Addingham. **Bridge:** Collingham. They are 29.2 km apart.
- Chosen by `src/screen_rivers.py`, which screened up to 80 UK gauge pairs 10–50 km apart and scored the top 10 on 5-year records (`results/river_screening_scorecard.csv`).
- This pair ranked **4th by score**, but was chosen because:
  - it has **more danger crossings than ranks 1–3** (16 vs 11–13), and you need enough floods for both a training set and a test set;
  - its bridge data is only **0.01 % missing**;
  - the 3rd-ranked pair ends at a sluice, which distorts levels.

### 4.3 What the site levels mean (all in metres of stage at the bridge gauge)

| Level | Value | How it was set |
|---|---|---|
| Median | 0.658 m | Typical river level |
| **Warning** | **2.311 m** | 98th percentile of the 5-year record (exceeded 2 % of the time) |
| **Danger** | **3.115 m** | 99.5th percentile: the level at which the bridge must already be closed |
| HFL (highest flood level) | 4.859 m | Highest level in the record (Feb 2022) |
| Deck bottom | 6.359 m | Assumed HFL + 1.5 m freeboard |

### 4.4 The 7-hour travel time (lag)
The time is found by **cross-correlating the 15-minute rises** of the two gauges: shift the upstream series until its rises line up best with the bridge's. The best match is at **420 min (7 h)**, and the training years alone give the same answer. Individual floods range from 405 to 825 min, peak to peak. See plot `phase1_lag_xcorr.png`.

### 4.5 Train/test split
- **Train: 2021–2023**, with 10 danger crossings. Thresholds and the virtual-sensor table are fitted here only.
- **Test: 2024–2025**, with 6 crossings. Scored with frozen settings, as if the system had been installed on 1 January 2024.

The split is by date (chronological), never random: random splitting would leak information from the same flood into both sets.

---

## 5. From clean data to what a real sensor would see: sensor model and faults

The EA gauge record is "perfect" data. A real bridge sensor is not. So the logic **never sees the clean gauge**; it sees a modelled ultrasonic reading (`src/inject_faults.py`).

### 5.1 Sensor geometry
The ultrasonic hangs on a **drop bracket** with its face at **HFL + 0.5 m = 5.359 m**. It measures the **air gap** down to the water, and the stage is face level minus air gap.

| Quantity | Value |
|---|---|
| Sensor range | 4.5 m, so it sees water down to 5.359 − 4.5 = **0.859 m** (the "floor") |
| Blind zone | 0.25 m, so the highest stage it can read is 5.109 m (above the HFL) |
| Air gap at warning / danger / HFL | 3.05 m / 2.24 m / 0.50 m |

- When the water is **below 0.859 m**, there is no echo within range and the sensor reports **BELOW_RANGE (code −2)**. That is **valid low water, not a fault**; the logic treats it as "level = 0.859 m".
- When the sensor sends **nothing** (cable, power or frame error), that is **NO_DATA (code −1)**, which counts towards SILENT.

*Why the drop bracket?* v1 hung the sensor at the deck soffit (6.36 m). With a 4.5 m range it was then blind below 1.86 m: 95 % of the time, including the whole L1/L2 band. This was one of the biggest fixes (ISSUES_AND_FIXES H1).

### 5.2 Noise
Reading = true level + Gaussian noise (sd 4 mm), rounded to whole mm, from its own random stream (seed 42). In the field, the DS18B20 corrects the speed of sound for temperature (0.17 % per °C); the leftover error is assumed to be inside the 4 mm.

### 5.3 The injected faults (seed 42, so they are identical on every run)

| Fault | Details | Required by the brief? |
|---|---|---|
| 25 debris spikes | Single-sample jumps of 1–4 m, including one no-echo dropout and one blind-zone reading | Yes (≥ 20) |
| 12 h stuck | 48 samples frozen at exactly 1.193 m from 2024-03-01 00:00 (quiet river) | Yes |
| 6 h gap during a flood | 24 missing samples on the rising limb of Event 15 (31 Dec 2024 22:45 → 1 Jan 04:30) | Yes |
| Stress: stuck on a rising limb | 12 h frozen at 2.448 m during Event 12 (Run D) | Extra |
| Stress: upstream offline | Upstream feed removed for 48 h around Event 16 (Run E) | Extra |
| Real upstream outage | A genuine 48 h gap in the Addingham feed (8–10 June 2024), already in the EA data | Real, not injected |

---

## 6. The alert logic: pseudo-code explained step by step

The logic is one function, `step_alert_logic()`. It is called **once every 15 minutes** with three inputs:
- the raw bridge reading (mm, or the code −1/−2);
- the upstream level (mm or missing);
- the 6-hour rain total.

It keeps a small memory (`AlertState`) between calls.

It is written **twice**, in Python (`src/alert_logic.py`) and in C++ (`wokwi/flood_logic.h`), and both give identical answers on every sample (section 13). Everything is **integer millimetres and mm/h**, which is why the two languages can agree exactly.

### 6.1 The pseudo-code (as in the design pack, with the tuned values filled in)

W = warning = 2311 mm, D = danger = 3115 mm.

```
EVERY 15 MIN, inputs: bridge reading (mm, NO_DATA or BELOW_RANGE), upstream level (mm or NO_DATA),
                      6-h rain (server only)
 1  CLEAN bridge:   BELOW_RANGE -> use sensor floor (859 mm), it is low water, not a fault
                    reject < 0 or > deck bottom; a jump > 600 mm x (missed samples + 1) is held 1 sample
                    and accepted only if the next sample agrees (debris spike filter)
 2  UPSTREAM feed:  hold last value through short dropouts; 4 missing -> UPSTREAM DOWN (device alert),
                    bridge-only rules from here on
 3  HEALTH:         SILENT  if 2 samples missing (30 min)
                    STUCK   if 12 identical readings, or 6 while the lagged upstream moved > 100 mm
                    SPIKE   if step 1 held a jump        -> each is a DEVICE alert to the engineer, never a flood alarm
 4  VIRTUAL SENSOR: b_hat = table(upstream 420 min ago), monotone median fit on 2021-2023 only
                    table (upstream mm -> bridge mm): 170->440, 400->633, 600->896, 800->1184, 1000->1564,
                    1200->2012, 1400->2464, 1600->3028, 1800->3383, 2000->3734, 2200->4771
                    pred = table(upstream 240 min ago) = bridge level ~3 h ahead
 5  LEVEL USED:     if STUCK/SILENT and b_hat known: b = b_hat + 550 mm (errs high)  else b = cleaned reading
                    rate = least-squares slope of b over the last 5 samples (mm/h); urate = same for upstream
 6  RAISE AT ONCE (W = 2311, D = 3115 mm):
    L1 watch:   rain6 >= 30 mm OR urate >= 250 OR rate >= 250 mm/h OR b >= W-400
    L2 caution: b >= W OR pred >= W-0 OR (b >= W-300 AND rate >= 300)
                OR (urate >= 400 AND upstream >= 1200)
    L3 close:   b >= D-100 OR pred >= D-0 OR (b >= D-450 AND rate >= 300)
                OR (sensor bad AND pred >= D-150)
    upstream down / bridge-only (Variant D): same rules without pred, urate and rain
 7  BLIND (sensor bad AND no virtual sensor): L1 always; carry the last level forward at the last fresh
                    rate of rise and escalate on it; L3 if already >= L2; never clear while blind
 8  CLEAR:          step down ONE level only after 8 samples (2 h) continuously below the clear line
                    (L3: b and pred < D-300, rate <= 100; L2: < W-300; L1: < W-500)
 9  OUTPUTS at the bridge = max(server state, local bridge-only state)
    L1 -> SMS/app to site engineer | L2 -> + highway patrol, amber beacons both ends
    L3 -> engineer + patrol, red beacons, latch release 2 min later (arm drops), far end via LoRa
```

The numbers are taken from `config.yaml` (written by `tune.py`). `docs/build_design_pack.py` generates this block from the config, so the PDF never drifts from the code.

### 6.2 Step by step, in plain words

#### Step 1: Clean the bridge reading
- **BELOW_RANGE → 859 mm.** No echo means the water is below the sensor's reach: low water, a normal state.
- **Physically impossible values are rejected:** below 0, or above the deck bottom (6.359 m). Such a sample counts as "missing".
- **The spike filter.** Floating debris, a bird or spray can give one crazy reading. The river cannot move more than about 400 mm in 15 min (the fastest rise in the training data was 407 mm), so the limit is set at **600 mm per sample**:
  - A jump bigger than that is **held**: the logic keeps the previous value for one sample and remembers the suspicious one.
  - If the **next** sample agrees with it (within 600 mm), the jump was real and is accepted. If not, it was a spike and is discarded.
  - Cost: a real jump is accepted 15 min late. Benefit: a single spike can never move the alert.
- **After a gap the limit grows:** allowed jump = 600 mm × (missed samples + 1). After a 6 h gap the river may genuinely have risen 2 m; without this rule the first good reading after a gap would be wrongly rejected as a spike. This was the v2 fix for Event 15 in bridge-only mode.

#### Step 2: Clean the upstream feed (server only)
The upstream gauge reports over the internet, so short dropouts are normal. The last value is **held** through a short dropout. After **4 missing samples (1 h)** the feed is declared **UPSTREAM DOWN**. A device alert goes to the engineer, and the logic switches to **bridge-only rules** (no forecast).

#### Step 3: Judge the sensor's health
- **SILENT:** 2 missing samples in a row (30 min).
- **STUCK:** a live ultrasonic **always jitters** by a few mm. A frozen one sends the **exact same number** again and again. So:
  - **12 identical readings (3 h)** anywhere → STUCK;
  - **6 identical readings (1.5 h)** while the upstream level 7 h earlier was changing by more than 100 mm → STUCK sooner. The river at the bridge *should* be moving then.
  - BELOW_RANGE readings are legitimately constant and are not counted.
- **SPIKE:** step 1 held a jump this sample.
- Priority: SILENT > STUCK > SPIKE.
- These are **device alerts** (to the engineer: "check the sensor"), **never flood alarms**. Table 4 reports them separately.

#### Step 4: Virtual sensor and forecast
The **virtual sensor** is a lookup table that turns an upstream level into an expected bridge level 7 h later. It was fitted on 2021–2023 only, as the **median** bridge level for each upstream band. It is monotone: more water upstream always means more at the bridge.

Example: upstream = 1,500 mm lies between the knots 1,400 → 2,464 and 1,600 → 3,028. Interpolate: 2,464 + (3,028 − 2,464) × 100/200 = **2,746 mm** at the bridge in 7 h.

Two uses:
- **b_hat (now)** = table(upstream 420 min ago): what the bridge **should be reading now**. It replaces the sensor when the sensor is bad.
- **pred (3 h ahead)** = table(upstream 240 min ago). Water seen upstream 240 min ago arrives 420 min after it was seen, i.e. **180 min from now**. This forecast is what gives the long warnings.

#### Step 5: Choose the level to use (`b_eff`)
- Sensor healthy → use the cleaned reading.
- Sensor STUCK or SILENT, and the virtual sensor available → use **b_hat + 550 mm**. The 550 mm margin (the 90th percentile of the table's error in high flows) makes the substitute **err high**: when you cannot see the river, assume it is worse.
- **Rate of rise** = least-squares slope over the last 5 samples (1 h), in mm/h. It is much less jumpy than "now minus 1 h ago".
  - Formula: rate = 2 × (2 × (x4 − x0) + (x3 − x1)) / 5. Example: readings 1000, 1020, 1040, 1060, 1080 (20 mm per 15 min) → 2 × (2 × 80 + 40)/5 = **80 mm/h**. ✓
- `urate` is the same slope for the upstream gauge.

#### Step 6: Raise conditions (escalate immediately)
Each level fires if **any** of its conditions is true. In plain words:

| Level | Condition | Meaning |
|---|---|---|
| **L1** | rain6 ≥ 30 mm | Heavy rain in the last 6 h |
| | urate ≥ 250 mm/h | Upstream rising fast: a wave is coming |
| | rate ≥ 250 mm/h | Bridge rising fast |
| | b ≥ 1,911 mm | Within 0.4 m of warning |
| **L2** | b ≥ 2,311 | At warning level now |
| | pred ≥ 2,311 | Warning level forecast within 3 h |
| | b ≥ 2,011 and rate ≥ 300 | Close to warning and rising fast |
| | urate ≥ 400 and upstream ≥ 1,200 | Upstream high and surging |
| **L3** | b ≥ 3,015 | Within 0.1 m of danger now |
| | pred ≥ 3,115 | **Danger forecast within 3 h**: the main source of lead time |
| | b ≥ 2,665 and rate ≥ 300 | Within 0.45 m of danger and rising fast |
| | sensor bad and pred ≥ 2,965 | Can't trust the bridge sensor, so act on a slightly lower forecast |

**Bridge-only rules** (upstream down, or Variant D at the bridge): the same rules **without** pred, urate or rain. The bridge then only knows its own level and rate.

#### Step 7: BLIND, the fail-safe
"Blind" means the bridge sensor is bad **and** there is no virtual sensor: upstream down, or the local bridge-only logic. Then:
- **L1 always:** the engineer must know the system cannot see the river.
- **Dead reckoning:** take the last trustworthy level and assume it keeps rising at the last trustworthy rate.
  - projected level = b + rate × elapsed time.
  - Example: last good level 2,400 mm, rising 400 mm/h, blind for 1 h → projected 2,800 ≥ D − 450 = 2,665 → **L3**.
- **If it was already at L2 or above → L3:** losing the sensor during a warning closes the bridge.
- **Never clear while blind:** you cannot declare "safe" if you cannot see.

#### Step 8: Clearing, with hysteresis
- **Up is instant, down is slow.** The alert steps down **one level at a time**, and only after **8 consecutive samples (2 h)** below a clear line that sits **below** the raise line:

  | Step down | Clear line |
  |---|---|
  | L3 → L2 | b < 2,815 **and** pred < 2,815 **and** rate ≤ 100 mm/h |
  | L2 → L1 | b < 2,011 and pred < 2,011 and rate ≤ 100 |
  | L1 → L0 | b < 1,811, no L1 condition, rate ≤ 100 |

- The gap between raise and clear lines stops **flapping** (on/off/on) when the river hovers near a threshold. One sample above the line resets the 2 h counter.

#### Step 9: Outputs
- The bridge shows **max(server state, local state)**.
- L3 sequence: red beacons → 2 min → solenoid latch releases → gravity arm drops.
- The far end follows over LoRa. If it misses 3 heartbeats, it **holds** its current outputs, turns amber on and raises a device alert. It never drops its arm on a lost link alone.

---

## 7. How the thresholds were tuned (without cheating)

`src/tune.py` runs a **grid search on the training years only** (2021–2023), in stages:

1. **L3 first** (192 combinations of forecast horizon, margins and rate thresholds): pick the combination with the **most floods warned ≥ 60 min**, subject to **≤ 1.0 false L3 per year on train**. That is **half** the brief's limit, to leave headroom for unseen years.
2. **L2 next** (24 combinations): fewest false alarms with ≥ 120 min lead in ≥ 90 % of training floods.
3. **L1 last** (32 combinations): the same with ≥ 180 min.

The chosen values are frozen into `config.yaml`; the test years are then run once.

**Honesty note:** the v1 test results had been looked at before v2, so the test years are not perfectly "blind". The sensitivity table shows a margin of −50 mm would give 1.0 false L3/yr on the full record. Choosing it now would mean tuning on the test years, so it was deliberately **not** used.

---

## 8. How the results are scored: definitions and the five runs

### 8.1 Definitions
- **Flood event:** a period above danger level; two events must be separated by ≥ 24 h below danger.
- **Crossing:** the first sample of an event where the **true (clean) level** ≥ 3.115 m.
- **Lead time:** crossing time minus the **start of the L3 episode that is active at the crossing**. If L3 starts after the crossing, that is a **miss** (negative lead).
- **False alarm (strict):** an alert episode where the true river never reaches the "level of concern" during the episode, or within 12 h of its start. The levels of concern are:
  - L1: warning − 0.5 m;
  - L2: warning;
  - L3: danger.
- **Lenient false alarm:** not even within 0.3 m of that level. "Lenient 0" means every false L3 was a near-miss.
- **Device faults** (SPIKE/STUCK/SILENT/UPSTREAM DOWN/BLIND) are counted separately; they are never flood alarms.

### 8.2 The five runs (`src/simulate.py`)

| Run | Input data | Logic | Purpose |
|---|---|---|---|
| A | Modelled sensor, **no injected faults** | Full | Healthy baseline; shows nuisance device alerts from real data gaps |
| **B** | **The brief's faults** (25 spikes, 12 h stuck, 6 h flood gap) | **Full** | **The scored run**: all headline numbers |
| C | Same as B | **Bridge-only** | Variant D: what happens if the server or 4G is down |
| D | Stuck 12 h on a rising limb | Full | Stress test of stuck detection mid-flood |
| E | Upstream feed removed 48 h around Event 16 | Full | Upstream outage during a flood |

---

## 9. The results, table by table

All tables are in `results/RESULTS.md` and as CSVs in `results/`.

### 9.1 Table 1: every danger crossing (Run B) → `table1_events_B_faulty_full.csv`

**How to read a row** (Event 12):

| event_id | period | crossing_time | peak_m | up_peak_lag_min | l1_time | l2_time | l3_time | l1_lead | l2_lead | l3_lead | target_met_60m |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12 | test | 2024-01-22 02:45 | 3.531 | 555 | 01-21 20:00 | 01-21 20:00 | 01-21 22:45 | 405 | 405 | **240** | True |

- The river crossed danger at 02:45 and peaked at 3.53 m.
- The upstream peak arrived at the bridge 555 min later.
- L3 started at 22:45, **240 min before** the crossing, so the target was met.
- L1 and L2 started 405 min before.

**What to notice**
- **15 of 16** crossings got ≥ 60 min. Median **195 min**; test years median 210 min; **all 6 test floods met the target**.
- **Event 7 (train), 45 min: the only short lead.**
  - Rain fell **between** the two gauges (below Addingham). The bridge rose while the upstream gauge stayed low, so the forecast saw nothing.
  - L3 came from the bridge's own level and rate rules.
  - No upstream-based method can see rain that falls downstream of the upstream gauge.
- **Event 15 (test), 225 min, despite the 6 h sensor gap** on its rising limb. The virtual sensor and forecast carried the logic through the outage.
- **Event 11, L1 lead 8,505 min:** not an error. L1 stayed on continuously from Event 10 through a wet week until Event 11.
- `notes`: `SPIKE_02` means a spike was injected near that event; `GAP_FLOOD_TEST` marks the brief's 6 h gap.

### 9.2 Table 1C: the same floods, bridge-only logic (Run C, Variant D) → `table1_events_C_faulty_local.csv`
- **11 of 16** ≥ 60 min, against 15/16 with the server. This is the price of losing the upstream gauge's 7 h head start.
- Event 15 is a **miss (−45 min)**. It is a double fault: no network **and** the bridge sensor dead for the whole rise. The engineer still got L1 about 5 h before the crossing, and the bridge closed 45 min after it.
- This run shows why the design runs **both** paths: the server for lead time, the local logic as a safety net.

### 9.3 Table 1E: upstream gauge offline around Event 16 (Run E)
- Lead falls from **195 min to 45 min**: with the upstream gauge gone, the server also falls back to bridge-only rules.
- This is listed as a limitation. A second upstream source, or a bridge rain gauge, would reduce it.

### 9.4 Table 2: false alarms and alert durations → `table2_false_alarms.csv`

| Column | Meaning |
|---|---|
| `episodes_total` | All alert episodes at that level (true and false) |
| `train/test/total_false_strict` | Count of strict false alarms |
| `per_year_strict` | False alarms per year over the 5 years (**the brief's metric for L3**) |
| `train/test_per_year_strict` | The same, per period |
| `*_lenient` | Lenient false alarms (not even within 0.3 m) |
| `median/max_episode_h` | Typical and longest alert duration |
| `hours_per_year` | Total hours per year spent at that level or above |

**Run B (the scored run):**

| Level | False / yr | Train / test | Longest episode | What it means |
|---|---|---|---|---|
| L3 Close | **1.40** | 1.00 / **2.00** | 40.8 h | Within the brief's limit of 2. Test is exactly at the limit. All 7 false L3s came within 0.3 m of danger (lenient = 0). |
| L2 Caution | 4.0 | 3.67 / 4.5 | 98.8 h | Amber beacons only; acceptable |
| L1 Watch | 24.8 | 20.0 / 32.0 | 186 h | Messages to the engineer only; cheap, and by design sensitive |

**Notice:** Runs A (no faults) and B (faults) give **identical** L2/L3 numbers. The injected faults changed **nothing** about flood alarms, which is the point of the cleaning and health logic.

Run C (bridge-only) has **fewer** false alarms (L3 0.8/yr) but shorter leads. That is the classic trade-off: earlier warnings come with more false alarms.

### 9.5 Table 3: fault handling → `table3_fault_handling.csv`

| Fault | Detected? | How fast | Effect |
|---|---|---|---|
| 25 debris spikes | 24/25 flagged; the 25th happened to equal the true level (harmless) | Same sample | **0** spikes changed the alert |
| 12 h stuck (quiet river) | Yes | 150 min | Virtual sensor used; device alert; no false flood alarm |
| 6 h gap (Event 15) | Yes (SILENT) | 15 min | Virtual sensor; L3 still 225 min early |
| Stress: stuck on a rising limb | Yes | 60 min | L3 already active, kept |
| Real upstream outage (June 2024) | Yes | 60 min | Bridge-only rules; river low, no alarm |
| Stress: upstream offline 48 h | Yes | 60 min | Bridge-only rules (Run E) |

Why the quiet stuck took 150 min: the faster 6-sample rule needs the upstream to be moving. On a quiet river only the 12-sample (3 h) rule applies, and it counts from the first repeated reading.

### 9.6 Table 4: device-fault alerts → `table4_device_faults.csv`
- **Run A (no injected faults):** STUCK 0, SPIKE 0, SILENT 3, UPSTREAM_DOWN 1. The SILENTs and the upstream outage are **real gaps in the EA data**, so the false-STUCK rate on 5 years of real data is **zero**.
- **Run B:** SPIKE 24, STUCK 1, SILENT 4 (3 real + the brief's gap), UPSTREAM_DOWN 1.
- **Run C:** BLIND 5. Without the upstream gauge there is no virtual sensor, so SILENT or STUCK periods become BLIND and the fail-safe rules apply.

### 9.7 Sensitivity → `sensitivity.csv`

| Sweep | What was changed | What it shows |
|---|---|---|
| `margin3_up_mm` (−150 … +250 mm) | How close the forecast must get to danger before L3 | The **lead-vs-false-alarm dial**. +50 mm gives more lead but 2.0 false/yr; −150 mm gives 0.8/yr but less lead. The tuned 0 mm sits in between. |
| `lag_error_min` (±60 min) | What if the travel time were wrong by up to an hour | Still 15/16 and 1.4/yr: the logic is not fragile to the lag estimate |
| `extra_sensor_noise_mm` (+15 … +50 mm) | A noisier sensor | Up to +15 mm, no change. +30 mm or more pushes false L3 to 2.0–2.4/yr, which is why sensor quality and placement matter. |
| `flashiness_x` (×1.25, ×1.5, ×2) | Hydrographs compressed in time to mimic **faster, Indian-like rivers** | At 1.5× (lag 285 min), lead still meets 16/16 but false L3 rises to 2.2/yr. At 2×: 13/15 and 3.8/yr. **A flashier real river must be re-tuned on its own data.** |

---

## 10. Every plot explained

All plots are in `results/`, at 200 dpi. Made by `src/prepare.py` (phase1), `docs/power_budget.py` and `docs/draw_system_diagram.py` (phase2), `src/plots.py` (phase4) and `src/tilt_sim.py` (Variant C).

### `phase1_river_overview.png`: the 5-year river record
- **Top panel:** the bridge gauge (blue), 2021–2025, with the warning (orange dotted), danger (red dashed) and HFL lines. Red dots mark the **16 danger crossings**; the black dashed line is the **train/test split** (1 Jan 2024).
- **Bottom panel:** the upstream gauge (green), with rain bars (right axis).
- **Read it for:** floods are winter-heavy and rare; the bridge spends 98 % of its time below warning; the upstream peaks line up with bridge peaks. There are 10 crossings before the split and 6 after.

### `phase1_lag_xcorr.png`: the travel time
- The x-axis is the shift (hours) applied to the upstream series; the y-axis is how well upstream rises match bridge rises (correlation).
- **Read it for:** a clear single peak at **7.0 h (420 min)**, r = 0.44. That is the lag the logic uses. The broad shoulder (5–10 h) shows travel times vary between floods.

### `phase2_system_diagram.png`: the architecture
The upstream gauge, the server, bridge end A and end B, and every link: 4G/MQTT, SMS, LoRa 865 MHz, sensor wiring and outputs. Use it to explain section 3.

### `phase2_battery_autonomy.png`: will the batteries last?
- Battery state of charge (%) over 5 days for both nodes.
- **Solid lines:** the worst real 5-day monsoon sun (1.64 kWh/m²/day) **with the beacons on for 99 h**, the longest alert in the 5-year simulation (shaded). Both end at about 54 %, above the **50 % design limit** → pass.
- **Dashed lines:** **no sun at all** with the lights on. This goes beyond the brief. The batteries reach the low-voltage disconnect (20 %) after about 76–87 h, so the firmware sheds load: beacons drop to 50 % on-time below 11.9 V.
- **Read it for:** the brief's case passes with margin; the extreme case is handled by load shedding, not by luck.

### `phase4_main_record.png`: every alert over 5 years
- The bridge level with markers where each alert **started**: green triangles L1, orange squares L2, red dots L3.
- **Read it for:**
  - Most red dots sit just before a crossing (shaded bands).
  - The few red dots on peaks that did not cross danger are the false L3s; they are all on near-miss floods (2.8–3.1 m).
  - L1 is frequent by design (engineer only).

### `phase4_event_zooms.png`: eight floods close up
- Each panel shows ±18 h around one crossing: the bridge clean level (blue), the upstream (green dash-dot), the danger crossing (red vertical line), the L3 start (purple dashed) and the **alert state as a staircase** (grey, right axis 0–3).
- **Read it for:**
  - The staircase climbs L1 → L2 → L3 well before the blue line crosses danger.
  - The upstream curve rises hours before the bridge curve.
  - The state stays at L3 until well after the peak, then steps down slowly (hysteresis).
  - The title of each panel gives the lead (e.g. Event 12: 240 min).

### `phase4_fault_demo.png`: the three main faults
1. **Top: a debris spike (SPIKE_03).** The raw reading (red) jumps to 5.1 m for one sample; the cleaned level (blue) ignores it, and the state (grey) does not move.
2. **Middle: stress test, sensor frozen 12 h on Event 12's rising limb.**
   - The red line is the stuck sensor, flat at 2.45 m. The green dotted line is the true river, which the logic never sees.
   - After detection, the blue virtual-sensor level takes over and **errs high** (about 4.3 m vs a true 3.5 m), because of the 550 mm margin.
   - The state goes to L3 and stays there. Erring high is intended: when blind, be cautious.
3. **Bottom: the brief's 6 h gap on Event 15 (shaded).**
   - The raw data stops.
   - The virtual sensor (blue) follows the true rise (green), from upstream readings 7 h earlier, plus the margin.
   - The state reaches L3 at 00:15, 225 min before the 04:00 crossing.

### `phase4_lead_time_bars.png`: lead per flood, full vs bridge-only
- Blue bars: full logic. Orange bars: bridge-only (Variant D). The red dashed line is the 60 min target; the black dotted line separates train from test.
- **Read it for:**
  - Blue clears the target everywhere except E7.
  - Orange is shorter (11/16), and E15 is negative (a miss) in bridge-only mode.
  - This one picture sums up why the upstream gauge matters.

### `phase4_tradeoff_curve.png`: tuning on train only
- Each dot is one of the 192 L3 parameter combinations, evaluated on 2021–2023 only.
  - x-axis: false L3 per year.
  - y-axis: median lead.
  - Colour: how many of the 10 training floods got ≥ 60 min.
- The red star is the **chosen operating point**: 1.00 false/yr, 150 min median lead on train, 9 of 10 floods.
- The grey dotted line is the tuning cap (1/yr); the red dashed line is the brief's limit (2/yr).
- **Read it for:** more lead costs more false alarms. The chosen point is the best lead available while keeping half the false-alarm budget in reserve.

### `variantC_tilt.png`: pier scour (Variant C)
- **Top:** the bridge level around the 1 Jan 2025 flood.
- **Middle:** the simulated pier tilt (milli-degrees), including a daily thermal cycle driven by real air temperature, noise and spikes, plus a 24 h mean. After the flood, scour makes the pier lean progressively.
- **Bottom:** the tilt alert state: OK → **INSPECT** (84 h after the peak) → **CLOSE** (227 h after the peak, latched).
- **Read it for:**
  - Scour danger shows up **days after** the flood, when the river is low again. A water-level system alone would never catch it.
  - With no scour, there were 0 false alarms even at 2× thermal swing or 3× noise.

---

## 11. Hardware, BOM, power and communications

### 11.1 Sensors (why these)

| Option | Cost | Verdict | Why |
|---|---|---|---|
| **JSN-SR04T ultrasonic + DS18B20** | ₹345 + ₹70 | **Selected** | Non-contact: hangs above the debris and silt; sealed probe; cheap spare. Weak points: a 0.25 m blind zone and temperature sensitivity (corrected); condensation is caught by the STUCK/SILENT logic. |
| DFRobot A02YYUW (IP67) | ₹1,660 | First upgrade if budget allows | Better sealing, 3 cm blind zone, but +₹1,315 and there is no headroom |
| 24/80 GHz radar | ₹18k–45k | Rejected | Best technically, but uses most of the budget |
| Submersible pressure | ₹2.5k–6k | Rejected | Logs and silt bury it; the cable snags |
| Float + stilling well | ₹8k + civil | Rejected | Civil work; silts up |

### 11.2 Outputs (each end)
- **Sign:** 600 × 450 mm retro-reflective printed sign. It is legible by day and in headlights. v1's P10 LED panel was not legible at road speed and drew about 1.2 A.
- **Beacons:** amber (L2) and red (L3) LED strobes, 70 mA each, switched by D4184 MOSFET modules.
- **Barrier:** a **gravity drop arm** held up by a **12 V solenoid latch**. The ESP32 pulses the latch, the arm falls by gravity, and a person re-arms it after inspection.
  - Cost: ₹310 against ₹2,748 for a linear actuator.
  - It needs **no holding current**, and a dropped arm stays down without power.

### 11.3 Communications

| Link | Choice | Why |
|---|---|---|
| Bridge ↔ server | SIMCom A7670C 4G Cat-1 + external antenna, SMS fallback | 2G is being switched off; NB-IoT coverage is patchy; satellite is too costly |
| End A ↔ end B | E220-900M22S LoRa, **865–867 MHz** | Licence-free in India up to 1 W ERP. (433 MHz, used in v1, is limited to 10 mW in India.) |
| SIM | BSNL PV 1198 (365 days) | About 6 MB/month needed. Pick the operator from a signal survey: if only Airtel works, ₹2,249. |

### 11.4 BOM (`docs/bom.csv`, generated by `docs/build_bom.py`): ₹24,717

| Subsystem | ₹ |
|---|---|
| Sensing | 415 |
| Controllers | 884 |
| Comms | 4,084 |
| Outputs (signs, beacons, latches, arms) | 5,074 |
| Power (panels, batteries, controllers, boxes) | 6,621 |
| Enclosures & wiring | 1,739 |
| Fabrication (brackets, poles) | 3,700 |
| Installation | 2,200 |
| **Total** | **24,717** (₹283 under the cap) |

- 31 lines, each with an Indian seller link, price incl. GST and check date (2026-12-03).
- The `Verification` column flags **7 "index-only" prices** (seen only in search-engine copies) and **7 local estimates** (fabrication, labour). Open every link before submitting.
- **Running cost from year 2: ₹3,823/yr** (`docs/yearly_cost.csv`):

  | Item | ₹/yr |
  |---|---|
  | SIM renewal | 1,198 |
  | Battery replacement, amortised | 1,353 |
  | Sensor spare, amortised | 172 |
  | Pre-monsoon visit | 800 |
  | Consumables | 300 |

### 11.5 Power (`docs/power_budget.py` → `power_budget.csv`, `power_scenarios.csv`)
- **Each end:** 20 W panel + lead-acid AGM battery (12 Ah main, 9 Ah far end) + PWM controller.
- **Daily use** (including a 20 % margin; the dev-board, buck converter and controller self-use are all counted):

  | Node | Normal | Lights on |
  |---|---|---|
  | Main | about 9.4 Wh/day | about 35 Wh/day |
  | Far end | about 7.4 Wh/day | about 32 Wh/day |

- **Solar:** 20 W × 1.64 peak sun hours (the worst real monsoon 5-day spell, NASA POWER) × 60 % derating = **19.7 Wh/day**.
- **Scenarios:**

  | Scenario | Main uses | Far end uses | Result |
  |---|---|---|---|
  | A: 5 days no sun, normal | 33 % | 34 % | Pass |
  | B: 5 worst days + 99 h lights | 46 % | 46 % | Pass (design limit 50 %) |
  | C: no sun + 99 h lights (beyond the brief) | 80 % | 80 % | Needs load shedding |

---

## 12. Variants A–D

| Variant | Question | Answer in this project |
|---|---|---|
| **A: no signal at the bridge** | What if there is no 4G at all? | 865–867 MHz LoRa to a gateway in a village 4 km away with signal: about 103 dB path loss, > 25 dB margin |
| **B: ₹15,000 budget** | A cheaper version? | One barrier end only; sign and beacons at the other; SMS only |
| **C: pier tilt** | Can it watch for scour? | Simulated with a MEMS inclinometer: INSPECT at +84 h, CLOSE at +227 h after the flood, 0 false alarms in robustness tests (plot `variantC_tilt.png`) |
| **D: offline operation** | What if the network or server fails? | The bridge always runs its own logic; outputs = max(server, local). Simulated as Run C: 11/16 floods ≥ 60 min (8/10 train, 3/6 test), false L3 0.8/yr. |

---

## 13. Firmware: ESP32 and Python parity

- `wokwi/flood_logic.h` is a line-by-line C++ port of `src/alert_logic.py`.
- **Why parity matters:** all the results come from the Python simulation. If the C++ on the ESP32 behaved even slightly differently, the results would not describe the real device.
- **How it is made exact:**
  - integer mm only, no floating point;
  - every division that can see a negative number uses `_tdiv` in Python, which truncates toward zero like C does. Python's `//` rounds down, so −7 // 2 = −4 in Python but −3 in C.
- **Proof:** `src/compare_parity.py` compiles the C++ with g++ (natively, or in a Docker Linux container on Windows) and feeds it the **whole 5-year record**. Result (`results/parity_report.txt`): **175,296 / 175,296 samples identical** in state, health and level, in both full and bridge-only modes, plus 660/660 on the Wokwi replay set.
- **Wokwi:** [Live project](https://wokwi.com/projects/482501263347332097) — see [WOKWI_GUIDE.md](WOKWI_GUIDE.md). The same header runs on a simulated ESP32 with LEDs, servos and an OLED, and a captured Serial log can be checked with `--wokwi-log`.

---

## 14. The documents (`docs/`) and what is in each

| File | What it is | Generated by |
|---|---|---|
| `design_pack.pdf` (+ `.html`) | **The main deliverable**: 11 structured sections + appendices | `docs/build_design_pack.py` (reads all CSVs and config, prints with Chrome/Edge) |
| `Flood_EWS_Presentation.pptx` | **14-slide deck** | `docs/build_pptx.py` (reads the same CSVs) |
| `bom.csv`, `yearly_cost.csv` | Bill of materials and running cost | `docs/build_bom.py` |
| `power_budget.csv`, `power_scenarios.csv` | Per-component energy; 5-day scenarios | `docs/power_budget.py` |
| `phase2_site_design.md` | Site and hardware design notes (geometry, sensor, outputs, comms, maintenance) | Written by hand |
| `draw_system_diagram.py` | Draws `results/phase2_system_diagram.png` | - |

**Design pack sections:**
1. Introduction & Requirements
2. Site and Hydrological Data
3. System Architecture & Hardware Selection
4. Power Budget and 5-Day Autonomy
5. Bill of Materials and Running Cost
6. Alert State Machine and Tuning
7. Simulation and Validation Results
8. Failure Modes and Maintenance
9. System Variants (A–D)
10. Firmware Parity and Wokwi Simulation
11. Limitations and Pilot Deployment Path

Appendices A–C cover the consolidated 31-line BOM with links, frozen `config.yaml` parameters, key assumptions, and offline reproduction commands.

**Slides (14 total):**
1. Title Slide
2. Overview Roadmap
3. Problem Statement & Operating Targets
4. Hydrological Data & River Selection
5. System Architecture & Edge Fail-Safe (Variant D)
6. Hardware Stack Selection
7. Bill of Materials & Operating Cost
8. Solar & Battery Autonomy (5 Worst Monsoon Days)
9. Dual-Mode Alert State Machine
10. Flood Detection & False-Alarm Results
11. Fault Injection & Catchment Flashiness Stress Tests
12. Pier-Scour Monitoring (Variant C) & Degraded Modes
13. ESP32 Firmware Parity, Wokwi Simulation & Pilot Roadmap
14. Thank You / Repo & Demo Links

Because the PDF and PPT are **generated from the result files**, re-running the pipeline and the two builders keeps every number consistent.

**Other top-level files**
- `README.md`: quick start (4 commands), data, runs, definitions, Wokwi, documents, limitations.
- `ASSUMPTIONS.md`: every assumption, grouped.
- `ISSUES_AND_FIXES.md`: the review of v1: about 50 issues, each with what was wrong, why it mattered and the fix.
- `config.yaml`: all site levels, sensor geometry and tuned parameters. **The single source of truth.**
- `requirements.txt`: run dependencies. `requirements-docs.txt`: also needed to rebuild the PDF and PPT.

---

## 15. The code: what each file does and how data flows

```
fetch_data.py ──> data/raw/ ──> prepare.py ──> data/processed/wharfe_15min.csv  (+ phase1 plots, flood_events.csv)
                                                   │
                                     inject_faults.py ──> sensor model + seeded faults ──> wharfe_faulty_15min.csv, faults.csv
                                                   │
                         (optional) tune.py ──> train-only grid search ──> config.yaml params, tuning_sweep_*.csv
                                                   │
                                      simulate.py ──> Runs A–E using alert_logic.py ──> table1–4, sensitivity, RESULTS.md
                                                   │
                       plots.py ──> phase4_*.png        tilt_sim.py ──> variantC_*
                                                   │
                export_wokwi.py ──> wokwi/config.h, replay_data.h, results/expected_states.csv
                                                   │
                compare_parity.py ──> compiles flood_logic.h (g++/Docker) ──> parity_report.txt
```

| File | Role |
|---|---|
| `src/run_all.py` | Runs everything in order (the one command) |
| `src/fetch_data.py` | Downloads the EA levels and Open-Meteo rain/temperature (only with `--fetch`) |
| `src/screen_rivers.py` | Screens the UK gauge pairs → `river_screening_scorecard.csv` (run once; not part of `run_all`) |
| `src/prepare.py` | Builds the 15-min grid, levels, lag, flood events and phase1 plots |
| `src/inject_faults.py` | Sensor model (geometry, noise, codes) + seeded faults |
| `src/alert_logic.py` | **The alert state machine** (section 6) |
| `src/tune.py` | Train-only staged grid search (multiprocessing) |
| `src/simulate.py` | Runs A–E, all tables, sensitivity |
| `src/evaluate.py` | Event matching, lead time, false-alarm scoring |
| `src/plots.py` | The phase4 plots |
| `src/tilt_sim.py` | The Variant C simulation |
| `src/export_wokwi.py` | Writes the C++ headers + expected states |
| `src/compare_parity.py` | The C++ ↔ Python parity check |
| `src/utils.py`, `src/probe_api.py` | Helpers; an API probe used during development |
| `wokwi/*` | ESP32 firmware and circuit (see WOKWI_GUIDE.md) |

---

## 16. Limitations, stated honestly

1. **Rain between the gauges:** Event 7 got only 45 min. No upstream-based method sees rain that falls downstream of the upstream gauge. Fix: a rain gauge at the bridge, or a second upstream source.
2. **Upstream gauge lost during a flood:** lead falls to bridge-only levels (45 min in Run E).
3. **Bridge-only mode** meets 60 min in only 11/16 floods. It is a safety net, not the primary path.
4. **False L3 in the test years = 2.00/yr, exactly at the limit**, and the test years were not perfectly blind (section 7). All were near-misses within 0.3 m of danger.
5. **UK proxy:** Indian rivers are flashier. At 1.5× speed the lead holds, but false alarms exceed the limit. A real site must be re-tuned on its own gauge history.
6. **Budget headroom is ₹283.** 7 prices are index-only and 7 are estimates. An Airtel-only site costs about ₹25.8k.
7. **Wokwi demo** uses public MQTT without TLS; the field unit uses TLS + token authentication.
8. **Variant C thresholds** (tilt limits) are illustrative; the bridge's structural engineer must set the real ones.

**Pilot plan to close the gaps:**
1. Site survey: signal, bracket position, low-flow stage.
2. Bench build + 72 h soak test.
3. **30 days in shadow mode:** alerts live, latches disconnected, compared with patrol logs.
4. Commission: L1→L3 acceptance test and staff training.
5. Re-tune on the site's own gauge history.

---

## 17. Questions a reviewer may ask, with answers

**Q: Why not just use a threshold on the bridge sensor?**
A: That is the bridge-only logic, and it gives 11/16 floods ≥ 60 min. With the river able to rise 2 m in 3 h, the bridge level alone gives too little warning. The upstream gauge's 7 h travel time is what turns 45-minute warnings into 3-hour ones.

**Q: Isn't using UK data for an Indian bridge wrong?**
A: It is a stand-in for the river's behaviour, chosen because no open Indian 15-min two-gauge archive exists. The logic is generic: thresholds come from percentiles and the training data, not hard-coded UK facts. All hardware, prices, radio and solar choices are Indian. The flashiness test shows what changes for faster rivers, and the deployment plan includes re-tuning on the real gauge.

**Q: How do you know your test results are not overfitted?**
A: Tuning used 2021–2023 only, under a false-alarm cap of half the limit; 2024–2025 was scored once with frozen settings, and all 6 test floods met the target. The honest caveat is that v1's test results were seen before v2, which is disclosed, and a test-improving margin was deliberately not adopted.

**Q: What happens if the sensor dies in the middle of a flood?**
A: Within 30 min it is flagged SILENT, and the virtual sensor (upstream 7 h earlier + 550 mm margin) takes over. Event 15 proves it: a 6 h gap, and L3 still came 225 min early. If the upstream gauge is also down (BLIND), the system goes to L1 at once, dead-reckons on the last rate, closes if it was already at L2, and never clears until it can see again.

**Q: Why does the stuck detector look for identical readings?**
A: A working ultrasonic always jitters by a few mm; a frozen one (firmware hang, condensation, a reflecting object) repeats exactly. On 5 years of real data with modelled noise this gave **zero** false STUCK alerts.

**Q: Why should anyone trust that the ESP32 does what the simulation says?**
A: The C++ was compiled with g++ and fed the whole 5-year record: it matched Python on all 175,296 samples. It also runs in Wokwi on a simulated ESP32, and that log can be checked too.

**Q: Why a gravity drop arm and not a motorised boom?**
A: A motorised boom costs far more than the whole budget. A linear actuator per end was ₹2,748 and needed power to move. A solenoid latch (₹310) releases a counterweighted arm by gravity: cheap, no holding current, it works with a flat battery once released, and reopening is deliberately manual, after inspection.

**Q: The test-period false-alarm rate is exactly 2.0. Isn't that a fail?**
A: The brief's limit is "at most 2 per year", and the scored 5-year rate is 1.40. The test value at the limit is reported openly. Each of those false alarms was a near-miss within 0.3 m of danger, the kind of closure a highway engineer would usually accept. The sensitivity table shows the dial (`margin3_up_mm`) that would trade a little lead for fewer false alarms after a site-specific re-tune.

**Q: How long would it run on batteries?**
A: The brief's case (5 cloudy days) uses at most 46 % of each battery, even with beacons on for 99 h. With no sun at all and the beacons on from day 2, it reaches the low-voltage floor after 76 h (far end) to 87 h (main), so load shedding (beacons at 50 % on-time below 11.9 V) is built in.

---

## 18. Glossary

| Term | Meaning |
|---|---|
| **Stage** | Water level at a gauge, in metres above a local datum |
| **Warning / danger level** | 2.311 m (P98) / 3.115 m (P99.5) at the bridge |
| **HFL** | Highest flood level on record (4.859 m) |
| **P98, P99.5** | 98th / 99.5th percentile: the level exceeded 2 % / 0.5 % of the time |
| **Lag / travel time** | Time for a flood wave to move from the upstream gauge to the bridge (420 min) |
| **Crossing** | The first moment a flood reaches danger level (true data) |
| **Lead time** | How long before the crossing L3 started |
| **b, b_eff** | The bridge level the logic uses (cleaned reading, or virtual sensor + margin) |
| **b_hat** | Virtual-sensor estimate of the bridge level now, from upstream 7 h ago |
| **pred** | Forecast bridge level about 3 h ahead, from upstream 4 h ago |
| **rate, urate** | Rate of rise at the bridge / upstream, in mm/h (least-squares, 1 h window) |
| **rain6** | Rain total over the last 6 h |
| **Virtual sensor** | The lookup table upstream → bridge, fitted on training data |
| **Hysteresis** | Clearing needs a lower line and 2 h of continuous calm, to prevent flapping |
| **SPIKE / STUCK / SILENT** | Bridge-sensor health flags: a one-sample jump / frozen readings / no data |
| **UPSTREAM DOWN** | Upstream feed missing ≥ 1 h |
| **BLIND** | Bridge sensor bad and no virtual sensor: the fail-safe rules apply |
| **BELOW_RANGE / NO_DATA** | Sensor codes −2 (no echo: low water, valid) / −1 (no frame: fault) |
| **Variant D / local logic** | The bridge-only copy of the logic that always runs on the ESP32 |
| **Strict / lenient false alarm** | Never reached the level of concern / not even within 0.3 m of it |
| **Parity** | Python and C++ producing identical outputs, sample by sample |
| **Train / test** | 2021–2023 (fit) / 2024–2025 (score), split by date |
| **LoRa 865–867 MHz** | The licence-free radio band in India used between the two bridge ends |
| **AGM / SLA** | Sealed lead-acid battery types |
| **PSH** | Peak sun hours: daily solar energy in kWh/m², equal to hours of 1 kW/m² sun |
| **LVD** | Low-voltage disconnect: the charge controller cuts the load to protect the battery |
