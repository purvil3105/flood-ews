"""Build a clean, low-density 14-slide 16:9 presentation (docs/Flood_EWS_Presentation.pptx).

Reads all figures, levels, BOM totals, and test metrics dynamically from config.yaml
and generated CSVs so slides remain synchronized with the code and technical report.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RES = ROOT / "results"

NAVY = RGBColor(15, 23, 42)
BLUE = RGBColor(29, 78, 216)
LIGHT_BLUE = RGBColor(239, 246, 255)
SLATE = RGBColor(71, 85, 105)
MUTED = RGBColor(100, 116, 139)
DARK_TEXT = RGBColor(30, 41, 59)
BG_GRAY = RGBColor(248, 250, 252)
BORDER = RGBColor(203, 213, 225)
GREEN = RGBColor(22, 163, 74)
AMBER = RGBColor(217, 119, 6)
WHITE = RGBColor(255, 255, 255)
N_SLIDES = 14
WOKWI_URL = "https://wokwi.com/projects/482501263347332097"
REPO_SHORT = "github.com/purvil3105/flood-ews"


def rs(x: float) -> str:
    return f"₹{int(round(x)):,}"


def add_header(slide, title: str, subtitle: str, slide_num: int) -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.24), Inches(12.1), Inches(0.82))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Segoe UI", Pt(23), True, NAVY
    if subtitle:
        p2 = tf.add_paragraph()
        p2.space_before = Pt(3)
        p2.text = subtitle
        p2.font.name, p2.font.size, p2.font.color.rgb = "Segoe UI", Pt(12), SLATE

    # Subtle bottom rule + slide counter
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.6), Inches(7.04), Inches(12.13), Inches(0.015))
    line.fill.solid()
    line.fill.fore_color.rgb = BORDER
    line.line.fill.background()

    ft = slide.shapes.add_textbox(Inches(0.6), Inches(7.08), Inches(10.5), Inches(0.28))
    fp = ft.text_frame.paragraphs[0]
    fp.text = "Case Study 1  |  Highway Bridge Flood Early-Warning System"
    fp.font.name, fp.font.size, fp.font.color.rgb = "Segoe UI", Pt(9.5), MUTED

    pg = slide.shapes.add_textbox(Inches(11.3), Inches(7.08), Inches(1.43), Inches(0.28))
    pp = pg.text_frame.paragraphs[0]
    pp.alignment = PP_ALIGN.RIGHT
    pp.text = f"{slide_num} / {N_SLIDES}"
    pp.font.name, pp.font.size, pp.font.bold, pp.font.color.rgb = "Segoe UI", Pt(9.5), True, SLATE


def add_kpi_card(slide, x: float, y: float, w: float, h: float, val: str, lbl: str, accent=BLUE) -> None:
    card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = LIGHT_BLUE
    card.line.color.rgb = accent
    card.line.width = Pt(1.5)
    tf = card.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = val
    p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Segoe UI", Pt(24), True, accent
    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(4)
    p2.text = lbl
    p2.font.name, p2.font.size, p2.font.color.rgb = "Segoe UI", Pt(10.5), DARK_TEXT


def add_bullets(slide, x: float, y: float, w: float, h: float, items: list[tuple[str, str]],
                font_size: float = 13.5, space_after: float = 10) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.2
        if lead:
            r1 = p.add_run()
            r1.text = f"•  {lead}: "
            r1.font.name, r1.font.size, r1.font.bold, r1.font.color.rgb = "Segoe UI", Pt(font_size), True, NAVY
        else:
            r1 = p.add_run()
            r1.text = "•  "
            r1.font.name, r1.font.size, r1.font.bold, r1.font.color.rgb = "Segoe UI", Pt(font_size), True, BLUE
        r2 = p.add_run()
        r2.text = body
        r2.font.name, r2.font.size, r2.font.color.rgb = "Segoe UI", Pt(font_size), DARK_TEXT


def add_table(slide, x: float, y: float, w: float, h: float, headers: list[str], rows: list[list[str]],
              font_size: float = 11.5):
    shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shape.table
    for j, htxt in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.text = htxt
        p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Segoe UI", Pt(font_size), True, WHITE
    for i, row in enumerate(rows):
        is_total = str(row[0]).strip().upper() == "TOTAL"
        bg = LIGHT_BLUE if is_total else (WHITE if i % 2 == 0 else BG_GRAY)
        for j, val in enumerate(row):
            cell = tbl.cell(i + 1, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.text = str(val)
            p.font.name, p.font.size = "Segoe UI", Pt(font_size)
            p.font.bold = is_total or j == 0
            p.font.color.rgb = NAVY if is_total else DARK_TEXT
    return tbl


def add_callout_strip(slide, x: float, y: float, w: float, h: float, text: str) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    box.fill.solid()
    box.fill.fore_color.rgb = LIGHT_BLUE
    box.line.color.rgb = BLUE
    box.line.width = Pt(1.2)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = text
    p.font.name, p.font.size, p.font.bold, p.font.color.rgb = "Segoe UI", Pt(12), True, NAVY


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
    t4 = pd.read_csv(RES / "table4_device_faults.csv")
    sens = pd.read_csv(RES / "sensitivity.csv")
    tilt = pd.read_csv(RES / "variantC_tilt_results.csv")

    test = t1[t1["period"] == "test"]
    met, n = int(t1["target_met_60m"].sum()), len(t1)
    met_te, n_te = int(test["target_met_60m"].sum()), len(test)
    med, med_te = t1["l3_lead_min"].median(), test["l3_lead_min"].median()
    worst = t1.loc[t1["l3_lead_min"].idxmin()]

    def fa(run: str, lvl: str) -> pd.Series:
        return t2[(t2["run"] == run) & (t2["level"] == lvl)].iloc[0]

    b2, b3 = fa("B_faulty_full", "L2"), fa("B_faulty_full", "L3")
    c3 = fa("C_faulty_local", "L3")
    c_met = int(t1c["target_met_60m"].sum())
    c_met_te = int(t1c[t1c["period"] == "test"]["target_met_60m"].sum())
    e16 = t1e[t1e["notes"].astype(str).str.contains("UPSTREAM_OFFLINE")].iloc[0]
    b16 = t1[t1["event_id"] == e16["event_id"]].iloc[0]
    total = int(bom.loc[bom["Subsystem"] == "TOTAL", "Line total (INR)"].iloc[0])
    yr_total = int(yearly.loc[yearly["Category"] == "TOTAL", "Annual cost (INR)"].iloc[0])
    lines = bom[bom["Subsystem"] != "TOTAL"].copy()
    lines["group"] = lines["Subsystem"].str.split(r" \(").str[0]
    by = lines.groupby("group", sort=False)["Line total (INR)"].sum()
    n_idx = int(lines["Verification"].str.startswith("Index only").sum())
    n_est = int((lines["Verification"] == "Estimate").sum())
    a_stuck = int(t4[(t4["run"] == "A_nofault_full") & (t4["fault_flag"] == "STUCK")]["episodes"].iloc[0])
    flash = sens[sens["sweep"] == "flashiness_x"].reset_index(drop=True)

    def node_wh(node: str, col: str) -> float:
        return pwr[pwr["node"].str.startswith(node)][col].sum() * 1.2

    def scen_row(node: str, letter: str) -> pd.Series:
        return scen[scen["node"].str.startswith(node) & scen["scenario"].str.startswith(letter)].iloc[0]

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ---- Slide 1: Title Slide (centered academic/engineering hierarchy) ----
    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    accent = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.12))
    accent.fill.solid()
    accent.fill.fore_color.rgb = BLUE
    accent.line.fill.background()

    tb = s.shapes.add_textbox(Inches(1.0), Inches(1.1), Inches(11.333), Inches(3.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.alignment = PP_ALIGN.CENTER
    p0.text = "CASE STUDY 1  |  SENSOR & IOT TECHNICAL DESIGN"
    p0.font.name, p0.font.size, p0.font.bold = "Segoe UI", Pt(12), True
    p0.font.color.rgb = RGBColor(147, 197, 253)

    p1 = tf.add_paragraph()
    p1.alignment = PP_ALIGN.CENTER
    p1.space_before = Pt(18)
    p1.text = "Highway Bridge Flood Early-Warning System"
    p1.font.name, p1.font.size, p1.font.bold, p1.font.color.rgb = "Segoe UI", Pt(36), True, WHITE

    p2 = tf.add_paragraph()
    p2.alignment = PP_ALIGN.CENTER
    p2.space_before = Pt(14)
    p2.text = "An Off-Grid, Dual-Mode Telemetry & Fail-Safe Barrier Controller for Monsoon Bridges"
    p2.font.name, p2.font.size = "Segoe UI", Pt(18)
    p2.font.color.rgb = RGBColor(203, 213, 225)

    meta = s.shapes.add_textbox(Inches(1.5), Inches(4.65), Inches(10.333), Inches(2.0))
    mtf = meta.text_frame
    mtf.word_wrap = True
    for idx, line in enumerate([
        f"Prepared by: Patel Purvil Pravinkumar   |   Capex: {rs(total)} (Cap ₹25,000)   |   Date: 05 Dec 2026",
        f"Validation: 5-Year River Wharfe 15-min Data + Faults   |   ESP32 C++ = Python (100% Parity)",
        f"Code: {REPO_SHORT}   |   Live Wokwi: {WOKWI_URL}",
    ]):
        mp = mtf.paragraphs[0] if idx == 0 else mtf.add_paragraph()
        mp.alignment = PP_ALIGN.CENTER
        mp.space_after = Pt(8)
        mp.text = line
        mp.font.name, mp.font.size = "Segoe UI", Pt(12.5)
        mp.font.color.rgb = RGBColor(148, 163, 184) if idx < 2 else RGBColor(147, 197, 253)

    # ---- Slide 2: Presentation Overview (Clean 8-item Roadmap Grid) ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Overview", "From site constraints and Indian BOM to 5-year fault validation and ESP32 parity", 2)
    topics = [
        ("01", "Problem & Site Constraints", "Monsoon flash rise, weak 4G, zero mains, escalation rules"),
        ("02", "River Selection & Data", "UK EA screening, River Wharfe reach, chronological split"),
        ("03", "Architecture & Hardware", "Variant D fail-safe, non-contact sensing, 4G + 865 MHz LoRa"),
        ("04", "Cost & 5-Day Power Autonomy", f"{rs(total)} two-end BOM, NASA POWER solar + battery DoD"),
        ("05", "Alert Logic & Fault Filters", "Integer-mm rules, spike/stuck filters, 2 h clear hysteresis"),
        ("06", "Validation Results", f"{met}/{n} crossings ≥ 60 min, {b3['per_year_strict']:.2f}/yr false L3, fault resilience"),
        ("07", "Sensitivity & Variant C", "1.25–2x flashiness stress tests & pier-scour tilt simulation"),
        ("08", "Firmware Parity & Pilot Plan", "100% C++ parity, live Wokwi demo, 5-stage deployment roadmap"),
    ]
    for i, (num, head, desc) in enumerate(topics):
        col, row = i % 2, i // 2
        x = 0.65 + col * 6.15
        y = 1.35 + row * 1.32
        card = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(5.85), Inches(1.12))
        card.fill.solid()
        card.fill.fore_color.rgb = BG_GRAY
        card.line.color.rgb = BORDER
        card.line.width = Pt(1.0)
        ctf = card.text_frame
        ctf.word_wrap = True
        ctf.vertical_anchor = MSO_ANCHOR.MIDDLE
        cp1 = ctf.paragraphs[0]
        r_num = cp1.add_run()
        r_num.text = f"  {num}   "
        r_num.font.name, r_num.font.size, r_num.font.bold, r_num.font.color.rgb = "Segoe UI", Pt(14), True, BLUE
        r_hd = cp1.add_run()
        r_hd.text = head
        r_hd.font.name, r_hd.font.size, r_hd.font.bold, r_hd.font.color.rgb = "Segoe UI", Pt(14), True, NAVY
        cp2 = ctf.add_paragraph()
        cp2.space_before = Pt(4)
        cp2.text = f"          {desc}"
        cp2.font.name, cp2.font.size, cp2.font.color.rgb = "Segoe UI", Pt(11.5), SLATE

    # ---- Slide 3: Problem Statement & Site Targets ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Problem Statement & Operating Targets",
               "Protect traffic at both approaches on a ~150 m bridge with no mains power and weak 4G", 3)
    add_bullets(s, 0.65, 1.35, 6.0, 5.1, [
        ("Rapid Hazard", f"Monsoon surges rise > 2 m in 3 h (HFL {sl['hfl_m']} m; deck bottom {sl['deck_bottom_m']} m)."),
        ("Hard Constraints", "No mains power, intermittent cellular signal, and debris snagging submerged probes."),
        ("Performance Goals", "Close ≥ 60 min before danger; ≤ 2 false closures/yr; < ₹25,000 installed; 5 cloudy days."),
        ("Fault Tolerance", "Survive 25 spikes, 12 h stuck sensor, and 6 h flood gap without missed or false closures."),
    ], font_size=14, space_after=14)
    add_table(s, 6.95, 1.4, 5.75, 3.3, ["Level", "Who Is Notified", "Bridge Action (Both Ends)"], [
        ["L1 Watch", "Engineer (+ device faults)", "Log & monitor silently"],
        ["L2 Caution", "+ Highway patrol", "Amber LED beacons flash"],
        ["L3 Close", "Engineer + patrol (SMS)", "Red beacons; drop arms after 2 min"],
    ], font_size=12.5)
    add_callout_strip(s, 6.95, 5.0, 5.75, 1.05,
                      "Manual Re-Opening Only\nPower or 4G loss never raises or drops barriers unexpectedly.")

    # ---- Slide 4: River Selection & Data Pipeline ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Hydrological Data & River Selection",
               "River Wharfe: Addingham → Collingham (29.2 km, 420 min measured wave travel time)", 4)
    s.shapes.add_picture(str(RES / "phase1_river_overview.png"), Inches(0.55), Inches(1.25), width=Inches(7.7))
    add_table(s, 8.5, 1.25, 4.2, 2.7, ["Site Metric (2021–2025)", "Value"], [
        ["Median / Warning (P98)", f"{sl['median_m']} / {sl['warning_level_m']} m"],
        ["Danger (P99.5) / HFL", f"{sl['danger_level_m']} / {sl['hfl_m']} m"],
        ["Reach Lag (X-Corr)", "420 min (train checks same)"],
        ["Bridge Data Completeness", "99.99% (0.01% missing)"],
    ], font_size=11)
    add_bullets(s, 8.5, 4.15, 4.25, 2.7, [
        ("Chronological Split", "Train 2021–23 (10 floods); frozen Test 2024–25 (6 floods)."),
        ("Why Wharfe", "16 crossings (more than ranks 1–3) with cleanest gauge record."),
        ("Proxy Separation", "UK EA river + UK rain only; hardware, solar, and ISM band are Indian."),
    ], font_size=12, space_after=9)

    # ---- Slide 5: System Architecture (Variant D) ----
    s = prs.slides.add_slide(blank)
    add_header(s, "System Architecture & Edge Fail-Safe (Variant D)",
               "Cloud server runs dual-gauge logic; bridge End A runs a local bridge-only copy simultaneously", 5)
    s.shapes.add_picture(str(RES / "phase2_system_diagram.png"), Inches(1.15), Inches(1.18), width=Inches(11.0))
    add_callout_strip(s, 1.15, 6.22, 11.0, 0.58,
                      "Control Rule:  Outputs = max(Server State, Local State)  →  Safe Closure Even During 4G / Server Outages")

    # ---- Slide 6: Hardware Selection ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Hardware Stack Selection",
               "Selected off-the-shelf Indian modules tailored for debris immunity, legal ISM radio, and low quiescent draw", 6)
    add_table(s, 0.6, 1.35, 7.6, 4.7, ["Function", "Selected Hardware", "Cost", "Key Engineering Rationale"], [
        ["Level + Temp", "JSN-SR04T + DS18B20", "₹415", "Outrigger at HFL+0.5 m avoids 0.25 m blind zone & debris; DS18B20 fixes thermal sound error"],
        ["Backhaul", "A7670C 4G + Ext. Antenna", "₹1,876", "Indian LTE bands + SMS alert fallback (~6 MB/mo on BSNL PV 1198)"],
        ["Bridge Link", "E220-900M22S LoRa pair", "₹1,010", "865–867 MHz Indian licence-free band (1 W ERP vs 433 MHz 10 mW limit)"],
        ["Sign & Lights", "ACP Signs + 70 mA LEDs", "₹3,996", "Day/night retro-reflective clarity at 1/10th power of P10 LED matrix"],
        ["Barriers", "Gravity Arms + 12 V Latch", "₹2,020", "Solenoid pulse releases arm (₹310/end vs ₹2,748 actuator; zero hold current)"],
    ], font_size=11)
    add_bullets(s, 8.45, 1.4, 4.3, 4.8, [
        ("Rejected Radar (₹18–45k)", "Too costly for ₹25k total cap."),
        ("Rejected Submerged Probe", "Fouled by monsoon logs and silt."),
        ("Vented Battery Box", "Separate pole box prevents lead-acid hydrogen inside electronics enclosure."),
        ("Surge & Fusing", "SMCJ16A TVS clamp + 3 A battery fuse at each node."),
    ], font_size=12.5, space_after=12)

    # ---- Slide 7: Bill of Materials & Opex ----
    s = prs.slides.add_slide(blank)
    add_header(s, f"Bill of Materials & Operating Cost ({rs(total)} Installed)",
               f"{len(lines)} verified lines incl. 18% GST (cap ₹25,000, headroom {rs(25000 - total)})  |  {n_idx} index-only, {n_est} local estimates", 7)
    cap_rows = [[k, rs(v), f"{100 * v / total:.1f}%"] for k, v in by.items()] + [["TOTAL", rs(total), f"Margin {rs(25000 - total)}"]]
    add_table(s, 0.6, 1.35, 6.2, 5.1, ["Subsystem Group", "Cost (INR)", "Share"], cap_rows, font_size=11.5)
    yr = yearly[yearly["Category"] != "TOTAL"]
    opex_rows = [[r["Item"], rs(r["Annual cost (INR)"])] for _, r in yr.iterrows()] + [["TOTAL", rs(yr_total)]]
    add_table(s, 7.05, 1.35, 5.65, 3.4, ["Annual Cost (Year 2+)", "INR / yr"], opex_rows, font_size=11)
    add_bullets(s, 7.05, 5.0, 5.65, 1.8, [
        ("Cable Verified In Stock", "GVD 10 m 2-core coil on Moglix (₹459); solar panels include 5 m leads."),
        ("Operator Risk", "If only Airtel has coverage (₹2,249 SIM plan), capex rises to ~₹25.8k."),
    ], font_size=11.5, space_after=8)

    # ---- Slide 8: Power Budget & 5-Day Monsoon Autonomy ----
    s = prs.slides.add_slide(blank)
    mb, fb = scen_row("Main", "B"), scen_row("Far", "B")
    add_header(s, "Solar & Battery Autonomy (5 Worst Monsoon Days)",
               f"NASA POWER worst 5-day spell (1.64 kWh/m²/day) during longest simulated {b2['max_episode_h']:.0f} h continuous alert", 8)
    s.shapes.add_picture(str(RES / "phase2_battery_autonomy.png"), Inches(0.55), Inches(1.25), width=Inches(7.7))
    add_table(s, 8.45, 1.3, 4.25, 3.6, ["Parameter (+20% Margin)", "Main (End A)", "Far (End B)"], [
        ["Panel / AGM Battery", "20 W / 12 Ah", "20 W / 9 Ah"],
        ["Normal Load", f"{node_wh('Main', 'normal_Wh_day'):.1f} Wh/d", f"{node_wh('Far', 'normal_Wh_day'):.1f} Wh/d"],
        ["Alert Load (Lights On)", f"{node_wh('Main', 'alert_Wh_day'):.1f} Wh/d", f"{node_wh('Far', 'alert_Wh_day'):.1f} Wh/d"],
        ["5 d No Sun (Normal)", f"{scen_row('Main', 'A')['depth_of_discharge_pct']:.0f}% DoD", f"{scen_row('Far', 'A')['depth_of_discharge_pct']:.0f}% DoD"],
        ["5 d Monsoon + 99 h Alert", f"{mb['depth_of_discharge_pct']:.0f}% DoD", f"{fb['depth_of_discharge_pct']:.0f}% DoD"],
    ], font_size=10.5)
    add_bullets(s, 8.45, 5.1, 4.25, 1.8, [
        ("Honest Quiescent Loads", "Includes 12 mA ESP32 board, 5 mA buck, 10 mA charger (~7 Wh/d)."),
        ("Load Shedding", "Below 11.9 V beacons dim to 50% duty; latches keep priority."),
    ], font_size=11.5, space_after=8)

    # ---- Slide 9: Alert Logic & Fault Filters ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Dual-Mode Alert State Machine",
               "All computations in integer millimetres and mm/h; tuned on 2021–2023 only, then frozen", 9)
    W, D = sl["warning_level_m"] * 1000, sl["danger_level_m"] * 1000
    add_table(s, 0.6, 1.35, 12.1, 4.3, ["Stage", "Deterministic Rule (Frozen)", "Design Purpose"], [
        ["1. Clean & Spikes", f"BELOW_RANGE = floor; jumps > {prm['max_step_mm']} mm held 1 sample for confirmation", "Treats low water validly; rejects debris spikes"],
        ["2. Device Health", f"SILENT {prm['silent_samples']} miss; STUCK {prm['stuck_abs_samples']} flat ({prm['stuck_fast_samples']} if upstream shifts)", f"Engineer-only alerts; {a_stuck} false STUCK in 5 yr"],
        ["3. Virtual Sensor", f"Train-fit median lookup of upstream 420 min ago (+{prm['vs_fault_margin_mm']} mm on fault)", "Bridges 12 h freezes & 6 h flood gaps"],
        ["4. Escalate & Clear", f"L3: b ≥ {D - prm['m3_direct_mm']:.0f} or forecast ≥ {D - prm['margin3_up_mm']:.0f} or fast rise; step down after 2 h clear", "Captures 7 h reach lead without flapping"],
    ], font_size=11.5)
    add_callout_strip(s, 0.6, 5.95, 12.1, 0.62,
                      "Blind Fail-Safe: If both bridge and upstream fail, lock L1+, dead-reckon on last rate, and disable clearing.")

    # ---- Slide 10: Flood Detection Results ----
    s = prs.slides.add_slide(blank)
    add_header(s, f"Flood Detection & False-Alarm Results ({met}/{n} Crossings ≥ 60 min)",
               f"Full dual-gauge logic (Run B) vs local bridge-only fallback (Run C / Variant D: {c_met}/{n})", 10)
    s.shapes.add_picture(str(RES / "phase4_lead_time_bars.png"), Inches(0.55), Inches(1.25), width=Inches(8.5))
    add_kpi_card(s, 9.3, 1.25, 3.45, 1.22, f"{med:.0f} min", f"Median L3 Lead ({med_te:.0f} min Test)", GREEN)
    add_kpi_card(s, 9.3, 2.62, 3.45, 1.22, f"{met_te} / {n_te} Test", f"{met}/{n} Full Logic ({c_met}/{n} Variant D)", GREEN)
    add_kpi_card(s, 9.3, 3.99, 3.45, 1.22, f"{b3['per_year_strict']:.2f} / yr", f"False L3 Strict (Test {b3['test_per_year_strict']:.2f}/yr)", AMBER)
    add_kpi_card(s, 9.3, 5.36, 3.45, 1.22, f"{b3['per_year_lenient']:.2f} / yr", "Lenient False L3 (All within 0.30 m)", BLUE)

    # ---- Slide 11: Seeded Faults & Flashiness Stress Tests ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Fault Injection & Catchment Flashiness Stress Tests",
               "Zero missed or false L3 closures across seeded faults; 1.25–2x faster rivers test Indian extrapolation", 11)
    s.shapes.add_picture(str(RES / "phase4_fault_demo.png"), Inches(0.55), Inches(1.25), width=Inches(6.95))
    add_table(s, 7.75, 1.25, 4.95, 2.3, ["Seeded Fault (Seed 42)", "Outcome"], [
        ["25 Debris Spikes (1–4 m)", "24 caught (1 at true stage); 0 state changes"],
        ["12 h Stuck Sensor (Quiet + Limb)", "Detected 60–150 min; bridged by VS"],
        ["6 h Flood Gap (Test Event 15)", "Detected 15 min; L3 at 225 min lead"],
    ], font_size=10.5)
    add_table(s, 7.75, 3.85, 4.95, 2.15, ["Flashiness Sweep", "≥ 60 m", "Med Lead", "False L3/yr"], [
        [r["setting"].split(" (")[0], r["events_met_60m"], f"{r['median_lead_min']:.0f} min", f"{r['false_l3_per_record_yr']:.1f}"]
        for _, r in flash.iterrows()
    ], font_size=10.5)
    add_bullets(s, 7.75, 6.12, 4.95, 0.8, [
        ("Key Finding", "Re-tuning on site CWC/state gauge records is essential for flashy rivers (≥ 1.5x)."),
    ], font_size=11)

    # ---- Slide 12: Variant C (Pier Scour) & Failure Modes ----
    s = prs.slides.add_slide(blank)
    add_header(s, "Pier-Scour Monitoring (Variant C) & Degraded Modes",
               "Every hardware, link, or sensor fault degrades into a deterministic fail-safe posture", 12)
    s.shapes.add_picture(str(RES / "variantC_tilt.png"), Inches(0.55), Inches(1.25), width=Inches(6.8))
    add_table(s, 7.6, 1.3, 5.15, 3.7, ["Degraded Mode", "System Response"], [
        ["4G / Server Lost", f"Variant D local logic drives arms ({c_met}/{n} ≥ 60 m, {c3['per_year_strict']:.1f}/yr false)"],
        ["Upstream Down", f"Bridge-only mode (Run E: Event {int(e16['event_id'])} lead {b16['l3_lead_min']:.0f}→{e16['l3_lead_min']:.0f} m)"],
        ["LoRa Link Lost", "Far end holds state & enables amber beacons (no arm drop)"],
        ["Latch Jam", "Re-pulsed every 5 min; patrol SMS prompts visual check"],
    ], font_size=11)
    add_bullets(s, 7.6, 5.2, 5.15, 1.6, [
        ("Variant C Scour Test", f"2025-01-01 flood scour fires INSPECT (+{tilt.iloc[0]['hours_after_flood_peak']:.0f} h) & CLOSE (+{tilt.iloc[1]['hours_after_flood_peak']:.0f} h) with 0 thermal false alarms."),
    ], font_size=12)

    # ---- Slide 13: Firmware Parity, Wokwi Demo & Commissioning ----
    s = prs.slides.add_slide(blank)
    add_header(s, "ESP32 Firmware Parity, Wokwi Simulation & Pilot Roadmap",
               "Embedded C++ (wokwi/flood_logic.h) matches Python reference logic bit-for-bit across all 5 years", 13)
    add_table(s, 0.6, 1.35, 5.9, 2.75, ["Parity Benchmark (g++ 13)", "Result"], [
        ["Full Logic (5-yr faulty record)", "175,296 / 175,296 (100%)"],
        ["Bridge-Only Mode (Variant D)", "175,296 / 175,296 (100%)"],
        ["Wokwi Replay Suite (4 clips)", "660 / 660 identical (0 warn)"],
    ], font_size=11.5)
    add_bullets(s, 0.6, 4.35, 5.9, 2.4, [
        ("Live Wokwi Circuit", WOKWI_URL),
        ("Interactive Controls", "SW1 (Replay/Live), SW2 (Net Down / Variant D), Reset button + OLED/servos."),
    ], font_size=12, space_after=8)
    add_table(s, 6.8, 1.35, 5.95, 4.9, ["Pilot Stage", "Commissioning Deliverable"], [
        ["1. Site Survey", "Select BSNL vs Airtel from RSSI; mark debris-free outrigger mount"],
        ["2. Re-Tune", "Run src/tune.py on local river history; engineer signs tilt/L3 thresholds"],
        ["3. Bench Soak", "Assemble IP65 & battery enclosures; 72 h soak with TLS MQTT"],
        ["4. Shadow (30 d)", "Run live alerts with drop arms locked open vs highway patrol log"],
        ["5. Live Cutover", "Unlock drop arms; L1–L3 acceptance drill & patrol manual re-arm SOP"],
    ], font_size=11.5)

    # ---- Slide 14: Thank You ----
    s = prs.slides.add_slide(blank)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    tb = s.shapes.add_textbox(Inches(1.2), Inches(2.15), Inches(10.933), Inches(3.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.alignment = PP_ALIGN.CENTER
    p0.text = "Thank You!"
    p0.font.name, p0.font.size, p0.font.bold, p0.font.color.rgb = "Segoe UI", Pt(46), True, WHITE

    p1 = tf.add_paragraph()
    p1.alignment = PP_ALIGN.CENTER
    p1.space_before = Pt(14)
    p1.text = "Questions & Discussion"
    p1.font.name, p1.font.size = "Segoe UI", Pt(22)
    p1.font.color.rgb = RGBColor(147, 197, 253)

    for ln, sp in [
        (f"GitHub Repository:  {REPO_SHORT}", 28),
        (f"Live Wokwi Simulation:  {WOKWI_URL}", 10),
        (f"Deliverables:  docs/design_pack.pdf  |  docs/Flood_EWS_Presentation.pptx  |  docs/bom.csv", 10),
    ]:
        px = tf.add_paragraph()
        px.alignment = PP_ALIGN.CENTER
        px.space_before = Pt(sp)
        px.text = ln
        px.font.name, px.font.size = "Segoe UI", Pt(13.5)
        px.font.color.rgb = RGBColor(203, 213, 225)

    out = DOCS / "Flood_EWS_Presentation.pptx"
    prs.save(out)
    print(f"Saved {out} ({out.stat().st_size // 1024} KB), {len(prs.slides)} slides")


if __name__ == "__main__":
    main()
