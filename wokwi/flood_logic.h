#pragma once
// Flood EWS alert state machine, v2: line-by-line C++11 port of src/alert_logic.py.
// Integer millimetres and mm/h only. C++ '/' truncates toward zero, which is what the
// Python side reproduces with _tdiv(); the virtual-sensor interpolation only ever divides
// non-negative numbers. Keep the two files in step: change one, change both, rerun parity.
#include <stdint.h>
#include <stdlib.h>
#include "config.h"

#define RAW_NO_DATA      (-1)   // no frame / timeout / disconnected -> counts toward SILENT
#define RAW_BELOW_RANGE  (-2)   // valid frame, no echo within range -> low water at the sensor floor

enum HealthCode : uint8_t { HEALTH_OK = 0, HEALTH_SPIKE = 1, HEALTH_STUCK = 2, HEALTH_SILENT = 3 };

inline const char* health_name(uint8_t h) {
  switch (h) {
    case HEALTH_SPIKE: return "SPIKE";
    case HEALTH_STUCK: return "STUCK";
    case HEALTH_SILENT: return "SILENT";
    default: return "OK";
  }
}

#define B_HIST_N 8
#define U_HIST_N 48

struct AlertState {
  int state = 0;
  int clear_streak = 0;
  int32_t b_last_clean_mm = -1;
  int32_t b_last_raw_mm = -1;
  int32_t b_pending_spike_mm = -1;
  int b_missing_streak = 0;
  int b_stuck_streak = 0;
  int32_t b_hist[B_HIST_N];
  int b_hist_len = 0;
  int32_t u_last_clean_mm = -1;
  int32_t u_pending_spike_mm = -1;
  int u_missing_streak = 0;
  int32_t u_hist[U_HIST_N];   // -1 = upstream unavailable at that sample
  int u_hist_len = 0;
  int32_t ref_rate_mm_h = 0;  // dead reckoning: rate at the last fresh, moving reading
  int ref_age_steps = 0;

  void reset() {
    state = 0; clear_streak = 0;
    b_last_clean_mm = -1; b_last_raw_mm = -1; b_pending_spike_mm = -1;
    b_missing_streak = 0; b_stuck_streak = 0; b_hist_len = 0;
    u_last_clean_mm = -1; u_pending_spike_mm = -1; u_missing_streak = 0; u_hist_len = 0;
    ref_rate_mm_h = 0; ref_age_steps = 0;
  }
};

struct StepResult {
  int state;
  uint8_t health;
  bool up_down;
  bool device_fault;
  bool blind;
  int32_t b_clean_mm;
  int32_t b_eff_mm;
  int32_t pred_up_mm;
  int32_t rate1_mm_h;
};

inline void push_hist(int32_t* arr, int& len, int max_len, int32_t val) {
  if (len < max_len) { arr[len++] = val; return; }
  for (int i = 0; i < max_len - 1; ++i) arr[i] = arr[i + 1];
  arr[max_len - 1] = val;
}

// Least-squares slope of the last 5 samples, mm/h: (2*(2*(x4-x0)+(x3-x1)))/5
inline int32_t rate_mm_h(const int32_t* h, int len) {
  if (len < 5) return 0;
  int32_t x0 = h[len - 5], x1 = h[len - 4], x3 = h[len - 2], x4 = h[len - 1];
  return (2 * (2 * (x4 - x0) + (x3 - x1))) / 5;
}

inline int32_t vs_transfer(int32_t u) {
  static const int32_t US[CFG_VS_N] = CFG_VS_U_MM;
  static const int32_t BS[CFG_VS_N] = CFG_VS_B_MM;
  if (u <= US[0]) return BS[0];
  for (int i = 0; i < CFG_VS_N - 1; ++i) {
    if (u <= US[i + 1]) {
      return BS[i] + (int32_t)(((int64_t)(BS[i + 1] - BS[i]) * (u - US[i])) / (US[i + 1] - US[i]));
    }
  }
  const int n = CFG_VS_N;
  return BS[n - 1] + (int32_t)(((int64_t)(BS[n - 1] - BS[n - 2]) * (u - US[n - 1])) / (US[n - 1] - US[n - 2]));
}

inline void clean_sample(int32_t raw_mm, int32_t max_valid_mm, int32_t& last_clean_mm, int32_t& pending_mm,
                         int& missing_streak, int32_t& out_clean_mm, bool& out_valid, bool& out_spike) {
  out_spike = false;
  if (raw_mm < 0 || raw_mm > max_valid_mm) {
    out_clean_mm = last_clean_mm; pending_mm = -1; missing_streak += 1; out_valid = false; return;
  }
  out_valid = true;
  const int32_t allowed = CFG_MAX_STEP_MM * ((missing_streak < 95 ? missing_streak : 95) + 1);  // grows after a gap
  if (last_clean_mm < 0 || labs(raw_mm - last_clean_mm) <= allowed ||
      (pending_mm >= 0 && labs(raw_mm - pending_mm) <= CFG_MAX_STEP_MM)) {
    last_clean_mm = raw_mm; out_clean_mm = raw_mm; pending_mm = -1; missing_streak = 0; return;
  }
  out_clean_mm = last_clean_mm; pending_mm = raw_mm; missing_streak = 0; out_spike = true;   // hold 1 step
}

inline StepResult step_alert_logic(AlertState& st, int32_t raw_bridge_mm, int32_t raw_upstream_mm,
                                   int32_t rain6_tenth_mm, bool full) {
  // 1. Bridge reading (BELOW_RANGE -> valid low water at the sensor floor)
  const bool below_range = (raw_bridge_mm == RAW_BELOW_RANGE);
  const int32_t raw_b = below_range ? CFG_SENSOR_FLOOR_MM : raw_bridge_mm;
  int32_t b_clean = -1; bool b_valid = false, b_spike = false;
  clean_sample(raw_b, CFG_DECK_BOTTOM_MM, st.b_last_clean_mm, st.b_pending_spike_mm, st.b_missing_streak,
               b_clean, b_valid, b_spike);

  // 2. Upstream feed: hold through short dropouts, then mark unavailable
  int32_t u_clean = -1;
  if (full) {
    int32_t u_hold = -1; bool uv = false, us = false;
    clean_sample(raw_upstream_mm, CFG_UP_MAX_MM, st.u_last_clean_mm, st.u_pending_spike_mm, st.u_missing_streak,
                 u_hold, uv, us);
    u_clean = (st.u_missing_streak < CFG_UP_SILENT_SAMPLES) ? u_hold : -1;
    push_hist(st.u_hist, st.u_hist_len, U_HIST_N, u_clean);
  }
  const bool up_down = full && u_clean < 0;

  // 3. Stuck: exactly repeated readings (BELOW_RANGE not counted)
  if (b_valid && !below_range) {
    st.b_stuck_streak = (raw_bridge_mm == st.b_last_raw_mm) ? st.b_stuck_streak + 1 : 1;
    st.b_last_raw_mm = raw_bridge_mm;
  } else {
    st.b_stuck_streak = 0; st.b_last_raw_mm = -1;
  }
  int32_t u_lag_range = 0;
  if (full && st.u_hist_len >= CFG_LAG_STEPS + 12) {
    const int end_i = st.u_hist_len - CFG_LAG_STEPS, start_i = end_i - 12;
    bool any = false; int32_t mn = 0, mx = 0;
    for (int i = start_i; i < end_i; ++i) {
      const int32_t v = st.u_hist[i];
      if (v < 0) continue;
      if (!any) { mn = mx = v; any = true; }
      if (v < mn) mn = v;
      if (v > mx) mx = v;
    }
    if (any) u_lag_range = mx - mn;
  }
  const bool is_silent = st.b_missing_streak >= CFG_SILENT_SAMPLES;
  const bool is_stuck = (st.b_stuck_streak >= CFG_STUCK_ABS_SAMPLES) ||
                        (st.b_stuck_streak >= CFG_STUCK_FAST_SAMPLES && u_lag_range > CFG_STUCK_UP_CHG_MM);
  uint8_t health = HEALTH_OK;
  if (is_silent) health = HEALTH_SILENT;
  else if (is_stuck) health = HEALTH_STUCK;
  else if (b_spike) health = HEALTH_SPIKE;
  const bool bridge_bad = (health == HEALTH_STUCK || health == HEALTH_SILENT);

  // 4. Virtual sensor and upstream forecast
  int32_t b_hat_now = -1, pred_up = -1, urate1 = 0;
  if (full) {
    const int n = st.u_hist_len;
    if (n > CFG_LAG_STEPS && st.u_hist[n - 1 - CFG_LAG_STEPS] >= 0) b_hat_now = vs_transfer(st.u_hist[n - 1 - CFG_LAG_STEPS]);
    int lookback = CFG_LAG_STEPS - CFG_PRED_HORIZON_STEPS;
    if (lookback < 0) lookback = 0;
    if (n > lookback && st.u_hist[n - 1 - lookback] >= 0) pred_up = vs_transfer(st.u_hist[n - 1 - lookback]);
    if (n >= 5) {
      bool ok = true;
      for (int i = n - 5; i < n; ++i) if (st.u_hist[i] < 0) ok = false;
      if (ok) urate1 = rate_mm_h(st.u_hist, n);
    }
  }

  // 5. Effective bridge level
  int32_t b_eff = 0;
  if (bridge_bad && b_hat_now >= 0) b_eff = b_hat_now + CFG_VS_FAULT_MARGIN_MM;
  else if (b_clean >= 0) b_eff = b_clean;
  else if (b_hat_now >= 0) b_eff = b_hat_now + CFG_VS_FAULT_MARGIN_MM;
  const bool blind = bridge_bad && b_hat_now < 0;
  push_hist(st.b_hist, st.b_hist_len, B_HIST_N, b_eff);
  const int32_t rate1 = rate_mm_h(st.b_hist, st.b_hist_len);
  const bool fresh = b_valid && !b_spike && !bridge_bad && st.b_stuck_streak <= 2;
  if (fresh) { st.ref_rate_mm_h = rate1 > 0 ? rate1 : 0; st.ref_age_steps = 0; }
  else if (st.ref_age_steps < 96) st.ref_age_steps++;

  const int32_t W = CFG_WARNING_LEVEL_MM, D = CFG_DANGER_LEVEL_MM;
  const bool use_up = full && pred_up >= 0;

  // 6. Raise conditions
  bool l1, l2, l3;
  if (use_up) {
    l1 = rain6_tenth_mm >= CFG_RAIN_6H_L1_TENTH_MM || urate1 >= CFG_URATE1_L1_MM_H ||
         rate1 >= CFG_RATE1_L1_MM_H || b_eff >= W - CFG_M1_WARN_MARGIN_MM;
    l2 = b_eff >= W || pred_up >= W - CFG_M2_UP_MARGIN_MM ||
         (b_eff >= W - CFG_M2_RATE_MARGIN_MM && rate1 >= CFG_RR2_MM_H) ||
         (urate1 >= CFG_UR2_MM_H && u_clean >= CFG_U_WARN_MM);
    l3 = b_eff >= D - CFG_M3_DIRECT_MM || pred_up >= D - CFG_MARGIN3_UP_MM ||
         (b_eff >= D - CFG_M3_RATE_MM && rate1 >= CFG_RR3_MM_H) ||
         (bridge_bad && pred_up >= D - CFG_MARGIN3_FAULT_MM);
  } else {
    l1 = rate1 >= CFG_RATE1_L1_MM_H || b_eff >= W - CFG_M1_WARN_MARGIN_MM;
    if (full) l1 = l1 || rain6_tenth_mm >= CFG_RAIN_6H_L1_TENTH_MM;
    l2 = b_eff >= W || (b_eff >= W - CFG_M2_RATE_MARGIN_MM && rate1 >= CFG_RR2_MM_H);
    l3 = b_eff >= D - CFG_M3_DIRECT_MM || (b_eff >= D - CFG_M3_RATE_MM && rate1 >= CFG_RR3_MM_H);
  }
  if (blind) {   // fail-safe: cannot see the river; carry the last level forward at the last rate
    const int32_t proj = b_eff + (st.ref_rate_mm_h * st.ref_age_steps) / 4;
    l1 = true;
    l2 = l2 || proj >= W - CFG_M2_RATE_MARGIN_MM;
    l3 = l3 || st.state >= 2 || proj >= D - CFG_M3_RATE_MM;
  }
  const int target = l3 ? 3 : (l2 ? 2 : (l1 ? 1 : 0));

  // 7. Hysteresis: escalate at once, step down one level after 2 h continuous clear
  if (target > st.state) {
    st.state = target; st.clear_streak = 0;
  } else if (target < st.state) {
    bool clear_ok;
    if (blind) {
      clear_ok = false;
    } else if (st.state == 3) {
      const bool up_clear = !use_up || pred_up < D - CFG_CLEAR_MARGIN3_MM;
      clear_ok = b_eff < D - CFG_CLEAR_MARGIN3_MM && rate1 <= CFG_CLEAR_MAX_RATE_MM_H && up_clear;
    } else if (st.state == 2) {
      const bool up_clear = !use_up || pred_up < W - CFG_CLEAR_MARGIN2_MM;
      clear_ok = b_eff < W - CFG_CLEAR_MARGIN2_MM && rate1 <= CFG_CLEAR_MAX_RATE_MM_H && up_clear;
    } else {
      clear_ok = !l1 && b_eff < W - CFG_CLEAR_MARGIN1_MM && rate1 <= CFG_CLEAR_MAX_RATE_MM_H;
    }
    if (clear_ok) {
      if (++st.clear_streak >= CFG_HYSTERESIS_STEPS) { st.state -= 1; st.clear_streak = 0; }
    } else {
      st.clear_streak = 0;
    }
  } else {
    st.clear_streak = 0;
  }

  StepResult r;
  r.state = st.state; r.health = health; r.up_down = up_down;
  r.device_fault = (health != HEALTH_OK) || up_down; r.blind = blind;
  r.b_clean_mm = b_clean; r.b_eff_mm = b_eff; r.pred_up_mm = pred_up; r.rate1_mm_h = rate1;
  return r;
}
