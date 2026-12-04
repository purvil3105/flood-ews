"""Single-source-of-truth alert state machine for the Flood EWS (integer mm / mm/h).

v2 (see ISSUES_AND_FIXES.md). Written so that the Python simulation and the ESP32
C++ firmware (wokwi/flood_logic.h) give identical results sample-for-sample:

* every level is an integer millimetre, every rate an integer mm/h;
* every division that can see a negative numerator uses truncation toward zero
  (`_tdiv`), which is what C/C++ integer division does.

Raw bridge reading codes (what the ultrasonic node reports each 15-min sample):
    >= 0  : stage in mm (sensor face level minus measured air gap)
    -1    : NO DATA   (no frame / timeout / disconnected)       -> counts toward SILENT
    -2    : BELOW RANGE (valid frame, no echo within max range) -> valid LOW WATER,
            reported as the sensor floor level, never a fault on its own.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

NO_DATA = -1
BELOW_RANGE = -2


def _tdiv(num: int, den: int) -> int:
    """Integer division truncating toward zero (matches C/C++)."""
    q = abs(num) // abs(den)
    return q if (num >= 0) == (den > 0) else -q


def rate_mm_h(hist: deque[int] | list[int]) -> int:
    """Least-squares slope of the last 5 samples (15-min spacing), in mm/h.

    slope/step = (-2x0 - x1 + x3 + 2x4) / 10 ; per hour = 4 * slope/step.
    Far less sensitive to single-sample noise than a plain 1-h difference.
    """
    if len(hist) < 5:
        return 0
    x0, x1, x3, x4 = hist[-5], hist[-4], hist[-2], hist[-1]
    return _tdiv(2 * (2 * (x4 - x0) + (x3 - x1)), 5)


@dataclass
class AlertConfig:
    # Site levels (mm)
    warning_level_mm: int
    danger_level_mm: int
    deck_bottom_mm: int

    # Sensor geometry: below this stage the ultrasonic sees no echo (BELOW_RANGE)
    sensor_floor_mm: int = 859

    # Timing
    lag_steps: int = 28                  # upstream -> bridge travel time, 420 min / 15 min
    pred_horizon_steps: int = 12         # forecast bridge level this many steps ahead
    hysteresis_clear_steps: int = 8      # 2 h = 8 samples

    # Data handling
    max_step_mm: int = 600               # largest plausible 15-min change (train max = 407 mm)
    silent_samples: int = 2              # >= 30 min of NO DATA -> SILENT
    stuck_fast_samples: int = 6          # 6 identical readings (1.5 h) while the river should be moving -> STUCK
    stuck_abs_samples: int = 12          # 12 identical readings (3 h) anywhere -> STUCK
    stuck_up_chg_mm: int = 100           # "river should be moving": lagged upstream range over 3 h
    up_silent_samples: int = 4           # upstream feed missing >= 1 h -> UPSTREAM DOWN
    up_max_mm: int = 6000                # physical limit for the upstream gauge reading

    # Virtual sensor: conservative piecewise-linear transfer bridge = f(upstream(t - lag)),
    # fitted on the training period only (upper quantile per upstream bin, monotone).
    vs_u_mm: tuple[int, ...] = (0, 1000, 2000)
    vs_b_mm: tuple[int, ...] = (0, 1600, 3200)
    vs_fault_margin_mm: int = 100        # extra margin while the bridge sensor is unhealthy

    # L1 (Watch)
    rain_6h_l1_tenth_mm: int = 100
    urate1_l1_mm_h: int = 150
    rate1_l1_mm_h: int = 200
    m1_warn_margin_mm: int = 600

    # L2 (Warning)
    m2_up_margin_mm: int = 250
    m2_rate_margin_mm: int = 500
    rr2_mm_h: int = 300
    ur2_mm_h: int = 300
    u_warn_mm: int = 1200

    # L3 (Close)
    m3_direct_mm: int = 100
    margin3_up_mm: int = 150
    m3_rate_mm: int = 650
    rr3_mm_h: int = 400
    margin3_fault_mm: int = 300

    # Hysteresis clear margins (below the raise threshold)
    clear_margin3_mm: int = 300
    clear_margin2_mm: int = 300
    clear_margin1_mm: int = 500
    clear_max_rate_mm_h: int = 100

    # "full" = server logic (bridge + upstream + rain + virtual sensor)
    # "local" = bridge ESP32 fallback (bridge sensor only; Variant D)
    mode: str = "full"

    @classmethod
    def from_dict(cls, cfg: dict[str, Any], mode: str = "full") -> "AlertConfig":
        sl = cfg["site_levels"]
        sn = cfg.get("sensor", {})
        al = cfg.get("alert_logic", {})
        p = al.get("params", {})
        d = cls.__dataclass_fields__  # defaults

        def g(key: str) -> int:
            return int(p.get(key, d[key].default))

        floor_mm = int(round((float(sn.get("face_level_m", 5.359)) - float(sn.get("max_range_m", 4.5))) * 1000))
        return cls(
            warning_level_mm=int(round(float(sl["warning_level_m"]) * 1000)),
            danger_level_mm=int(round(float(sl["danger_level_m"]) * 1000)),
            deck_bottom_mm=int(round(float(sl["deck_bottom_m"]) * 1000)),
            sensor_floor_mm=floor_mm,
            lag_steps=int(cfg["stations"]["measured_lag_minutes"]) // 15,
            pred_horizon_steps=g("pred_horizon_steps"),
            hysteresis_clear_steps=int(al.get("hysteresis_clear_hours", 2)) * 4,
            max_step_mm=g("max_step_mm"),
            silent_samples=g("silent_samples"),
            stuck_fast_samples=g("stuck_fast_samples"),
            stuck_abs_samples=g("stuck_abs_samples"),
            stuck_up_chg_mm=g("stuck_up_chg_mm"),
            up_silent_samples=g("up_silent_samples"),
            up_max_mm=g("up_max_mm"),
            vs_u_mm=tuple(int(v) for v in p.get("vs_u_mm", d["vs_u_mm"].default)),
            vs_b_mm=tuple(int(v) for v in p.get("vs_b_mm", d["vs_b_mm"].default)),
            vs_fault_margin_mm=g("vs_fault_margin_mm"),
            rain_6h_l1_tenth_mm=g("rain_6h_l1_tenth_mm"),
            urate1_l1_mm_h=g("urate1_l1_mm_h"),
            rate1_l1_mm_h=g("rate1_l1_mm_h"),
            m1_warn_margin_mm=g("m1_warn_margin_mm"),
            m2_up_margin_mm=g("m2_up_margin_mm"),
            m2_rate_margin_mm=g("m2_rate_margin_mm"),
            rr2_mm_h=g("rr2_mm_h"),
            ur2_mm_h=g("ur2_mm_h"),
            u_warn_mm=g("u_warn_mm"),
            m3_direct_mm=g("m3_direct_mm"),
            margin3_up_mm=g("margin3_up_mm"),
            m3_rate_mm=g("m3_rate_mm"),
            rr3_mm_h=g("rr3_mm_h"),
            margin3_fault_mm=g("margin3_fault_mm"),
            clear_margin3_mm=g("clear_margin3_mm"),
            clear_margin2_mm=g("clear_margin2_mm"),
            clear_margin1_mm=g("clear_margin1_mm"),
            clear_max_rate_mm_h=g("clear_max_rate_mm_h"),
            mode=mode,
        )


def vs_transfer(cfg: AlertConfig, u_mm: int) -> int:
    """Piecewise-linear, monotone bridge estimate from a (lagged) upstream level.

    All numerators are >= 0 by construction (u >= knot, monotone knots), so floor
    division equals C truncation and parity is exact.
    """
    us, bs = cfg.vs_u_mm, cfg.vs_b_mm
    if u_mm <= us[0]:
        return bs[0]
    n = len(us)
    for i in range(n - 1):
        if u_mm <= us[i + 1]:
            return bs[i] + ((bs[i + 1] - bs[i]) * (u_mm - us[i])) // (us[i + 1] - us[i])
    # extrapolate with the last segment's slope
    return bs[n - 1] + ((bs[n - 1] - bs[n - 2]) * (u_mm - us[n - 1])) // (us[n - 1] - us[n - 2])


@dataclass
class AlertState:
    state: int = 0
    clear_streak: int = 0

    # Bridge cleaning
    b_last_clean_mm: int = -1
    b_last_raw_mm: int = -1
    b_pending_spike_mm: int = -1
    b_missing_streak: int = 0
    b_stuck_streak: int = 0
    b_hist: deque[int] = field(default_factory=lambda: deque(maxlen=8))

    # Upstream feed (time-aligned; -1 marks "unavailable")
    u_last_clean_mm: int = -1
    u_pending_spike_mm: int = -1
    u_missing_streak: int = 0
    u_hist: deque[int] = field(default_factory=lambda: deque(maxlen=48))

    # Dead reckoning for blind periods: rate of rise at the last fresh, moving reading and its age
    ref_rate_mm_h: int = 0
    ref_age_steps: int = 0


@dataclass
class StepOutput:
    state: int
    health: str             # bridge sensor: OK | SPIKE | STUCK | SILENT
    up_health: str          # upstream feed: OK | DOWN | NA (local mode)
    device_fault: bool      # any bridge or upstream fault this sample
    blind: bool             # bridge unhealthy AND no virtual sensor -> fail-safe rules
    b_clean_mm: int
    b_eff_mm: int
    pred_up_mm: int
    rate1_mm_h: int
    urate1_mm_h: int


def _clean_sample(raw_mm: int, last_clean_mm: int, pending_mm: int, missing_streak: int,
                  max_valid_mm: int, max_step_mm: int) -> tuple[int, int, int, int, bool, bool]:
    """Physical-bounds check + 2-sample spike confirmation (causal).

    Returns (clean_mm, new_last_clean, new_pending, new_missing_streak, valid_raw, is_spike).
    """
    if raw_mm < 0 or raw_mm > max_valid_mm:
        return last_clean_mm, last_clean_mm, -1, missing_streak + 1, False, False
    if last_clean_mm < 0:
        return raw_mm, raw_mm, -1, 0, True, False
    # The river can move further the longer we have not seen it: after a gap, scale the allowed step
    allowed = max_step_mm * (min(missing_streak, 95) + 1)
    if abs(raw_mm - last_clean_mm) <= allowed:
        return raw_mm, raw_mm, -1, 0, True, False
    if pending_mm >= 0 and abs(raw_mm - pending_mm) <= max_step_mm:
        return raw_mm, raw_mm, -1, 0, True, False      # two agreeing samples: a real jump
    return last_clean_mm, last_clean_mm, raw_mm, 0, True, True   # hold previous value for 1 step


def step_alert_logic(st: AlertState, cfg: AlertConfig, raw_bridge_mm: int,
                     raw_upstream_mm: int = -1, rain_6h_tenth_mm: int = 0) -> StepOutput:
    """Advance the flood alert state machine by one 15-minute sample."""
    full = cfg.mode == "full"

    # 1. Bridge reading: BELOW_RANGE is valid low water reported at the sensor floor
    below_range = raw_bridge_mm == BELOW_RANGE
    raw_b = cfg.sensor_floor_mm if below_range else raw_bridge_mm
    b_clean, st.b_last_clean_mm, st.b_pending_spike_mm, st.b_missing_streak, b_valid, b_spike = _clean_sample(
        raw_b, st.b_last_clean_mm, st.b_pending_spike_mm, st.b_missing_streak, cfg.deck_bottom_mm, cfg.max_step_mm)

    # 2. Upstream feed: hold the last value through short dropouts, then mark unavailable (-1)
    u_clean = -1
    if full:
        u_hold, st.u_last_clean_mm, st.u_pending_spike_mm, st.u_missing_streak, _, _ = _clean_sample(
            raw_upstream_mm, st.u_last_clean_mm, st.u_pending_spike_mm, st.u_missing_streak,
            cfg.up_max_mm, cfg.max_step_mm)
        u_clean = u_hold if st.u_missing_streak < cfg.up_silent_samples else -1
        st.u_hist.append(u_clean)
    up_down = full and u_clean < 0

    # 3. Stuck tracking: count EXACTLY repeated readings. A live ultrasonic always jitters by a few mm;
    #    a frozen one repeats the same number. BELOW_RANGE readings are legitimately constant: not counted.
    if b_valid and not below_range:
        st.b_stuck_streak = st.b_stuck_streak + 1 if raw_bridge_mm == st.b_last_raw_mm else 1
        st.b_last_raw_mm = raw_bridge_mm
    else:
        st.b_stuck_streak = 0
        st.b_last_raw_mm = -1

    # Lagged upstream range over 3 h: "the river at the bridge should be changing now"
    u_lag_range = 0
    if full and len(st.u_hist) >= cfg.lag_steps + 12:
        u_list = list(st.u_hist)
        seg = [v for v in u_list[len(u_list) - cfg.lag_steps - 12: len(u_list) - cfg.lag_steps] if v >= 0]
        if seg:
            u_lag_range = max(seg) - min(seg)

    is_silent = st.b_missing_streak >= cfg.silent_samples
    is_stuck = (st.b_stuck_streak >= cfg.stuck_abs_samples) or (
        st.b_stuck_streak >= cfg.stuck_fast_samples and u_lag_range > cfg.stuck_up_chg_mm)
    if is_silent:
        health = "SILENT"
    elif is_stuck:
        health = "STUCK"
    elif b_spike:
        health = "SPIKE"
    else:
        health = "OK"
    bridge_bad = health in ("STUCK", "SILENT")

    # 4. Virtual sensor (now) and upstream-based forecast (pred_horizon ahead)
    b_hat_now = -1
    pred_up = -1
    urate1 = 0
    if full:
        u_list = list(st.u_hist)
        n = len(u_list)
        if n > cfg.lag_steps and u_list[n - 1 - cfg.lag_steps] >= 0:
            b_hat_now = vs_transfer(cfg, u_list[n - 1 - cfg.lag_steps])
        lookback = max(0, cfg.lag_steps - cfg.pred_horizon_steps)
        if n > lookback and u_list[n - 1 - lookback] >= 0:
            pred_up = vs_transfer(cfg, u_list[n - 1 - lookback])
        if n >= 5 and min(u_list[-5:]) >= 0:
            urate1 = rate_mm_h(u_list)

    # 5. Effective bridge level
    if bridge_bad and b_hat_now >= 0:
        b_eff = b_hat_now + cfg.vs_fault_margin_mm
    elif b_clean >= 0:
        b_eff = b_clean            # (held last good value if the sensor is unhealthy and no estimate exists)
    elif b_hat_now >= 0:
        b_eff = b_hat_now + cfg.vs_fault_margin_mm
    else:
        b_eff = 0
    blind = bridge_bad and b_hat_now < 0
    st.b_hist.append(b_eff)
    rate1 = rate_mm_h(st.b_hist)
    fresh = b_valid and not b_spike and not bridge_bad and st.b_stuck_streak <= 2
    if fresh:
        st.ref_rate_mm_h = max(0, rate1)
        st.ref_age_steps = 0
    elif st.ref_age_steps < 96:
        st.ref_age_steps += 1

    warn, dang = cfg.warning_level_mm, cfg.danger_level_mm
    use_up = full and pred_up >= 0

    # 6. Raise conditions
    if use_up:
        l1 = (rain_6h_tenth_mm >= cfg.rain_6h_l1_tenth_mm or urate1 >= cfg.urate1_l1_mm_h
              or rate1 >= cfg.rate1_l1_mm_h or b_eff >= warn - cfg.m1_warn_margin_mm)
        l2 = (b_eff >= warn or pred_up >= warn - cfg.m2_up_margin_mm
              or (b_eff >= warn - cfg.m2_rate_margin_mm and rate1 >= cfg.rr2_mm_h)
              or (urate1 >= cfg.ur2_mm_h and u_clean >= cfg.u_warn_mm))
        l3 = (b_eff >= dang - cfg.m3_direct_mm or pred_up >= dang - cfg.margin3_up_mm
              or (b_eff >= dang - cfg.m3_rate_mm and rate1 >= cfg.rr3_mm_h)
              or (bridge_bad and pred_up >= dang - cfg.margin3_fault_mm))
    else:
        # Bridge-only rules: Variant D edge fallback, or server logic with the upstream gauge down
        l1 = rate1 >= cfg.rate1_l1_mm_h or b_eff >= warn - cfg.m1_warn_margin_mm
        if full:
            l1 = l1 or rain_6h_tenth_mm >= cfg.rain_6h_l1_tenth_mm
        l2 = b_eff >= warn or (b_eff >= warn - cfg.m2_rate_margin_mm and rate1 >= cfg.rr2_mm_h)
        l3 = b_eff >= dang - cfg.m3_direct_mm or (b_eff >= dang - cfg.m3_rate_mm and rate1 >= cfg.rr3_mm_h)

    if blind:
        # Fail-safe: we cannot see the river. Always tell the engineer; escalate if the last
        # known situation was already serious (sensor lost during a warning -> close), or if the
        # last known level, carried forward at the last known rate of rise, would now be serious.
        proj = b_eff + (st.ref_rate_mm_h * st.ref_age_steps) // 4     # mm/h x 15-min steps
        l1 = True
        l2 = l2 or proj >= warn - cfg.m2_rate_margin_mm
        l3 = l3 or st.state >= 2 or proj >= dang - cfg.m3_rate_mm

    target = 3 if l3 else (2 if l2 else (1 if l1 else 0))

    # 7. Hysteresis: escalate at once; step down one level only after 2 h of continuous clear
    if target > st.state:
        st.state = target
        st.clear_streak = 0
    elif target < st.state:
        if blind:
            clear_ok = False
        elif st.state == 3:
            up_clear = (not use_up) or pred_up < dang - cfg.clear_margin3_mm
            clear_ok = b_eff < dang - cfg.clear_margin3_mm and rate1 <= cfg.clear_max_rate_mm_h and up_clear
        elif st.state == 2:
            up_clear = (not use_up) or pred_up < warn - cfg.clear_margin2_mm
            clear_ok = b_eff < warn - cfg.clear_margin2_mm and rate1 <= cfg.clear_max_rate_mm_h and up_clear
        else:
            clear_ok = (not l1) and b_eff < warn - cfg.clear_margin1_mm and rate1 <= cfg.clear_max_rate_mm_h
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
        up_health=("DOWN" if up_down else "OK") if full else "NA",
        device_fault=(health != "OK") or up_down,
        blind=blind,
        b_clean_mm=b_clean,
        b_eff_mm=b_eff,
        pred_up_mm=pred_up,
        rate1_mm_h=rate1,
        urate1_mm_h=urate1,
    )
