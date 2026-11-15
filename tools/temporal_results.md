# Temporal experiment — results

Design: 30 seeds × 200 patients × 300 steps; 50 % patients with one 40-step deterioration (ramp 20 + plateau 20; HR→130 or SpO2→87). Values are mean ± SD across seeds.

Rules transcribed from the code of the review of 2026-11-07..11 (phases F–K), transcription updated on 2026-11-12. The results of 2026-11-03 used the code before that review.

## Context: all

| Variant | Episodes/seed | Detected/seed | Detection rate | Delay mean (steps) | Delay median (steps) | FA / 1000 steps |
|---|---|---|---|---|---|---|
| baseline | 101.7 ± 7.1 | 101.7 ± 7.1 | 1.000 ± 0.000 | 2.76 ± 0.29 | 2.33 ± 0.48 | 7.09 ± 0.21 |
| single | 101.7 ± 7.1 | 101.7 ± 7.1 | 1.000 ± 0.000 | 10.48 ± 0.59 | 9.88 ± 0.87 | 19.40 ± 0.25 |
| confirm | 101.7 ± 7.1 | 101.1 ± 7.1 | 0.993 ± 0.009 | 18.34 ± 0.65 | 19.32 ± 0.83 | 1.41 ± 0.15 |

## Context: controlled

| Variant | Episodes/seed | Detected/seed | Detection rate | Delay mean (steps) | Delay median (steps) | FA / 1000 steps |
|---|---|---|---|---|---|---|
| baseline | 50.1 ± 5.6 | 50.1 ± 5.6 | 1.000 ± 0.000 | 3.57 ± 0.37 | 3.47 ± 0.67 | 8.17 ± 0.25 |
| single | 50.1 ± 5.6 | 50.1 ± 5.6 | 1.000 ± 0.000 | 12.60 ± 0.82 | 12.10 ± 1.35 | 0.78 ± 0.16 |
| confirm | 50.1 ± 5.6 | 49.7 ± 5.3 | 0.993 ± 0.013 | 19.90 ± 1.27 | 20.22 ± 1.76 | 1.52 ± 0.18 |

## Context: noncontrolled

| Variant | Episodes/seed | Detected/seed | Detection rate | Delay mean (steps) | Delay median (steps) | FA / 1000 steps |
|---|---|---|---|---|---|---|
| baseline | 51.7 ± 6.2 | 51.7 ± 6.2 | 1.000 ± 0.000 | 1.96 ± 0.29 | 1.35 ± 0.48 | 5.93 ± 0.37 |
| single | 51.7 ± 6.2 | 51.7 ± 6.2 | 1.000 ± 0.000 | 8.43 ± 1.05 | 6.30 ± 1.55 | 39.55 ± 0.50 |
| confirm | 51.7 ± 6.2 | 51.4 ± 6.3 | 0.995 ± 0.012 | 16.81 ± 0.84 | 18.17 ± 1.68 | 1.30 ± 0.24 |

## confirm_severity: severity assigned to the confirm alerts

Final severity = max(threshold severity, risk level) as in the coordinator, without the CBR adjustment. 'Critical' = share of the alerts of the group triaged critical (mean ± SD across seeds). 'Raised by risk' = share whose threshold severity is urgent but whose risk score (>= 0.80) makes them critical. 'Without trend' = the same with the trend weight moved to the deviation term.

| Group | Alerts/seed | Critical | Raised by risk | Critical without trend |
|---|---|---|---|---|
| first alert in the detection window | 101.1 ± 7.1 | 0.140 ± 0.034 | 0.000 ± 0.000 | 0.140 ± 0.034 |
| all alerts in detection windows | 416.5 ± 35.8 | 0.277 ± 0.031 | 0.000 ± 0.000 | 0.277 ± 0.031 |
| alerts outside any window (false alarms) | 80.4 ± 8.5 | 0.278 ± 0.048 | 0.000 ± 0.000 | 0.278 ± 0.048 |

Confirm alerts: 14908 in total; trend 'indeterminate' (no trend rule covers the pattern; the alert is sent, its trend weight goes to deviation) in 546 (3.66 %).

By construction 'raised by risk' is 0 and the trend cannot change the severity of HR/SpO2 alerts: every such alert is at least urgent by threshold, and the highest risk score an urgent-by-threshold alert can reach is 0.74375 (HR outdoors, ambient bad, trend 1.00), below the 0.80 needed for critical (unit test test_risk_cannot_raise_urgent_hr_spo2). With the current weights the risk score changes the final severity only for glucose (not simulated here) and, in the reduced laboratory pipeline, the alert decision (RiskScore > 0.50).

## Assumptions

1. Normal (non-deteriorating) true values are drawn i.i.d. at every step from the generate_episodes.py truncated normals: HR~N(80,12) in [55,100], SpO2~N(97,1.5) in [94,100]; sensor noise sigma=2.0 (controlled) / 5.0 (noncontrolled), clamped to [30,220] / [70,100] and rounded to 2 decimals.
2. Deterioration ramp: the user design does not fix the ramp length. It is set a priori to 20 steps of linear ramp + 20 steps of plateau. During the ramp true = (1-a)*normal_draw + a*target with a = k/20 (k = 0..19); plateau a = 1. The non-affected biomarker keeps normal draws.
3. Episode occupies steps [onset, onset+39]; detection window is [onset, onset+49] (end + 10). Delay = first alert step in window - onset.
4. Context starts 'controlled' per patient and switches after U(15,25) steps, exactly as the generate_episodes.py state machine.
5. Readings in controlled context go to controlled_env_agent (Environment=controlled); in noncontrolled context to non_controlled_env_agent (Environment=noncontrolled). On a change of context the hand-over moves the history and the open alerts (with tier and direction) to the incoming agent and the incoming agent resets its confirmation counters; the hand-over is assumed to complete before the next reading (as in every scenario run without injected faults).
6. Alert life cycle as in common_monitoring.asl: at most one open alert per biomarker; a reading of the same or a lower tier in the same direction does not alert again (outdoors it does not advance the counter either); a higher tier, or a confirmed opposite direction, raises a new alert; the alert closes when the value returns to the normal range. The coordinator is assumed to answer every alert (no delivery failure, no retries); open alerts close on the value, not on the coordinator's reply.
7. env_status is fixed to 'good' for both agents: the ambient sensors of each environment are assumed to report good values before the biomarker readings of each step (in the JaCaMo cross-check the driver pushes them). An 'unknown' ambient would be scored as 'bad'.
8. trend_score uses the explicit priority of common_monitoring.asl (1.00 > 0.75 > 0.25 > 0.50 > 0.00); a pattern no clause covers is 'indeterminate' and, like a history shorter than 5 readings, gives its weight to the deviation term. The risk score never blocks an alert.
9. confirm_severity: for every confirm alert, threshold severity = critical if beyond the coordinator's critical thresholds (SpO2 < 85, HR < 35 or > 150), otherwise urgent; final severity = critical if the threshold severity is critical or RiskScore >= 0.80, otherwise urgent (warning cannot occur for HR/SpO2 alerts, so intensive monitoring is never requested). The CBR adjustment (it can raise urgent to critical) is not modelled; it depends on follow-up outcomes stored by the coordinator and is measured only in the JaCaMo cross-check. 'no_trend' repeats the computation with the trend weight moved to the deviation term, to isolate what the trend changes.
10. Episode-level metrics are attributed to the context active at onset; false alarms to the context active at the alert step; FA denominators are the steps outside detection windows in that context.
11. A new alert event is an alerting step with no alert in the previous 20 steps; it is a false alarm if it lies outside any detection window.

## Static check

single rule on experiment_log.csv: TP/FP/FN = 237/165/391; matches dta_alert column on all rows: True
