"""Generate high-resolution system architecture block diagram for Phase 2."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


def draw_box(ax, x, y, w, h, title, body, fc="#f7f9fc", ec="#2c3e50", title_c="#1a252f", lw=1.6):
    box = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=2
    )
    ax.add_patch(box)
    ax.text(x + w / 2, y + h - 0.028, title, ha="center", va="top",
            fontsize=9.5, fontweight="bold", color=title_c, zorder=3)
    ax.text(x + w / 2, y + h - 0.062, body, ha="center", va="top",
            fontsize=7.8, color="#222222", linespacing=1.35, zorder=3)


def draw_arrow(ax, x1, y1, x2, y2, label="", color="#2c3e50", ls="-", lw=1.6, lx=None, ly=None):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.55", color=color, lw=lw, linestyle=ls),
        zorder=4
    )
    if label:
        mx = (x1 + x2) / 2 if lx is None else lx
        my = (y1 + y2) / 2 if ly is None else ly
        ax.text(mx, my, label, ha="center", va="center", fontsize=7.3, fontweight="bold",
                color=color, bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.88), zorder=5)


def main() -> None:
    fig, ax = plt.subplots(figsize=(14, 8))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.5, 0.965,
        "Highway Bridge Flood Early-Warning System — Hybrid Edge + Cloud Architecture",
        ha="center", va="top", fontsize=13, fontweight="bold", color="#111827"
    )
    ax.text(
        0.5, 0.932,
        "River Wharfe Topology (29.2 km reach, 7 h lag) | Off-Grid Solar Bridge + Mains Upstream + Variant D Local Fallback",
        ha="center", va="top", fontsize=9, color="#4b5563"
    )

    # Top Left: Upstream Gauge
    draw_box(
        ax, 0.03, 0.67, 0.25, 0.20,
        "UPSTREAM GAUGE (29 km Up)",
        "• Mains-powered station\n• Good 4G cellular signal\n• 15-min river stage + rain\n• Posts readings to Cloud MQTT",
        fc="#e8f5e9", ec="#2e7d32", title_c="#1b5e20"
    )

    # Top Center: Cloud / Server
    draw_box(
        ax, 0.36, 0.65, 0.28, 0.23,
        "CLOUD SERVER (Primary Logic)",
        "• MQTT Broker (TLS + Auth)\n• Full Alert Engine:\n  - Spike/Stuck/Silent + Virtual Sensor\n  - Upstream lag forecast (pred90)\n  - Rate-of-rise + 2-h hysteresis\n• Sends Remote State & SMS/App Alerts",
        fc="#e3f2fd", ec="#1565c0", title_c="#0d47a1"
    )

    # Top Right: Alert Recipients
    draw_box(
        ax, 0.72, 0.66, 0.25, 0.22,
        "ALERT RECIPIENTS",
        "• Level 1 (Watch):\n  Site Engineer (App/SMS check)\n• Level 2 (Warning):\n  Highway Patrol + Bridge Sign\n• Level 3 (Close):\n  Engineer + Patrol + Bridge Closure",
        fc="#fff3e0", ec="#ef6c00", title_c="#e65100"
    )

    # Bottom Left: Bridge Sensors & Power
    draw_box(
        ax, 0.03, 0.08, 0.23, 0.38,
        "BRIDGE SENSORS & POWER",
        "Under-Deck Mount (HFL+1.5m):\n• JSN-SR04T Ultrasonic\n  (25-450cm, median of 7 pings)\n• DS18B20 Temp Probe\n  (speed-of-sound comp.)\n• 25V Battery Voltage Divider\n\nOff-Grid Power (5 Cloudy Days):\n• 20W 12V PV + 10A Controller\n• 12V 10Ah Li-ion (120 Wh)\n• LM2596 5V Buck + Fuses",
        fc="#f3e5f5", ec="#6a1b9a", title_c="#4a148c"
    )

    # Bottom Center: Bridge Main Controller (Edge + Variant D)
    draw_box(
        ax, 0.32, 0.12, 0.34, 0.34,
        "BRIDGE MAIN NODE (ESP32 + A7670C)",
        "• Dual-Path State Machine (Variant D):\n  final_state = max(local_state, remote_state)\n• Local Edge Logic runs autonomously\n  even if 4G link or Cloud Server fails\n• A7670C 4G LTE (B3/B5/B40) + Mast Ant.\n  + SMS Fallback for L2/L3 alerts\n• Local Outputs (Near Bridge End):\n  - P10 LED Sign ('CAUTION' / 'CLOSED')\n  - 12V Red Strobe + 103dB Hooter\n  - 12V Linear Actuator Barrier Arm 1\n  - Manual Authorised Reset Button",
        fc="#ffebee", ec="#c62828", title_c="#b71c1c", lw=2.0
    )

    # Bottom Right: Far-End Bridge Node
    draw_box(
        ax, 0.72, 0.11, 0.25, 0.35,
        "FAR-END BRIDGE NODE",
        "Across 6-Span Bridge (~150 m):\n• ESP32 + SX1278 LoRa (433 MHz)\n• Independent Solar Power:\n  - 10W 12V PV + 10A Controller\n  - 12V 5Ah Li-ion (60 Wh)\n• Far-End Outputs:\n  - 12V Red Strobe + Hooter\n  - 12V Linear Actuator Barrier Arm 2\n• Safe-state timeout if link lost",
        fc="#e0f7fa", ec="#00838f", title_c="#006064"
    )

    # Arrows
    draw_arrow(ax, 0.28, 0.77, 0.36, 0.77, "4G MQTT\n(15-min)", color="#2e7d32")
    draw_arrow(ax, 0.64, 0.77, 0.72, 0.77, "L1 / L2 / L3\nAlerts", color="#e65100")

    # Bidirectional 4G LTE between Bridge Main and Cloud
    draw_arrow(ax, 0.45, 0.46, 0.45, 0.65, "4G Telemetry\n& Heartbeat", color="#1565c0", lx=0.39, ly=0.555)
    draw_arrow(ax, 0.54, 0.65, 0.54, 0.46, "Remote State\n(Weak Signal /\nSMS Fallback)", color="#c62828", ls="--", lx=0.615, ly=0.555)

    # Sensors/Power -> Bridge Main
    draw_arrow(ax, 0.26, 0.28, 0.32, 0.28, "Echo /\n1-Wire /\n12V+5V", color="#6a1b9a")

    # Bridge Main -> Far-End via LoRa
    draw_arrow(ax, 0.66, 0.29, 0.72, 0.29, "LoRa\n433MHz", color="#00838f")

    # Fallback badge
    ax.text(
        0.49, 0.055,
        "VARIANT D FALLBACK: If 4G or Cloud is DOWN -> local_state still drives P10 sign, strobes & both barrier arms!",
        ha="center", va="center", fontsize=8.5, fontweight="bold", color="#b71c1c",
        bbox=dict(boxstyle="round,pad=0.35", fc="#fff8e1", ec="#c62828", lw=1.2)
    )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out = RESULTS_DIR / "phase2_system_diagram.png"
    fig.tight_layout()
    fig.savefig(out, dpi=200)
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
