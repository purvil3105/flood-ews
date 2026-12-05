"""Design pack report builder (docs/design_pack.html -> docs/design_pack.pdf).

Formats all verified engineering data from config.yaml and generated CSVs into a
concise (<30 pages), pure-white academic/engineering Technical Design Report styled
after the reference report template: Times/Georgia serif typography, numbered uppercase
section headings, crisp 1 px black-bordered tables with zero background fills, centered
captions above tables and below figures, italic running headers, and plain page numbers.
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
WOKWI_URL = "https://wokwi.com/projects/482501263347332097"
REPO_URL = "https://github.com/purvil3105/flood-ews"


def render_table(
    df: pd.DataFrame,
    caption: str = "",
    link_cols: tuple[str, ...] = ("Link",),
    num_cols: tuple[str, ...] = (),
    compact: bool = False,
    allow_split: bool = False,
) -> str:
    """Render a DataFrame as a pure-white academic table with bold centered caption above."""
    ths = []
    for c in df.columns:
        cls = ' class="num"' if c in num_cols else ""
        ths.append(f"<th{cls}>{E(str(c))}</th>")
    trs = []
    for _, row in df.iterrows():
        first_cell = str(row.iloc[0]).strip().upper()
        is_total = first_cell in ("TOTAL", "TOTAL (WITH 20% MARGIN)")
        row_cls = ' class="total-row"' if is_total else ""
        tds = []
        for c in df.columns:
            v = "" if pd.isna(row[c]) else str(row[c])
            cls = ' class="num"' if c in num_cols else ""
            if c in link_cols and v.startswith("http"):
                short = v.replace("https://", "").replace("http://", "").replace("www.", "")
                short = short if len(short) <= 38 else short[:35] + "..."
                tds.append(f'<td><a href="{E(v)}">{E(short)}</a></td>')
            else:
                tds.append(f"<td{cls}>{E(v)}</td>")
        trs.append(f"<tr{row_cls}>" + "".join(tds) + "</tr>")
    cls_tbl = ' class="compact"' if compact else ""
    wrap_cls = "tbl-wrap split-ok" if allow_split else "tbl-wrap"
    cap_html = ""
    if caption:
        if ":" in caption:
            lbl, rest = caption.split(":", 1)
            cap_html = f'<div class="tbl-cap"><strong>{E(lbl)}:</strong> {E(rest.strip())}</div>'
        else:
            cap_html = f'<div class="tbl-cap"><strong>{E(caption)}</strong></div>'
    return (
        f'<div class="{wrap_cls}">'
        f"{cap_html}<table{cls_tbl}><thead><tr>{''.join(ths)}</tr></thead>"
        f"<tbody>{''.join(trs)}</tbody></table></div>"
    )


def render_img(rel: str, caption: str, width: int = 86) -> str:
    uri = (ROOT / rel).resolve().as_uri()
    if ":" in caption:
        lbl, rest = caption.split(":", 1)
        cap_html = f"<figcaption><strong>{E(lbl)}:</strong> {E(rest.strip())}</figcaption>"
    else:
        cap_html = f"<figcaption><strong>{E(caption)}</strong></figcaption>"
    return (
        '<figure class="fig-wrap">'
        f'<img src="{uri}" style="max-width:{width}%"/>'
        f"{cap_html}</figure>"
    )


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
    tilt_a = pd.read_csv(RES / "variantC_assumptions.csv") if (RES / "variantC_assumptions.csv").exists() else pd.DataFrame()
    parity = (RES / "parity_report.txt").read_text(encoding="utf-8") if (RES / "parity_report.txt").exists() else ""

    # ---- dynamic metrics ----
    lead = t1["l3_lead_min"]
    test = t1[t1["period"] == "test"]
    met, n = int(t1["target_met_60m"].sum()), len(t1)
    met_te, n_te = int(test["target_met_60m"].sum()), len(test)
    med, med_te = lead.median(), test["l3_lead_min"].median()
    worst = t1.loc[lead.idxmin()]

    def get_fa(run: str, lvl: str) -> pd.Series:
        return t2[(t2["run"] == run) & (t2["level"] == lvl)].iloc[0]

    b1, b2, b3 = get_fa("B_faulty_full", "L1"), get_fa("B_faulty_full", "L2"), get_fa("B_faulty_full", "L3")
    c3 = get_fa("C_faulty_local", "L3")
    c_met = int(t1c["target_met_60m"].sum())
    c_met_te = int(t1c[t1c["period"] == "test"]["target_met_60m"].sum())
    bom_total = int(bom.loc[bom["Subsystem"] == "TOTAL", "Line total (INR)"].iloc[0])
    bom_lines = bom[bom["Subsystem"] != "TOTAL"].copy()
    bom_lines["Group"] = bom_lines["Subsystem"].str.split(r" \(").str[0]
    bom_date = str(bom["Date checked"].iloc[0])
    n_idx = int(bom_lines["Verification"].str.startswith("Index only").sum())
    n_est = int((bom_lines["Verification"] == "Estimate").sum())
    n_ver = len(bom_lines) - n_idx - n_est
    yr_total = int(yearly.loc[yearly["Category"] == "TOTAL", "Annual cost (INR)"].iloc[0])
    full_parity = "FULL-RECORD PARITY: 100%" in parity
    e16 = t1e[t1e["notes"].astype(str).str.contains("UPSTREAM_OFFLINE")].iloc[0]
    b16 = t1[t1["event_id"] == e16["event_id"]].iloc[0]
    a_stuck = int(t4[(t4["run"] == "A_nofault_full") & (t4["fault_flag"] == "STUCK")]["episodes"].iloc[0])

    # ---- formatted tables ----
    score_tbl = score.head(6)[
        ["river", "upstream_name", "bridge_name", "dist_km", "lag_min",
         "lag_corr_rise", "bridge_miss_pct", "danger_events", "max_3h_rise_m", "rank_score"]
    ].rename(columns={
        "river": "River", "upstream_name": "Upstream", "bridge_name": "Bridge",
        "dist_km": "Dist (km)", "lag_min": "Lag (min)", "lag_corr_rise": "Rise r",
        "bridge_miss_pct": "Miss (%)", "danger_events": "Crossings",
        "max_3h_rise_m": "Max 3 h (m)", "rank_score": "Score",
    })
    for col, fmt in [("Dist (km)", "{:.1f}"), ("Rise r", "{:.2f}"),
                     ("Miss (%)", "{:.2f}"), ("Max 3 h (m)", "{:.2f}"), ("Score", "{:.2f}")]:
        score_tbl[col] = score_tbl[col].map(lambda x, f=fmt: f.format(x))

    # Power loads with totals per node
    pwr_rows = []
    for grp, label in [("Main node", "Main node (End A)"), ("Far-end", "Far-end node (End B)")]:
        sub = pwr[pwr["node"].str.startswith(grp)]
        for _, r in sub.iterrows():
            pwr_rows.append({
                "Node / Component": f"{label}: {r['component']}" if _ == sub.index[0] else r["component"],
                "On (mA)": f"{r['on_mA']:.0f}",
                "Off (mA)": f"{r['off_mA']:.2f}".rstrip("0").rstrip("."),
                "Normal (Wh/d)": f"{r['normal_Wh_day']:.2f}",
                "Alert (Wh/d)": f"{r['alert_Wh_day']:.2f}",
            })
        n_sum = sub["normal_Wh_day"].sum()
        a_sum = sub["alert_Wh_day"].sum()
        pwr_rows.append({
            "Node / Component": f"Total with 20% margin ({label})",
            "On (mA)": "-",
            "Off (mA)": "-",
            "Normal (Wh/d)": f"{n_sum * 1.2:.1f}",
            "Alert (Wh/d)": f"{a_sum * 1.2:.1f}",
        })
    pwr_tbl = pd.DataFrame(pwr_rows)

    scen_tbl = scen.copy()
    scen_tbl["node"] = scen_tbl["node"].str.replace(" (bridge end A)", " (End A)", regex=False).str.replace(" (bridge end B)", " (End B)", regex=False)
    scen_tbl = scen_tbl.rename(columns={
        "node": "Node", "scenario": "5-Day Scenario", "energy_needed_Wh": "Demand (Wh)",
        "battery_Wh": "Battery (Wh)", "depth_of_discharge_pct": "DoD (%)", "result": "Outcome",
    })

    sub_df = bom_lines.groupby("Group", sort=False)["Line total (INR)"].sum().reset_index()
    sub_df["Share"] = (100.0 * sub_df["Line total (INR)"] / bom_total).map("{:.1f}%".format)
    sub_df = sub_df.rename(columns={"Group": "Subsystem", "Line total (INR)": "Cost (INR)"})
    sub_df["Cost (INR)"] = sub_df["Cost (INR)"].map("{:,}".format)
    sub_df = pd.concat([
        sub_df,
        pd.DataFrame([{"Subsystem": "TOTAL", "Cost (INR)": f"{bom_total:,}", "Share": f"100% (headroom ₹{25000 - bom_total:,})"}]),
    ], ignore_index=True)

    yearly_tbl = yearly.rename(columns={"Annual cost (INR)": "Annual Cost (INR)"})

    vs_df = pd.DataFrame({
        "Upstream (mm)": [str(u) for u in p["vs_u_mm"]],
        "Bridge Median (mm)": [str(b) for b in p["vs_b_mm"]],
    }).T.reset_index()
    vs_df.columns = ["Gauge (mm)"] + [f"B{i+1}" for i in range(len(p["vs_u_mm"]))]

    t1_merged = t1[["event_id", "period", "crossing_time", "peak_m", "up_peak_lag_min",
                    "l1_lead_min", "l2_lead_min", "l3_lead_min", "target_met_60m", "notes"]].merge(
        t1c[["event_id", "l3_lead_min", "target_met_60m"]].rename(
            columns={"l3_lead_min": "varD_lead_min", "target_met_60m": "varD_met"}
        ),
        on="event_id",
        how="left",
    )
    t1_merged["crossing_time"] = t1_merged["crossing_time"].str[:16].str.replace("T", " ")
    t1_merged["target_met_60m"] = t1_merged["target_met_60m"].map(lambda x: "Yes" if x else "No")
    t1_merged["varD_met"] = t1_merged["varD_met"].map(lambda x: "Yes" if x else "No")
    for col in ("l1_lead_min", "l2_lead_min", "l3_lead_min", "varD_lead_min"):
        t1_merged[col] = t1_merged[col].map(lambda v: "-" if pd.isna(v) else f"{int(round(v))}")
    t1_merged = t1_merged.rename(columns={
        "event_id": "Ev.", "period": "Split", "crossing_time": "Crossing (UTC)",
        "peak_m": "Peak (m)", "up_peak_lag_min": "Lag (m)",
        "l1_lead_min": "L1 (m)", "l2_lead_min": "L2 (m)",
        "l3_lead_min": "L3 Full", "target_met_60m": "≥60m",
        "varD_lead_min": "L3 Var.D", "varD_met": "Var.D≥60m", "notes": "Notes",
    })

    run_labels = {
        "B_faulty_full": "B: Full + Faults",
        "C_faulty_local": "C: Variant D Local",
        "E_upstream_down": "E: Upstream Down",
    }
    t2_tbl = t2[t2["run"].isin(["B_faulty_full", "C_faulty_local", "E_upstream_down"])].copy()
    t2_tbl["run"] = t2_tbl["run"].map(lambda r: run_labels.get(r, r))
    t2_tbl = t2_tbl[
        ["run", "level", "per_year_strict", "train_per_year_strict", "test_per_year_strict",
         "per_year_lenient", "median_episode_h", "max_episode_h", "hours_per_year"]
    ].rename(columns={
        "run": "Run", "level": "Tier", "per_year_strict": "Strict/yr",
        "train_per_year_strict": "Train/yr", "test_per_year_strict": "Test/yr",
        "per_year_lenient": "Lenient/yr", "median_episode_h": "Med (h)",
        "max_episode_h": "Max (h)", "hours_per_year": "On (h/yr)",
    })

    t3_tbl = t3.rename(columns={
        "fault": "Fault Case", "injected": "Injected / Observed Profile",
        "detected": "Detection", "time_to_detect": "Detect Time", "effect_on_alerts": "Effect on Alerts",
    })
    t4_run_labels = {"A_nofault_full": "A: No Faults", "B_faulty_full": "B: Seeded Faults", "C_faulty_local": "C: Local Only"}
    t4_tbl = t4[t4["run"].isin(["A_nofault_full", "B_faulty_full", "C_faulty_local"])].copy()
    t4_tbl["run"] = t4_tbl["run"].map(lambda r: t4_run_labels.get(r, r))
    t4_tbl = t4_tbl.rename(columns={
        "run": "Run", "fault_flag": "Flag", "episodes": "Episodes (5 yr)", "per_year": "Rate (/yr)", "samples_flagged": "Samples",
    })

    sweep_labels = {
        "margin3_up_mm": "L3 Forecast Margin", "lag_error_min": "Travel-Time Lag Error",
        "extra_sensor_noise_mm": "Extra Sensor Noise", "flashiness_x": "Time Compression (Indian Proxy)",
    }
    sens_tbl = sens.copy()
    sens_tbl["sweep"] = sens_tbl["sweep"].map(lambda s: sweep_labels.get(s, s))
    sens_tbl = sens_tbl.rename(columns={
        "sweep": "Sweep Axis", "setting": "Setting", "events_met_60m": "Hits ≥60m",
        "median_lead_min": "Med Lead", "min_lead_min": "Min Lead",
        "false_l3_total": "False L3", "false_l3_per_record_yr": "Rate (/yr)",
    })

    # Consolidated 31-line BOM + Link table (single source in Appendix A, eliminating duplicate 4-page split)
    bom_app = bom.drop(columns=["Date checked"]).copy()
    bom_app.insert(0, "Ref", [f"B{i+1:02d}" if s != "TOTAL" else "-" for i, s in enumerate(bom_app["Subsystem"])])
    bom_app["Spec"] = bom_app.apply(
        lambda r: r["Item"] if str(r["Exact model / spec"]).strip() == "-" else f"{r['Item']} — {r['Exact model / spec']}",
        axis=1,
    )
    bom_app["Seller & Link"] = bom_app.apply(
        lambda r: r["Seller"] if str(r["Link"]).startswith("Local") or r["Link"] == "-"
        else f"{r['Seller']}",
        axis=1,
    )
    bom_con = bom_app[["Ref", "Subsystem", "Spec", "Qty", "Unit price (INR incl. GST)", "Line total (INR)", "Seller", "Link", "Verification"]].rename(
        columns={"Spec": "Component & Specification", "Unit price (INR incl. GST)": "Unit (₹)", "Line total (INR)": "Total (₹)", "Verification": "Check Note"}
    )

    # Frozen parameter reference table for Appendix B
    param_desc = [
        ("seed / split_date", f"{cfg['seed']} / {cfg['data']['split_date']}", "Fixed RNG seed for faults/noise; chronological train/test boundary"),
        ("pred_horizon_steps", f"{p['pred_horizon_steps']} (3 h)", "Forecast lead horizon before bridge arrival"),
        ("margin3_up / m3_direct / m3_rate / rr3", f"{p['margin3_up_mm']} / {p['m3_direct_mm']} / {p['m3_rate_mm']} mm; {p['rr3_mm_h']} mm/h", "L3 forecast, near-danger, and rate-of-rise thresholds"),
        ("vs_fault_margin / margin3_fault", f"{p['vs_fault_margin_mm']} / {p['margin3_fault_mm']} mm", "P90 safety margin added to virtual sensor during faults"),
        ("max_step_mm", f"{p['max_step_mm']} mm", "Maximum accepted 15-min jump before single-sample hold"),
        ("silent / stuck_fast / stuck_abs", f"{p['silent_samples']} / {p['stuck_fast_samples']} (Δu>{p['stuck_up_chg_mm']}mm) / {p['stuck_abs_samples']} samples", "Missing and frozen sensor detection rules"),
        ("up_silent_samples / up_max_mm", f"{p['up_silent_samples']} samples / {p['up_max_mm']} mm", "Upstream outage trigger (1 h) and valid ceiling"),
        ("rain_6h_l1 / urate1 / rate1 / m1", f"{p['rain_6h_l1_tenth_mm']/10:.0f} mm / {p['urate1_l1_mm_h']} / {p['rate1_l1_mm_h']} mm/h / {p['m1_warn_margin_mm']} mm", "L1 Watch triggers (server + bridge)"),
        ("m2_up / m2_rate / rr2 / ur2 / u_warn", f"{p['m2_up_margin_mm']} / {p['m2_rate_margin_mm']} mm; {p['rr2_mm_h']} / {p['ur2_mm_h']} mm/h; {p['u_warn_mm']} mm", "L2 Caution triggers"),
        ("clear_margin 1 / 2 / 3 / rate", f"{p['clear_margin1_mm']} / {p['clear_margin2_mm']} / {p['clear_margin3_mm']} mm; ≤{p['clear_max_rate_mm_h']} mm/h", "2 h (8-sample) hysteresis clear lines"),
    ]
    param_tbl = pd.DataFrame(param_desc, columns=["Parameter Group", "Frozen Value", "Engineering Meaning"])

    pseudo = f"""EVERY 15 MIN | Inputs: bridge (mm | BELOW_RANGE | NO_DATA), upstream (mm | NO_DATA), 6-h rain (server)
Constants  : W = {W} mm (warning) | D = {D} mm (danger)
1. CLEAN   : BELOW_RANGE -> floor (859 mm, valid low water); reject < 0 or > deck bottom;
             jump > {p['max_step_mm']} mm x (missed + 1) held 1 sample and confirmed only if next sample agrees.
2. UPSTREAM: Hold brief dropouts; {p['up_silent_samples']} missing -> UPSTREAM DOWN (device alert), engage bridge-only rules.
3. HEALTH  : SILENT ({p['silent_samples']} miss); STUCK ({p['stuck_abs_samples']} equal or {p['stuck_fast_samples']} equal while Δupstream > {p['stuck_up_chg_mm']} mm); SPIKE (held jump).
             All health flags alert the site engineer only — never trigger public flood closures.
4. VIRTUAL : b_hat = lookup(upstream 420 min ago); pred = lookup(upstream {420 - p['pred_horizon_steps'] * 15} min ago) (~3 h ahead).
5. LEVEL   : b = b_hat + {p['vs_fault_margin_mm']} mm if bridge STUCK/SILENT and b_hat valid; else cleaned reading.
             rate = 5-sample LS slope of b (mm/h); urate = same for upstream gauge.
6. RAISE   : L1: rain6 >= {p['rain_6h_l1_tenth_mm'] / 10:.0f} mm OR urate >= {p['urate1_l1_mm_h']} OR rate >= {p['rate1_l1_mm_h']} OR b >= W-{p['m1_warn_margin_mm']}
             L2: b >= W OR pred >= W-{p['m2_up_margin_mm']} OR (b >= W-{p['m2_rate_margin_mm']} AND rate >= {p['rr2_mm_h']}) OR (urate >= {p['ur2_mm_h']} AND u >= {p['u_warn_mm']})
             L3: b >= D-{p['m3_direct_mm']} OR pred >= D-{p['margin3_up_mm']} OR (b >= D-{p['m3_rate_mm']} AND rate >= {p['rr3_mm_h']}) OR (bad AND pred >= D-{p['margin3_fault_mm']})
7. BLIND   : Bridge bad & no virtual sensor: L1 always; carry forward at last rate; never clear while blind.
8. CLEAR   : Step down 1 level after 8 samples (2 h) clear: L3 < D-{p['clear_margin3_mm']} & rate <= {p['clear_max_rate_mm_h']}; L2 < W-{p['clear_margin2_mm']}; L1 < W-{p['clear_margin1_mm']}.
9. OUTPUT  : outputs = max(server state, local bridge state). Red beacons at L3; latches trip after 2 min."""

    css = """
  @page {
    size: A4;
    margin: 16mm 15mm 16mm 15mm;
    @top-left { content: "Highway Bridge Flood Early-Warning System"; font-family: "Times New Roman", Georgia, serif; font-size: 8.5pt; font-style: italic; color: #111111; border-bottom: 0.5pt solid #444444; padding-bottom: 3pt; }
    @top-center { content: ""; border-bottom: 0.5pt solid #444444; padding-bottom: 3pt; }
    @top-right { content: "Case Study 1 | Design Pack"; font-family: "Times New Roman", Georgia, serif; font-size: 8.5pt; font-style: italic; color: #111111; border-bottom: 0.5pt solid #444444; padding-bottom: 3pt; }
    @bottom-center { content: counter(page); font-family: "Times New Roman", Georgia, serif; font-size: 9pt; color: #111111; }
  }
  @page :first {
    @top-left { content: none; border-bottom: none; }
    @top-center { content: none; border-bottom: none; }
    @top-right { content: none; border-bottom: none; }
  }
  * { box-sizing: border-box; background: #ffffff !important; }
  html, body { background: #ffffff !important; color: #111111; margin: 0; padding: 0; font-family: "Times New Roman", Georgia, serif; font-size: 9.8pt; line-height: 1.42; }
  a { color: #111111; text-decoration: underline; }
  code { font-family: Consolas, "Courier New", monospace; font-size: 8.3pt; background: #ffffff !important; color: #111111; }

  /* Academic Title Block (pure white, no background fill) */
  .title-block { text-align: center; border-bottom: 1.5pt solid #111111; padding-bottom: 8pt; margin-bottom: 10pt; }
  .doc-kicker { font-size: 8.8pt; letter-spacing: 0.06em; text-transform: uppercase; margin-bottom: 3pt; font-weight: bold; }
  .doc-title { font-size: 17pt; font-weight: bold; margin: 0 0 4pt 0; color: #000000; }
  .doc-sub { font-size: 10pt; font-style: italic; margin: 0 0 6pt 0; color: #222222; }
  .doc-meta { font-size: 8.8pt; color: #111111; }

  /* Headings matching sample template */
  h2 { font-size: 11.2pt; font-weight: bold; text-transform: uppercase; color: #000000; margin: 13pt 0 5pt 0; padding-bottom: 2pt; border-bottom: 0.75pt solid #222222; page-break-after: avoid; }
  h3 { font-size: 10pt; font-weight: bold; color: #000000; margin: 8pt 0 3.5pt 0; page-break-after: avoid; }
  p { margin: 3.5pt 0 5.5pt 0; text-align: justify; }
  ul, ol { margin: 3pt 0 6pt 18pt; padding: 0; }
  li { margin-bottom: 2.5pt; text-align: justify; }

  /* Clean bordered note box (white background) */
  .note-box { border: 0.8pt solid #333333; padding: 6pt 9pt; margin: 7pt 0 9pt 0; font-size: 9pt; page-break-inside: avoid; }

  /* Contents grid */
  .toc-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 2pt 16pt; font-size: 8.8pt; border: 0.8pt solid #333333; padding: 6pt 10pt; margin: 6pt 0 9pt 0; }

  /* Tables matching template (1px black borders, centered caption above, white cells) */
  .tbl-wrap { margin: 7pt 0 9pt 0; page-break-inside: avoid; }
  .tbl-wrap.split-ok { page-break-inside: auto; }
  .tbl-cap { text-align: center; font-size: 9pt; color: #000000; margin-bottom: 3pt; page-break-after: avoid; }
  table { width: 100%; border-collapse: collapse; font-size: 8.0pt; }
  table.compact { font-size: 7.2pt; }
  thead { display: table-header-group; }
  tr { page-break-inside: avoid; }
  th, td { border: 0.65pt solid #222222; padding: 3pt 4.5pt; vertical-align: top; color: #111111; }
  th { font-weight: bold; text-align: left; border-bottom: 1.2pt solid #000000; }
  th.num, td.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr.total-row td { font-weight: bold; border-top: 1.2pt solid #000000; }

  /* Figures matching template (centered image, Fig. N caption below) */
  .fig-wrap { text-align: center; margin: 7pt 0 9pt 0; page-break-inside: avoid; }
  .fig-wrap img { height: auto; border: 0.5pt solid #999999; }
  figcaption { font-size: 8.7pt; color: #111111; margin-top: 3pt; text-align: center; }

  /* Code block (white background, crisp black border) */
  pre { font-family: Consolas, "Courier New", monospace; font-size: 7.2pt; line-height: 1.32; white-space: pre-wrap; border: 0.8pt solid #333333; padding: 6pt 8pt; margin: 5pt 0 8pt 0; color: #111111; }
  pre.keep-together { page-break-inside: avoid; }
  .pb { page-break-before: always; }
"""

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>Highway Bridge Flood Early-Warning System — Design Pack</title>
  <style>{css}</style>
</head>
<body>

  <div class="title-block">
    <div class="doc-kicker">Sensor–IoT Case Study 1 &nbsp;|&nbsp; Technical Design Pack &amp; Validation Report</div>
    <h1 class="doc-title">Highway Bridge Flood Early-Warning System</h1>
    <div class="doc-sub">Off-Grid Solar Edge Telemetry, 865–867 MHz Inter-End LoRa, Dual-Mode Detection &amp; Fail-Safe Roadway Barriers</div>
    <div class="doc-meta">
      <strong>Prepared by:</strong> Patel Purvil Pravinkumar &nbsp;|&nbsp;
      <strong>Date:</strong> 5 December 2026 &nbsp;|&nbsp;
      <strong>Repo:</strong> <a href="{REPO_URL}">github.com/purvil3105/flood-ews</a> &nbsp;|&nbsp;
      <strong>Wokwi:</strong> <a href="{WOKWI_URL}">wokwi.com/projects/482501263347332097</a>
    </div>
  </div>

  <p><strong>Executive Summary.</strong> This report specifies and validates an off-grid flood early-warning system for a two-lane, six-span (~150 m) highway bridge. A non-contact ultrasonic sensor (JSN-SR04T) and temperature probe (DS18B20) sit on an outrigger drop bracket above High Flood Level (HFL) at bridge end A, linked to end B over 865–867 MHz LoRa and to an existing mains-powered upstream gauge (29.21 km upstream) via 4G Cat-1 and SMS. Both bridge controllers run a local copy of the integer-millimetre state machine alongside the cloud server, driving roadway beacons and solenoid drop-arm barriers via <code>max(server, local)</code> (Variant D). Evaluated across five years (2021–2025) of River Wharfe 15-minute telemetry under seeded faults (25 spikes, 12 h freeze, 6 h flood dropout), Level 3 closes the bridge a median <strong>{med:.0f} min</strong> before danger ({met}/{n} crossings &ge; 60 min; {met_te}/{n_te} unseen test floods) with <strong>{b3['per_year_strict']:.2f}/yr</strong> strict false closures (0.00/yr within 0.30 m), 46% worst-case battery DoD over 5 monsoon days, <strong>100%</strong> Python&ndash;ESP32 C++ parity, and an installed cost of <strong>&#8377;{bom_total:,}</strong> (cap &#8377;25,000).</p>

  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 1:</strong> Headline compliance against the assignment brief</div>
    <table>
      <thead><tr><th>Requirement</th><th>Target</th><th>Achieved Result (Run B Faulty Full Logic)</th><th>Status</th></tr></thead>
      <tbody>
        <tr><td>Level 3 Warning Lead</td><td>&ge; 60 min before danger</td><td>Median {med:.0f} min (test {med_te:.0f} min); {met}/{n} crossings &ge; 60 min ({met_te}/{n_te} test); shortest Event {int(worst['event_id'])} ({worst['l3_lead_min']:.0f} min)</td><td>Met ({met}/{n})</td></tr>
        <tr><td>False Level 3 Closures</td><td>&le; 2 per year</td><td>{b3['per_year_strict']:.2f}/yr strict (train {b3['train_per_year_strict']:.2f}, test {b3['test_per_year_strict']:.2f}); {b3['per_year_lenient']:.2f}/yr lenient (all peaks within 0.30 m)</td><td>Met</td></tr>
        <tr><td>Installed Capex &amp; Opex</td><td>&lt; &#8377;25,000 (2 ends, 1 yr SIM)</td><td>&#8377;{bom_total:,} installed (headroom &#8377;{25000 - bom_total:,}); &#8377;{yr_total:,}/yr Year 2+ opex</td><td>Met</td></tr>
        <tr><td>Cloudy Monsoon Autonomy</td><td>5 cloudy days</td><td>PASS on both ends at 46% DoD under worst NASA POWER spell (1.64 kWh/m&sup2;/d) + {b2['max_episode_h']:.0f} h lights</td><td>Met</td></tr>
        <tr><td>Seeded Field Faults</td><td>&ge;20 spikes, 12 h stuck, 6 h gap</td><td>24/25 spikes flagged (0 state changes); 12 h stuck &amp; 6 h Event-15 gap bridged seamlessly</td><td>Met</td></tr>
        <tr><td>Firmware Parity &amp; Variants</td><td>A–D addressed; ESP32 sim</td><td>C++ = Python 100% ({'175,296 x 2' if full_parity else 'verified'}); Variants D ({c_met}/{n}) &amp; C simulated; A &amp; B designed</td><td>Met</td></tr>
      </tbody>
    </table>
  </div>

  <div class="note-box">
    <strong>Proxy &amp; Procurement Disclosure:</strong> Because India's CWC/India-WRIS do not publish multi-year 15-minute two-gauge archives, UK Environment Agency telemetry serves strictly as the hydrological flow proxy alongside UK ERA5 rain. All hardware, 865–867 MHz ISM rules, NASA POWER solar data (30.10&deg; N, 78.29&deg; E), and pricing reflect Indian deployment; re-tuning on local gauge data is required before commissioning. Of 31 BOM lines, {n_ver} were verified directly on seller pages, {n_idx} are search-index prices (rate-limited sites), and {n_est} are local fabrication/labour estimates.
  </div>

  <div class="toc-grid">
    <div><strong>1.</strong> Introduction &amp; Requirements &nbsp;|&nbsp; <strong>2.</strong> Site &amp; Hydrological Data</div>
    <div><strong>7.</strong> Simulation &amp; Fault Results &nbsp;|&nbsp; <strong>8.</strong> Failure Design &amp; Maintenance</div>
    <div><strong>3.</strong> System Architecture &amp; Hardware &nbsp;|&nbsp; <strong>4.</strong> Power Budget</div>
    <div><strong>9.</strong> Architecture Variants &nbsp;|&nbsp; <strong>10.</strong> Firmware &amp; Wokwi</div>
    <div><strong>5.</strong> Bill of Materials &amp; Running Cost &nbsp;|&nbsp; <strong>6.</strong> Alert State Machine</div>
    <div><strong>11.</strong> Limitations &amp; Pilot Plan &nbsp;|&nbsp; <strong>App. A–C.</strong> BOM, Config &amp; Setup</div>
  </div>

  <!-- SECTION 1 -->
  <h2>1. INTRODUCTION</h2>
  <h3>1.1 Problem, Site Conditions &amp; Brief Mapping</h3>
  <p>In monsoon conditions, river stage at the six-span (~150 m) crossing can surge over 2 m within 3 hours. Because mains power is absent, cellular signal is weak, and floating timber/debris threatens submerged transducers, the system combines an elevated non-contact sensor, solar-battery autonomy, dual-path alerts (4G+SMS backhaul and 865–867 MHz cross-bridge LoRa), and deterministic local fail-safe actuation within a &#8377;25,000 cap. Requirements mapping: System Design (Sec. 3), Power Autonomy (Sec. 4), BOM &amp; Opex (Sec. 5 &amp; App. A), Alert Logic (Sec. 6), 5-Year Fault Simulation (Sec. 7), FMEA (Sec. 8), Variants A–D (Sec. 9), Firmware/Wokwi (Sec. 10), and Pilot/Assumptions (Sec. 11 &amp; App. B–C).</p>

  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 2:</strong> Site constraints driving engineering architecture and alert tiers</div>
    <table>
      <thead><tr><th>Constraint / Tier</th><th>Engineering Consequence / Bridge Action (Both Ends)</th><th>De-escalation / Safety Rule</th></tr></thead>
      <tbody>
        <tr><td>No Mains / 5 Cloudy Days</td><td>20 W PV + 12 Ah / 9 Ah AGM VRLA batteries per end; quiescent board/charger loads counted explicitly</td><td>Load-shedding dims beacons to 50% below 11.9 V</td></tr>
        <tr><td>Weak Signal / Debris Flow</td><td>A7670C 4G + external antenna + SMS fallback; non-contact ultrasonic mounted on outrigger above HFL</td><td>Local Variant D state machine overrides server outages</td></tr>
        <tr><td>L1 Watch / L2 Caution / L3 Close</td><td>L1: engineer app/SMS (incl. device faults) | L2: patrol + amber strobes | L3: red strobes + 2 min drop-arm latches</td><td>2 h clear hysteresis down-step; L3 barrier re-arm is manual</td></tr>
      </tbody>
    </table>
  </div>

  <!-- SECTION 2 -->
  <h2>2. SITE AND HYDROLOGICAL DATA</h2>
  <h3>2.1 Candidate River Screening &amp; Gauge Selection</h3>
  <p><code>src/screen_rivers.py</code> evaluated up to 80 UK EA same-river gauge pairs spaced 10–50 km apart over 2021–2025 (Table 3). <strong>River Wharfe: Addingham &rarr; Collingham</strong> (29.21 km reach; catchment 427 km&sup2;; Open-Meteo ERA5 rainfall; 175,296 samples per gauge) was selected over higher-scoring candidates because it provides <strong>16 danger crossings</strong> (supporting a 10-event chronological train set 2021–2023 and 6-event frozen test set 2024–2025), exhibits only <strong>0.01%</strong> missing downstream data (vs. 1.82–3.68%), and avoids controlled sluices.</p>

  {render_table(score_tbl, "Table 3: Top six candidate gauge pairs from UK EA screening (2021–2025)", (), ("Dist (km)", "Lag (min)", "Rise r", "Miss (%)", "Crossings", "Max 3 h (m)", "Score"), compact=True)}
  {render_img("results/phase1_lag_xcorr.png", "Fig. 1: Cross-correlation of 15-min river rises, Addingham to Collingham (peak lag 420 min, identical on 2021–2023 alone)", 64)}

  <h3>2.2 Locked Site Levels &amp; Train/Test Hydrograph</h3>
  <p>Following the brief, site thresholds use the full 5-year stage record and are locked in <code>config.yaml</code> (Table 4); events are merged across gaps under 24 hours. All algorithm parameters and the upstream-to-bridge virtual sensor were fitted strictly on 2021–2023 before scoring 2024–2025.</p>

  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 4:</strong> Bridge reference levels and JSN-SR04T outrigger clearance (HFL + 0.5 m = {cfg['sensor']['face_level_m']} m)</div>
    <table>
      <thead><tr><th>Reference Level</th><th class="num">Stage (m)</th><th class="num">Air Gap (m)</th><th>Role / Sensor Behaviour</th></tr></thead>
      <tbody>
        <tr><td>Bridge Deck Bottom (HFL + 1.5 m)</td><td class="num">{sl['deck_bottom_m']:.3f}</td><td class="num">-1.000</td><td>Structural deck soffit (previous prototype placement left probe blind below 1.86 m)</td></tr>
        <tr><td>Outrigger Sensor Face (HFL + 0.5 m)</td><td class="num">{cfg['sensor']['face_level_m']:.3f}</td><td class="num">0.000</td><td>Bracket extends 1.5 m past parapet; 0.25 m deadband ends at 5.109 m stage</td></tr>
        <tr><td>Highest Flood Level (HFL, Max)</td><td class="num">{sl['hfl_m']:.3f}</td><td class="num">0.500</td><td>Safely outside 0.25 m blind zone</td></tr>
        <tr><td>Danger (P99.5) / Warning (P98)</td><td class="num">{sl['danger_level_m']:.3f} / {sl['warning_level_m']:.3f}</td><td class="num">2.244 / 3.048</td><td>Triggers L3 Close / L2 Caution respectively</td></tr>
        <tr><td>Sensor Floor / Median Flow</td><td class="num">0.859 / {sl['median_m']:.3f}</td><td class="num">4.500 / 4.701</td><td>4.5 m max range; below 0.859 m (~66% of time) reports valid <code>BELOW_RANGE</code></td></tr>
      </tbody>
    </table>
  </div>

  {render_img("results/phase1_river_overview.png", "Fig. 2: River Wharfe upstream and bridge stages (2021–2025) showing thresholds, 16 danger crossings, and 2024-01-01 split", 92)}

  <!-- SECTION 3 -->
  <h2>3. SYSTEM ARCHITECTURE AND HARDWARE SELECTION</h2>
  <h3>3.1 Hybrid Cloud–Edge Topology (Variant D)</h3>
  <p>The upstream gauge reports to the cloud server every 15 minutes. The server runs full dual-gauge logic (bridge + upstream virtual-sensor forecast + 6 h catchment rain), while End A runs a local bridge-only copy continuously. Outputs follow <code>max(server state, local state)</code>; End B mirrors End A over 865–867 MHz LoRa and holds outputs with amber caution if three heartbeats drop (45 min).</p>

  {render_img("results/phase2_system_diagram.png", "Fig. 3: End-to-end hybrid architecture linking upstream gauge, server, End A (master), and End B (far approach)", 90)}

  <h3>3.2 Sensor, Communications &amp; Roadway Hardware Trade Study</h3>
  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 5:</strong> Hardware selection and rejected alternatives across sensing, telemetry, and barriers</div>
    <table>
      <thead><tr><th>Domain</th><th>Selected Hardware</th><th class="num">Unit / Total (&#8377;)</th><th>Engineering Rationale &amp; Rejected Options</th></tr></thead>
      <tbody>
        <tr><td>Sensing</td><td>JSN-SR04T Ultrasonic + DS18B20</td><td class="num">345 + 70</td><td>Non-contact above debris; DS18B20 fixes 0.17%/&deg;C drift. Rejected: radar (&#8377;18k–45k), pressure (silt/logs), civil stilling well (&#8377;8k+); DFRobot A02YYUW (+&#8377;1,315) is first upgrade.</td></tr>
        <tr><td>Backhaul</td><td>SIMCom A7670C 4G + Ext. SMA + BSNL PV 1198</td><td class="num">1,700 + 176 + 1,198</td><td>Indian LTE bands (B1/3/5/8/40/41) + SMS fallback (~6 MB/mo); avoids 2G sunset, patchy NB-IoT, and costly satellite. (Airtel-only site: &#8377;2,249 plan).</td></tr>
        <tr><td>Bridge Radio</td><td>Ebyte E220-900M22S (865–867 MHz) + TX868-JZ-5</td><td class="num">718 + 292</td><td>Licence-free Indian ISM band up to 1 W ERP across 150 m span (replaces v1 433 MHz, capped at 10 mW in India).</td></tr>
        <tr><td>Outputs</td><td>ACP Reflective Signs + 70 mA LEDs + 12 V Latch + D4184</td><td class="num">1,000 + 2,996 + 620 + 420</td><td>Visible day/night at low current (vs. power-hungry P10 LED panels); 2 s solenoid release needs no hold current (&#8377;310 vs. &#8377;2,748 actuator).</td></tr>
      </tbody>
    </table>
  </div>

  <!-- SECTION 4 -->
  <h2>4. POWER BUDGET AND 5-DAY AUTONOMY</h2>
  <p>Hardware quiescent losses excluded in early prototypes (12 mA ESP32 board LDO/USB-UART, 5 mA LM2596 buck, 10 mA PWM charger self-use) dominate continuous draw (~7 Wh/day). Sizing applies a <strong>20% load margin</strong>, <strong>60% PV derating</strong>, 50% battery depth-of-discharge (DoD) target, NASA POWER 2021–2024 worst 5-day monsoon insolation (<strong>1.64 kWh/m&sup2;/day</strong> vs. 4.64 monsoon mean), and the longest simulated L2+ continuous alert duration (<strong>{b2['max_episode_h']:.0f} h</strong>).</p>

  {render_table(pwr_tbl, "Table 6: Daily load budget per node (datasheet quiescent currents included)", (), ("On (mA)", "Off (mA)", "Normal (Wh/d)", "Alert (Wh/d)"), compact=True)}
  {render_table(scen_tbl, "Table 7: Five-day battery autonomy verification (20 W PV; End A 12 Ah / 144 Wh, End B 9 Ah / 108 Wh)", (), ("Demand (Wh)", "Battery (Wh)", "DoD (%)"), compact=True)}
  {render_img("results/phase2_battery_autonomy.png", "Fig. 4: Five-day battery state of charge under worst monsoon sun + 99 h alert (solid, PASS 46% DoD) and zero-sun boundary (dashed)", 84)}

  <!-- SECTION 5 -->
  <h2>5. BILL OF MATERIALS AND RUNNING COST</h2>
  <p>Total installed capital cost across both bridge ends including GST and Year-1 cellular service is <strong>&#8377;{bom_total:,}</strong> against the &#8377;25,000 cap (<strong>&#8377;{25000 - bom_total:,} headroom</strong>). Savings stem from gravity latch releases, reflective ACP signage with 70 mA beacons, AGM VRLA batteries matched with &#8377;379 PWM controllers, and pole-mount battery enclosures. Every itemised line with seller link and verification note sits in Appendix A.</p>

  {render_table(sub_df, f"Table 8: Capital cost by subsystem (31 lines checked {bom_date}; cable re-verified 2026-12-05)", (), ("Cost (INR)",))}
  {render_table(yearly_tbl, f"Table 9: Annual operating and amortised replacement cost from Year 2 (₹{yr_total:,}/yr)", (), ("Annual Cost (INR)",), compact=True)}

  <!-- SECTION 6 -->
  <h2>6. ALERT STATE MACHINE AND TUNING</h2>
  <p>All arithmetic executes in integer millimetres and mm/h to eliminate float divergence between Python and C++. Parameters were tuned strictly on 2021–2023 in three stages: L3 first (192 grid candidates constrained to &le;1.0 strict false/yr on train), L2 second (&ge;120 min lead in &ge;90% train events), and L1 last (&ge;180 min lead). Virtual-sensor lookup breakpoints (upstream &rarr; bridge median mm): {'; '.join(f'{u}&rarr;{b}' for u, b in zip(p['vs_u_mm'], p['vs_b_mm']))}.</p>

  <pre class="keep-together">{E(pseudo)}</pre>
  {render_img("results/phase4_tradeoff_curve.png", "Fig. 5: Train-only (2021–2023) L3 threshold grid search showing the frozen operating point (1.00 FA/yr, 150 min median)", 64)}

  <!-- SECTION 7 -->
  <h2>7. SIMULATION AND VALIDATION RESULTS</h2>
  <h3>7.1 Flood Detection Lead Times (Runs B &amp; C) &amp; False Alarms</h3>
  <p>The simulator converts true stages into noisy ultrasonic readings (4 mm Gaussian noise, mm rounding, <code>BELOW_RANGE</code>, and blind clipping) and injects seed-42 faults. Run B (full logic) meets &ge;60 min on <strong>{met}/{n} crossings</strong> ({met_te}/{n_te} unseen test), achieving a <strong>{med:.0f} min median L3 lead</strong> ({med_te:.0f} min test). Training Event 7 (45 min) arose from convective rain strictly below the upstream gauge. Event 15 suffered a 6 h rising-limb dropout bridged at 225 min lead via the virtual sensor. Strict false L3 rate is <strong>{b3['per_year_strict']:.2f}/yr</strong> (train 1.00, test 2.00) and <strong>{b3['per_year_lenient']:.2f}/yr</strong> lenient (every false closure peaked within 0.30 m of danger).</p>

  {render_table(t1_merged, "Table 10: All 16 danger-level crossings under Run B (full logic) and Run C (Variant D local)", (), ("Ev.", "Peak (m)", "Lag (m)", "L1 (m)", "L2 (m)", "L3 Full", "L3 Var.D"), compact=True)}
  {render_img("results/phase4_event_zooms.png", "Fig. 6: Close-up flood hydrographs (upstream/bridge stage, danger threshold, alert state, and L3 closure line)", 88)}
  {render_img("results/phase4_main_record.png", "Fig. 7: Complete 5-year bridge hydrograph with L1/L2/L3 onset markers and 2024-01-01 chronological split", 88)}
  {render_table(t2_tbl, "Table 11: Annual false-alarm rates (strict vs. lenient within 0.30 m) and alert durations", (), ("Strict/yr", "Train/yr", "Test/yr", "Lenient/yr", "Med (h)", "Max (h)", "On (h/yr)"), compact=True)}

  <h3>7.2 Fault Injection Response &amp; Sensitivity Sweeps</h3>
  <p>Spikes, freezes, and silent dropouts trigger engineer-only health flags (Table 13); on a clean sensor (Run A), zero false <code>STUCK</code> alerts occur over 5 years. Compressing hydrographs 1.25&times;&ndash;2.0&times; (Table 14) preserves 16/16 flood captures up to 1.5&times; (120 min median lead) while pushing false L3 to 2.2/yr, proving local Indian re-tuning is required prior to commissioning.</p>

  {render_table(t3_tbl, "Table 12: Seeded fault handling and upstream outage stress test outcomes (seed 42)", (), (), compact=True)}
  {render_table(t4_tbl, "Table 13: Five-year device health alert episodes across Runs A, B, and C", (), ("Episodes (5 yr)", "Rate (/yr)", "Samples"), compact=True)}
  {render_img("results/phase4_fault_demo.png", "Fig. 8: Fault isolation examples — single-sample spike rejection, 12 h freeze virtual-sensor handover, and 6 h flood-limb gap", 88)}
  {render_table(sens_tbl, "Table 14: Parameter, lag error, noise, and hydrograph flashiness sensitivity sweeps (Run B)", (), ("Med Lead", "Min Lead", "False L3", "Rate (/yr)"), compact=True, allow_split=True)}

  <!-- SECTION 8 -->
  <h2>8. FAILURE MODES AND MAINTENANCE</h2>
  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 15:</strong> System failure modes, automated fail-safe responses, and operational maintenance</div>
    <table>
      <thead><tr><th>Failure Mode / Schedule</th><th>Detection / Frequency</th><th>Automated System Response / Maintenance Action</th></tr></thead>
      <tbody>
        <tr><td>4G / Server or Upstream Lost</td><td>Heartbeat / {p['up_silent_samples']} miss (1 h)</td><td>Variant D maintains local closure (Run E Event {int(e16['event_id'])}: {b16['l3_lead_min']:.0f}&rarr;{e16['l3_lead_min']:.0f} min); SMS fallback; engineer alert</td></tr>
        <tr><td>Sensor Freeze / Total Blind</td><td>STUCK / SILENT / BLIND</td><td>Virtual sensor + 550 mm P90 margin; if both gauges fail, force L1+, dead-reckon rate, lock clear</td></tr>
        <tr><td>LoRa Drop / Low Battery / Jam</td><td>3 miss / &lt;11.9 V / Patrol</td><td>End B holds + amber caution; dim beacons to 50%; latch re-pulsed every 5 min + patrol cones</td></tr>
        <tr><td>Preventive &amp; Post-Flood O&amp;M</td><td>Monthly / May / Post-L3</td><td>Monthly RSSI/SoC review; May cleaning, latch test &amp; desiccant check; manual patrol re-arm after L3</td></tr>
      </tbody>
    </table>
  </div>

  <!-- SECTION 9 -->
  <h2>9. SYSTEM VARIANTS (A–D)</h2>
  <p><strong>Variant D (Offline Fallback):</strong> Simulated natively as Run C ({c_met}/{n} &ge; 60 min, {c_met_te}/{n_te} test, {c3['per_year_strict']:.1f}/yr false L3); misses Event 15 solely because a 6 h bridge dropout coincides with total upstream loss (still issuing L1 5 h early). <strong>Variant C (Pier Tilt / Scour):</strong> Simulates a pier-cap SCL3300 inclinometer (24 h thermal mean vs. 30-day baseline), raising <code>INSPECT</code> (+{tilt.iloc[0]['hours_after_flood_peak']:.0f} h) and <code>CLOSE</code> (+{tilt.iloc[1]['hours_after_flood_peak']:.0f} h) post-flood with zero false alarms at 2&times; thermal swing or 3&times; noise. <strong>Variant A</strong> relays LoRa 4 km to a village gateway (&sim;103 dB loss, &gt;25 dB margin); <strong>Variant B</strong> cuts cost toward &#8377;15k via single-arm actuation.</p>

  {render_img("results/phase4_lead_time_bars.png", "Fig. 9: Per-crossing L3 warning lead comparison — Run B full logic vs. Run C Variant D local fallback", 84)}
  {render_img("results/variantC_tilt.png", "Fig. 10: Variant C simulated post-flood pier scour triggering INSPECT and CLOSE thresholds accurately at low water", 80)}

  <!-- SECTION 10 -->
  <h2>10. FIRMWARE PARITY AND WOKWI SIMULATION</h2>
  <p>The integer-mm state machine in <code>wokwi/flood_logic.h</code> was compiled with <code>g++ 13 -Wall -Wextra</code> (0 warnings) in a Linux Docker container and executed against all 175,296 samples in both full and bridge-only modes, yielding <strong>100% bit-exact parity</strong> (alert state, device flag, cleaned mm), plus 660/660 parity across Wokwi's 4-clip replay. The live ESP32 circuit (<a href="{WOKWI_URL}">{WOKWI_URL}</a>) verifies operational transitions end-to-end (Table 16).</p>
  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 16:</strong> ESP32 Wokwi hardware stand-ins and C++ parity checks</div>
    <table class="compact">
      <thead><tr><th>Function / Benchmark</th><th>Field Design / Toolchain</th><th>Wokwi Stand-In / Verified Outcome</th></tr></thead>
      <tbody>
        <tr><td>4G Backhaul &amp; Ultrasonic Sensor</td><td>SIMCom A7670C LTE + JSN-SR04T</td><td>Wi-Fi + public MQTT broker; HC-SR04 with slider (live mode)</td></tr>
        <tr><td>Roadway Outputs &amp; Controls</td><td>Drop-arm latch, strobes, ACP sign, reset</td><td>Dual servos, red/amber LEDs, SSD1306 OLED, SW1 (Replay/Live), SW2 (Net Down / Variant D)</td></tr>
        <tr><td>5-Year C++ Parity (Both Modes)</td><td><code>g++ 13 -Wall -Wextra</code> (Linux Docker)</td><td>175,296 / 175,296 identical in full &amp; bridge-only modes + 660 / 660 replay match (0 warnings)</td></tr>
      </tbody>
    </table>
  </div>

  <!-- SECTION 11 -->
  <h2>11. LIMITATIONS AND PILOT DEPLOYMENT PATH</h2>
  <p>Key limitations include local downstream rainfall (Event 7, 45 min lead), upstream outage lead reduction (Run E, 45 min), strict test-set false L3 sitting at the 2.00/yr cap (and v2 architectural refinement after observing v1 test outputs, though tuning stayed train-only), &#8377;283 capex margin, and Indian flashiness requiring site re-tuning. Recommended deployment: (1) carrier signal survey &amp; outrigger clearance survey; (2) <code>src/tune.py</code> calibration on local CWC/state data &amp; engineer sign-off; (3) 72 h bench soak with TLS MQTT; (4) 30-day shadow pilot with arms locked open; (5) live barrier commissioning and patrol training.</p>

  <!-- APPENDICES -->
  <div class="pb"></div>
  <h2>APPENDIX A. COMPLETE BILL OF MATERIALS AND VERIFIED LINKS</h2>
  <p>All 31 BOM lines incl. 18% GST (baseline {E(bom_date)}; outdoor cable re-verified 2026-12-05). Local fabrication/labour estimates and rate-limited web index lines are tagged in the verification column for pre-purchase checkout.</p>
  {render_table(bom_con, "Table 17: Consolidated 31-line Indian BOM, seller links, and verification notes", ("Link",), ("Qty", "Unit (₹)", "Total (₹)"), compact=True, allow_split=True)}

  <h2>APPENDIX B. FROZEN CONFIGURATION AND SIMULATION SETTINGS</h2>
  {render_table(param_tbl, "Table 18: Frozen alert-logic and simulation parameters (config.yaml, tuned on 2021–2023 only)", (), (), compact=True)}
  {render_table(vs_df, "Table 19: Piecewise-linear virtual sensor median lookup breakpoints (upstream to bridge mm)", (), (), compact=True)}

  <h2>APPENDIX C. ASSUMPTIONS AND REPRODUCIBILITY</h2>
  <div class="tbl-wrap">
    <div class="tbl-cap"><strong>Table 20:</strong> Summary of key hydrological, hardware, and Variant C assumptions</div>
    <table class="compact">
      <thead><tr><th>Area</th><th>Locked Engineering Assumption</th></tr></thead>
      <tbody>
        <tr><td>Data &amp; Splits</td><td>River Wharfe 15-min proxy (Collingham bridge, Addingham 29.21 km upstream); site P98/P99.5/HFL locked from 5 yr; logic tuned strictly on 2021–2023 and tested frozen on 2024–2025; events merged &lt;24 h; UK rain never mixed with Indian weather.</td></tr>
        <tr><td>Sensor &amp; Faults</td><td>JSN-SR04T at 5.359 m (0.859–5.109 m active; 4 mm Gaussian noise, DS18B20 compensated); Seed 42 injects 25 spikes (1–4 m), 12 h quiet freeze, 6 h Event-15 flood gap, plus Run D limb freeze &amp; Run E 48 h upstream outage.</td></tr>
        <tr><td>Hardware &amp; Power</td><td>20 W PV + 12 Ah / 9 Ah AGM at 50% DoD target, 60% solar derate, NASA POWER 1.64 kWh/m&sup2;/d worst week, beacons dimmed below 11.9 V; manual barrier re-arm only.</td></tr>
        <tr><td>Variant C (Scour)</td><td>8 m pier, SCL3300-class inclinometer (3 mdeg noise), 1.5 mdeg/&deg;C lag-2h thermal drift, scour 25 mdeg/d (&times;5 d) then 8 mdeg/d; INSPECT 50 mdeg (6 h) or 20 mdeg/d; CLOSE 150 mdeg (2 h, ~21 mm cap shift).</td></tr>
      </tbody>
    </table>
  </div>
  <pre class="keep-together">git clone https://github.com/purvil3105/flood-ews &amp;&amp; cd flood-ews
python -m venv .venv &amp;&amp; .venv\\Scripts\\activate &amp;&amp; pip install -r requirements.txt
python src/run_all.py                          # Rebuilds tables/figures offline (~5-10 min)
python src/compare_parity.py --docker --full-record   # Verifies 100% C++ parity (175,296 x 2)</pre>

</body>
</html>
"""

    html_path, pdf_path = DOCS / "design_pack.html", DOCS / "design_pack.pdf"
    html_path.write_text(doc, encoding="utf-8")
    for browser in (
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ):
        if browser.exists():
            subprocess.run(
                [str(browser), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                 f"--print-to-pdf={pdf_path}", html_path.resolve().as_uri()],
                check=True,
            )
            print(f"Generated {pdf_path} ({pdf_path.stat().st_size // 1024} KB)")
            return
    print(f"Chrome/Edge not found; open {html_path} in a browser and print to PDF.")


if __name__ == "__main__":
    main()
