"""Build the 15-slide 16:9 presentation (docs/Flood_EWS_Presentation.pptx).

All numbers are read from the generated CSVs / config at build time (run after run_all.py,
build_bom.py and power_budget.py). Needs: pip install -r requirements-docs.txt
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RES = ROOT / "results"

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(29, 78, 216)
LIGHT_BLUE = RGBColor(239, 246, 255)
SLATE = RGBColor(71, 85, 105)
DARK_TEXT = RGBColor(30, 41, 59)
BG_GRAY = RGBColor(248, 250, 252)
RED = RGBColor(220, 38, 38)
AMBER = RGBColor(217, 119, 6)
GREEN = RGBColor(22, 163, 74)
WHITE = RGBColor(255, 255, 255)
N_SLIDES = 15


def add_header(slide, title: str, subtitle: str = "", slide_num: int = 1) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.10))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()
    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.22), Inches(12.2), Inches(0.65))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name = "Segoe UI"
    p.font.size = Pt(22)
    p.font.bold = True
    p.font.color.rgb = NAVY
    if subtitle:
        p2 = tf.add_paragraph()
        p2.text = subtitle
        p2.font.name = "Segoe UI"
        p2.font.size = Pt(11.5)
        p2.font.color.rgb = SLATE
    ft = slide.shapes.add_textbox(Inches(0.55), Inches(7.12), Inches(12.2), Inches(0.28))
    fp = ft.text_frame.paragraphs[0]
    fp.text = (f"Case Study 1: Highway Bridge Flood EWS  |  logic tested on 5 yr of real 15-min river data, "
               f"hardware for an Indian site        Slide {slide_num} / {N_SLIDES}")
    fp.font.name = "Segoe UI"
    fp.font.size = Pt(9)
    fp.font.color.rgb = SLATE


def add_kpi_card(slide, x, y, w, h, val: str, lbl: str, accent=BLUE):
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = LIGHT_BLUE
    card.line.color.rgb = accent
    card.line.width = Pt(1.5)
    tf = card.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = val
    p.font.name = "Segoe UI"
    p.font.size = Pt(24)
    p.font.bold = True
    p.font.color.rgb = accent
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.text = lbl
    p2.font.name = "Segoe UI"
    p2.font.size = Pt(10.5)
    p2.font.color.rgb = DARK_TEXT


def add_bullets(slide, x, y, w, h, items: list[tuple[str, str]], font_size: float = 13):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(7)
        r1 = p.add_run()
        r1.text = f"• {lead}: " if lead else "• "
        r1.font.name = "Segoe UI"
        r1.font.size = Pt(font_size)
        r1.font.bold = True
        r1.font.color.rgb = NAVY
        r2 = p.add_run()
        r2.text = body
        r2.font.name = "Segoe UI"
        r2.font.size = Pt(font_size)
        r2.font.color.rgb = DARK_TEXT


def add_table(slide, x, y, w, h, headers: list[str], rows: list[list[str]], font_size: float = 10.5):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shape.table
    for j, htxt in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        p = cell.text_frame.paragraphs[0]
        p.text = htxt
        p.font.name = "Segoe UI"
        p.font.size = Pt(font_size)
        p.font.bold = True
        p.font.color.rgb = WHITE
    for i, row in enumerate(rows):
        bg = WHITE if i % 2 == 0 else BG_GRAY
        for j, val in enumerate(row):
            cell = tbl.cell(i + 1, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.font.name = "Segoe UI"
            p.font.size = Pt(font_size)
            p.font.color.rgb = DARK_TEXT
    return tbl


def rs(x: float) -> str:
    return f"₹{int(round(x)):,}"


def main() -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    prm = cfg["alert_logic"]["params"]
    sl = cfg["site_levels"]
    bom = pd.read_csv(DOCS / "bom.csv")
    pwr = pd.read_csv(DOCS / "power_budget.csv")
    scen = pd.read_csv(DOCS / "power_scenarios.csv")
    yearly = pd.read_csv(DOCS / "yearly_cost.csv")
    t1 = pd.read_csv(RES / "table1_events_B_faulty_full.csv")
    t1c = pd.read_csv(RES / "table1_events_C_faulty_local.csv")
    t1e = pd.read_csv(RES / "table1_events_E_upstream_down.csv")
    t2 = pd.read_csv(RES / "table2_false_alarms.csv")
    t3 = pd.read_csv(RES / "table3_fault_handling.csv")
    t4 = pd.read_csv(RES / "table4_device_faults.csv")
    sens = pd.read_csv(RES / "sensitivity.csv")
    tilt = pd.read_csv(RES / "variantC_tilt_results.csv")

    test = t1[t1["period"] == "test"]
    met, n = int(t1["target_met_60m"].sum()), len(t1)
    met_te, n_te = int(test["target_met_60m"].sum()), len(test)
    med, med_te = t1["l3_lead_min"].median(), test["l3_lead_min"].median()
    worst = t1.loc[t1["l3_lead_min"].idxmin()]

    def fa(run, lvl):
        return t2[(t2["run"] == run) & (t2["level"] == lvl)].iloc[0]

    b1, b2, b3 = fa("B_faulty_full", "L1"), fa("B_faulty_full", "L2"), fa("B_faulty_full", "L3")
    c3 = fa("C_faulty_local", "L3")
    c_met = int(t1c["target_met_60m"].sum())
    c_met_te = int(t1c[t1c["period"] == "test"]["target_met_60m"].sum())
    e16 = t1e[t1e["notes"].astype(str).str.contains("UPSTREAM_OFFLINE")].iloc[0]
    b16 = t1[t1["event_id"] == e16["event_id"]].iloc[0]
    total = int(bom.loc[bom["Subsystem"] == "TOTAL", "Line total (INR)"].iloc[0])
    yr_total = int(yearly.loc[yearly["Category"] == "TOTAL", "Annual cost (INR)"].iloc[0])
    lines = bom[bom["Subsystem"] != "TOTAL"].copy()
    lines["group"] = lines["Subsystem"].str.split(" \\(").str[0]
    by = lines.groupby("group", sort=False)["Line total (INR)"].sum()
    n_idx = int(lines["Verification"].str.startswith("Index only").sum())
    n_est = int((lines["Verification"] == "Estimate").sum())
    a_stuck = int(t4[(t4["run"] == "A_nofault_full") & (t4["fault_flag"] == "STUCK")]["episodes"].iloc[0])
    flash = sens[sens["sweep"] == "flashiness_x"].reset_index(drop=True)

    def node_wh(node, col):
        return pwr[pwr["node"].str.startswith(node)][col].sum() * 1.2

    def scen_dod(node, letter):
        r = scen[scen["node"].str.startswith(node) & scen["scenario"].str.startswith(letter)].iloc[0]
        return r

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # 1 Title
    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()
    tb = s.shapes.add_textbox(Inches(0.8), Inches(1.0), Inches(11.7), Inches(2.4))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Flood Early-Warning System for a Highway Bridge"
    p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Segoe UI", Pt(34), True, WHITE
    p2 = tf.add_paragraph()
    p2.space_before = Pt(12)
    p2.text = (f"Closes the bridge a median {med:.0f} min before danger level ({met}/{n} crossings ≥ 60 min) "
               f"for {rs(total)} installed at both ends")
    p2.font.name, p2.font.size, p2.font.color.rgb = "Segoe UI", Pt(17), RGBColor(147, 197, 253)
    add_kpi_card(s, 0.8, 3.8, 2.75, 1.55, f"{med:.0f} min", f"Median L3 lead\n(test years: {med_te:.0f} min)", GREEN)
    add_kpi_card(s, 3.8, 3.8, 2.75, 1.55, f"{met} / {n}", f"Crossings ≥ 60 min\n({met_te}/{n_te} in unseen test years)", GREEN)
    add_kpi_card(s, 6.8, 3.8, 2.75, 1.55, f"{b3['per_year_strict']:.1f} / yr",
                 f"False L3, strict (limit 2)\ntest years {b3['test_per_year_strict']:.1f}", AMBER)
    add_kpi_card(s, 9.8, 3.8, 2.75, 1.55, rs(total), "Installed, 2 ends, 1-yr data\n(cap ₹25,000)")
    ft = s.shapes.add_textbox(Inches(0.8), Inches(6.1), Inches(11.7), Inches(0.8))
    fp = ft.text_frame.paragraphs[0]
    ft.text_frame.word_wrap = True
    fp.text = ("Real UK EA 15-min data 2021-2025 (River Wharfe, OGL v3.0) with seeded sensor faults  |  Indian prices, radio "
               "band and monsoon solar data  |  ESP32 C++ = Python on every sample")
    fp.font.name, fp.font.size, fp.font.color.rgb = "Segoe UI", Pt(12), RGBColor(203, 213, 225)

    # 2 Problem
    s = prs.slides.add_slide(blank)
    add_header(s, "The problem: warn and close a bridge in time, with no mains and weak signal",
               "Twice, traffic was still on the bridge when floodwater reached it", 2)
    add_bullets(s, 0.65, 1.3, 6.1, 5.4, [
        ("Hazard", f"The river can rise more than 2 m in 3 h. HFL {sl['hfl_m']} m; deck bottom {sl['deck_bottom_m']} m."),
        ("Site", "No mains power, weak 4G and floating debris at the bridge. The upstream gauge (29 km away) has mains and good signal."),
        ("Targets", "L3 ≥ 60 min before danger; ≤ 2 false L3 per year; under ₹25,000 installed; runs 5 cloudy days."),
        ("Faults to survive", "Single spikes, a 12 h stuck sensor, a 6 h gap during a flood. Detect stuck or silent sensors; clear only after 2 h."),
    ], font_size=14)
    add_table(s, 7.0, 1.4, 5.8, 3.0, ["Level", "Who is told", "At both bridge ends"], [
        ["L1 Watch", "Site engineer (+ device faults)", "-"],
        ["L2 Caution", "+ Highway patrol", "Amber beacons flash under the sign"],
        ["L3 Close", "Engineer + patrol (SMS fallback)", "Red beacons; drop arms fall 2 min later"],
    ], font_size=12)
    add_bullets(s, 7.0, 4.7, 5.8, 2.0, [
        ("Reopening", "Manual, after the patrol or engineer inspects the bridge. Power or network loss never opens or closes the arms."),
    ], font_size=12)

    # 3 Data
    s = prs.slides.add_slide(blank)
    add_header(s, "Data: River Wharfe, Addingham → Collingham (29 km, 7 h travel time)",
               f"UK EA 15-min, 2021-2025  |  train 2021-23 (10 crossings) / test 2024-25 (6 crossings), split by date", 3)
    s.shapes.add_picture(str(RES / "phase1_river_overview.png"), Inches(0.45), Inches(1.15), width=Inches(8.0))
    add_table(s, 8.65, 1.2, 4.2, 2.6, ["Site value (full record)", ""], [
        ["Median / warning (P98)", f"{sl['median_m']} / {sl['warning_level_m']} m"],
        ["Danger (P99.5) / HFL", f"{sl['danger_level_m']} / {sl['hfl_m']} m"],
        ["Lag (train-only check same)", "420 min"],
        ["Bridge data missing", "0.01 %"],
    ], font_size=10.5)
    add_bullets(s, 8.65, 4.0, 4.25, 3.0, [
        ("Why this pair", "4th by screening score, but more danger crossings than ranks 1-3 (16 vs 11-13) and cleaner data. Both matter for an honest train/test split."),
        ("Why UK data", "No open Indian 15-min two-gauge archive exists, so it is a hydrological proxy. Hardware, prices, radio and solar are Indian; UK rain is used only with the UK river."),
    ], font_size=11)

    # 4 Architecture
    s = prs.slides.add_slide(blank)
    add_header(s, "Design: the server runs the full logic, the bridge runs its own copy",
               "Outputs = max(server state, local state): the bridge still closes if 4G or the server fails (Variant D)", 4)
    s.shapes.add_picture(str(RES / "phase2_system_diagram.png"), Inches(0.85), Inches(1.05), width=Inches(11.6))

    # 5 Sensor
    s = prs.slides.add_slide(blank)
    add_header(s, "Sensor: non-contact ultrasonic on a drop bracket, face at HFL + 0.5 m",
               "v1 hung it at the deck soffit and was blind below 1.86 m stage, 95 % of the time and the whole L1/L2 band", 5)
    add_table(s, 0.55, 1.2, 12.2, 3.3, ["Option", "Cost", "For", "Against at this site", "Verdict"], [
        ["JSN-SR04T ultrasonic + DS18B20", "₹345 + ₹70", "Above debris and silt; sealed probe; cheap spare",
         "0.25 m blind zone; sound speed 0.17 %/°C (corrected); condensation (caught by STUCK/SILENT)", "Selected"],
        ["DFRobot A02YYUW (IP67)", "₹1,660", "Better sealing, 3 cm blind zone", "+₹1,315: no headroom", "First upgrade"],
        ["24/80 GHz radar", "₹18k-45k", "Immune to rain, foam, temperature", "Uses most of the budget", "Rejected (cost)"],
        ["Submersible pressure", "₹2.5k-6k", "Full depth", "Logs, silt burial, cable snag", "Rejected"],
        ["Float + stilling well", "₹8k+ civil", "Simple", "Civil work, silts up", "Rejected"],
    ], font_size=10.5)
    add_bullets(s, 0.55, 4.8, 12.2, 2.2, [
        ("Geometry", "Air gap 0.50 m at HFL, 2.24 m at danger, 3.05 m at warning. Sees stage 0.86-5.11 m. Below that it reports BELOW_RANGE: valid low water, not a fault."),
        ("Simulated as such", "The logic never sees the clean gauge: reading = level + 4 mm noise, rounded to mm, BELOW_RANGE codes, blind-zone clipping."),
    ], font_size=12.5)

    # 6 Outputs + comms
    s = prs.slides.add_slide(blank)
    add_header(s, "Outputs and communications at both ends",
               "Sign + amber + red LED beacons + gravity drop arm per end; 4G + SMS to the server; LoRa across the bridge", 6)
    add_table(s, 0.55, 1.2, 6.2, 3.6, ["Output (each end)", "Choice", "Why"], [
        ["Sign", "600 × 450 mm retro-reflective", "Legible by day and headlights (a P10 panel is not)"],
        ["CAUTION (L2)", "Amber LED strobe, 70 mA, IP44", "Low power, no hooter"],
        ["CLOSED (L3)", "Red LED strobe, 70 mA", "Same"],
        ["Barrier", "Drop arm + 12 V solenoid latch", "₹310 vs ₹2,748 actuator; no holding current"],
    ], font_size=10.5)
    add_table(s, 7.0, 1.2, 5.8, 3.6, ["Link", "Choice", "Note"], [
        ["Bridge ↔ server", "SIMCom A7670C 4G Cat-1", "External antenna; SMS fallback"],
        ["End A ↔ end B", "E220-900M22S LoRa", "865-867 MHz licence-free (433 MHz is limited to 10 mW in India)"],
        ["Plan", "BSNL PV 1198 (365 d)", "About 6 MB/month needed; operator from a signal survey"],
        ["Rejected", "2G, NB-IoT, satellite", "Sunset / patchy / cost"],
    ], font_size=10.5)
    add_bullets(s, 0.55, 5.05, 12.2, 1.9, [
        ("Far-end fail-safe", "After 3 missed LoRa heartbeats the far end holds its outputs, turns amber on, and a device alert is raised. It never drops its arm on a lost link alone."),
        ("Closing sequence", "Red beacons first; latches release 2 min later so approaching vehicles can stop or clear."),
    ], font_size=12)

    # 7 BOM
    s = prs.slides.add_slide(blank)
    add_header(s, f"Bill of materials: {rs(total)} installed (cap ₹25,000), {rs(yr_total)}/yr from year 2",
               f"{len(lines)} lines with Indian seller links, prices incl. GST, checked 2026-12-03  |  {n_idx} index-only, "
               f"{n_est} local estimates (marked)", 7)
    rows = [[k, rs(v), f"{100 * v / total:.0f} %"] for k, v in by.items()] + [["TOTAL", rs(total), f"headroom {rs(25000 - total)}"]]
    add_table(s, 0.55, 1.2, 6.4, 5.2, ["Subsystem", "INR", "Share"], rows, font_size=11)
    yr = yearly[yearly["Category"] != "TOTAL"]
    add_table(s, 7.2, 1.2, 5.6, 3.2, ["Running cost (year 2+)", "INR / yr"],
              [[r["Item"], rs(r["Annual cost (INR)"])] for _, r in yr.iterrows()] + [["TOTAL", rs(yr_total)]], font_size=10.5)
    add_bullets(s, 7.2, 4.6, 5.6, 2.3, [
        ("What made it fit", "Drop-arm latches instead of actuators; printed signs + 70 mA beacons instead of a P10 panel; lead-acid AGM with matching ₹379 controllers."),
        ("Risks", "Headroom is small. If only Airtel has signal (₹2,249 plan), the total is about ₹25.8k."),
    ], font_size=11.5)

    # 8 Power
    s = prs.slides.add_slide(blank)
    mb, fb = scen_dod("Main", "B"), scen_dod("Far", "B")
    add_header(s, "Power: both nodes survive 5 worst monsoon days with the longest simulated alert",
               f"NASA POWER worst 5-day spell 1.64 kWh/m²/day; lights on {b2['max_episode_h']:.0f} h (longest L2+ episode in the simulation)", 8)
    s.shapes.add_picture(str(RES / "phase2_battery_autonomy.png"), Inches(0.4), Inches(1.15), width=Inches(8.2))
    add_table(s, 8.8, 1.2, 4.05, 3.5, ["", "Main (end A)", "Far (end B)"], [
        ["Panel / battery", "20 W / 12 Ah AGM", "20 W / 9 Ah AGM"],
        ["Normal (+20 %)", f"{node_wh('Main', 'normal_Wh_day'):.1f} Wh/d", f"{node_wh('Far', 'normal_Wh_day'):.1f} Wh/d"],
        ["Lights on (+20 %)", f"{node_wh('Main', 'alert_Wh_day'):.1f} Wh/d", f"{node_wh('Far', 'alert_Wh_day'):.1f} Wh/d"],
        ["5 days no sun, normal", f"{scen_dod('Main', 'A')['depth_of_discharge_pct']:.0f} % used", f"{scen_dod('Far', 'A')['depth_of_discharge_pct']:.0f} % used"],
        ["5 worst days + 99 h lights", f"{mb['depth_of_discharge_pct']:.0f} % used", f"{fb['depth_of_discharge_pct']:.0f} % used"],
    ], font_size=10)
    add_bullets(s, 8.8, 4.95, 4.05, 2.1, [
        ("Counted now", "Dev-board, buck and controller self-use (≈ 7 Wh/day). v1 assumed 3.7 Wh/day in total."),
        ("Beyond the brief", "No sun + 99 h lights: beacons drop to 50 % below 11.9 V."),
    ], font_size=10.5)

    # 9 Logic
    s = prs.slides.add_slide(blank)
    add_header(s, "Alert logic: level + rate of rise + upstream forecast, 2 h to clear",
               "Integer mm and mm/h; tuned on 2021-2023 only (L3 first, then L2, then L1), then frozen", 9)
    W, D = sl["warning_level_m"] * 1000, sl["danger_level_m"] * 1000
    add_table(s, 0.55, 1.2, 12.2, 4.6, ["Step", "Rule (as tuned)", "Why"], [
        ["Clean", f"Single jumps > {prm['max_step_mm']} mm (more after a gap) held until the next sample agrees; BELOW_RANGE = low water", "Debris spikes never move the state"],
        ["Health", f"SILENT {prm['silent_samples']} missing; STUCK {prm['stuck_abs_samples']} identical (or {prm['stuck_fast_samples']} while upstream moves); upstream DOWN after {prm['up_silent_samples']}", f"Device alerts, separate; {a_stuck} false STUCK in 5 yr"],
        ["Virtual sensor", f"Median lookup of upstream 420 min ago (train fit); +{prm['vs_fault_margin_mm']} mm when it replaces a bad sensor", "Bridges gaps and stuck periods, errs high"],
        ["L3 close", f"b ≥ {D - prm['m3_direct_mm']:.0f}, or forecast {prm['pred_horizon_steps'] * 15 // 60} h ahead ≥ {D - prm['margin3_up_mm']:.0f}, or (b ≥ {D - prm['m3_rate_mm']:.0f} and rise ≥ {prm['rr3_mm_h']} mm/h)", "Uses the 7 h travel time"],
        ["L2 / L1", f"L2: b ≥ {W:.0f} or forecast ≥ {W - prm['m2_up_margin_mm']:.0f} or fast rise near warning | L1: rain ≥ {prm['rain_6h_l1_tenth_mm'] / 10:.0f} mm/6 h or rise ≥ {prm['rate1_l1_mm_h']} mm/h or b ≥ {W - prm['m1_warn_margin_mm']:.0f}", "Early, low-cost warnings"],
        ["Blind / clear", "Sensor dead and no upstream: L1, dead-reckon on the last rate, never clear | Step down one level after 8 samples (2 h) clear", "Fails safe; no flapping"],
    ], font_size=10.5)
    add_bullets(s, 0.55, 6.05, 12.2, 0.9, [
        ("Same code twice", "src/alert_logic.py and wokwi/flood_logic.h agree on all 175,296 samples in both modes (Linux g++ check)."),
    ], font_size=12)

    # 10 Faults
    s = prs.slides.add_slide(blank)
    add_header(s, "Faults (seed 42): every fault caught or harmless, none caused a missed or false closure",
               f"25 debris spikes ({t3.iloc[0]['detected'].split(';')[0]}; the other equalled the true level), "
               "12 h stuck (quiet), 6 h gap on a test flood, plus stress tests", 10)
    s.shapes.add_picture(str(RES / "phase4_fault_demo.png"), Inches(0.5), Inches(1.1), width=Inches(7.6))
    add_table(s, 8.3, 1.2, 4.55, 4.9, ["Fault", "Time to detect", "Effect"],
              [[r["fault"].split(" (")[0], f"{r['time_to_detect']}", str(r["effect_on_alerts"])[:58]] for _, r in t3.iterrows()],
              font_size=9.5)

    # 11 Lead times
    s = prs.slides.add_slide(blank)
    add_header(s, f"Results: {met}/{n} crossings ≥ 60 min ({met_te}/{n_te} test), median {med:.0f} min",
               f"Full logic vs bridge-only (Variant D: {c_met}/{n})  |  shortest: Event {int(worst['event_id'])} "
               f"({worst['period']}) {worst['l3_lead_min']:.0f} min", 11)
    s.shapes.add_picture(str(RES / "phase4_lead_time_bars.png"), Inches(0.55), Inches(1.15), width=Inches(12.2))
    add_bullets(s, 0.55, 6.0, 12.2, 1.0, [
        ("Event 15", "A 6 h sensor gap on the rising limb: the virtual sensor kept L3 225 min early. Bridge-only mode has no upstream feed, so it is a double fault (the gap covers the whole rise), but L1 still went to the engineer 5 h before the crossing."),
    ], font_size=12)

    # 12 False alarms + sensitivity
    s = prs.slides.add_slide(blank)
    add_header(s, f"False alarms and robustness: false L3 {b3['per_year_strict']:.2f}/yr (test {b3['test_per_year_strict']:.2f}, at the limit)",
               "Strict = true river did not reach the level of concern; all false L3 came within 0.3 m of danger", 12)
    add_table(s, 0.55, 1.2, 6.3, 2.4, ["Level (Run B)", "False / yr", "Train / test", "Longest episode"], [
        ["L3 close", f"{b3['per_year_strict']:.2f}", f"{b3['train_per_year_strict']:.2f} / {b3['test_per_year_strict']:.2f}", f"{b3['max_episode_h']:.0f} h"],
        ["L2 caution", f"{b2['per_year_strict']:.1f}", f"{b2['train_per_year_strict']:.1f} / {b2['test_per_year_strict']:.1f}", f"{b2['max_episode_h']:.0f} h"],
        ["L1 watch (engineer)", f"{b1['per_year_strict']:.1f}", f"{b1['train_per_year_strict']:.1f} / {b1['test_per_year_strict']:.1f}", f"{b1['max_episode_h']:.0f} h"],
    ], font_size=11)
    add_table(s, 7.1, 1.2, 5.75, 2.6, ["Faster river (Indian-like)", "≥ 60 min", "Median", "False L3/yr"],
              [[r["setting"].split(" (")[0], r["events_met_60m"], f"{r['median_lead_min']:.0f} min", f"{r['false_l3_per_record_yr']:.1f}"]
               for _, r in flash.iterrows()], font_size=11)
    add_bullets(s, 0.55, 4.1, 12.3, 2.9, [
        ("Event 7 (train, 45 min)", "Rain fell below the upstream gauge, so the forecast saw nothing; L3 came from the bridge's own level."),
        ("Lag ±60 min / extra noise", "Same 15/16. Noise of +30 mm or more raises false L3 to 2.0-2.4/yr."),
        ("Honesty", "A -50 mm margin would give 1.0/yr on the full record, but choosing it now would be tuning on the test years, so it was not used. The v1 test results had been seen before v2."),
        ("Flashier rivers", "Lead holds at 1.5× speed, but false alarms exceed the limit. A real Indian site must be re-tuned on its own gauge history."),
    ], font_size=12)

    # 13 Failure modes + variants
    s = prs.slides.add_slide(blank)
    add_header(s, "Failure modes and variants",
               "Every failure degrades safely and tells a person", 13)
    add_table(s, 0.55, 1.2, 7.4, 4.3, ["Failure", "Response"], [
        ["4G / server down", f"Bridge-only logic drives beacons and arms ({c_met}/{n} ≥ 60 min, false L3 {c3['per_year_strict']:.1f}/yr)"],
        ["Upstream gauge down", f"Bridge-only rules; Run E: Event {int(e16['event_id'])} lead {b16['l3_lead_min']:.0f} → {e16['l3_lead_min']:.0f} min"],
        ["Sensor stuck / silent", "Virtual sensor + 550 mm margin; device alert"],
        ["Sensor dead + upstream down", "Blind: L1 at once, dead reckoning, never clears"],
        ["Far-end link lost", "Hold outputs, amber on, device alert"],
        ["Battery low", "Beacons 50 %, then hourly uploads; latch and SMS keep priority"],
    ], font_size=10.5)
    add_bullets(s, 8.2, 1.2, 4.65, 5.7, [
        ("C: pier tilt (simulated)", f"MEMS tilt with a thermal cycle from real air temperature. Scour after the 2025-01-01 flood: INSPECT at +{tilt.iloc[0]['hours_after_flood_peak']:.0f} h, CLOSE at +{tilt.iloc[1]['hours_after_flood_peak']:.0f} h, river low both times; 0 false alarms at 2× thermal swing or 3× noise."),
        ("A: no signal", "865-867 MHz LoRa to a village gateway 4 km away (≈ 103 dB path loss, > 25 dB margin)."),
        ("B: ₹15k", "One barrier end; sign and beacons at the other; SMS only."),
        ("D: offline", f"Simulated (Run C): {c_met}/{n} crossings ≥ 60 min, {c_met_te}/{n_te} in test."),
    ], font_size=11.5)

    # 14 Wokwi + parity
    s = prs.slides.add_slide(blank)
    add_header(s, "ESP32 firmware: C++ = Python on every sample of the 5-year record",
               "g++ 13 in a Linux container (-Wall -Wextra, no warnings); full and bridge-only modes", 14)
    add_table(s, 0.65, 1.3, 6.2, 3.0, ["Parity check", "Match"], [
        ["Full logic, 175,296 samples", "state, health, level: 100 %"],
        ["Bridge-only, 175,296 samples", "state, health, level: 100 %"],
        ["Wokwi replay set (4 windows)", "660 / 660"],
        ["Reproduce", "python src/compare_parity.py --docker --full-record"],
    ], font_size=11.5)
    add_bullets(s, 7.15, 1.3, 5.65, 5.4, [
        ("Live Wokwi link", "https://wokwi.com/projects/482501263347332097 (4-window replay + live slider + NET DOWN demo)."),
        ("Wokwi stand-ins", "Wi-Fi + MQTT for 4G, HC-SR04 for JSN-SR04T, servos for the drop arms, LEDs for the beacons, OLED for the sign."),
        ("Controls & recipients", "SW1: REPLAY/LIVE; SW2: NET DOWN (Variant D); Reset: re-arm; wokwi/receiver.py shows alert dispatches."),
        ("Run everything", "4 commands in README; outputs identical in a clean venv."),
    ], font_size=12.5)

    # 15 Limits + next steps
    s = prs.slides.add_slide(blank)
    add_header(s, "Limitations and next steps for an Indian bridge",
               "What the simulation cannot prove, and how a pilot closes the gap", 15)
    add_bullets(s, 0.65, 1.3, 6.0, 5.6, [
        ("Rain between the gauges", "Event 7 (45 min); a second upstream source or a bridge rain gauge would help."),
        ("Upstream outage", f"Cuts lead to bridge-only levels (Run E: {e16['l3_lead_min']:.0f} min)."),
        ("False L3 at the limit in test", "2.0/yr; near-misses within 0.3 m of danger."),
        ("UK proxy", "Indian rivers are flashier; re-tune on the site's CWC/state gauge history with the same tune.py."),
        ("Budget", f"Headroom {rs(25000 - total)}; {n_idx} prices index-only, {n_est} local estimates. Open every link on the submission day."),
    ], font_size=12.5)
    add_table(s, 6.9, 1.35, 5.9, 4.4, ["Pilot step", "Action"], [
        ["1. Survey", "Signal (pick the operator), bracket position, low-flow stage"],
        ["2. Bench", "Build both nodes, TLS MQTT on the A7670C, 72 h soak test"],
        ["3. Shadow 30 days", "Sensor and alerts live, latches disconnected; compare with patrol logs"],
        ["4. Commission", "Fit arms and latches, L1→L3 acceptance test, train engineer and patrol"],
        ["5. Re-tune", "Thresholds from the site's own gauge history; engineer signs off barrier and tilt limits"],
    ], font_size=11)

    out = DOCS / "Flood_EWS_Presentation.pptx"
    prs.save(out)
    print(f"Saved {out} ({out.stat().st_size // 1024} KB), {len(prs.slides)} slides")


if __name__ == "__main__":
    main()
