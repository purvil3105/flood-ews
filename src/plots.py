"""Generate all Phase 4 evaluation plots at 200 dpi."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def plot_main_record(df: pd.DataFrame, sim: pd.DataFrame, events_df: pd.DataFrame, cfg: dict) -> None:
    danger = float(cfg["site_levels"]["danger_level_m"])
    warn = float(cfg["site_levels"]["warning_level_m"])
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")

    fig, ax = plt.subplots(figsize=(14, 5.2))
    ax.plot(df.index, df["bridge_clean_m"], lw=0.7, color="#1f77b4", label="Bridge stage (clean, m)")
    ax.axhline(danger, color="#d62728", ls="--", lw=1.2, label=f"Danger ({danger:.3f} m)")
    ax.axhline(warn, color="#ff7f0e", ls=":", lw=1.2, label=f"Warning ({warn:.3f} m)")
    ax.axvline(split_ts, color="black", ls="--", lw=1.5, label=f"Train/Test Split ({cfg['data']['split_date']})")

    for _, ev in events_df.iterrows():
        t0 = pd.Timestamp(ev["crossing_time"])
        t1 = pd.Timestamp(ev["last_above_time"])
        ax.axvspan(t0 - pd.Timedelta(hours=6), t1 + pd.Timedelta(hours=6), color="#d62728", alpha=0.12)

    # Mark L1, L2, L3 episode start markers
    state = sim["state"]
    for lvl, color, marker, label in [
        (1, "#2ca02c", "^", "L1 Watch start"),
        (2, "#ff7f0e", "s", "L2 Warning start"),
        (3, "#d62728", "o", "L3 Close start"),
    ]:
        starts = sim.index[(state >= lvl) & (state.shift(1).fillna(0) < lvl)]
        y_vals = df.loc[starts, "bridge_clean_m"]
        ax.scatter(starts, y_vals, s=26, color=color, marker=marker, zorder=5, label=label)

    ax.set_ylabel("Bridge Water Level (m)")
    ax.set_xlabel("Date (UTC)")
    ax.set_title("River Wharfe at Collingham (bridge gauge), 2021-2025: alert starts marked (Run B: injected faults, full logic)")
    ax.legend(loc="upper left", ncol=4, fontsize=8)
    ax.grid(alpha=0.25)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase4_main_record.png", dpi=200)
    plt.close(fig)


def plot_event_zooms(df: pd.DataFrame, sim: pd.DataFrame, t1: pd.DataFrame, cfg: dict) -> None:
    """Plot 6 key test events + 2 notable train events (HFL Event 4 + Event 1)."""
    danger = float(cfg["site_levels"]["danger_level_m"])
    warn = float(cfg["site_levels"]["warning_level_m"])
    chosen_ids = [1, 4, 11, 12, 13, 14, 15, 16]
    sub = t1[t1["event_id"].isin(chosen_ids)].reset_index(drop=True)

    fig, axes = plt.subplots(4, 2, figsize=(14, 13))
    axes = axes.flatten()
    for ax, (_, ev) in zip(axes, sub.iterrows()):
        ct = pd.Timestamp(ev["crossing_time"])
        w0, w1 = ct - pd.Timedelta(hours=18), ct + pd.Timedelta(hours=18)
        sl_df = df.loc[w0:w1]
        sl_sim = sim.loc[w0:w1]

        ax.plot(sl_df.index, sl_df["bridge_clean_m"], lw=1.6, color="#1f77b4", label="Bridge clean (m)")
        ax.plot(sl_df.index, sl_df["upstream_m"], lw=1.1, ls="-.", color="#2ca02c", alpha=0.85, label="Upstream (m)")
        ax.axhline(danger, color="#d62728", ls="--", lw=1.0)
        ax.axhline(warn, color="#ff7f0e", ls=":", lw=0.9)
        ax.axvline(ct, color="#d62728", lw=1.2, ls="-", label="Danger cross")

        if ev["l3_time"] != "MISS":
            t3 = pd.Timestamp(ev["l3_time"])
            ax.axvline(t3, color="#9467bd", lw=1.4, ls="--", label=f"L3 ({ev['l3_lead_min']:.0f}m lead)")

        ax_s = ax.twinx()
        ax_s.step(sl_sim.index, sl_sim["state"], where="post", lw=1.2, color="#111827", alpha=0.65, label="State (0-3)")
        ax_s.set_ylim(-0.2, 3.6)
        ax_s.set_yticks([0, 1, 2, 3])
        if ax in axes[1::2]:
            ax_s.set_ylabel("Alert State")

        lead_str = f"{ev['l3_lead_min']:.0f} min" if not np.isnan(ev["l3_lead_min"]) else "MISS"
        ax.set_title(f"Event {int(ev['event_id'])} ({ev['period'].upper()}) | Peak {ev['peak_m']:.2f} m | L3 lead: {lead_str}", fontsize=9.5)
        ax.grid(alpha=0.25)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H"))
        if ax == axes[0]:
            ax.legend(loc="upper left", fontsize=7.2)

    fig.suptitle("Event Zoom Windows (±18 h): Bridge & Upstream Stage, Danger Crossing, and L3 Firing", fontsize=12, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(RESULTS_DIR / "phase4_event_zooms.png", dpi=200)
    plt.close(fig)


def plot_fault_demos(df: pd.DataFrame, sim_faulty: pd.DataFrame, sim_stress: pd.DataFrame, faults_df: pd.DataFrame, cfg: dict) -> None:
    danger = float(cfg["site_levels"]["danger_level_m"])
    fig, axes = plt.subplots(3, 1, figsize=(12.5, 9.5))

    # Panel 1: Flood-window spike (SPIKE_23 or SPIKE_03)
    sp = faults_df[faults_df["notes"].str.contains("Flood-window")].iloc[0]
    sp_t = pd.Timestamp(sp["start_time"])
    w0, w1 = sp_t - pd.Timedelta(hours=6), sp_t + pd.Timedelta(hours=6)
    axes[0].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_faulty_m"], "o-", ms=3.5, lw=1.0, color="#d62728", label="Raw faulty (spike)")
    axes[0].plot(sim_faulty.loc[w0:w1].index, sim_faulty.loc[w0:w1, "b_eff_m"], lw=1.8, color="#1f77b4", label="Cleaned effective level")
    axes[0].set_ylabel("Stage (m)")
    axes[0].set_title(f"Fault 1: Single-Reading Debris Spike Rejected ({sp['fault_id']} @ {sp_t.strftime('%Y-%m-%d %H:%M')})")
    ax0r = axes[0].twinx()
    ax0r.step(sim_faulty.loc[w0:w1].index, sim_faulty.loc[w0:w1, "state"], where="post", color="#111827", alpha=0.65, label="Alert state")
    ax0r.set_ylim(-0.2, 3.5); ax0r.set_yticks([0, 1, 2, 3]); ax0r.set_ylabel("State")
    axes[0].legend(loc="upper left", fontsize=8); axes[0].grid(alpha=0.25)

    # Panel 2: 12-h stuck on rising limb (Stress Event 12)
    sr = faults_df[faults_df["fault_id"] == "STUCK_RISING_STRESS"].iloc[0]
    rs = pd.Timestamp(sr["start_time"])
    w0, w1 = rs - pd.Timedelta(hours=6), rs + pd.Timedelta(hours=18)
    axes[1].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_clean_m"], lw=1.4, ls=":", color="#2ca02c", label="True clean river (unseen)")
    axes[1].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_stress_m"], lw=1.4, color="#d62728", label="Stuck raw sensor (12 h)")
    axes[1].plot(sim_stress.loc[w0:w1].index, sim_stress.loc[w0:w1, "b_eff_m"], lw=1.8, color="#1f77b4", label="Virtual sensor fallback (b_eff)")
    axes[1].axhline(danger, color="#d62728", ls="--", lw=1.0, label="Danger level")
    axes[1].set_ylabel("Stage (m)")
    axes[1].set_title("Fault 2 (stress): sensor frozen for 12 h on the rising limb of Event 12 -> detected, virtual sensor takes over")
    ax1r = axes[1].twinx()
    ax1r.step(sim_stress.loc[w0:w1].index, sim_stress.loc[w0:w1, "state"], where="post", color="#111827", alpha=0.65)
    ax1r.set_ylim(-0.2, 3.5); ax1r.set_yticks([0, 1, 2, 3]); ax1r.set_ylabel("State")
    axes[1].legend(loc="upper left", fontsize=8); axes[1].grid(alpha=0.25)

    # Panel 3: 6-h flood-limb gap (Event 15)
    gp = faults_df[faults_df["fault_id"] == "GAP_FLOOD_TEST"].iloc[0]
    gs = pd.Timestamp(gp["start_time"])
    ge = pd.Timestamp(gp["end_time"])
    w0, w1 = gs - pd.Timedelta(hours=8), ge + pd.Timedelta(hours=14)
    axes[2].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_clean_m"], lw=1.4, ls=":", color="#2ca02c", label="True clean river")
    axes[2].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_faulty_m"], lw=1.4, color="#d62728", label="Raw faulty (6-h gap NaN)")
    axes[2].plot(sim_faulty.loc[w0:w1].index, sim_faulty.loc[w0:w1, "b_eff_m"], lw=1.8, color="#1f77b4", label="Virtual sensor fallback (b_eff)")
    axes[2].axvspan(gs, ge, color="#ff7f0e", alpha=0.14, label="6-h SILENT gap window")
    axes[2].axhline(danger, color="#d62728", ls="--", lw=1.0, label="Danger level")
    axes[2].set_ylabel("Stage (m)")
    axes[2].set_xlabel("Date / Time (UTC)")
    axes[2].set_title("Fault 3 (test Event 15): 6-h data gap on the rising limb -> virtual sensor from upstream keeps the logic running")
    ax2r = axes[2].twinx()
    ax2r.step(sim_faulty.loc[w0:w1].index, sim_faulty.loc[w0:w1, "state"], where="post", color="#111827", alpha=0.65)
    ax2r.set_ylim(-0.2, 3.5); ax2r.set_yticks([0, 1, 2, 3]); ax2r.set_ylabel("State")
    axes[2].legend(loc="upper left", fontsize=8); axes[2].grid(alpha=0.25)

    for ax in axes:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase4_fault_demo.png", dpi=200)
    plt.close(fig)


def plot_lead_bars(t1_full: pd.DataFrame, t1_local: pd.DataFrame) -> None:
    x = np.arange(len(t1_full))
    w = 0.38
    full_vals = t1_full["l3_lead_min"].fillna(-60.0).clip(lower=-75).to_numpy()
    local_vals = t1_local["l3_lead_min"].fillna(-60.0).clip(lower=-75).to_numpy()

    fig, ax = plt.subplots(figsize=(12, 4.8))
    ax.bar(x - w / 2, full_vals, width=w, color="#1f77b4", label="Full logic (bridge + upstream + virtual sensor)")
    ax.bar(x + w / 2, local_vals, width=w, color="#ff7f0e", alpha=0.85, label="Bridge-only edge logic (Variant D, network down)")
    ax.axhline(60.0, color="#d62728", ls="--", lw=1.5, label="60-minute target")
    ax.axhline(0.0, color="black", lw=0.8)

    # Mark train/test boundary between Event 10 and Event 11
    n_train = int((t1_full["period"] == "train").sum())
    top = max(355.0, float(np.nanmax(full_vals)) + 40)
    ax.set_ylim(-80, top)
    ax.axvline(n_train - 0.5, color="black", ls=":", lw=1.4)
    ax.text(n_train - 0.65, top - 25, "<- Train (2021-2023)", ha="right", fontsize=8.5, fontweight="bold")
    ax.text(n_train - 0.35, top - 25, "Test (2024-2025) ->", ha="left", fontsize=8.5, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([f"E{int(eid)}" for eid in t1_full["event_id"]])
    ax.set_xlabel("Flood Event ID")
    ax.set_ylabel("L3 Lead Time Before Danger Crossing (min)")
    ax.set_title("L3 Warning Lead Time per Flood Event: Full Logic vs Local-Only Fallback (Variant D)")
    ax.legend(loc="upper left", fontsize=8.2)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase4_lead_time_bars.png", dpi=200)
    plt.close(fig)


def plot_tradeoff_curve(cfg: dict) -> None:
    sweep = pd.read_csv(RESULTS_DIR / "tuning_sweep_train.csv")
    p = cfg["alert_logic"]["params"]

    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    sc = ax.scatter(
        sweep["L3_false_per_yr"],
        sweep["L3_median_lead"],
        c=sweep["L3_hits"],
        cmap="viridis",
        alpha=0.75,
        s=45,
        label="Grid candidates (Train 2021-2023)",
    )
    cbar = fig.colorbar(sc, ax=ax)
    cbar.set_label("Train events with L3 lead >= 60 min")

    sel = sweep[
        (sweep["pred_horizon_steps"] == p["pred_horizon_steps"])
        & (sweep["margin3_up_mm"] == p["margin3_up_mm"])
        & (sweep["m3_rate_mm"] == p["m3_rate_mm"])
        & (sweep["rr3_mm_h"] == p["rr3_mm_h"])
        & (sweep["m3_direct_mm"] == p["m3_direct_mm"])
    ]
    if not sel.empty:
        r = sel.iloc[0]
        ax.scatter(
            [r["L3_false_per_yr"]],
            [r["L3_median_lead"]],
            s=170,
            color="#d62728",
            marker="*",
            edgecolor="black",
            zorder=6,
            label=f"Frozen operating point ({r['L3_false_per_yr']:.2f} FA/yr, {r['L3_median_lead']:.0f} min)",
        )

    ax.axvline(2.0, color="#d62728", ls="--", lw=1.2, label="Brief limit (2 false L3 / year)")
    ax.axvline(1.0, color="#6b7280", ls=":", lw=1.2, label="Tuning cap used (1 / year, headroom)")
    ax.set_xlabel("Train False Level 3 Alarms per Year (strict)")
    ax.set_ylabel("Median L3 Lead Time on Train Events (min)")
    ax.set_title(f"L3 Trade-off on the Training Years Only ({len(sweep)} parameter combinations)")
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase4_tradeoff_curve.png", dpi=200)
    plt.close(fig)


def main() -> None:
    cfg = load_config()
    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    sim_faulty = pd.read_csv(PROCESSED_DIR / "sim_faulty_full.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    sim_stress = pd.read_csv(PROCESSED_DIR / "sim_stress_full.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    events_df = pd.read_csv(RESULTS_DIR / "flood_events.csv")
    faults_df = pd.read_csv(RESULTS_DIR / "faults.csv")
    t1_full = pd.read_csv(RESULTS_DIR / "table1_events_B_faulty_full.csv")
    t1_local = pd.read_csv(RESULTS_DIR / "table1_events_C_faulty_local.csv")

    plot_main_record(df, sim_faulty, events_df, cfg)
    plot_event_zooms(df, sim_faulty, t1_full, cfg)
    plot_fault_demos(df, sim_faulty, sim_stress, faults_df, cfg)
    plot_lead_bars(t1_full, t1_local)
    plot_tradeoff_curve(cfg)
    print("All Phase 4 plots saved to results/.")


if __name__ == "__main__":
    main()
