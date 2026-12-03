"""Generate polished HTML and PDF Design Pack (docs/design_pack.pdf) via headless Chrome."""

from __future__ import annotations

import html
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RES = ROOT / "results"


def df_to_html_table(df: pd.DataFrame, max_col_width: int = 48) -> str:
    ths = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    trs = []
    for _, row in df.iterrows():
        tds = []
        for c in df.columns:
            val = "" if pd.isna(row[c]) else str(row[c])
            if val.startswith("http"):
                short = val.replace("https://", "").replace("http://", "")
                if len(short) > 34:
                    short = short[:31] + "..."
                cell = f'<a href="{html.escape(val)}">{html.escape(short)}</a>'
            else:
                cell = html.escape(val)
            tds.append(f"<td>{cell}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"


def img_tag(rel_path: str, caption: str, width_pct: int = 96) -> str:
    abs_uri = (ROOT / rel_path).resolve().as_uri()
    return (
        f'<figure style="text-align:center;margin:10px 0 14px 0;">'
        f'<img src="{abs_uri}" style="max-width:{width_pct}%;height:auto;border:1px solid #d1d5db;border-radius:4px;"/>'
        f'<figcaption style="font-size:8.5pt;color:#4b5563;margin-top:4px;">{html.escape(caption)}</figcaption>'
        f"</figure>"
    )


def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    bom = pd.read_csv(DOCS / "bom.csv")
    pwr = pd.read_csv(DOCS / "power_budget.csv")
    yearly = pd.read_csv(DOCS / "yearly_cost.csv")
    scorecard = pd.read_csv(RES / "river_screening_scorecard.csv")
    t1 = pd.read_csv(RES / "table1_events_B_faulty_full.csv")
    t2 = pd.read_csv(RES / "table2_false_alarms.csv")
    t3 = pd.read_csv(RES / "table3_fault_handling.csv")
    sens = pd.read_csv(RES / "sensitivity.csv")

    score_cols = [
        "river", "upstream_name", "bridge_name", "dist_km", "lag_min",
        "lag_corr_rise", "bridge_miss_pct", "stage_range_m", "danger_events", "max_3h_rise_m"
    ]
    score_view = scorecard[score_cols].head(6)

    bom_view = bom.copy()
    bom_view["Unit Price (INR)"] = bom_view["Unit Price (INR)"].map(lambda x: f"₹{int(x):,}")
    bom_view["Total (INR)"] = bom_view["Total (INR)"].map(lambda x: f"₹{int(x):,}")

    cfg_text = html.escape((ROOT / "config.yaml").read_text(encoding="utf-8"))
    assump_text = html.escape((ROOT / "ASSUMPTIONS.md").read_text(encoding="utf-8"))

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Design Pack — Highway Bridge Flood Early-Warning System (Case 1)</title>
<style>
  @page {{ size: A4; margin: 14mm 14mm 15mm 14mm; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; font-size: 9.5pt; line-height: 1.42; color: #1f2937; }}
  h1 {{ font-size: 18pt; color: #0f172a; border-bottom: 2.5px solid #1d4ed8; padding-bottom: 6px; margin-bottom: 6px; }}
  h2 {{ font-size: 12.5pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 3px; margin-top: 16px; page-break-after: avoid; }}
  h3 {{ font-size: 10.5pt; color: #1f2937; margin-top: 10px; page-break-after: avoid; }}
  .kpi-row {{ display: flex; gap: 10px; margin: 10px 0 14px 0; }}
  .kpi {{ flex: 1; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 8px 10px; text-align: center; }}
  .kpi .val {{ font-size: 14pt; font-weight: bold; color: #1d4ed8; }}
  .kpi .lbl {{ font-size: 8pt; color: #374151; }}
  .callout {{ background: #f8fafc; border-left: 4px solid #1d4ed8; padding: 8px 12px; margin: 8px 0; font-size: 9pt; }}
  table {{ width: 100%; border-collapse: collapse; margin: 5px 0 8px 0; font-size: 7.5pt; page-break-inside: auto; }}
  th {{ background: #1e3a8a; color: white; text-align: left; padding: 3.5px 4.5px; font-weight: 600; }}
  td {{ border-bottom: 1px solid #e5e7eb; padding: 2.6px 4.5px; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #f9fafb; }}
  tr {{ page-break-inside: avoid; }}
  pre {{ background: #0f172a; color: #e2e8f0; padding: 8px 10px; border-radius: 5px; font-size: 7.6pt; line-height: 1.32; overflow-x: auto; white-space: pre-wrap; page-break-inside: avoid; }}
  .page-break {{ page-break-before: always; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
</style>
</head>
<body>

<h1>Highway Bridge Flood Early-Warning System — Engineering Design Pack</h1>
<p style="color:#4b5563;margin-top:0;">Case Study 1 | River Wharfe Validation (2021–2025, 15-min) + Off-Grid Indian Highway Hardware Design | Date: 2026-12-03</p>

<div class="kpi-row">
  <div class="kpi"><div class="val">₹24,925</div><div class="lbl">Total Installed BOM (incl. 10% contingency &amp; 1-yr SIM)</div></div>
  <div class="kpi"><div class="val">172 min</div><div class="lbl">Median L3 Lead Time (210 min on Unseen Test)</div></div>
  <div class="kpi"><div class="val">15 / 16</div><div class="lbl">Events ≥ 60 min Lead (6/6 on Unseen Test)</div></div>
  <div class="kpi"><div class="val">1.00 / yr</div><div class="lbl">Strict False L3 Rate (0.00/yr Lenient)</div></div>
  <div class="kpi"><div class="val">100.0%</div><div class="lbl">Python ↔ ESP32 C++ Parity (660/660 samples)</div></div>
</div>

<h2>1. Executive Summary</h2>
<p>This design pack presents an off-grid, solar-powered flood early-warning system for a two-lane, 6-span highway bridge subject to rapid flash rises, floating debris, weak cellular coverage, and multi-day monsoon cloud cover. The architecture combines a low-cost under-deck non-contact ultrasonic sensor (with air-temperature compensation and 7-ping median filtering) at the bridge, an upstream gauge posting over cellular MQTT, and a dual-path ESP32 state machine: cloud-primary prediction plus autonomous local fallback (<strong>Variant D</strong>) driving red strobe beacons, a P10 caution/closure sign, and dual 12 V linear-actuator barrier arms even if the server or cellular network fails.</p>
<div class="callout"><strong>Headline Simulation Result:</strong> Level 3 (Close Bridge) fired <strong>172 minutes</strong> (median; unseen 2024–2025 test median <strong>210 min</strong>) before danger level in <strong>15 of 16 events</strong> (<strong>6 of 6</strong> unseen test events), with <strong>1.00 false L3 alerts per year</strong> (train 1.00/yr, test 1.00/yr) and zero misses even across a 6-hour blind data gap on the rising limb of Event 15.</div>

<h2>2. Site Context, Vertical Geometry &amp; Assumptions</h2>
<ul>
  <li><strong>Bridge Geometry:</strong> 6-span two-lane highway crossing (~150 m deck). Sensor mounted under the soffit at mid-span (away from pier turbulence/debris jams) at <code>deck_bottom = HFL + 1.5 m = 6.359 m</code>.</li>
  <li><strong>Ultrasonic Range Envelope (JSN-SR04T, 0.25–4.50 m):</strong> At HFL (<code>4.859 m</code>), air gap is <code>1.50 m</code> (&gt; <code>0.25 m</code> blind zone). At Danger (<code>3.115 m</code>) and Warning (<code>2.311 m</code>), air gaps are <code>3.24 m</code> and <code>4.05 m</code>. Below <code>1.86 m</code> stage (gap &gt; 4.50 m), no-echo is classified explicitly as <code>LOW_WATER_BELOW_RANGE</code> rather than a fault.</li>
  <li><strong>Solar Sizing Context:</strong> Himalayan foothill highway monsoon climate (Rishikesh/Dehradun, 30.10°N, 78.29°E), using NASA POWER 2021–2024 daily GHI (worst 5-day rolling monsoon spell = <code>1.64 kWh/m²/day</code>).</li>
  <li><strong>Key Design Assumptions:</strong> All assumptions (gauge representation, train-only tuning, strict 12-h false-alarm horizon, light-duty swing barrier arms) are tracked in <code>ASSUMPTIONS.md</code> and Appendix B.</li>
</ul>

<h2>3. River Selection &amp; Hydrological Data</h2>
<p>Using <code>src/screen_rivers.py</code> across 80 UK Environment Agency same-river gauge pairs (10–50 km apart, 2021–2025), <strong>River Wharfe: Addingham (Upstream) → Collingham (Bridge)</strong> was selected for its 29.21 km main-stem reach, 7.00-hour flood-wave lag (<code>420 min</code>), highest level predictability (<code>R² = 0.93</code>), 2.46 m stage range, and 99.995% data completeness (OGL v3.0). Hourly rainfall and temperature were fetched from Open-Meteo ERA5 (CC-BY 4.0).</p>
{df_to_html_table(score_view)}
<ul>
  <li><strong>Locked Bridge Levels (2021–2025 valid samples):</strong> Median = <code>0.658 m</code> | Warning (98th pct) = <code>2.311 m</code> | Danger (99.5th pct) = <code>3.115 m</code> | HFL = <code>4.859 m</code> | Deck Bottom = <code>6.359 m</code>.</li>
  <li><strong>Chronological Train/Test Split (<code>2024-01-01</code>):</strong> Train 2021–2023 (3.00 yr, <strong>10 danger events</strong>) used strictly for fitting and tuning; Test 2024–2025 (2.00 yr, <strong>6 danger events</strong>) held out untouched.</li>
</ul>
{img_tag("results/phase1_lag_xcorr.png", "Figure 1: Cross-correlation of 15-minute river rise showing 420-min (7.00 h) travel lag from Addingham to Collingham.", 76)}
{img_tag("results/phase1_river_overview.png", "Figure 2: 5-year River Wharfe stage record (2021–2025) with 16 danger crossings, Warning/Danger/HFL lines, and 2024-01-01 split.")}

<div class="page-break"></div>
<h2>4. System Architecture</h2>
<p>The system uses a <strong>hybrid edge + cloud architecture</strong>. Upstream readings post over 4G MQTT to the cloud server, which runs the full predictive state machine and dispatches L1 (Site Engineer), L2 (Highway Patrol + Caution Sign), and L3 (All + Red Strobes + Dual Barriers). Simultaneously, the bridge ESP32 runs an autonomous local state machine (<code>final_state = max(local_state, remote_state)</code>) and syncs across the 150 m bridge deck to the far-end node via 433 MHz LoRa.</p>
{img_tag("results/phase2_system_diagram.png", "Figure 3: End-to-end hybrid edge + cloud system diagram with Variant D autonomous fallback path.")}

<h2>5. Sensor Selection &amp; Debris/Silt Survival</h2>
<table>
  <thead><tr><th>Option</th><th>Approx. Cost</th><th>Pros</th><th>Cons for This Site</th><th>Verdict</th></tr></thead>
  <tbody>
    <tr><td><strong>JSN-SR04T Waterproof Ultrasonic + DS18B20</strong></td><td>₹345 + ₹73</td><td>Non-contact (above debris &amp; silt); IP67 probe; 2.5 m cable</td><td>0.25 m blind zone; 4.5 m range; temp &amp; rain/foam noise</td><td><strong>SELECTED</strong> (under-deck mount + 7-ping median + temp comp.)</td></tr>
    <tr><td>24/80 GHz Non-Contact Radar</td><td>₹18,000–₹45,000+</td><td>Immune to temp, rain, foam; 10–30 m range</td><td>Single unit exceeds or consumes entire ₹25,000 budget</td><td>Rejected (budget; future upgrade)</td></tr>
    <tr><td>Submersible Pressure (4–20 mA)</td><td>₹2,500–₹6,000</td><td>Full depth range; immune to air/foam</td><td>Submerged: vulnerable to log impacts, silt burial, cable snag</td><td>Rejected (debris &amp; silt risk)</td></tr>
    <tr><td>Float / Shaft Encoder in Well</td><td>₹8,000+ civil</td><td>Mechanically simple</td><td>Needs concrete stilling well on pier; silts up</td><td>Rejected (civil cost &amp; silting)</td></tr>
  </tbody>
</table>
<p><strong>Supporting Sensors:</strong> <code>DS18B20</code> stainless air-temp probe compensates sound speed <code>c(T) = 331.3 + 0.606·T</code>; 25 V resistive divider monitors battery health; local rain gauge was omitted in favour of upstream gauge + rainfall feed to preserve budget for dual-end barriers.</p>

<h2>6. Communication Choice &amp; Weak-Signal Strategy</h2>
<table>
  <thead><tr><th>Option</th><th>Cost</th><th>Assessment</th><th>Verdict</th></tr></thead>
  <tbody>
    <tr><td><strong>4G LTE Cat-1 (SIMCom A7670C) + SMA Mast Antenna + SMS Fallback</strong></td><td>₹1,349 + ₹122 + ₹1,050/yr SIM</td><td>Supports Indian LTE bands B1/B3/B5/B8/B40 (Airtel &amp; Jio); external mast improves weak bridge RSSI; SMS fallback delivers L2/L3 when packet data drops</td><td><strong>SELECTED</strong></td></tr>
    <tr><td>2G GSM (SIM800L)</td><td>~₹350</td><td>2G/3G sunset in India; incompatible with Jio</td><td>Rejected (obsolescence)</td></tr>
    <tr><td>NB-IoT</td><td>~₹1,800</td><td>Uneven rural highway tower activation &amp; limited retail M2M SIMs</td><td>Rejected (coverage risk)</td></tr>
    <tr><td>433 MHz LoRa (SX1278 Ra-02)</td><td>₹379 × 2</td><td>Ideal for 150 m bridge end-to-end link; needs gateway for cloud backhaul</td><td>Used for bridge span link (and Variant A)</td></tr>
    <tr><td>Satellite (Iridium/Inmarsat)</td><td>₹25,000+</td><td>Far exceeds total ₹25,000 budget</td><td>Rejected (cost)</td></tr>
  </tbody>
</table>
<p><strong>Annual Data Volume:</strong> Normal mode sends 96 telemetry + 24 heartbeat packets/day (~150 B each = 17.6 KB/day). Across ~30 storm days/year at 1-min cadence (210.9 KB/day), total usage is <strong>11.93 MB/year</strong> (&lt; 1 MB/month average).</p>

<div class="page-break"></div>
<h2>7. Bill of Materials (BOM) — Verified 2026-12-03</h2>
<p>All 27 components below were verified from Indian suppliers on 2026-12-03. Industrial highway boom barriers exceed ₹25,000; this design uses light-duty PVC/aluminium swing arms driven by 12 V 1500 N linear actuators with built-in limit switches at both bridge ends.</p>
{df_to_html_table(bom_view)}

<div class="page-break"></div>
<h2>8. Power Budget &amp; 5-Cloudy-Day Monsoon Sizing</h2>
<p>Using NASA POWER daily GHI for 30.10°N, 78.29°E (2021–2024), worst 5-day rolling monsoon irradiance is <strong>1.64 kWh/m²/day</strong> (Jul–Aug mean 4.64, p10 2.83). System derating = <code>0.65</code>; 12V→5V buck efficiency = <code>0.88</code>; Lithium BMS usable DoD = <code>80%</code>.</p>
{df_to_html_table(pwr)}
<ul>
  <li><strong>Main Bridge Node (20 W PV + 12 V 10 Ah / 120 Wh, 96 Wh usable):</strong> Normal load = <code>3.71 Wh/day</code> (incl. 25% margin; <code>18.56 Wh</code> over 5 days). Worst-case 24-h L3 closure (pulsed P10 sign + strobe + actuator) = <code>76.28 Wh/day</code>. Min SoC over 5 monsoon days incl. a 24-h L3 storm = <strong>52.6%</strong> (and <strong>24.1%</strong> even under zero sun for 5 days).</li>
  <li><strong>Far-End Bridge Node (10 W PV + 12 V 5 Ah / 60 Wh, 48 Wh usable):</strong> Normal load = <code>2.92 Wh/day</code>; 24-h L3 storm = <code>31.13 Wh/day</code>. Min SoC = <strong>63.3%</strong>.</li>
</ul>
{img_tag("results/phase2_battery_autonomy.png", "Figure 4: Simulated 5-cloudy-day monsoon battery State of Charge including a 24-hour Level 3 storm closure on Day 4.", 82)}

<div class="page-break"></div>
<h2>9. Alert Logic, Fault Handling &amp; Train-Only Tuning</h2>
<p>All calculations run in <strong>integer millimetres and mm/h</strong> (<code>src/alert_logic.py</code> &amp; <code>wokwi/flood_logic.h</code>):</p>
<pre>INPUT each 15-min sample (raw_bridge_mm, raw_upstream_mm, rain6_tenth_mm):
  1. Bounds &amp; 2-Sample Spike Gate: reject &lt;0 or &gt;deck_bottom (6359 mm); hold single jumps &gt;600 mm for 1 step.
  2. Stuck &amp; Silent Checks: SILENT if missing &gt;= 2 steps (30 min); STUCK if identical for 12 steps (3 h)
     during active flow/upstream rise OR 32 steps (8 h) unconditionally.
  3. Virtual Sensor Fallback (fitted on 2021-2023 train only): bridge_hat = 1.601 * u(t - 420m) + 0.032 m.
     When STUCK or SILENT, substitute b_eff = bridge_hat + 0.200 m and raise separate device_fault alert.
  4. Predictive Feature: pred_up = virtual_sensor(u(t - (420 - 180) min)) forecasts bridge 3 h ahead.
  5. Escalate Immediately:
     L1 (Watch):   rain6 &gt;= 10.0 mm OR urate1 &gt;= 150 mm/h OR rate1 &gt;= 200 mm/h OR b_eff &gt;= 1711 mm
     L2 (Warning): b_eff &gt;= 2311 mm OR pred_up &gt;= 2061 mm OR (b_eff &gt;= 1811 &amp; rate1 &gt;= 300) OR (urate1 &gt;= 300 &amp; u &gt;= 1200)
     L3 (Close):   b_eff &gt;= 3015 mm OR pred_up &gt;= 2715 mm OR (b_eff &gt;= 2665 &amp; rate1 &gt;= 300)
                   OR (fault_fallback &amp; pred_up &gt;= 2565 mm)
  6. Hysteresis Step-Down: decrement state by 1 ONLY after clear condition holds for 8 steps (2 continuous hours).</pre>
{img_tag("results/phase4_tradeoff_curve.png", "Figure 5: 240-point grid search strictly on 2021–2023 training split; frozen operating point selected at 1.00 FA/yr.", 78)}

<div class="page-break"></div>
<h2>10. Simulation Results, Honest Testing &amp; Sensitivity</h2>
<h3>10.1 Table 1 — Danger-Level Crossings (Run B: Faulty Data, Full Logic)</h3>
{df_to_html_table(t1)}
<p><strong>Honest Assessment of Event 7 (45 min lead &lt; 60 min target):</strong> On 2023-10-20 (Storm Babet), heavy rainfall localized below Addingham caused Collingham to rise steadily at <code>0.15–0.25 m/h</code> (below the <code>0.30 m/h</code> rate trigger) while upstream Addingham peaked at only <code>1.656 m</code>, so L3 fired when bridge stage reached <code>3.025 m</code> (45 min before crossing <code>3.115 m</code>). All <strong>6 of 6 unseen test events (2024–2025)</strong> met the ≥ 60-min target (median <strong>210 min</strong>), including Event 15 during a 6-h blind gap.</p>

<h3>10.2 Table 2 — False Alarms Across Runs A–D</h3>
{df_to_html_table(t2)}

<h3>10.3 Table 3 — Fault Injection &amp; Stress-Test Handling</h3>
{df_to_html_table(t3)}
{img_tag("results/phase4_main_record.png", "Figure 6: Full 5-year Collingham bridge stage with L1/L2/L3 episode starts and train/test split.")}
{img_tag("results/phase4_event_zooms.png", "Figure 7: Event zoom windows (±18 h) across key train and all 6 unseen test flood crossings.")}
{img_tag("results/phase4_fault_demo.png", "Figure 8: Fault resilience — debris spike rejection, 12-h rising-limb stuck stress test, and Event 15 6-h blind gap.")}

<h3>10.4 Run E — Sensitivity Sweeps</h3>
{df_to_html_table(sens)}

<div class="page-break"></div>
<h2>11. Failure Mode &amp; Effect Design</h2>
<table>
  <thead><tr><th>Failure Scenario</th><th>Detection Mechanism</th><th>System Response</th><th>How Staff Find Out</th><th>Field Action</th></tr></thead>
  <tbody>
    <tr><td><strong>4G Signal Lost at Bridge</strong></td><td>2 missed 15-min heartbeats at server</td><td>Bridge ESP32 continues autonomous local logic (<strong>Variant D</strong>); barriers do not rely on network; tries SMS fallback for L2/L3; buffers logs locally</td><td>Server raises <code>NODE_OFFLINE</code> alert to site engineer</td><td>Check mast antenna &amp; carrier RSSI; precautionary patrol if heavy rain forecast</td></tr>
    <tr><td><strong>Battery Low / Monsoon Starvation</strong></td><td>25 V divider at Warning (&lt;11.6 V) and Critical (&lt;11.1 V)</td><td>Warning: reduce 4G cadence to hourly. Critical: disable P10 sign, keep ultrasonic + actuator logic alive, send final alert</td><td>Low-battery telemetry/SMS to site engineer before cutoff</td><td>Swap/recharge 12 V pack; clean PV panel &amp; inspect MPPT/PWM wiring</td></tr>
    <tr><td><strong>Sensor Hit by Debris / Fouled</strong></td><td>2-sample spike gate; 3-h/8-h stuck cross-check; 30-min silent timeout</td><td>Reject single spikes; on STUCK/SILENT switch to upstream virtual sensor (<code>+0.20 m</code> conservative margin)</td><td>Separate <code>DEVICE_FAULT</code> alert (<code>SPIKE/STUCK/SILENT</code>) to engineer</td><td>Inspect under-deck bracket &amp; transducer face after flood recedes</td></tr>
    <tr><td><strong>Cloud Server Down</strong></td><td>No MQTT PUBACK / heartbeat ack</td><td>Local edge state machine continues driving P10 sign, strobes &amp; both barriers; SMS bypass alerts</td><td>Direct SMS from bridge A7670C modem to patrol/engineer</td><td>Restart cloud MQTT/worker service</td></tr>
    <tr><td><strong>Upstream Gauge Offline</strong></td><td>Upstream timeout &gt; 45 min at server</td><td>Revert gracefully to local-only rules (<code>b_eff</code> + <code>rate1</code>); disables stale virtual prediction</td><td>Server flags <code>UPSTREAM_OFFLINE</code> to engineer</td><td>Restore upstream gauge power/comms</td></tr>
    <tr><td><strong>Barrier Actuator Fails</strong></td><td>Built-in limit switch / current-sense timeout</td><td>Red strobes, 103 dB hooters &amp; P10 <code>CLOSED</code> sign stay active; far-end LoRa arm still closes</td><td><code>BARRIER_FAULT</code> alert to highway patrol + engineer</td><td>Highway patrol deploys physical cones/manual closure at affected end</td></tr>
  </tbody>
</table>

<h2>12. Variants &amp; Wokwi ESP32 Parity Verification</h2>
<ul>
  <li><strong>Variant D (Offline Barrier Autonomy):</strong> Implemented in both Python (Run C, <code>C_faulty_local</code>) and ESP32 firmware (<code>final_state = max(local_state, remote_state)</code> with physical <code>NET DOWN</code> switch). Quantifies the upstream gauge value: full logic meets 60 min on <strong>15/16 events (172.5 min median)</strong> vs <strong>11/16 events (105 min median)</strong> local-only.</li>
  <li><strong>Wokwi ESP32 Parity Check:</strong> <code>wokwi/flood_logic.h</code> compiled and executed across 660 real replayed samples (Events 12–13, 12-h stuck, Event 15 6-h gap, and spikes) achieved <strong>660/660 (100.00%) exact match</strong> on alert state, health flag, and millimetre effective stage.</li>
  <li><strong>Other Brief Variants (Design Options):</strong> <em>Variant A (no mobile signal, village 4 km away):</em> add 865–867 MHz LoRa relay (~14 dBm, path loss ~103 dB over 4 km LoS, &gt;25 dB fade margin with <code>SX1276</code> + solar gateway at village). <em>Variant B (₹15,000 budget):</em> drop P10 sign &amp; one actuator to single-end gate + reflective signage + SMS-only comms (saves ~₹6,500, increases single-end bypass risk). <em>Variant C (Pier Tilt):</em> add IP67 MEMS inclinometer on pier cap with thermal-cycle baseline subtraction.</li>
</ul>
{img_tag("results/phase4_lead_time_bars.png", "Figure 9: L3 lead time comparison — Full Cloud+Upstream logic vs Variant D Local-Only fallback.", 80)}

<h2>13. Maintenance Schedule &amp; Yearly Running Cost</h2>
{df_to_html_table(yearly)}
<ul>
  <li><strong>Monthly:</strong> Remote health audit (battery voltage curve, cellular RSSI, median low-flow baseline).</li>
  <li><strong>Pre-Monsoon (May):</strong> Clean PV panels and ultrasonic face, lubricate actuator clevises, replace silica desiccant, test L1→L2→L3 barrier cycle.</li>
  <li><strong>Post-Flood:</strong> Inspect under-deck mount for snag damage, verify mounting datum, test manual authorised reset pushbutton.</li>
</ul>

<h2>14. Limitations &amp; Next Steps</h2>
<ul>
  <li><strong>Lower-Catchment Storms:</strong> Rain concentrated below the upstream gauge limits upstream predictive lead (observed in Event 7: 45 min lead). Adding a low-cost bridge tipping-bucket gauge in Phase 2 can improve L1/L2 local storm readiness.</li>
  <li><strong>Ultrasonic Low-Flow Floor &amp; Spray:</strong> Below <code>1.86 m</code> stage, echo loss is treated as safe low flow; heavy wind-driven spray requires field calibration of the 7-ping median filter during the first monsoon.</li>
  <li><strong>Next Steps:</strong> Field-survey cellular RSRP on the specific bridge deck, fabricate under-deck bracketry, burn in Wokwi-verified firmware with TLS MQTT credentials on A7670C, and run a 30-day dry-run before barrier commissioning.</li>
</ul>

<div class="page-break"></div>
<h2>15. Appendix — Locked Config, Assumptions &amp; Repository Layout</h2>
<h3>Appendix A: Locked <code>config.yaml</code></h3>
<pre>{cfg_text}</pre>
<h3>Appendix B: Assumptions (<code>ASSUMPTIONS.md</code>)</h3>
<pre>{assump_text}</pre>

</body>
</html>
"""
    html_path = DOCS / "design_pack.html"
    pdf_path = DOCS / "design_pack.pdf"
    html_path.write_text(html_doc, encoding="utf-8")

    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not chrome.exists():
        chrome = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
    if chrome.exists():
        cmd = [
            str(chrome),
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        subprocess.run(cmd, check=True)
        print(f"Generated {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")
    else:
        print(f"Chrome/Edge not found; HTML saved to {html_path}")


if __name__ == "__main__":
    main()
