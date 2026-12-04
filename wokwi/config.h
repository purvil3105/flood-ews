#pragma once
// Auto-generated from config.yaml by src/export_wokwi.py — DO NOT EDIT MANUALLY.

#define CFG_WARNING_LEVEL_MM      2311
#define CFG_DANGER_LEVEL_MM       3115
#define CFG_DECK_BOTTOM_MM        6359
#define CFG_SENSOR_FLOOR_MM       859
#define CFG_SENSOR_FACE_MM        5359
#define CFG_SENSOR_MAX_RANGE_MM   4500

#define CFG_LAG_STEPS             28
#define CFG_PRED_HORIZON_STEPS    12
#define CFG_HYSTERESIS_STEPS      8

#define CFG_MAX_STEP_MM           600
#define CFG_SILENT_SAMPLES        2
#define CFG_STUCK_FAST_SAMPLES    6
#define CFG_STUCK_ABS_SAMPLES     12
#define CFG_STUCK_UP_CHG_MM       100
#define CFG_UP_SILENT_SAMPLES     4
#define CFG_UP_MAX_MM             6000

// Virtual sensor: piecewise-linear median transfer bridge = f(upstream(t - lag)), train-only fit
#define CFG_VS_N                  11
#define CFG_VS_U_MM               {170, 400, 600, 800, 1000, 1200, 1400, 1600, 1800, 2000, 2200}
#define CFG_VS_B_MM               {440, 633, 896, 1184, 1564, 2012, 2464, 3028, 3383, 3734, 4771}
#define CFG_VS_FAULT_MARGIN_MM    550

#define CFG_RAIN_6H_L1_TENTH_MM   300
#define CFG_URATE1_L1_MM_H        250
#define CFG_RATE1_L1_MM_H         250
#define CFG_M1_WARN_MARGIN_MM     400

#define CFG_M2_UP_MARGIN_MM       0
#define CFG_M2_RATE_MARGIN_MM     300
#define CFG_RR2_MM_H              300
#define CFG_UR2_MM_H              400
#define CFG_U_WARN_MM             1200

#define CFG_M3_DIRECT_MM          100
#define CFG_MARGIN3_UP_MM         0
#define CFG_M3_RATE_MM            450
#define CFG_RR3_MM_H              300
#define CFG_MARGIN3_FAULT_MM      150

#define CFG_CLEAR_MARGIN3_MM      300
#define CFG_CLEAR_MARGIN2_MM      300
#define CFG_CLEAR_MARGIN1_MM      500
#define CFG_CLEAR_MAX_RATE_MM_H   100
