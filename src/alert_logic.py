"""Single-source-of-truth alert state machine for Flood EWS (integer mm / mm/h).

Designed so Python simulation and ESP32 C++ firmware achieve 100% sample parity.
All levels are stored as integer millimetres (-1 represents missing/invalid) and
all rates as integer mm/h.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AlertConfig:
    # Site levels (mm)
    warning_level_mm: int
    danger_level_mm: int
    deck_bottom_mm: int

    # Timing / geometry
    lag_steps: int = 28                  # 420 min / 15 min
    pred_horizon_steps: int = 8          # 120 min / 15 min lookahead via upstream wave in transit
    hysteresis_clear_steps: int = 8      # 2 hours = 8 samples

    # Data handling
    max_step_mm: int = 600               # Max plausible 15-min jump (train max clean diff = 407 mm)
    silent_samples: int = 2              # >= 30 min missing -> SILENT
    stuck_fast_samples: int = 12         # >= 3 h identical while active -> STUCK
    stuck_abs_samples: int = 32          # >= 8 h exact identical anywhere -> STUCK
    stuck_up_chg_mm: int = 100
    stuck_high_stage_mm: int = 900

    # Virtual sensor: bridge_hat_mm = (vs_slope_milli * u_mm) // 1000 + vs_intercept_mm
    vs_slope_milli: int = 1602
    vs_intercept_mm: int = 32
    vs_fault_margin_mm: int = 200        # Conservative positive margin when bridge sensor STUCK/SILENT

    # L1 (Watch) thresholds
    rain_6h_l1_tenth_mm: int = 100       # 10.0 mm in 6h
    urate1_l1_mm_h: int = 150
    rate1_l1_mm_h: int = 200
    m1_warn_margin_mm: int = 600

    # L2 (Warning) thresholds
    m2_up_margin_mm: int = 250
    m2_rate_margin_mm: int = 500
    rr2_mm_h: int = 300
    ur2_mm_h: int = 300
    u_warn_mm: int = 1200

    # L3 (Close) thresholds
    m3_direct_mm: int = 100              # Fire L3 if b_eff >= danger - m3_direct_mm
    margin3_up_mm: int = 150             # Fire L3 if pred_up >= danger - margin3_up_mm
    m3_rate_mm: int = 650                # Fire L3 if b_eff >= danger - m3_rate_mm AND rate1 >= rr3_mm_h
    rr3_mm_h: int = 400
    margin3_fault_mm: int = 300          # Conservative L3 upstream threshold when bridge sensor STUCK/SILENT

    # Hysteresis clear margins (below raise threshold)
    clear_margin3_mm: int = 300
    clear_margin2_mm: int = 300
    clear_margin1_mm: int = 500
    clear_max_rate_mm_h: int = 100

    # Mode: "full" (cloud + upstream + virtual sensor) or "local" (Variant D bridge-only fallback)
    mode: str = "full"

    @classmethod
    def from_dict(cls, cfg: dict[str, Any], mode: str = "full") -> "AlertConfig":
        sl = cfg["site_levels"]
        al = cfg.get("alert_logic", {})
        p = al.get("params", {})
        return cls(
            warning_level_mm=int(round(float(sl["warning_level_m"]) * 1000)),
            danger_level_mm=int(round(float(sl["danger_level_m"]) * 1000)),
            deck_bottom_mm=int(round(float(sl["deck_bottom_m"]) * 1000)),
            lag_steps=int(cfg["stations"]["measured_lag_minutes"]) // 15,
            pred_horizon_steps=int(p.get("pred_horizon_steps", 8)),
            hysteresis_clear_steps=int(al.get("hysteresis_clear_hours", 2)) * 4,
            max_step_mm=int(p.get("max_step_mm", 600)),
            silent_samples=int(p.get("silent_samples", 2)),
            stuck_fast_samples=int(p.get("stuck_fast_samples", 12)),
            stuck_abs_samples=int(p.get("stuck_abs_samples", 32)),
            stuck_up_chg_mm=int(p.get("stuck_up_chg_mm", 100)),
            stuck_high_stage_mm=int(p.get("stuck_high_stage_mm", 900)),
            vs_slope_milli=int(p.get("vs_slope_milli", 1602)),
            vs_intercept_mm=int(p.get("vs_intercept_mm", 32)),
            vs_fault_margin_mm=int(p.get("vs_fault_margin_mm", 200)),
            rain_6h_l1_tenth_mm=int(p.get("rain_6h_l1_tenth_mm", 100)),
            urate1_l1_mm_h=int(p.get("urate1_l1_mm_h", 150)),
            rate1_l1_mm_h=int(p.get("rate1_l1_mm_h", 200)),
            m1_warn_margin_mm=int(p.get("m1_warn_margin_mm", 600)),
            m2_up_margin_mm=int(p.get("m2_up_margin_mm", 250)),
            m2_rate_margin_mm=int(p.get("m2_rate_margin_mm", 500)),
            rr2_mm_h=int(p.get("rr2_mm_h", 300)),
            ur2_mm_h=int(p.get("ur2_mm_h", 300)),
            u_warn_mm=int(p.get("u_warn_mm", 1200)),
            m3_direct_mm=int(p.get("m3_direct_mm", 100)),
            margin3_up_mm=int(p.get("margin3_up_mm", 150)),
            m3_rate_mm=int(p.get("m3_rate_mm", 650)),
            rr3_mm_h=int(p.get("rr3_mm_h", 400)),
            margin3_fault_mm=int(p.get("margin3_fault_mm", 300)),
            clear_margin3_mm=int(p.get("clear_margin3_mm", 300)),
            clear_margin2_mm=int(p.get("clear_margin2_mm", 300)),
            clear_margin1_mm=int(p.get("clear_margin1_mm", 500)),
            clear_max_rate_mm_h=int(p.get("clear_max_rate_mm_h", 100)),
            mode=mode,
        )


@dataclass
class AlertState:
    state: int = 0
    clear_streak: int = 0

    # Bridge cleaning state
    b_last_clean_mm: int = -1
    b_last_raw_mm: int = -1
    b_pending_spike_mm: int = -1
    b_missing_streak: int = 0
    b_stuck_streak: int = 0
    b_was_down: bool = False
    b_hist: deque[int] = field(default_factory=lambda: deque(maxlen=16))

    # Upstream cleaning state
    u_last_clean_mm: int = -1
    u_pending_spike_mm: int = -1
    u_missing_streak: int = 0
    u_hist: deque[int] = field(default_factory=lambda: deque(maxlen=48))


@dataclass
class StepOutput:
    state: int
    health: str             # OK | SPIKE | STUCK | SILENT
    device_fault: bool
    b_clean_mm: int
    b_eff_mm: int
    pred_up_mm: int
    rate1_mm_h: int
    urate1_mm_h: int


def _clean_sample(
    raw_mm: int,
    last_clean_mm: int,
    pending_mm: int,
    missing_streak: int,
    deck_bottom_mm: int,
    max_step_mm: int,
) -> tuple[int, int, int, int, bool, bool]:
    """Causal physical-bounds + 2-sample spike confirmation.

    Returns (clean_mm, new_last_clean, new_pending, new_missing_streak, is_valid_raw, is_spike).
    """
    if raw_mm < 0 or raw_mm > deck_bottom_mm:
        return last_clean_mm, last_clean_mm, -1, missing_streak + 1, False, False

    if last_clean_mm < 0:
        return raw_mm, raw_mm, -1, 0, True, False

    if abs(raw_mm - last_clean_mm) <= max_step_mm:
        return raw_mm, raw_mm, -1, 0, True, False

    if pending_mm >= 0 and abs(raw_mm - pending_mm) <= max_step_mm:
        # Two consecutive agreeing samples confirm a genuine extreme rise/fall
        return raw_mm, raw_mm, -1, 0, True, False

    # Candidate single-reading spike: hold previous clean level for 1 step
    return last_clean_mm, last_clean_mm, raw_mm, 0, True, True


def step_alert_logic(
    st: AlertState,
    cfg: AlertConfig,
    raw_bridge_mm: int,
    raw_upstream_mm: int = -1,
    rain_6h_tenth_mm: int = 0,
) -> StepOutput:
    """Advance the flood alert state machine by one 15-minute sample."""
    # 1. Clean bridge reading
    b_clean, st.b_last_clean_mm, st.b_pending_spike_mm, st.b_missing_streak, b_valid_raw, b_spike = _clean_sample(
        raw_bridge_mm,
        st.b_last_clean_mm,
        st.b_pending_spike_mm,
        st.b_missing_streak,
        cfg.deck_bottom_mm,
        cfg.max_step_mm,
    )

    # 2. Clean upstream reading (if in full mode)
    u_clean = -1
    if cfg.mode == "full":
        u_clean, st.u_last_clean_mm, st.u_pending_spike_mm, st.u_missing_streak, _, _ = _clean_sample(
            raw_upstream_mm,
            st.u_last_clean_mm,
            st.u_pending_spike_mm,
            st.u_missing_streak,
            cfg.deck_bottom_mm,
            cfg.max_step_mm,
        )
        if u_clean >= 0:
            st.u_hist.append(u_clean)

    # 3. Stuck sensor tracking on raw bridge reading
    if b_valid_raw:
        if st.b_last_raw_mm >= 0 and abs(raw_bridge_mm - st.b_last_raw_mm) <= 1:
            st.b_stuck_streak += 1
        else:
            st.b_stuck_streak = 1
        st.b_last_raw_mm = raw_bridge_mm
    else:
        st.b_stuck_streak = 0
        st.b_last_raw_mm = -1

    # Check upstream-lagged activity for fast 3-h stuck confirmation
    u_lag_range = 0
    if cfg.mode == "full" and len(st.u_hist) >= cfg.lag_steps + 12:
        # Slice covering [t - lag - 11 .. t - lag]
        u_list = list(st.u_hist)
        end_i = len(u_list) - cfg.lag_steps
        start_i = max(0, end_i - 12)
        seg = u_list[start_i:end_i]
        if seg:
            u_lag_range = max(seg) - min(seg)

    is_silent = st.b_missing_streak >= cfg.silent_samples
    is_stuck = (
        st.b_stuck_streak >= cfg.stuck_fast_samples
        and (u_lag_range > cfg.stuck_up_chg_mm or (b_valid_raw and raw_bridge_mm > cfg.stuck_high_stage_mm))
    ) or (st.b_stuck_streak >= cfg.stuck_abs_samples)

    if is_silent:
        health = "SILENT"
    elif is_stuck:
        health = "STUCK"
    elif b_spike:
        health = "SPIKE"
    else:
        health = "OK"

    device_fault = health in {"SPIKE", "STUCK", "SILENT"}

    # 4. Virtual sensor estimation & upstream prediction
    b_hat_now = -1
    pred_up_mm = -1
    urate1 = 0
    if cfg.mode == "full" and len(st.u_hist) > 0:
        u_list = list(st.u_hist)
        if len(u_list) > cfg.lag_steps:
            u_lag_now = u_list[-1 - cfg.lag_steps]
            b_hat_now = (cfg.vs_slope_milli * u_lag_now) // 1000 + cfg.vs_intercept_mm
        else:
            b_hat_now = (cfg.vs_slope_milli * u_list[0]) // 1000 + cfg.vs_intercept_mm

        lookback = max(0, cfg.lag_steps - cfg.pred_horizon_steps)
        if len(u_list) > lookback:
            u_transit = u_list[-1 - lookback]
            pred_up_mm = (cfg.vs_slope_milli * u_transit) // 1000 + cfg.vs_intercept_mm

        if len(u_list) >= 5:
            urate1 = u_list[-1] - u_list[-5]

    # Effective bridge level: virtual sensor fallback if STUCK/SILENT, or during 1-step recovery after STUCK/SILENT
    if (health in {"STUCK", "SILENT"} or (st.b_was_down and b_spike)) and b_hat_now >= 0:
        b_eff = b_hat_now + cfg.vs_fault_margin_mm
    elif b_clean >= 0:
        b_eff = b_clean
    elif b_hat_now >= 0:
        b_eff = b_hat_now + cfg.vs_fault_margin_mm
    else:
        b_eff = 0

    st.b_was_down = health in {"STUCK", "SILENT"}
    st.b_hist.append(b_eff)
    rate1 = (st.b_hist[-1] - st.b_hist[-5]) if len(st.b_hist) >= 5 else 0

    # 5. Raise conditions
    if cfg.mode == "full":
        l1_raise = (
            (rain_6h_tenth_mm >= cfg.rain_6h_l1_tenth_mm)
            or (urate1 >= cfg.urate1_l1_mm_h)
            or (rate1 >= cfg.rate1_l1_mm_h)
            or (b_eff >= cfg.warning_level_mm - cfg.m1_warn_margin_mm)
        )
        l2_raise = (
            (b_eff >= cfg.warning_level_mm)
            or (pred_up_mm >= cfg.warning_level_mm - cfg.m2_up_margin_mm)
            or (b_eff >= cfg.warning_level_mm - cfg.m2_rate_margin_mm and rate1 >= cfg.rr2_mm_h)
            or (urate1 >= cfg.ur2_mm_h and u_clean >= cfg.u_warn_mm)
        )
        l3_raise = (
            (b_eff >= cfg.danger_level_mm - cfg.m3_direct_mm)
            or (pred_up_mm >= cfg.danger_level_mm - cfg.margin3_up_mm)
            or (b_eff >= cfg.danger_level_mm - cfg.m3_rate_mm and rate1 >= cfg.rr3_mm_h)
            or (health in {"STUCK", "SILENT"} and pred_up_mm >= cfg.danger_level_mm - cfg.margin3_fault_mm)
        )
    else:
        # Variant D local-only edge logic (no upstream gauge, no virtual sensor)
        l1_raise = (rate1 >= cfg.rate1_l1_mm_h) or (b_eff >= cfg.warning_level_mm - cfg.m1_warn_margin_mm)
        l2_raise = (b_eff >= cfg.warning_level_mm) or (
            b_eff >= cfg.warning_level_mm - cfg.m2_rate_margin_mm and rate1 >= cfg.rr2_mm_h
        )
        l3_raise = (b_eff >= cfg.danger_level_mm - cfg.m3_direct_mm) or (
            b_eff >= cfg.danger_level_mm - cfg.m3_rate_mm and rate1 >= cfg.rr3_mm_h
        )

    target = 3 if l3_raise else (2 if l2_raise else (1 if l1_raise else 0))

    # 6. Hysteresis state transitions (escalate immediately; step down 1 level after 2h clear)
    if target > st.state:
        st.state = target
        st.clear_streak = 0
    elif target < st.state:
        if st.state == 3:
            up_clear = True if cfg.mode != "full" else (pred_up_mm < cfg.danger_level_mm - cfg.clear_margin3_mm)
            clear_ok = (b_eff < cfg.danger_level_mm - cfg.clear_margin3_mm) and (rate1 <= cfg.clear_max_rate_mm_h) and up_clear
        elif st.state == 2:
            up_clear = True if cfg.mode != "full" else (pred_up_mm < cfg.warning_level_mm - cfg.clear_margin2_mm)
            clear_ok = (b_eff < cfg.warning_level_mm - cfg.clear_margin2_mm) and (rate1 <= cfg.clear_max_rate_mm_h) and up_clear
        else:
            clear_ok = (not l1_raise) and (b_eff < cfg.warning_level_mm - cfg.clear_margin1_mm) and (rate1 <= cfg.clear_max_rate_mm_h)

        if clear_ok:
            st.clear_streak += 1
            if st.clear_streak >= cfg.hysteresis_clear_steps:
                st.state -= 1
                st.clear_streak = 0
        else:
            st.clear_streak = 0
    else:
        st.clear_streak = 0

    return StepOutput(
        state=st.state,
        health=health,
        device_fault=device_fault,
        b_clean_mm=b_clean,
        b_eff_mm=b_eff,
        pred_up_mm=pred_up_mm,
        rate1_mm_h=rate1,
        urate1_mm_h=urate1,
    )
