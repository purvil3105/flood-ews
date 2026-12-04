"""Variant C: pier-tilt (scour) alert that works on its own, even when the water is low.

Simulated tilt readings (no public pier-tilt data exists). Every setting is an assumption and is
listed in TILT_ASSUMPTIONS and written to results/variantC_assumptions.csv.

Signal model (15-min samples, test years 2024-2025, real hourly air temperature from the record):
    tilt = thermal(T) + noise + scour_drift(t) (+ a 2-day dead-sensor gap and 6 spikes)
Alert rule (integer milli-degrees, runs on the bridge ESP32 next to the flood logic):
    1. thermal removal: 24-h moving mean (cancels the daily cycle) of valid samples
    2. baseline: median of the 24-h means over the previous 30 days, frozen while any alert is on
    3. INSPECT (engineer, like L2) if |delta| >= 50 mdeg for 6 h, or 48-h drift >= 20 mdeg/day
       CLOSE (barrier + red lights, like L3) if |delta| >= 150 mdeg for 2 h
    4. CLOSE latches until an engineer resets it after inspection (structural alerts never auto-clear)
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from utils import PROJECT_ROOT, load_config

PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
RESULTS_DIR = PROJECT_ROOT / "results"

TILT_ASSUMPTIONS = {
    "pier_height_m": 8.0,
    "sensor": "biaxial MEMS inclinometer on the pier cap (SCL3300-class), IP67 box",
    "noise_sd_mdeg": 3.0,
    "thermal_coeff_mdeg_per_C": 1.5,        # tilt per degC of air-temperature swing about its 7-day mean
    "thermal_lag_h": 2,                      # concrete lags the air temperature
    "scour_start_after_peak_h": 12,          # drift starts as the flood recedes
    "scour_rate_fast_mdeg_day": 25.0,        # first 5 days
    "scour_rate_slow_mdeg_day": 8.0,         # afterwards, for 25 days
    "inspect_mdeg": 50, "inspect_persist_h": 6, "drift_rate_mdeg_day": 20,
    "close_mdeg": 150, "close_persist_h": 2,
    "close_basis": "0.15 deg on an 8 m pier moves the cap ~21 mm, close to typical bearing/joint tolerance (set by the bridge engineer)",
}


def simulate_tilt(df: pd.DataFrame, scour_peak: pd.Timestamp | None, rng, thermal_scale: float = 1.0, noise_scale: float = 1.0) -> pd.Series:
    a = TILT_ASSUMPTIONS
    t = df["temp_c"].interpolate(limit=24).bfill().ffill()
    t_dev = (t - t.rolling(7 * 96, min_periods=96).mean().bfill()).shift(a["thermal_lag_h"] * 4).bfill()
    tilt = a["thermal_coeff_mdeg_per_C"] * thermal_scale * t_dev
    tilt = tilt + rng.normal(0, a["noise_sd_mdeg"] * noise_scale, len(df))
    if scour_peak is not None:
        start = scour_peak + pd.Timedelta(hours=a["scour_start_after_peak_h"])
        days = ((df.index - start).total_seconds() / 86400.0).to_numpy()
        fast = np.clip(days, 0, 5) * a["scour_rate_fast_mdeg_day"]
        slow = np.clip(days - 5, 0, 25) * a["scour_rate_slow_mdeg_day"]
        tilt = tilt + fast + slow
    return tilt.round(0)


def tilt_alert(tilt: pd.Series) -> pd.DataFrame:
    a = TILT_ASSUMPTIONS
    v = tilt.to_numpy()
    n = len(v)
    win = 96
    state = np.zeros(n, dtype=int)
    delta_out = np.full(n, np.nan)
    base_out = np.full(n, np.nan)
    daily_means: list[float] = []
    buf: list[float] = []
    base = np.nan
    st = 0
    p_ins = p_cls = 0
    for i in range(n):
        x = v[i]
        if not np.isnan(x):
            buf.append(x)
        if len(buf) > win:
            buf.pop(0)
        if len(buf) < win // 2:
            state[i] = st
            continue
        ma = float(np.mean(buf))
        if i % 96 == 0:
            daily_means.append(ma)
            if st == 0 and len(daily_means) >= 30:
                base = float(np.median(daily_means[-30:]))
        if np.isnan(base):
            state[i] = st
            continue
        d = ma - base
        drift = (daily_means[-1] - daily_means[-3]) / 2.0 if len(daily_means) >= 3 else 0.0
        p_ins = p_ins + 1 if (abs(d) >= a["inspect_mdeg"] or drift >= a["drift_rate_mdeg_day"]) else 0
        p_cls = p_cls + 1 if abs(d) >= a["close_mdeg"] else 0
        if p_cls >= a["close_persist_h"] * 4:
            st = 2
        elif p_ins >= a["inspect_persist_h"] * 4 and st < 1:
            st = 1
        state[i] = st
        delta_out[i] = d
        base_out[i] = base
    return pd.DataFrame({"tilt_mdeg": v, "delta_mdeg": delta_out, "baseline_mdeg": base_out, "tilt_state": state}, index=tilt.index)


def main() -> None:
    cfg = load_config()
    seed = int(cfg["seed"])
    df = pd.read_csv(PROCESSED_DIR / "wharfe_faulty_15min.csv", parse_dates=["timestamp_utc"], index_col="timestamp_utc")
    df = df[df.index >= pd.Timestamp(cfg["data"]["split_date"], tz="UTC")]
    events = pd.read_csv(RESULTS_DIR / "flood_events.csv")
    test_ev = events[events["period"] == "test"]
    peak_ev = test_ev.loc[test_ev["peak_m"].idxmax()]
    peak_t = pd.Timestamp(peak_ev["peak_time"])

    rng = np.random.default_rng([seed, 3])
    tilt = simulate_tilt(df, peak_t, rng)
    dead0 = peak_t + pd.Timedelta(days=40)
    tilt.loc[dead0: dead0 + pd.Timedelta(days=2)] = np.nan                       # dead sensor for 2 days
    spike_idx = rng.choice(np.arange(200, len(tilt) - 200), size=6, replace=False)
    tilt.iloc[spike_idx] = tilt.iloc[spike_idx] + rng.choice([-1, 1], 6) * 400  # 0.4 deg single spikes
    res = tilt_alert(tilt)

    rows = []
    for name, ts in [("INSPECT", 1), ("CLOSE", 2)]:
        hit = res.index[res["tilt_state"] >= ts]
        t0 = hit[0] if len(hit) else None
        rows.append({
            "alert": name,
            "first_fired": t0.isoformat() if t0 is not None else "never",
            "hours_after_flood_peak": round((t0 - peak_t).total_seconds() / 3600, 1) if t0 is not None else None,
            "bridge_level_at_alert_m": round(float(df.loc[t0, "bridge_clean_m"]), 2) if t0 is not None else None,
            "below_warning_level": bool(df.loc[t0, "bridge_clean_m"] < cfg["site_levels"]["warning_level_m"]) if t0 is not None else None,
        })
    # False-alarm checks: same two years, no scour, with harsher thermal swing / noise
    for label, ts, ns in [("no scour (nominal)", 1.0, 1.0), ("no scour, 2x thermal", 2.0, 1.0), ("no scour, 3x noise", 1.0, 3.0)]:
        r2 = tilt_alert(simulate_tilt(df, None, np.random.default_rng([seed, 4]), ts, ns))
        on = (r2["tilt_state"] >= 1).to_numpy()
        rows.append({"alert": f"False INSPECT episodes, {label}", "first_fired": int(np.sum(on[1:] & ~on[:-1]) + on[0]),
                     "hours_after_flood_peak": None, "bridge_level_at_alert_m": None, "below_warning_level": None})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS_DIR / "variantC_tilt_results.csv", index=False)
    pd.DataFrame([{"assumption": k, "value": v} for k, v in TILT_ASSUMPTIONS.items()]).to_csv(
        RESULTS_DIR / "variantC_assumptions.csv", index=False)
    print(out.to_string(index=False))

    w0, w1 = peak_t - pd.Timedelta(days=5), peak_t + pd.Timedelta(days=25)
    s = res.loc[w0:w1]
    fig, ax = plt.subplots(3, 1, figsize=(12, 8.5), sharex=True, gridspec_kw={"height_ratios": [1, 1.4, 0.6]})
    ax[0].plot(df.loc[w0:w1].index, df.loc[w0:w1, "bridge_clean_m"], color="#1f77b4", lw=1.2)
    ax[0].axhline(cfg["site_levels"]["danger_level_m"], color="#d62728", ls="--", lw=1, label="Danger")
    ax[0].axhline(cfg["site_levels"]["warning_level_m"], color="#ff7f0e", ls=":", lw=1, label="Warning")
    ax[0].set_ylabel("Bridge level (m)")
    ax[0].legend(loc="upper right", fontsize=8)
    ax[0].set_title(f"Variant C: scour tilt after the {peak_t:%Y-%m-%d} flood (simulated pier tilt; the river is low when it fires)")
    ax[1].plot(s.index, s["tilt_mdeg"], color="#9ca3af", lw=0.6, label="Raw tilt (thermal cycle + noise + spikes)")
    ax[1].plot(s.index, s["baseline_mdeg"] + s["delta_mdeg"], color="#111827", lw=1.5, label="24-h mean")
    ax[1].plot(s.index, s["baseline_mdeg"], color="#2ca02c", lw=1.2, ls="--", label="30-day baseline (frozen in alert)")
    b = s["baseline_mdeg"]
    ax[1].plot(s.index, b + TILT_ASSUMPTIONS["inspect_mdeg"], color="#ff7f0e", ls=":", lw=1.2, label="INSPECT (+50 mdeg)")
    ax[1].plot(s.index, b + TILT_ASSUMPTIONS["close_mdeg"], color="#d62728", ls=":", lw=1.2, label="CLOSE (+150 mdeg)")
    ax[1].set_ylabel("Tilt (milli-degrees)")
    ax[1].set_ylim(-150, 450)
    ax[1].legend(loc="upper left", fontsize=7.5, ncol=2)
    ax[2].step(s.index, s["tilt_state"], where="post", color="#d62728")
    ax[2].set_yticks([0, 1, 2])
    ax[2].set_yticklabels(["OK", "INSPECT", "CLOSE"])
    for a_ in ax:
        a_.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(RESULTS_DIR / "variantC_tilt.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
