"""Build 15-slide 16:9 Flood EWS presentation (docs/Flood_EWS_Presentation.pptx)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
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


def add_header(slide, title: str, subtitle: str = "", slide_num: int = 1) -> None:
    # Top accent bar
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.10))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(Inches(0.55), Inches(0.22), Inches(11.6), Inches(0.65))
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

    # Footer
    ft = slide.shapes.add_textbox(Inches(0.55), Inches(7.12), Inches(12.2), Inches(0.28))
    fp = ft.text_frame.paragraphs[0]
    fp.text = f"Case Study 1: Highway Bridge Flood EWS  |  River Wharfe Validation + Off-Grid Indian Hardware        Slide {slide_num} / 15"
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


def add_bullets(slide, x, y, w, h, items: list[tuple[str, str]], font_size: int = 13):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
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


def add_table(slide, x, y, w, h, headers: list[str], rows: list[list[str]], font_size: int = 10.5):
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


def main() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Title & One-Line Result
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    tb = s1.shapes.add_textbox(Inches(0.8), Inches(1.1), Inches(11.7), Inches(2.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "Flood Early-Warning System for a Highway Bridge"
    p.font.name = "Segoe UI"
    p.font.size = Pt(34)
    p.font.bold = True
    p.font.color.rgb = WHITE

    p2 = tf.add_paragraph()
    p2.space_before = Pt(12)
    p2.text = "Under ₹25,000 (₹24,925)  |  Level 3 Fires Median 172 min (210 min Test) Before Danger  |  1.00 False L3 / Year"
    p2.font.name = "Segoe UI"
    p2.font.size = Pt(17)
    p2.font.color.rgb = RGBColor(147, 197, 253)

    add_kpi_card(s1, 0.8, 3.8, 2.75, 1.5, "₹24,925", "Complete Installed BOM\n(incl. 10% buffer & 1-yr SIM)")
    add_kpi_card(s1, 3.8, 3.8, 2.75, 1.5, "172 min", "Median L3 Lead Time\n(210 min on Unseen Test)", GREEN)
    add_kpi_card(s1, 6.8, 3.8, 2.75, 1.5, "15 / 16", "Events ≥ 60 min Target\n(6/6 Unseen Test, 0 Misses)", GREEN)
    add_kpi_card(s1, 9.8, 3.8, 2.75, 1.5, "100.0%", "Python ↔ ESP32 C++ Parity\n(660/660 Replay Samples)", AMBER)

    ft1 = s1.shapes.add_textbox(Inches(0.8), Inches(6.2), Inches(11.7), Inches(0.6))
    fp1 = ft1.text_frame.paragraphs[0]
    fp1.text = "Case Study 1  |  5-Year Validation on River Wharfe (UK EA OGL v3.0 + Open-Meteo)  |  Off-Grid Solar + Variant D Local Fallback"
    fp1.font.name = "Segoe UI"
    fp1.font.size = Pt(12)
    fp1.font.color.rgb = RGBColor(203, 213, 225)

    # Slide 2: The Problem
    s2 = prs.slides.add_slide(blank)
    add_header(s2, "The Problem: Protecting a 6-Span Bridge with Zero Mains & Weak Signal",
               "Twice in the past, traffic remained on the bridge when floodwater reached the deck", 2)
    add_bullets(s2, 0.65, 1.25, 6.0, 5.4, [
        ("Flash-Flood Hazard", "Two-lane, 6-span highway crossing where heavy rain can raise river stage >2–3 m in a few hours (HFL = 4.859 m, Deck = 6.359 m)."),
        ("Site Constraints", "No mains power at the bridge, weak 4G cellular signal, and floating debris that damages anything submerged in the flow."),
        ("Upstream Opportunity", "An upstream station (29.2 km up, 7-h travel lag) has mains power and reliable 4G signal."),
        ("Hard Engineering Targets", "L3 closure ≥ 60 min early; ≤ 2 false L3/yr; total BOM < ₹25,000; 5 cloudy monsoon days autonomy; handle spikes, 12-h stuck & 6-h flood gap."),
    ], font_size=14)
    add_table(s2, 6.95, 1.35, 5.8, 3.8,
              ["Alert Level", "Recipients", "Bridge Physical Action"],
              [
                  ["L1 — Watch", "Site Engineer (App/SMS)", "Check readings & upstream trend"],
                  ["L2 — Warning", "Highway Patrol + Engineer", "P10 Signboard displays 'CAUTION'"],
                  ["L3 — Close", "Patrol + Engineer + Public", "Red strobes + 103 dB hooter + BOTH barriers CLOSED"],
              ], font_size=12)

    # Slide 3: Data and River Choice
    s3 = prs.slides.add_slide(blank)
    add_header(s3, "River Choice: Wharfe (Addingham → Collingham), 7-h Lag & R² = 0.93",
               "Screened 80 UK EA same-river pairs (2021–2025, 15-min); split 2021–2023 Train (10 events) / 2024–2025 Test (6 events)", 3)
    s3.shapes.add_picture(str(RES / "phase1_river_overview.png"), Inches(0.45), Inches(1.15), width=Inches(8.15))
    s3.shapes.add_picture(str(RES / "phase1_lag_xcorr.png"), Inches(8.75), Inches(1.15), width=Inches(4.2))
    add_table(s3, 8.75, 3.65, 4.2, 2.8,
              ["Site Metric (Full 5-yr)", "Locked Value"],
              [
                  ["Reach / Travel Lag", "29.21 km / 420 min (7.0 h)"],
                  ["Data Completeness", "99.995% Br / 99.89% Up"],
                  ["Median / Warning (98%)", "0.658 m / 2.311 m"],
                  ["Danger (99.5%) / HFL", "3.115 m / 4.859 m"],
                  ["Deck Bottom (HFL+1.5m)", "6.359 m"],
              ], font_size=10.5)

    # Slide 4: System Architecture
    s4 = prs.slides.add_slide(blank)
    add_header(s4, "Hybrid Edge + Cloud Architecture with Autonomous Variant D Fallback",
               "Cloud runs full upstream prediction; bridge ESP32 enforces final_state = max(local_state, remote_state)", 4)
    s4.shapes.add_picture(str(RES / "phase2_system_diagram.png"), Inches(0.85), Inches(1.05), width=Inches(11.6))

    # Slide 5: Sensor Selection
    s5 = prs.slides.add_slide(blank)
    add_header(s5, "Sensor Selection: Under-Deck Ultrasonic Survives Debris Under Budget",
               "Mounted mid-span under deck (6.359 m): 1.50 m clearance above HFL (> 0.25 m blind zone), away from pier turbulence", 5)
    add_table(s5, 0.55, 1.15, 12.2, 3.3,
              ["Sensor Option", "Cost (INR)", "Debris / Silt Survival", "Limitations & Mitigation", "Verdict"],
              [
                  ["JSN-SR04T Waterproof Ultrasonic + DS18B20", "₹345 + ₹73", "Non-contact under deck; immune to logs & silt", "0.25 m blind zone, 4.5 m max range, temp/foam noise -> DS18B20 comp. + 7-ping median", "SELECTED"],
                  ["24/80 GHz Non-Contact Radar", "₹18k–₹45k+", "Non-contact; immune to rain, foam & temp", "Single unit consumes 75–180% of entire ₹25k budget", "Rejected (budget)"],
                  ["Submersible Pressure (4–20 mA)", "₹2.5k–₹6k", "In water -> high risk of log impact & silt burial", "Requires protective stilling pipe & heavy maintenance", "Rejected (debris)"],
                  ["Float / Shaft Encoder", "₹8k+ civil", "Needs stilling well on pier; silts up", "Civil works exceed budget", "Rejected (civil/silt)"],
              ], font_size=11)
    add_bullets(s5, 0.55, 4.75, 12.2, 2.0, [
        ("Out-of-Range Low Logic", "At Collingham, stages < 1.86 m correspond to air gap > 4.50 m. No-echo readings below range are classified as LOW_WATER_BELOW_RANGE (safe low flow), never as a SILENT sensor fault."),
        ("Weak-Signal Comms", "SIMCom A7670C 4G LTE Cat-1 (India B1/B3/B5/B8/B40) + external SMA mast antenna + SMS fallback for L2/L3; 11.93 MB/year total data."),
    ], font_size=12.5)

    # Slide 6: BOM & Cost
    s6 = prs.slides.add_slide(blank)
    add_header(s6, "Complete BOM Total ₹24,925 (Incl. 10% Contingency) & ₹5,156/yr Opex",
               "All 27 items verified from Indian sellers (Robocraze, QuartzComponents, Probots, Hubtronics, Robu, Loom Solar, Sensorise) on 2026-12-03", 6)
    add_table(s6, 0.55, 1.15, 7.6, 5.5,
              ["Subsystem", "Key Verified Components", "Cost (INR)"],
              [
                  ["Sensing", "JSN-SR04T + DS18B20 + 25V voltage divider", "₹437"],
                  ["Controllers (2×)", "ESP32-WROOM-32 (Main) + ESP32 30-pin (Far-End)", "₹904"],
                  ["Comms + 1-Yr SIM", "A7670C 4G + SMA ant. + 2× SX1278 LoRa + 1-yr M2M SIM", "₹3,279"],
                  ["Barriers & Signals", "2× 12V 100mm 1500N actuators + 2× relays + 2× red strobes + P10 LED sign", "₹7,636"],
                  ["Solar + Battery (2×)", "20W+10Ah Li-ion (Main) + 10W+5Ah Li-ion (Far) + 2× 10A ctrl + bucks/fuses", "₹7,901"],
                  ["Enclosures & Install", "2× IP65 boxes + 8× PG9 glands + wiring + brackets/arms + field labour", "₹2,502"],
                  ["Subtotal + 10% Buffer", "₹22,659 + ₹2,266 contingency = TOTAL INSTALLED", "₹24,925"],
              ], font_size=11)
    add_table(s6, 8.4, 1.15, 4.35, 4.0,
              ["Annual Opex Item", "INR / yr"],
              [
                  ["M2M 4G SIM + SMS Renewal", "₹1,050"],
                  ["Battery Replacement (2.5 yr)", "₹1,633"],
                  ["Ultrasonic Probe (2 yr)", "₹173"],
                  ["Pre-Monsoon Service (May)", "₹800"],
                  ["Post-Flood Checks (3×)", "₹1,200"],
                  ["Spares (fuses/glands)", "₹300"],
                  ["TOTAL ANNUAL OPEX", "₹5,156/yr"],
              ], font_size=11)
    add_bullets(s6, 8.4, 5.3, 4.35, 1.5, [
        ("Barrier Realism", "Uses light PVC/Al swing arms on 12V 1500N linear actuators (industrial boom gates cost >₹50k/lane)."),
    ], font_size=11)

    # Slide 7: Power Budget
    s7 = prs.slides.add_slide(blank)
    add_header(s7, "5-Cloudy-Day Monsoon Power Budget Closes with >52% Min SoC",
               "Sized from NASA POWER worst 5-day rolling monsoon spell (1.64 kWh/m²/day @ 30.1°N, 78.3°E) + 24-h L3 storm closure", 7)
    s7.shapes.add_picture(str(RES / "phase2_battery_autonomy.png"), Inches(0.45), Inches(1.15), width=Inches(8.1))
    add_table(s7, 8.75, 1.25, 4.1, 4.5,
              ["Power Parameter", "Main Node", "Far-End"],
              [
                  ["Solar Panel", "20 W (12 V)", "10 W (12 V)"],
                  ["Battery (80% DoD)", "12V 10Ah (120 Wh)", "12V 5Ah (60 Wh)"],
                  ["Normal Load (+25%)", "3.71 Wh/day", "2.92 Wh/day"],
                  ["24-h L3 Storm Load", "76.28 Wh/day", "31.13 Wh/day"],
                  ["Worst 5-d PV Harvest", "21.32 Wh/day", "10.66 Wh/day"],
                  ["Min SoC (1.64 PSH + Storm)", "52.6%", "63.3%"],
                  ["Min SoC (Zero Sun Stress)", "24.1%", "—"],
              ], font_size=10.5)

    # Slide 8: Alert Logic
    s8 = prs.slides.add_slide(blank)
    add_header(s8, "Alert Logic: Rate-of-Rise + Upstream Prediction + 2-Hour Hysteresis",
               "Pure integer-millimetre state machine tuned strictly on 2021–2023 Train Split and frozen before testing", 8)
    add_table(s8, 0.55, 1.2, 12.2, 4.2,
              ["Pipeline Stage", "Exact Mechanism (Integer mm & mm/h)", "Why It Matters"],
              [
                  ["1. Clean & Health Gate", "Reject <0 or >6359 mm; 2-sample confirmation rejects jumps >600 mm/15m; SILENT after 30 min; STUCK after 3 h (active flow) or 8 h (quiet)", "Eliminates debris spikes without delaying real floods"],
                  ["2. Virtual Sensor Fallback", "Train-fitted: bridge_hat = 1.601 × u(t - 420m) + 0.032 m (+0.20 m margin during STUCK/SILENT)", "Keeps bridge protected across 6-h gaps & stuck periods"],
                  ["3. Upstream Lookahead", "pred_up(t) = virtual_sensor(u(t - 240m)) forecasts bridge stage 180 min ahead from flood wave in transit", "Exploits 7-h travel lag to achieve 172–210 min median lead"],
                  ["4. Raise Conditions", "L1: rain6≥10mm or rates/level | L2: b≥2.31m or pred_up≥2.06m or rate≥0.30m/h | L3: b≥3.02m or pred_up≥2.72m or (b≥2.67m & rate≥0.30m/h)", "Combines stage, rate-of-rise, and upstream wave"],
                  ["5. Hysteresis Clear", "Step down 1 level ONLY after lower clear margin + rate≤0.10m/h hold continuously for 8 samples (2.0 h)", "Zero alert flapping across noisy peaks"],
              ], font_size=11)
    add_bullets(s8, 0.55, 5.7, 12.2, 1.2, [
        ("Honest Split Discipline", "Parameters frozen on 2021–2023 (10 events) at 1.00 FA/yr before touching 2024–2025 (6 unseen test events)."),
    ], font_size=12.5)

    # Slide 9: Data Faults
    s9 = prs.slides.add_slide(blank)
    add_header(s9, "Fault Resilience: 25/25 Spikes Rejected & Event 15 Closed Across 6-h Gap",
               "Seeded faults (seed=42): 25 debris spikes (incl. 0 m & 6.359 m), 12-h quiet stuck, 12-h rising-limb stress stuck, 6-h flood gap", 9)
    s9.shapes.add_picture(str(RES / "phase4_fault_demo.png"), Inches(0.55), Inches(1.05), width=Inches(7.75))
    add_table(s9, 8.5, 1.2, 4.35, 4.8,
              ["Injected Fault", "Detected / TTD", "Alert Impact"],
              [
                  ["25 Debris Spikes (1–4 m)", "25/25 (0 min)", "0 false L3 alerts"],
                  ["12-h Quiet Stuck", "Yes (450 min)", "Virtual sensor active; no false alarm"],
                  ["6-h Flood Gap (Ev 15)", "Yes (15 min)", "L3 fired 225 min before crossing"],
                  ["12-h Rising Stuck (Stress Ev 12)", "Yes (150 min)", "L3 fired 225 min before crossing"],
              ], font_size=10.5)

    # Slide 10: Results - Lead Time
    s10 = prs.slides.add_slide(blank)
    add_header(s10, "Results: 15/16 Events ≥ 60 min (6/6 Unseen Test), Median 172 min Lead",
               "Unseen 2024–2025 test events achieved 75 to 240 min lead (median 210 min) with 0 misses", 10)
    s10.shapes.add_picture(str(RES / "phase4_lead_time_bars.png"), Inches(0.55), Inches(1.15), width=Inches(12.2))
    add_bullets(s10, 0.55, 5.95, 12.2, 1.0, [
        ("Key Proof Point", "Even with a 6-hour blind gap on Event 15 (4.26 m peak), upstream virtual-sensor prediction fired L3 225 min early—whereas Local-Only missed by -60 min."),
    ], font_size=12.5)

    # Slide 11: Results - False Alarms, Misses & Sensitivity
    s11 = prs.slides.add_slide(blank)
    add_header(s11, "Honest Testing: 1.00 False L3 / Year & Why Event 7 Fired at 45 min",
               "Operating point sits at half the 2.0/yr ceiling and holds 15/16 performance across ±60 min lag errors", 11)
    s11.shapes.add_picture(str(RES / "phase4_tradeoff_curve.png"), Inches(0.5), Inches(1.15), width=Inches(6.4))
    add_table(s11, 7.1, 1.15, 5.7, 2.5,
              ["Run / Period", "Episodes", "False L3 (Strict)", "False L3 / yr"],
              [
                  ["Run B Train (2021–23)", "—", "3 in 3.0 yr", "1.00 / yr"],
                  ["Run B Test (2024–25)", "—", "2 in 2.0 yr", "1.00 / yr"],
                  ["Run B Total (Strict)", "21", "5 in 5.0 yr", "1.00 / yr (Target ≤2)"],
                  ["Run B Total (Lenient 0.3m)", "21", "0 in 5.0 yr", "0.00 / yr"],
              ], font_size=10.5)
    add_bullets(s11, 7.1, 3.85, 5.7, 3.0, [
        ("Why Event 7 (2023-10-20) Gave 45 min", "Lower-catchment rainfall below Addingham drove a steady 0.15–0.25 m/h rise at Collingham while Addingham peaked modestly at 1.656 m; L3 triggered on direct level (3.025 m)."),
        ("Lag & Noise Robustness", "Sensitivity sweeps show identical 15/16 (≥60m) and 1.00 FA/yr across -60 to +60 min lag error and ±15 mm sensor noise."),
    ], font_size=12)

    # Slide 12: Failure Design
    s12 = prs.slides.add_slide(blank)
    add_header(s12, "Failure Mode Design: Safe Degradation & Engineer Visibility",
               "Every hardware, power, and link failure fails safe and notifies the responsible human", 12)
    add_table(s12, 0.55, 1.2, 12.2, 5.4,
              ["Failure Mode", "Detection", "Automatic System Response", "Who Is Notified & Action"],
              [
                  ["4G Signal Lost", "2 missed heartbeats", "Variant D local logic runs barriers autonomously; SMS fallback + local log buffer", "Site Engineer (NODE_OFFLINE) -> inspect antenna / patrol"],
                  ["Battery Low", "25V divider (<11.6V / <11.1V)", "Throttle 4G to 1/hr; shed P10 sign at critical while keeping ultrasonic & barriers live", "Site Engineer -> swap pack / clean PV panel"],
                  ["Debris Hit / Fouled", "Spike gate / 3-h stuck / 30-m silent", "Reject single spikes; switch to upstream virtual sensor (+0.20 m margin)", "Site Engineer (DEVICE_FAULT) -> post-flood mount check"],
                  ["Cloud Server Down", "Missed MQTT PUBACK", "Bridge runs local logic + direct A7670C SMS bypass to patrol", "Patrol & Engineer -> restore cloud broker"],
                  ["Upstream Gauge Down", "Upstream timeout > 45 min", "Gracefully revert to local-only rules (b_eff + rate1)", "Site Engineer -> service upstream station"],
                  ["Barrier Actuator Fails", "Limit switch / timeout", "Red strobes, 103 dB hooters & P10 CLOSED sign stay active; far end closes", "Highway Patrol -> manual cones/closure"],
              ], font_size=11)

    # Slide 13: Variant D
    s13 = prs.slides.add_slide(blank)
    add_header(s13, "Variant D: Barriers Still Close Offline — Quantifying Upstream Value",
               "Local-only fallback keeps bridges safe on outage, while upstream gauge adds +67.5 min median lead", 13)
    add_table(s13, 0.65, 1.35, 12.0, 2.6,
              ["Configuration", "Events ≥ 60 min", "Test Events ≥ 60 min", "Median Lead", "Event 15 (6-h Gap)", "False L3 / yr"],
              [
                  ["Full Logic (Bridge + Upstream + Virtual)", "15 / 16 (93.8%)", "6 / 6 (100%)", "172.5 min (210m test)", "+225 min early", "1.00 / yr"],
                  ["Variant D Local-Only (No Network)", "11 / 16 (68.8%)", "3 / 6 (50%)", "105.0 min", "-60 min (MISS)", "0.80 / yr"],
              ], font_size=12)
    add_bullets(s13, 0.65, 4.35, 12.0, 2.4, [
        ("How It Works on Hardware", "The bridge ESP32 evaluates local_state independently on every sample and executes final_state = max(local_state, remote_state)."),
        ("Demonstrated in Wokwi", "Flipping SW2 (NET DOWN) disconnects MQTT while the ESP32 still transitions L1 -> L2 -> L3, turns on red LEDs, and closes both barrier servos."),
        ("Other Brief Variants (Ready Options)", "Variant A (no bridge signal): 865–867 MHz LoRa relay to village 4 km away (>25 dB fade margin). Variant B (₹15k): single-end gate + SMS-only. Variant C: pier MEMS tilt."),
    ], font_size=13)

    # Slide 14: Wokwi Demo & Parity
    s14 = prs.slides.add_slide(blank)
    add_header(s14, "Wokwi ESP32 Simulation Achieves 100.00% Parity (660 / 660 Samples)",
               "Exact same integer-mm C++ state machine (wokwi/flood_logic.h) replaying real River Wharfe floods & faults", 14)
    add_table(s14, 0.65, 1.3, 6.2, 3.3,
              ["Parity Metric (660 Replayed Samples)", "Python vs C++ Match"],
              [
                  ["Alert State (L0 / L1 / L2 / L3)", "660 / 660 (100.00%)"],
                  ["Sensor Health (OK / SPIKE / STUCK / SILENT)", "660 / 660 (100.00%)"],
                  ["Effective Bridge Level (b_eff_mm)", "660 / 660 (100.00%)"],
                  ["Replay Windows Covered", "Events 12–13, 12-h Stuck, Ev 15 6-h Gap, Spikes"],
              ], font_size=11.5)
    add_bullets(s14, 7.15, 1.3, 5.6, 5.2, [
        ("Hardware Stand-Ins in Wokwi", "ESP32 DevKit + WiFi/MQTT (models A7670C 4G), HC-SR04 (JSN-SR04T), SSD1306 OLED (P10 sign), 2× Servos (barrier arms), Red/Yellow/Green LEDs + Buzzer."),
        ("Interactive Controls", "SW1 toggles REPLAY (real data) vs LIVE (drag HC-SR04 slider); SW2 toggles NET OK vs NET DOWN (Variant D); Blue Pushbutton performs authorised post-flood barrier reset."),
        ("Recipient Routing", "wokwi/receiver.py subscribes to flood/bridge/# and prints real-time SMS dispatches to Site Engineer (L1/Fault) and Highway Patrol (L2/L3)."),
        ("Reproducibility", "Run python src/run_all.py (< 5 commands from README) or paste wokwi/ files into Wokwi.com."),
    ], font_size=12.5)

    # Slide 15: Limitations & Next Steps
    s15 = prs.slides.add_slide(blank)
    add_header(s15, "Honest Limitations & Field Deployment Next Steps",
               "Transparent risk boundaries before pilot installation on an Indian highway bridge", 15)
    add_bullets(s15, 0.65, 1.35, 5.8, 5.2, [
        ("Lower-Catchment Convective Rain", "Storms concentrated below the upstream gauge reduce upstream lead (Event 7: 45 min). Adding a local rain gauge in Phase 2 improves local L1/L2 readiness."),
        ("Ultrasonic Low-Flow Floor & Spray", "JSN-SR04T 4.5 m ceiling maps stages <1.86 m to LOW_WATER_BELOW_RANGE; heavy monsoon spray jitter requires tuning the 7-ping median on-site."),
        ("Actuator Weatherproofing", "Low-cost linear actuators (IP54/IP65) need protective rain cowls and quarterly clevis lubrication."),
        ("Simulated Cellular Link", "Wokwi uses WiFi + unencrypted public MQTT; production firmware requires TLS + broker auth on A7670C."),
    ], font_size=13)
    add_table(s15, 6.8, 1.35, 5.95, 4.6,
              ["Pilot Rollout Phase", "Concrete Action"],
              [
                  ["Week 1 — Site RF & Datum Survey", "Measure Airtel/Jio RSRP on bridge deck; verify soffit clearance & low-flow stage"],
                  ["Week 2 — Bench & Firmware Burn-In", "Assemble IP65 box + A7670C TLS MQTT + SX1278 LoRa; 72-h soak test"],
                  ["Week 3 — Dry-Run Shadow Mode", "Mount sensor without barriers; compare live alerts & RSSI against patrol logs for 30 days"],
                  ["Week 4 — Barrier Commissioning", "Install swing-arm gates, run L1->L2->L3 acceptance test, train site engineer & patrol"],
              ], font_size=11.5)

    out_pptx = DOCS / "Flood_EWS_Presentation.pptx"
    prs.save(out_pptx)
    print(f"Saved {out_pptx} ({out_pptx.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
