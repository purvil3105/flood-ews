# Case 1 Build Guide: Flood Early-Warning System for a Highway Bridge

A phase-by-phase plan to build the Python simulation, the Wokwi simulation, and every deliverable (design pack PDF, code repo, 12-15 slide PPT).

**How to read this guide**
- Each phase has: *Goal*, *Steps*, *Best approach / recommendation*, *Output*, and *Done when*.
- Items marked **[VERIFY]** are things I cannot check for you (live prices, API details, part specs). Check them yourself before you write them into the submission.
- Assumptions are allowed by the brief ("write down your assumption and continue"), so keep an `ASSUMPTIONS.md` from day one.

---

## 0. The big picture

### 0.1 What is scored (from the brief)

| Rubric item | What the panel wants to see | Where it is covered here |
|---|---|---|
| Sensor and system design | Sensors chosen for the real site, with rejected alternatives and reasons | Phase 2 |
| Alert logic and data handling | Rate of rise + upstream gauge, spikes/gaps/stuck sensor handled, justified thresholds, no flapping | Phase 3 |
| Honest testing | Separate test period, misses and false alarms reported | Phase 4 |
| Practical engineering | Complete BOM with real prices, power for worst weeks, maintenance, yearly cost | Phase 2, 7 |
| Working code | Runs from README in under 5 commands, clear plots | Phase 6 |
| Communication | A site engineer could act on it; direct answers to questions | Phase 7, 8 |

### 0.2 Hard targets

- Level 3 fires **at least 60 minutes before** the river reaches danger level, for every crossing.
- **No more than 2 false Level 3** alerts per year.
- Total cost **under Rs 25,000** (including one year of data plan).
- Must cope with: at least 20 single-reading spikes, one 12-hour stuck period, one 6-hour gap during a flood.

### 0.3 Strategy in one paragraph

Python is the **scored core**. Wokwi is the **welcome extra**. So: build and validate the logic in Python first, then port the exact same state machine to an ESP32 sketch in Wokwi, replay real flood events through it, and prove that Wokwi's alert timeline matches the Python timeline. That "parity check" is a strong differentiator because it shows the logic is deployable, not just a notebook.

### 0.3.1 Architecture decision (state this in the design pack)

A **hybrid edge + cloud** design:

- **Cloud/server logic (primary):** sees both gauges (bridge and upstream), runs the full alert logic, sends alerts to the site engineer and highway patrol.
- **Edge logic (bridge ESP32, fallback):** runs a reduced version (local level + rate of rise only) and can close the bridge by itself if the network or server is down (Variant D).
- The upstream gauge has mains and good signal, so it posts its data to the server. The bridge has weak signal, so it must keep working when links drop.

In Python you will simulate both: **full logic** and **local-only logic**. Comparing them quantifies the value of the upstream gauge, which is a good result to show.

### 0.4 Suggested timeline

| Phase | Work | Days (focused) |
|---|---|---|
| 0 | Setup | 0.5 |
| 1 | River selection and data | 1.5 |
| 2 | Site design: sensors, BOM, power, comms | 1.5 |
| 3 | Alert logic design and Python implementation | 2 |
| 4 | Tuning, testing, sensitivity | 1 |
| 5 | Wokwi build and parity check | 1.5 |
| 6 | Variants (D, C first; A, B if time) | 1 |
| 7 | Documents: design pack, README, PPT | 2 |
| 8 | QA, rehearsal, submission | 0.5 |
| | **Total** | **about 11 days; a lean version is about 7** |

Lean version: Phases 0-4, 7, 8 plus Variant D and a minimal Wokwi demo.

---

## Phase 0: Setup

**Goal:** a clean repo and environment so everything is reproducible.

**Steps**
1. Create a Git repo with this layout:

```
flood-ews/
  README.md
  requirements.txt
  ASSUMPTIONS.md
  config.yaml              # all thresholds, seeds, station IDs
  data/
    raw/                   # downloaded files (do not edit)
    processed/             # cleaned 15-min series
  src/
    fetch_data.py          # download river + rain data
    screen_rivers.py       # compare candidate river pairs
    prepare.py             # clean, resample, compute levels
    inject_faults.py       # seeded spikes, stuck, gap
    alert_logic.py         # the state machine (single source of truth)
    simulate.py            # run logic over the record
    evaluate.py            # lead time, false alarms, tables
    plots.py               # all figures
    tilt_sim.py            # Variant C
    export_wokwi.py        # create replay header + expected alerts
  notebooks/analysis.ipynb # optional narrative
  results/                 # tables (CSV) and figures (PNG)
  wokwi/
    sketch.ino
    diagram.json
    replay_data.h          # generated
    libraries.txt
  docs/                    # design pack source, BOM CSV, power calc
```

2. Use Python 3.10+. `requirements.txt` (pin versions with `pip freeze` at the end):
   `numpy pandas scipy matplotlib requests pyyaml` (add `dataretrieval` if using USGS, `jupyter` only if you ship a notebook).
3. Put **every tunable number** in `config.yaml` (seed, thresholds, lags, window lengths). The logic reads only from config. This makes tuning, sensitivity runs, and the Wokwi export trivial.
4. Fix the random seed in config (for example `seed: 42`) and use `numpy.random.default_rng(seed)` everywhere.

**Done when:** `pip install -r requirements.txt` works on a fresh machine.

---

## Phase 1: Choose the river and collect the data

**Goal:** two gauges 10-50 km apart on the same river, at least 2 years (aim for 4-5) of 15-minute levels, at least 4 clear flood peaks, plus rainfall.

### 1.1 Which source: UK Environment Agency or USGS

| | UK EA Hydrology | USGS Water Data |
|---|---|---|
| Strength | Dense network of small flashy catchments; consistent water-level (stage) in metres; simple API; easy to find gauge pairs on one river | Large number of stations; very good record on flashy US rivers |
| Watch out for | Tidal stations (avoid); datum changes; provisional/suspect quality flags | Units are in feet by default; instantaneous-data download is limited per request (chunk by year); some stations are ice-affected; API tooling has been changing, so **[VERIFY]** the current service before you code |
| My pick | **UK EA is easier to start with** | Use if you can't find a good UK pair |

### 1.2 How to pick the best river (selection criteria)

A river pair scores well if it has:

1. **Two gauges on the same main stem**, 20-40 km apart (the brief allows 10-50). This distance is what gives you *lead time*: the flood wave takes time to travel from the upstream gauge to the bridge.
2. **No major tributary or reservoir between the gauges.** Otherwise the upstream gauge does not explain the bridge level.
3. **A flashy catchment** (steep, upland, rain-driven): it rises fast like the scenario ("3 m in a few hours") and has clear peaks.
4. **Large stage range**: the 99.5th percentile minus the median should be more than about 2 m at the bridge gauge.
5. **At least 4 clear, separate flood peaks** above the warning level in the record, ideally 6-10 so train/test halves both contain events.
6. **Few gaps** (under about 5% missing) and not tidal or ice-affected.
7. **15-minute resolution available** for both gauges over the same period.
8. **Travel time of at least about 2 hours** between gauges (measured, see 1.4). With only 60-90 minutes of travel time, hitting the 60-minute target on the upstream gauge alone is hard, and you would depend on rate-of-rise at the bridge.

### 1.3 How to find candidates (workflow)

1. List all level stations from the service (UK: the hydrology station list filtered to water level; USGS: sites with gage height parameter 00065).
2. Filter to stations with 15-minute data over your chosen years and on the same river (UK station records include a river name; USGS station names include the river).
3. Build candidate pairs: same river, 10-50 km apart.
4. Run `screen_rivers.py` on each candidate pair. It should compute and print a scorecard:
   - years of data and percent missing for each gauge
   - 99.5th and 98th percentile levels, and stage range
   - number of distinct danger-level exceedance events (separate events by at least 24 h below the threshold)
   - number of distinct flood peaks above the warning level
   - maximum 1-hour and 3-hour rise at the bridge gauge
   - **lag between gauges** from cross-correlation of the two series (try lags from 0 to 24 h, pick the maximum correlation of the *rise* signal, not the level)
   - correlation at that lag
5. Rank candidates; pick the pair with the best balance of: lag at least 2 h, at least 6 events, few gaps, strong correlation. Keep the second-best pair as a backup.

**[VERIFY]** API details: use the official API documentation of each service for endpoint and parameter names. For UK EA the station list, measure list and readings (with date range and limit parameters) are all available through the hydrology API, and bulk CSV download is also offered. Do not hardcode endpoints from memory; read the documentation page first.

### 1.4 Collecting the data (best practice)

1. **Write `fetch_data.py` so it is repeatable:** takes station IDs and date range from `config.yaml`, downloads in yearly chunks, saves raw files to `data/raw/` unchanged, and logs the URL and download date.
2. **Download both gauges** and **rainfall**:
   - Rain gauge from the same service near the catchment if available, **or**
   - Hourly rainfall from the **Open-Meteo historical weather API** (the archive endpoint, with latitude, longitude, start and end date, and the hourly precipitation variable). Use the bridge location coordinates; also fetch for an upstream point if the catchment is large.
3. **Keep quality flags.** UK EA readings have a quality flag; keep it and decide to drop or mark suspect values.
4. **Do not delete real gaps.** If the real record has gaps, mark them; your injected 6-hour gap is on top of the real data.
5. **Record provenance** in the README: station names, IDs, river, coordinates, years, download date, licence (UK data is under the Open Government Licence; **[VERIFY]** the current licence text).

### 1.5 Processing (`prepare.py`)

1. Parse timestamps to UTC; sort; drop duplicates.
2. Resample to a **regular 15-minute grid**; mark missing values as NaN (do not interpolate across long gaps).
3. Convert units to metres (USGS feet to metres: multiply by 0.3048).
4. **Check datum shifts**: plot the full record; look for sudden baseline jumps. If present, restrict to the clean period.
5. Compute the bridge-site levels exactly as the brief says:
   - `danger_level` = 99.5th percentile (level exceeded 0.5% of the time)
   - `warning_level` = 98th percentile (exceeded 2% of the time)
   - `HFL` = maximum level in the data
   - `deck_bottom` = HFL + 1.5 m
   Compute percentiles over **valid** samples of the whole record, then **lock them in config**. Note: these definitions use the full record. Say so in the README, and note that the threshold levels themselves are not tuned (only the alert logic parameters are tuned on the training period).
6. Define **flood events**: group consecutive samples above danger level into one event; merge crossings separated by less than 24 h below danger. Store event start (first crossing), peak time, peak level.

**Output of Phase 1:** `data/processed/*.csv`, a river-selection scorecard table (include in design pack as "Why this river"), and a plot of both gauges with danger/warning lines and flood events marked.

**Done when:** you have at least 4 clear flood events (aim for 6+), a measured gauge-to-gauge lag, and a list of events with crossing times.

---

## Phase 2: Site design (sensors, BOM, power, communication)

**Goal:** the physical design on paper, costed under Rs 25,000, defensible in front of a panel.

### 2.1 System diagram (draw it in draw.io or similar)

Show these blocks and arrows:

- **Bridge node:** level sensor, temperature sensor (for sound-speed compensation), ESP32 controller, solar panel, charge controller, battery, 4G modem, local logic, and outputs.
- **Outputs at the bridge:** signboard ("Caution" / "Closed"), red lights and barrier at both ends (an end-node on the far side linked by wire or LoRa).
- **Upstream gauge station:** gauge + mains + good signal, posts readings to the server.
- **Server/cloud:** MQTT broker, full alert logic, notification service.
- **Recipients:** Level 1 to site engineer, Level 2 to highway patrol (plus Level 1 recipients), Level 3 to both plus the barrier command.
- A **fallback path:** local logic on the bridge ESP32 can drive the lights and barrier with no network.

### 2.2 Sensor selection (at least two options compared for each sensor)

**Water level (the main decision):**

| Option | Pros | Cons for this site | Verdict |
|---|---|---|---|
| Ultrasonic (non-contact, waterproof transducer such as JSN-SR04T class) | Cheap; not in the water, so debris cannot hit it; easy to interface | Limited range (about 4-4.5 m for cheap units); blind zone about 25 cm; temperature-dependent speed of sound (needs compensation); rain/foam/wind noise | **Choice for a Rs 25k budget**, mounted under the deck |
| Radar (non-contact, 24/80 GHz) | Not affected by temperature, rain or foam; longer range | Typically much more expensive (can eat the whole budget); **[VERIFY]** current prices | Upgrade option; mention as the "if budget allows" alternative |
| Submersible pressure transducer (4-20 mA) | Accurate; cheap to moderate | In the water: debris impact, silt burial, cable damage, drift | Rejected for the main sensor (debris and silt); can be a backup inside a stilling pipe |
| Float / shaft encoder in stilling well | Simple, robust | Needs a well structure; silts up; needs civil work | Rejected (civil work and silt) |

**Design details worth stating:**
- Mount the sensor under the deck on a bracket so it looks straight down at the water, away from piers (avoids turbulence and debris drift).
- Add a **temperature sensor** (for example DS18B20 class) for speed-of-sound compensation, and take the **median of several pings** per reading to reject single spikes at the source.
- **Range logic:** if the river is below the sensor's range (no echo), that means *low water*, not a fault. Treat "out of range low" as a valid very-low level, and treat it differently from "no data".
- The deck is HFL + 1.5 m, so mount the sensor so its blind zone stays above the deck-clearance region. Check that the distance sensor-to-HFL is greater than the blind zone, and that the low-flow distance is considered.

**Rain (optional but useful):** tipping-bucket rain gauge at the bridge, compared with a rain-free option (use the upstream rain data from the service). Rain helps the Level 1 early trigger; justify keeping or dropping it on cost.

**Other sensors/devices:** temperature (above), a battery voltage monitor (for health), and for Variant C a tilt sensor on a pier.

### 2.3 Communication choice

Compare at least: **4G LTE Cat-1 modem**, 2G GSM (being phased out, so a poor long-term choice), **NB-IoT**, **LoRa + gateway**, **satellite** (too costly).
- Weak signal at the bridge: choose a 4G modem with an **external antenna on a short mast**, and an **SMS fallback** for L2/L3 alerts (SMS works at lower signal strength than data).
- Check that the modem supports Indian LTE bands (for example B3, B5, B40) and confirm which carrier works at the site. **[VERIFY]** the specific module's India variant before listing it in the BOM.
- Messages are tiny (tens of bytes), so the data plan can be small; compute the monthly data use in the power/data section.

### 2.4 Bill of Materials (BOM)

**How to build it (step by step):**
1. List every subsystem: sensing, controller, comms, power, signal outputs, enclosure, mounting, cables, installation, SIM/data, spares.
2. For each line fill: **Item | Exact model | Quantity | Unit price (Rs) | Total | Seller | Link | Date checked**.
3. Use Indian sellers (examples: Robu.in, Robocraze, ThinkRobotics, Sunrom, Amazon.in, Flipkart, Electronicscomp, IndiaMART suppliers for industrial parts). **[VERIFY]** each link and price on the day you submit; screenshot or save the page; panel will open links.
4. Include the often-forgotten items: IP65/IP67 enclosure, cable glands, mounting bracket/clamps, UV-resistant cable and conduit, fuses and surge protection, antenna and mast, charge controller, wiring, two end-node boxes, installation labour, SIM and one year of data plan.
5. Add a **10% contingency line** and state it.
6. Keep one table in the PDF and the same table as a CSV in `docs/bom.csv`.

**Budget allocation guide (target, not real prices; replace with your found prices):**

| Subsystem | Target share |
|---|---|
| Level sensor + temperature sensor + mount | 8-12% |
| Controller (ESP32 board, protection) | 3-5% |
| 4G modem + antenna + SIM + 1-year data plan | 20-25% |
| Solar panel + charge controller + battery | 20-25% |
| Signal outputs: red lights, barrier actuators, signboard (both ends) | 20-25% |
| End node (second controller + link) | 5-8% |
| Enclosures, cables, mounting, installation | 8-12% |
| Contingency | 5-10% |

**Realism warning:** a full-size boom barrier is far beyond Rs 25,000. Design a **light barrier arm or swing gate driven by a 12 V linear actuator** at each end, and say so explicitly. This is the biggest cost risk, so cost it first.

### 2.5 Power budget (step by step)

1. **List every load** with supply voltage, current in each mode, and duty cycle:
   - ESP32 (deep sleep vs active), sensor (powered only during measurement), modem (idle/standby vs transmit bursts), lights, signboard, actuators (only when moving), LoRa module for the end node.
2. **Define operating modes** (this is what makes the budget realistic):
   - Normal: sample every 5-15 min, report hourly, modem mostly asleep.
   - Watch/Warning: sample every 1-5 min, report every few minutes.
   - Close: lights on (continuous), report frequently.
3. **Compute average current** per component: `I_avg = Σ(I_mode × fraction_of_time)`.
4. **Daily energy:** `Wh/day = V × I_avg(A) × 24`. Sum over components. Add a 20-30% margin for efficiency losses and ageing.
5. **Battery sizing for 5 cloudy days:**
   `Battery_Wh = (daily_Wh × 5) / (usable depth of discharge × converter efficiency)`
   Use roughly 50% depth of discharge for lead-acid, about 80% for LiFePO4. Convert to Ah: `Ah = Wh / battery voltage`.
6. **Solar panel sizing for the worst weeks:**
   `Panel_W = daily_Wh / (worst-case peak-sun-hours × system derating)`
   Use a low monsoon value for peak sun hours (look up monsoon-month irradiance for the region, for example from NASA POWER or PVGIS; **[VERIFY]** the data source and cite it) and a derating of about 0.6-0.7 for dirt, temperature, wiring and controller losses.
7. **Also handle the worst-case event:** Close state with lights on for 24-48 h plus the modem transmitting often. Show that the battery still survives it.
8. **Show it as a table** plus one plot: battery state of charge over a simulated 5-cloudy-day period (optional but impressive).
9. Illustrative scale (to sanity-check your numbers, not to copy): if the whole system averages around 0.5 W, that is about 12 Wh/day; 5 days is about 60 Wh, so a battery of roughly 100-150 Wh and a panel of roughly 10-20 W is the right order of magnitude. If your calculation lands in the hundreds of watts, recheck your duty cycles.

### 2.6 Yearly running cost and maintenance (required by the rubric)

A small table: data plan, battery replacement (amortised per year), panel cleaning visits, sensor cleaning/replacement, site inspection after each flood, and spares. Add a **maintenance schedule** (monthly remote health check, pre-monsoon site visit, post-flood inspection).

**Output of Phase 2:** system diagram, sensor comparison table, communication comparison, BOM (PDF table + CSV), power-budget table, yearly cost table.

**Done when:** BOM total is under Rs 25,000 with every link opened and checked, and power budget closes for 5 cloudy days.

---

## Phase 3: Alert logic and Python implementation

**Goal:** one clean state machine in `alert_logic.py` that handles bad data, uses rate of rise and the upstream gauge, and does not flap.

### 3.1 Inject the field faults first (`inject_faults.py`)

Using the fixed seed, modify a **copy** of the bridge series (keep the clean series for reference):

| Fault | Spec | Best way to inject |
|---|---|---|
| Spikes | At least 20 single-reading spikes from debris | Pick at least 20 random timestamps (include some during floods); replace one sample with level ± a random offset of 1-4 m, and a few with 0 or sensor-max values |
| Stuck sensor | One 12-hour period at one value | Pick a start time; hold the last good value for 48 samples. Main test: a quiet period. **Extra stress test:** a second run where the stuck period starts on a rising limb |
| Gap | One 6-hour gap during a flood | Set 24 samples to NaN **on the rising limb of a flood in your test period**, so it is graded and is the hardest case |

Save the fault list (timestamps and types) to `results/faults.csv` so you can show exactly what was injected.

### 3.2 Data handling layers (in this order)

1. **Validity/range check:** reject values outside physical limits; handle "out of range low" as very low level.
2. **Spike rejection:** treat a reading as a spike if it differs from the median of its neighbours by more than a threshold *and* the next reading returns to trend. A simple rule: accept a jump only if it **persists for 2 consecutive samples**, or if the upstream gauge also supports it. Rate-limit: reject any change larger than the physically possible maximum rise (derive it from your data, for example the maximum observed 15-minute change times a safety factor).
3. **Stuck detection:** if the value is identical (or varies by less than the sensor resolution) for at least about 3 hours while the upstream gauge or rainfall shows change, flag **stuck**. (Real low-flow readings can repeat for a few samples; requiring the upstream/rain cross-check avoids false stuck flags.)
4. **Silent/dead detection:** no valid sample for more than about 30-45 minutes, flag **silent**. Heartbeat from the device is also expected at the server; missing heartbeats trigger a device-health alert.
5. **Virtual sensor fallback:** when the bridge sensor is flagged (spike, stuck, silent), estimate the bridge level from the upstream gauge using a model fitted **on the training period only**: `bridge_hat(t) = f(upstream(t - lag))`. A simple lag + linear (or piecewise-linear) fit is enough. Use `bridge_hat` as the input to the level rules while the sensor is unhealthy, and add a safety margin (be slightly conservative).
6. **Fault alerts are separate from flood alerts.** A faulty sensor raises a *device fault* notification to the site engineer (and escalates conservatively), and you report these separately in the results.

### 3.3 Features used by the rules

- `level` (cleaned), `rate_1h` (robust slope over the last 4-5 samples), `rate_3h` (slope over the last 12 samples)
- `up_level`, `up_rate_1h` (upstream gauge, same cleaning)
- `bridge_hat_90min`: predicted bridge level 90 minutes ahead, from upstream level and measured lag (and optionally from the bridge's own rate)
- optional `rain_6h` accumulated rainfall

### 3.4 Alert rules (pseudo-code template; thresholds come from tuning)

```
INPUT each sample at time t:
  raw_bridge, raw_upstream, rain

# 1. Data handling
b = clean(raw_bridge)            # range check, spike rejection
u = clean(raw_upstream)
health = assess_health(b)        # OK | SPIKE | STUCK | SILENT
if health != OK:
    b = bridge_hat_from_upstream(u)   # virtual sensor, conservative margin
    raise_device_fault(health)        # separate notification

# 2. Features
rate1  = slope(b, last 60 min)
rate3  = slope(b, last 3 h)
urate  = slope(u, last 60 min)
pred90 = predict_bridge_level(u, b, horizon=90 min)

# 3. Raise conditions (immediate escalation)
L1_raise = (rain_6h > R1) OR (urate > UR1) OR (rate1 > RR1)
L2_raise = (b >= WARNING_LEVEL AND rate1 > RR2)
           OR (pred90 >= WARNING_LEVEL) OR (urate > UR2 AND u >= U_WARN)
L3_raise = (pred90 >= DANGER_LEVEL - MARGIN3)
           OR (b >= DANGER_LEVEL - M3 AND rate1 > RR3)
           OR (health != OK AND pred90 >= DANGER_LEVEL - MARGIN3_conservative)

# 4. State machine with hysteresis
target = highest level whose raise condition is true
if target > state:           state = target; record time        # escalate at once
if target < state:
    if all clear conditions for 'state' hold continuously for 2 hours:
        state = state - 1    # step down one level at a time
    # else keep state (this prevents flapping)

# 5. Outputs
L1 -> notify site engineer
L2 -> notify highway patrol + signboard "CAUTION"
L3 -> notify all + red lights + barrier at both ends
```

**Clear conditions (hysteresis):** for each level, define a *lower* clear threshold than the raise threshold (for example clear L3 only when `b < DANGER_LEVEL - clear_margin` and rate is not rising), **and** require that clear condition to hold for **2 continuous hours** (8 samples at 15 min), as the brief requires.

### 3.5 Best approach to choose thresholds (do this on the training period only)

1. **Chronological split:** use the earlier part of the record (about 50-60%) to tune and the later part (about 40-50%) to test. Make sure both parts contain danger events. If your record is short, tune with leave-one-event-out cross-validation and still keep a final untouched test period.
2. **Grid-search** the key parameters (`RR3`, `M3`, `MARGIN3`, prediction horizon, `UR2`). Objective: *maximise the fraction of training events with L3 lead at least 60 min, subject to at most 2 false L3 per year on the training period*. Add a small preference for longer average lead time.
3. **Look at the trade-off curve** (lead time and misses vs false alarms as you sweep the threshold). Choose an operating point with some margin from the cliff edge, and **justify it** (for example "chosen where false L3 per year is about 1, leaving headroom below the limit of 2").
4. **Freeze** all parameters. Only then run the test period. Never re-tune after looking at the test result; if you do change something, say so honestly.

### 3.6 Local-only (edge fallback) logic

Make a second configuration that uses only the bridge sensor (no upstream, no virtual sensor): level and rate of rise only. Run it through the same simulator. Report how much lead time you lose and how many false alarms you gain. This shows the value of the upstream gauge and defines what Variant D's local trigger will do.

**Output of Phase 3:** `alert_logic.py` (pure functions, no hidden state outside a state object), `inject_faults.py`, tuned `config.yaml`, pseudo-code for the PDF.

**Done when:** the simulator runs end to end and prints the event table.

---

## Phase 4: Simulation, evaluation and honest testing

**Goal:** the lead-time table, false-alarm counts, and plots.

### 4.1 Definitions (write them in the README; they define your numbers)

- **Danger crossing:** the first sample of a flood event where `level >= danger_level` (from the *clean* series, since the real river is what matters).
- **Lead time:** `crossing_time - start of the L3 episode that was active at or before the crossing`. If L3 only started after the crossing, it is a **miss** (negative lead). Report lead in minutes.
- **L3 episode:** a continuous interval during which state is Level 3.
- **False alarm (per level):** an episode of that level where, within a fixed horizon after the episode started (suggest 12 h for L3, state your choice), the river did **not** reach the corresponding level of concern (for L3: danger level). Report two ways for honesty: **strict** (never reached danger) and **lenient** (also not within, for example, 0.3 m of danger). Headline the strict number.
- **Device-fault alerts** are reported separately from flood false alarms.
- **Per-year rates:** divide by the number of years of the evaluated period (train and test reported separately and combined).

### 4.2 Runs to perform

| Run | Purpose |
|---|---|
| A. Clean data, full logic | Baseline performance |
| B. Faulty data (injected), full logic | The required fault-tolerance test |
| C. Faulty data, local-only logic | Value of upstream gauge |
| D. Faulty data with the stuck period on a rising limb | Stress test (extra) |
| E. Sensitivity sweeps (thresholds, lag error, noise level, spike rate) | Shows robustness |

### 4.3 Results tables (what to produce)

**Table 1: Danger-level events (one row per event)**

| Event | Period (train/test) | Danger crossing time | L1 time | L2 time | L3 time | L3 lead (min) | Target met (>= 60)? | Notes (fault present?) |

**Table 2: False alarms**

| Level | Train period | Test period | Total | Per year | Target |
|---|---|---|---|---|---|
| L1 | | | | | (no target; report) |
| L2 | | | | | (no target; report) |
| L3 | | | | | <= 2 per year |

**Table 3: Fault handling**

| Fault | Injected | Detected? | Time to detect | Effect on alerts |
|---|---|---|---|---|
| Spikes (>= 20) | | | | |
| Stuck 12 h | | | | |
| Gap 6 h | | | | |

If any event misses the 60-minute target, **say so, show it, and explain why** (for example "fast-rising event, only 35 min of warning possible because the lag between gauges was shorter"). The brief rewards honesty.

### 4.4 Plots (`plots.py`; save PNGs at 200 dpi, label axes with units)

1. **Main plot (required):** full-record bridge level with danger/warning lines, flood events shaded, and L1/L2/L3 start times as coloured markers. Mark train/test split with a vertical line. (A long record is dense: also create per-year panels.)
2. **Event zooms:** one panel per flood event (e.g. 3 days around the event): bridge level, upstream level, alert states as a step line below, crossing time and L3 time annotated with the lead time.
3. **Fault demonstration:** the spike, stuck, and gap events with raw vs cleaned vs virtual-sensor signals and the resulting alert state.
4. **Lead-time bar chart:** one bar per event with a horizontal line at 60 min.
5. **Trade-off curve:** false L3 per year vs median lead time (or recall) as you sweep a threshold, with the chosen operating point marked.
6. **Upstream vs bridge lag plot:** cross-correlation vs lag, showing the measured lag (supports the design choice).
7. **Alert-state timeline** (optional): state vs time for a single event to show hysteresis (no flapping).

**Output of Phase 4:** `results/*.csv`, `results/*.png`, and a short `RESULTS.md` summary.

**Done when:** all three tables and the main plot exist, and you can state in one sentence: "Level 3 fired X minutes (median) before danger level in N of M events; there were Y false L3 per year."

---

## Phase 5: Wokwi build (ESP32) with parity check

**Goal:** an ESP32 simulation that runs your alert state machine, shows the three alert levels physically (lights, barrier, signboard), publishes alerts, and replays real flood data.

### 5.1 Wokwi capability notes (so you design within limits)

- Wokwi simulates ESP32 boards with Wi-Fi, serial monitor, common parts (LEDs, buzzer, servo, OLED, buttons, slide switch, potentiometer, HC-SR04 ultrasonic, MPU6050). **[VERIFY]** the parts list on Wokwi when you build; part names occasionally change.
- Wokwi has **no cellular modem simulation**. Model the 4G link as Wi-Fi + MQTT and state that in the README. Also draw the real modem in the system diagram.
- You cannot read files from your computer inside the free web simulator, so **embed replay data in the sketch** as a header file.
- The cheap ultrasonic part in Wokwi (HC-SR04) is a **stand-in** for the waterproof sensor. Say so.

### 5.2 Components

| Function | Wokwi part | Role |
|---|---|---|
| Controller | ESP32 DevKit | Runs state machine |
| Level (live mode) | HC-SR04 (distance slider) or potentiometer | Manual demo: drag to simulate rising water |
| Mode select | Slide switch | REPLAY (real data) vs LIVE (manual) |
| Level 1/2/3 indicator | Green/yellow/red LEDs | Status at the node |
| Red lights, both ends | 2 red LEDs (or 2 LED pairs) | Level 3 lights |
| Barrier, both ends | 2 servos | Arm down at Level 3 |
| Signboard | SSD1306 OLED or 16x2 I2C LCD | Shows NORMAL / WATCH / CAUTION / CLOSED |
| Buzzer | Buzzer | Local alarm at Level 3 |
| Manual reset | Push button | Authorised reset after a closure (design choice: barrier does not reopen automatically) |
| Tilt (Variant C) | MPU6050 | Pier tilt |

### 5.3 Firmware design (the sketch)

1. **Same logic as Python.** Port `alert_logic.py` to C++ as a small state machine with the same thresholds from `config.yaml` (the export script writes them to a generated `config.h`).
2. **Use a simulated clock, not `millis()`, for the logic.** The 2-hour hysteresis must count *samples* (8 samples at 15 min), so replay runs fast without breaking the logic. Replay one sample every 100-300 ms of real time and print the simulated timestamp.
3. **Use integers.** Store levels in millimetres as `int16_t` and rates in mm per hour. This avoids floating-point differences between Python and the ESP32, which makes parity exact.
4. **Replay data:** `export_wokwi.py` writes `replay_data.h` with `const int16_t bridge_mm[] PROGMEM` and `upstream_mm[]` for **selected event windows** (for example 3 flood events, 48-72 h each, including the injected-gap event and one spike/stuck example) plus a timestamp offset. Keep it to a few thousand samples.
5. **Local-fallback behaviour (Variant D):** the barrier and lights are driven by the **local state machine on the ESP32**, never by the network. The network only *adds* the upstream-informed result. Implementation: `local_state` and `remote_state` (from MQTT); `final_state = max(local_state, remote_state)`, with the barrier following `final_state`. Add a switch or serial command "NET DOWN" to demonstrate that closure still happens.
6. **Heartbeat and fault reporting:** publish a heartbeat every N samples; publish device-fault messages for stuck/silent/spike.
7. **MQTT topics** (suggested): `flood/bridge/state` (retained), `flood/bridge/level`, `flood/bridge/fault`, `flood/bridge/heartbeat`, `flood/upstream/level`. Use a public test broker for the demo **[VERIFY]** that your chosen broker is reachable from Wokwi; a public broker is not secure, so say that production would use TLS and authentication.
8. **Receivers:** a tiny Python script (`wokwi/receiver.py`) that subscribes and prints "SMS to site engineer" for L1 and "SMS to highway patrol" for L2/L3. This demonstrates "who receives each alert".

### 5.4 Parity check (the differentiator)

1. Python writes `results/expected_states.csv` (sample index, simulated time, state) for the replayed windows.
2. The sketch prints `index,time,state` to the serial monitor; copy the log to `results/wokwi_log.csv`.
3. `compare_parity.py` compares the two and reports the match percentage and the first mismatch. Aim for **100% match**; explain any differences.
4. Put a screenshot of the Wokwi circuit mid-event (Level 3 with red LEDs, barrier down, OLED showing CLOSED) and the parity result in the PPT.

### 5.5 Deliverables from this phase

- Wokwi project link (set it to shareable) and a copy of the files in `wokwi/`.
- A 60-90 second screen recording: Normal, then Watch, Caution, Close, hysteresis clearing, and the "network down" demo.
- Parity result table.

**Done when:** a stranger can open the Wokwi link, press play, and see the three levels occur on a real replayed flood.

---

## Phase 6: Variants (pick the cheap, high-value ones)

| Variant | Effort | Value | How to do it well |
|---|---|---|---|
| **D. Barrier works with no server/network** | Low | High | Already designed in 5.3: local state machine, `max()` of local and remote state, show a "NET DOWN" demo in Wokwi and the local-only run in Python (Phase 4, run C) |
| **C. Pier tilt alert** | Low-medium | High | See below |
| **A. No mobile signal; village 4 km away** | Medium | Medium | Add a **LoRa link** from the bridge to a gateway at the village (India's licence-free band is about 865-867 MHz; **[VERIFY]**). Do a link budget (transmit power, antenna gains, receiver sensitivity, path loss over 4 km, fade margin) and note line-of-sight needs. Add the gateway, a mast and a power source at the village to the BOM; keep local logic for the barrier |
| **B. Budget Rs 15,000** | Medium | Medium | Show what you drop or downgrade (SMS-only instead of data, smaller battery with LiFePO4 vs lead-acid trade-off, single end node with a longer cable, smaller signboard) and what risk that adds. Keep the Rs 25k design as the main one |

**Variant C details (pier tilt, independent of water level):**
1. **Assumptions to state:** pier height, tilt resolution of the sensor, baseline tilt, scour progression rate, thermal (daily) tilt cycle, and noise.
2. **Simulate** 1-2 years of tilt: baseline + daily temperature cycle + noise + a slow scour-induced drift that starts after a flood and continues after the water falls.
3. **Alert rule:** compare tilt against a moving baseline (removes the thermal cycle); alert on (a) tilt above a threshold, and (b) a sustained drift rate. Use 2 levels (for example "inspect" and "close"), with hysteresis and a persistence requirement to avoid noise triggers.
4. **Independence:** tilt alert runs even when water is low, and it can trigger a Level-2/3 style response by itself. Show a plot where the water is low but tilt raises the alert.
5. In Wokwi, use the MPU6050 with a slider or scripted values; and **note that a hobby MEMS part is a stand-in** for an industrial inclinometer in the BOM. **[VERIFY]** a real inclinometer part and price if you add it to the BOM, and state the budget impact.

---

## Phase 7: Documents (the three required deliverables)

### 7.1 Design pack (PDF): outline and how to write each section

Aim for about 15-25 pages. Suggested order:

| # | Section | What to include | Tips |
|---|---|---|---|
| 1 | Summary | Problem, solution in 5 lines, headline results (lead time, false alarms, cost) | Write it last |
| 2 | Site and assumptions | River, stations, bridge assumptions, list of assumptions | Reference `ASSUMPTIONS.md` |
| 3 | Data | Source, stations, period, quality, thresholds computed (danger/warning/HFL/deck), event list | Include the "why this river" scorecard |
| 4 | System diagram | The block diagram from Phase 2 | Label who gets which alert |
| 5 | Sensor selection | Comparison tables with rejected alternatives and reasons, debris/silt handling | Be specific about mounting |
| 6 | Communication | Options compared, choice, weak-signal strategy, message sizes and data use | |
| 7 | BOM | Full table with links, prices, dates; subtotal and total; yearly running cost | Under Rs 25,000 |
| 8 | Power budget | Load table, daily Wh, battery and panel sizing, worst-case check | Show formulas |
| 9 | Alert logic | Pseudo-code, thresholds and how they were tuned, hysteresis, data-handling layers | |
| 10 | Results | Lead-time table, false-alarm table, fault-handling table, main plot and event zooms | Include misses and false alarms |
| 11 | Failure design | Table: failure -> what the system does -> how someone finds out -> who acts | See 7.2 |
| 12 | Variants | D, C, and any others done | |
| 13 | Maintenance and yearly cost | Schedule and cost table | |
| 14 | Limitations and next steps | Honest list | |
| 15 | Appendix | Config, assumptions, BOM CSV, repo layout | |

### 7.2 Failure design section (task 6) template

| Failure | Detection | System response | How someone finds out | Action |
|---|---|---|---|---|
| Signal lost | Missing heartbeat at server (for example 2 missed) | Bridge keeps running local logic; barrier does not depend on network; store-and-forward alerts; try SMS fallback | Server raises a "node offline" alert to the site engineer | Dispatch inspection; consider precautionary closure if rain is forecast |
| Battery low | Voltage monitor with 2 thresholds | Low: reduce reporting rate. Critical: sleep except flood-critical sampling; keep barrier logic powered; send final "low battery" message | Alert to site engineer before critical | Swap/charge; check panel and connections |
| Sensor hit by debris during a flood | Spike/stuck/silent detection; disagreement with upstream-based estimate | Switch to virtual sensor from upstream; conservative margins; device-fault alert | Device-fault notification | Inspect after flood; sensor is above water, so risk is mainly direct strikes on mount |
| Server down | No acknowledgement/heartbeat from server | Local logic still drives lights/barrier | Patrol/engineer informed by SMS from the node | Restore server |
| Upstream gauge down | Missing upstream data | Revert to local-only rules with tighter margins | Alert to engineer | Repair upstream |
| Barrier actuator fails | Position/limit feedback not reached | Lights and signboard still active; alert sent | Alert to patrol | Manual closure by patrol |

### 7.3 Code deliverable and README

**README must run in under 5 commands.** Example:

```
git clone <repo> && cd flood-ews
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/run_all.py        # fetch (cached), prepare, inject faults, simulate, evaluate, plot
```

(That is 4 commands; check it works on a clean machine.)

README sections: purpose, stations and data source with licence, how to run, expected outputs and where they appear, definitions (lead time, false alarm), assumptions, how to change thresholds, Wokwi link and how to reproduce parity, known limitations.

**Practical tips**
- Commit a small **cached sample of the processed data** (or make `run_all.py` download automatically) so the panel can run it even if an API is slow. Mention the file size.
- Fix random seeds and print them.
- Test on a clean environment before submitting.
- Make plots appear in `results/` automatically.

### 7.4 PPT: 12-15 slides (slide by slide)

| # | Slide | Content |
|---|---|---|
| 1 | Title and one-line result | "Flood warning for a highway bridge under Rs X: Level 3 fires median Y min before danger" |
| 2 | The problem | Site, constraints (no mains, weak signal, debris), what the authority needs |
| 3 | Data and river choice | Stations, why this pair, lag, events, thresholds |
| 4 | System architecture | The diagram, with alert recipients |
| 5 | Sensor selection | Comparison table, choice, debris/silt strategy |
| 6 | BOM and cost | Summary table, total, yearly cost |
| 7 | Power budget | Load summary, battery and panel, 5 cloudy days |
| 8 | Alert logic | Levels, rate of rise, upstream gauge, hysteresis (diagram, not code) |
| 9 | Data faults | Spike, stuck, gap: how handled, with plot |
| 10 | Results: lead time | Table 1 summary and bar chart |
| 11 | Results: false alarms and misses | Table 2, honest discussion of misses |
| 12 | Failure design | Signal loss, low battery, debris, server down |
| 13 | Variants | D (and C) with short results |
| 14 | Wokwi demo and parity | Screenshot, parity result, demo link |
| 15 | Limitations and next steps | What would change with real field data |

Design rules: one message per slide, large plots, numbers in the title, no walls of text. Put the BOM and pseudo-code details in the PDF, not the slides.

---

## Phase 8: QA, rehearsal, and submission

### 8.1 Checklist

- [ ] Both stations named in README; at least 2 years and at least 4 clear peaks
- [ ] Danger = 0.5% exceedance, warning = 2%, HFL = max, deck = HFL + 1.5 m, all computed and shown
- [ ] At least 20 spikes, 12 h stuck, 6 h gap during a flood, with a fixed seed and a fault log
- [ ] Logic uses rate of rise **and** the upstream gauge; ignores single spikes; detects stuck/silent; clears only after 2 h below threshold
- [ ] Chronological train/test split; thresholds frozen before test
- [ ] Table of lead time per danger crossing, and false alarms per level
- [ ] Misses and failures reported, not hidden
- [ ] Main plot with alerts marked
- [ ] Every BOM line has a real Indian seller link, price, and date; total under Rs 25,000
- [ ] Power budget covers 5 cloudy days
- [ ] Failure design written
- [ ] Code runs from the README on a clean machine in under 5 commands
- [ ] PPT has 12-15 slides
- [ ] Wokwi link opens and runs; parity result included
- [ ] Assumptions listed

### 8.2 Questions the panel is likely to ask (prepare direct answers)

1. Why this river, and how did you check the gauge-to-gauge lag?
2. Why ultrasonic and not radar or pressure? What happens in heavy rain, foam, or wind?
3. How does the sensor survive debris and silt?
4. How were the thresholds chosen? Did you look at the test data when tuning?
5. Which event had the shortest lead time, and why?
6. How many false Level 3 alerts, and what would change that number?
7. What happens when the upstream gauge fails? When the bridge sensor sticks during a flood?
8. How does the barrier work with no network? Who can reopen it, and how?
9. Show me how the 5-cloudy-day battery calculation works.
10. Which BOM line is the most uncertain on price, and what is the risk?
11. How would real field data change your design?
12. What is the biggest weakness of your solution? (Have an honest answer.)

**Answering style:** answer first in one sentence, then give the evidence. If you do not know, say what you would measure to find out.

---

## Appendix A: Common pitfalls and how to avoid them

| Pitfall | Why it hurts | Fix |
|---|---|---|
| Choosing a river with short travel time between gauges | The upstream gauge cannot give 60 min of warning | Screen by measured lag (Phase 1.3) |
| Tuning on the whole record | "Honest testing" criterion fails | Chronological split, freeze thresholds |
| Treating out-of-range low as a fault | False device alerts at low water | Separate "below range" from "no data" |
| Using wall-clock time in the ESP32 logic | Replay breaks the 2-hour hysteresis | Count samples, not milliseconds |
| Floats in Python vs ESP32 | Parity mismatches | Use integer mm and mm/h |
| Forgetting barrier cost | BOM blows the budget | Cost actuators and both end nodes first |
| Unverified links and prices | Panel opens links; stale prices look careless | Check on the submission day; save screenshots |
| Hiding misses | Violates the "honest testing" principle | Report every event, even failures |
| Injecting the gap on a flood you used for tuning | Not a real test | Put the gap on a test-period flood |

## Appendix B: Minimal "must-have" path if time is short

1. Pick a river pair using the screening script (Phase 1).
2. Build the logic and evaluate (Phases 3-4) with all three tables and the main plot.
3. BOM, power budget, and failure design (Phase 2, 7.2).
4. Variant D in Python (local-only run) and a basic Wokwi replay with LEDs and OLED.
5. README, design pack, 12-slide PPT.

## Appendix C: Assumptions to write down (starter list)

- Bridge gauge in the dataset represents the bridge location; its levels are used directly as the bridge water level.
- The sensor measures distance to the water surface; conversion to level uses a known sensor height.
- Danger/warning levels are computed over the full downloaded record (as specified), while the alert-logic parameters are tuned on the training period only.
- Flood events are separated by at least 24 h below danger level.
- A false L3 is an L3 episode with no danger crossing within 12 h of its start (strict definition).
- The cellular link is modelled as Wi-Fi + MQTT in Wokwi.
- Barrier is a light-duty arm driven by a linear actuator at each end.
- Pier tilt (Variant C) is simulated from stated assumptions, not measured.
