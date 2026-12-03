#pragma once
// Portable C++11 integer-mm Flood EWS state machine (100% parity with src/alert_logic.py)
#include <stdint.h>
#include <stdlib.h>
#include "config.h"

enum HealthCode : uint8_t {
  HEALTH_OK = 0,
  HEALTH_SPIKE = 1,
  HEALTH_STUCK = 2,
  HEALTH_SILENT = 3
};

inline const char* health_name(uint8_t h) {
  switch (h) {
    case HEALTH_SPIKE: return "SPIKE";
    case HEALTH_STUCK: return "STUCK";
    case HEALTH_SILENT: return "SILENT";
    default: return "OK";
  }
}

struct AlertState {
  int state = 0;
  int clear_streak = 0;

  int32_t b_last_clean_mm = -1;
  int32_t b_last_raw_mm = -1;
  int32_t b_pending_spike_mm = -1;
  int b_missing_streak = 0;
  int b_stuck_streak = 0;
  bool b_was_down = false;

  int32_t b_hist[16];
  int b_hist_len = 0;

  int32_t u_last_clean_mm = -1;
  int32_t u_pending_spike_mm = -1;
  int u_missing_streak = 0;
  int32_t u_hist[48];
  int u_hist_len = 0;

  void reset() {
    state = 0;
    clear_streak = 0;
    b_last_clean_mm = -1;
    b_last_raw_mm = -1;
    b_pending_spike_mm = -1;
    b_missing_streak = 0;
    b_stuck_streak = 0;
    b_was_down = false;
    b_hist_len = 0;
    u_last_clean_mm = -1;
    u_pending_spike_mm = -1;
    u_missing_streak = 0;
    u_hist_len = 0;
  }
};

struct StepResult {
  int state;
  uint8_t health;
  bool device_fault;
  int32_t b_clean_mm;
  int32_t b_eff_mm;
  int32_t pred_up_mm;
  int32_t rate1_mm_h;
};

inline void push_hist(int32_t* arr, int& len, int max_len, int32_t val) {
  if (len < max_len) {
    arr[len++] = val;
  } else {
    for (int i = 0; i < max_len - 1; ++i) arr[i] = arr[i + 1];
    arr[max_len - 1] = val;
  }
}

inline void clean_sample(
    int32_t raw_mm,
    int32_t& last_clean_mm,
    int32_t& pending_mm,
    int& missing_streak,
    int32_t& out_clean_mm,
    bool& out_valid_raw,
    bool& out_spike) {
  if (raw_mm < 0 || raw_mm > CFG_DECK_BOTTOM_MM) {
    out_clean_mm = last_clean_mm;
    pending_mm = -1;
    missing_streak += 1;
    out_valid_raw = false;
    out_spike = false;
    return;
  }
  if (last_clean_mm < 0) {
    last_clean_mm = raw_mm;
    out_clean_mm = raw_mm;
    pending_mm = -1;
    missing_streak = 0;
    out_valid_raw = true;
    out_spike = false;
    return;
  }
  if (labs(raw_mm - last_clean_mm) <= CFG_MAX_STEP_MM) {
    last_clean_mm = raw_mm;
    out_clean_mm = raw_mm;
    pending_mm = -1;
    missing_streak = 0;
    out_valid_raw = true;
    out_spike = false;
    return;
  }
  if (pending_mm >= 0 && labs(raw_mm - pending_mm) <= CFG_MAX_STEP_MM) {
    last_clean_mm = raw_mm;
    out_clean_mm = raw_mm;
    pending_mm = -1;
    missing_streak = 0;
    out_valid_raw = true;
    out_spike = false;
    return;
  }
  out_clean_mm = last_clean_mm;
  pending_mm = raw_mm;
  missing_streak = 0;
  out_valid_raw = true;
  out_spike = true;
}

inline StepResult step_alert_logic(
    AlertState& st,
    int32_t raw_bridge_mm,
    int32_t raw_upstream_mm,
    int32_t rain6_tenth_mm,
    bool full_mode) {
  int32_t b_clean = -1;
  bool b_valid_raw = false;
  bool b_spike = false;
  clean_sample(raw_bridge_mm, st.b_last_clean_mm, st.b_pending_spike_mm,
               st.b_missing_streak, b_clean, b_valid_raw, b_spike);

  int32_t u_clean = -1;
  if (full_mode) {
    bool u_valid = false, u_spike = false;
    clean_sample(raw_upstream_mm, st.u_last_clean_mm, st.u_pending_spike_mm,
                 st.u_missing_streak, u_clean, u_valid, u_spike);
    if (u_clean >= 0) {
      push_hist(st.u_hist, st.u_hist_len, 48, u_clean);
    }
  }

  if (b_valid_raw) {
    if (st.b_last_raw_mm >= 0 && labs(raw_bridge_mm - st.b_last_raw_mm) <= 1) {
      st.b_stuck_streak += 1;
    } else {
      st.b_stuck_streak = 1;
    }
    st.b_last_raw_mm = raw_bridge_mm;
  } else {
    st.b_stuck_streak = 0;
    st.b_last_raw_mm = -1;
  }

  int32_t u_lag_range = 0;
  if (full_mode && st.u_hist_len >= CFG_LAG_STEPS + 12) {
    int end_i = st.u_hist_len - CFG_LAG_STEPS;
    int start_i = end_i - 12;
    if (start_i < 0) start_i = 0;
    int32_t mn = st.u_hist[start_i], mx = st.u_hist[start_i];
    for (int i = start_i + 1; i < end_i; ++i) {
      if (st.u_hist[i] < mn) mn = st.u_hist[i];
      if (st.u_hist[i] > mx) mx = st.u_hist[i];
    }
    u_lag_range = mx - mn;
  }

  bool is_silent = st.b_missing_streak >= CFG_SILENT_SAMPLES;
  bool is_stuck = (st.b_stuck_streak >= CFG_STUCK_FAST_SAMPLES &&
                   (u_lag_range > CFG_STUCK_UP_CHG_MM ||
                    (b_valid_raw && raw_bridge_mm > CFG_STUCK_HIGH_STAGE_MM))) ||
                  (st.b_stuck_streak >= CFG_STUCK_ABS_SAMPLES);

  uint8_t health = HEALTH_OK;
  if (is_silent) health = HEALTH_SILENT;
  else if (is_stuck) health = HEALTH_STUCK;
  else if (b_spike) health = HEALTH_SPIKE;

  bool device_fault = (health != HEALTH_OK);

  int32_t b_hat_now = -1;
  int32_t pred_up_mm = -1;
  int32_t urate1 = 0;
  if (full_mode && st.u_hist_len > 0) {
    int32_t u_lag_now = (st.u_hist_len > CFG_LAG_STEPS)
                            ? st.u_hist[st.u_hist_len - 1 - CFG_LAG_STEPS]
                            : st.u_hist[0];
    b_hat_now = (int32_t)(((int64_t)CFG_VS_SLOPE_MILLI * u_lag_now) / 1000) + CFG_VS_INTERCEPT_MM;

    int lookback = CFG_LAG_STEPS - CFG_PRED_HORIZON_STEPS;
    if (lookback < 0) lookback = 0;
    if (st.u_hist_len > lookback) {
      int32_t u_transit = st.u_hist[st.u_hist_len - 1 - lookback];
      pred_up_mm = (int32_t)(((int64_t)CFG_VS_SLOPE_MILLI * u_transit) / 1000) + CFG_VS_INTERCEPT_MM;
    }
    if (st.u_hist_len >= 5) {
      urate1 = st.u_hist[st.u_hist_len - 1] - st.u_hist[st.u_hist_len - 5];
    }
  }

  int32_t b_eff = 0;
  if ((health == HEALTH_STUCK || health == HEALTH_SILENT || (st.b_was_down && b_spike)) && b_hat_now >= 0) {
    b_eff = b_hat_now + CFG_VS_FAULT_MARGIN_MM;
  } else if (b_clean >= 0) {
    b_eff = b_clean;
  } else if (b_hat_now >= 0) {
    b_eff = b_hat_now + CFG_VS_FAULT_MARGIN_MM;
  }
  st.b_was_down = (health == HEALTH_STUCK || health == HEALTH_SILENT);

  push_hist(st.b_hist, st.b_hist_len, 16, b_eff);
  int32_t rate1 = (st.b_hist_len >= 5) ? (st.b_hist[st.b_hist_len - 1] - st.b_hist[st.b_hist_len - 5]) : 0;

  bool l1_raise = false, l2_raise = false, l3_raise = false;
  if (full_mode) {
    l1_raise = (rain6_tenth_mm >= CFG_RAIN_6H_L1_TENTH_MM) ||
               (urate1 >= CFG_URATE1_L1_MM_H) ||
               (rate1 >= CFG_RATE1_L1_MM_H) ||
               (b_eff >= CFG_WARNING_LEVEL_MM - CFG_M1_WARN_MARGIN_MM);
    l2_raise = (b_eff >= CFG_WARNING_LEVEL_MM) ||
               (pred_up_mm >= CFG_WARNING_LEVEL_MM - CFG_M2_UP_MARGIN_MM) ||
               (b_eff >= CFG_WARNING_LEVEL_MM - CFG_M2_RATE_MARGIN_MM && rate1 >= CFG_RR2_MM_H) ||
               (urate1 >= CFG_UR2_MM_H && u_clean >= CFG_U_WARN_MM);
    l3_raise = (b_eff >= CFG_DANGER_LEVEL_MM - CFG_M3_DIRECT_MM) ||
               (pred_up_mm >= CFG_DANGER_LEVEL_MM - CFG_MARGIN3_UP_MM) ||
               (b_eff >= CFG_DANGER_LEVEL_MM - CFG_M3_RATE_MM && rate1 >= CFG_RR3_MM_H) ||
               ((health == HEALTH_STUCK || health == HEALTH_SILENT) &&
                pred_up_mm >= CFG_DANGER_LEVEL_MM - CFG_MARGIN3_FAULT_MM);
  } else {
    l1_raise = (rate1 >= CFG_RATE1_L1_MM_H) ||
               (b_eff >= CFG_WARNING_LEVEL_MM - CFG_M1_WARN_MARGIN_MM);
    l2_raise = (b_eff >= CFG_WARNING_LEVEL_MM) ||
               (b_eff >= CFG_WARNING_LEVEL_MM - CFG_M2_RATE_MARGIN_MM && rate1 >= CFG_RR2_MM_H);
    l3_raise = (b_eff >= CFG_DANGER_LEVEL_MM - CFG_M3_DIRECT_MM) ||
               (b_eff >= CFG_DANGER_LEVEL_MM - CFG_M3_RATE_MM && rate1 >= CFG_RR3_MM_H);
  }

  int target = l3_raise ? 3 : (l2_raise ? 2 : (l1_raise ? 1 : 0));
  if (target > st.state) {
    st.state = target;
    st.clear_streak = 0;
  } else if (target < st.state) {
    bool clear_ok = false;
    if (st.state == 3) {
      bool up_clear = !full_mode || (pred_up_mm < CFG_DANGER_LEVEL_MM - CFG_CLEAR_MARGIN3_MM);
      clear_ok = (b_eff < CFG_DANGER_LEVEL_MM - CFG_CLEAR_MARGIN3_MM) &&
                 (rate1 <= CFG_CLEAR_MAX_RATE_MM_H) && up_clear;
    } else if (st.state == 2) {
      bool up_clear = !full_mode || (pred_up_mm < CFG_WARNING_LEVEL_MM - CFG_CLEAR_MARGIN2_MM);
      clear_ok = (b_eff < CFG_WARNING_LEVEL_MM - CFG_CLEAR_MARGIN2_MM) &&
                 (rate1 <= CFG_CLEAR_MAX_RATE_MM_H) && up_clear;
    } else {
      clear_ok = (!l1_raise) &&
                 (b_eff < CFG_WARNING_LEVEL_MM - CFG_CLEAR_MARGIN1_MM) &&
                 (rate1 <= CFG_CLEAR_MAX_RATE_MM_H);
    }
    if (clear_ok) {
      st.clear_streak += 1;
      if (st.clear_streak >= CFG_HYSTERESIS_STEPS) {
        st.state -= 1;
        st.clear_streak = 0;
      }
    } else {
      st.clear_streak = 0;
    }
  } else {
    st.clear_streak = 0;
  }

  return StepResult{st.state, health, device_fault, b_clean, b_eff, pred_up_mm, rate1};
}
