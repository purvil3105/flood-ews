"""Grid-search alert-logic thresholds strictly on the 2021-2023 training split.

Locks the selected parameters into config.yaml BEFORE touching the 2024-2025 test split.
Also saves results/tuning_sweep_train.csv for the Phase 4 trade-off curve.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
import pandas as pd

from alert_logic import AlertConfig
from evaluate import evaluate_events_and_false_alarms, run_simulation
from utils import PROJECT_ROOT, load_config, save_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def fit_virtual_sensor_train(train_df: pd.DataFrame, lag_steps: int) -> tuple[int, int]:
    """Fit bridge(t) = a * upstream(t - lag) + b on the training split only."""
    u_sh = train_df["upstream_m"].shift(lag_steps)
    b = train_df["bridge_clean_m"]
    m = u_sh.notna() & b.notna()
    slope, intercept = np.polyfit(u_sh[m], b[m], 1)
    return int(round(slope * 1000)), int(round(intercept * 1000))


def main() -> None:
    cfg = load_config()
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")

    train_df = df[df.index < split_ts].copy()
    train_events = events_df[events_df["period"] == "train"].copy()

    lag_steps = int(cfg["stations"]["measured_lag_minutes"]) // 15
    vs_slope_milli, vs_intercept_mm = fit_virtual_sensor_train(train_df, lag_steps)
    print(f"Fitted train-only virtual sensor: slope_milli={vs_slope_milli}, intercept_mm={vs_intercept_mm}")

    danger_m = float(cfg["site_levels"]["danger_level_m"])
    warn_m = float(cfg["site_levels"]["warning_level_m"])
    fa_h = int(cfg["alert_logic"]["false_alarm_horizon_hours"])

    grid = list(
        itertools.product(
            [6, 8, 10, 12],          # pred_horizon_steps (90, 120, 150, 180 min)
            [0, 100, 200, 300, 400], # margin3_up_mm
            [450, 650],              # m3_rate_mm
            [300, 400, 500],         # rr3_mm_h
            [100, 200],              # m3_direct_mm
        )
    )
    print(f"Running grid search over {len(grid)} combinations on {len(train_events)} train events (2021-2023)...")

    rows: list[dict[str, Any]] = []
    for pred_h, m_up, m3_rate, rr3, m3_dir in grid:
        acfg = AlertConfig.from_dict(cfg, mode="full")
        acfg.vs_slope_milli = vs_slope_milli
        acfg.vs_intercept_mm = vs_intercept_mm
        acfg.pred_horizon_steps = pred_h
        acfg.margin3_up_mm = m_up
        acfg.m3_rate_mm = m3_rate
        acfg.rr3_mm_h = rr3
        acfg.m3_direct_mm = m3_dir

        sim_tr = run_simulation(train_df, acfg, bridge_col="bridge_faulty_m")
        t1, t2 = evaluate_events_and_false_alarms(
            sim_tr, train_df["bridge_clean_m"], train_events, danger_m, warn_m, split_ts, fa_horizon_hours=fa_h
        )
        l3_row = t2[t2["level"] == "L3"].iloc[0]
        hits_60 = int(t1["target_met_60m"].sum())
        misses = int(t1["l3_lead_min"].isna().sum() + (t1["l3_lead_min"] < 0).sum())
        med_lead = float(t1["l3_lead_min"].median()) if t1["l3_lead_min"].notna().any() else -999.0
        min_lead = float(t1["l3_lead_min"].min()) if t1["l3_lead_min"].notna().any() else -999.0
        fa_yr = float(l3_row["train_per_year_strict"])
        fa_cnt = int(l3_row["train_false_strict"])

        rows.append(
            {
                "pred_horizon_steps": pred_h,
                "pred_horizon_min": pred_h * 15,
                "margin3_up_mm": m_up,
                "m3_rate_mm": m3_rate,
                "rr3_mm_h": rr3,
                "m3_direct_mm": m3_dir,
                "hits_60m": hits_60,
                "total_train_events": len(train_events),
                "misses": misses,
                "median_lead_min": round(med_lead, 1),
                "min_lead_min": round(min_lead, 1),
                "train_false_l3": fa_cnt,
                "train_false_l3_per_yr": fa_yr,
            }
        )

    sweep_df = pd.DataFrame(rows)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    sweep_df.to_csv(RESULTS_DIR / "tuning_sweep_train.csv", index=False)

    # Select best operating point strictly under <= 1.35 false L3/yr on train (headroom below 2.0)
    feasible = sweep_df[sweep_df["train_false_l3_per_yr"] <= 1.35].copy()
    if feasible.empty:
        feasible = sweep_df[sweep_df["train_false_l3_per_yr"] <= 2.0].copy()
    feasible = feasible.sort_values(
        by=["hits_60m", "train_false_l3_per_yr", "min_lead_min", "median_lead_min"],
        ascending=[False, True, False, False],
    )
    print("\nTop 10 feasible operating points on TRAIN (2021-2023):")
    print(feasible.head(10).to_string(index=False))

    best = feasible.iloc[0]
    params = {
        "pred_horizon_steps": int(best["pred_horizon_steps"]),
        "margin3_up_mm": int(best["margin3_up_mm"]),
        "m3_rate_mm": int(best["m3_rate_mm"]),
        "rr3_mm_h": int(best["rr3_mm_h"]),
        "m3_direct_mm": int(best["m3_direct_mm"]),
        "margin3_fault_mm": int(best["margin3_up_mm"]) + 150,
        "vs_slope_milli": vs_slope_milli,
        "vs_intercept_mm": vs_intercept_mm,
        "vs_fault_margin_mm": 200,
        "max_step_mm": 600,
        "silent_samples": 2,
        "stuck_fast_samples": 12,
        "stuck_abs_samples": 32,
        "stuck_up_chg_mm": 100,
        "stuck_high_stage_mm": 900,
        "rain_6h_l1_tenth_mm": 100,
        "urate1_l1_mm_h": 150,
        "rate1_l1_mm_h": 200,
        "m1_warn_margin_mm": 600,
        "m2_up_margin_mm": 250,
        "m2_rate_margin_mm": 500,
        "rr2_mm_h": 300,
        "ur2_mm_h": 300,
        "u_warn_mm": 1200,
        "clear_margin3_mm": 300,
        "clear_margin2_mm": 300,
        "clear_margin1_mm": 500,
        "clear_max_rate_mm_h": 100,
    }
    cfg["alert_logic"]["params"] = params
    save_config(cfg)
    print("\nFrozen tuned parameters into config.yaml.")


if __name__ == "__main__":
    main()
