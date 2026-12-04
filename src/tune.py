"""Train-only tuning (2021-2023). Nothing from the 2024-2025 test split is read here.

Steps
1. Fit the virtual sensor: a monotone piecewise-linear MEDIAN transfer bridge(t) = f(upstream(t - lag))
   (unbiased at every flow, unlike the v1 straight line, which under-predicted flood levels by ~0.6 m),
   plus a conservative margin = P90 of the high-flow residual, added only when the virtual sensor
   stands in for a failed bridge sensor.
2. L3 grid search. L3 episodes do not depend on any L1/L2 parameter, so L3 is tuned first.
   Objective: most train events with L3 lead >= 60 min, subject to <= MAX_FALSE_L3_PER_YR
   (half the allowed 2/yr: three train years is a small sample, so leave headroom).
3. L2 grid search. Objective: fewest false L2 per year such that L2 leads the danger crossing
   by >= 120 min in >= 90 % of train events (patrol needs time to get there before closure).
4. L1 grid search. Objective: fewest false L1 per year such that L1 leads by >= 180 min in
   >= 90 % of train events (engineer looks at the readings before the patrol is called).
5. Freeze the chosen values into config.yaml. Hand-set parameters (data handling, hysteresis)
   are read from config and left as they are.
"""

from __future__ import annotations

import itertools
import os
from multiprocessing import Pool
from typing import Any

import numpy as np
import pandas as pd

from alert_logic import AlertConfig
from evaluate import evaluate_events_and_false_alarms, run_simulation
from utils import PROJECT_ROOT, load_config, save_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"
MAX_FALSE_L3_PER_YR = 1.0
VS_QUANTILE = 0.50          # transfer curve: median bridge level per upstream knot
VS_MARGIN_QUANTILE = 0.90   # fallback margin: P90 of the residual at flows above warning

_G: dict[str, Any] = {}


def fit_virtual_sensor_train(train_df: pd.DataFrame, lag_steps: int, q: float = VS_QUANTILE) -> tuple[list[int], list[int]]:
    """Upper-quantile bridge level at upstream knots (window +/-0.1 m), made monotone."""
    u = train_df["upstream_m"].shift(lag_steps)
    b = train_df["bridge_clean_m"]
    m = u.notna() & b.notna()
    u, b = u[m].to_numpy(), b[m].to_numpy()
    knots = [round(float(np.quantile(u, 0.01)), 2)] + [k / 10 for k in range(4, 40, 2)]
    us, bs = [], []
    for k in knots:
        sel = np.abs(u - k) <= 0.10
        if sel.sum() >= 30 and k <= u.max():
            us.append(int(round(k * 1000)))
            bs.append(int(round(float(np.quantile(b[sel], q)) * 1000)))
    bs = list(np.maximum.accumulate(bs))
    # keep strictly increasing u and non-decreasing b (needed for exact integer parity)
    return us, [int(v) for v in bs]


def fit_fault_margin(train_df: pd.DataFrame, lag_steps: int, vs_u, vs_b, warn_m: float) -> int:
    """P90 of (true bridge - transfer estimate) when the bridge is above warning level (mm, >= 0)."""
    from alert_logic import AlertConfig, vs_transfer
    probe = AlertConfig(warning_level_mm=0, danger_level_mm=0, deck_bottom_mm=0, vs_u_mm=tuple(vs_u), vs_b_mm=tuple(vs_b))
    u = train_df["upstream_m"].shift(lag_steps)
    b = train_df["bridge_clean_m"]
    m = u.notna() & b.notna() & (b >= warn_m)
    est = np.array([vs_transfer(probe, int(round(v * 1000))) for v in u[m]]) / 1000.0
    res = b[m].to_numpy() - est
    return max(0, int(round(float(np.quantile(res, VS_MARGIN_QUANTILE)) * 1000 / 50.0)) * 50)


def _init(train_df, train_events, cfg, vs_u, vs_b):
    _G.update(df=train_df, ev=train_events, cfg=cfg, vs_u=vs_u, vs_b=vs_b)


def _eval(overrides: dict[str, int]) -> dict[str, Any]:
    cfg = _G["cfg"]
    acfg = AlertConfig.from_dict(cfg, mode="full")
    acfg.vs_u_mm, acfg.vs_b_mm = tuple(_G["vs_u"]), tuple(_G["vs_b"])
    for k, v in overrides.items():
        setattr(acfg, k, v)
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    sim = run_simulation(_G["df"], acfg, bridge_col="bridge_faulty_m")
    t1, t2 = evaluate_events_and_false_alarms(
        sim, _G["df"]["bridge_clean_m"], _G["ev"], float(cfg["site_levels"]["danger_level_m"]),
        float(cfg["site_levels"]["warning_level_m"]), split_ts,
        fa_horizon_hours=int(cfg["alert_logic"]["false_alarm_horizon_hours"]))
    row: dict[str, Any] = dict(overrides)
    n = len(t1)
    for lvl, col, need in (("L1", "l1_lead_min", 180), ("L2", "l2_lead_min", 120), ("L3", "l3_lead_min", 60)):
        r = t2[t2["level"] == lvl].iloc[0]
        lead = t1[col]
        row[f"{lvl}_false_per_yr"] = float(r["train_per_year_strict"])
        row[f"{lvl}_false"] = int(r["train_false_strict"])
        row[f"{lvl}_hits"] = int((lead >= need).sum())
        row[f"{lvl}_median_lead"] = round(float(lead.median()), 1) if lead.notna().any() else -999.0
        row[f"{lvl}_min_lead"] = round(float(lead.min()), 1) if lead.notna().any() else -999.0
    row["n_events"] = n
    return row


def _grid(keys: list[str], values: list[list[int]], fixed: dict[str, int]) -> list[dict[str, int]]:
    return [{**fixed, **dict(zip(keys, combo))} for combo in itertools.product(*values)]


def main() -> None:
    cfg = load_config()
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")
    train_df = df[df.index < split_ts].copy()
    train_events = events_df[events_df["period"] == "train"].copy()
    lag_steps = int(cfg["stations"]["measured_lag_minutes"]) // 15

    vs_u, vs_b = fit_virtual_sensor_train(train_df, lag_steps)
    vs_margin = fit_fault_margin(train_df, lag_steps, vs_u, vs_b, float(cfg["site_levels"]["warning_level_m"]))
    cfg["alert_logic"]["params"]["vs_fault_margin_mm"] = vs_margin
    print(f"Train-only virtual sensor (median transfer), knots:")
    for a, b in zip(vs_u, vs_b):
        print(f"  upstream {a:5d} mm -> bridge {b:5d} mm")
    print(f"Fallback margin (P90 high-flow residual, rounded to 50 mm): {vs_margin} mm")

    procs = max(1, (os.cpu_count() or 2) - 1)
    pool = Pool(procs, initializer=_init, initargs=(train_df, train_events, cfg, vs_u, vs_b))

    # --- Stage 1: L3 -------------------------------------------------------------------------
    g3 = _grid(["pred_horizon_steps", "margin3_up_mm", "m3_rate_mm", "rr3_mm_h", "m3_direct_mm"],
               [[6, 8, 10, 12], [-200, -100, 0, 100, 200, 300], [450, 650], [300, 400], [100, 200]], {})
    print(f"Stage 1 (L3): {len(g3)} combinations on {len(train_events)} train events, {procs} workers...")
    s3 = pd.DataFrame(pool.map(_eval, g3))
    s3.to_csv(RESULTS_DIR / "tuning_sweep_train.csv", index=False)
    feas = s3[s3["L3_false_per_yr"] <= MAX_FALSE_L3_PER_YR]
    if feas.empty:
        feas = s3[s3["L3_false_per_yr"] <= 2.0]
    best3 = feas.sort_values(["L3_hits", "L3_false_per_yr", "L3_min_lead", "L3_median_lead"],
                             ascending=[False, True, False, False]).iloc[0]
    l3_keys = ["pred_horizon_steps", "margin3_up_mm", "m3_rate_mm", "rr3_mm_h", "m3_direct_mm"]
    fixed = {k: int(best3[k]) for k in l3_keys}
    fixed["margin3_fault_mm"] = fixed["margin3_up_mm"] + 150
    print("  chosen L3:", fixed, f"-> hits {best3['L3_hits']}/{best3['n_events']}, false {best3['L3_false_per_yr']}/yr")

    # --- Stage 2: L2 -------------------------------------------------------------------------
    g2 = _grid(["m2_up_margin_mm", "m2_rate_margin_mm", "rr2_mm_h", "ur2_mm_h"],
               [[0, 250, 500], [300, 500], [200, 300], [300, 400]], fixed)
    print(f"Stage 2 (L2): {len(g2)} combinations...")
    s2 = pd.DataFrame(pool.map(_eval, g2))
    s2.to_csv(RESULTS_DIR / "tuning_sweep_train_L2.csv", index=False)
    need2 = int(np.ceil(0.9 * len(train_events)))
    feas2 = s2[s2["L2_hits"] >= need2]
    feas2 = feas2 if not feas2.empty else s2.sort_values("L2_hits", ascending=False).head(5)
    best2 = feas2.sort_values(["L2_false_per_yr", "L2_median_lead"], ascending=[True, False]).iloc[0]
    for k in ["m2_up_margin_mm", "m2_rate_margin_mm", "rr2_mm_h", "ur2_mm_h"]:
        fixed[k] = int(best2[k])
    print("  chosen L2:", {k: fixed[k] for k in ["m2_up_margin_mm", "m2_rate_margin_mm", "rr2_mm_h", "ur2_mm_h"]},
          f"-> L2 lead>=120 in {best2['L2_hits']}/{best2['n_events']}, false L2 {best2['L2_false_per_yr']}/yr")

    # --- Stage 3: L1 -------------------------------------------------------------------------
    g1 = _grid(["rain_6h_l1_tenth_mm", "urate1_l1_mm_h", "rate1_l1_mm_h", "m1_warn_margin_mm"],
               [[100, 150, 200, 300], [150, 250], [150, 250], [400, 600]], fixed)
    print(f"Stage 3 (L1): {len(g1)} combinations...")
    s1 = pd.DataFrame(pool.map(_eval, g1))
    pool.close()
    s1.to_csv(RESULTS_DIR / "tuning_sweep_train_L1.csv", index=False)
    feas1 = s1[s1["L1_hits"] >= need2]
    feas1 = feas1 if not feas1.empty else s1.sort_values("L1_hits", ascending=False).head(5)
    best1 = feas1.sort_values(["L1_false_per_yr", "L1_median_lead"], ascending=[True, False]).iloc[0]
    for k in ["rain_6h_l1_tenth_mm", "urate1_l1_mm_h", "rate1_l1_mm_h", "m1_warn_margin_mm"]:
        fixed[k] = int(best1[k])
    print("  chosen L1:", {k: fixed[k] for k in ["rain_6h_l1_tenth_mm", "urate1_l1_mm_h", "rate1_l1_mm_h", "m1_warn_margin_mm"]},
          f"-> L1 lead>=180 in {best1['L1_hits']}/{best1['n_events']}, false L1 {best1['L1_false_per_yr']}/yr")

    params = cfg["alert_logic"]["params"]
    params.update(fixed)
    params["vs_u_mm"] = vs_u
    params["vs_b_mm"] = vs_b
    cfg["alert_logic"]["tuning"] = {
        "split": "train = before " + cfg["data"]["split_date"] + " only",
        "max_false_l3_per_yr_train": MAX_FALSE_L3_PER_YR,
        "virtual_sensor_quantile": VS_QUANTILE,
        "fault_margin_quantile": VS_MARGIN_QUANTILE,
        "l2_objective": "min false L2/yr s.t. L2 lead >= 120 min in >= 90% train events",
        "l1_objective": "min false L1/yr s.t. L1 lead >= 180 min in >= 90% train events",
    }
    save_config(cfg)
    print("\nFrozen tuned parameters into config.yaml.")


if __name__ == "__main__":
    main()
