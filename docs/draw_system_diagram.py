"""System block diagram (v2 hardware) -> results/phase2_system_diagram.png."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


def draw_box(ax, x, y, w, h, title, body, fc="#f7f9fc", ec="#2c3e50", title_c="#1a252f", lw=1.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.018",
                                facecolor=fc, edgecolor=ec, linewidth=lw, zorder=2))
    ax.text(x + w / 2, y + h - 0.028, title, ha="center", va="top", fontsize=9.5, fontweight="bold",
            color=title_c, zorder=3)
    ax.text(x + w / 2, y + h - 0.062, body, ha="center", va="top", fontsize=7.8, color="#222222",
            linespacing=1.35, zorder=3)


def draw_arrow(ax, x1, y1, x2, y2, label="", color="#2c3e50", ls="-", lw=1.6, lx=None, ly=None):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=color, lw=lw, linestyle=ls),
                zorder=4)
    if label:
        mx = (x1 + x2) / 2 if lx is None else lx
        my = (y1 + y2) / 2 if ly is None else ly
        ax.text(mx, my, label, ha="center", va="center", fontsize=7.3, fontweight="bold", color=color,
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88), zorder=5)


UPSTREAM = """- Existing station, mains power
- Good 4G signal
- 15-min river level
- Posts readings to the server"""

SERVER = """- MQTT broker (TLS + auth)
- Full alert logic:
  spike / stuck / silent checks,
  upstream forecast + virtual sensor,
  rate of rise, rain (L1), 2-h hysteresis
- Returns state; sends SMS/app alerts"""

RECIPIENTS = """- Level 1 (Watch): site engineer
  (+ every device-fault alert)
- Level 2 (Caution): + highway patrol,
  amber beacons at both ends
- Level 3 (Close): engineer + patrol,
  red beacons + drop arms both ends"""

SENSORS = """Drop bracket, face at HFL + 0.5 m:
- JSN-SR04T ultrasonic
  (stage 0.86-5.11 m, 10-ping median)
- DS18B20 air temperature
  (speed-of-sound correction)
- Battery voltage divider

Off-grid power (5 cloudy days):
- 20 W panel + 10 A PWM controller
- 12 V 12 Ah AGM (144 Wh)
  in a vented battery box
- LM2596 5 V buck, fuse, TVS"""

MAIN = """- Outputs = max(server state, local state)
- Local bridge-only logic keeps working
  if the 4G link or the server fails;
  blind fail-safe if the sensor dies
- A7670C 4G + external antenna,
  SMS fallback for L2/L3
- End A outputs:
  reflective sign CAUTION / CLOSED,
  amber beacon (L2), red beacon (L3),
  drop arm with 12 V solenoid release,
  engineer reset button"""

FAR = """Across the bridge (~150 m):
- ESP32 + E220 LoRa (865-867 MHz)
- Own solar power:
  20 W panel + 10 A controller,
  12 V 9 Ah AGM (108 Wh)
- End B outputs: sign, amber +
  red beacons, drop arm
- Link lost 45 min: hold outputs,
  amber on, device-fault alert"""


def main() -> None:
    fig, ax = plt.subplots(figsize=(14, 8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.5, 0.965, "Highway Bridge Flood Early-Warning System: hybrid edge + server design",
            ha="center", va="top", fontsize=13, fontweight="bold", color="#111827")
    ax.text(0.5, 0.932, "Hydrology proxy: River Wharfe (29.2 km reach, 7 h lag) | off-grid solar at both bridge ends | "
            "mains upstream gauge | Variant D local fallback", ha="center", va="top", fontsize=9, color="#4b5563")

    draw_box(ax, 0.03, 0.67, 0.25, 0.20, "UPSTREAM GAUGE (29 km upstream)", UPSTREAM,
             fc="#e8f5e9", ec="#2e7d32", title_c="#1b5e20")
    draw_box(ax, 0.36, 0.65, 0.28, 0.23, "SERVER (full logic)", SERVER, fc="#e3f2fd", ec="#1565c0", title_c="#0d47a1")
    draw_box(ax, 0.72, 0.66, 0.25, 0.22, "ALERT RECIPIENTS", RECIPIENTS, fc="#fff3e0", ec="#ef6c00", title_c="#e65100")
    draw_box(ax, 0.03, 0.08, 0.23, 0.38, "BRIDGE SENSOR AND POWER (END A)", SENSORS,
             fc="#f3e5f5", ec="#6a1b9a", title_c="#4a148c")
    draw_box(ax, 0.32, 0.12, 0.34, 0.34, "MAIN NODE, END A (ESP32 + A7670C)", MAIN,
             fc="#ffebee", ec="#c62828", title_c="#b71c1c", lw=2.0)
    draw_box(ax, 0.72, 0.11, 0.25, 0.35, "FAR-END NODE, END B", FAR, fc="#e0f7fa", ec="#00838f", title_c="#006064")

    draw_arrow(ax, 0.28, 0.77, 0.36, 0.77, "4G MQTT\n(15-min)", color="#2e7d32")
    draw_arrow(ax, 0.64, 0.77, 0.72, 0.77, "L1 / L2 / L3\nalerts", color="#e65100")
    draw_arrow(ax, 0.45, 0.46, 0.45, 0.65, "Readings +\nheartbeat", color="#1565c0", lx=0.39, ly=0.555)
    draw_arrow(ax, 0.54, 0.65, 0.54, 0.46, "Server state\n(SMS if data\nfails)", color="#c62828", ls="--", lx=0.615, ly=0.555)
    draw_arrow(ax, 0.26, 0.28, 0.32, 0.28, "Echo /\n1-Wire /\n12 V + 5 V", color="#6a1b9a")
    draw_arrow(ax, 0.66, 0.29, 0.72, 0.29, "LoRa\n866 MHz", color="#00838f")
    ax.text(0.49, 0.055, "VARIANT D FALLBACK: if 4G or the server is down, the local state still drives "
            "the beacons and both drop arms", ha="center", va="center", fontsize=8.5, fontweight="bold",
            color="#b71c1c", bbox=dict(boxstyle="round,pad=0.35", fc="#fff8e1", ec="#c62828", lw=1.2))

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "phase2_system_diagram.png"
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
