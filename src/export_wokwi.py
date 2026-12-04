"""Export frozen config and selected real flood/fault windows to Wokwi C++ headers.

Generates:
- wokwi/config.h
- wokwi/replay_data.h
- results/expected_states.csv
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from alert_logic import AlertConfig, AlertState, step_alert_logic
from evaluate import rain6_tenth_mm, sensor_codes
from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"
WOKWI_DIR = PROJECT_ROOT / "wokwi"


def cfg_quiet_start(cfg) -> str:
    f = pd.read_csv(RESULTS_DIR / "faults.csv")
    return str(f.loc[f["fault_id"] == "STUCK_QUIET_TEST", "start_time"].iloc[0])


def main() -> None:
    cfg = load_config()
    acfg = AlertConfig.from_dict(cfg, mode="full")
    sensor_face_mm = int(round(float(cfg["sensor"]["face_level_m"]) * 1000))
    sensor_range_mm = int(round(float(cfg["sensor"]["max_range_m"]) * 1000))

    df = pd.read_csv(
        PROCESSED_DIR / "wharfe_faulty_15min.csv",
        parse_dates=["timestamp_utc"],
        index_col="timestamp_utc",
    )
    df["rain6"] = rain6_tenth_mm(df)
    df["b_code"] = sensor_codes(df["bridge_faulty_m"].to_numpy(dtype=float), acfg.sensor_floor_mm)
    stuck = df.loc[pd.Timestamp(cfg_quiet_start(cfg)) - pd.Timedelta(hours=6):].index[0]

    # Four representative windows covering double flood, 12-h stuck, 6-h flood gap, and debris spikes
    windows = [
        ("2024-01-21T00:00:00Z", "2024-01-24T18:00:00Z", "Events 12-13 (Double flood + hysteresis)"),
        (str(stuck), str(stuck + pd.Timedelta(hours=24)), "Quiet 12-h stuck fault"),
        ("2024-12-31T06:00:00Z", "2025-01-01T18:00:00Z", "Event 15 (6-h flood-limb gap)"),
        ("2025-12-18T10:00:00Z", "2025-12-19T00:00:00Z", "SPIKE_24 & SPIKE_25 debris spikes"),
    ]

    bridge_arr: list[int] = []
    upstream_arr: list[int] = []
    rain_arr: list[int] = []
    reset_arr: list[int] = []
    ts_arr: list[str] = []

    for w_start, w_end, desc in windows:
        sl = df.loc[w_start:w_end]
        print(f"Exporting window '{desc}': {len(sl)} samples ({w_start} .. {w_end})")
        for k, (ts, row) in enumerate(sl.iterrows()):
            rb = int(row["b_code"])
            ru = -1 if pd.isna(row["upstream_m"]) else int(round(float(row["upstream_m"]) * 1000))
            r6 = int(row["rain6"])
            bridge_arr.append(rb)
            upstream_arr.append(ru)
            rain_arr.append(r6)
            reset_arr.append(1 if k == 0 else 0)
            ts_arr.append(ts.strftime("%Y-%m-%dT%H:%MZ"))

    # Run Python state machine over exact exported sequence to build ground-truth parity CSV
    st = AlertState()
    expected_rows = []
    for i in range(len(bridge_arr)):
        if reset_arr[i] == 1:
            st = AlertState()
        out = step_alert_logic(st, acfg, bridge_arr[i], upstream_arr[i], rain_arr[i])
        expected_rows.append(
            {
                "index": i,
                "timestamp_utc": ts_arr[i],
                "reset": reset_arr[i],
                "raw_bridge_mm": bridge_arr[i],
                "raw_upstream_mm": upstream_arr[i],
                "rain6_tenth_mm": rain_arr[i],
                "state": out.state,
                "health": out.health,
                "up_down": int(out.up_health == "DOWN"),
                "b_eff_mm": out.b_eff_mm,
            }
        )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(expected_rows).to_csv(RESULTS_DIR / "expected_states.csv", index=False)

    WOKWI_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Write wokwi/config.h
    config_h = f"""#pragma once
// Auto-generated from config.yaml by src/export_wokwi.py — DO NOT EDIT MANUALLY.

#define CFG_WARNING_LEVEL_MM      {acfg.warning_level_mm}
#define CFG_DANGER_LEVEL_MM       {acfg.danger_level_mm}
#define CFG_DECK_BOTTOM_MM        {acfg.deck_bottom_mm}
#define CFG_SENSOR_FLOOR_MM       {acfg.sensor_floor_mm}
#define CFG_SENSOR_FACE_MM        {sensor_face_mm}
#define CFG_SENSOR_MAX_RANGE_MM   {sensor_range_mm}

#define CFG_LAG_STEPS             {acfg.lag_steps}
#define CFG_PRED_HORIZON_STEPS    {acfg.pred_horizon_steps}
#define CFG_HYSTERESIS_STEPS      {acfg.hysteresis_clear_steps}

#define CFG_MAX_STEP_MM           {acfg.max_step_mm}
#define CFG_SILENT_SAMPLES        {acfg.silent_samples}
#define CFG_STUCK_FAST_SAMPLES    {acfg.stuck_fast_samples}
#define CFG_STUCK_ABS_SAMPLES     {acfg.stuck_abs_samples}
#define CFG_STUCK_UP_CHG_MM       {acfg.stuck_up_chg_mm}
#define CFG_UP_SILENT_SAMPLES     {acfg.up_silent_samples}
#define CFG_UP_MAX_MM             {acfg.up_max_mm}

// Virtual sensor: piecewise-linear median transfer bridge = f(upstream(t - lag)), train-only fit
#define CFG_VS_N                  {len(acfg.vs_u_mm)}
#define CFG_VS_U_MM               {{{", ".join(str(v) for v in acfg.vs_u_mm)}}}
#define CFG_VS_B_MM               {{{", ".join(str(v) for v in acfg.vs_b_mm)}}}
#define CFG_VS_FAULT_MARGIN_MM    {acfg.vs_fault_margin_mm}

#define CFG_RAIN_6H_L1_TENTH_MM   {acfg.rain_6h_l1_tenth_mm}
#define CFG_URATE1_L1_MM_H        {acfg.urate1_l1_mm_h}
#define CFG_RATE1_L1_MM_H         {acfg.rate1_l1_mm_h}
#define CFG_M1_WARN_MARGIN_MM     {acfg.m1_warn_margin_mm}

#define CFG_M2_UP_MARGIN_MM       {acfg.m2_up_margin_mm}
#define CFG_M2_RATE_MARGIN_MM     {acfg.m2_rate_margin_mm}
#define CFG_RR2_MM_H              {acfg.rr2_mm_h}
#define CFG_UR2_MM_H              {acfg.ur2_mm_h}
#define CFG_U_WARN_MM             {acfg.u_warn_mm}

#define CFG_M3_DIRECT_MM          {acfg.m3_direct_mm}
#define CFG_MARGIN3_UP_MM         {acfg.margin3_up_mm}
#define CFG_M3_RATE_MM            {acfg.m3_rate_mm}
#define CFG_RR3_MM_H              {acfg.rr3_mm_h}
#define CFG_MARGIN3_FAULT_MM      {acfg.margin3_fault_mm}

#define CFG_CLEAR_MARGIN3_MM      {acfg.clear_margin3_mm}
#define CFG_CLEAR_MARGIN2_MM      {acfg.clear_margin2_mm}
#define CFG_CLEAR_MARGIN1_MM      {acfg.clear_margin1_mm}
#define CFG_CLEAR_MAX_RATE_MM_H   {acfg.clear_max_rate_mm_h}
"""
    (WOKWI_DIR / "config.h").write_text(config_h, encoding="utf-8")

    # 2. Write wokwi/replay_data.h
    def _fmt_arr(vals: list[int], per_line: int = 16) -> str:
        lines = []
        for i in range(0, len(vals), per_line):
            lines.append("  " + ", ".join(str(v) for v in vals[i : i + per_line]))
        return ",\n".join(lines)

    ts_lines = ",\n".join(f'  "{t}"' for t in ts_arr)
    replay_h = f"""#pragma once
// Auto-generated River Wharfe replay windows by src/export_wokwi.py
// Bridge codes: >=0 stage mm, -1 no data, -2 below sensor range (valid low water)
#ifdef ARDUINO
  #include <pgmspace.h>
#else
  #ifndef PROGMEM
    #define PROGMEM
  #endif
#endif
#include <stdint.h>

const int REPLAY_LEN = {len(bridge_arr)};

const int16_t replay_bridge_mm[{len(bridge_arr)}] PROGMEM = {{
{_fmt_arr(bridge_arr)}
}};

const int16_t replay_upstream_mm[{len(upstream_arr)}] PROGMEM = {{
{_fmt_arr(upstream_arr)}
}};

const int16_t replay_rain6_tenth_mm[{len(rain_arr)}] PROGMEM = {{
{_fmt_arr(rain_arr)}
}};

const uint8_t replay_reset[{len(reset_arr)}] PROGMEM = {{
{_fmt_arr(reset_arr, per_line=32)}
}};

const char* const replay_ts[{len(ts_arr)}] = {{
{ts_lines}
}};
"""
    (WOKWI_DIR / "replay_data.h").write_text(replay_h, encoding="utf-8")
    print(f"Exported {len(bridge_arr)} samples to wokwi/config.h, wokwi/replay_data.h, and results/expected_states.csv.")


if __name__ == "__main__":
    main()
