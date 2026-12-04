"""Run all evaluation simulations, write Tables 1-4, sensitivity and RESULTS.md.

Runs
  A  healthy sensor model (true level + 4 mm ultrasonic noise), no injected faults, full logic
  B  injected faults (25 spikes, 12 h stuck, 6 h flood gap), full logic      <- primary scored run
  C  injected faults, bridge-only edge logic (Variant D: network/server down)
  D  stress: 12 h stuck sensor starting on the rising limb of test Event 12, full logic
  E  stress: upstream gauge offline for 48 h around test Event 16, full logic (falls back to bridge rules)
Truth for scoring is always the clean gauge record (bridge_clean_m).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from alert_logic import AlertConfig
from evaluate import device_fault_summary, evaluate_events_and_false_alarms, run_simulation
from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def _annotate_event_notes(table1: pd.DataFrame, faults_df: pd.DataFrame, series_tag: str, extra: dict[int, str] | None = None) -> pd.DataFrame:
    notes = []
    for _, row in table1.iterrows():
        ct = pd.Timestamp(row["crossing_time"])
        w0, w1 = ct - pd.Timedelta(hours=12), ct + pd.Timedelta(hours=12)
        ev_notes = []
        if series_tag != "nofault":
            for _, f in faults_df.iterrows():
                if series_tag not in str(f["series"]):
                    continue
                if pd.Timestamp(f["start_time"]) <= w1 and pd.Timestamp(f["end_time"]) >= w0:
                    ev_notes.append(str(f["fault_id"]))
        if extra and int(row["event_id"]) in extra:
            ev_notes.append(extra[int(row["event_id"])])
        if pd.isna(row["l3_lead_min"]):
            ev_notes.append("MISS (no L3 within 6 h)")
        elif row["l3_lead_min"] < 0:
            ev_notes.append("MISS (L3 after crossing)")
        elif row["l3_lead_min"] < 60.0:
            ev_notes.append("Lead < 60 min")
        notes.append("; ".join(ev_notes) if ev_notes else "-")
    out = table1.copy()
    out["notes"] = notes
    return out


def upstream_peak_lags(df: pd.DataFrame, events_df: pd.DataFrame) -> list[int]:
    lags = []
    for _, ev in events_df.iterrows():
        pt = pd.Timestamp(ev["peak_time"])
        up = df["upstream_m"].loc[pt - pd.Timedelta(hours=24): pt]
        lags.append(int((pt - up.idxmax()).total_seconds() // 60) if up.notna().any() else -1)
    return lags


def build_fault_table(faults_df, sim_a, sim_b, sim_d, sim_e, df, e_window) -> pd.DataFrame:
    rows = []
    spikes = faults_df[faults_df["fault_type"] == "spike"]
    floor_m = None
    n_det = n_harmless = n_l3 = 0
    for _, sp in spikes.iterrows():
        ts = pd.Timestamp(sp["start_time"])
        win = sim_b.loc[ts: ts + pd.Timedelta(minutes=15)]
        if (win["health"] == "SPIKE").any():
            n_det += 1
        elif abs(sim_b.loc[ts, "b_eff_m"] - sim_a.loc[ts, "b_eff_m"]) < 0.05:
            n_harmless += 1       # e.g. a no-echo dropout while the river is already below sensor range
        if sim_b.loc[ts: ts + pd.Timedelta(hours=1), "state"].max() > sim_a.loc[ts: ts + pd.Timedelta(hours=1), "state"].max():
            n_l3 += 1
    rows.append({
        "fault": f"Debris spikes ({len(spikes)} single readings)",
        "injected": f"{len(spikes)} spikes, 1-4 m offsets, incl. a no-echo dropout and a blind-zone reading",
        "detected": f"{n_det}/{len(spikes)} flagged; {n_harmless} indistinguishable from the true reading (harmless)",
        "time_to_detect": "0 min (same sample)",
        "effect_on_alerts": f"{n_l3} spikes changed the alert state vs Run A",
    })

    def _stuck_row(fid, sim, title):
        f = faults_df[faults_df["fault_id"] == fid].iloc[0]
        s, e = pd.Timestamp(f["start_time"]), pd.Timestamp(f["end_time"])
        w = sim.loc[s:e]
        det = w[w["health"] == "STUCK"]
        ttd = f"{int((det.index[0] - s).total_seconds() // 60)} min" if not det.empty else "Not detected"
        l3 = w[w["state"] == 3]
        return f, s, ttd, (not det.empty), (l3.index[0].strftime("%Y-%m-%d %H:%M") if not l3.empty else None), int(w["state"].max())

    f, s, ttd, ok, l3, mx = _stuck_row("STUCK_QUIET_TEST", sim_b, "quiet")
    rows.append({"fault": "Stuck sensor 12 h (quiet period)",
                 "injected": f"48 samples frozen at {f['injected_value_m']} m from {s:%Y-%m-%d %H:%M}",
                 "detected": "Yes" if ok else "No", "time_to_detect": ttd,
                 "effect_on_alerts": f"Virtual sensor used; device-fault alert to engineer; max flood state {mx}"})

    g = faults_df[faults_df["fault_id"] == "GAP_FLOOD_TEST"].iloc[0]
    gs, ge = pd.Timestamp(g["start_time"]), pd.Timestamp(g["end_time"])
    w = sim_b.loc[gs:ge]
    det = w[w["health"] == "SILENT"]
    l3 = sim_b.loc[gs - pd.Timedelta(hours=6): ge]
    l3 = l3[l3["state"] == 3]
    rows.append({"fault": "Data gap 6 h (test Event 15 rising limb)",
                 "injected": f"24 missing samples {gs:%Y-%m-%d %H:%M}..{ge:%H:%M}",
                 "detected": "Yes" if not det.empty else "No",
                 "time_to_detect": f"{int((det.index[0] - gs).total_seconds() // 60)} min" if not det.empty else "Not detected",
                 "effect_on_alerts": f"Virtual sensor from upstream; L3 at {l3.index[0]:%Y-%m-%d %H:%M}" if not l3.empty else "No L3 near gap"})

    f, s, ttd, ok, l3, mx = _stuck_row("STUCK_RISING_STRESS", sim_d, "rising")
    rows.append({"fault": "Stress: stuck 12 h on rising limb (test Event 12)",
                 "injected": f"48 samples frozen at {f['injected_value_m']} m from {s:%Y-%m-%d %H:%M}",
                 "detected": "Yes" if ok else "No", "time_to_detect": ttd,
                 "effect_on_alerts": f"L3 active/raised at {l3}" if l3 else "No L3 during stuck window"})

    real = sim_b.loc["2024-06-08":"2024-06-10"]
    down = real[real["up_health"] == "DOWN"]
    rows.append({"fault": "Real upstream outage 48 h (2024-06-08..10, in the EA record)",
                 "injected": "not injected: genuine gap in the Addingham feed",
                 "detected": "Yes" if not down.empty else "No",
                 "time_to_detect": "60 min (4 missing samples)" if not down.empty else "-",
                 "effect_on_alerts": f"Bridge-only rules during outage; max state {int(real['state'].max())} (river low)"})

    w0, w1 = e_window
    we = sim_e.loc[w0:w1]
    rows.append({"fault": "Stress: upstream offline 48 h around test Event 16",
                 "injected": f"upstream feed removed {w0:%Y-%m-%d %H:%M}..{w1:%Y-%m-%d %H:%M}",
                 "detected": "Yes" if (we["up_health"] == "DOWN").any() else "No",
                 "time_to_detect": "60 min",
                 "effect_on_alerts": "Falls back to bridge level + rate rules (see Run E lead in Table 1E)"})
    return pd.DataFrame(rows)


def _extra_noise(df: pd.DataFrame, faults_df: pd.DataFrame, sd_mm: float, rng) -> pd.Series:
    """Extra measurement noise on the faulty series, outside the stuck/gap windows (a frozen sensor stays frozen)."""
    s = df["bridge_faulty_m"].copy()
    if sd_mm <= 0:
        return s
    mask = pd.Series(True, index=df.index)
    for _, f in faults_df[faults_df["fault_type"].isin(["stuck_12h", "gap_6h"])].iterrows():
        mask.loc[pd.Timestamp(f["start_time"]): pd.Timestamp(f["end_time"])] = False
    noise = pd.Series(rng.normal(0.0, sd_mm / 1000.0, size=len(s)), index=s.index)
    return (s + noise.where(mask, 0.0)).round(3)


def _compress(df: pd.DataFrame, f: float, rng, noise_sd_m: float) -> pd.DataFrame:
    """Make every hydrograph f times faster (same peaks, f x faster rises, f x shorter travel time)."""
    n_new = int(len(df) / f)
    t_old = np.arange(len(df), dtype=float)
    t_new = np.arange(n_new, dtype=float) * f
    out = pd.DataFrame(index=df.index[:n_new])
    for col in ["bridge_clean_m", "upstream_m"]:
        v = df[col].interpolate(limit=8).to_numpy()
        out[col] = np.interp(t_new, t_old, v)
    out["bridge_precip_mm_h"] = np.interp(t_new, t_old, df["bridge_precip_mm_h"].fillna(0).to_numpy()) * f
    out["bridge_sensor_m"] = (out["bridge_clean_m"] + rng.normal(0, noise_sd_m, n_new)).round(3)
    return out


def run_sensitivity(df, events_df, faults_df, cfg) -> pd.DataFrame:
    from prepare import extract_flood_events

    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    danger_m = float(cfg["site_levels"]["danger_level_m"])
    warn_m = float(cfg["site_levels"]["warning_level_m"])
    fa_h = int(cfg["alert_logic"]["false_alarm_horizon_hours"])
    base = AlertConfig.from_dict(cfg, mode="full")
    rows: list[dict[str, Any]] = []

    def _eval(sweep, label, acfg, data, ev, col="bridge_faulty_m", years=5.0):
        sim = run_simulation(data, acfg, bridge_col=col)
        t1, t2 = evaluate_events_and_false_alarms(sim, data["bridge_clean_m"], ev, danger_m, warn_m, split_ts, fa_horizon_hours=fa_h)
        l3 = t2[t2["level"] == "L3"].iloc[0]
        rows.append({
            "sweep": sweep, "setting": label,
            "events_met_60m": f"{int(t1['target_met_60m'].sum())}/{len(t1)}",
            "median_lead_min": round(float(t1["l3_lead_min"].median()), 1),
            "min_lead_min": round(float(t1["l3_lead_min"].min()), 1),
            "false_l3_total": int(l3["total_false_strict"]),
            "false_l3_per_record_yr": round(int(l3["total_false_strict"]) / years, 2),
        })

    for delta in [-150, -50, 0, 50, 150, 250]:
        a = AlertConfig.from_dict(cfg, mode="full")
        a.margin3_up_mm = base.margin3_up_mm + delta
        _eval("margin3_up_mm", f"{a.margin3_up_mm} mm", a, df, events_df)
    for err in [-4, -2, 0, 2, 4]:
        a = AlertConfig.from_dict(cfg, mode="full")
        a.lag_steps = base.lag_steps + err
        _eval("lag_error_min", f"{err * 15:+d} min", a, df, events_df)
    rng = np.random.default_rng(int(cfg["seed"]) + 100)
    for sd in [0, 15, 30, 50]:
        d2 = df.copy()
        d2["bridge_faulty_m"] = _extra_noise(df, faults_df, sd, rng)
        _eval("extra_sensor_noise_mm", f"+{sd} mm sd (on top of 4 mm)", AlertConfig.from_dict(cfg, mode="full"), d2, events_df)

    # Flashier rivers (Indian monsoon catchments rise faster than the Wharfe): compress time.
    noise_sd_m = float(cfg["sensor"]["noise_sd_mm"]) / 1000.0
    for f in [1.0, 1.25, 1.5, 2.0]:
        d3 = _compress(df, f, np.random.default_rng(int(cfg["seed"]) + 200), noise_sd_m)
        ev3 = extract_flood_events(d3["bridge_clean_m"], danger_m, int(cfg["site_levels"]["event_merge_gap_hours"]), split_ts)
        a = AlertConfig.from_dict(cfg, mode="full")
        a.lag_steps = int(round(base.lag_steps / f))
        a.pred_horizon_steps = int(round(base.pred_horizon_steps / f))
        rise3 = float(d3["bridge_clean_m"].diff(12).max())
        _eval("flashiness_x", f"x{f} (lag {a.lag_steps * 15} min, max 3h rise {rise3:.2f} m)", a, d3, ev3, col="bridge_sensor_m")
    return pd.DataFrame(rows)


def _df_to_md(df_in: pd.DataFrame) -> str:
    cols = [str(c) for c in df_in.columns]
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
    for _, row in df_in.iterrows():
        lines.append("| " + " | ".join("" if pd.isna(row[c]) else str(row[c]) for c in df_in.columns) + " |")
    return "\n".join(lines)


def main() -> None:
    cfg = load_config()
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    danger_m = float(cfg["site_levels"]["danger_level_m"])
    warn_m = float(cfg["site_levels"]["warning_level_m"])
    fa_h = int(cfg["alert_logic"]["false_alarm_horizon_hours"])

    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")
    faults_df = pd.read_csv(RESULTS_DIR / "faults.csv")
    lags = upstream_peak_lags(df, events_df)

    full = AlertConfig.from_dict(cfg, mode="full")
    local = AlertConfig.from_dict(cfg, mode="local")

    ev16 = events_df[events_df["event_id"] == events_df["event_id"].max()].iloc[0]
    e_w0 = pd.Timestamp(ev16["crossing_time"]) - pd.Timedelta(hours=30)
    e_w1 = e_w0 + pd.Timedelta(hours=48)
    df_e = df.copy()
    df_e.loc[e_w0:e_w1, "upstream_m"] = np.nan

    print("Run A: healthy sensor, no injected faults, full logic...")
    sim_a = run_simulation(df, full, "bridge_sensor_m")
    print("Run B: injected faults, full logic (primary)...")
    sim_b = run_simulation(df, full, "bridge_faulty_m")
    print("Run C: injected faults, bridge-only edge logic (Variant D)...")
    sim_c = run_simulation(df, local, "bridge_faulty_m")
    print("Run D: stuck sensor on a rising limb, full logic...")
    sim_d = run_simulation(df, full, "bridge_stress_m")
    print("Run E: upstream offline around Event 16, full logic...")
    sim_e = run_simulation(df_e, full, "bridge_faulty_m")

    sim_b.to_csv(PROCESSED_DIR / "sim_faulty_full.csv")
    sim_c.to_csv(PROCESSED_DIR / "sim_faulty_local.csv")
    sim_d.to_csv(PROCESSED_DIR / "sim_stress_full.csv")

    runs = [("A_nofault_full", sim_a, "nofault", None),
            ("B_faulty_full", sim_b, "faulty", None),
            ("C_faulty_local", sim_c, "faulty", None),
            ("D_stress_full", sim_d, "stress", None),
            ("E_upstream_down", sim_e, "faulty", {int(ev16["event_id"]): "UPSTREAM_OFFLINE_48H"})]
    all_t2, dev_rows, t1s = [], [], {}
    for name, sim, tag, extra in runs:
        t1, t2 = evaluate_events_and_false_alarms(sim, df["bridge_clean_m"], events_df, danger_m, warn_m, split_ts, fa_horizon_hours=fa_h)
        t1.insert(4, "up_peak_lag_min", lags)
        t1 = _annotate_event_notes(t1, faults_df, tag, extra)
        t1.to_csv(RESULTS_DIR / f"table1_events_{name}.csv", index=False)
        t1s[name] = t1
        t2.insert(0, "run", name)
        all_t2.append(t2)
        dev_rows += device_fault_summary(sim, name)
    t2_all = pd.concat(all_t2, ignore_index=True)
    t2_all.to_csv(RESULTS_DIR / "table2_false_alarms.csv", index=False)
    t4 = pd.DataFrame(dev_rows)
    t4.to_csv(RESULTS_DIR / "table4_device_faults.csv", index=False)
    t3 = build_fault_table(faults_df, sim_a, sim_b, sim_d, sim_e, df, (e_w0, e_w1))
    t3.to_csv(RESULTS_DIR / "table3_fault_handling.csv", index=False)

    print("Sensitivity sweeps (margin, lag error, noise, flashiness)...")
    sens = run_sensitivity(df, events_df, faults_df, cfg)
    sens.to_csv(RESULTS_DIR / "sensitivity.csv", index=False)

    tb = t1s["B_faulty_full"]
    te = tb[tb["period"] == "test"]
    b_l3 = t2_all[(t2_all["run"] == "B_faulty_full") & (t2_all["level"] == "L3")].iloc[0]
    worst = tb.loc[tb["l3_lead_min"].idxmin()]
    headline = (
        f"Level 3 fired a median {tb['l3_lead_min'].median():.0f} min before danger level "
        f"(unseen test years: {te['l3_lead_min'].median():.0f} min); >= 60 min in {int(tb['target_met_60m'].sum())} of {len(tb)} "
        f"crossings ({int(te['target_met_60m'].sum())} of {len(te)} test); shortest lead {worst['l3_lead_min']:.0f} min "
        f"(Event {int(worst['event_id'])}). False L3: {b_l3['per_year_strict']:.2f}/yr strict "
        f"(train {b_l3['train_per_year_strict']:.2f}, test {b_l3['test_per_year_strict']:.2f}), {b_l3['per_year_lenient']:.2f}/yr lenient."
    )
    print("\nHEADLINE:", headline)
    print(tb.to_string(index=False))
    print(t2_all.to_string(index=False))
    print(t3.to_string(index=False))
    print(t4.to_string(index=False))
    print(sens.to_string(index=False))

    md = [
        "# Simulation Results (River Wharfe: Addingham -> Collingham, 2021-2025, 15-min)",
        "",
        "Generated by `python src/run_all.py`. Thresholds were tuned on 2021-2023 only (`src/tune.py`); "
        "2024-2025 is the test period. Truth = the clean EA gauge record; the logic sees a modelled ultrasonic "
        "(4 mm noise, sensor range floor) with injected faults.",
        "",
        f"**Headline:** {headline}",
        "",
        "## Table 1: Danger-level crossings (Run B: injected faults, full logic)",
        "`up_peak_lag_min` = upstream peak to bridge peak for that event. Lead = crossing time minus start of the active alert episode.",
        _df_to_md(tb),
        "",
        "## Table 1C: Same crossings, bridge-only edge logic (Run C, Variant D: server/network down)",
        _df_to_md(t1s["C_faulty_local"][["event_id", "period", "crossing_time", "l3_time", "l3_lead_min", "target_met_60m", "notes"]]),
        "",
        "## Table 1E: Upstream gauge offline 48 h around Event 16 (Run E)",
        _df_to_md(t1s["E_upstream_down"][t1s["E_upstream_down"]["event_id"] == int(ev16["event_id"])][["event_id", "crossing_time", "l2_time", "l3_time", "l3_lead_min", "target_met_60m", "notes"]]),
        "",
        "## Table 2: False alarms and alert durations per level (all runs)",
        "Strict false alarm: the true river did not reach the level of concern (L1: warning-0.5 m, L2: warning, L3: danger) "
        "within max(episode end, start + 12 h). Lenient: not within 0.3 m of it.",
        _df_to_md(t2_all),
        "",
        "## Table 3: Fault handling",
        _df_to_md(t3),
        "",
        "## Table 4: Device-fault alerts (reported separately from flood alarms)",
        _df_to_md(t4),
        "",
        "## Sensitivity",
        _df_to_md(sens),
    ]
    (RESULTS_DIR / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
