# Ablation experiment — results

Design: tools/ABLATION_DESIGN.md (committed before this code). Seeds 0..29 × 200 patients × 300 steps per scenario. Values are mean ± SD across seeds; paired differences are variant − full, mean [95 % t interval].

## Reproduction checks (design section E)

| Check | Description | Status | Detail |
|---|---|---|---|
| E1 | iid: per-seed metrics of baseline/single/full equal temporal_results.json (seeds 0..29) | **PASS** |  |
| E1 | iid: aggregate of baseline/single/full equals temporal_results.json | **PASS** |  |
| E3 | iid: per-step flags identical for every patient (full and single and baseline vs te.run_variants; no_trend vs full) | **PASS** | patients=6000; mismatching patients={'full': 0, 'no_trend': 0, 'single': 0, 'baseline': 0} |
| E5 | iid: follow-up accounting complete | **PASS** | {'unaccounted': 0, 'uncategorised': 0, 'sum_mismatch': 0} |
| E2 | ar_rho_0.80: per-seed metrics of baseline/single/full equal temporal_posthoc_results.json (seeds 0..29) | **PASS** |  |
| E2 | ar_rho_0.80: aggregate of baseline/single/full equals temporal_posthoc_results.json | **PASS** |  |
| E3 | ar_rho_0.80: per-step flags identical for every patient (full and single and baseline vs te.run_variants; no_trend vs full) | **PASS** | patients=6000; mismatching patients={'full': 0, 'no_trend': 0, 'single': 0, 'baseline': 0} |
| E5 | ar_rho_0.80: follow-up accounting complete | **PASS** | {'unaccounted': 0, 'uncategorised': 0, 'sum_mismatch': 0} |
| E2 | ar_rho_0.95: per-seed metrics of baseline/single/full equal temporal_posthoc_results.json (seeds 0..29) | **PASS** |  |
| E2 | ar_rho_0.95: aggregate of baseline/single/full equals temporal_posthoc_results.json | **PASS** |  |
| E3 | ar_rho_0.95: per-step flags identical for every patient (full and single and baseline vs te.run_variants; no_trend vs full) | **PASS** | patients=6000; mismatching patients={'full': 0, 'no_trend': 0, 'single': 0, 'baseline': 0} |
| E5 | ar_rho_0.95: follow-up accounting complete | **PASS** | {'unaccounted': 0, 'uncategorised': 0, 'sum_mismatch': 0} |
| E4 | iid full: rounded values of design section E | **PASS** | detection_rate: expected 0.993, obtained 0.993; delay_mean: expected 18.34, obtained 18.34; fa_per_1000: expected 1.41, obtained 1.41; fa_controlled: expected 1.52, obtained 1.52; fa_noncontrolled: expected 1.30, obtained 1.30 |
| E4 | iid single: rounded values of design section E | **PASS** | detection_rate: expected 1.000, obtained 1.000; delay_mean: expected 10.48, obtained 10.48; fa_per_1000: expected 19.40, obtained 19.40; fa_controlled: expected 0.78, obtained 0.78; fa_noncontrolled: expected 39.55, obtained 39.55 |
| E4 | iid baseline: rounded values of design section E | **PASS** | detection_rate: expected 1.000, obtained 1.000; delay_mean: expected 2.76, obtained 2.76; fa_per_1000: expected 7.09, obtained 7.09; fa_controlled: expected 8.17, obtained 8.17; fa_noncontrolled: expected 5.93, obtained 5.93 |
| E4 | ar_rho_0.80 full: rounded values of design section E | **PASS** | detection_rate: expected 0.979, obtained 0.979; delay_mean: expected 17.82, obtained 17.82; fa_per_1000: expected 5.14, obtained 5.14 |
| E4 | ar_rho_0.95 full: rounded values of design section E | **PASS** | detection_rate: expected 0.914, obtained 0.914; delay_mean: expected 18.34, obtained 18.34; fa_per_1000: expected 4.12, obtained 4.12 |

Blocking checks (E1, E2, E3, E5) failed: **False**.

## Scenario: iid

### Detection and alerts — group: all

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 | 4.09 ± 0.13 | 1.46 ± 0.16 | 0.074 ± 0.023 |
| no_confirmation | 1.000 ± 0.000 | 10.52 ± 0.60 | 9.90 ± 0.84 | 19.51 ± 0.25 | 7.79 ± 0.16 | 39.95 ± 0.81 | 0.891 ± 0.023 |
| no_handover_reset | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 | 4.36 ± 0.14 | 1.46 ± 0.16 | 0.074 ± 0.023 |
| no_handover_isolated | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 | 4.31 ± 0.14 | 1.46 ± 0.16 | 0.074 ± 0.023 |
| per_env_shared_repo | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 | 4.31 ± 0.14 | 1.46 ± 0.16 | 0.074 ± 0.023 |
| no_trend | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 | 4.09 ± 0.13 | 1.46 ± 0.16 | 0.074 ± 0.023 |
| single (= no_confirmation_no_lifecycle) | 1.000 ± 0.000 | 10.48 ± 0.59 | 9.88 ± 0.87 | 19.40 ± 0.25 | 17.96 ± 0.51 | 43.19 ± 0.93 | 0.892 ± 0.023 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 2.76 ± 0.29 | 2.33 ± 0.48 | 7.09 ± 0.21 | 38.42 ± 0.54 | 206.72 ± 2.05 | 1.000 ± 0.000 |
| kofn_3_3 | 0.899 ± 0.036 | 22.26 ± 0.62 | 21.23 ± 0.91 | 0.30 ± 0.06 | 1.91 ± 0.10 | 0.30 ± 0.06 | 0.014 ± 0.012 |
| kofn_2_3 | 0.999 ± 0.002 | 16.99 ± 0.61 | 17.50 ± 1.40 | 5.16 ± 0.30 | 2.81 ± 0.13 | 5.82 ± 0.39 | 0.254 ± 0.038 |
| ewma_0.3 | 0.984 ± 0.013 | 21.57 ± 0.77 | 20.95 ± 2.00 | 0.29 ± 0.08 | 2.03 ± 0.11 | 0.30 ± 0.09 | 0.015 ± 0.012 |
| ewma_0.5 | 1.000 ± 0.002 | 17.26 ± 0.71 | 17.42 ± 1.62 | 4.02 ± 0.25 | 3.32 ± 0.13 | 4.50 ± 0.30 | 0.200 ± 0.026 |

### Detection and alerts — group: controlled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 | 3.89 ± 0.22 | 1.57 ± 0.17 | 0.078 ± 0.039 |
| no_confirmation | 1.000 ± 0.000 | 12.60 ± 0.82 | 12.10 ± 1.35 | 0.79 ± 0.16 | 7.62 ± 0.26 | 1.57 ± 0.17 | 0.881 ± 0.045 |
| no_handover_reset | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 | 4.18 ± 0.23 | 1.57 ± 0.17 | 0.078 ± 0.039 |
| no_handover_isolated | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 | 4.11 ± 0.23 | 1.57 ± 0.17 | 0.078 ± 0.039 |
| per_env_shared_repo | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 | 4.11 ± 0.23 | 1.57 ± 0.17 | 0.078 ± 0.039 |
| no_trend | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 | 3.89 ± 0.22 | 1.57 ± 0.17 | 0.078 ± 0.039 |
| single (= no_confirmation_no_lifecycle) | 1.000 ± 0.000 | 12.60 ± 0.82 | 12.10 ± 1.35 | 0.78 ± 0.16 | 17.42 ± 0.79 | 1.57 ± 0.17 | 0.881 ± 0.045 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 3.57 ± 0.37 | 3.47 ± 0.67 | 8.17 ± 0.25 | 37.55 ± 0.79 | 114.12 ± 1.83 | 1.000 ± 0.000 |
| kofn_3_3 | 0.903 ± 0.057 | 22.63 ± 0.89 | 21.67 ± 1.09 | 0.00 ± 0.01 | 1.96 ± 0.17 | 0.00 ± 0.01 | 0.012 ± 0.016 |
| kofn_2_3 | 0.999 ± 0.003 | 17.62 ± 0.80 | 17.73 ± 1.52 | 0.01 ± 0.02 | 2.85 ± 0.20 | 0.02 ± 0.02 | 0.231 ± 0.044 |
| ewma_0.3 | 0.984 ± 0.017 | 21.42 ± 0.92 | 20.83 ± 2.10 | 0.01 ± 0.02 | 2.10 ± 0.18 | 0.01 ± 0.02 | 0.010 ± 0.016 |
| ewma_0.5 | 0.999 ± 0.003 | 17.72 ± 0.83 | 17.67 ± 1.79 | 0.01 ± 0.02 | 3.37 ± 0.21 | 0.01 ± 0.02 | 0.181 ± 0.051 |

### Detection and alerts — group: noncontrolled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.30 ± 0.24 | 4.29 ± 0.22 | 1.35 ± 0.24 | 0.070 ± 0.038 |
| no_confirmation | 1.000 ± 0.000 | 8.51 ± 1.06 | 6.48 ± 1.55 | 39.78 ± 0.48 | 7.95 ± 0.28 | 81.50 ± 1.56 | 0.901 ± 0.035 |
| no_handover_reset | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.29 ± 0.24 | 4.53 ± 0.24 | 1.35 ± 0.24 | 0.070 ± 0.038 |
| no_handover_isolated | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.29 ± 0.24 | 4.51 ± 0.24 | 1.35 ± 0.24 | 0.070 ± 0.038 |
| per_env_shared_repo | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.29 ± 0.24 | 4.51 ± 0.24 | 1.35 ± 0.24 | 0.070 ± 0.038 |
| no_trend | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.30 ± 0.24 | 4.29 ± 0.22 | 1.35 ± 0.24 | 0.070 ± 0.038 |
| single (= no_confirmation_no_lifecycle) | 1.000 ± 0.000 | 8.43 ± 1.05 | 6.30 ± 1.55 | 39.55 ± 0.50 | 18.51 ± 0.92 | 88.24 ± 1.82 | 0.903 ± 0.035 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 1.96 ± 0.29 | 1.35 ± 0.48 | 5.93 ± 0.37 | 39.25 ± 0.65 | 306.96 ± 3.33 | 1.000 ± 0.000 |
| kofn_3_3 | 0.894 ± 0.042 | 21.87 ± 1.04 | 20.62 ± 1.24 | 0.62 ± 0.13 | 1.86 ± 0.15 | 0.62 ± 0.13 | 0.015 ± 0.019 |
| kofn_2_3 | 0.999 ± 0.003 | 16.34 ± 1.01 | 17.02 ± 2.02 | 10.72 ± 0.61 | 2.77 ± 0.18 | 12.10 ± 0.79 | 0.276 ± 0.056 |
| ewma_0.3 | 0.983 ± 0.019 | 21.64 ± 1.30 | 21.30 ± 2.82 | 0.60 ± 0.16 | 1.96 ± 0.15 | 0.61 ± 0.17 | 0.020 ± 0.020 |
| ewma_0.5 | 1.000 ± 0.000 | 16.79 ± 1.22 | 17.25 ± 2.24 | 8.36 ± 0.52 | 3.28 ± 0.19 | 9.36 ± 0.62 | 0.220 ± 0.045 |

### Follow-ups (% of alert events) — group: all (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 14908 | 99.92 ± 0.12 | 73.88 ± 2.33 | 5.53 ± 0.94 | 20.51 ± 2.01 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.08 ± 0.12 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.78 ± 0.04 |
| no_confirmation | 89587 | 99.79 ± 0.08 | 92.92 ± 0.68 | 2.63 ± 0.41 | 4.24 ± 0.48 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.21 ± 0.08 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.24 ± 0.01 |
| no_handover_reset | 15718 | 91.99 ± 0.97 | 67.46 ± 2.17 | 5.88 ± 0.87 | 18.64 ± 1.74 | 0.00 ± 0.00 | 7.93 ± 0.95 | 0.08 ± 0.12 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.76 ± 0.04 |
| no_handover_isolated | 15573 | 99.83 ± 0.20 | 74.61 ± 1.93 | 6.01 ± 0.84 | 19.21 ± 1.76 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.08 ± 0.12 | 0.09 ± 0.13 | 7.93 ± 0.96 | 3.39 ± 0.20 |
| per_env_shared_repo | 15573 | 99.83 ± 0.20 | 74.61 ± 1.93 | 6.01 ± 0.84 | 19.21 ± 1.76 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.08 ± 0.12 | 0.09 ± 0.13 | 7.93 ± 0.96 | 3.39 ± 0.20 |
| no_trend | 14908 | 99.92 ± 0.12 | 73.88 ± 2.33 | 5.53 ± 0.94 | 20.51 ± 2.01 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.08 ± 0.12 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.78 ± 0.04 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: controlled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 10131 | 99.93 ± 0.13 | 72.71 ± 2.72 | 5.62 ± 1.28 | 21.60 ± 2.20 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.13 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.80 ± 0.04 |
| no_confirmation | 9656 | 99.93 ± 0.14 | 73.46 ± 2.68 | 5.79 ± 1.33 | 20.68 ± 2.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.14 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.79 ± 0.04 |
| no_handover_reset | 10616 | 92.38 ± 1.39 | 65.45 ± 2.82 | 5.99 ± 1.31 | 20.94 ± 2.19 | 0.00 ± 0.00 | 7.55 ± 1.39 | 0.07 ± 0.12 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.81 ± 0.04 |
| no_handover_isolated | 10494 | 99.88 ± 0.18 | 72.13 ± 2.43 | 6.20 ± 1.33 | 21.56 ± 2.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.13 | 0.05 ± 0.11 | 7.61 ± 1.40 | 3.36 ± 0.28 |
| per_env_shared_repo | 10494 | 99.88 ± 0.18 | 72.13 ± 2.43 | 6.20 ± 1.33 | 21.56 ± 2.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.13 | 0.05 ± 0.11 | 7.61 ± 1.40 | 3.36 ± 0.28 |
| no_trend | 10131 | 99.93 ± 0.13 | 72.71 ± 2.72 | 5.62 ± 1.28 | 21.60 ± 2.20 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.13 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.80 ± 0.04 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: noncontrolled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 4777 | 99.89 ± 0.25 | 76.33 ± 3.43 | 5.34 ± 1.03 | 18.22 ± 3.22 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.11 ± 0.25 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.73 ± 0.09 |
| no_confirmation | 79931 | 99.78 ± 0.09 | 95.27 ± 0.54 | 2.25 ± 0.38 | 2.26 ± 0.40 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.22 ± 0.09 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.18 ± 0.01 |
| no_handover_reset | 5102 | 91.16 ± 1.86 | 71.60 ± 3.37 | 5.66 ± 1.42 | 13.90 ± 3.02 | 0.00 ± 0.00 | 8.74 ± 1.92 | 0.10 ± 0.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.68 ± 0.08 |
| no_handover_isolated | 5079 | 99.72 ± 0.38 | 79.67 ± 3.45 | 5.65 ± 1.45 | 14.40 ± 3.11 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.10 ± 0.23 | 0.17 ± 0.32 | 8.63 ± 1.94 | 3.44 ± 0.40 |
| per_env_shared_repo | 5079 | 99.72 ± 0.38 | 79.67 ± 3.45 | 5.65 ± 1.45 | 14.40 ± 3.11 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.10 ± 0.23 | 0.17 ± 0.32 | 8.63 ± 1.94 | 3.44 ± 0.40 |
| no_trend | 4777 | 99.89 ± 0.25 | 76.33 ± 3.43 | 5.34 ± 1.03 | 18.22 ± 3.22 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.11 ± 0.25 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.73 ± 0.09 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Paired differences vs full — group: all

| Variant | Δ detection | Δ delay mean | Δ FA/1000 | Δ alerts/episode | Δ outside/1000 | Δ with-outcome % |
|---|---|---|---|---|---|---|
| no_confirmation | +0.007 [+0.003, +0.010] | -7.82 [-8.08, -7.57] | +18.10 [+18.00, +18.20] | +3.70 [+3.63, +3.77] | +38.48 [+38.19, +38.77] | -0.12 [-0.18, -0.07] |
| no_handover_reset | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | -0.00 [-0.00, +0.00] | +0.27 [+0.25, +0.28] | +0.00 [+0.00, +0.00] | -7.93 [-8.29, -7.57] |
| no_handover_isolated | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | -0.00 [-0.00, +0.00] | +0.22 [+0.20, +0.24] | -0.00 [-0.00, +0.00] | -0.09 [-0.14, -0.04] |
| per_env_shared_repo | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | -0.00 [-0.00, +0.00] | +0.22 [+0.20, +0.24] | -0.00 [-0.00, +0.00] | -0.09 [-0.14, -0.04] |
| no_trend | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] |
| single (= no_confirmation_no_lifecycle) | +0.007 [+0.003, +0.010] | -7.86 [-8.12, -7.60] | +17.98 [+17.88, +18.09] | +13.87 [+13.69, +14.04] | +41.73 [+41.40, +42.06] | n/a |
| baseline (NEWS2-like, reference) | +0.007 [+0.003, +0.010] | -15.58 [-15.84, -15.33] | +5.68 [+5.57, +5.79] | +34.33 [+34.12, +34.54] | +205.26 [+204.52, +206.00] | n/a |
| kofn_3_3 | -0.095 [-0.107, -0.082] | +3.92 [+3.72, +4.12] | -1.12 [-1.17, -1.06] | -2.19 [-2.22, -2.15] | -1.17 [-1.22, -1.11] | n/a |
| kofn_2_3 | +0.006 [+0.002, +0.009] | -1.35 [-1.57, -1.13] | +3.74 [+3.64, +3.85] | -1.28 [-1.35, -1.21] | +4.35 [+4.21, +4.50] | n/a |
| ewma_0.3 | -0.010 [-0.014, -0.005] | +3.22 [+2.99, +3.46] | -1.12 [-1.18, -1.06] | -2.06 [-2.12, -2.00] | -1.16 [-1.22, -1.11] | n/a |
| ewma_0.5 | +0.006 [+0.003, +0.010] | -1.08 [-1.35, -0.81] | +2.61 [+2.50, +2.71] | -0.77 [-0.84, -0.70] | +3.04 [+2.92, +3.15] | n/a |

no_trend (C8): alert events whose final severity differs from full: 0; patients with a different number of events: 0.

### per_env_shared_repo vs no_handover_isolated (design section H)

| Check | Expected | Obtained |
|---|---|---|
| H9a: patients whose per-step flags differ | 0 of 6000 | 0 |
| H9a: patients whose alert events (step, biomarker, tier) differ | 0 | 0 |
| H9b: patients whose follow-up categories differ | 0 | 0 |
| H9c: paired alert events whose final severity differs | 0 | 0 |
| H9d / C9: paired alert events whose risk score differs | > 0 and < 15 % | 1044 of 15573 (6.70 %) |
| H9e / C10: steps where the shared history differs from full's | 0 | 0 |
| C10 (control): steps where full's history differs from the last readings | 0 | 0 |

Trend state of the alert events (% of each variant's alert events):

| Variant | available | insufficient_history | indeterminate | alert events |
|---|---|---|---|---|
| full | 96.14 | 0.20 | 3.66 | 14908 |
| no_handover_isolated | 96.32 | 0.37 | 3.31 | 15573 |
| per_env_shared_repo | 96.10 | 0.19 | 3.71 | 15573 |

## Scenario: ar_rho_0.80

### Detection and alerts — group: all

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.979 ± 0.014 | 17.82 ± 0.72 | 18.53 ± 1.21 | 5.14 ± 0.22 | 2.54 ± 0.13 | 6.47 ± 0.25 | 0.255 ± 0.042 |
| no_confirmation | 0.995 ± 0.006 | 14.07 ± 0.70 | 14.28 ± 1.24 | 12.46 ± 0.31 | 3.97 ± 0.17 | 22.75 ± 0.63 | 0.607 ± 0.045 |
| no_handover_reset | 0.979 ± 0.014 | 17.82 ± 0.72 | 18.53 ± 1.21 | 5.13 ± 0.23 | 3.02 ± 0.11 | 6.51 ± 0.25 | 0.255 ± 0.042 |
| no_handover_isolated | 0.979 ± 0.014 | 17.83 ± 0.72 | 18.53 ± 1.21 | 5.13 ± 0.22 | 2.95 ± 0.11 | 6.48 ± 0.25 | 0.255 ± 0.042 |
| per_env_shared_repo | 0.979 ± 0.014 | 17.83 ± 0.72 | 18.53 ± 1.21 | 5.13 ± 0.22 | 2.95 ± 0.11 | 6.48 ± 0.25 | 0.255 ± 0.042 |
| no_trend | 0.979 ± 0.014 | 17.82 ± 0.72 | 18.53 ± 1.21 | 5.14 ± 0.22 | 2.54 ± 0.13 | 6.47 ± 0.25 | 0.255 ± 0.042 |
| single (= no_confirmation_no_lifecycle) | 0.995 ± 0.006 | 13.83 ± 0.70 | 14.13 ± 1.14 | 12.26 ± 0.31 | 18.08 ± 0.70 | 43.24 ± 1.49 | 0.614 ± 0.046 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 4.46 ± 0.37 | 3.98 ± 0.65 | 15.36 ± 0.28 | 38.50 ± 0.68 | 207.46 ± 3.10 | 0.980 ± 0.013 |
| kofn_3_3 | 0.949 ± 0.018 | 19.69 ± 0.72 | 20.05 ± 0.88 | 4.71 ± 0.22 | 1.71 ± 0.11 | 5.31 ± 0.25 | 0.228 ± 0.036 |
| kofn_2_3 | 0.982 ± 0.013 | 17.18 ± 0.69 | 17.70 ± 1.13 | 8.04 ± 0.30 | 1.96 ± 0.08 | 9.77 ± 0.37 | 0.403 ± 0.042 |
| ewma_0.3 | 0.937 ± 0.023 | 20.41 ± 0.66 | 20.35 ± 1.12 | 4.32 ± 0.23 | 1.43 ± 0.10 | 4.97 ± 0.29 | 0.215 ± 0.041 |
| ewma_0.5 | 0.978 ± 0.013 | 17.58 ± 0.74 | 18.05 ± 1.21 | 7.37 ± 0.32 | 1.98 ± 0.10 | 9.40 ± 0.46 | 0.360 ± 0.043 |

### Detection and alerts — group: controlled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.84 ± 0.15 | 2.48 ± 0.16 | 1.10 ± 0.17 | 0.238 ± 0.064 |
| no_confirmation | 0.995 ± 0.009 | 15.09 ± 1.18 | 15.13 ± 1.71 | 0.64 ± 0.13 | 3.91 ± 0.22 | 1.07 ± 0.16 | 0.575 ± 0.081 |
| no_handover_reset | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.83 ± 0.15 | 2.98 ± 0.19 | 1.15 ± 0.17 | 0.238 ± 0.064 |
| no_handover_isolated | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.83 ± 0.15 | 2.90 ± 0.18 | 1.15 ± 0.17 | 0.237 ± 0.064 |
| per_env_shared_repo | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.83 ± 0.15 | 2.90 ± 0.18 | 1.15 ± 0.17 | 0.237 ± 0.064 |
| no_trend | 0.978 ± 0.019 | 18.82 ± 1.35 | 19.00 ± 1.92 | 0.84 ± 0.15 | 2.48 ± 0.16 | 1.10 ± 0.17 | 0.238 ± 0.064 |
| single (= no_confirmation_no_lifecycle) | 0.995 ± 0.009 | 15.09 ± 1.18 | 15.13 ± 1.71 | 0.61 ± 0.12 | 17.63 ± 1.26 | 1.55 ± 0.28 | 0.575 ± 0.081 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 5.12 ± 0.45 | 5.00 ± 0.81 | 10.73 ± 0.56 | 37.55 ± 1.05 | 114.29 ± 3.18 | 0.975 ± 0.020 |
| kofn_3_3 | 0.947 ± 0.028 | 20.21 ± 1.23 | 20.13 ± 1.20 | 0.07 ± 0.06 | 1.72 ± 0.14 | 0.09 ± 0.07 | 0.210 ± 0.055 |
| kofn_2_3 | 0.982 ± 0.019 | 17.71 ± 1.07 | 17.83 ± 1.66 | 0.20 ± 0.08 | 1.93 ± 0.12 | 0.30 ± 0.11 | 0.372 ± 0.063 |
| ewma_0.3 | 0.936 ± 0.031 | 20.57 ± 1.21 | 20.35 ± 1.74 | 0.04 ± 0.03 | 1.42 ± 0.14 | 0.05 ± 0.04 | 0.205 ± 0.053 |
| ewma_0.5 | 0.976 ± 0.019 | 18.00 ± 1.17 | 18.00 ± 1.56 | 0.13 ± 0.07 | 1.93 ± 0.15 | 0.20 ± 0.10 | 0.333 ± 0.062 |

### Detection and alerts — group: noncontrolled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.981 ± 0.015 | 16.79 ± 1.14 | 17.58 ± 1.47 | 9.80 ± 0.44 | 2.61 ± 0.20 | 12.28 ± 0.52 | 0.272 ± 0.064 |
| no_confirmation | 0.996 ± 0.008 | 13.03 ± 1.12 | 13.00 ± 2.19 | 25.25 ± 0.65 | 4.04 ± 0.27 | 46.21 ± 1.32 | 0.643 ± 0.065 |
| no_handover_reset | 0.981 ± 0.015 | 16.79 ± 1.14 | 17.58 ± 1.47 | 9.78 ± 0.43 | 3.06 ± 0.17 | 12.31 ± 0.52 | 0.272 ± 0.064 |
| no_handover_isolated | 0.981 ± 0.015 | 16.80 ± 1.14 | 17.58 ± 1.47 | 9.77 ± 0.43 | 3.01 ± 0.17 | 12.25 ± 0.50 | 0.272 ± 0.064 |
| per_env_shared_repo | 0.981 ± 0.015 | 16.80 ± 1.14 | 17.58 ± 1.47 | 9.77 ± 0.43 | 3.01 ± 0.17 | 12.25 ± 0.50 | 0.272 ± 0.064 |
| no_trend | 0.981 ± 0.015 | 16.79 ± 1.14 | 17.58 ± 1.47 | 9.80 ± 0.44 | 2.61 ± 0.20 | 12.28 ± 0.52 | 0.272 ± 0.064 |
| single (= no_confirmation_no_lifecycle) | 0.996 ± 0.008 | 12.57 ± 1.14 | 12.58 ± 2.21 | 24.88 ± 0.65 | 18.58 ± 1.14 | 88.37 ± 3.09 | 0.657 ± 0.068 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 3.82 ± 0.61 | 2.87 ± 1.24 | 20.38 ± 0.54 | 39.43 ± 0.95 | 308.31 ± 4.85 | 0.986 ± 0.016 |
| kofn_3_3 | 0.952 ± 0.024 | 19.16 ± 1.09 | 19.92 ± 1.15 | 9.72 ± 0.46 | 1.71 ± 0.15 | 10.95 ± 0.52 | 0.246 ± 0.068 |
| kofn_2_3 | 0.983 ± 0.016 | 16.61 ± 1.03 | 17.30 ± 1.81 | 16.52 ± 0.64 | 2.00 ± 0.14 | 20.01 ± 0.77 | 0.435 ± 0.068 |
| ewma_0.3 | 0.939 ± 0.040 | 20.22 ± 1.26 | 20.12 ± 1.54 | 8.95 ± 0.48 | 1.44 ± 0.15 | 10.28 ± 0.61 | 0.224 ± 0.065 |
| ewma_0.5 | 0.981 ± 0.018 | 17.14 ± 1.06 | 17.90 ± 1.57 | 15.20 ± 0.65 | 2.03 ± 0.16 | 19.36 ± 0.94 | 0.387 ± 0.062 |

### Follow-ups (% of alert events) — group: all (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 18415 | 99.76 ± 0.24 | 62.02 ± 2.18 | 5.92 ± 1.04 | 31.82 ± 1.89 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.24 ± 0.24 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.09 ± 0.04 |
| no_confirmation | 49599 | 99.68 ± 0.13 | 73.90 ± 1.41 | 8.12 ± 0.64 | 17.66 ± 1.11 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.32 ± 0.13 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.79 ± 0.02 |
| no_handover_reset | 19925 | 90.27 ± 1.13 | 53.21 ± 2.17 | 5.87 ± 1.04 | 31.18 ± 1.81 | 0.00 ± 0.00 | 9.51 ± 1.18 | 0.22 ± 0.22 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.13 ± 0.04 |
| no_handover_isolated | 19682 | 99.26 ± 0.36 | 61.18 ± 2.22 | 6.01 ± 1.02 | 32.07 ± 1.81 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.22 ± 0.22 | 0.52 ± 0.28 | 9.18 ± 1.17 | 3.99 ± 0.25 |
| per_env_shared_repo | 19682 | 99.26 ± 0.36 | 61.18 ± 2.22 | 6.01 ± 1.02 | 32.07 ± 1.81 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.22 ± 0.22 | 0.52 ± 0.28 | 9.18 ± 1.17 | 3.99 ± 0.25 |
| no_trend | 18415 | 99.76 ± 0.24 | 62.02 ± 2.18 | 5.92 ± 1.04 | 31.82 ± 1.89 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.24 ± 0.24 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.09 ± 0.04 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: controlled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 5339 | 99.93 ± 0.19 | 53.31 ± 3.84 | 2.77 ± 1.08 | 43.85 ± 3.89 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.19 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.21 ± 0.07 |
| no_confirmation | 5060 | 99.92 ± 0.19 | 53.92 ± 3.98 | 3.70 ± 1.44 | 42.31 ± 4.11 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.08 ± 0.19 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.19 ± 0.08 |
| no_handover_reset | 6276 | 91.63 ± 1.79 | 46.13 ± 3.65 | 2.94 ± 1.05 | 42.56 ± 3.35 | 0.00 ± 0.00 | 8.30 ± 1.79 | 0.06 ± 0.16 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.24 ± 0.07 |
| no_handover_isolated | 6148 | 99.90 ± 0.20 | 52.78 ± 3.58 | 3.19 ± 1.03 | 43.93 ± 3.38 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.06 ± 0.17 | 0.03 ± 0.13 | 8.45 ± 1.86 | 3.94 ± 0.40 |
| per_env_shared_repo | 6148 | 99.90 ± 0.20 | 52.78 ± 3.58 | 3.19 ± 1.03 | 43.93 ± 3.38 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.06 ± 0.17 | 0.03 ± 0.13 | 8.45 ± 1.86 | 3.94 ± 0.40 |
| no_trend | 5339 | 99.93 ± 0.19 | 53.31 ± 3.84 | 2.77 ± 1.08 | 43.85 ± 3.89 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.07 ± 0.19 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.21 ± 0.07 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: noncontrolled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 13076 | 99.69 ± 0.32 | 65.57 ± 2.67 | 7.20 ± 1.44 | 26.93 ± 2.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.31 ± 0.32 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.04 ± 0.04 |
| no_confirmation | 44539 | 99.65 ± 0.14 | 76.16 ± 1.34 | 8.62 ± 0.66 | 14.87 ± 1.01 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.35 ± 0.14 | 0.00 ± 0.00 | 0.00 ± 0.00 | 1.74 ± 0.02 |
| no_handover_reset | 13649 | 89.64 ± 1.26 | 56.45 ± 2.29 | 7.21 ± 1.46 | 25.98 ± 1.99 | 0.00 ± 0.00 | 10.07 ± 1.32 | 0.29 ± 0.31 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.07 ± 0.05 |
| no_handover_isolated | 13534 | 98.97 ± 0.51 | 64.97 ± 2.37 | 7.28 ± 1.44 | 26.72 ± 1.93 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.30 ± 0.31 | 0.74 ± 0.39 | 9.51 ± 1.28 | 4.01 ± 0.26 |
| per_env_shared_repo | 13534 | 98.97 ± 0.51 | 64.97 ± 2.37 | 7.28 ± 1.44 | 26.72 ± 1.93 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.30 ± 0.31 | 0.74 ± 0.39 | 9.51 ± 1.28 | 4.01 ± 0.26 |
| no_trend | 13076 | 99.69 ± 0.32 | 65.57 ± 2.67 | 7.20 ± 1.44 | 26.93 ± 2.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.31 ± 0.32 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.04 ± 0.04 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Paired differences vs full — group: all

| Variant | Δ detection | Δ delay mean | Δ FA/1000 | Δ alerts/episode | Δ outside/1000 | Δ with-outcome % |
|---|---|---|---|---|---|---|
| no_confirmation | +0.016 [+0.011, +0.021] | -3.75 [-4.01, -3.49] | +7.32 [+7.19, +7.44] | +1.43 [+1.39, +1.47] | +16.28 [+16.08, +16.48] | -0.08 [-0.16, -0.01] |
| no_handover_reset | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | -0.01 [-0.02, -0.01] | +0.47 [+0.44, +0.50] | +0.04 [+0.03, +0.05] | -9.49 [-9.94, -9.05] |
| no_handover_isolated | +0.000 [+0.000, +0.000] | +0.01 [-0.01, +0.02] | -0.02 [-0.02, -0.01] | +0.41 [+0.38, +0.43] | +0.01 [-0.00, +0.02] | -0.50 [-0.61, -0.40] |
| per_env_shared_repo | +0.000 [+0.000, +0.000] | +0.01 [-0.01, +0.02] | -0.02 [-0.02, -0.01] | +0.41 [+0.38, +0.43] | +0.01 [-0.00, +0.02] | -0.50 [-0.61, -0.40] |
| no_trend | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] |
| single (= no_confirmation_no_lifecycle) | +0.016 [+0.011, +0.021] | -3.99 [-4.25, -3.72] | +7.12 [+6.99, +7.25] | +15.54 [+15.27, +15.81] | +36.78 [+36.29, +37.26] | n/a |
| baseline (NEWS2-like, reference) | +0.021 [+0.016, +0.026] | -13.36 [-13.66, -13.05] | +10.22 [+10.09, +10.36] | +35.96 [+35.72, +36.20] | +200.99 [+199.88, +202.11] | n/a |
| kofn_3_3 | -0.031 [-0.036, -0.025] | +1.87 [+1.70, +2.04] | -0.44 [-0.47, -0.40] | -0.83 [-0.87, -0.79] | -1.16 [-1.20, -1.12] | n/a |
| kofn_2_3 | +0.003 [-0.003, +0.009] | -0.64 [-0.84, -0.44] | +2.90 [+2.81, +2.98] | -0.58 [-0.62, -0.53] | +3.30 [+3.20, +3.40] | n/a |
| ewma_0.3 | -0.042 [-0.052, -0.033] | +2.59 [+2.36, +2.82] | -0.82 [-0.89, -0.75] | -1.12 [-1.16, -1.07] | -1.50 [-1.57, -1.43] | n/a |
| ewma_0.5 | -0.001 [-0.006, +0.004] | -0.24 [-0.43, -0.05] | +2.23 [+2.14, +2.32] | -0.57 [-0.61, -0.52] | +2.93 [+2.82, +3.05] | n/a |

no_trend (C8): alert events whose final severity differs from full: 0; patients with a different number of events: 0.

### per_env_shared_repo vs no_handover_isolated (design section H)

| Check | Expected | Obtained |
|---|---|---|
| H9a: patients whose per-step flags differ | 0 of 6000 | 0 |
| H9a: patients whose alert events (step, biomarker, tier) differ | 0 | 0 |
| H9b: patients whose follow-up categories differ | 0 | 0 |
| H9c: paired alert events whose final severity differs | 0 | 0 |
| H9d / C9: paired alert events whose risk score differs | > 0 and < 15 % | 1416 of 19682 (7.19 %) |
| H9e / C10: steps where the shared history differs from full's | 0 | 0 |
| C10 (control): steps where full's history differs from the last readings | 0 | 0 |

Trend state of the alert events (% of each variant's alert events):

| Variant | available | insufficient_history | indeterminate | alert events |
|---|---|---|---|---|
| full | 95.67 | 0.13 | 4.20 | 18415 |
| no_handover_isolated | 94.56 | 1.58 | 3.86 | 19682 |
| per_env_shared_repo | 95.82 | 0.12 | 4.06 | 19682 |

## Scenario: ar_rho_0.95

### Detection and alerts — group: all

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.914 ± 0.023 | 18.34 ± 0.70 | 18.97 ± 0.61 | 4.12 ± 0.29 | 1.77 ± 0.09 | 5.98 ± 0.43 | 0.209 ± 0.041 |
| no_confirmation | 0.942 ± 0.020 | 16.45 ± 0.82 | 17.35 ± 1.02 | 6.76 ± 0.25 | 2.36 ± 0.13 | 12.77 ± 0.53 | 0.355 ± 0.035 |
| no_handover_reset | 0.916 ± 0.023 | 18.32 ± 0.70 | 18.93 ± 0.68 | 4.11 ± 0.28 | 2.34 ± 0.11 | 6.02 ± 0.42 | 0.209 ± 0.041 |
| no_handover_isolated | 0.915 ± 0.023 | 18.39 ± 0.72 | 18.95 ± 0.69 | 4.03 ± 0.28 | 2.25 ± 0.10 | 5.81 ± 0.39 | 0.205 ± 0.041 |
| per_env_shared_repo | 0.915 ± 0.023 | 18.39 ± 0.72 | 18.95 ± 0.69 | 4.03 ± 0.28 | 2.25 ± 0.10 | 5.81 ± 0.39 | 0.205 ± 0.041 |
| no_trend | 0.914 ± 0.023 | 18.34 ± 0.70 | 18.97 ± 0.61 | 4.12 ± 0.29 | 1.77 ± 0.09 | 5.98 ± 0.43 | 0.209 ± 0.041 |
| single (= no_confirmation_no_lifecycle) | 0.944 ± 0.021 | 16.08 ± 0.86 | 17.17 ± 1.06 | 6.51 ± 0.22 | 18.17 ± 0.83 | 43.47 ± 2.61 | 0.365 ± 0.035 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 5.71 ± 0.43 | 5.63 ± 0.66 | 12.39 ± 0.28 | 38.61 ± 0.71 | 207.86 ± 5.74 | 0.793 ± 0.037 |
| kofn_3_3 | 0.877 ± 0.033 | 19.36 ± 0.67 | 20.12 ± 0.89 | 4.13 ± 0.29 | 1.25 ± 0.07 | 5.03 ± 0.36 | 0.205 ± 0.040 |
| kofn_2_3 | 0.911 ± 0.031 | 18.17 ± 0.83 | 18.98 ± 0.90 | 5.36 ± 0.29 | 1.35 ± 0.09 | 6.73 ± 0.38 | 0.264 ± 0.037 |
| ewma_0.3 | 0.853 ± 0.042 | 20.23 ± 0.85 | 20.30 ± 0.99 | 3.82 ± 0.26 | 1.07 ± 0.08 | 4.41 ± 0.31 | 0.188 ± 0.035 |
| ewma_0.5 | 0.899 ± 0.031 | 18.46 ± 0.84 | 19.00 ± 0.95 | 5.02 ± 0.28 | 1.34 ± 0.10 | 6.45 ± 0.35 | 0.247 ± 0.038 |

### Detection and alerts — group: controlled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.924 ± 0.033 | 19.64 ± 1.37 | 19.75 ± 1.36 | 0.27 ± 0.09 | 1.76 ± 0.16 | 0.63 ± 0.12 | 0.208 ± 0.046 |
| no_confirmation | 0.945 ± 0.030 | 17.07 ± 1.48 | 17.22 ± 1.63 | 0.22 ± 0.08 | 2.36 ± 0.22 | 0.63 ± 0.12 | 0.338 ± 0.048 |
| no_handover_reset | 0.924 ± 0.033 | 19.64 ± 1.37 | 19.75 ± 1.36 | 0.27 ± 0.08 | 2.34 ± 0.20 | 0.70 ± 0.13 | 0.208 ± 0.046 |
| no_handover_isolated | 0.923 ± 0.034 | 19.74 ± 1.39 | 19.83 ± 1.37 | 0.27 ± 0.08 | 2.24 ± 0.19 | 0.70 ± 0.13 | 0.202 ± 0.047 |
| per_env_shared_repo | 0.923 ± 0.034 | 19.74 ± 1.39 | 19.83 ± 1.37 | 0.27 ± 0.08 | 2.24 ± 0.19 | 0.70 ± 0.13 | 0.202 ± 0.047 |
| no_trend | 0.924 ± 0.033 | 19.64 ± 1.37 | 19.75 ± 1.36 | 0.27 ± 0.09 | 1.76 ± 0.16 | 0.63 ± 0.12 | 0.208 ± 0.046 |
| single (= no_confirmation_no_lifecycle) | 0.945 ± 0.030 | 17.06 ± 1.48 | 17.22 ± 1.63 | 0.17 ± 0.07 | 17.69 ± 1.49 | 1.76 ± 0.43 | 0.338 ± 0.048 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 6.39 ± 0.63 | 6.38 ± 0.80 | 6.40 ± 0.43 | 37.69 ± 1.41 | 113.97 ± 4.92 | 0.765 ± 0.059 |
| kofn_3_3 | 0.880 ± 0.053 | 19.99 ± 1.18 | 19.93 ± 1.17 | 0.10 ± 0.06 | 1.24 ± 0.13 | 0.19 ± 0.07 | 0.202 ± 0.047 |
| kofn_2_3 | 0.922 ± 0.039 | 18.76 ± 1.39 | 18.80 ± 1.42 | 0.16 ± 0.08 | 1.35 ± 0.14 | 0.28 ± 0.08 | 0.258 ± 0.049 |
| ewma_0.3 | 0.856 ± 0.056 | 20.43 ± 1.28 | 20.13 ± 1.78 | 0.09 ± 0.04 | 1.07 ± 0.13 | 0.13 ± 0.05 | 0.186 ± 0.041 |
| ewma_0.5 | 0.911 ± 0.046 | 18.83 ± 1.33 | 18.70 ± 1.63 | 0.15 ± 0.06 | 1.36 ± 0.16 | 0.25 ± 0.07 | 0.244 ± 0.045 |

### Detection and alerts — group: noncontrolled

| Variant | Detection rate | Delay mean | Delay median | FA / 1000 steps (refractory 20) | Alert events / episode | Alert events outside windows / 1000 steps | Chance detection |
|---|---|---|---|---|---|---|---|
| full | 0.905 ± 0.037 | 17.04 ± 0.90 | 18.00 ± 0.98 | 8.29 ± 0.60 | 1.79 ± 0.14 | 11.76 ± 0.84 | 0.209 ± 0.065 |
| no_confirmation | 0.938 ± 0.030 | 15.84 ± 1.16 | 16.78 ± 1.67 | 13.84 ± 0.53 | 2.37 ± 0.16 | 25.92 ± 1.06 | 0.371 ± 0.066 |
| no_handover_reset | 0.908 ± 0.039 | 17.00 ± 0.90 | 18.00 ± 0.98 | 8.27 ± 0.60 | 2.35 ± 0.20 | 11.77 ± 0.83 | 0.209 ± 0.065 |
| no_handover_isolated | 0.908 ± 0.039 | 17.05 ± 0.91 | 18.05 ± 1.02 | 8.10 ± 0.59 | 2.27 ± 0.18 | 11.33 ± 0.76 | 0.207 ± 0.064 |
| per_env_shared_repo | 0.908 ± 0.039 | 17.05 ± 0.91 | 18.05 ± 1.02 | 8.10 ± 0.59 | 2.27 ± 0.18 | 11.33 ± 0.76 | 0.207 ± 0.064 |
| no_trend | 0.905 ± 0.037 | 17.04 ± 0.90 | 18.00 ± 0.98 | 8.29 ± 0.60 | 1.79 ± 0.14 | 11.76 ± 0.84 | 0.209 ± 0.065 |
| single (= no_confirmation_no_lifecycle) | 0.943 ± 0.030 | 15.11 ± 1.23 | 16.57 ± 1.94 | 13.37 ± 0.48 | 18.67 ± 1.40 | 88.62 ± 5.37 | 0.392 ± 0.068 |
| baseline (NEWS2-like, reference) | 1.000 ± 0.000 | 5.06 ± 0.74 | 4.45 ± 1.42 | 18.88 ± 0.67 | 39.48 ± 1.35 | 309.48 ± 7.87 | 0.822 ± 0.046 |
| kofn_3_3 | 0.873 ± 0.047 | 18.73 ± 1.03 | 19.67 ± 1.46 | 8.48 ± 0.61 | 1.27 ± 0.10 | 10.28 ± 0.73 | 0.207 ± 0.065 |
| kofn_2_3 | 0.900 ± 0.050 | 17.54 ± 1.00 | 18.62 ± 1.34 | 11.00 ± 0.62 | 1.35 ± 0.11 | 13.72 ± 0.77 | 0.268 ± 0.062 |
| ewma_0.3 | 0.850 ± 0.053 | 20.01 ± 1.41 | 20.10 ± 1.76 | 7.87 ± 0.54 | 1.08 ± 0.08 | 9.04 ± 0.64 | 0.188 ± 0.058 |
| ewma_0.5 | 0.887 ± 0.051 | 18.05 ± 1.36 | 18.57 ± 1.68 | 10.28 ± 0.58 | 1.33 ± 0.10 | 13.16 ± 0.72 | 0.248 ± 0.068 |

### Follow-ups (% of alert events) — group: all (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 15253 | 99.65 ± 0.27 | 41.81 ± 2.04 | 6.74 ± 0.92 | 51.11 ± 1.71 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.35 ± 0.27 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.39 ± 0.03 |
| no_confirmation | 28260 | 99.62 ± 0.23 | 57.00 ± 1.91 | 4.25 ± 0.66 | 38.38 ± 1.61 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.38 ± 0.23 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.15 ± 0.03 |
| no_handover_reset | 17051 | 90.03 ± 1.23 | 33.10 ± 1.67 | 6.42 ± 0.94 | 50.51 ± 1.62 | 0.00 ± 0.00 | 9.66 ± 1.22 | 0.31 ± 0.24 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.45 ± 0.03 |
| no_handover_isolated | 16440 | 99.10 ± 0.48 | 40.34 ± 1.84 | 6.74 ± 1.04 | 52.03 ± 1.62 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.30 ± 0.25 | 0.59 ± 0.34 | 9.51 ± 1.28 | 4.36 ± 0.28 |
| per_env_shared_repo | 16440 | 99.10 ± 0.48 | 40.34 ± 1.84 | 6.74 ± 1.04 | 52.03 ± 1.62 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.30 ± 0.25 | 0.59 ± 0.34 | 9.51 ± 1.28 | 4.36 ± 0.28 |
| no_trend | 15253 | 99.65 ± 0.27 | 41.81 ± 2.04 | 6.74 ± 0.92 | 51.11 ± 1.71 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.35 ± 0.27 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.39 ± 0.03 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: controlled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 3267 | 99.97 ± 0.17 | 39.73 ± 4.46 | 1.72 ± 1.14 | 58.51 ± 4.67 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.03 ± 0.17 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.44 ± 0.08 |
| no_confirmation | 3107 | 99.97 ± 0.18 | 40.41 ± 4.44 | 2.60 ± 1.30 | 56.96 ± 4.31 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.03 ± 0.18 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.41 ± 0.08 |
| no_handover_reset | 4372 | 91.60 ± 1.79 | 32.17 ± 2.85 | 1.57 ± 0.94 | 57.86 ± 2.83 | 0.00 ± 0.00 | 8.38 ± 1.80 | 0.02 ± 0.12 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.50 ± 0.05 |
| no_handover_isolated | 4243 | 99.86 ± 0.34 | 38.31 ± 2.87 | 1.93 ± 1.22 | 59.62 ± 2.98 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.02 ± 0.12 | 0.12 ± 0.32 | 8.53 ± 1.82 | 4.19 ± 0.37 |
| per_env_shared_repo | 4243 | 99.86 ± 0.34 | 38.31 ± 2.87 | 1.93 ± 1.22 | 59.62 ± 2.98 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.02 ± 0.12 | 0.12 ± 0.32 | 8.53 ± 1.82 | 4.19 ± 0.37 |
| no_trend | 3267 | 99.97 ± 0.17 | 39.73 ± 4.46 | 1.72 ± 1.14 | 58.51 ± 4.67 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.03 ± 0.17 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.44 ± 0.08 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Follow-ups (% of alert events) — group: noncontrolled (context of the alert step)

| Variant | Alerts (pooled) | With outcome | Improved | Worsened | Stable | Superseded | Lost (change of env.) | Truncated | Suspended at end | Outcomes after suspension (% of outcomes) | Steps alert→outcome |
|---|---|---|---|---|---|---|---|---|---|---|---|
| full | 11986 | 99.56 ± 0.33 | 42.42 ± 2.50 | 8.10 ± 1.11 | 49.04 ± 2.06 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.44 ± 0.33 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.38 ± 0.03 |
| no_confirmation | 25153 | 99.58 ± 0.25 | 59.06 ± 2.12 | 4.45 ± 0.72 | 36.07 ± 1.77 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.42 ± 0.25 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.12 ± 0.04 |
| no_handover_reset | 12679 | 89.50 ± 1.58 | 33.44 ± 2.30 | 8.09 ± 1.16 | 47.97 ± 1.96 | 0.00 ± 0.00 | 10.09 ± 1.60 | 0.41 ± 0.31 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.43 ± 0.03 |
| no_handover_isolated | 12197 | 98.84 ± 0.65 | 41.06 ± 2.29 | 8.40 ± 1.21 | 49.38 ± 1.91 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.40 ± 0.32 | 0.76 ± 0.47 | 9.84 ± 1.70 | 4.42 ± 0.36 |
| per_env_shared_repo | 12197 | 98.84 ± 0.65 | 41.06 ± 2.29 | 8.40 ± 1.21 | 49.38 ± 1.91 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.40 ± 0.32 | 0.76 ± 0.47 | 9.84 ± 1.70 | 4.42 ± 0.36 |
| no_trend | 11986 | 99.56 ± 0.33 | 42.42 ± 2.50 | 8.10 ± 1.11 | 49.04 ± 2.06 | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.44 ± 0.33 | 0.00 ± 0.00 | 0.00 ± 0.00 | 2.38 ± 0.03 |

Variants without the alert life cycle (single, baseline, kofn_*, ewma_*): follow-up n/a (design B).

### Paired differences vs full — group: all

| Variant | Δ detection | Δ delay mean | Δ FA/1000 | Δ alerts/episode | Δ outside/1000 | Δ with-outcome % |
|---|---|---|---|---|---|---|
| no_confirmation | +0.028 [+0.023, +0.033] | -1.89 [-2.12, -1.66] | +2.64 [+2.57, +2.71] | +0.59 [+0.55, +0.63] | +6.80 [+6.67, +6.93] | -0.03 [-0.13, +0.08] |
| no_handover_reset | +0.002 [-0.000, +0.003] | -0.02 [-0.04, -0.00] | -0.01 [-0.02, -0.01] | +0.57 [+0.54, +0.59] | +0.04 [+0.03, +0.05] | -9.62 [-10.08, -9.16] |
| no_handover_isolated | +0.001 [-0.000, +0.003] | +0.05 [+0.00, +0.09] | -0.09 [-0.11, -0.08] | +0.48 [+0.46, +0.50] | -0.17 [-0.20, -0.14] | -0.55 [-0.67, -0.42] |
| per_env_shared_repo | +0.001 [-0.000, +0.003] | +0.05 [+0.00, +0.09] | -0.09 [-0.11, -0.08] | +0.48 [+0.46, +0.50] | -0.17 [-0.20, -0.14] | -0.55 [-0.67, -0.42] |
| no_trend | +0.000 [+0.000, +0.000] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] |
| single (= no_confirmation_no_lifecycle) | +0.030 [+0.025, +0.035] | -2.26 [-2.52, -2.00] | +2.38 [+2.31, +2.46] | +16.39 [+16.10, +16.69] | +37.49 [+36.67, +38.32] | n/a |
| baseline (NEWS2-like, reference) | +0.086 [+0.078, +0.094] | -12.63 [-12.87, -12.39] | +8.27 [+8.13, +8.41] | +36.83 [+36.58, +37.09] | +201.88 [+199.82, +203.94] | n/a |
| kofn_3_3 | -0.037 [-0.045, -0.030] | +1.02 [+0.86, +1.18] | +0.00 [-0.01, +0.02] | -0.52 [-0.55, -0.50] | -0.94 [-0.99, -0.90] | n/a |
| kofn_2_3 | -0.003 [-0.010, +0.004] | -0.18 [-0.38, +0.02] | +1.24 [+1.18, +1.30] | -0.42 [-0.45, -0.39] | +0.76 [+0.66, +0.86] | n/a |
| ewma_0.3 | -0.061 [-0.072, -0.051] | +1.88 [+1.66, +2.10] | -0.30 [-0.34, -0.26] | -0.70 [-0.73, -0.67] | -1.57 [-1.65, -1.49] | n/a |
| ewma_0.5 | -0.015 [-0.023, -0.008] | +0.12 [-0.11, +0.34] | +0.89 [+0.84, +0.94] | -0.43 [-0.47, -0.40] | +0.47 [+0.38, +0.56] | n/a |

no_trend (C8): alert events whose final severity differs from full: 0; patients with a different number of events: 0.

### per_env_shared_repo vs no_handover_isolated (design section H)

| Check | Expected | Obtained |
|---|---|---|
| H9a: patients whose per-step flags differ | 0 of 6000 | 0 |
| H9a: patients whose alert events (step, biomarker, tier) differ | 0 | 0 |
| H9b: patients whose follow-up categories differ | 0 | 0 |
| H9c: paired alert events whose final severity differs | 0 | 0 |
| H9d / C9: paired alert events whose risk score differs | > 0 and < 15 % | 1556 of 16440 (9.46 %) |
| H9e / C10: steps where the shared history differs from full's | 0 | 0 |
| C10 (control): steps where full's history differs from the last readings | 0 | 0 |

Trend state of the alert events (% of each variant's alert events):

| Variant | available | insufficient_history | indeterminate | alert events |
|---|---|---|---|---|
| full | 97.22 | 0.10 | 2.68 | 15253 |
| no_handover_isolated | 95.24 | 2.46 | 2.30 | 16440 |
| per_env_shared_repo | 97.43 | 0.09 | 2.48 | 16440 |

## Notes

- `single` is the `no_confirmation_no_lifecycle` variant of the design.
- `no_handover_isolated` approximates one agent per environment with our own rules; it is not an implementation of ABDT.
- `per_env_shared_repo` (design section H, added 2026-12-03) is `no_handover_isolated` with one history shared by both monitors; it is not an implementation of ABDT either.
- Episode metrics are attributed to the context at onset; false alarms, alert events outside windows and follow-ups to the context of the alert step.

