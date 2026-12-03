# Simulation Results Summary (River Wharfe: Addingham -> Collingham)

**Headline:** Level 3 fired 172 minutes (median; test median 210 min) before danger level in 15 of 16 events (6 of 6 unseen test events); there were 1.00 false L3 alerts per year (train 1.00/yr, test 1.00/yr).

## Table 1: Danger-Level Events (Run B: Faulty Data, Full Logic)
| event_id | period | crossing_time | peak_m | l1_time | l2_time | l3_time | l3_lead_min | target_met_60m | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | train | 2021-01-20T00:15:00+00:00 | 4.003 | 2021-01-19T08:45:00+00:00 | 2021-01-19T11:45:00+00:00 | 2021-01-19T23:00:00+00:00 | 75.0 | True | SPIKE_02 |
| 2 | train | 2021-11-01T12:00:00+00:00 | 3.223 | 2021-11-01T04:30:00+00:00 | 2021-11-01T04:30:00+00:00 | 2021-11-01T10:15:00+00:00 | 105.0 | True | Clean window |
| 3 | train | 2022-02-06T06:30:00+00:00 | 3.152 | 2022-02-05T19:30:00+00:00 | 2022-02-06T00:00:00+00:00 | 2022-02-06T03:00:00+00:00 | 210.0 | True | Clean window |
| 4 | train | 2022-02-20T11:30:00+00:00 | 4.859 | 2022-02-20T03:15:00+00:00 | 2022-02-20T06:45:00+00:00 | 2022-02-20T09:45:00+00:00 | 105.0 | True | Clean window |
| 5 | train | 2023-01-10T23:30:00+00:00 | 3.66 | 2023-01-10T15:30:00+00:00 | 2023-01-10T16:00:00+00:00 | 2023-01-10T20:45:00+00:00 | 165.0 | True | Clean window |
| 6 | train | 2023-10-06T16:00:00+00:00 | 3.291 | 2023-10-06T04:30:00+00:00 | 2023-10-06T04:30:00+00:00 | 2023-10-06T11:00:00+00:00 | 300.0 | True | Clean window |
| 7 | train | 2023-10-20T18:45:00+00:00 | 3.445 | 2023-10-20T08:00:00+00:00 | 2023-10-20T14:15:00+00:00 | 2023-10-20T18:00:00+00:00 | 45.0 | False | Lead < 60m |
| 8 | train | 2023-11-14T02:30:00+00:00 | 3.544 | 2023-11-13T14:00:00+00:00 | 2023-11-13T20:30:00+00:00 | 2023-11-13T23:30:00+00:00 | 180.0 | True | Clean window |
| 9 | train | 2023-12-10T00:15:00+00:00 | 3.719 | 2023-12-09T14:15:00+00:00 | 2023-12-09T20:15:00+00:00 | 2023-12-09T22:15:00+00:00 | 120.0 | True | Clean window |
| 10 | train | 2023-12-27T20:15:00+00:00 | 3.504 | 2023-12-27T09:30:00+00:00 | 2023-12-27T13:15:00+00:00 | 2023-12-27T18:15:00+00:00 | 120.0 | True | Clean window |
| 11 | test | 2024-01-02T10:45:00+00:00 | 3.159 | 2023-12-27T09:30:00+00:00 | 2024-01-01T02:00:00+00:00 | 2024-01-02T09:30:00+00:00 | 75.0 | True | Clean window |
| 12 | test | 2024-01-22T02:45:00+00:00 | 3.531 | 2024-01-21T13:45:00+00:00 | 2024-01-21T19:45:00+00:00 | 2024-01-21T23:00:00+00:00 | 225.0 | True | Clean window |
| 13 | test | 2024-01-24T01:15:00+00:00 | 3.581 | 2024-01-23T17:15:00+00:00 | 2024-01-23T21:15:00+00:00 | 2024-01-23T22:00:00+00:00 | 195.0 | True | Clean window |
| 14 | test | 2024-11-24T04:00:00+00:00 | 3.345 | 2024-11-23T11:15:00+00:00 | 2024-11-23T19:15:00+00:00 | 2024-11-24T00:00:00+00:00 | 240.0 | True | Clean window |
| 15 | test | 2025-01-01T04:00:00+00:00 | 4.26 | 2024-12-31T19:15:00+00:00 | 2024-12-31T23:30:00+00:00 | 2025-01-01T00:15:00+00:00 | 225.0 | True | GAP_FLOOD_TEST |
| 16 | test | 2025-09-21T04:45:00+00:00 | 3.502 | 2025-09-20T10:15:00+00:00 | 2025-09-20T18:15:00+00:00 | 2025-09-21T01:45:00+00:00 | 180.0 | True | Clean window |

## Table 2: False Alarms Comparison (Runs A-D)
| run | level | episodes_total | train_false_strict | test_false_strict | total_false_strict | per_year_strict | train_per_year_strict | test_per_year_strict | total_false_lenient | per_year_lenient |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A_clean_full | L1 | 616 | 274 | 182 | 456 | 91.21 | 91.4 | 90.94 | 395 | 79.01 |
| A_clean_full | L2 | 111 | 19 | 21 | 40 | 8.0 | 6.34 | 10.49 | 8 | 1.6 |
| A_clean_full | L3 | 21 | 3 | 2 | 5 | 1.0 | 1.0 | 1.0 | 0 | 0.0 |
| B_faulty_full | L1 | 617 | 274 | 183 | 457 | 91.41 | 91.4 | 91.44 | 396 | 79.21 |
| B_faulty_full | L2 | 111 | 19 | 21 | 40 | 8.0 | 6.34 | 10.49 | 8 | 1.6 |
| B_faulty_full | L3 | 21 | 3 | 2 | 5 | 1.0 | 1.0 | 1.0 | 0 | 0.0 |
| C_faulty_local | L1 | 206 | 46 | 40 | 86 | 17.2 | 15.34 | 19.99 | 54 | 10.8 |
| C_faulty_local | L2 | 71 | 8 | 8 | 16 | 3.2 | 2.67 | 4.0 | 2 | 0.4 |
| C_faulty_local | L3 | 20 | 3 | 1 | 4 | 0.8 | 1.0 | 0.5 | 0 | 0.0 |
| D_stress_full | L1 | 616 | 274 | 182 | 456 | 91.21 | 91.4 | 90.94 | 395 | 79.01 |
| D_stress_full | L2 | 111 | 19 | 21 | 40 | 8.0 | 6.34 | 10.49 | 8 | 1.6 |
| D_stress_full | L3 | 21 | 3 | 2 | 5 | 1.0 | 1.0 | 1.0 | 0 | 0.0 |

## Table 3: Fault Handling Verification
| fault | injected | detected | time_to_detect | effect_on_alerts |
| --- | --- | --- | --- | --- |
| Debris spikes (25 single-reading) | 25 spikes (1.0-4.0m, incl. 0m & 6.359m) | 25/25 | 0 min (immediate at sample) | 0 false L3 caused by spikes; 1-step hold rejected excursions |
| Stuck sensor 12 h (quiet period) | 48 samples @ 0.667 m (2024-06-15 06:00) | Yes | 450 min | Switched to virtual sensor; max alert state=1 (no false flood alert) |
| Data gap 6 h (Event 15 rising limb) | 24 NaN samples (2024-12-31 22:45..04:30) | Yes | 15 min | Virtual sensor maintained prediction; L3 fired at 2025-01-01 00:15 |
| Stress: Stuck 12 h (Event 12 rising limb) | 48 samples @ 2.441 m (2024-01-21 22:45) | Yes | 150 min | Fast 3h high-flow stuck check triggered virtual sensor; L3 fired at 2024-01-21 23:00 |