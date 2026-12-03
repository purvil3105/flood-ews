"""Clean, align, and process River Wharfe 15-min levels and Open-Meteo rainfall.

Outputs:
- data/processed/wharfe_15min.csv
- results/flood_events.csv
- results/phase1_river_overview.png
- results/phase1_lag_xcorr.png
- Updates locked site_levels and measured_lag_minutes in config.yaml
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from utils import PROJECT_ROOT, load_config, save_config

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"


def load_ea_raw(prefix: str, start_year: int, end_year: int, full_idx: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series, dict[str, int]]:
    frames = []
    for yr in range(start_year, end_year + 1):
        p = RAW_DIR / f"{prefix}_{yr}.csv"
        if not p.exists():
            raise FileNotFoundError(f"Missing raw file {p}. Run fetch_data.py first.")
        frames.append(pd.read_csv(p, usecols=lambda c: c in {"dateTime", "value", "quality"}))

    df = pd.concat(frames, ignore_index=True)
    df["dt"] = pd.to_datetime(df["dateTime"], utc=True, errors="coerce")
    df["val"] = pd.to_numeric(df["value"], errors="coerce")
    df["quality"] = df["quality"].fillna("Unknown").astype(str)

    q_counts = df["quality"].value_counts().to_dict()
    bad_q = df["quality"].str.lower().isin({"missing", "suspect", "rejected", "bad"})
    df.loc[bad_q, "val"] = np.nan

    df = df.dropna(subset=["dt"]).sort_values("dt").drop_duplicates(subset=["dt"], keep="last").set_index("dt")
    levels = df["val"].reindex(full_idx)
    qualities = df["quality"].reindex(full_idx).fillna("MissingGrid")
    return levels, qualities, {str(k): int(v) for k, v in q_counts.items()}


def load_open_meteo_raw(prefix: str, start_year: int, end_year: int, full_idx: pd.DatetimeIndex) -> pd.DataFrame:
    rows = []
    for yr in range(start_year, end_year + 1):
        p = RAW_DIR / f"{prefix}_{yr}.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        hourly = data["hourly"]
        part = pd.DataFrame(
            {
                "dt": pd.to_datetime(hourly["time"], utc=True),
                "precip_mm": pd.to_numeric(hourly["precipitation"], errors="coerce"),
                "rain_mm": pd.to_numeric(hourly["rain"], errors="coerce"),
                "temp_c": pd.to_numeric(hourly["temperature_2m"], errors="coerce"),
            }
        )
        rows.append(part)
    df = pd.concat(rows, ignore_index=True).sort_values("dt").drop_duplicates(subset=["dt"], keep="last").set_index("dt")
    # Forward-fill hourly values across the 4 sub-hourly 15-min steps (causal, no look-ahead)
    return df.reindex(full_idx, method="ffill")


def compute_rise_xcorr(upstream: pd.Series, bridge: pd.Series, max_hours: int = 24) -> pd.DataFrame:
    du = upstream.diff()
    db = bridge.diff()
    rows = []
    for lag_steps in range(0, max_hours * 4 + 1):
        shifted = du.shift(lag_steps)
        valid = shifted.notna() & db.notna()
        corr = float(np.corrcoef(shifted[valid], db[valid])[0, 1]) if valid.sum() > 100 else np.nan
        rows.append({"lag_steps": lag_steps, "lag_minutes": lag_steps * 15, "corr_rise": corr})
    return pd.DataFrame(rows)


def extract_flood_events(
    bridge: pd.Series,
    danger_level: float,
    merge_gap_hours: int,
    split_ts: pd.Timestamp,
) -> pd.DataFrame:
    above = (bridge >= danger_level).fillna(False)
    gap_steps = merge_gap_hours * 4
    events: list[dict[str, Any]] = []
    in_ev = False
    below_count = 0

    for ts, is_above in above.items():
        val = float(bridge.loc[ts]) if pd.notna(bridge.loc[ts]) else np.nan
        if is_above:
            if not in_ev:
                events.append(
                    {
                        "start_time": ts,
                        "last_above_time": ts,
                        "peak_time": ts,
                        "peak_m": val,
                    }
                )
                in_ev = True
            else:
                events[-1]["last_above_time"] = ts
                if not np.isnan(val) and val > events[-1]["peak_m"]:
                    events[-1]["peak_m"] = val
                    events[-1]["peak_time"] = ts
            below_count = 0
        elif in_ev:
            below_count += 1
            if below_count >= gap_steps:
                in_ev = False

    rows = []
    for i, ev in enumerate(events, 1):
        dur_h = (ev["last_above_time"] - ev["start_time"]).total_seconds() / 3600.0 + 0.25
        period = "train" if ev["start_time"] < split_ts else "test"
        rows.append(
            {
                "event_id": i,
                "period": period,
                "crossing_time": ev["start_time"].isoformat(),
                "last_above_time": ev["last_above_time"].isoformat(),
                "peak_time": ev["peak_time"].isoformat(),
                "peak_m": round(ev["peak_m"], 3),
                "duration_above_danger_h": round(dur_h, 2),
            }
        )
    return pd.DataFrame(rows)


def make_phase1_plots(
    df: pd.DataFrame,
    events_df: pd.DataFrame,
    xcorr_df: pd.DataFrame,
    cfg: dict[str, Any],
) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    warn = cfg["site_levels"]["warning_level_m"]
    danger = cfg["site_levels"]["danger_level_m"]
    hfl = cfg["site_levels"]["hfl_m"]
    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    br_name = cfg["stations"]["bridge"]["name"]
    up_name = cfg["stations"]["upstream"]["name"]
    river = cfg["stations"]["river_name"]

    # 1. Full 5-year overview plot (Bridge + Upstream + Split + Danger Events)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7.5), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]})

    ax1.plot(df.index, df["bridge_m"], lw=0.7, color="#1f77b4", label=f"Bridge: {br_name} (m)")
    ax1.axhline(danger, color="#d62728", ls="--", lw=1.2, label=f"Danger (99.5%): {danger:.3f} m")
    ax1.axhline(warn, color="#ff7f0e", ls=":", lw=1.2, label=f"Warning (98%): {warn:.3f} m")
    ax1.axhline(hfl, color="#7f7f7f", ls="-.", lw=0.9, label=f"HFL: {hfl:.3f} m")
    ax1.axvline(split_ts, color="black", ls="--", lw=1.5, label=f"Train/Test Split ({cfg['data']['split_date']})")

    for _, ev in events_df.iterrows():
        t0 = pd.Timestamp(ev["crossing_time"])
        t1 = pd.Timestamp(ev["last_above_time"])
        ax1.axvspan(t0 - pd.Timedelta(hours=6), t1 + pd.Timedelta(hours=6), color="#d62728", alpha=0.14)
        ax1.scatter([pd.Timestamp(ev["peak_time"])], [ev["peak_m"]], color="#d62728", s=18, zorder=5)

    ax1.set_ylabel("Stage (m)")
    ax1.set_title(f"{river}: {up_name} (Upstream) -> {br_name} (Bridge), 2021-2025 (15-min)")
    ax1.legend(loc="upper left", ncol=3, fontsize=8)
    ax1.grid(alpha=0.25)

    ax2.plot(df.index, df["upstream_m"], lw=0.7, color="#2ca02c", label=f"Upstream: {up_name} (m)")
    ax2.axvline(split_ts, color="black", ls="--", lw=1.5)
    ax2_r = ax2.twinx()
    ax2_r.bar(df.index[::4], df["bridge_precip_mm_h"].iloc[::4], width=0.04, color="#17becf", alpha=0.45, label="Hourly precip (mm/h)")
    ax2_r.set_ylabel("Precip (mm/h)")
    ax2.set_ylabel("Upstream Stage (m)")
    ax2.set_xlabel("Date (UTC)")
    ax2.legend(loc="upper left", fontsize=8)
    ax2.grid(alpha=0.25)
    ax2.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))

    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase1_river_overview.png", dpi=200)
    plt.close(fig)

    # 2. Lag cross-correlation plot
    best_row = xcorr_df.loc[xcorr_df["corr_rise"].idxmax()]
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    ax.plot(xcorr_df["lag_minutes"] / 60.0, xcorr_df["corr_rise"], lw=1.8, color="#1f77b4")
    ax.axvline(best_row["lag_minutes"] / 60.0, color="#d62728", ls="--", lw=1.3,
               label=f"Peak lag = {int(best_row['lag_minutes'])} min ({best_row['lag_minutes']/60:.2f} h), r = {best_row['corr_rise']:.3f}")
    ax.set_xlabel("Lag from Upstream to Bridge (hours)")
    ax.set_ylabel("Cross-correlation of 15-min rise")
    ax.set_title(f"{river}: Upstream ({up_name}) -> Bridge ({br_name}) Flood-Wave Travel Lag")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "phase1_lag_xcorr.png", dpi=200)
    plt.close(fig)


def prepare_all() -> pd.DataFrame:
    cfg = load_config()
    start_date = cfg["data"]["start_date"]
    end_date = cfg["data"]["end_date"]
    start_year = int(start_date[:4])
    end_year = int(end_date[:4])

    full_idx = pd.date_range(f"{start_date}T00:00:00Z", f"{end_date}T23:45:00Z", freq="15min", tz="UTC")
    br_lvl, br_q, br_q_counts = load_ea_raw("bridge", start_year, end_year, full_idx)
    up_lvl, up_q, up_q_counts = load_ea_raw("upstream", start_year, end_year, full_idx)
    rain_br = load_open_meteo_raw("rain_bridge", start_year, end_year, full_idx)
    rain_up = load_open_meteo_raw("rain_upstream", start_year, end_year, full_idx)

    print("Bridge quality counts:", br_q_counts)
    print("Upstream quality counts:", up_q_counts)

    # Datum shift sanity check
    print("Bridge yearly medians:", {int(k): round(float(v), 3) for k, v in br_lvl.groupby(br_lvl.index.year).median().items()})
    print("Upstream yearly medians:", {int(k): round(float(v), 3) for k, v in up_lvl.groupby(up_lvl.index.year).median().items()})

    valid_br = br_lvl.dropna()
    med_m = round(float(valid_br.median()), 3)
    warn_m = round(float(valid_br.quantile(0.98)), 3)
    danger_m = round(float(valid_br.quantile(0.995)), 3)
    hfl_m = round(float(valid_br.max()), 3)
    deck_m = round(hfl_m + 1.5, 3)

    xcorr_df = compute_rise_xcorr(up_lvl, br_lvl, max_hours=24)
    best_lag_min = int(xcorr_df.loc[xcorr_df["corr_rise"].idxmax(), "lag_minutes"])

    cfg["stations"]["measured_lag_minutes"] = best_lag_min
    cfg["site_levels"]["median_m"] = med_m
    cfg["site_levels"]["warning_level_m"] = warn_m
    cfg["site_levels"]["danger_level_m"] = danger_m
    cfg["site_levels"]["hfl_m"] = hfl_m
    cfg["site_levels"]["deck_bottom_m"] = deck_m
    save_config(cfg)

    df = pd.DataFrame(
        {
            "bridge_m": br_lvl,
            "upstream_m": up_lvl,
            "bridge_precip_mm_h": rain_br["precip_mm"],
            "upstream_precip_mm_h": rain_up["precip_mm"],
            "temp_c": rain_br["temp_c"],
            "bridge_quality": br_q,
            "upstream_quality": up_q,
        },
        index=full_idx,
    )
    df.index.name = "timestamp_utc"

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    out_csv = PROCESSED_DIR / "wharfe_15min.csv"
    df.to_csv(out_csv)

    split_ts = pd.Timestamp(cfg["data"]["split_date"], tz="UTC")
    events_df = extract_flood_events(
        br_lvl,
        danger_level=danger_m,
        merge_gap_hours=int(cfg["site_levels"]["event_merge_gap_hours"]),
        split_ts=split_ts,
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    events_df.to_csv(RESULTS_DIR / "flood_events.csv", index=False)

    make_phase1_plots(df, events_df, xcorr_df, cfg)

    print(f"\nLocked thresholds in config.yaml: median={med_m}m, warn={warn_m}m, danger={danger_m}m, HFL={hfl_m}m, deck={deck_m}m, lag={best_lag_min}min")
    print(f"Saved {out_csv} ({len(df)} rows) and {len(events_df)} flood events ({(events_df['period']=='train').sum()} train, {(events_df['period']=='test').sum()} test).")
    return df


if __name__ == "__main__":
    prepare_all()
