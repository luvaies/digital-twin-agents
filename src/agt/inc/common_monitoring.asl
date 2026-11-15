// ============================================================================
// COMMON MONITORING LOGIC
// ============================================================================
//
// Shared predicates and plans for both controlled_env_agent and
// non_controlled_env_agent. Eliminates 80% code duplication.
//
// DESIGN INVARIANTS:
//   1. History ordering: history(Type, List) where List = [most_recent, previous, older, ...]
//      Used in trend_score(Type, [reading(V1,_,_,_), reading(V2,_,_,_)|_], Score):
//        V1 = most recent reading, V2 = previous reading.
//        V1 < V2 implies a decreasing trend; V1 > V2 implies an increasing trend.
//
//   2. Timestamps: milliseconds since epoch, obtained via .time(Now).
//
//   3. Risk integration: calculate_risk/8 is called from !escalate; results are
//      forwarded to emergency_coordinator for the hybrid triage decision. A risk
//      score that cannot be computed NEVER blocks the alert: the alert is sent
//      with RiskScore = unavailable and the coordinator decides by thresholds.
//
//   4. Each including agent defines: own_environment/1, peer_agent/1, log_tag/1,
//      patient_id/1, thr/3, environment_weight/2, env_weight/2, history/2,
//      mean/2, count/2, last_value/6, env_status/1, ambient_sensor/1,
//      ambient_bad/2, pending_confirmations/2 and the plans !check_alert/1,
//      !reset_confirmation_counters, !on_sensor_lost/1.
//
//   5. Sensors: the wearable travels with the patient (both environments);
//      ambient sensors are installed in one environment and reach the patient
//      only there (reception range, see RangedSensorArtifact).
//
// INCLUDES:
//   - Risk assessment function (calculate_risk_score/6)
//   - Deviation scoring (deviation_score/3)
//   - Trend analysis (trend_score/3)
//   - Risk action mapping (risk_action/2)
//   - Utility functions (limit5/2, update_statistics/3, update_history/3)
//   - Sensor fallback logic
//
// ============================================================================

// =========================
// Common Monitoring Logic
// Shared between controlled and non-controlled environment agents
// =========================

// --- Helper rule: limit a list to the first N elements (most recent N kept).
// N is read from risk_trend_min_history/1 — change that belief to change history depth.
limitN(_, 0, []).
limitN(L, N, L) :- .length(L, Len) & Len <= N.
limitN([H|T], N, [H|Out]) :- .length([H|T], Len) & Len > N & N1 = N - 1 & limitN(T, N1, Out).

// --- Common reading processing logic
+!update_statistics(Type, Value)
<-  ?mean(Type, M);
    ?count(Type, N);
    N1 = N + 1;
    M1 = M + ((Value - M) / N1);
    -count(Type, N);
    -mean(Type, M);
    +count(Type, N1);
    +mean(Type, M1).

+!update_history(Type, Value, Precision, Timestamp, Source)
<-  ?history(Type, H0);
    -history(Type, H0);
    H1 = [reading(Value, Precision, Timestamp, Source) | H0];
    ?risk_trend_min_history(MaxLen);
    ?limitN(H1, MaxLen, H5);
    +history(Type, H5).

// =========================
// AMBIENT STATUS (own environment only)
// =========================
// Each agent lists the ambient sensors of ITS environment with ambient_sensor/1
// and defines ambient_bad(Type, Value) with its thresholds (origins in
// THRESHOLDS.md; not clinically validated). The sensor artifacts deliver a
// reading only while the patient is in the environment where the sensor is
// installed (reception range), so an agent never sees the ambient sensors of
// the other environment; an agent also ignores readings of sensors that are
// not in its own list.
//
// env_status(good | bad | unknown):
//   unknown  some sensor of the list has no current reading: none received since
//            the patient entered the environment, sensor lost, or out of range.
//            It is never replaced by good;
//   bad      every sensor current and at least one beyond its threshold;
//   good     every sensor current and none beyond its threshold.
// last_ambient(Type, Value, Ts) keeps the reading timestamp.
// The plans that change the ambient beliefs are atomic: the readings of one
// step arrive together, and a recomputation interleaved with another
// reading's update would see that sensor as missing (spurious unknown).

@ambient_reading[atomic]
+!process_ambient_reading(Type, V, Ts) : ambient_sensor(Type)
<-  -last_ambient(Type, _, _);
    +last_ambient(Type, V, Ts);
    -ambient_lost(Type);
    !recompute_env_status.
+!process_ambient_reading(_, _, _) <- true.   // not an ambient sensor of this environment

-!process_ambient_reading(Type, _, _) : log_tag(Tag)
<-  .print("[", Tag, "] Failed to process ambient reading for ", Type, ". Ignoring.").

ambient_current(T) :- last_ambient(T, _, _) & not ambient_lost(T).
ambient_all_current :- .findall(T, ambient_sensor(T) & not ambient_current(T), []).
ambient_any_bad :- ambient_sensor(T) & last_ambient(T, V, _) & ambient_bad(T, V).

+!recompute_env_status : ambient_all_current & ambient_any_bad <- !set_env_status(bad).
+!recompute_env_status : ambient_all_current <- !set_env_status(good).
+!recompute_env_status <- !set_env_status(unknown).

+!set_env_status(S) : env_status(S) <- true.
+!set_env_status(S) : log_tag(Tag)
<-  -env_status(_);
    +env_status(S);
    .findall(T = V, ambient_sensor(T) & last_ambient(T, V, _) & not ambient_lost(T), Current);
    .findall(T, ambient_sensor(T) & not ambient_current(T), Missing);
    .print("[", Tag, "] Environment -> status=", S, " current=", Current, " missing=", Missing).

// Availability of the ambient sensors (artifacts: env_sensor_status for the
// home PM2.5/humidity, home_sensor_status for the smart-home sensors,
// noncontrolled_sensor_status for the smart-city sensors).
+env_sensor_status(T, S) <- !ambient_status_changed(T, S).
+home_sensor_status(T, S) <- !ambient_status_changed(T, S).
+noncontrolled_sensor_status(T, S) <- !ambient_status_changed(T, S).
-env_sensor_status(_, _) <- true.
-home_sensor_status(_, _) <- true.
-noncontrolled_sensor_status(_, _) <- true.
+env_sensor_timeout(_) <- true.             // the status change carries the same information
+home_sensor_timeout(_) <- true.
+noncontrolled_sensor_timeout(_) <- true.

@ambient_lost[atomic]
+!ambient_status_changed(T, lost) : ambient_sensor(T) & log_tag(Tag)
<-  -ambient_lost(T);
    +ambient_lost(T);
    .print("[", Tag, "] Ambient sensor ", T, " lost (no reading within its timeout): ambient status unknown until it reports again.");
    !recompute_env_status.
// Out of reception range: the stored value is no longer evidence of the
// current ambient; a new reading is needed when the sensor is back in range.
@ambient_out_of_range[atomic]
+!ambient_status_changed(T, out_of_range) : ambient_sensor(T)
<-  -last_ambient(T, _, _);
    -ambient_lost(T);
    !recompute_env_status.
+!ambient_status_changed(_, _) <- true.

// --- Combined confidence factor
conf_factor(Environment, AmbientStatus, P, Conf) :-
    environment_weight(Environment, Wc) &
    env_weight(AmbientStatus, We) &
    Conf = P * Wc * We.

// =========================
// RISK WEIGHT CONFIGURATION
// =========================
// Configurable weights for risk score calculation
// Format: risk_weight(BiomarkerType, Component, Weight)
//
// Components: deviation, trend, context
// Weights must sum to 1.0 for each biomarker type
//
// RATIONALE FOR DIFFERENT WEIGHTS:
// - SPO2: Context (pollution) has MAJOR impact on respiratory function
//         → Higher context weight to detect dangerous pollution scenarios
// - HR: Context (pollution) has MODERATE impact on cardiovascular stress
//       → Intermediate context weight
// - GLUCOSE: Context has MINOR impact (indirect effects)
//            → Standard weight distribution

// SPO2: Pollution is a critical aggravating factor for respiratory issues
// If patient has low SpO2 AND is in polluted environment → CRITICAL
risk_weight(spo2, deviation, 0.45).  // Current severity
risk_weight(spo2, trend, 0.25).      // Trend direction
risk_weight(spo2, environment, 0.30).    // Elevated weight: airborne pollution directly impairs respiratory function

// Heart Rate: Pollution moderately impacts cardiovascular system
risk_weight(hr, deviation, 0.50).    // Current severity
risk_weight(hr, trend, 0.25).        // Trend direction
risk_weight(hr, environment, 0.25).      // Moderate pollution impact

// Glucose: Pollution has minimal direct impact
risk_weight(glucose, deviation, 0.50).  // Current severity (most important)
risk_weight(glucose, trend, 0.30).      // Trend direction
risk_weight(glucose, environment, 0.20).    // Standard environment weight

// Default weights (fallback for any unspecified biomarker)
risk_weight(default, deviation, 0.50).
risk_weight(default, trend, 0.30).
risk_weight(default, environment, 0.20).




// =========================
// RISK ASSESSMENT FUNCTION
// =========================
// 
// Calculates a comprehensive risk score (0.0-1.0) combining:
// - Current value severity (how far from normal thresholds)
// - Trend direction (improving, stable, worsening)
// - Contextual reliability (sensor quality, environment)
//
// RISK SCORE INTERPRETATION:
// - 0.0-0.3: LOW risk (normal or minor deviation)
// - 0.3-0.6: MODERATE risk (concerning but manageable)
// - 0.6-0.8: HIGH risk (urgent medical attention)
// - 0.8-1.0: CRITICAL risk (life-threatening, immediate action)
// USAGE EXAMPLE:
//   ?last_value(glucose, V, P, Ts, Src, Environment);
//   ?history(glucose, Hist);
//   ?env_status(Env);
//   calculate_risk_score(glucose, V, Hist, Environment, Env, RiskScore);
//   if (RiskScore > 0.8) {
//       // CRITICAL - immediate escalation
//   }
// =========================

// --- Main Risk Score Calculation ---
// Combines deviation, trend, and environment into unified risk score
//
// Parameters:
//   Type: Biomarker type (glucose, spo2, hr)
//   Value: Current reading value
//   History: List of recent readings [reading(V,P,Ts,Src), ...]
//   Environment: Patient environment mode (controlled/noncontrolled)
//   Env: Environment status (good/bad)
//   RiskScore: Output - calculated risk score (0.0-1.0)
//
// Formula: RiskScore = WDev×DevScore + WTrend×TrendScore + WEnv×EnvironmentPenalty
//
// Weights are configurable via risk_weight/3 beliefs (see above)
// Different biomarkers use different weight distributions
//
// COMPONENTS AND MISSING DATA
//   deviation  always required (deviation_score/3 is total for every value).
//   trend      available            — at least risk_trend_min_history readings
//                                       and trend_score/3 classifies the pattern;
//              insufficient_history — fewer readings than required;
//              indeterminate        — enough readings, but the pattern is not
//                                       covered by any trend_score/3 clause (e.g.
//                                       SpO2 97, 97, 90, 91, 88: a drop of 3 after
//                                       a rise). Treated like insufficient history.
//   environment available            — env_status is good or bad;
//              unknown              — env_status is unknown (no current ambient
//                                       readings). Never treated as good: the
//                                       penalty of the WORST known ambient state
//                                       (bad) is used, with the normal weight
//                                       (owner decision 2026-11-08, option B).
//   A missing trend has its weight added to the deviation weight. The
//   environment is handled differently because moving its weight to the
//   deviation of an alerting value (0.75-1.00) made "unknown" weigh more than
//   "bad" (penalty 0.02-0.47) and could alone push a score past 0.80 (112).
//   The score is a heuristic in [0, 1]; it is not a probability and not a
//   validated utility.

// Minimum number of readings required to compute trend_score in calculate_risk
risk_trend_min_history(5).

risk_weights(Type, WD, WT, WE) :-
    risk_weight(Type, deviation, WD) & risk_weight(Type, trend, WT) &
    risk_weight(Type, environment, WE).
risk_weights(Type, WD, WT, WE) :-
    not risk_weight(Type, deviation, _) &
    risk_weight(default, deviation, WD) & risk_weight(default, trend, WT) &
    risk_weight(default, environment, WE).

trend_component(Type, History, available, T) :-
    risk_trend_min_history(Min) & .length(History, L) & L >= Min &
    trend_score(Type, History, T).
trend_component(_, History, insufficient_history, 0) :-
    risk_trend_min_history(Min) & .length(History, L) & L < Min.
trend_component(Type, History, indeterminate, 0) :-
    risk_trend_min_history(Min) & .length(History, L) & L >= Min &
    not trend_score(Type, History, _).

env_component(Environment, Env, available, Penalty) :-
    conf_factor(Environment, Env, 1.0, C) & Penalty = 1.0 - C.
env_component(Environment, Env, unknown, Penalty) :-
    not conf_factor(Environment, Env, 1.0, _) &
    conf_factor(Environment, bad, 1.0, C) & Penalty = 1.0 - C.

// Weight used for a component: a missing trend gives its weight to deviation;
// the environment always keeps its weight (unknown uses the bad penalty).
used_weight(available, W, W).
used_weight(State, _, 0) :- State \== available.
env_used_weight(_, W, W).

// calculate_risk(+Type, +Value, +History, +Environment, +Env, -R, -TrendState, -EnvState)
calculate_risk(Type, Value, History, Environment, Env, RiskScore, TrendState, EnvState) :-
    risk_weights(Type, WD, WT, WE) &
    deviation_score(Type, Value, D) &
    trend_component(Type, History, TrendState, T) &
    env_component(Environment, Env, EnvState, P) &
    used_weight(TrendState, WT, WTu) &
    env_used_weight(EnvState, WE, WEu) &
    Total = WD + WT + WE &
    RiskScore = ((WD + (WT - WTu) + (WE - WEu)) * D + WTu * T + WEu * P) / Total.

// Backward-compatible form
calculate_risk_score(Type, Value, History, Environment, Env, RiskScore) :-
    calculate_risk(Type, Value, History, Environment, Env, RiskScore, _, _).

// =========================
// DEVIATION SCORE CALCULATION
// =========================
// Measures how far the current value deviates from normal thresholds
//
// SCORING SCALE:
//   1.00 - Beyond critical threshold (life-threatening)
//   0.75 - Beyond urgent/low threshold (needs attention)
//   0.50 - Borderline (approaching threshold)
//   0.25 - Slightly elevated/low (monitor)
//   0.00 - Normal range
//
// GLUCOSE DEVIATION SCORING (mg/dL)
// Critical zones: < 40 or > 400 → score = 1.00
deviation_score(glucose, Value, 1.00) :-
    thr(glucose, critical_low, CL) & Value < CL.
deviation_score(glucose, Value, 1.00) :-
    thr(glucose, critical_high, CH) & Value > CH.

// Urgent zones: 40-54 → score = 0.75
deviation_score(glucose, Value, 0.75) :-
    thr(glucose, critical_low, CL) &
    thr(glucose, low, L) &
    Value >= CL & Value < L.
// Urgent zone high: 251-400 → score = 0.75
// IMPORTANT: upper bound starts at H+70+1 to avoid shadowing the 0.50 borderline clause.
deviation_score(glucose, Value, 0.75) :-
    thr(glucose, critical_high, CH) &
    thr(glucose, high, H) &
    Value > (H + 70) & Value <= CH.  // e.g., 251-400 for H=180

// Borderline zones: 54-70 or H+1 to H+70 → score = 0.50
// This clause is now reachable: 0.75 no longer shadows it.
deviation_score(glucose, Value, 0.50) :-
    thr(glucose, low, L) &
    Value >= L & Value < (L + 16).  // 54 to ~70
deviation_score(glucose, Value, 0.50) :-
    thr(glucose, high, H) &
    Value > H & Value <= (H + 70).  // e.g., 181-250 for H=180

// Slightly elevated: 70-80 or 161-180 → score = 0.25
// High boundary uses strict > so 160 stays in normal range (no gap)
deviation_score(glucose, Value, 0.25) :-
    thr(glucose, low, L) &
    Value >= (L + 16) & Value < (L + 26).  // ~70 to ~80
deviation_score(glucose, Value, 0.25) :-
    thr(glucose, high, H) &
    Value > (H - 20) & Value <= H.  // 161 to 180

// Normal range: 80-160 → score = 0.00
// Uses <= so the boundary value 160 is normal, not caught by the fallback
deviation_score(glucose, Value, 0.00) :-
    thr(glucose, low, L) &
    thr(glucose, high, H) &
    Value >= (L + 26) & Value <= (H - 20).

// SPO2 DEVIATION SCORING (%)
// Critical: < 85% → score = 1.00
deviation_score(spo2, Value, 1.00) :-
    thr(spo2, critical, Crit) & Value < Crit.

// Urgent: 85-90% → score = 0.75
deviation_score(spo2, Value, 0.75) :-
    thr(spo2, critical, Crit) &
    thr(spo2, low, L) &
    Value >= Crit & Value < L.

// Borderline: 90-94% → score = 0.50
deviation_score(spo2, Value, 0.50) :-
    thr(spo2, low, L) &
    Value >= L & Value < 94.

// Slightly low: 94-96% → score = 0.25
deviation_score(spo2, Value, 0.25) :-
    Value >= 94 & Value < 96.

// Normal: >= 96% → score = 0.00
deviation_score(spo2, Value, 0.00) :-
    Value >= 96.

// HEART RATE DEVIATION SCORING (bpm)
// Critical low: < 35 → score = 1.00
deviation_score(hr, Value, 1.00) :-
    thr(hr, critical_low, CL) & Value < CL.

// Critical high: > 150 → score = 1.00
deviation_score(hr, Value, 1.00) :-
    thr(hr, critical_high, CH) & Value > CH.

// Urgent low: 35-40 → score = 0.75
deviation_score(hr, Value, 0.75) :-
    thr(hr, critical_low, CL) &
    thr(hr, low, L) &
    Value >= CL & Value < L.

// Urgent high: 130-150 → score = 0.75
deviation_score(hr, Value, 0.75) :-
    thr(hr, critical_high, CH) &
    thr(hr, high, H) &
    Value > H & Value <= CH.

// Borderline low: 40-59 → score = 0.50  (thr low = 40)
deviation_score(hr, Value, 0.50) :-
    thr(hr, low, L) &
    Value >= L & Value < 50.

// Borderline high: 111-130 → score = 0.50  (thr high = 130)
// NOTE: urgent_high (131-150 → 0.75) appears earlier and wins for that range;
//       this clause only fires for 111-130.
deviation_score(hr, Value, 0.50) :-
    thr(hr, high, H) &
    Value > 110 & Value <= H.

// Slightly low: 50-59 → score = 0.25
deviation_score(hr, Value, 0.25) :-
    Value >= 50 & Value < 60.

// Slightly high: 101-110 → score = 0.25
// Uses fixed clinical boundary 100 bpm (upper limit of normal resting HR)
deviation_score(hr, Value, 0.25) :-
    Value > 100 & Value <= 110.

// Normal: 60-100 → score = 0.00
deviation_score(hr, Value, 0.00) :-
    Value >= 60 & Value <= 100.

// NOTE: catch-all removed — was firing due to Jason LIFO rule evaluation order.
// Specific clauses are now sufficient for all known biomarker types.

// =========================
// TREND SCORE CALCULATION
// =========================
// Analyzes recent history to detect worsening, stable, or improving trends
//
// SCORING:
//   1.00 - Rapidly worsening (steep decline/increase)
//   0.75 - Gradually worsening
//   0.50 - Stable but abnormal
//   0.25 - Improving
//   0.00 - Stable and normal
//
// METHODOLOGY:
//   - Compares last 2-3 readings
//   - Calculates rate of change
//   - Considers direction relative to normal range
//
// Several detectors can match the same history. Choose the highest explicit
// priority, not the first solution returned by the belief base.
trend_priority(1.00, 5).
trend_priority(0.75, 4).
trend_priority(0.25, 3).
trend_priority(0.50, 2).
trend_priority(0.00, 1).

trend_score(Type, History, Score) :-
    trend_candidate(Type, History, Score) & trend_priority(Score, Priority) &
    not (trend_candidate(Type, History, Other) & trend_priority(Other, OtherPriority) &
         OtherPriority > Priority).

// GLUCOSE TREND ANALYSIS
// Rapidly dropping (> 20 mg/dL per reading): score = 1.00
trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 1.00) :-
    V1 < V2 &  // Decreasing
    Delta = V2 - V1 &
    Delta > 20 &  // Rapid drop
    thr(glucose, low, GL) & V1 < (GL + 36).  // Already low (e.g. <90 for GL=54)

// Rapidly rising (> 40 mg/dL per reading): score = 1.00
trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 1.00) :-
    V1 > V2 &  // Increasing
    Delta = V1 - V2 &
    Delta > 40 &  // Rapid rise
    thr(glucose, high, GH) & V1 > (GH - 20).  // Already high (e.g. >160 for GH=180)

// Gradually worsening: score = 0.75
trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_), reading(V3,_,_,_)|_], 0.75) :-
    thr(glucose, low, GL) & thr(glucose, high, GH) &
    ((V1 < V2 & V2 < V3 & V1 < (GL + 36)) |   // Consistent drop while low
     (V1 > V2 & V2 > V3 & V1 > (GH - 20))).   // Consistent rise while high

// Improving: score = 0.25
trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.25) :-
    thr(glucose, low, GL) & thr(glucose, high, GH) &
    ((V1 > V2 & V1 < (GL + 36)) |   // Rising from low
     (V1 < V2 & V1 > (GH - 20))).   // Dropping from high

// Stable: score = 0.50 if abnormal, 0.00 if normal
trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_)|_], Score) :-
    thr(glucose, low, GL) & thr(glucose, high, GH) &
    Delta = math.abs(V1 - V2) &
    Delta < 10 &  // Stable (< 10 mg/dL change)
    (V1 < (GL + 26) | V1 > (GH - 20)) &  // But abnormal (e.g. <80 or >160 for GL=54,GH=180)
    Score = 0.50.

trend_candidate(glucose, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.00) :-
    thr(glucose, low, GL) & thr(glucose, high, GH) &
    Delta = math.abs(V1 - V2) &
    Delta < 10 &  // Stable
    V1 >= (GL + 26) & V1 <= (GH - 20).  // And normal (e.g. 80-160 for GL=54,GH=180)

// SPO2 TREND ANALYSIS
// Rapidly dropping (> 3% per reading): score = 1.00
trend_candidate(spo2, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 1.00) :-
    V1 < V2 &
    Delta = V2 - V1 &
    Delta > 3 &
    V1 < 94.

// Gradually worsening: score = 0.75
trend_candidate(spo2, [reading(V1,_,_,_), reading(V2,_,_,_), reading(V3,_,_,_)|_], 0.75) :-
    V1 < V2 & V2 < V3 & V1 < 94.

// Improving: score = 0.25
trend_candidate(spo2, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.25) :-
    V1 > V2 & V1 < 94.

// Stable abnormal: score = 0.50
trend_candidate(spo2, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.50) :-
    Delta = math.abs(V1 - V2) &
    Delta < 2 &
    V1 < 94.

// Stable normal: score = 0.00
trend_candidate(spo2, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.00) :-
    Delta = math.abs(V1 - V2) &
    Delta < 2 &
    V1 >= 94.

// HEART RATE TREND ANALYSIS
// Rapidly increasing (> 20 bpm per reading): score = 1.00
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 1.00) :-
    V1 > V2 &
    Delta = V1 - V2 &
    Delta > 20 &
    V1 > 100.

// Rapidly decreasing (> 15 bpm per reading): score = 1.00
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 1.00) :-
    V1 < V2 &
    Delta = V2 - V1 &
    Delta > 15 &
    V1 < 60.

// Gradually worsening: score = 0.75
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_), reading(V3,_,_,_)|_], 0.75) :-
    ((V1 > V2 & V2 > V3 & V1 > 100) |  // Rising while high
     (V1 < V2 & V2 < V3 & V1 < 60)).   // Dropping while low

// Improving: score = 0.25
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.25) :-
    ((V1 < V2 & V1 > 100) |  // Decreasing from high
     (V1 > V2 & V1 < 60)).   // Increasing from low

// Stable abnormal: score = 0.50
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.50) :-
    Delta = math.abs(V1 - V2) &
    Delta < 10 &
    (V1 < 60 | V1 > 100).

// Stable normal: score = 0.00
trend_candidate(hr, [reading(V1,_,_,_), reading(V2,_,_,_)|_], 0.00) :-
    Delta = math.abs(V1 - V2) &
    Delta < 10 &
    V1 >= 60 & V1 <= 100.

// NOTE: the candidate clauses do not cover every pattern (for example an SpO2 drop of
// 2-3 points after a rise, or an HR rise of 10-20 bpm above 100 after a fall).
// Uncovered patterns are reported as trend "indeterminate" by trend_component/4
// and handled like insufficient history; they never make the risk fail.
// Fallback for insufficient history: use moderate score
trend_candidate(_, [_], 0.50).  // Only 1 reading
trend_candidate(_, [], 0.50).   // No history

// =========================
// RISK-BASED DECISION HELPER
// =========================
// Suggests action based on risk score
//
// Usage:
//   ?calculate_risk_score(glucose, 45, Hist, controlled, good, RS);
//   risk_action(RS, Action);
//   // Action will be: critical, urgent, warning, or monitor
//
// THRESHOLDS (discrete levels over a heuristic score; not a probability or utility):
//   >= 0.80 → critical  (life-threatening, immediate 112)
//   >= 0.60 → urgent    (medical attention needed)
//   >= 0.30 → warning   (caregiver notification)
//   <  0.30 → monitor   (observe, no action)
//
// Rule ordering: first matching clause wins (Prolog/Jason resolution strategy).
risk_action(Score, critical) :- Score >= 0.80.
risk_action(Score, urgent)   :- Score >= 0.60.
risk_action(Score, warning)  :- Score >= 0.30.
risk_action(_, monitor).

// Worked examples (checked against the end-to-end traces):
//   controlled agent, SpO2 97,97,97,97,88 (drop of 9 > 3: trend 1.00), ambient good:
//     environment penalty = 1 - 0.98 x 1.00 = 0.02
//     R = 0.45 x 0.75 + 0.25 x 1.00 + 0.30 x 0.02 = 0.5935 (warning)        [S2]
//   non-controlled agent, SpO2 97,97,88,88,88 (stable abnormal: trend 0.50), good:
//     penalty = 1 - 0.70 x 0.95 = 0.335
//     R = 0.45 x 0.75 + 0.25 x 0.50 + 0.30 x 0.335 = 0.563 (warning)         [S3]
//   same with ambient unknown: the penalty of bad is used, 1 - 0.70 x 0.75 = 0.475:
//     R = 0.45 x 0.75 + 0.25 x 0.50 + 0.30 x 0.475 = 0.605 (urgent), as with bad
//   controlled agent, SpO2 97,97,90,91,88 (trend indeterminate), ambient good:
//     R = (0.45 + 0.25) x 0.75 + 0.30 x 0.02 = 0.531 (warning)

// =========================
// ACTIVE AGENT
// =========================
// Each monitoring agent is responsible for one environment (own_environment/1).
// Only the agent whose environment is the active one processes biomarker
// readings and acts on sensor events.
// Where the patient is, is PERCEIVED: patient_environment(Env, Seq) is an
// observable property of EnvSensorArtifact, set by environment_manager before
// it asks for the hand-over. Both monitors perceive the same property, so a
// delayed or lost message cannot leave two monitors active (or none) beyond
// the propagation of one percept. environment/1 is kept as a label for
// messages and logs and follows the percept.
active_here :- patient_environment(E, _) & own_environment(E).

@patient_env_active[atomic]
+patient_environment(E, Seq) : own_environment(E) & log_tag(Tag)
<-  .abolish(environment(_));
    +environment(E);
    // Readings before the change are not consecutive with the ones after it.
    !reset_confirmation_counters;
    .print("[", Tag, "] ACTIVE: patient perceived in ", E, " (transition ", Seq, ").").
@patient_env_inactive[atomic]
+patient_environment(E, Seq) : log_tag(Tag)
<-  .abolish(environment(_));
    +environment(E);
    !reset_confirmation_counters;
    .print("[", Tag, "] INACTIVE: patient perceived in ", E, " (transition ", Seq, ").").
-patient_environment(_, _) <- true.

// =========================
// SENSOR AVAILABILITY (biomarkers)
// =========================
// Contract with EnvSensorArtifact: sensor_status(Type, waiting | active | lost).
// lost = no reading for longer than the sensor timeout (also when the sensor
// never sent a first reading). A valid reading is itself evidence that the
// sensor works, so readings are never blocked by a lost state (see
// !process_reading in each agent, which calls !sensor_reading_seen).
//
// Fallback: wearable_sensor/2 lists the candidate backup device for a
// biomarker, but NO artifact provides readings from a backup device. The
// fallback state is therefore recorded explicitly as
//   fallback(Type, unavailable(no_integration, Candidate))  candidate configured, no integration
//   fallback(Type, unavailable(no_candidate))               no candidate configured
// States that a future integration would add: requested(Candidate),
// active(Candidate) (confirmed by readings from it) and failed(Reason).
// No message claims that a backup sensor is in use.

// Candidate backup devices (no integration yet, see above)
wearable_sensor(spo2, smartwatch).
wearable_sensor(hr, smartwatch).
wearable_sensor(hr, smartphone_ppg).

+sensor_status(Type, lost) : active_here & log_tag(Tag)
<-  -sensor_lost(Type);
    +sensor_lost(Type);
    .print("[", Tag, "] SENSOR LOST: ", Type, " (no reading within the sensor timeout). Monitoring of ", Type, " is degraded.");
    // Read before !on_sensor_lost resets the confirmation counters.
    ?pending_confirmations(Type, Pending);
    !on_sensor_lost(Type);
    !record_fallback_state(Type);
    !notify_sensor_loss(Type, Pending);
    !report_monitoring_state.
+sensor_status(Type, lost)
<-  -sensor_lost(Type);
    +sensor_lost(Type).
+sensor_status(Type, active) : sensor_lost(Type)
<-  !sensor_reading_seen(Type).
+sensor_status(_, _) <- true.
-sensor_status(_, _) <- true.
+sensor_timeout(_) <- true.      // the status change above carries the same information

// Prolonged loss (agreed policy 7b): the artifact signals once per loss when a
// wearable sensor has been silent for more than 10 x its expected period; the
// active agent asks the coordinator for a sensor check even without an alert.
+sensor_loss_prolonged(Type) : active_here & sensor_lost(Type) & patient_id(PID) & environment(Env) & log_tag(Tag)
<-  .print("[", Tag, "] PROLONGED SENSOR LOSS: ", Type, " silent for more than 10 x its expected period; asking for a sensor check.");
    !send_to_coordinator(achieve, handle_sensor_loss(PID, Type, Env, prolonged)).
+sensor_loss_prolonged(_) <- true.

// Called for every valid reading and when the artifact reports the sensor active.
// Atomic: both events usually arrive together; only the first one restores.
@sensor_seen_active[atomic]
+!sensor_reading_seen(Type) : sensor_lost(Type) & active_here & log_tag(Tag) & patient_id(PID)
<-  -sensor_lost(Type);
    -fallback(Type, _);
    .print("[", Tag, "] SENSOR RESTORED: ", Type, " is reporting again.");
    !send_to_coordinator(achieve, handle_sensor_restored(PID, Type));
    !report_monitoring_state.
@sensor_seen_inactive[atomic]
+!sensor_reading_seen(Type) : sensor_lost(Type)
<-  -sensor_lost(Type);
    -fallback(Type, _).
+!sensor_reading_seen(_) <- true.

+!record_fallback_state(Type) : wearable_sensor(Type, Candidate) & log_tag(Tag)
<-  -fallback(Type, _);
    +fallback(Type, unavailable(no_integration, Candidate));
    .print("[", Tag, "] Fallback for ", Type, ": candidate ", Candidate,
           " is configured but no backup-sensor integration exists; no backup readings will arrive.").
+!record_fallback_state(Type) : log_tag(Tag)
<-  -fallback(Type, _);
    +fallback(Type, unavailable(no_candidate));
    .print("[", Tag, "] Fallback for ", Type, ": no backup device configured.").

// Sensor loss is a separate contract from a biomarker reading: no value is sent.
// Situation: open(Tier) an alert is open; pending(N) no alert, but N readings
// beyond a threshold were awaiting confirmation (agreed policy 7a); none.
+!notify_sensor_loss(Type, _) : patient_id(PID) & environment(Env) & alert_open(Type, Tier)
<-  !send_to_coordinator(achieve, handle_sensor_loss(PID, Type, Env, open(Tier))).
+!notify_sensor_loss(Type, Pending) : patient_id(PID) & environment(Env) & Pending > 0
<-  !send_to_coordinator(achieve, handle_sensor_loss(PID, Type, Env, pending(Pending))).
+!notify_sensor_loss(Type, _) : patient_id(PID) & environment(Env)
<-  !send_to_coordinator(achieve, handle_sensor_loss(PID, Type, Env, none)).

// Monitoring state (maintained commitment, see !maintain_patient_safety)
+!report_monitoring_state : log_tag(Tag)
<-  .findall(T, sensor_lost(T), Lost);
    if (Lost == []) {
        .print("[", Tag, "] Monitoring state: nominal (all biomarker sensors reporting).")
    } else {
        .print("[", Tag, "] Monitoring state: DEGRADED, sensors without data: ", Lost)
    }.

// Messages to the coordinator: a failed .send is logged, never silent.
+!send_to_coordinator(Performative, Msg)
<-  .send(emergency, Performative, Msg).
-!send_to_coordinator(_, Msg) : log_tag(Tag)
<-  .print("[", Tag, "] ERROR: could not send to the emergency coordinator: ", Msg).

// =========================
// ESCALATION AND ALERT LIFE CYCLE
// =========================
// alert_open(Type, Tier): an alert was raised for Type at Tier (1 = beyond the
//   low/high thresholds, 2 = beyond the critical thresholds). A reading of the
//   same or a lower tier in the same direction does not raise a new alert;
//   a higher tier or a confirmed opposite direction does. The alert closes
//   when the value returns to the normal range (not on acks).
// alert_ref(Type, Id) identifies the alert currently represented by alert_open.
// alert_direction(Type, Direction) records whether that alert is low or high.
//
// Delivery (agreed policy: automatic retry):
//   created   escalate builds alert(Agent, N) and sends handle_emergency/10.
//             N is unique across restarts of the agent: the sequence starts at
//             the agent's start time in ms (alert_id_base/1), so an alert of a
//             restarted monitor is never taken by the coordinator for a retry
//             of an alert of its previous run (silent suppression, reproduced
//             by tests/monitor_restart_test before this change). Assumes the
//             wall clock does not go back between runs.
//   pending   alert_pending(Id, Type, Tier, Msg, Attempt) until a terminal reply
//   accepted  alert_status(Id, accepted) — the coordinator started the triage
//   completed alert_status(Id, completed(Action, EpisodeId)) — triage finished
//             and the emergency API operation returned (the stub acknowledges
//             immediately; this is not evidence that help reached the patient)
//   failed    alert_status(Id, failed(Reason)), or no terminal reply within
//             alert_retry_timeout. The same message (same Id) is resent up to
//             alert_max_attempts in total; the coordinator handles a repeated
//             Id idempotently. After the last attempt the alert is marked
//             failed and alert_open is cleared, so the next reading beyond the
//             threshold raises a new alert.
alert_retry_timeout(5000).   // ms to wait for a terminal reply before resending
alert_max_attempts(3).       // total attempts per alert id
failure_notice_timeout(1000).
failure_notice_max_attempts(3).
alert_seq(0).   // replaced at start by the start time in ms (!init_alert_ids)

!init_alert_ids.
@init_alert_ids[atomic]
+!init_alert_ids
<-  Base = system.time;
    -alert_seq(_);
    +alert_seq(Base);
    +alert_id_base(Base).
last_handover_seq(0).

alert_covers(Type, Tier, Value) :-
    alert_direction_for(Type, Value, Direction) &
    alert_direction(Type, Direction) & alert_open(Type, Open) & Open >= Tier.

alert_direction_for(Type, Value, low) :- thr(Type, low, Low) & Value < Low.
alert_direction_for(Type, Value, high) :- thr(Type, high, High) & Value > High.

alert_tier(glucose, V, 2) :- (thr(glucose, critical_low, L) & V < L) | (thr(glucose, critical_high, H) & V > H).
alert_tier(spo2,    V, 2) :- thr(spo2, critical, C) & V < C.
alert_tier(hr,      V, 2) :- (thr(hr, critical_low, L) & V < L) | (thr(hr, critical_high, H) & V > H).
alert_tier(_, _, 1).

in_normal_range(spo2,    V) :- thr(spo2, low, L) & V >= L.
in_normal_range(glucose, V) :- thr(glucose, low, L) & thr(glucose, high, H) & V >= L & V <= H.
in_normal_range(hr,      V) :- thr(hr, low, L) & thr(hr, high, H) & V >= L & V <= H.

// The alert decision has already been taken (check_alert); nothing below may
// prevent the alert from being sent.
@escalate[atomic]
+!escalate(Type, V, P, Ts, Src, Environment, Env)
:   patient_id(PID) & history(Type, Hist) & log_tag(Tag)
<-  Now = system.time;
    // Protect against future timestamps (clock errors)
    if (Ts > Now) {
        .print("[", Tag, "] WARNING: Future timestamp detected. Using Now as timestamp.");
        SafeTs = Now;
    } else {
        SafeTs = Ts;
    };
    Staleness = (Now - SafeTs) / 60000.0;  // minutes
    Wd = 1.0 / (1.0 + Staleness);
    // Confidence in the reading: precision x environment weight x ambient
    // weight x staleness. With ambient unknown the ambient factor is omitted
    // (not replaced by good or bad); EnvStatus = unknown travels with the alert.
    if (conf_factor(Environment, Env, P, BaseConf0)) {
        BaseConf = BaseConf0;
    } else {
        ?environment_weight(Environment, Wc);
        BaseConf = P * Wc;
    };
    Conf = BaseConf * Wd;

    if (calculate_risk(Type, V, Hist, Environment, Env, R0, TS0, ES0)) {
        RiskScore = R0; TrendState = TS0; EnvState = ES0;
        ?risk_action(RiskScore, RiskLevel);
    } else {
        RiskScore = unavailable; RiskLevel = unavailable;
        TrendState = unavailable; EnvState = unavailable;
        .print("[", Tag, "] WARNING: risk score could not be computed for ", Type, "=", V,
               "; the alert is sent with RiskScore=unavailable and the coordinator decides by thresholds.");
    };

    ?alert_tier(Type, V, Tier);
    ?alert_direction_for(Type, V, Direction);
    if (alert_open(Type, OldTier) & alert_direction(Type, OldDirection)) {
        if (Direction == OldDirection & Tier > OldTier) {
            !report_outcome(Type, worsened)
        };
        if (Direction \== OldDirection) {
            -followup(Type, _, _);
            .print("[", Tag, "] Previous ", Type, " follow-up superseded by an opposite condition; no outcome inferred.")
        }
    };
    ?alert_seq(N);
    -alert_seq(N);
    N1 = N + 1;
    +alert_seq(N1);
    .my_name(Me);
    AlertId = alert(Me, N1);
    -alert_open(Type, _);
    -alert_ref(Type, _);
    -alert_direction(Type, _);
    +alert_open(Type, Tier);
    +alert_ref(Type, AlertId);
    +alert_direction(Type, Direction);
    .print("[", Tag, "] Alert state for ", Type, ": open at tier ", Tier);
    .print("[", Tag, "] ALERT ", Type, " value=", V,
           " environment=", Environment, " env=", Env, " conf=", Conf, " staleness=", Staleness, "min",
           " id=", AlertId, " trend=", TrendState, " ambient=", EnvState,
           " | RiskScore=", RiskScore, " (", RiskLevel, ")");
    Msg = handle_emergency(AlertId, PID, Type, V, Environment, Conf, Hist, RiskScore, RiskLevel, Env);
    +alert_pending(AlertId, Type, Tier, Msg, 1);
    !deliver_alert(AlertId).

-!escalate(Type, V, _, _, _, _, _) : log_tag(Tag)
<-  .print("[", Tag, "] ERROR: Escalation failed for ", Type, " value=", V,
           ". No alert was sent; the alert state is unchanged so the next reading can alert.").

+!deliver_alert(Id) : alert_pending(Id, _, _, Msg, Attempt)
<-  !send_to_coordinator(achieve, Msg);
    !!await_alert_result(Id, Attempt).

// One timer per attempt (not a polling loop): it only acts if this attempt
// is still the current one.
+!await_alert_result(Id, Attempt)
<-  ?alert_retry_timeout(T);
    .wait(T);
    !check_alert_result(Id, Attempt, no_reply).

@check_alert_result[atomic]
+!check_alert_result(Id, Attempt, Reason)
:   alert_pending(Id, Type, Tier, Msg, Attempt) & alert_max_attempts(Max) & Attempt < Max & log_tag(Tag)
<-  -alert_pending(Id, Type, Tier, Msg, Attempt);
    A1 = Attempt + 1;
    +alert_pending(Id, Type, Tier, Msg, A1);
    .print("[", Tag, "] Alert ", Id, " not completed (", Reason, ") after attempt ", Attempt,
           "; resending (attempt ", A1, " of ", Max, ")");
    !deliver_alert(Id).
+!check_alert_result(Id, Attempt, Reason) : alert_pending(Id, _, _, _, Attempt)
<-  !alert_failed(Id, Reason).
+!check_alert_result(_, _, _) <- true.   // completed, or superseded by a later attempt

+alert_status(Id, accepted)[source(S)] : log_tag(Tag)
<-  -alert_status(Id, accepted)[source(S)];
    .print("[", Tag, "] Alert ", Id, " accepted by the coordinator").

@completed_alert[atomic]
+alert_status(Id, completed(Action, EpId))[source(S)]
:   alert_pending(Id, Type, Tier, Msg, A) & log_tag(Tag)
<-  -alert_status(Id, completed(Action, EpId))[source(S)];
    -alert_pending(Id, Type, Tier, Msg, A);
    .print("[", Tag, "] Alert ", Id, " completed by the coordinator: action=", Action, " episode=", EpId);
    !start_followup(Id, Type, EpId).
+alert_status(Id, completed(Action, EpId))[source(S)]
<-  -alert_status(Id, completed(Action, EpId))[source(S)];
    .print("[MONITOR] WARNING: completion for alert ", Id,
           " arrived after its pending delivery was removed; it may be a duplicate or a late completion.").

+alert_status(Id, failed(Reason))[source(S)] : alert_pending(Id, _, _, _, Attempt)
<-  -alert_status(Id, failed(Reason))[source(S)];
    !check_alert_result(Id, Attempt, Reason).
+alert_status(Id, failed(Reason))[source(S)]
<-  -alert_status(Id, failed(Reason))[source(S)].

@alert_failed[atomic]
+!alert_failed(Id, Reason) : alert_pending(Id, Type, Tier, Msg, A) & log_tag(Tag)
<-  -alert_pending(Id, Type, Tier, Msg, A);
    -outcome_waiting(Id, _);
    +failed_delivery(Id);
    !release_failed_alert(Id, Type);
    +failure_notice_pending(Id, Type, 1);
    !send_failure_notice(Id, Type, 1);
    .print("[", Tag, "] ERROR: ALERT ", Id, " for ", Type, " (tier ", Tier, ") FAILED after ", A,
           " attempts (", Reason, "). Failure notification initiated for the peer.").
+!alert_failed(_, _) <- true.

// Keep the failed id on both agents so a delayed hand-over cannot restore it.
@release_failed_alert[atomic]
+!release_failed_alert(Id, Type) : alert_ref(Type, Id) & log_tag(Tag)
<-  -alert_ref(Type, Id);
    -alert_open(Type, _);
    -alert_direction(Type, _);
    .print("[", Tag, "] Failed alert ", Id, " released for ", Type,
           "; subsequent readings can alert again.").
+!release_failed_alert(_, _) <- true.

+!send_failure_notice(Id, Type, Attempt) : failure_notice_pending(Id, Type, Attempt) & peer_agent(Peer)
<-  !send_failure_notice_to_peer(Peer, Id, Type);
    !!await_failure_notice(Id, Type, Attempt).
+!send_failure_notice(_, _, _) <- true.

+!send_failure_notice_to_peer(Peer, Id, Type)
<-  .send(Peer, achieve, failed_alert_notice(Id, Type)).
-!send_failure_notice_to_peer(Peer, Id, Type)
<-  .print("[MONITOR] ERROR: could not notify ", Peer, " of failed alert ", Id, " for ", Type).

+!await_failure_notice(Id, Type, Attempt)
<-  ?failure_notice_timeout(T);
    .wait(T);
    !check_failure_notice(Id, Type, Attempt).

@check_failure_notice[atomic]
+!check_failure_notice(Id, Type, Attempt)
:   failure_notice_pending(Id, Type, Attempt) & failure_notice_max_attempts(Max) & Attempt < Max
<-  -failure_notice_pending(Id, Type, Attempt);
    Next = Attempt + 1;
    +failure_notice_pending(Id, Type, Next);
    !send_failure_notice(Id, Type, Next).
+!check_failure_notice(Id, Type, Attempt)
:   failure_notice_pending(Id, Type, Attempt) & log_tag(Tag)
<-  -failure_notice_pending(Id, Type, Attempt);
    +failure_notice_unconfirmed(Id);
    .print("[", Tag, "] ERROR: peer did not confirm failed alert ", Id, " for ", Type,
           "; the peer's alert state may remain blocked.").
+!check_failure_notice(_, _, _) <- true.

@failed_alert_notice[atomic]
+!failed_alert_notice(Id, Type)[source(Sender)] : peer_agent(Sender)
<-  +failed_delivery(Id);
    !release_failed_alert(Id, Type);
    .send(Sender, tell, failed_alert_ack(Id)).

@failed_alert_ack[atomic]
+failed_alert_ack(Id)[source(Sender)] : peer_agent(Sender)
<-  -failed_alert_ack(Id)[source(Sender)];
    -failure_notice_pending(Id, _, _);
    -failure_notice_unconfirmed(Id).

@close_alert_if_normal[atomic]
+!close_alert_if_normal(Type, V)
:   alert_open(Type, Tier) & in_normal_range(Type, V)
<-  -alert_open(Type, Tier);
    -alert_ref(Type, _);
    -alert_direction(Type, _);
    .my_name(Me);
    .print("[", Me, "] Alert for ", Type, " closed: value ", V, " back in normal range.");
    !report_outcome(Type, improved).
+!close_alert_if_normal(_, _) <- true.

// =========================
// POST-ALERT FOLLOW-UP (outcomes for the CBR)
// =========================
// The coordinator returns the episode id in alert_status(Id, completed(_, EpId)).
// From then on, for that biomarker:
//   improved — the value returns to the normal range (the alert closes);
//   worsened — a new alert of a higher tier is raised;
//   stable   — neither happens within followup_window/1 readings.
// An outcome observed before the coordinator has replied is kept in
// outcome_waiting(AlertId, Outcome) and sent when the episode id arrives.
// Outcomes are observations after the triage, not evidence that the action
// caused them.
followup_window(3).

+!start_followup(Id, _, none) : log_tag(Tag)
<-  -outcome_waiting(Id, _);
    .print("[", Tag, "] No episode stored for alert ", Id, ": no follow-up.").
+!start_followup(Id, Type, EpId) : outcome_waiting(Id, Outcome)
<-  -outcome_waiting(Id, Outcome);
    !send_outcome(EpId, Outcome, Type, 0).
+!start_followup(Id, Type, EpId) : active_here & alert_ref(Type, Id)
<-  -followup(Type, _, _);
    +followup(Type, EpId, 0);
    .my_name(Me);
    .print("[", Me, "] Follow-up started for episode ", EpId, " (", Type, ")").
// This agent is no longer the active one: the active agent follows up.
+!start_followup(Id, Type, EpId) : not active_here & peer_agent(Peer) & log_tag(Tag)
<-  .send(Peer, tell, followup_transfer(Id, Type, EpId, 0));
    .print("[", Tag, "] Follow-up for episode ", EpId, " (", Type, ") handed to ", Peer).
+!start_followup(Id, Type, EpId) : log_tag(Tag)
<-  .print("[", Tag, "] Follow-up for superseded alert ", Id, " (", Type, ", episode ", EpId, ") not started.").

+followup_transfer(Id, Type, EpId, N)[source(S)] : alert_ref(Type, Id)
<-  -followup_transfer(Id, Type, EpId, N)[source(S)];
    -followup(Type, _, _);
    +followup(Type, EpId, N);
    .my_name(Me);
    .print("[", Me, "] Follow-up started for episode ", EpId, " (", Type, ") on behalf of ", S).
+followup_transfer(Id, Type, EpId, N)[source(S)]
<-  -followup_transfer(Id, Type, EpId, N)[source(S)];
    .print("[MONITOR] Follow-up for superseded alert ", Id, " (", Type, ", episode ", EpId, ") not started.").

+!report_outcome(Type, Outcome) : followup(Type, EpId, N)
<-  -followup(Type, EpId, N);
    !send_outcome(EpId, Outcome, Type, N).
+!report_outcome(Type, Outcome)
:   alert_ref(Type, Id) & alert_pending(Id, Type, _, _, _) & not outcome_waiting(Id, _) & log_tag(Tag)
<-  +outcome_waiting(Id, Outcome);
    .print("[", Tag, "] Outcome ", Outcome, " for alert ", Id, " kept until the coordinator reports its episode").
+!report_outcome(_, _) <- true.

+!send_outcome(EpId, Outcome, Type, N)
<-  !send_to_coordinator(tell, episode_outcome(EpId, Outcome));
    .my_name(Me);
    .print("[", Me, "] Episode ", EpId, " outcome: ", Outcome, " (", Type, ", after ", N, " follow-up readings)").

// Called once per processed reading, after check_alert.
+!followup_step(Type)
:   last_value(Type, Value, _, _, _, _) & alert_direction(Type, OldDirection) &
    alert_direction_for(Type, Value, NewDirection) & OldDirection \== NewDirection
<-  true.
+!followup_step(Type)
:   followup(Type, EpId, N) & followup_window(W) & N + 1 >= W
<-  -followup(Type, EpId, N);
    N1 = N + 1;
    +followup(Type, EpId, N1);
    !report_outcome(Type, stable).
+!followup_step(Type)
:   followup(Type, EpId, N)
<-  -followup(Type, EpId, N);
    N1 = N + 1;
    +followup(Type, EpId, N1).
+!followup_step(_) <- true.

// =========================
// ENVIRONMENT HAND-OVER (agreed protocol)
// =========================
// Transitions stay manual. environment_manager asks the agent that is leaving
// its environment to hand over. Atomically, the outgoing agent switches its
// environment/1, takes a snapshot of its open alerts, follow-ups and recent
// history, clears them locally and sends them to the peer, which adopts them,
// resets its confirmation counters and confirms to the manager.
// Also transferred: intensive_monitoring/1 (it concerns the wearable, which
// travels with the patient).
// Not transferred: ambient state (each agent uses only the sensors of its own
// environment), running statistics (mean/count, per agent), pending alert
// deliveries (they finish in the agent that created them; a follow-up that
// starts afterwards is handed to the active agent) and sensor_lost/1 (both
// agents perceive the same artifact).
// A reading that arrives during the few milliseconds of the hand-over is
// processed by neither agent; the next reading is processed normally.

// Activation does not depend on these messages (see ACTIVE AGENT): they only
// move state. Sequence numbers order them:
//   - hand_over(New, handover(M, Seq)) is ignored if Seq is not newer than the
//     last one applied, or if the patient has since come back to this agent's
//     environment by a later transition (returned_after/1);
//   - take_over MERGES the transferred state into the local one. The incoming
//     monitor may already have processed readings since it became active
//     (agreed policy: readings are processed without waiting for the state);
//     for each biomarker its local alert and follow-up, being newer, are kept,
//     and the transferred history is appended after the local readings.
returned_after(Seq) :- own_environment(Own) & patient_environment(Own, S) & S > Seq.

@hand_over[atomic]
+!hand_over(New, handover(Manager, Seq))
:   peer_agent(Peer) & log_tag(Tag) & last_handover_seq(Last) & Seq > Last & not returned_after(Seq)
<-  .abolish(environment(_));
    +environment(New);
    -+last_handover_seq(Seq);
    .findall(alert_open(T, Ti), alert_open(T, Ti), Alerts);
    .findall(alert_ref(T, Id, Direction), alert_ref(T, Id) & alert_direction(T, Direction), AlertRefs);
    .findall(followup(T, E, N), followup(T, E, N), Fups);
    .findall(history(T, H), history(T, H), Hists);
    .findall(B, intensive_monitoring(B), Intensive);
    .abolish(alert_open(_, _));
    .abolish(alert_ref(_, _));
    .abolish(alert_direction(_, _));
    .abolish(followup(_, _, _));
    .abolish(intensive_monitoring(_));
    for (.member(history(T, _), Hists)) {
        -history(T, _);
        +history(T, [])
    };
    !reset_confirmation_counters;
    .print("[", Tag, "] Environment updated to: ", New);
    .print("[", Tag, "] Hand-over to ", Peer, ": open alerts=", Alerts, " follow-ups=", Fups,
           " intensive monitoring=", Intensive);
    .send(Peer, achieve, take_over(New, state(Alerts, Fups, Hists, Intensive, AlertRefs), handover(Manager, Seq))).
+!hand_over(New, handover(_, Seq)) : returned_after(Seq) & log_tag(Tag)
<-  .print("[", Tag, "] WARNING: ignoring hand-over ", Seq, " to ", New,
           ": the patient is back in this environment (later transition); state kept here.").
+!hand_over(New, handover(_, Seq)) : log_tag(Tag)
<-  .print("[", Tag, "] WARNING: ignoring stale hand-over ", Seq, " to ", New, ".").

@take_over[atomic]
+!take_over(New, state(Alerts, Fups, Hists, Intensive, AlertRefs), handover(Manager, Seq))
:   log_tag(Tag) & last_handover_seq(Last) & Seq > Last
<-  -+last_handover_seq(Seq);
    // Added, not replaced: a request forwarded during the hand-over is kept.
    for (.member(B, Intensive)) {
        +intensive_monitoring(B)
    };
    for (.member(alert_open(T, Ti), Alerts)) {
        if (.member(alert_ref(T, Id, Direction), AlertRefs)) {
            if (failed_delivery(Id)) {
                .print("[", Tag, "] Ignoring transferred alert ", Id, ": its delivery already failed.")
            } elif (alert_open(T, _)) {
                .print("[", Tag, "] Transferred alert ", Id, " for ", T,
                       " not restored: a newer local alert for ", T, " is open.")
            } else {
                +alert_open(T, Ti);
                +alert_ref(T, Id);
                +alert_direction(T, Direction)
            }
        } else {
            .print("[", Tag, "] ERROR: transferred alert for ", T, " has no identity; it cannot be restored.")
        }
    };
    for (.member(followup(T, E, N), Fups)) {
        if (followup(T, _, _)) {
            .print("[", Tag, "] Transferred follow-up of episode ", E, " (", T,
                   ") not restored: a newer local follow-up for ", T, " is running.")
        } else {
            +followup(T, E, N)
        }
    };
    ?risk_trend_min_history(MaxLen);
    for (.member(history(T, H), Hists)) {
        ?history(T, Local);
        .concat(Local, H, Merged);
        ?limitN(Merged, MaxLen, Kept);
        -history(T, _);
        +history(T, Kept)
    };
    .findall(alert_open(T, Ti), alert_open(T, Ti), AppliedAlerts);
    .findall(followup(T, E, N), followup(T, E, N), AppliedFups);
    .length(Hists, NH);
    .print("[", Tag, "] Took over monitoring: open alerts=", AppliedAlerts, " follow-ups=", AppliedFups,
           " intensive monitoring=", Intensive, " history transferred for ", NH, " biomarkers");
    .send(Manager, tell, takeover_done(New, Seq)).
+!take_over(New, _, handover(_, Seq)) : log_tag(Tag)
<-  .print("[", Tag, "] WARNING: ignoring stale take-over ", Seq, " for ", New, ".").

// =========================
// MAINTAINED GOAL
// =========================
// maintain_patient_safety is a maintained commitment, not a polling loop: its
// state is kept by the event-driven plans above. Observable states:
//   nominal    — no sensor_lost/1;
//   degraded   — sensor_lost(Type) (biomarker without data) and/or
//                env_status(unknown) (no current ambient data);
//   recovering — a reading for a lost sensor arrives (SENSOR RESTORED).
// Each transition is logged ("Monitoring state: ...") and reported to the
// coordinator (handle_sensor_loss / handle_sensor_restored).
+!maintain_patient_safety : log_tag(Tag)
<-  .print("[", Tag, "] Patient safety monitoring cycle initialised.");
    .print("[", Tag, "] Degradation and recovery are event-driven (sensor_status/2 and the ambient sensor status percepts).");
    !review_patient_baselines.

// --- Intensive monitoring (agreed policy 4) ---
// Requested by the coordinator (warning triage) for one biomarker, to the agent
// that raised the alert. While intensive_monitoring(B) holds, ONE reading
// beyond a threshold is enough to alert for B where confirmations are
// required (non-controlled environment; the controlled agent already alerts
// on the first reading, so there it has no additional effect). It concerns the
// wearable, so it travels with the patient in the hand-over. It lasts until it
// is cancelled manually: !cancel_intensive_monitoring(B) on the coordinator
// (operator command). The one-confirmation rule is pending clinical validation.
+!intensify_monitoring(B)[source(S)] : not active_here & peer_agent(Peer) & log_tag(Tag)
<-  .print("[", Tag, "] Intensive monitoring request for ", B, " forwarded to ", Peer, " (the active agent).");
    .send(Peer, achieve, intensify_monitoring_fwd(B, S)).
+!intensify_monitoring(B)[source(S)] <- !set_intensive(B, S).
+!intensify_monitoring_fwd(B, Origin) <- !set_intensive(B, Origin).

+!set_intensive(B, S) : intensive_monitoring(B) & log_tag(Tag)
<-  .print("[", Tag, "] Intensive monitoring of ", B, " already active (renewed request from ", S, ").").
+!set_intensive(B, S) : log_tag(Tag)
<-  +intensive_monitoring(B);
    .print("[", Tag, "] INTENSIVE MONITORING of ", B, " ACTIVE (requested by ", S,
           "): one reading beyond a threshold is enough to alert where confirmations are required; until cancelled.").

+!cancel_intensive_monitoring(B)[source(S)] : intensive_monitoring(B) & log_tag(Tag)
<-  -intensive_monitoring(B);
    .print("[", Tag, "] INTENSIVE MONITORING of ", B, " CANCELLED (by ", S, ").").
+!cancel_intensive_monitoring(_) <- true.

// --- Emergency API acknowledgements are handled by the coordinator
+emergency_ack(_, _) <- true.
+doctor_ack(_, _) <- true.
+family_ack(_, _) <- true.

// --- Moise organisational percepts (catch-all)
+role_adopted(_, _) <- true.
+role_released(_, _) <- true.
+mission_adopted(_, _) <- true.
+mission_released(_, _) <- true.
+obligation(_, _, _, _) <- true.
+permission(_, _, _, _) <- true.
+scheme_adopted(_) <- true.
+scheme_released(_) <- true.
+goal_committed(_, _) <- true.
+goal_achieved(_, _) <- true.
-role_adopted(_, _) <- true.
-mission_adopted(_, _) <- true.
-obligation(_, _, _, _) <- true.

+record(_, _, _, _, _, _) <- true.
-record(_, _, _, _, _, _) <- true.
