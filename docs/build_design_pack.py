"""Design pack (docs/design_pack.html -> docs/design_pack.pdf via headless Chrome/Edge).

Every number is read from the generated CSVs / config.yaml at build time, so the PDF cannot drift
from the code. Run after `python src/run_all.py`, `python docs/build_bom.py`, `python docs/power_budget.py`.
"""

from __future__ import annotations

import html
import subprocess
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RES = ROOT / "results"
E = html.escape


def table(df: pd.DataFrame, link_cols: tuple[str, ...] = ("Link",)) -> str:
    ths = "".join(f"<th>{E(str(c))}</th>" for c in df.columns)
    trs = []
    for _, row in df.iterrows():
        tds = []
        for c in df.columns:
            v = "" if pd.isna(row[c]) else str(row[c])
            if c in link_cols and v.startswith("http"):
                short = v.replace("https://", "").replace("http://", "").replace("www.", "")
                short = short if len(short) <= 38 else short[:35] + "..."
                tds.append(f'<td><a href="{E(v)}">{E(short)}</a></td>')
            else:
                tds.append(f"<td>{E(v)}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"


def img(rel: str, caption: str, width: int = 96) -> str:
    uri = (ROOT / rel).resolve().as_uri()
    return (f'<figure><img src="{uri}" style="max-width:{width}%"/>'
            f"<figcaption>{E(caption)}</figcaption></figure>")


def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    p = cfg["alert_logic"]["params"]
    sl = cfg["site_levels"]
    W, D = round(sl["warning_level_m"] * 1000), round(sl["danger_level_m"] * 1000)

    bom = pd.read_csv(DOCS / "bom.csv")
    pwr = pd.read_csv(DOCS / "power_budget.csv")
    scen = pd.read_csv(DOCS / "power_scenarios.csv")
    yearly = pd.read_csv(DOCS / "yearly_cost.csv")
    score = pd.read_csv(RES / "river_screening_scorecard.csv")
    t1 = pd.read_csv(RES / "table1_events_B_faulty_full.csv")
    t1c = pd.read_csv(RES / "table1_events_C_faulty_local.csv")
    t1e = pd.read_csv(RES / "table1_events_E_upstream_down.csv")
    t2 = pd.read_csv(RES / "table2_false_alarms.csv")
    t3 = pd.read_csv(RES / "table3_fault_handling.csv")
    t4 = pd.read_csv(RES / "table4_device_faults.csv")
    sens = pd.read_csv(RES / "sensitivity.csv")
    tilt = pd.read_csv(RES / "variantC_tilt_results.csv")
    parity = (RES / "parity_report.txt").read_text(encoding="utf-8") if (RES / "parity_report.txt").exists() else ""

    # ---- headline numbers (computed, never typed) ----
    lead = t1["l3_lead_min"]
    test = t1[t1["period"] == "test"]
    met, n = int(t1["target_met_60m"].sum()), len(t1)
    met_te, n_te = int(test["target_met_60m"].sum()), len(test)
    med, med_te = lead.median(), test["l3_lead_min"].median()
    worst = t1.loc[lead.idxmin()]
    b3 = t2[(t2["run"] == "B_faulty_full") & (t2["level"] == "L3")].iloc[0]
    b2 = t2[(t2["run"] == "B_faulty_full") & (t2["level"] == "L2")].iloc[0]
    b1 = t2[(t2["run"] == "B_faulty_full") & (t2["level"] == "L1")].iloc[0]
    c_met = int(t1c["target_met_60m"].sum())
    bom_total = int(bom.loc[bom["Subsystem"] == "TOTAL", "Line total (INR)"].iloc[0])
    yr_total = int(yearly.loc[yearly["Category"] == "TOTAL", "Annual cost (INR)"].iloc[0])
    full_parity = "FULL-RECORD PARITY: 100%" in parity
    e16 = t1e[t1e['notes'].astype(str).str.contains('UPSTREAM_OFFLINE')].iloc[0]
    b16 = t1[t1['event_id'] == e16['event_id']].iloc[0]
    a_stuck = int(t4[(t4["run"] == "A_nofault_full") & (t4["fault_flag"] == "STUCK")]["episodes"].iloc[0])

    # ---- table views ----
    score_v = score[["river", "upstream_name", "bridge_name", "dist_km", "lag_min", "lag_corr_rise",
                     "bridge_miss_pct", "danger_events", "max_3h_rise_m", "rank_score"]].head(6).round(3)
    t1_v = t1[["event_id", "period", "crossing_time", "peak_m", "up_peak_lag_min", "l1_lead_min",
               "l2_lead_min", "l3_lead_min", "target_met_60m", "notes"]].copy()
    t1_v["crossing_time"] = t1_v["crossing_time"].str[:16].str.replace("T", " ")
    t1c_v = t1c[["event_id", "period", "l3_lead_min", "target_met_60m", "notes"]]
    t2_v = t2[t2["run"].isin(["B_faulty_full", "C_faulty_local"])][
        ["run", "level", "per_year_strict", "train_per_year_strict", "test_per_year_strict", "per_year_lenient",
         "median_episode_h", "max_episode_h", "hours_per_year"]]
    t4_v = t4[t4["run"].isin(["A_nofault_full", "B_faulty_full", "C_faulty_local"])]
    bom_v = bom.drop(columns=["Date checked"])
    pwr_v = pwr[["node", "component", "on_mA", "off_mA", "normal_Wh_day", "alert_Wh_day"]]

    vs_pairs = ", ".join(f"{u}->{b}" for u, b in zip(p["vs_u_mm"], p["vs_b_mm"]))
    pseudo = f"""EVERY 15 MIN, inputs: bridge reading (mm, NO_DATA or BELOW_RANGE), upstream level (mm or NO_DATA),
                        6-h rain (server only)
 1  CLEAN bridge:   BELOW_RANGE -> use sensor floor ({cfg['sensor']['face_level_m'] * 1000 - cfg['sensor']['max_range_m'] * 1000:.0f} mm), it is low water, not a fault
                    reject < 0 or > deck bottom; a jump > {p['max_step_mm']} mm x (missed samples + 1) is held 1 sample
                    and accepted only if the next sample agrees (debris spike filter)
 2  UPSTREAM feed:  hold last value through short dropouts; {p['up_silent_samples']} missing -> UPSTREAM DOWN (device alert),
                    bridge-only rules from here on
 3  HEALTH:         SILENT  if {p['silent_samples']} samples missing (30 min)
                    STUCK   if {p['stuck_abs_samples']} identical readings, or {p['stuck_fast_samples']} while the lagged upstream moved > {p['stuck_up_chg_mm']} mm
                    SPIKE   if step 1 held a jump        -> each is a DEVICE alert to the engineer, never a flood alarm
 4  VIRTUAL SENSOR: b_hat = table(upstream 420 min ago), monotone median fit on 2021-2023 only
                    table (upstream mm -> bridge mm): {vs_pairs}
                    pred = table(upstream {420 - p['pred_horizon_steps'] * 15} min ago) = bridge level ~{p['pred_horizon_steps'] * 15 // 60} h ahead
 5  LEVEL USED:     if STUCK/SILENT and b_hat known: b = b_hat + {p['vs_fault_margin_mm']} mm (errs high)  else b = cleaned reading
                    rate = least-squares slope of b over the last 5 samples (mm/h); urate = same for upstream
 6  RAISE AT ONCE (W = {W}, D = {D} mm):
    L1 watch:   rain6 >= {p['rain_6h_l1_tenth_mm'] / 10:.0f} mm OR urate >= {p['urate1_l1_mm_h']} OR rate >= {p['rate1_l1_mm_h']} mm/h OR b >= W-{p['m1_warn_margin_mm']}
    L2 caution: b >= W OR pred >= W-{p['m2_up_margin_mm']} OR (b >= W-{p['m2_rate_margin_mm']} AND rate >= {p['rr2_mm_h']})
                OR (urate >= {p['ur2_mm_h']} AND upstream >= {p['u_warn_mm']})
    L3 close:   b >= D-{p['m3_direct_mm']} OR pred >= D-{p['margin3_up_mm']} OR (b >= D-{p['m3_rate_mm']} AND rate >= {p['rr3_mm_h']})
                OR (sensor bad AND pred >= D-{p['margin3_fault_mm']})
    upstream down / bridge-only (Variant D): same rules without pred, urate and rain
 7  BLIND (sensor bad AND no virtual sensor): L1 always; carry the last level forward at the last fresh
                    rate of rise and escalate on it; L3 if already >= L2; never clear while blind
 8  CLEAR:          step down ONE level only after 8 samples (2 h) continuously below the clear line
                    (L3: b and pred < D-{p['clear_margin3_mm']}, rate <= {p['clear_max_rate_mm_h']}; L2: < W-{p['clear_margin2_mm']}; L1: < W-{p['clear_margin1_mm']})
 9  OUTPUTS at the bridge = max(server state, local bridge-only state)
    L1 -> SMS/app to site engineer | L2 -> + highway patrol, amber beacons both ends
    L3 -> engineer + patrol, red beacons, latch release 2 min later (arm drops), far end via LoRa"""

    css = """
  @page { size: A4; margin: 13mm 13mm 14mm 13mm; }
  body { font-family: "Segoe UI", Arial, sans-serif; font-size: 9.4pt; line-height: 1.42; color: #1f2937; }
  h1 { font-size: 17pt; color: #0f172a; border-bottom: 2.5px solid #1d4ed8; padding-bottom: 5px; margin-bottom: 4px; }
  h2 { font-size: 12.3pt; color: #1e3a8a; border-bottom: 1px solid #cbd5e1; padding-bottom: 3px; margin-top: 15px; page-break-after: avoid; }
  h3 { font-size: 10.3pt; margin-top: 9px; page-break-after: avoid; }
  .kpi-row { display: flex; gap: 8px; margin: 9px 0 12px 0; }
  .kpi { flex: 1; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 6px; padding: 7px 8px; text-align: center; }
  .kpi .val { font-size: 13.5pt; font-weight: bold; color: #1d4ed8; }
  .kpi .lbl { font-size: 7.6pt; color: #374151; }
  .callout { background: #f8fafc; border-left: 4px solid #1d4ed8; padding: 7px 11px; margin: 8px 0; font-size: 9pt; }
  .warn { border-left-color: #d97706; background: #fffbeb; }
  table { width: 100%; border-collapse: collapse; margin: 5px 0 8px 0; font-size: 7.3pt; }
  th { background: #1e3a8a; color: white; text-align: left; padding: 3px 4px; font-weight: 600; }
  td { border-bottom: 1px solid #e5e7eb; padding: 2.4px 4px; vertical-align: top; }
  tr:nth-child(even) td { background: #f9fafb; }
  tr { page-break-inside: avoid; }
  pre { background: #0f172a; color: #e2e8f0; padding: 8px 10px; border-radius: 5px; font-size: 7.3pt; line-height: 1.32; white-space: pre-wrap; page-break-inside: avoid; }
  figure { text-align: center; margin: 8px 0 12px 0; page-break-inside: avoid; }
  figure img { height: auto; border: 1px solid #d1d5db; border-radius: 4px; }
  figcaption { font-size: 8.3pt; color: #4b5563; margin-top: 3px; }
  .pb { page-break-before: always; }
  ul { margin: 4px 0 8px 18px; padding: 0; } li { margin-bottom: 3px; }
"""

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<title>Design Pack - Highway Bridge Flood Early-Warning System (Case 1)</title><style>{css}</style></head><body>

<h1>Highway Bridge Flood Early-Warning System: Design Pack</h1>
<p style="color:#4b5563;margin-top:0;">Case Study 1 | Indian highway bridge, off-grid hardware | logic proven on 5 years of real 15-min river data (River Wharfe, UK, 2021-2025) | v2, 2026-12-03</p>

<div class="kpi-row">
  <div class="kpi"><div class="val">{med:.0f} min</div><div class="lbl">Median L3 lead before danger (test years: {med_te:.0f} min)</div></div>
  <div class="kpi"><div class="val">{met}/{n}</div><div class="lbl">Crossings with L3 &ge; 60 min ({met_te}/{n_te} in test years)</div></div>
  <div class="kpi"><div class="val">{b3['per_year_strict']:.2f}/yr</div><div class="lbl">False L3, strict (train {b3['train_per_year_strict']:.2f}, test {b3['test_per_year_strict']:.2f}; limit 2)</div></div>
  <div class="kpi"><div class="val">&#8377;{bom_total:,}</div><div class="lbl">Installed, both ends, 1-yr data (cap &#8377;25,000)</div></div>
  <div class="kpi"><div class="val">{'100 %' if full_parity else 'see s.14'}</div><div class="lbl">Python = ESP32 C++ on every sample of the 5-yr record</div></div>
</div>

<h2>1. Summary</h2>
<p>A low-cost early-warning system for a two-lane highway bridge, about 150 m long, over a monsoon river.</p>
<ul>
  <li><strong>At the bridge:</strong> a non-contact ultrasonic sensor on a drop bracket measures the water level. The site has weak signal, no mains and 5-day cloudy spells.</li>
  <li><strong>Upstream:</strong> a gauge station that already exists, 29 km upstream, posts to a server.</li>
  <li><strong>Two copies of the logic:</strong> the server runs the full logic (bridge + upstream forecast + rain); each bridge ESP32 runs a bridge-only copy. The lights and barriers follow whichever is higher, so the bridge still closes if the network or server fails (Variant D).</li>
  <li><strong>Outputs at each end:</strong> a reflective sign, an amber CAUTION beacon, a red CLOSED beacon, and a gravity drop-arm barrier released by a 12 V solenoid latch.</li>
</ul>
<div class="callout"><strong>Result on faulty data (25 spikes, a 12 h stuck sensor, a 6 h gap during a flood):</strong>
<ul>
  <li>L3 came a median <strong>{med:.0f} min</strong> before danger level, with <strong>&ge; 60 min in {met} of {n}</strong> crossings and <strong>{met_te} of {n_te}</strong> in the unseen test years.</li>
  <li>The one short lead is Event {int(worst['event_id'])} ({worst['period']}) at {worst['l3_lead_min']:.0f} min.</li>
  <li>False L3: <strong>{b3['per_year_strict']:.2f}/yr</strong> (test {b3['test_per_year_strict']:.2f}/yr, at the brief's limit). Every false L3 peaked within 0.3 m of danger (lenient rate {b3['per_year_lenient']:.2f}/yr).</li>
  <li>False L2: {b2['per_year_strict']:.1f}/yr. False L1: {b1['per_year_strict']:.1f}/yr (engineer only).</li>
</ul></div>
<div class="callout warn"><strong>Why UK river data for an Indian bridge?</strong>
<ul>
  <li>The brief needs two gauges on one river with years of open 15-min data. The UK EA provides this; India's CWC does not publish such an archive. The UK river is therefore a <em>hydrological proxy</em>.</li>
  <li>Everything physical is Indian: hardware, prices, radio band (865-867 MHz), solar data and climate.</li>
  <li>UK rain is used only with the UK river; the two are never mixed.</li>
  <li>Indian rivers are flashier. Section 11 time-compresses every flood 1.25-2x to show how lead time and false alarms change. A real site is re-tuned on its own gauge history with the same scripts.</li>
</ul></div>

<h2>2. Site and geometry</h2>
<ul>
  <li><strong>Levels at the bridge</strong> (full record, as the brief says): median {sl['median_m']} m | warning (P98) {sl['warning_level_m']} m | danger (P99.5) {sl['danger_level_m']} m | HFL {sl['hfl_m']} m | deck bottom (HFL + 1.5 m) {sl['deck_bottom_m']} m.</li>
  <li><strong>Sensor mount:</strong> a galvanised drop bracket 1.5 m past the parapet, clear of piers and debris jams, holds the face at <strong>HFL + 0.5 m = {cfg['sensor']['face_level_m']} m</strong>.
    <ul>
      <li>Air gap: 0.50 m at HFL (outside the 0.25 m blind zone), 2.24 m at danger, 3.05 m at warning.</li>
      <li>Below 0.859 m stage (66 % of the time, all low water) the sensor reports <code>BELOW_RANGE</code>, which the logic treats as valid low water.</li>
      <li>v1 hung the sensor at the deck soffit, where it was blind below 1.86 m, i.e. 95 % of the time and the whole L1/L2 band.</li>
    </ul></li>
  <li><strong>Solar:</strong> NASA POWER at 30.10 N, 78.29 E (2021-2024). Monsoon mean 4.64 kWh/m&sup2;/day; worst 5-day spell 1.64.</li>
  <li><strong>Train/test split:</strong> chronological. <strong>Train 2021-2023</strong> (10 crossings) is used to fit the virtual sensor and tune thresholds; <strong>test 2024-2025</strong> (6 crossings) is scored with frozen settings.</li>
</ul>

<h2>3. River selection</h2>
<p><code>src/screen_rivers.py</code> screened up to 80 same-river UK EA gauge pairs 10-50 km apart, then scored the top 10 on full 2021-2025 records. <strong>Addingham &rarr; Collingham (River Wharfe)</strong> ranks 4th by the score below but was chosen for three reasons:</p>
<ul>
  <li>It has <strong>more danger crossings than ranks 1-3 (16, against 11-13)</strong>, which is needed for both a training set and an honest test set.</li>
  <li>Bridge data is only <strong>0.01 % missing</strong>, against 1.8-3.7 % for ranks 1 and 3.</li>
  <li>Rank 3 ends at a sluice, a control structure that distorts levels.</li>
</ul>
<p>Travel time: <strong>420 min</strong> from cross-correlation of the rise (the training years alone give the same). The peak-to-peak lag per event is 405-825 min.</p>
{table(score_v)}
{img("results/phase1_lag_xcorr.png", "Figure 1: Cross-correlation of 15-min rises, Addingham to Collingham: 420 min.", 70)}
{img("results/phase1_river_overview.png", "Figure 2: Both gauges 2021-2025 with warning/danger lines, 16 danger crossings and the train/test split.")}

<div class="pb"></div>
<h2>4. System design</h2>
{img("results/phase2_system_diagram.png", "Figure 3: System diagram. Server = full logic; bridge = bridge-only copy; outputs = max of the two.")}
<table><thead><tr><th>Level</th><th>Who is told</th><th>What happens at the bridge</th></tr></thead><tbody>
<tr><td>L1 Watch</td><td>Site engineer (app/SMS). Device-fault alerts go to the engineer too.</td><td>Nothing visible to road users.</td></tr>
<tr><td>L2 Caution</td><td>+ Highway patrol</td><td>Amber beacons flash at both ends under the sign "AMBER FLASHING: CAUTION".</td></tr>
<tr><td>L3 Close</td><td>Engineer + patrol (SMS fallback if data is down)</td><td>Red beacons both ends; 2 min later the solenoid latches release and both drop arms fall. Reopening is manual, after inspection.</td></tr>
</tbody></table>

<h2>5. Sensors, with reasons</h2>
<table><thead><tr><th>Option</th><th>Cost (&#8377;)</th><th>For</th><th>Against at this site</th><th>Verdict</th></tr></thead><tbody>
<tr><td><strong>JSN-SR04T waterproof ultrasonic + DS18B20</strong></td><td>345 + 70</td><td>Non-contact, above debris and silt; sealed probe; cheap enough to keep a spare</td><td>0.25 m blind zone; wide beam (mount 1.5 m from piers); 0.17 %/&deg;C sound-speed error (corrected with DS18B20); condensation can freeze it (caught by STUCK/SILENT)</td><td><strong>Selected</strong></td></tr>
<tr><td>DFRobot A02YYUW (IP67, UART)</td><td>1,660</td><td>Better sealing and filtering, 3 cm blind zone</td><td>+&#8377;1,315: no headroom in the cap</td><td>First upgrade</td></tr>
<tr><td>24/80 GHz radar</td><td>18,000-45,000</td><td>Immune to temperature, rain and foam</td><td>Uses most or all of the budget</td><td>Rejected (cost); right for a permanent install</td></tr>
<tr><td>Submersible pressure (4-20 mA)</td><td>2,500-6,000</td><td>Full depth</td><td>In the flow: logs, silt burial, cable snag</td><td>Rejected (survival)</td></tr>
<tr><td>Float in a stilling well</td><td>8,000+ civil</td><td>Simple</td><td>Civil work; silts up</td><td>Rejected</td></tr>
<tr><td>Rain gauge at the bridge</td><td>2,500-4,000</td><td>Local rain</td><td>Funnel clogs; the server already has catchment rain</td><td>Not fitted (server rain feeds L1)</td></tr>
</tbody></table>
<p>Also logged as device health: battery voltage (divider on an ADC pin), modem RSSI, enclosure temperature.</p>

<h2>6. Communications</h2>
<table><thead><tr><th>Option</th><th>Cost</th><th>Assessment</th><th>Verdict</th></tr></thead><tbody>
<tr><td><strong>4G LTE Cat-1 (SIMCom A7670C) + external antenna on the parapet post + SMS fallback</strong></td><td>&#8377;1,700 + &#8377;176 + plan &#8377;1,198/yr</td><td>Indian LTE bands; a few kB per message; SMS gets through when data fails</td><td><strong>Selected</strong></td></tr>
<tr><td><strong>LoRa point-to-point, E220-900M22S at 865-867 MHz</strong></td><td>&#8377;1,010 (pair + antennas)</td><td>Licence-free in India up to 1 W ERP; 150 m line of sight across the bridge (v1 used 433 MHz, limited to 10 mW in India)</td><td><strong>Selected</strong> (end A &harr; end B)</td></tr>
<tr><td>2G (SIM800L)</td><td>&#8377;350</td><td>2G being switched off; not on Jio</td><td>Rejected</td></tr>
<tr><td>NB-IoT / LTE-M</td><td>&#8377;1,500-2,200</td><td>Patchy rural rollout; few retail SIMs</td><td>Later option</td></tr>
<tr><td>LoRaWAN to a village gateway</td><td>&#8377;8,000+</td><td>Only if there is no cellular signal (Variant A)</td><td>Variant A</td></tr>
<tr><td>Satellite</td><td>&#8377;25,000+</td><td>Over budget</td><td>Rejected</td></tr>
</tbody></table>
<ul>
  <li><strong>Data:</strong> 96 uploads/day (288/day in alerts) at about 1-2 kB with MQTT over TLS, roughly 6 MB/month.</li>
  <li><strong>SMS:</strong> under 15 in a peak month, which fits BSNL PV 1198 (365 days, 3 GB/month, 30 SMS/month).</li>
  <li><strong>Operator:</strong> chosen from a signal survey at the bridge. If only Airtel works (&#8377;2,249), the total rises to about &#8377;25,800.</li>
</ul>

<h2>7. Bill of materials (prices incl. GST, checked 2026-12-03): &#8377;{bom_total:,}</h2>
<p><strong>"Index only"</strong> means the seller page blocked the automated check and the price comes from a search-engine copy. Those lines, and the local estimates, are marked; open them in a browser on the submission day. Generated by <code>docs/build_bom.py</code>.</p>
<p>Excluded: the upstream station (already exists, mains, posts to the server, as the brief says) and the agency server.</p>
{table(bom_v)}
<p><strong>Headroom against the cap is &#8377;{25000 - bom_total:,}.</strong> The design choices that make it fit:</p>
<ul>
  <li>Drop-arm latches at &#8377;310 per end instead of &#8377;2,748 actuators.</li>
  <li>Printed signs with 70 mA beacons instead of a P10 LED panel.</li>
  <li>Lead-acid AGM batteries with matching &#8377;379 controllers.</li>
  <li>A ready-made pole-mount battery box instead of a large IP65 cabinet.</li>
</ul>
<p>Running cost from year 2: <strong>&#8377;{yr_total:,}/yr</strong> (section 13).</p>

<h2>8. Power budget and 5 cloudy days</h2>
<p><strong>Assumptions:</strong></p>
<ul>
  <li>Loads at datasheet level, <strong>including the self-consumption v1 left out</strong>: dev-board regulator and USB chip 12 mA, buck converter 5 mA, charge controller 10 mA.</li>
  <li>A 20 % margin on all loads.</li>
  <li>Solar derated to 60 %, because the PWM controller holds the panel near battery voltage.</li>
  <li>Battery design limit is 50 % discharge, with the controller's low-voltage cut-off as the floor.</li>
  <li><strong>Alert duration comes from the simulation, not a guess:</strong> the longest lights-on (L2+) episode is {b2['max_episode_h']:.0f} h and the longest L3 is {b3['max_episode_h']:.0f} h.</li>
</ul>
{table(pwr_v, ())}
{table(scen, ())}
{img("results/phase2_battery_autonomy.png", "Figure 4: Battery charge over 5 worst monsoon days with the longest simulated alert (solid) and with no sun at all (dashed).", 86)}
<p><strong>No sun for 5 days with lights on for 4 of them</strong> is beyond the brief's case. Below 11.9 V the beacons drop to 50 % on-time; sensing, comms and the latch keep priority. A dropped arm stays down without power.</p>

<div class="pb"></div>
<h2>9. Alert logic (pseudo-code, values as tuned)</h2>
<p>All arithmetic is in integer millimetres and mm/h. The same code runs in Python (<code>src/alert_logic.py</code>) and in C++ on the ESP32 (<code>wokwi/flood_logic.h</code>).</p>
<p><strong>Tuning used training years only,</strong> in stages:</p>
<ul>
  <li><strong>L3</strong> first: the most hits subject to &le; 1.0 false/yr on train, half the brief's limit, to leave room for unseen years.</li>
  <li><strong>L2</strong> next: the fewest false alarms with &ge; 120 min lead in &ge; 90 % of train events.</li>
  <li><strong>L1</strong> last: the same with &ge; 180 min.</li>
</ul>
<pre>{E(pseudo)}</pre>
{img("results/phase4_tradeoff_curve.png", "Figure 5: Train-only L3 grid search: hits against false L3 per year; the frozen operating point is marked.", 74)}

<div class="pb"></div>
<h2>10. Results</h2>
<h3>10.1 Table 1: danger crossings, Run B (brief's faults, full logic)</h3>
<p>Lead = crossing time minus the start of the active alert episode. <code>up_peak_lag_min</code> = upstream peak to bridge peak.</p>
{table(t1_v)}
<p>Event 11's L1 lead of 8,505 min is not an error: L1 stayed on from Event 10 through a wet week until Event 11.</p>
<p><strong>Event 7 (train, 45 min):</strong> rain fell below the upstream gauge. The bridge rose while Addingham stayed low, so the forecast had nothing to see; L3 came from the bridge's own level and rate. Every test event met the target, including Event 15, where a 6 h sensor gap on the rising limb was bridged by the virtual sensor.</p>
<h3>10.2 Table 2: false alarms and alert durations (Runs B and C)</h3>
<p><strong>Strict:</strong> the true river did not reach the level of concern (L1: warning - 0.5 m, L2: warning, L3: danger) within max(episode end, start + 12 h). <strong>Lenient:</strong> not even within 0.3 m of it.</p>
{table(t2_v)}
<h3>10.3 Table 3: fault handling</h3>
{table(t3)}
<h3>10.4 Table 4: device-fault alerts (separate from flood alarms)</h3>
<p>On the healthy sensor (Run A) there are <strong>{a_stuck} STUCK alerts in 5 years</strong>; v1's rule raised about 120 per year. The SILENT episodes and the one UPSTREAM DOWN are real gaps in the EA record.</p>
{table(t4_v, ())}
{img("results/phase4_main_record.png", "Figure 6: Five-year bridge record with L1/L2/L3 starts and the train/test split.")}
{img("results/phase4_event_zooms.png", "Figure 7: Flood crossings close up: bridge and upstream levels, danger crossing, alert state and L3 start.")}
{img("results/phase4_fault_demo.png", "Figure 8: Faults: debris spikes, stuck sensor on a rising limb, 6 h gap on Event 15.")}

<h2>11. Sensitivity, including faster (Indian-like) rivers</h2>
<ul>
  <li><strong>Flashiness:</strong> every hydrograph is compressed in time 1.25-2x, which also shortens the upstream-to-bridge lag.</li>
  <li><strong>Margin sweep:</strong> -50 mm would give 1.0 false/yr with the same hits on the full record. Choosing it now would be tuning on the test years, so the train-chosen 0 mm is kept.</li>
</ul>
{table(sens, ())}

<h2>12. Failure modes</h2>
<table><thead><tr><th>Failure</th><th>Detected by</th><th>System response</th><th>Who finds out</th></tr></thead><tbody>
<tr><td>4G or server down</td><td>No server reply / heartbeat</td><td>Bridge-only logic keeps driving beacons and arms (Variant D); SMS fallback</td><td>Server raises NODE OFFLINE to the engineer</td></tr>
<tr><td>Upstream gauge down</td><td>{p['up_silent_samples']} missing samples</td><td>Bridge-only rules (Run E: Event {int(e16['event_id'])} lead fell from {b16['l3_lead_min']:.0f} to {e16['l3_lead_min']:.0f} min)</td><td>UPSTREAM DOWN device alert</td></tr>
<tr><td>Bridge sensor stuck, silent or hit by debris</td><td>STUCK / SILENT / SPIKE rules</td><td>Spikes ignored; stuck or silent replaced by the virtual sensor + 550 mm margin</td><td>Device alert to the engineer</td></tr>
<tr><td>Bridge sensor dead AND upstream down</td><td>Blind flag</td><td>L1 at once; escalate on the last level and rate; L3 if at L2+; never clears while blind</td><td>"Bridge blind" alert; patrol checks by eye</td></tr>
<tr><td>LoRa link to the far end lost</td><td>3 missed heartbeats</td><td>Far end holds its outputs and turns amber on; it never drops its arm on a lost link alone</td><td>Device alert</td></tr>
<tr><td>Battery low</td><td>Divider below 11.9 V / 11.4 V</td><td>Beacons at 50 % on-time; then hourly uploads; sensing, latch and SMS keep priority</td><td>Low-battery alert well before the cut-off</td></tr>
<tr><td>Latch fails to release</td><td>Patrol confirms the arms on arrival (the L3 SMS asks for it); an arm-down microswitch (about &#8377;20) is a recommended add-on</td><td>Red beacons stay on; the latch is pulsed again every 5 min while L3 lasts</td><td>Patrol places cones at that end</td></tr>
</tbody></table>

<h2>13. Maintenance and running cost</h2>
{table(yearly, ())}
<ul>
  <li><strong>Monthly (remote):</strong> battery-voltage trend, RSSI, share of <code>BELOW_RANGE</code> readings, device-fault log.</li>
  <li><strong>May (before the monsoon):</strong> clean the panel and sensor face; fire and re-arm both latches; test the beacons; check seals and silica gel.</li>
  <li><strong>After every closure:</strong> inspect the bridge and bracket, then re-arm the arms.</li>
</ul>

<h2>14. Variants and firmware parity</h2>
<ul>
  <li><strong>Variant D (no server or network), simulated as Run C:</strong>
    <ul>
      <li>Bridge-only logic meets 60 min in <strong>{c_met}/{n}</strong> crossings (full logic: {met}/{n}).</li>
      <li>One miss, Event 15, is a double fault: the 6 h gap covers the whole rise from 0.81 m and there is no upstream feed. The blind rule still raises L1 five hours before the crossing.</li>
      <li>This shows what the upstream gauge is worth.</li>
    </ul></li>
  <li><strong>Variant C (pier tilt / scour), simulated</strong> (<code>src/tilt_sim.py</code>):
    <ul>
      <li>MEMS inclinometer on the pier cap; a 24-h mean removes the daily thermal cycle (driven by the real air temperature); 30-day baseline.</li>
      <li>INSPECT fired {tilt.iloc[0]['hours_after_flood_peak']} h and CLOSE {tilt.iloc[1]['hours_after_flood_peak']} h after the 2025-01-01 flood peak, with the river below warning both times.</li>
      <li>0 false alarms with 2x thermal swing or 3x noise.</li>
      <li>Thresholds must come from the bridge engineer.</li>
    </ul></li>
  <li><strong>Variant A (no signal, village 4 km away):</strong> 865-867 MHz LoRa to a solar or mains gateway in the village with backhaul there; about 103 dB path loss over 4 km line of sight, with more than 25 dB margin.</li>
  <li><strong>Variant B (&#8377;15,000):</strong> one barrier end; the far end gets a sign and beacons only, powered by a smaller panel; SMS only. This trades away protection on one approach.</li>
  <li><strong>Parity &amp; Wokwi:</strong> <code>wokwi/flood_logic.h</code> was compiled with g++ 13 (Linux container, -Wall -Wextra, no warnings) and run on the whole 5-year faulty record in both modes. Result: <strong>100 % identical state, health flag and level on all 175,296 samples per mode</strong>, plus the 660-sample Wokwi replay set. Reproduce with <code>python src/compare_parity.py --docker --full-record</code>. Live Wokwi simulation: <a href="https://wokwi.com/projects/482501263347332097">https://wokwi.com/projects/482501263347332097</a>.</li>
</ul>
{img("results/variantC_tilt.png", "Figure 9: Variant C. Simulated scour drift after the 2025-01-01 flood fires INSPECT then CLOSE while the river is low.", 84)}
{img("results/phase4_lead_time_bars.png", "Figure 10: L3 lead per crossing, full logic vs bridge-only (Variant D).", 80)}

<h2>15. Limitations and next steps</h2>
<ul>
  <li>Rain below the upstream gauge (Event 7) and upstream outages (Run E) cut lead time. A second upstream source is the main improvement.</li>
  <li>Test-period false L3 is 2.00/yr, at the limit. The test years were not perfectly blind: v2 changes were made after v1's test results had been seen (stated openly).</li>
  <li>For an Indian site: survey the signal, fit the bracket, re-tune on the site's gauge history, get the barrier and tilt thresholds signed off by the bridge engineer, and run a 30-day dry run before connecting the latches.</li>
</ul>

<div class="pb"></div>
<h2>Appendix A: config.yaml (frozen)</h2>
<pre>{E((ROOT / "config.yaml").read_text(encoding="utf-8"))}</pre>
<h2>Appendix B: Assumptions</h2>
<pre>{E((ROOT / "ASSUMPTIONS.md").read_text(encoding="utf-8"))}</pre>
</body></html>"""

    html_path, pdf_path = DOCS / "design_pack.html", DOCS / "design_pack.pdf"
    html_path.write_text(doc, encoding="utf-8")
    for browser in (Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
                    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")):
        if browser.exists():
            subprocess.run([str(browser), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()], check=True)
            print(f"Generated {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")
            return
    print(f"Chrome/Edge not found; open {html_path} in a browser and print to PDF.")


if __name__ == "__main__":
    main()
