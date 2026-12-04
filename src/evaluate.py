"""Simulation runner and evaluation metrics (lead time, false alarms, durations, device faults)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from alert_logic import BELOW_RANGE, NO_DATA, AlertConfig, AlertState, step_alert_logic


def sensor_codes(values_m: np.ndarray, floor_mm: int) -> np.ndarray:
    """Convert a bridge sensor series (m, NaN = no data) into raw integer codes for the logic."""
    out = np.full(len(values_m), NO_DATA, dtype=np.int64)
    ok = ~np.isnan(values_m)
    mm = np.zeros(len(values_m), dtype=np.int64)
    mm[ok] = np.round(values_m[ok] * 1000.0).astype(np.int64)
    out[ok] = mm[ok]
    out[ok & (mm < floor_mm)] = BELOW_RANGE
    return out


def rain6_tenth_mm(df: pd.DataFrame) -> np.ndarray:
    """Rolling 6-h rainfall (tenths of mm). Hourly mm/h values are forward-filled onto the
    15-min grid, so each 15-min sample carries mm/h / 4 of rain."""
    r6 = df["bridge_precip_mm_h"].fillna(0.0).rolling(24, min_periods=1).sum() / 4.0
    return np.round(r6.to_numpy() * 10).astype(np.int64)


def run_simulation(df: pd.DataFrame, acfg: AlertConfig, bridge_col: str = "bridge_faulty_m") -> pd.DataFrame:
    """Run the integer-mm state machine step by step over a DataFrame."""
    b_codes = sensor_codes(df[bridge_col].to_numpy(dtype=float), acfg.sensor_floor_mm)
    u_vals = df["upstream_m"].to_numpy(dtype=float)
    u_codes = np.where(np.isnan(u_vals), -1, np.round(np.nan_to_num(u_vals) * 1000.0)).astype(np.int64)
    r_vals = rain6_tenth_mm(df)

    st = AlertState()
    n = len(df)
    states = np.zeros(n, dtype=np.int8)
    healths: list[str] = [""] * n
    up_h: list[str] = [""] * n
    blind = np.zeros(n, dtype=bool)
    b_eff = np.zeros(n, dtype=np.int64)
    pred_up = np.zeros(n, dtype=np.int64)
    rate1 = np.zeros(n, dtype=np.int64)
    for i in range(n):
        out = step_alert_logic(st, acfg, int(b_codes[i]), int(u_codes[i]), int(r_vals[i]))
        states[i] = out.state
        healths[i] = out.health
        up_h[i] = out.up_health
        blind[i] = out.blind
        b_eff[i] = out.b_eff_mm
        pred_up[i] = out.pred_up_mm
        rate1[i] = out.rate1_mm_h

    return pd.DataFrame(
        {
            "state": states,
            "health": healths,
            "up_health": up_h,
            "blind": blind,
            "b_eff_m": b_eff / 1000.0,
            "pred_up_m": np.where(pred_up >= 0, pred_up / 1000.0, np.nan),
            "rate1_m_h": rate1 / 1000.0,
        },
        index=df.index,
    )


def extract_episodes(state_series: pd.Series, min_level: int) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Continuous [start, end] intervals where state >= min_level."""
    active = (state_series >= min_level).to_numpy()
    idx = state_series.index
    if not active.any():
        return []
    d = np.diff(np.concatenate([[0], active.astype(np.int8), [0]]))
    starts = np.where(d == 1)[0]
    ends = np.where(d == -1)[0] - 1
    return [(idx[s], idx[e]) for s, e in zip(starts, ends)]


def _episode_for_crossing(eps, cross_ts):
    """Episode active at (or ending just before) the crossing; else one starting within 6 h after (a miss)."""
    for s, e in eps:
        if s <= cross_ts <= e + pd.Timedelta(minutes=15):
            return s, (cross_ts - s).total_seconds() / 60.0
    for s, _ in eps:
        if cross_ts < s <= cross_ts + pd.Timedelta(hours=6):
            return s, (cross_ts - s).total_seconds() / 60.0
    return None, float("nan")


def period_years(index: pd.DatetimeIndex, split_ts: pd.Timestamp) -> tuple[float, float]:
    end = index[-1] + pd.Timedelta(minutes=15)
    yr = 365.25 * 86400
    tr = max(0.0, (min(end, split_ts) - index[0]).total_seconds() / yr)
    te = max(0.0, (end - max(index[0], split_ts)).total_seconds() / yr)
    return tr, te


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
    """Table 1 (per-event lead times) and Table 2 (false alarms + durations per level).

    False alarm (strict): an episode of that level where the TRUE river (clean gauge) does not
    reach the level of concern within max(episode end, start + horizon):
      L1 -> warning - 0.5 m, L2 -> warning, L3 -> danger.
    Lenient: also not within 0.3 m of it.
    """
    eps = {lvl: extract_episodes(sim_df["state"], lvl) for lvl in (1, 2, 3)}

    ev_rows = []
    for _, ev in events_df.iterrows():
        ct = pd.Timestamp(ev["crossing_time"])
        t1, lead1 = _episode_for_crossing(eps[1], ct)
        t2, lead2 = _episode_for_crossing(eps[2], ct)
        t3, lead3 = _episode_for_crossing(eps[3], ct)
        ev_rows.append(
            {
                "event_id": int(ev["event_id"]),
                "period": ev["period"],
                "crossing_time": ev["crossing_time"],
                "peak_m": float(ev["peak_m"]),
                "l1_time": t1.isoformat() if t1 is not None else "MISS",
                "l2_time": t2.isoformat() if t2 is not None else "MISS",
                "l3_time": t3.isoformat() if t3 is not None else "MISS",
                "l1_lead_min": round(lead1, 1) if not np.isnan(lead1) else np.nan,
                "l2_lead_min": round(lead2, 1) if not np.isnan(lead2) else np.nan,
                "l3_lead_min": round(lead3, 1) if not np.isnan(lead3) else np.nan,
                "target_met_60m": bool(not np.isnan(lead3) and lead3 >= 60.0),
            }
        )
    table1 = pd.DataFrame(ev_rows)

    horizon = pd.Timedelta(hours=fa_horizon_hours)
    tr_y, te_y = period_years(sim_df.index, split_ts)
    tot_y = max(1e-6, tr_y + te_y)
    cb = clean_bridge.to_numpy()
    idx = clean_bridge.index

    fa_rows = []
    specs = [("L1", 1, warn_m - 0.50), ("L2", 2, warn_m), ("L3", 3, danger_m)]
    for name, lvl, thr in specs:
        tr_s = te_s = tr_l = te_l = 0
        durs = []
        for s, e in eps[lvl]:
            durs.append((e - s).total_seconds() / 3600.0 + 0.25)
            i0 = idx.searchsorted(s)
            i1 = idx.searchsorted(max(e, s + horizon), side="right")
            seg = cb[i0:i1]
            mx = np.nanmax(seg) if np.isfinite(seg).any() else np.nan
            strict = np.isnan(mx) or mx < thr
            lenient = np.isnan(mx) or mx < thr - lenient_margin_m
            train = s < split_ts
            tr_s += strict and train
            te_s += strict and not train
            tr_l += lenient and train
            te_l += lenient and not train
        durs_a = np.array(durs) if durs else np.array([0.0])
        fa_rows.append(
            {
                "level": name,
                "episodes_total": len(eps[lvl]),
                "train_false_strict": int(tr_s),
                "test_false_strict": int(te_s),
                "total_false_strict": int(tr_s + te_s),
                "per_year_strict": round((tr_s + te_s) / tot_y, 2),
                "train_per_year_strict": round(tr_s / tr_y, 2) if tr_y > 0 else 0.0,
                "test_per_year_strict": round(te_s / te_y, 2) if te_y > 0 else 0.0,
                "total_false_lenient": int(tr_l + te_l),
                "per_year_lenient": round((tr_l + te_l) / tot_y, 2),
                "median_episode_h": round(float(np.median(durs_a)), 1),
                "max_episode_h": round(float(durs_a.max()), 1),
                "hours_per_year": round(float(durs_a.sum()) / tot_y, 0) if durs else 0.0,
            }
        )
    return table1, pd.DataFrame(fa_rows)


def device_fault_summary(sim_df: pd.DataFrame, run: str) -> list[dict]:
    """Device-fault alert episodes per type (reported separately from flood false alarms)."""
    years = (sim_df.index[-1] - sim_df.index[0]).total_seconds() / (365.25 * 86400)
    rows = []
    for col, kinds in (("health", ["SPIKE", "STUCK", "SILENT"]), ("up_health", ["DOWN"])):
        h = sim_df[col]
        for k in kinds:
            on = (h == k).to_numpy()
            n_ep = int(np.sum(on[1:] & ~on[:-1]) + on[0])
            rows.append({"run": run, "fault_flag": ("UPSTREAM_" + k) if col == "up_health" else k,
                         "episodes": n_ep, "per_year": round(n_ep / years, 2),
                         "samples_flagged": int(on.sum())})
    on = sim_df["blind"].to_numpy()
    rows.append({"run": run, "fault_flag": "BLIND (fail-safe rules)", "episodes": int(np.sum(on[1:] & ~on[:-1]) + on[0]),
                 "per_year": round(int(np.sum(on[1:] & ~on[:-1]) + on[0]) / years, 2), "samples_flagged": int(on.sum())})
    return rows
