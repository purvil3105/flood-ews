# Running the Wokwi ESP32 simulation: step by step

**Live shared Wokwi project:** https://wokwi.com/projects/482501263347332097

This guide shows how to run the bridge controller firmware in the browser on [wokwi.com](https://wokwi.com). You need no hardware and no installs (one optional Python script is covered in Part 4). It also says what you should see at each moment, and how to prove that the ESP32 makes the same decisions as the Python simulation.

**Time needed:** about 15 minutes to set up, 2 minutes per replay loop.

---

## 1. What the simulation is

The ESP32 runs the **same alert logic** as `src/alert_logic.py`, ported line by line to C++ in `wokwi/flood_logic.h`. It is fed **real flood data**: four windows from the River Wharfe record, including the brief's faults. It then drives LEDs, servos and an OLED exactly as the field unit would drive beacons, drop arms and the sign.

Wokwi has no 4G modem, JSN-SR04T, solenoid latch or LED beacon, so some parts are stand-ins:

| Field hardware (real design) | Wokwi stand-in | Pin |
|---|---|---|
| SIMCom A7670C 4G modem + MQTT/TLS | Wi-Fi (`Wokwi-GUEST`) + public MQTT broker, no TLS | - |
| JSN-SR04T waterproof ultrasonic | HC-SR04 (distance slider) | TRIG 5, ECHO 18 |
| CAUTION / CLOSED sign | SSD1306 OLED 128×64 | SDA 21, SCL 22 |
| Watch indicator (engineer only, no field light) | Green LED "L1 Watch" | 12 |
| Amber LED beacon (L2 CAUTION) | Yellow LED "L2 Caution" | 14 |
| Red LED beacon, end A / end B (L3 CLOSED) | Red LEDs "Red End 1" / "Red End 2" | 27 / 26 |
| Drop-arm barrier with 12 V solenoid latch, end A / end B | Servos A / B (0° = open, 90° = closed) | 13 / 32 |
| (none: the field unit has no hooter) | Buzzer, a demo cue at L3 only | 25 |
| Network OK / network down (a test input) | Slide switch "NET OK / DOWN" | 34 |
| Replay real data / live sensor (a test input) | Slide switch "REPLAY / LIVE" | 33 |
| Engineer re-arm after inspection | Blue push button "Auth Reset" | 4 |

**Demo time scale:** one 15-minute river sample is processed every **180 ms**. So 1 second of simulation ≈ 1 h 23 min of river time, and the whole replay (660 samples, 165 h of river time) takes about **2 minutes**, then loops.

---

## 2. Files you need (all in `wokwi/`)

| File | What it is | Edit it? |
|---|---|---|
| `sketch.ino` | Main firmware: reads data, runs both logic copies, drives outputs, MQTT, Serial log | No |
| `diagram.json` | The circuit: parts and wires | No |
| `libraries.txt` | Arduino libraries Wokwi must install | No |
| `flood_logic.h` | The alert state machine (C++ port of `alert_logic.py`) | No |
| `config.h` | Tuned thresholds, **generated** from `config.yaml` by `src/export_wokwi.py` | No (regenerate instead) |
| `replay_data.h` | 660 real 15-min samples (bridge, upstream, rain), **generated** | No (regenerate instead) |
| `receiver.py` | Optional: runs on your PC, prints who would be told at each level | - |

If you change `config.yaml` or re-tune, run `python src/run_all.py` (or `python src/export_wokwi.py`) so `config.h` and `replay_data.h` are regenerated. Then paste the new versions into Wokwi.

---

## 3. Create the Wokwi project

1. Go to **https://wokwi.com** and **sign in** (free). Signing in is needed to save the project and get a share link.
2. Click **New Project** → **ESP32** → choose the **Arduino** template (the plain "ESP32" starter). You get a project with two tabs: `sketch.ino` and `diagram.json`.
3. **`sketch.ino` tab:** select all (Ctrl+A), delete, and paste the full contents of `wokwi/sketch.ino`.
4. **`diagram.json` tab:** select all, delete, and paste the full contents of `wokwi/diagram.json`. The parts appear on the canvas: ESP32, OLED, HC-SR04, two servos, four LEDs, buzzer, two slide switches and a button. Wires are drawn automatically. You can drag parts to tidy the layout; that does not change the wiring.
5. **Add the three header files.** Click the small **▾ arrow** to the right of the file tabs → **New file…**, and create each of these with exactly this name, pasting in the contents of the matching file:
   - `config.h`
   - `flood_logic.h`
   - `replay_data.h` (large, about 835 lines; paste it all)
6. **Add the libraries.** Either:
   - **▾ → New file… → `libraries.txt`**, and paste the 4 lines from `wokwi/libraries.txt`, or
   - open the **Library Manager** tab, click **+**, and add `PubSubClient`, `Adafruit SSD1306`, `Adafruit GFX Library` and `ESP32Servo`.
7. **Do not add any other `.cpp` file.** In particular, not the parity test harnesses: they have their own `main()` and the build will fail with "multiple definition".
8. Live shared project URL: **https://wokwi.com/projects/482501263347332097** (linked in README §3 and Slide 14). If you fork or re-create it, save your project and update that URL.

---

## 4. Run it

1. Check the two slide switches on the canvas. The firmware expects:
   - **REPLAY / LIVE** in the position that reads **HIGH**, which means REPLAY.
   - **NET OK / DOWN** in the position that reads **HIGH**, which means NET OK.

   You do not need to guess the orientation: the OLED's 4th text line shows `REPLAY NET:OK` when both are right. If it shows `LIVE` or `NET:DOWN(D)`, click that switch to flip it.
2. Press the green **▶ Start the simulation** button. The first build takes 30–60 s while Wokwi compiles the libraries.
3. The OLED shows `Wharfe Flood EWS / Connecting WiFi...` for up to 4 s, then the live status screen:
   ```
   NORMAL                 <- big text: NORMAL / WATCH / CAUTION / CLOSED (what the road sign would show)
   Stage: 0.86m  L0       <- level the logic is using (m) and the alert level
   Sensor: OK             <- bridge sensor health: OK / SPIKE / STUCK / SILENT (+ "UP:DOWN" if upstream lost)
   REPLAY NET:OK          <- mode switches
   2024-01-21T00:00Z      <- river time of the sample being processed
   ```
4. Open the **Serial Monitor** (it opens automatically below the canvas). You see one CSV line per sample:
   ```
   index,timestamp_utc,state,health,b_eff_mm,final_state,local_state,mode
   91,2024-01-21T22:45Z,3,OK,2488,3,1,NET_OK
   ```
   - `state`, `health`, `b_eff_mm`: what the **full** (server) logic decided. These columns are used for the parity check.
   - `final_state`: what the outputs actually show = max(full, local).
   - `local_state`: what the bridge-only fallback logic decided (Variant D).
   - `mode`: `NET_OK` or `NET_DOWN_LOCAL_ONLY`.

Wokwi sometimes runs slower than real time (see the speed % at the top of the canvas). So **use the timestamp on the OLED, not your stopwatch,** to follow the timeline below.

---

## 5. What you should see: the replay timeline

The replay has four windows. At the start of each window the logic state and the barrier latch are reset, so each window starts clean. Times below are river time (on the OLED) and the approximate wall-clock second at full speed.

### Window 1: Events 12 and 13, a double flood in January 2024 (samples 0–360, ≈ 0–65 s)

| River time (OLED) | ≈ s | What happens | Why |
|---|---|---|---|
| 2024-01-21 00:00 | 0 | NORMAL, stage 0.86 m, Sensor OK | River below the sensor range: the sensor reports **BELOW_RANGE**, shown at the 0.86 m floor. This is low water, not a fault. |
| 07:15 → 09:15 | 5–7 | Green WATCH, then back to NORMAL | The upstream gauge rises at 270 mm/h (L1 rule: ≥ 250 mm/h); the alert clears after 2 h |
| 14:00 → 19:00 | 10–14 | WATCH | The river is now inside the sensor range and rising |
| **20:00** | 14 | **Yellow LED, OLED "CAUTION"** (L2) | The upstream forecast says the bridge will pass warning level (2.311 m) within 3 h, though the bridge is still at 1.85 m |
| **22:45** | 16 | **Both red LEDs, servos swing to 90°, OLED "CLOSED", buzzer** (L3) | The forecast says danger level within 3 h. The true crossing is at **02:45 next day**, so this is a **240-minute lead**. |
| 2024-01-22 15:30 | 28 | Yellow LED comes on (state drops to L2), but **the red LEDs stay on, the servos stay at 90° and the OLED still says CLOSED** | The **barrier latch**: once closed, the bridge stays closed until a person re-arms it. Press **Auth Reset** now (hold about ½ s) and the arms open and the red LEDs go off. Pressing it while still at L3 does nothing. |
| 21:45 → 2024-01-23 01:00 | 33–35 | L1, then NORMAL | Each step down needs **2 h (8 samples) continuously below the clear line** |
| 2024-01-23 17:15 → 21:15 | 47–50 | WATCH ↔ CAUTION | The second flood wave is coming: the upstream gauge rises at 543 mm/h above 1.2 m, then the forecast passes warning level |
| **22:00** | 50 | **CLOSED again** | Event 13: the crossing is at 01:15, a **195-minute lead** |
| 2024-01-24 12:30 | 61 | State L2; the barrier stays latched until reset | Same latch behaviour |

### Window 2: the brief's 12 h stuck sensor, March 2024 (samples 361–457, ≈ 65–82 s)

| River time | ≈ s | What happens | Why |
|---|---|---|---|
| 2024-02-29 18:00 | 65 | NORMAL, window reset | |
| 2024-03-01 00:00 | 70 | (Nothing visible yet) | The raw reading freezes at exactly 1.193 m. A real ultrasonic always jitters by a few mm, so an exact repeat is suspicious. |
| **02:30** | 71 | **OLED "Sensor: STUCK"**, stage jumps to about 1.72 m, WATCH | After 12 identical readings the sensor is declared STUCK (detected 150 min after the freeze). The logic now uses the **virtual sensor**: the upstream level 7 h earlier, converted to a bridge level, **plus a 550 mm safety margin**. That is why the stage reads higher than the frozen 1.19 m. The sudden 0.5 m jump also looks like a fast rise, which briefly gives WATCH. |
| 05:15 | 73 | NORMAL, still STUCK | The river is genuinely low, so no flood alarm. The STUCK flag is a **device alert to the engineer**, never a flood alarm. |
| **12:00** | 78 | **"Sensor: OK"**, stage 1.02 m | The sensor recovers, so the logic switches back to the real reading |

### Window 3: Event 15 with the brief's 6 h data gap during a flood, New Year 2025 (samples 458–602, ≈ 82–108 s)

| River time | ≈ s | What happens | Why |
|---|---|---|---|
| 2024-12-31 06:00 | 82 | NORMAL, stage 0.86 m (below range) | |
| **19:30** | 92 | **CAUTION** while the bridge still reads 0.86 m | The upstream gauge is rising at 485 mm/h and is already above 1.2 m: the "upstream rising fast" L2 rule. The flood is still about 7 h away from the bridge. **This is the key advantage of the upstream gauge.** |
| 22:30 | 94 | Back to WATCH | The forecast eased briefly |
| **23:00** | 95 | **"Sensor: SILENT"** | The 6 h gap starts at 22:45. After 2 missing samples (30 min) the sensor is declared SILENT and the virtual sensor takes over. |
| 23:45 | 95 | CAUTION | |
| **2025-01-01 00:15** | 96 | **CLOSED** while the sensor is still silent | The forecast reaches 3.095 m, within 150 mm of danger. While the bridge sensor is bad, that tighter margin is enough for L3 (the "sensor bad" rule). The crossing is at 04:00, a **225-minute lead, during a total sensor outage**. |
| 04:45 | 99 | "Sensor: OK", stage 3.24 m, still CLOSED | Data is back, and the river really is above danger |

### Window 4: debris spikes, December 2025 (samples 603–659, ≈ 108–119 s)

| River time | ≈ s | What happens | Why |
|---|---|---|---|
| 2025-12-18 10:00 | 108 | WATCH, stage 2.19 m | Window reset on a falling river |
| **14:15** | 112 | **"Sensor: SPIKE"** for one sample. The stage stays at 2.16 m; the alert does **not** change. | The raw reading jumped to 4.77 m (floating debris under the sensor). A jump over 600 mm in 15 min is held for one sample and only accepted if the next sample agrees. It didn't, so it was rejected. |
| **18:45** | 115 | Same again (raw 4.75 m rejected) | Second spike |
| 22:45 | 118 | NORMAL | |

After sample 659 the replay loops back to Window 1.

---

## 6. Things to try

### A. Network down: the bridge acts alone (Variant D)
Flip **NET OK / DOWN** to DOWN during Window 1. The OLED shows `NET:DOWN(D)` and MQTT publishing stops. The outputs now follow **only the bridge-only logic**: no upstream gauge, no rain, no forecast. Watch the Serial columns `state` (what the server would have said) and `final_state` (what the outputs do). With the network down, L3 for Event 12 comes **much later**: the bridge-only rules need the bridge itself to reach 3.015 m, or 2.665 m and rising fast. In the full 5-year simulation (Run C) that cost leads 240 → 45 min for this event, but the bridge still closes before the danger crossing. Flip back to OK and the server logic takes over again.

Note: the bridge always runs the local logic, even when the network is up. That is why outputs = **max(server, local)**: if the server is slow or wrong-low, the local copy still closes the bridge.

### B. Barrier latch and re-arm
After any closure, let the river fall until the yellow or green LED shows a lower state. The red LEDs and servos stay closed. Press and hold **Auth Reset** for about ½ s: the arms open. In the field this is the engineer or patrol re-arming the gravity arm after inspecting the bridge. The firmware reads the button once per sample (every 180 ms), so a very quick tap can be missed.

### C. LIVE mode: be the river with the slider
Flip **REPLAY / LIVE** to LIVE. The OLED shows `LIVE` and the bridge-only logic now uses the HC-SR04. Click the HC-SR04 on the canvas to get its **distance slider** (2–400 cm). The sensor face is at 5.359 m, so:

**stage (m) = 5.359 − distance (m)**

| Slider distance | Stage | Expected level (hold it still for a few seconds) |
|---|---|---|
| 350–400 cm (start: 350) | 1.86–1.36 m | NORMAL (L1 starts at ≥ 1.911 m) |
| ≤ 344 cm | ≥ 1.911 m | WATCH (warning − 0.4 m) |
| ≤ 304 cm | ≥ 2.311 m | CAUTION (warning level) |
| ≤ 234 cm | ≥ 3.015 m | CLOSED (danger − 0.1 m) |
| ≤ 269 cm **while moving it down steadily** | ≥ 2.665 m and rising ≥ 300 mm/h | CLOSED early: the rate-of-rise rule |

Things to notice in LIVE mode:
- **Big jumps are treated as spikes first.** If you drag the slider by more than 60 cm in one go, the OLED shows `SPIKE` for one sample, and the new level is accepted on the next sample once it is confirmed.
- **Clearing is slow on purpose.** Moving the slider back up drops the level **one step at a time, and only after 8 samples (≈ 1.5 s) below the clear line**:
  - L3 clears below 2.815 m (distance > 254 cm).
  - L2 clears below 2.011 m (> 334 cm).
  - L1 clears below 1.811 m (> 355 cm).
- **The barrier still latches.** Use Auth Reset after a closure.
- The firmware adds **±3 mm of jitter** to the simulated echo. Wokwi's HC-SR04 is noise-free, and a perfectly constant reading would (correctly) trip the STUCK detector after 12 samples. A real JSN-SR04T always jitters.

### D. See the alerts on your PC (optional)
While the simulation runs with NET OK:
```bash
pip install "paho-mqtt>=2.0"
python wokwi/receiver.py
```
It subscribes to `flood/bridge/#` on the public `broker.hivemq.com` and prints one line per state change. It shows who would be told:
```
[ALERT L1 WATCH]   -> SMS to Site Engineer ...
[ALERT L2 WARNING] -> SMS to Highway Patrol + Engineer: Bridge sign CAUTION active.
[ALERT L3 CLOSE]   -> SMS to Highway Patrol + Engineer: Red lights & barriers CLOSED.
[DEVICE FAULT]     -> SMS to Site Engineer: Sensor status = STUCK (virtual fallback active).
```
The firmware publishes these topics:

| Topic | Content |
|---|---|
| `flood/bridge/state` | 0–3 (retained) |
| `flood/bridge/level` | metres |
| `flood/bridge/fault` | OK / SPIKE / STUCK / SILENT |
| `flood/bridge/heartbeat` | every 4th sample |

The public broker is shared with the world. If you see stray messages, someone else is using the same topic. In the field the A7670C uses a private broker with TLS and a device token.

---

## 7. Prove the ESP32 matches Python (parity from a real Wokwi run)

The repo already proves C++ = Python by compiling `flood_logic.h` with g++ (`results/parity_report.txt`). This step proves it again **from the actual Wokwi run**.

1. Run the simulation in **REPLAY** mode for at least one full loop, until the Serial Monitor index passes 659 and starts again at 0 (about 2 minutes). The NET switch does not matter: the `state` column always logs the full logic.
2. Click in the Serial Monitor, select all the text (Ctrl+A, or drag), and copy it.
3. Paste it into a new file **`results/wokwi_log.csv`** and save. Boot messages above the header, repeated loops and `LIVE` lines are all fine: the script skips them and matches samples by their `index`.
4. Run:
   ```bash
   python src/compare_parity.py --wokwi-log results/wokwi_log.csv
   ```
5. Expected output:
   ```
   Parity samples compared: 660
     Alert State match: 660/660 (100.00%)
     Health Flag match: 660/660 (100.00%)
     b_eff_mm    match: 660/660 (100.00%)
     PERFECT 100.00% PARITY across all states, health flags, and millimetre levels!
   ```
   If you captured less than a full loop, it compares only the samples you have.

A screenshot of this output next to the Wokwi canvas makes a good slide or README image.

---

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `fatal error: config.h: No such file` (or `flood_logic.h`, `replay_data.h`) | The file is missing or misnamed: names are case-sensitive and must end in `.h` |
| `PubSubClient.h` / `Adafruit_SSD1306.h` / `ESP32Servo.h` not found | `libraries.txt` is missing, or a library name is misspelt |
| `multiple definition of main` / `setup` | An extra `.cpp` file was added. Delete it. |
| OLED stays black | Check that `diagram.json` was pasted completely (OLED on SDA 21 / SCL 22, address 0x3C) |
| OLED says `LIVE` or `NET:DOWN(D)` at start | Click the matching slide switch once |
| Nothing changes for many seconds | Look at the OLED timestamp: Window 1 is quiet until about 20:00 river time. Also check the simulation speed %. |
| `receiver.py` error about `CallbackAPIVersion` | Upgrade: `pip install "paho-mqtt>=2.0"` |
| `receiver.py` connects but prints nothing | The NET switch must be OK. State messages print only on a **change**: wait for the next one. |
| Parity script: "no 'index,timestamp_utc,...' header line found" | Copy from the very top of the Serial Monitor so the header line is included, or restart the simulation and copy again |

---

## 9. Where the demo differs from the field unit

Say these differences openly if you present the demo:

- **Comms:** Wi-Fi + public MQTT stands in for the A7670C 4G modem with TLS and SMS fallback.
- **One board drives both ends.** In the field, end B is a second ESP32 that obeys end A over 865–867 MHz LoRa. After 3 missed heartbeats it holds its outputs and turns amber on.
- **Closing delay:** servos move at once. The field unit flashes red for 2 minutes before releasing the solenoid latch. At the demo speed that is shorter than one 180 ms step, so it is not shown.
- **Buzzer:** a demo cue only. The field design has no hooter.
- **No temperature correction:** the demo uses a fixed 343 m/s speed of sound. The field node corrects it with a DS18B20.
- **GPIO 12** drives the L1 LED here. On real ESP32 hardware GPIO 12 is a boot strapping pin and should be moved to another pin.
