"""Simulation runner and evaluation metrics (lead time, false alarms, fault handling)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from alert_logic import AlertConfig, AlertState, step_alert_logic


def run_simulation(df: pd.DataFrame, acfg: AlertConfig, bridge_col: str = "bridge_faulty_m") -> pd.DataFrame:
    """Run step-by-step integer-mm simulation over a DataFrame."""
    rain_6h_mm = df["bridge_precip_mm_h"].fillna(0.0).rolling(24, min_periods=1).sum() / 4.0

    b_vals = df[bridge_col].to_numpy()
    u_vals = df["upstream_m"].to_numpy()
    r_vals = rain_6h_mm.to_numpy()

    st = AlertState()
    n = len(df)
    states = np.zeros(n, dtype=int)
    healths: list[str] = []
    faults = np.zeros(n, dtype=bool)
    b_clean = np.zeros(n, dtype=int)
    b_eff = np.zeros(n, dtype=int)
    pred_up = np.zeros(n, dtype=int)
    rate1 = np.zeros(n, dtype=int)

    for i in range(n):
        rb = -1 if np.isnan(b_vals[i]) else int(round(float(b_vals[i]) * 1000))
        ru = -1 if np.isnan(u_vals[i]) else int(round(float(u_vals[i]) * 1000))
        r6 = int(round(float(r_vals[i]) * 10))
        out = step_alert_logic(st, acfg, rb, ru, r6)
        states[i] = out.state
        healths.append(out.health)
        faults[i] = out.device_fault
        b_clean[i] = out.b_clean_mm
        b_eff[i] = out.b_eff_mm
        pred_up[i] = out.pred_up_mm
        rate1[i] = out.rate1_mm_h

    return pd.DataFrame(
        {
            "state": states,
            "health": healths,
            "device_fault": faults,
            "b_clean_m": np.where(b_clean >= 0, b_clean / 1000.0, np.nan),
            "b_eff_m": b_eff / 1000.0,
            "pred_up_m": np.where(pred_up >= 0, pred_up / 1000.0, np.nan),
            "rate1_m_h": rate1 / 1000.0,
        },
        index=df.index,
    )


def extract_episodes(state_series: pd.Series, min_level: int) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Return continuous [start, end] intervals where state >= min_level."""
    active = (state_series >= min_level).to_numpy()
    idx = state_series.index
    eps: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    in_ep = False
    start_ts = idx[0]
    for i, val in enumerate(active):
        if val and not in_ep:
            start_ts = idx[i]
            in_ep = True
        elif not val and in_ep:
            eps.append((start_ts, idx[i - 1]))
            in_ep = False
    if in_ep:
        eps.append((start_ts, idx[-1]))
    return eps


def evaluate_events_and_false_alarms(
    sim_df: pd.DataFrame,
    clean_bridge: pd.Series,
    events_df: pd.DataFrame,
    danger_m: float,
    warn_m: float,
    split_ts: pd.Timestamp,
    fa_horizon_hours: int = 12,
    lenient_margin_m: float = 0.30,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute Table 1 (per-event lead time) and Table 2 (false alarms per level)."""
    ep_l1 = extract_episodes(sim_df["state"], 1)
    ep_l2 = extract_episodes(sim_df["state"], 2)
    ep_l3 = extract_episodes(sim_df["state"], 3)

    def _lead_for_crossing(eps: list[tuple[pd.Timestamp, pd.Timestamp]], cross_ts: pd.Timestamp) -> tuple[pd.Timestamp | None, float]:
        # Episode already active at or before crossing
        for s, e in eps:
            if s <= cross_ts <= e + pd.Timedelta(minutes=15):
                return s, (cross_ts - s).total_seconds() / 60.0
        # Check if an episode started shortly after crossing (miss)
        for s, e in eps:
            if cross_ts < s <= cross_ts + pd.Timedelta(hours=6):
                return s, (cross_ts - s).total_seconds() / 60.0
        return None, float("nan")

    ev_rows = []
    for _, ev in events_df.iterrows():
        ct = pd.Timestamp(ev["crossing_time"])
        t1, _ = _lead_for_crossing(ep_l1, ct)
        t2, _ = _lead_for_crossing(ep_l2, ct)
        t3, lead3 = _lead_for_crossing(ep_l3, ct)
        ev_rows.append(
            {
                "event_id": int(ev["event_id"]),
                "period": ev["period"],
                "crossing_time": ev["crossing_time"],
                "peak_m": float(ev["peak_m"]),
                "l1_time": t1.isoformat() if t1 is not None else "MISS",
                "l2_time": t2.isoformat() if t2 is not None else "MISS",
                "l3_time": t3.isoformat() if t3 is not None else "MISS",
                "l3_lead_min": round(lead3, 1) if not np.isnan(lead3) else np.nan,
                "target_met_60m": bool(not np.isnan(lead3) and lead3 >= 60.0),
            }
        )
    table1 = pd.DataFrame(ev_rows)

    # False alarm evaluation per level
    horizon = pd.Timedelta(hours=fa_horizon_hours)
    train_years = max(0.0, (min(sim_df.index[-1] + pd.Timedelta(minutes=15), split_ts) - sim_df.index[0]).total_seconds() / (365.25 * 86400))
    test_years = max(0.0, (sim_df.index[-1] + pd.Timedelta(minutes=15) - max(sim_df.index[0], split_ts)).total_seconds() / (365.25 * 86400))
    total_years = max(1e-6, train_years + test_years)

    fa_rows = []
    level_specs = [
        ("L1", ep_l1, warn_m - 0.50, warn_m - 0.80),
        ("L2", ep_l2, warn_m, warn_m - 0.30),
        ("L3", ep_l3, danger_m, danger_m - lenient_margin_m),
    ]
    for lvl_name, eps, strict_thr, lenient_thr in level_specs:
        tr_strict = te_strict = tr_lenient = te_lenient = 0
        for s, e in eps:
            win_end = max(e, s + horizon)
            max_clean = float(clean_bridge.loc[s:win_end].max())
            is_fa_strict = np.isnan(max_clean) or (max_clean < strict_thr)
            is_fa_lenient = np.isnan(max_clean) or (max_clean < lenient_thr)
            in_train = s < split_ts
            if is_fa_strict:
                if in_train:
                    tr_strict += 1
                else:
                    te_strict += 1
            if is_fa_lenient:
                if in_train:
                    tr_lenient += 1
                else:
                    te_lenient += 1

        tot_strict = tr_strict + te_strict
        tot_lenient = tr_lenient + te_lenient
        fa_rows.append(
            {
                "level": lvl_name,
                "episodes_total": len(eps),
                "train_false_strict": tr_strict,
                "test_false_strict": te_strict,
                "total_false_strict": tot_strict,
                "per_year_strict": round(tot_strict / total_years, 2),
                "train_per_year_strict": round(tr_strict / train_years, 2) if train_years > 0 else 0.0,
                "test_per_year_strict": round(te_strict / test_years, 2) if test_years > 0 else 0.0,
                "total_false_lenient": tot_lenient,
                "per_year_lenient": round(tot_lenient / total_years, 2),
            }
        )
    table2 = pd.DataFrame(fa_rows)
    return table1, table2
