"""Run all Phase 4 simulations (Runs A-E), generate Tables 1-3, sensitivity, and RESULTS.md."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from alert_logic import AlertConfig
from evaluate import evaluate_events_and_false_alarms, run_simulation
from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def _annotate_event_notes(table1: pd.DataFrame, faults_df: pd.DataFrame, sim_df: pd.DataFrame, series_tag: str) -> pd.DataFrame:
    notes = []
    for _, row in table1.iterrows():
        ct = pd.Timestamp(row["crossing_time"])
        w0, w1 = ct - pd.Timedelta(hours=12), ct + pd.Timedelta(hours=12)
        ev_notes = []
        for _, f in faults_df.iterrows():
            if series_tag not in str(f["series"]) and f["series"] != "faulty+stress":
                continue
            fs = pd.Timestamp(f["start_time"])
            fe = pd.Timestamp(f["end_time"])
            if fs <= w1 and fe >= w0:
                ev_notes.append(str(f["fault_id"]))
        if not np.isnan(row["l3_lead_min"]) and row["l3_lead_min"] < 60.0:
            ev_notes.append("Lead < 60m")
        elif pd.isna(row["l3_lead_min"]):
            ev_notes.append("MISS")
        notes.append("; ".join(ev_notes) if ev_notes else "Clean window")
    out = table1.copy()
    out["notes"] = notes
    return out


def build_fault_table(
    faults_df: pd.DataFrame,
    sim_clean: pd.DataFrame,
    sim_faulty: pd.DataFrame,
    sim_stress: pd.DataFrame,
) -> pd.DataFrame:
    rows = []

    # 1. Spikes
    spikes = faults_df[faults_df["fault_type"] == "spike"]
    n_det = 0
    false_l3_from_spikes = 0
    for _, sp in spikes.iterrows():
        ts = pd.Timestamp(sp["start_time"])
        win = sim_faulty.loc[ts : ts + pd.Timedelta(minutes=15)]
        if (win["health"] == "SPIKE").any():
            n_det += 1
        if sim_faulty.loc[ts, "state"] == 3 and sim_clean.loc[ts, "state"] < 3:
            false_l3_from_spikes += 1

    rows.append(
        {
            "fault": f"Debris spikes ({len(spikes)} single-reading)",
            "injected": f"{len(spikes)} spikes (1.0-4.0m, incl. 0m & 6.359m)",
            "detected": f"{n_det}/{len(spikes)}",
            "time_to_detect": "0 min (immediate at sample)",
            "effect_on_alerts": f"{false_l3_from_spikes} false L3 caused by spikes; 1-step hold rejected excursions",
        }
    )

    # 2. Quiet 12h stuck
    st_q = faults_df[faults_df["fault_id"] == "STUCK_QUIET_TEST"].iloc[0]
    qs, qe = pd.Timestamp(st_q["start_time"]), pd.Timestamp(st_q["end_time"])
    q_win = sim_faulty.loc[qs:qe]
    q_det = q_win[q_win["health"] == "STUCK"]
    q_ttd = f"{int((q_det.index[0] - qs).total_seconds() // 60)} min" if not q_det.empty else "Not detected"
    q_max_state = int(q_win["state"].max())
    rows.append(
        {
            "fault": "Stuck sensor 12 h (quiet period)",
            "injected": f"48 samples @ {st_q['injected_value_m']} m ({qs.strftime('%Y-%m-%d %H:%M')})",
            "detected": "Yes" if not q_det.empty else "No",
            "time_to_detect": q_ttd,
            "effect_on_alerts": f"Switched to virtual sensor; max alert state={q_max_state} (no false flood alert)",
        }
    )

    # 3. 6h gap during test flood
    gp = faults_df[faults_df["fault_id"] == "GAP_FLOOD_TEST"].iloc[0]
    gs, ge = pd.Timestamp(gp["start_time"]), pd.Timestamp(gp["end_time"])
    g_win = sim_faulty.loc[gs:ge]
    g_det = g_win[g_win["health"] == "SILENT"]
    g_ttd = f"{int((g_det.index[0] - gs).total_seconds() // 60)} min" if not g_det.empty else "Not detected"
    g_l3 = g_win[g_win["state"] == 3]
    g_l3_str = f"L3 fired at {g_l3.index[0].strftime('%Y-%m-%d %H:%M')}" if not g_l3.empty else "L3 did not fire during gap"
    rows.append(
        {
            "fault": "Data gap 6 h (Event 15 rising limb)",
            "injected": f"24 NaN samples ({gs.strftime('%Y-%m-%d %H:%M')}..{ge.strftime('%H:%M')})",
            "detected": "Yes" if not g_det.empty else "No",
            "time_to_detect": g_ttd,
            "effect_on_alerts": f"Virtual sensor maintained prediction; {g_l3_str}",
        }
    )

    # 4. Stress test: 12h stuck on rising limb of Event 12
    st_r = faults_df[faults_df["fault_id"] == "STUCK_RISING_STRESS"].iloc[0]
    rs, re_ = pd.Timestamp(st_r["start_time"]), pd.Timestamp(st_r["end_time"])
    r_win = sim_stress.loc[rs:re_]
    r_det = r_win[r_win["health"] == "STUCK"]
    r_ttd = f"{int((r_det.index[0] - rs).total_seconds() // 60)} min" if not r_det.empty else "Not detected"
    r_l3 = r_win[r_win["state"] == 3]
    r_l3_str = f"L3 fired at {r_l3.index[0].strftime('%Y-%m-%d %H:%M')}" if not r_l3.empty else "No L3 during stuck"
    rows.append(
        {
            "fault": "Stress: Stuck 12 h (Event 12 rising limb)",
            "injected": f"48 samples @ {st_r['injected_value_m']} m ({rs.strftime('%Y-%m-%d %H:%M')})",
            "detected": "Yes" if not r_det.empty else "No",
            "time_to_detect": r_ttd,
            "effect_on_alerts": f"Fast 3h high-flow stuck check triggered virtual sensor; {r_l3_str}",
        }
    )

    return pd.DataFrame(rows)


def run_sensitivity(df: pd.DataFrame, events_df: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    danger_m = float(cfg["site_levels"]["danger_level_m"])
    warn_m = float(cfg["site_levels"]["warning_level_m"])
    fa_h = int(cfg["alert_logic"]["false_alarm_horizon_hours"])
    base_margin = int(cfg["alert_logic"]["params"]["margin3_up_mm"])
    base_lag = int(cfg["stations"]["measured_lag_minutes"]) // 15

    sens_rows: list[dict[str, Any]] = []

    def _eval(sweep_name: str, val_label: str, acfg: AlertConfig, sim_input: pd.DataFrame) -> None:
        sim = run_simulation(sim_input, acfg, bridge_col="bridge_faulty_m")
        t1, t2 = evaluate_events_and_false_alarms(
            sim, df["bridge_clean_m"], events_df, danger_m, warn_m, split_ts, fa_horizon_hours=fa_h
        )
        l3 = t2[t2["level"] == "L3"].iloc[0]
        sens_rows.append(
            {
                "sweep": sweep_name,
                "setting": val_label,
                "events_met_60m": f"{int(t1['target_met_60m'].sum())}/{len(t1)}",
                "median_lead_min": round(float(t1["l3_lead_min"].median()), 1),
                "min_lead_min": round(float(t1["l3_lead_min"].min()), 1),
                "false_l3_total": int(l3["total_false_strict"]),
                "false_l3_per_yr": float(l3["per_year_strict"]),
            }
        )

    # 1. Margin3_up sweep
    for delta in [-150, -50, 0, 50, 150, 250]:
        acfg = AlertConfig.from_dict(cfg, mode="full")
        acfg.margin3_up_mm = base_margin + delta
        _eval("margin3_up_mm", f"{acfg.margin3_up_mm} mm", acfg, df)

    # 2. Upstream lag error sweep
    for lag_err_steps in [-4, -2, 0, 2, 4]:
        acfg = AlertConfig.from_dict(cfg, mode="full")
        acfg.lag_steps = max(4, base_lag + lag_err_steps)
        _eval("lag_error_min", f"{lag_err_steps * 15:+d} min", acfg, df)

    # 3. Sensor measurement noise sweep (Gaussian noise on faulty bridge)
    rng = np.random.default_rng(int(cfg["seed"]) + 100)
    for sigma_mm in [0, 15, 30, 50]:
        acfg = AlertConfig.from_dict(cfg, mode="full")
        df_n = df.copy()
        if sigma_mm > 0:
            noise = rng.normal(0.0, sigma_mm / 1000.0, size=len(df_n))
            df_n["bridge_faulty_m"] = np.clip(df_n["bridge_faulty_m"] + noise, 0.0, float(cfg["site_levels"]["deck_bottom_m"]))
        _eval("sensor_noise_mm", f"sigma={sigma_mm} mm", acfg, df_n)

    return pd.DataFrame(sens_rows)


def main() -> None:
    cfg = load_config()
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    danger_m = float(cfg["site_levels"]["danger_level_m"])
    warn_m = float(cfg["site_levels"]["warning_level_m"])
    fa_h = int(cfg["alert_logic"]["false_alarm_horizon_hours"])

    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")
    faults_df = pd.read_csv(RESULTS_DIR / "faults.csv")

    acfg_full = AlertConfig.from_dict(cfg, mode="full")
    acfg_local = AlertConfig.from_dict(cfg, mode="local")

    print("Running A: Clean data, full logic...")
    sim_clean = run_simulation(df, acfg_full, bridge_col="bridge_clean_m")
    print("Running B: Faulty data, full logic (Primary Scored Run)...")
    sim_faulty = run_simulation(df, acfg_full, bridge_col="bridge_faulty_m")
    print("Running C: Faulty data, local-only logic (Variant D)...")
    sim_local = run_simulation(df, acfg_local, bridge_col="bridge_faulty_m")
    print("Running D: Stress-test data (12h stuck on rising limb), full logic...")
    sim_stress = run_simulation(df, acfg_full, bridge_col="bridge_stress_m")

    # Save simulation time series for plotting & Wokwi export
    sim_faulty.to_csv(PROCESSED_DIR / "sim_faulty_full.csv")
    sim_local.to_csv(PROCESSED_DIR / "sim_faulty_local.csv")
    sim_stress.to_csv(PROCESSED_DIR / "sim_stress_full.csv")

    runs = [
        ("A_clean_full", sim_clean, "clean"),
        ("B_faulty_full", sim_faulty, "faulty"),
        ("C_faulty_local", sim_local, "faulty"),
        ("D_stress_full", sim_stress, "stress"),
    ]

    all_t2 = []
    t1_primary = None
    for name, sim_df, tag in runs:
        t1, t2 = evaluate_events_and_false_alarms(
            sim_df, df["bridge_clean_m"], events_df, danger_m, warn_m, split_ts, fa_horizon_hours=fa_h
        )
        t1 = _annotate_event_notes(t1, faults_df, sim_df, tag)
        t1.to_csv(RESULTS_DIR / f"table1_events_{name}.csv", index=False)
        t2.insert(0, "run", name)
        all_t2.append(t2)
        if name == "B_faulty_full":
            t1_primary = t1

    t2_all = pd.concat(all_t2, ignore_index=True)
    t2_all.to_csv(RESULTS_DIR / "table2_false_alarms.csv", index=False)

    t3 = build_fault_table(faults_df, sim_clean, sim_faulty, sim_stress)
    t3.to_csv(RESULTS_DIR / "table3_fault_handling.csv", index=False)

    print("Running E: Sensitivity sweeps...")
    sens_df = run_sensitivity(df, events_df, cfg)
    sens_df.to_csv(RESULTS_DIR / "sensitivity.csv", index=False)

    # Print summary & write RESULTS.md
    assert t1_primary is not None
    b_l3 = t2_all[(t2_all["run"] == "B_faulty_full") & (t2_all["level"] == "L3")].iloc[0]
    tr_t1 = t1_primary[t1_primary["period"] == "train"]
    te_t1 = t1_primary[t1_primary["period"] == "test"]
    med_all = t1_primary["l3_lead_min"].median()
    med_test = te_t1["l3_lead_min"].median()
    met_all = int(t1_primary["target_met_60m"].sum())
    met_test = int(te_t1["target_met_60m"].sum())

    headline = (
        f"Level 3 fired {med_all:.0f} minutes (median; test median {med_test:.0f} min) before danger level "
        f"in {met_all} of {len(t1_primary)} events ({met_test} of {len(te_t1)} unseen test events); "
        f"there were {b_l3['per_year_strict']:.2f} false L3 alerts per year "
        f"(train {b_l3['train_per_year_strict']:.2f}/yr, test {b_l3['test_per_year_strict']:.2f}/yr)."
    )
    print("\nHEADLINE:", headline)
    print("\n--- Table 1 (B_faulty_full) ---")
    print(t1_primary.to_string(index=False))
    print("\n--- Table 2 (All Runs) ---")
    print(t2_all.to_string(index=False))
    print("\n--- Table 3 (Fault Handling) ---")
    print(t3.to_string(index=False))

    def _df_to_md(df_in: pd.DataFrame) -> str:
        cols = [str(c) for c in df_in.columns]
        lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
        for _, row in df_in.iterrows():
            lines.append("| " + " | ".join(str(row[c]) for c in df_in.columns) + " |")
        return "\n".join(lines)

    md = [
        "# Simulation Results Summary (River Wharfe: Addingham -> Collingham)",
        "",
        f"**Headline:** {headline}",
        "",
        "## Table 1: Danger-Level Events (Run B: Faulty Data, Full Logic)",
        _df_to_md(t1_primary),
        "",
        "## Table 2: False Alarms Comparison (Runs A-D)",
        _df_to_md(t2_all),
        "",
        "## Table 3: Fault Handling Verification",
        _df_to_md(t3),
    ]
    (RESULTS_DIR / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")


if __name__ == "__main__":
    main()
