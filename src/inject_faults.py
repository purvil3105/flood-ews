"""Seeded field-fault injection for River Wharfe bridge sensor.

First builds the bridge SENSOR series: true gauge level + ultrasonic measurement noise
(Gaussian, sd from config, rounded to 1 mm, separate seeded RNG stream). A real ultrasonic
always jitters by a few mm; the stilling-well gauge record does not. Without this, a frozen
sensor cannot be told apart from a smooth recession (the v1 bug, see ISSUES_AND_FIXES.md).

Injects (on the sensor series):
1. At least 25 single-reading debris spikes (including during floods, a no-echo dropout and a
   reading at the blind-zone limit)
2. One 12-hour (48-sample) stuck-sensor period in a quiet test window (plus a second
   stress-test dataset where the 12-h stuck period occurs on a test-flood rising limb)
3. One 6-hour (24-sample) data gap on the rising limb of a test-period flood event

Outputs:
- data/processed/wharfe_faulty_15min.csv
- results/faults.csv
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def inject_all_faults(cfg: dict[str, Any] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    if cfg is None:
        cfg = load_config()

    seed = int(cfg["seed"])
    rng = np.random.default_rng(seed)
    fi = cfg["fault_injection"]
    n_spikes = int(fi["num_spikes"])
    off_min = float(fi["spike_offset_min_m"])
    off_max = float(fi["spike_offset_max_m"])
    stuck_steps = int(fi["stuck_hours"]) * 4
    gap_steps = int(fi["gap_hours"]) * 4
    sn = cfg["sensor"]
    ceiling_m = round(float(sn["face_level_m"]) - float(sn["blind_zone_m"]), 3)   # highest stage the sensor can report
    noise_sd_m = float(sn["noise_sd_mm"]) / 1000.0

    in_csv = PROCESSED_DIR / "wharfe_15min.csv"
    df = pd.read_csv(in_csv, parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")

    clean = df["bridge_m"].copy()
    noise_rng = np.random.default_rng([seed, 1])   # independent stream: fault positions unchanged by noise
    sensor = (clean + noise_rng.normal(0.0, noise_sd_m, size=len(clean))).round(3)
    faulty = sensor.copy()
    stress = sensor.copy()

    fault_records: list[dict[str, Any]] = []
    reserved = np.zeros(len(df), dtype=bool)

    # 1. 6-hour gap on rising limb of a major TEST flood event (Event 15: 2025-01-01, peak 4.26m)
    test_events = events_df[events_df["period"] == "test"].reset_index(drop=True)
    gap_ev = test_events.iloc[-2]  # Event 15 (2025-01-01 04:00 crossing)
    gap_cross_ts = pd.Timestamp(gap_ev["crossing_time"])
    gap_end_ts = gap_cross_ts + pd.Timedelta(minutes=30)
    gap_start_ts = gap_end_ts - pd.Timedelta(minutes=15 * (gap_steps - 1))

    gap_mask = (df.index >= gap_start_ts) & (df.index <= gap_end_ts)
    gap_idxs = np.where(gap_mask)[0]
    assert len(gap_idxs) == gap_steps, f"Expected {gap_steps} gap steps, got {len(gap_idxs)}"

    for idx in gap_idxs:
        reserved[max(0, idx - 4) : min(len(df), idx + 5)] = True
    faulty.iloc[gap_idxs] = np.nan
    stress.iloc[gap_idxs] = np.nan
    fault_records.append(
        {
            "fault_id": "GAP_FLOOD_TEST",
            "series": "faulty+stress",
            "fault_type": "gap_6h",
            "start_time": df.index[gap_idxs[0]].isoformat(),
            "end_time": df.index[gap_idxs[-1]].isoformat(),
            "num_samples": len(gap_idxs),
            "clean_value_m": round(float(clean.iloc[gap_idxs[0]]), 3),
            "injected_value_m": np.nan,
            "notes": f"6h gap on rising limb & crossing of Event {int(gap_ev['event_id'])} (peak {gap_ev['peak_m']}m)",
        }
    )

    # 2a. 12-hour stuck sensor in a quiet TEST period. It must be a time when the river is INSIDE the
    #     sensor's range (stage above the range floor): below the floor a real ultrasonic only reports
    #     "below range", so a frozen value there is not a physically possible fault. Pick the first test
    #     window (from 1 March 2024) where the stage stays between floor + 0.1 m and warning - 0.6 m for
    #     the 12 h and the 12 h either side, at least 3 days from any flood event.
    sn_floor_m = float(sn["face_level_m"]) - float(sn["max_range_m"])
    lo, hi = sn_floor_m + 0.10, float(cfg["site_levels"]["warning_level_m"]) - 0.60
    calm = ((clean >= lo) & (clean <= hi)).fillna(False).to_numpy()
    ev_times = [pd.Timestamp(t) for t in events_df["crossing_time"]]
    q0 = None
    for i in np.where(df.index >= pd.Timestamp("2024-03-01T00:00:00Z"))[0]:
        if i < 48 or i + stuck_steps + 48 >= len(df):
            continue
        if not calm[i - 48: i + stuck_steps + 48].all():
            continue
        if min(abs((df.index[i] - t).total_seconds()) for t in ev_times) < 3 * 86400:
            continue
        q0 = int(i)
        break
    assert q0 is not None, "no calm in-range window found for the quiet stuck test"
    q_idxs = np.arange(q0, q0 + stuck_steps)
    stuck_val_quiet = float(sensor.iloc[q0 - 1])   # freezes at the last reading it gave
    for idx in q_idxs:
        reserved[max(0, idx - 4) : min(len(df), idx + 5)] = True
    faulty.iloc[q_idxs] = stuck_val_quiet
    fault_records.append(
        {
            "fault_id": "STUCK_QUIET_TEST",
            "series": "faulty",
            "fault_type": "stuck_12h",
            "start_time": df.index[q_idxs[0]].isoformat(),
            "end_time": df.index[q_idxs[-1]].isoformat(),
            "num_samples": len(q_idxs),
            "clean_value_m": round(stuck_val_quiet, 3),
            "injected_value_m": round(stuck_val_quiet, 3),
            "notes": "12h stuck sensor in a calm test window with the river inside sensor range",
        }
    )

    # 2b. Stress test: 12-hour stuck sensor on rising limb of Event 12 (2024-01-22 02:45 crossing)
    stress_ev = test_events.iloc[1]  # Event 12
    stress_cross_ts = pd.Timestamp(stress_ev["crossing_time"])
    stress_start_ts = stress_cross_ts - pd.Timedelta(hours=4)
    s0 = int(df.index.get_loc(stress_start_ts))
    s_idxs = np.arange(s0, s0 + stuck_steps)
    stuck_val_stress = float(sensor.iloc[s0 - 1])
    for idx in s_idxs:
        reserved[max(0, idx - 4) : min(len(df), idx + 5)] = True
    stress.iloc[s_idxs] = stuck_val_stress
    fault_records.append(
        {
            "fault_id": "STUCK_RISING_STRESS",
            "series": "stress",
            "fault_type": "stuck_12h_rising",
            "start_time": df.index[s_idxs[0]].isoformat(),
            "end_time": df.index[s_idxs[-1]].isoformat(),
            "num_samples": len(s_idxs),
            "clean_value_m": round(stuck_val_stress, 3),
            "injected_value_m": round(stuck_val_stress, 3),
            "notes": f"Stress test: 12h stuck starting 4h before Event {int(stress_ev['event_id'])} crossing",
        }
    )

    # 3. Single-reading spikes (>= 25): 8 during high-flow/flood windows, 17 random valid samples
    high_pool = np.where((clean >= 1.80).fillna(False).to_numpy() & (~reserved))[0]
    all_pool = np.where(clean.notna().to_numpy() & (~reserved))[0]

    chosen: list[int] = []
    # Pick 8 flood-time spikes with at least 8 samples separation
    rng.shuffle(high_pool)
    for idx in high_pool:
        if len(chosen) >= 8:
            break
        if all(abs(idx - c) >= 8 for c in chosen) and idx > 4:
            chosen.append(int(idx))

    # Pick remaining spikes across the record
    rng.shuffle(all_pool)
    for idx in all_pool:
        if len(chosen) >= n_spikes:
            break
        if all(abs(idx - c) >= 8 for c in chosen) and idx > 4:
            chosen.append(int(idx))

    chosen.sort()
    for k, idx in enumerate(chosen, 1):
        c_val = float(clean.iloc[idx])
        if k == 1:
            inj_val = 0.0
            note = "No-echo dropout (reads BELOW_RANGE)"
        elif k == 2:
            inj_val = ceiling_m  # debris directly under the transducer: reads at the blind-zone limit
            note = "Debris under transducer (blind-zone limit)"
        else:
            sign = 1.0 if (c_val < 2.0 or rng.random() > 0.35) else -1.0
            offset = float(rng.uniform(off_min, off_max))
            inj_val = float(np.clip(c_val + sign * offset, 0.0, ceiling_m))
            if abs(inj_val - c_val) < 0.8:
                inj_val = float(np.clip(c_val + off_min, 0.0, ceiling_m))
            note = "Flood-window debris spike" if c_val >= 1.80 else "Normal-flow debris spike"

        inj_val = round(inj_val, 3)
        faulty.iloc[idx] = inj_val
        stress.iloc[idx] = inj_val
        fault_records.append(
            {
                "fault_id": f"SPIKE_{k:02d}",
                "series": "faulty+stress",
                "fault_type": "spike",
                "start_time": df.index[idx].isoformat(),
                "end_time": df.index[idx].isoformat(),
                "num_samples": 1,
                "clean_value_m": round(c_val, 3),
                "injected_value_m": inj_val,
                "notes": note,
            }
        )

    out_df = df.copy()
    out_df["bridge_clean_m"] = clean          # truth: used ONLY to score (danger crossings, false alarms)
    out_df["bridge_sensor_m"] = sensor        # what a healthy ultrasonic reports (Run A input)
    out_df["bridge_faulty_m"] = faulty
    out_df["bridge_stress_m"] = stress

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv")
    faults_df = pd.DataFrame(fault_records)
    faults_df.to_csv(RESULTS_DIR / "faults.csv", index=False)

    print(
        f"Injected {len(chosen)} spikes, 1 quiet 12h stuck, 1 rising-limb 12h stuck (stress), "
        f"and 1 flood 6h gap. Saved faults to {RESULTS_DIR / 'faults.csv'}."
    )
    return out_df, faults_df


if __name__ == "__main__":
    inject_all_faults()
