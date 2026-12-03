"""Phase 2 Power Budget, Solar/Battery Sizing, Data Usage, and BOM Verification."""

from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DOCS_DIR = Path(__file__).resolve().parent
RESULTS_DIR = DOCS_DIR.parent / "results"

# Verified NASA POWER (lat=30.10, lon=78.29, Rishikesh/Dehradun foothills, 2021-2024)
WORST_5DAY_MONSOON_PSH = 1.64   # kWh/m2/day (worst observed 5-day rolling mean in Jul-Aug)
P10_MONSOON_PSH = 2.83          # 10th-percentile daily Jul-Aug irradiance
MEAN_MONSOON_PSH = 4.64         # Jul-Aug mean GHI
SYSTEM_DERATING = 0.65          # Dirt, temperature, wiring, PWM controller losses
BUCK_EFF = 0.88                 # 12V -> 5V buck efficiency
LITHIUM_DOD = 0.80              # Usable depth of discharge for Li-ion/LiFePO4 with BMS


def compute_power_budget() -> tuple[pd.DataFrame, pd.DataFrame]:
    # Components at Main Bridge Node (12V battery nominal)
    # Normal mode: sample every 5 min (3s active), LTE wake every 15 min (12s active), LoRa TX 0.3s every 5 min
    # Watch/Warn (L1/L2): sample every 1 min, LTE continuous standby, P10 signboard pulsing 25% duty
    # Close (L3): strobe pulsed 25% duty (avg 75 mA @ 12V), P10 pulsing 25% duty, actuator 30s/event

    main_loads = [
        # (Component, V_nom, I_active_mA, duty_normal, I_sleep_mA, duty_close, note)
        ("ESP32-WROOM-32 (Main MCU)", 5.0, 80.0, 3 / 300, 2.0, 0.25, "Deep sleep 2mA; 3s wake/5min normal; 25% active in L3"),
        ("JSN-SR04T + DS18B20 (power-gated)", 5.0, 32.0, 1.5 / 300, 0.0, 5 / 60, "MOSFET-gated; 0mA sleep; 1/min sampling in L3"),
        ("SIM A7670C 4G LTE Cat-1", 5.0, 160.0, 12 / 900, 3.0, 0.15, "15-min MQTT burst normal; frequent telemetry/SMS in L3"),
        ("SX1278 LoRa 433 MHz (Main)", 3.3, 120.0, 0.3 / 300, 1.5, 0.02, "Syncs state changes & heartbeats to far-end node"),
        ("10A Solar Controller + V-divider", 12.0, 6.0, 1.0, 0.0, 1.0, "Continuous controller & divider quiescent draw"),
        ("Promax 12V Red Strobe + Hooter (Main)", 12.0, 300.0, 0.0, 0.0, 0.25, "OFF normal; pulsed 25% duty (0.5s on / 1.5s off) in L3"),
        ("P10 Outdoor LED Signboard (32x16)", 5.0, 1200.0, 0.0, 0.0, 0.20, "OFF normal; flashing 'CAUTION'/'CLOSED' banner in L2/L3"),
        ("12V Linear Actuator (Main barrier)", 12.0, 2500.0, 0.0, 0.0, 30 / 86400, "30s total travel per close/open cycle"),
    ]

    far_loads = [
        ("ESP32 (Far-End MCU)", 5.0, 70.0, 1 / 60, 2.0, 0.20, "Wakes periodically on LoRa sync; active in L3"),
        ("SX1278 LoRa 433 MHz (Far-End)", 3.3, 12.0, 0.05, 1.5, 0.10, "Channel Activity Detection (CAD) polling"),
        ("10A Solar Controller (Far-End)", 12.0, 6.0, 1.0, 0.0, 1.0, "Continuous controller quiescent draw"),
        ("Promax 12V Red Strobe (Far-End)", 12.0, 300.0, 0.0, 0.0, 0.25, "OFF normal; pulsed 25% duty in L3"),
        ("12V Linear Actuator (Far-End barrier)", 12.0, 2500.0, 0.0, 0.0, 30 / 86400, "30s total travel per close/open cycle"),
    ]

    def _summarize(loads: list[tuple], node_name: str) -> pd.DataFrame:
        rows = []
        for comp, v_nom, i_act, d_norm, i_slp, d_cls, note in loads:
            conv = BUCK_EFF if v_nom < 12.0 else 1.0
            i_avg_norm_mA = i_act * d_norm + i_slp * (1.0 - d_norm)
            wh_norm = (v_nom * (i_avg_norm_mA / 1000.0) * 24.0) / conv

            i_avg_cls_mA = i_act * d_cls + i_slp * (1.0 - d_cls)
            wh_cls = (v_nom * (i_avg_cls_mA / 1000.0) * 24.0) / conv
            rows.append(
                {
                    "node": node_name,
                    "component": comp,
                    "supply_V": v_nom,
                    "active_mA": i_act,
                    "sleep_mA": i_slp,
                    "normal_duty_pct": round(d_norm * 100, 3),
                    "normal_Wh_day": round(wh_norm, 2),
                    "close_duty_pct": round(d_cls * 100, 3),
                    "close_Wh_day": round(wh_cls, 2),
                    "notes": note,
                }
            )
        return pd.DataFrame(rows)

    df_main = _summarize(main_loads, "Main Bridge Node")
    df_far = _summarize(far_loads, "Far-End Bridge Node")
    return df_main, df_far


def simulate_5_cloudy_days(df_main: pd.DataFrame, df_far: pd.DataFrame) -> None:
    """Simulate battery State of Charge (SoC) over 5 worst-case monsoon cloudy days + 24h L3 flood closure."""
    main_norm_wh = df_main["normal_Wh_day"].sum() * 1.25  # +25% margin
    main_cls_wh = df_main["close_Wh_day"].sum() * 1.20
    far_norm_wh = df_far["normal_Wh_day"].sum() * 1.25
    far_cls_wh = df_far["close_Wh_day"].sum() * 1.20

    # Battery capacities: Main 12V 10Ah = 120 Wh; Far-End 12V 5Ah = 60 Wh
    cap_main_wh = 120.0
    cap_far_wh = 60.0

    # Solar harvest during worst 5-day monsoon spell (1.64 kWh/m2/day * 0.65 derating)
    gen_main_wh_day = 20.0 * WORST_5DAY_MONSOON_PSH * SYSTEM_DERATING   # 20W panel
    gen_far_wh_day = 10.0 * WORST_5DAY_MONSOON_PSH * SYSTEM_DERATING    # 10W panel

    print(f"Main Node: Normal={main_norm_wh:.2f} Wh/day (w/25% margin), Close={main_cls_wh:.2f} Wh/day")
    print(f"  5 cloudy normal days net load = {5 * main_norm_wh:.2f} Wh vs usable 120Wh*0.8 = {cap_main_wh*LITHIUM_DOD:.1f} Wh")
    print(f"  20W panel worst 5-day monsoon harvest = {gen_main_wh_day:.2f} Wh/day ({5*gen_main_wh_day:.1f} Wh / 5d)")
    print(f"Far-End Node: Normal={far_norm_wh:.2f} Wh/day (w/25% margin), Close={far_cls_wh:.2f} Wh/day")
    print(f"  10W panel worst 5-day monsoon harvest = {gen_far_wh_day:.2f} Wh/day ({5*gen_far_wh_day:.1f} Wh / 5d)")

    # Hourly simulation over 7 days (Days 1-5: worst cloudy monsoon with 24h L3 storm on Day 4; Days 6-7: recovery at p10=2.83)
    hours = np.arange(0, 7 * 24 + 1)
    soc_main_zero_pv = [100.0]
    soc_main_monsoon_pv = [100.0]
    soc_far_monsoon_pv = [100.0]

    e_m0 = cap_main_wh
    e_m1 = cap_main_wh
    e_f1 = cap_far_wh

    for h in range(1, len(hours)):
        day = (h - 1) // 24
        hod = (h - 1) % 24
        in_flood = (day == 3)  # Day 4 is 24-hour L3 Close storm event!

        load_m = (main_cls_wh if in_flood else main_norm_wh) / 24.0
        load_f = (far_cls_wh if in_flood else far_norm_wh) / 24.0

        # Simple daytime Gaussian PV curve between 07:00 and 17:00
        pv_shape = max(0.0, np.sin(np.pi * (hod - 6.5) / 11.0)) if 6.5 <= hod <= 17.5 else 0.0
        pv_norm = pv_shape / 7.003  # sum over 24h ~ 1.0
        psh = WORST_5DAY_MONSOON_PSH if day < 5 else P10_MONSOON_PSH
        gen_m = (20.0 * psh * SYSTEM_DERATING) * pv_norm
        gen_f = (10.0 * psh * SYSTEM_DERATING) * pv_norm

        e_m0 = max(0.0, min(cap_main_wh, e_m0 - load_m))
        e_m1 = max(0.0, min(cap_main_wh, e_m1 + gen_m - load_m))
        e_f1 = max(0.0, min(cap_far_wh, e_f1 + gen_f - load_f))

        soc_main_zero_pv.append(100.0 * e_m0 / cap_main_wh)
        soc_main_monsoon_pv.append(100.0 * e_m1 / cap_main_wh)
        soc_far_monsoon_pv.append(100.0 * e_f1 / cap_far_wh)

    print(f"Min SoC (Main, 0 PV for 5d incl 24h L3 storm on Day 4): {min(soc_main_zero_pv[:121]):.1f}%")
    print(f"Min SoC (Main, 1.64 PSH monsoon + 24h L3 storm):       {min(soc_main_monsoon_pv):.1f}%")
    print(f"Min SoC (Far-End, 1.64 PSH monsoon + 24h L3 storm):    {min(soc_far_monsoon_pv):.1f}%")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    t_days = hours / 24.0
    ax.plot(t_days, soc_main_monsoon_pv, lw=2.0, color="#1f77b4", label="Main Node (12V 10Ah + 20W PV, 1.64 PSH monsoon)")
    ax.plot(t_days, soc_far_monsoon_pv, lw=2.0, color="#2ca02c", label="Far-End Node (12V 5Ah + 10W PV, 1.64 PSH monsoon)")
    ax.plot(t_days, soc_main_zero_pv, lw=1.5, ls="--", color="#ff7f0e", label="Main Node (zero solar irradiance stress case)")
    ax.axvspan(3.0, 4.0, color="#d62728", alpha=0.14, label="24-h Level 3 Bridge Closure Storm")
    ax.axhline(20.0, color="#d62728", ls=":", lw=1.2, label="80% DoD Reserve Floor (20% SoC)")
    ax.set_xlabel("Time (days)")
    ax.set_ylabel("Battery State of Charge (%)")
    ax.set_ylim(0, 105)
    ax.set_xlim(0, 7)
    ax.set_title("5-Cloudy-Day Monsoon Autonomy + 24-h Level 3 Storm Closure Simulation")
    ax.legend(loc="lower left", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase2_battery_autonomy.png", dpi=200)
    plt.close(fig)


def compute_data_usage() -> None:
    # MQTT payload: ~90 bytes JSON + ~60 bytes TCP/IP/MQTT overhead = ~150 bytes/msg
    # Normal: 1 msg / 15 min = 96 msgs/day + 24 heartbeats/day = 120 msgs/day -> 18 KB/day = 0.54 MB/month
    # Flood days (~30 days/yr): 1 msg/min = 1440 msgs/day -> 216 KB/day -> ~6.5 MB/yr extra
    # Total annual data < 15 MB/year (comfortably within 100 MB/month M2M plan).
    normal_kb_day = 120 * 150 / 1024.0
    flood_kb_day = 1440 * 150 / 1024.0
    annual_mb = (335 * normal_kb_day + 30 * flood_kb_day) / 1024.0
    print(f"Cellular data usage: Normal={normal_kb_day:.1f} KB/day, Flood={flood_kb_day:.1f} KB/day, Annual={annual_mb:.2f} MB/year")


def main() -> None:
    df_main, df_far = compute_power_budget()
    df_all = pd.concat([df_main, df_far], ignore_index=True)
    df_all.to_csv(DOCS_DIR / "power_budget.csv", index=False)
    simulate_5_cloudy_days(df_main, df_far)
    compute_data_usage()
    print("\nPower budget saved to docs/power_budget.csv and results/phase2_battery_autonomy.png")


if __name__ == "__main__":
    main()
