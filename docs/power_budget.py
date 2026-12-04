"""Power budget and 5-cloudy-day battery check for both bridge nodes (v2, realistic loads).

Run:  python docs/power_budget.py
Writes docs/power_budget.csv, docs/power_scenarios.csv and results/phase2_battery_autonomy.png.

What changed from v1 (see ISSUES_AND_FIXES.md):
  * Dev-board, buck-converter and charge-controller self-consumption are counted (they dominate a
    "sleeping" node: about 7 Wh/day, not about 1 Wh/day).
  * The P10 LED panel and the 300 mA hooter strobe are gone: each end has a printed sign with an
    amber (CAUTION) and a red (CLOSED) 70 mA LED beacon, switched by MOSFETs.
  * The barrier is a gravity drop-arm released by a 12 V solenoid latch (2 s pulse, no holding current).
  * Alert lengths come from the simulation (results/table2_false_alarms.csv), not a guess:
    the longest state>=2 episode in the record is about 99 h (lights on for 4 days).
  * Battery chemistry matches the charge controller: 12 V sealed lead-acid (AGM) with a lead-acid
    PWM controller. Usable depth of discharge 50 % (normal design), 80 % only as an emergency floor.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DOCS_DIR = Path(__file__).resolve().parent
RESULTS_DIR = DOCS_DIR.parent / "results"

# Solar resource: NASA POWER daily GHI at the assumed Indian site (30.10 N, 78.29 E, Rishikesh /
# Dehradun foothills), 2021-2024, Jul-Aug monsoon (checked on the NASA POWER API).
WORST_5DAY_PSH = 1.64      # kWh/m2/day, worst 5-day rolling mean (8-12 July 2023)
P10_MONSOON_PSH = 2.83     # 10th-percentile monsoon day
MEAN_MONSOON_PSH = 4.64    # monsoon mean

PV_DERATE = 0.60           # PWM controller holds the panel at battery voltage (~13 V of Vmp 18 V: x0.72),
                           # plus dirt / temperature / wiring (x0.85)
BUCK_EFF = 0.85            # LM2596 12 V -> 5 V at light load
SLA_DOD_DESIGN = 0.50      # normal design limit for lead-acid cycle life
SLA_DOD_EMERGENCY = 0.80   # controller low-voltage disconnect (~11.1 V) as the hard floor
START_SOC = 0.90           # monsoon storms often follow other dull days: do not assume a full battery

NODES = {
    "Main node (bridge end A)": {"panel_w": 20, "battery_ah": 12, "battery_v": 12.0},
    "Far-end node (bridge end B)": {"panel_w": 20, "battery_ah": 9, "battery_v": 12.0},
}

# (node, component, rail_V, mA_on, seconds_on_per_day_normal, seconds_on_per_day_alert, mA_off, note)
LOADS = [
    ("Main node (bridge end A)", "ESP32 30-pin dev board", 5.0, 90, 96 * 20, 288 * 20, 12,
     "Deep sleep 12 mA = board LDO + USB-UART + LED (bare module would be 0.01 mA); awake 20 s per sample"),
    ("Main node (bridge end A)", "JSN-SR04T + DS18B20 (MOSFET-gated)", 5.0, 10, 96 * 3, 96 * 3, 0,
     "10 pings + temperature per 15-min sample, then switched off"),
    ("Main node (bridge end A)", "A7670C 4G Cat-1 modem", 5.0, 250, 96 * 10, 288 * 10, 8,
     "Registered in sleep mode (SMS/commands still arrive); 10 s MQTT burst per upload (every 15 min, every 5 min in alerts)"),
    ("Main node (bridge end A)", "E220-900M22S LoRa (865-867 MHz)", 5.0, 110, 96 * 2, 288 * 2, 0.01,
     "State + heartbeat to the far end with a 2 s wake-on-radio preamble"),
    ("Main node (bridge end A)", "LM2596 buck quiescent", 12.0, 5, 86400, 86400, 0, "Always on"),
    ("Main node (bridge end A)", "10 A PWM charge controller self-use", 12.0, 10, 86400, 86400, 0,
     "Typical for small PWM controllers with LCD/USB (datasheets 6-20 mA)"),
    ("Main node (bridge end A)", "Amber OR red LED beacon (70 mA)", 12.0, 70, 0, 86400, 0,
     "Amber in L2 (CAUTION), red in L3 (CLOSED): one beacon on at a time"),
    ("Main node (bridge end A)", "Solenoid latch release (600 mA)", 12.0, 600, 0, 2, 0,
     "2 s pulse drops the arm; no holding current; re-armed by hand after inspection"),
    ("Far-end node (bridge end B)", "ESP32 30-pin dev board", 5.0, 90, 96 * 3, 288 * 3, 12,
     "Wakes on the LoRa AUX pin for each heartbeat"),
    ("Far-end node (bridge end B)", "E220-900M22S LoRa, wake-on-radio receive", 5.0, 1.0, 86400, 86400, 0,
     "WOR listening average (conservative)"),
    ("Far-end node (bridge end B)", "LM2596 buck quiescent", 12.0, 5, 86400, 86400, 0, "Always on"),
    ("Far-end node (bridge end B)", "10 A PWM charge controller self-use", 12.0, 10, 86400, 86400, 0, "As main node"),
    ("Far-end node (bridge end B)", "Amber OR red LED beacon (70 mA)", 12.0, 70, 0, 86400, 0, "Same as main node"),
    ("Far-end node (bridge end B)", "Solenoid latch release (600 mA)", 12.0, 600, 0, 2, 0, "Same as main node"),
]
MARGIN = 1.20   # +20 % for ageing, cold-cranking of the modem, unknowns


def wh_per_day(rail_v: float, ma_on: float, s_on: float, ma_off: float) -> float:
    s_on = min(s_on, 86400)
    mah = (ma_on * s_on + ma_off * (86400 - s_on)) / 3600.0
    wh = rail_v * mah / 1000.0
    return wh / BUCK_EFF if rail_v < 12 else wh


def budget_table() -> pd.DataFrame:
    rows = []
    for node, comp, v, ma_on, s_norm, s_alert, ma_off, note in LOADS:
        rows.append({
            "node": node, "component": comp, "rail_V": v, "on_mA": ma_on, "off_mA": ma_off,
            "on_s_per_day_normal": s_norm, "on_s_per_day_alert": s_alert,
            "normal_Wh_day": round(wh_per_day(v, ma_on, s_norm, ma_off), 2),
            "alert_Wh_day": round(wh_per_day(v, ma_on, s_alert, ma_off), 2),
            "note": note,
        })
    return pd.DataFrame(rows)


def longest_alert_hours() -> tuple[float, float]:
    """Longest state>=2 (lights on) and state 3 episodes in Run B, from the simulation."""
    t2 = RESULTS_DIR / "table2_false_alarms.csv"
    if t2.exists():
        df = pd.read_csv(t2)
        b = df[df["run"] == "B_faulty_full"].set_index("level")
        return float(b.loc["L2", "max_episode_h"]), float(b.loc["L3", "max_episode_h"])
    return 99.0, 41.0


def solar_profile(psh: float) -> np.ndarray:
    """Hourly kWh/m2 for one day: a half-sine from 06:00 to 18:00 that integrates to psh."""
    h = np.arange(24) + 0.5
    s = np.where((h > 6) & (h < 18), np.sin(np.pi * (h - 6) / 12), 0.0)
    return psh * s / s.sum()


def simulate(node: str, normal_w: float, alert_w: float, psh_days: list[float],
             alert_hours: tuple[float, float]) -> np.ndarray:
    """Hourly state of charge (fraction of nameplate Wh). Lights on during [start, end) hours."""
    p = NODES[node]
    cap = p["battery_ah"] * p["battery_v"]
    soc = START_SOC * cap
    out = [soc / cap]
    t0, t1 = alert_hours
    for d, psh in enumerate(psh_days):
        sun = solar_profile(psh)
        for h in range(24):
            t = d * 24 + h
            load = alert_w if t0 <= t < t1 else normal_w
            gen = p["panel_w"] * sun[h] * PV_DERATE
            soc = min(cap, soc + gen - load)
            soc = max((1 - SLA_DOD_EMERGENCY) * cap, soc)   # controller low-voltage disconnect
            out.append(soc / cap)
    return np.array(out)


def main() -> None:
    tab = budget_table()
    tab.to_csv(DOCS_DIR / "power_budget.csv", index=False)
    l2_h, l3_h = longest_alert_hours()

    scen_rows = []
    curves = {}
    for node, p in NODES.items():
        t = tab[tab["node"] == node]
        n_wh = float(t["normal_Wh_day"].sum()) * MARGIN
        a_wh = float(t["alert_Wh_day"].sum()) * MARGIN
        cap = p["battery_ah"] * p["battery_v"]
        gen_worst = p["panel_w"] * WORST_5DAY_PSH * PV_DERATE

        # A: 5 days with NO sun, normal watch mode (classic autonomy definition)
        a_used = 5 * n_wh
        # B: 5 worst monsoon days (1.64 PSH) with the longest simulated lights-on episode (~99 h)
        alert_start = 24.0
        soc_b = simulate(node, n_wh / 24, a_wh / 24, [WORST_5DAY_PSH] * 5, (alert_start, alert_start + l2_h))
        # C: 5 days with NO sun and the same 99 h episode (beyond the brief; shows load shedding need)
        soc_c = simulate(node, n_wh / 24, a_wh / 24, [0.0] * 5, (alert_start, alert_start + l2_h))
        curves[node] = (soc_b, soc_c)
        hrs_to_floor_c = next((i for i, s in enumerate(soc_c) if s <= 1 - SLA_DOD_EMERGENCY), None)
        scen_rows += [
            {"node": node, "scenario": "A: 5 days, no sun, normal watch",
             "energy_needed_Wh": round(a_used, 1), "battery_Wh": cap,
             "depth_of_discharge_pct": round(100 * a_used / cap, 0),
             "result": "PASS" if a_used <= SLA_DOD_DESIGN * cap else "FAIL"},
            {"node": node, "scenario": f"B: 5 days at worst monsoon sun ({WORST_5DAY_PSH} PSH), lights on {l2_h:.0f} h",
             "energy_needed_Wh": round(4 * n_wh + (l2_h / 24) * (a_wh - n_wh) + n_wh, 1), "battery_Wh": cap,
             "depth_of_discharge_pct": round(100 * (1 - soc_b.min()), 0),
             "result": ("PASS" if soc_b.min() >= 1 - SLA_DOD_DESIGN else
                        "PASS (emergency DoD)" if soc_b.min() >= 1 - SLA_DOD_EMERGENCY else "FAIL")
                       + f"; solar {gen_worst:.1f} Wh/day"},
            {"node": node, "scenario": f"C: 5 days, no sun, lights on {l2_h:.0f} h (beyond brief)",
             "energy_needed_Wh": round(4 * n_wh + (l2_h / 24) * (a_wh - n_wh) + n_wh, 1), "battery_Wh": cap,
             "depth_of_discharge_pct": round(100 * (1 - soc_c.min()), 0),
             "result": ("PASS" if hrs_to_floor_c is None else
                        f"needs load shedding: emergency floor reached after {hrs_to_floor_c} h")},
        ]
        print(f"{node}: normal {n_wh:.1f} Wh/day, alert {a_wh:.1f} Wh/day (incl. +20 %), "
              f"battery {cap:.0f} Wh, worst-monsoon solar {gen_worst:.1f} Wh/day")

    scen = pd.DataFrame(scen_rows)
    scen.to_csv(DOCS_DIR / "power_scenarios.csv", index=False)
    print(scen.to_string(index=False))

    fig, ax = plt.subplots(figsize=(11, 4.8))
    colors = {"Main node (bridge end A)": "#1f77b4", "Far-end node (bridge end B)": "#2ca02c"}
    for node, (b, c) in curves.items():
        x = np.arange(len(b)) / 24
        p = NODES[node]
        ax.plot(x, 100 * b, color=colors[node], lw=2,
                label=f"{node}: {p['battery_ah']} Ah SLA + {p['panel_w']} W, worst monsoon sun")
        ax.plot(x, 100 * c, color=colors[node], lw=1.2, ls="--", label=f"{node}: same, no sun at all")
    ax.axvspan(1, 1 + l2_h / 24, color="#f59e0b", alpha=0.12, label=f"Longest simulated lights-on episode ({l2_h:.0f} h)")
    ax.axhline(100 * (1 - SLA_DOD_DESIGN), color="#6b7280", ls=":", lw=1)
    ax.text(5.02, 100 * (1 - SLA_DOD_DESIGN) + 1, "50 % design limit", fontsize=8, color="#374151")
    ax.axhline(100 * (1 - SLA_DOD_EMERGENCY), color="#d62728", ls=":", lw=1)
    ax.text(5.02, 100 * (1 - SLA_DOD_EMERGENCY) + 1, "Low-voltage disconnect", fontsize=8, color="#d62728")
    ax.set_xlim(0, 5)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Day")
    ax.set_ylabel("Battery state of charge (%)")
    ax.set_title("Five cloudy monsoon days with the longest simulated flood alert")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=7.5, loc="lower left")
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase2_battery_autonomy.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
