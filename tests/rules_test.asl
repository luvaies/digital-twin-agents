// ============================================================================
// Rule-level regression tests for inc/common_monitoring.asl
// ============================================================================
// Runs on the real Jason interpreter (tests/rules_test.jcm, tests/run_tests.sh).
// Thresholds and weights are those of controlled_env_agent.asl.
// Prints "[TEST] PASS ..." / "[TEST] FAIL ..." and a final
// "[TEST] SUMMARY passed=P failed=F", then stops the MAS.
// ============================================================================

{ include("inc/common_monitoring.asl") }

log_tag("TEST").
thr(glucose, critical_low, 40).  thr(glucose, critical_high, 400).
thr(glucose, low, 54).           thr(glucose, high, 180).
thr(spo2,    critical, 85).      thr(spo2,    low, 90).
thr(hr,      critical_low, 35).  thr(hr,      critical_high, 150).
thr(hr,      low, 40).           thr(hr,      high, 130).
environment_weight(controlled,    0.98).
environment_weight(noncontrolled, 0.85).
env_weight(good, 1.00).
env_weight(bad,  0.90).
// Home ambient sensors and thresholds (copy of controlled_env_agent.asl)
ambient_sensor(pm25). ambient_sensor(humidity). ambient_sensor(co2). ambient_sensor(temperature).
thr(pm25, high, 35). thr(humidity, low, 30). thr(humidity, high, 80).
thr(co2, high, 1000). thr(temperature, low, 18). thr(temperature, high, 26).
ambient_bad(T, V) :- thr(T, high, H) & V > H.
ambient_bad(T, V) :- thr(T, low, L) & V < L.
env_status(unknown).

passed(0).
failed(0).

h(L, H) :- h_acc(L, H).
h_acc([], []).
h_acc([V | T], [reading(V, 0.9, 1, wearable) | R]) :- h_acc(T, R).

near(X, Y) :- math.abs(X - Y) < 0.000001.

!run.

+!run
<-  !t_a1_sequence;
    !t_insufficient_history_unchanged;
    !t_trend_available_unchanged;
    !t_env_unknown_redistributes;
    !t_env_unknown_and_trend_indeterminate;
    !t_unknown_equals_bad;
    !t_risk_total_spo2;
    !t_risk_total_hr;
    !t_risk_total_glucose;
    !t_deviation_total;
    !t_risk_action_order;
    !t_alert_tier;
    !t_trend_priority;
    !t_trend_unique;
    !t_home_ambient;
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL test runner aborted");
    ?passed(P); ?failed(F);
    F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

// A1: SpO2 97, 97, 90, 91, 88 — the first 88 used to make the risk fail
// (no trend clause covers a drop of 3 after a rise) and block the alert.
+!t_a1_sequence
<-  ?h([88, 91, 90, 97, 97], H);
    if (calculate_risk(spo2, 88, H, controlled, good, R, TS, ES) & TS == indeterminate &
        ES == available & near(R, 0.531)) {
        !ok("A1 97,97,90,91,88 -> trend indeterminate, R = 0.531", true)
    } else {
        !ok("A1 97,97,90,91,88 -> trend indeterminate, R = 0.531", not_as_expected)
    };
    // The next reading (88 again) is covered by "stable abnormal" (0.50).
    ?h([88, 88, 91, 90, 97], H2);
    if (calculate_risk(spo2, 88, H2, controlled, good, R2, available, available) &
        near(R2, 0.45 * 0.75 + 0.25 * 0.50 + 0.30 * 0.02)) {
        !ok("A1 second 88 -> trend available (stable abnormal)", true)
    } else {
        !ok("A1 second 88 -> trend available (stable abnormal)", not_as_expected)
    }.

// Same result as the former CASE 3 (insufficient history): (WD + WT) D + WE P.
+!t_insufficient_history_unchanged
<-  ?h([88, 97], H);
    if (calculate_risk(spo2, 88, H, controlled, good, R, insufficient_history, available) &
        near(R, (0.45 + 0.25) * 0.75 + 0.30 * 0.02)) {
        !ok("insufficient history: same formula as before", true)
    } else {
        !ok("insufficient history: same formula as before", not_as_expected)
    }.

// Same result as the former CASE 1 (S2 of the end-to-end runs: 0.5935).
+!t_trend_available_unchanged
<-  ?h([88, 97, 97, 97, 97], H);
    if (calculate_risk(spo2, 88, H, controlled, good, R, available, available) & near(R, 0.5935)) {
        !ok("trend available: S2 value 0.5935 unchanged", true)
    } else {
        !ok("trend available: S2 value 0.5935 unchanged", not_as_expected)
    }.

// env_status unknown (owner decision 2026-11-08, option B): never good; the
// penalty of the worst known state (bad) is used with the normal weight.
+!t_env_unknown_redistributes
<-  ?h([88, 88, 88, 97, 97], H);
    if (calculate_risk(spo2, 88, H, noncontrolled, unknown, R, available, unknown) &
        near(R, 0.45 * 0.75 + 0.25 * 0.50 + 0.30 * (1 - 0.85 * 0.90))) {
        !ok("env unknown: penalty of bad, normal weight (0.533)", true)
    } else {
        !ok("env unknown: penalty of bad, normal weight (0.533)", not_as_expected)
    };
    // conf_factor has no weight for unknown: this is what used to block escalation
    if (not conf_factor(noncontrolled, unknown, 0.9, _)) {
        !ok("env unknown: conf_factor is undefined (needs explicit handling)", true)
    } else {
        !ok("env unknown: conf_factor is undefined (needs explicit handling)", defined)
    }.

+!t_env_unknown_and_trend_indeterminate
<-  ?h([88, 91, 90, 97, 97], H);
    if (calculate_risk(spo2, 88, H, controlled, unknown, R, indeterminate, unknown) &
        near(R, (0.45 + 0.25) * 0.75 + 0.30 * (1 - 0.98 * 0.90))) {
        !ok("trend indeterminate + env unknown: trend weight to deviation, bad penalty (0.5604)", true)
    } else {
        !ok("trend indeterminate + env unknown: trend weight to deviation, bad penalty (0.5604)", not_as_expected)
    }.

// Option B as a property: for every alerting value, history and environment,
// unknown gives exactly the score of bad (never more, never good).
+!t_unknown_equals_bad
<-  .findall(f(T, V, A, B, E),
             .member(c(T, Vals), [c(spo2, [80, 84, 86, 88, 89]), c(hr, [30, 38, 135, 160]), c(glucose, [35, 50, 190, 260, 420])]) &
             .member(V, Vals) & .member(A, [30, 50, 80, 88, 97, 140, 200]) & .member(B, [30, 50, 88, 97, 140, 200]) &
             .member(E, [controlled, noncontrolled]) & h([V, A, B, 97, 97], H) &
             .findall(RU, calculate_risk(T, V, H, E, unknown, RU, _, _), LU) &
             .findall(RB, calculate_risk(T, V, H, E, bad, RB, _, _), LB) &
             (LU == [] | LU \== LB),
             Diff);
    if (Diff == []) { !ok("env unknown scores exactly as bad (all biomarkers, histories, environments)", true) }
    else { .length(Diff, N); .nth(0, Diff, Ex); !ok("env unknown scores exactly as bad (all biomarkers, histories, environments)", failures(N, Ex)) }.

// Totality: the risk must be computable for every alerting value, any two
// previous readings (the trend rules look at the last three) and every
// ambient status. Indeterminate trends are counted, not failures.
+!t_risk_total_spo2
<-  Vals = [70, 80, 84, 84.9, 85, 86, 88, 89, 89.9];
    Prev = [70, 80, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 99, 100];
    !totality(spo2, Vals, Prev).

+!t_risk_total_hr
<-  Vals = [25, 34, 35, 38, 39.9, 130.1, 131, 140, 150, 151, 170, 200];
    Prev = [25, 30, 35, 38, 40, 45, 50, 55, 60, 70, 80, 90, 100, 105, 110, 115, 120, 125, 130, 135, 140, 145, 150, 155, 160, 180];
    !totality(hr, Vals, Prev).

+!t_risk_total_glucose
<-  Vals = [25, 39, 40, 45, 53.9, 180.1, 190, 220, 250, 251, 300, 400, 401, 500];
    Prev = [25, 35, 40, 50, 54, 60, 70, 80, 90, 100, 120, 150, 160, 170, 180, 190, 200, 230, 250, 260, 300, 350, 400, 450];
    !totality(glucose, Vals, Prev).

+!totality(Type, Vals, Prev)
<-  .findall(f(V, A, B, E),
             .member(V, Vals) & .member(A, Prev) & .member(B, Prev) & .member(E, [good, bad, unknown]) &
             h([V, A, B, 97, 97], H) &
             not calculate_risk(Type, V, H, controlled, E, _, _, _),
             Fails);
    .findall(1,
             .member(V, Vals) & .member(A, Prev) & .member(B, Prev) &
             h([V, A, B, 97, 97], H) &
             calculate_risk(Type, V, H, controlled, good, _, indeterminate, _),
             Ind);
    .length(Vals, NV); .length(Prev, NP);
    N = NV * NP * NP * 3;
    .length(Ind, NI);
    .concat("risk computable for every ", Type, " alerting value, history and ambient status", Name);
    if (Fails == []) {
        .print("[TEST]   ", Type, ": ", N, " combinations, ", NI, " (x3) with indeterminate trend");
        !ok(Name, true)
    } else {
        .length(Fails, NF);
        .nth(0, Fails, Ex);
        !ok(Name, failures(NF, example(Ex)))
    }.

+!t_deviation_total
<-  .findall(V, .range(I, 0, 100) & V = 50 + I * 0.5, SpO2Vals);
    .findall(V, .range(I, 0, 280) & V = 20 + I, HrVals);
    .findall(V, .range(I, 0, 580) & V = 20 + I, GluVals);
    .findall(spo2(V), .member(V, SpO2Vals) & not deviation_score(spo2, V, _), F1);
    .findall(hr(V), .member(V, HrVals) & not deviation_score(hr, V, _), F2);
    .findall(glucose(V), .member(V, GluVals) & not deviation_score(glucose, V, _), F3);
    .concat(F1, F2, F3, F);
    if (F == []) { !ok("deviation_score total over the physiological ranges", true) }
    else { !ok("deviation_score total over the physiological ranges", F) }.

+!t_risk_action_order
<-  ?risk_action(0.9, A); ?risk_action(0.7, B); ?risk_action(0.4, C); ?risk_action(0.1, D);
    if (A == critical & B == urgent & C == warning & D == monitor) {
        !ok("risk_action: first matching clause in source order", true)
    } else {
        !ok("risk_action: first matching clause in source order", got(A, B, C, D))
    }.

+!t_alert_tier
<-  ?alert_tier(spo2, 84, T1); ?alert_tier(spo2, 88, T2);
    ?alert_tier(hr, 30, T3); ?alert_tier(hr, 160, T4); ?alert_tier(hr, 135, T5);
    if (T1 == 2 & T2 == 1 & T3 == 2 & T4 == 2 & T5 == 1) {
        !ok("alert_tier: critical = 2, low/high = 1", true)
    } else {
        !ok("alert_tier: critical = 2, low/high = 1", got(T1, T2, T3, T4, T5))
    }.

+!t_trend_priority
<-  !check_trend(spo2, [88, 93, 95, 97, 97], 1, "rapid worsening before gradual");
    !check_trend(spo2, [87, 88, 89, 90, 90], 0.75, "gradual worsening before stable");
    !check_trend(spo2, [88, 87, 87, 87, 87], 0.25, "improvement before abnormal stable");
    !check_trend(hr, [30, 50, 59, 70, 70], 1, "HR rapid worsening before gradual");
    !check_trend(hr, [30, 35, 38, 40, 40], 0.75, "HR gradual worsening before stable");
    !check_trend(hr, [35, 30, 30, 30, 30], 0.25, "HR improvement before abnormal stable");
    !check_trend(glucose, [30, 54, 60, 70, 70], 1, "glucose rapid worsening before gradual");
    !check_trend(glucose, [50, 54, 60, 70, 70], 0.75, "glucose gradual worsening before stable");
    !check_trend(glucose, [54, 50, 30, 30, 30], 0.25, "glucose improvement before abnormal stable");
    !check_trend(glucose, [80, 85, 89, 100, 100], 0.75, "glucose worsening before normal stable");
    !check_trend(glucose, [80, 79, 30, 30, 30], 0.25, "glucose improvement before normal stable");
    !check_trend(spo2, [88, 91, 90, 97, 97], none, "unclassified trend stays indeterminate");
    !check_trend(spo2, [88, 91, 92, 97, 97], 0.75, "SpO2 drop of exactly 3 is gradual");
    !check_trend(spo2, [88, 91.1, 92, 97, 97], 1, "SpO2 drop over 3 is rapid");
    !check_trend(hr, [30, 45, 50, 60, 60], 0.75, "HR drop of exactly 15 is gradual");
    !check_trend(hr, [30, 45.1, 50, 60, 60], 1, "HR drop over 15 is rapid");
    !check_trend(glucose, [50, 70, 80, 90, 90], 0.75, "glucose drop of exactly 20 is gradual");
    !check_trend(glucose, [50, 70.1, 80, 90, 90], 1, "glucose drop over 20 is rapid");
    ?h([88, 93, 95, 97, 97], RiskHistory);
    .findall(R, calculate_risk(spo2, 88, RiskHistory, controlled, bad, R, available, available), Risks);
    if (Risks = [SelectedRisk] & near(SelectedRisk, 0.6229)) {
        !ok("overlapping SpO2 trends yield exactly one risk score", true)
    } else {
        !ok("overlapping SpO2 trends yield exactly one risk score", Risks)
    }.

+!check_trend(Type, Values, Expected, Name)
<-  ?h(Values, History);
    .findall(T, trend_score(Type, History, T), Actual);
    if ((Expected == none & Actual == []) | Actual == [Expected]) {
        !ok(Name, true)
    } else {
        !ok(Name, got(Actual, expected(Expected)))
    }.

+!t_trend_unique
<-  !check_unique_grid(spo2, [80, 84, 85, 87, 88, 89, 90, 91, 92, 93, 94, 95, 97, 100]);
    !check_unique_grid(hr, [30, 35, 38, 40, 50, 59, 60, 61, 70, 99, 100, 101, 110, 130, 140, 150, 160, 180]);
    !check_unique_grid(glucose, [30, 40, 50, 54, 60, 70, 79, 80, 85, 89, 90, 100, 159, 160, 161, 170, 180, 190, 200, 220, 260, 400, 420]);
    -thr(glucose, high, 180);
    +thr(glucose, high, 200);
    !check_unique_grid(glucose, [30, 40, 50, 54, 60, 70, 79, 80, 85, 89, 90, 100, 179, 180, 181, 190, 200, 210, 220, 260, 400, 420]);
    -thr(glucose, high, 200);
    +thr(glucose, high, 180).

+!check_unique_grid(Type, Values)
<-  .findall(bad(V, A, B, Selected),
        .member(V, Values) & .member(A, Values) & .member(B, Values) &
        h([V, A, B, B, B], History) &
        .findall(Candidate, trend_candidate(Type, History, Candidate), Candidates) &
        .findall(Score, trend_score(Type, History, Score), Selected) &
        .length(Candidates, CandidateCount) & .length(Selected, SelectedCount) &
        ((CandidateCount > 0 & SelectedCount \== 1) | (CandidateCount == 0 & SelectedCount \== 0)),
        Errors);
    .concat("unique trend selection for ", Type, Name);
    if (Errors == []) { !ok(Name, true) }
    else { .nth(0, Errors, Example); !ok(Name, Example) };
    .findall(changed(V, A, B, First, Chosen),
        .member(V, Values) & .member(A, Values) & .member(B, Values) &
        h([V, A, B, B, B], History) &
        .findall(Candidate, trend_candidate(Type, History, Candidate), [First | _]) &
        trend_score(Type, History, Chosen) & First \== Chosen, Changes);
    .concat("priority preserves previous first candidate for ", Type, PreviousName);
    if (Changes == []) { !ok(PreviousName, true) }
    else { .nth(0, Changes, Change); !ok(PreviousName, Change) }.

// Home ambient status: bad if any sensor is beyond its threshold (boundaries are
// not beyond), unknown if any sensor has no current reading.
+!t_home_ambient
<-  !amb([r(pm25, 12), r(humidity, 55), r(co2, 650), r(temperature, 22)], [], good, "all four current and normal -> good");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 1000), r(temperature, 22)], [], good, "co2 = 1000 (boundary) -> good");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 1001), r(temperature, 22)], [], bad, "co2 = 1001 -> bad");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 650), r(temperature, 18)], [], good, "temperature = 18 (boundary) -> good");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 650), r(temperature, 17.9)], [], bad, "temperature = 17.9 -> bad");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 650), r(temperature, 26)], [], good, "temperature = 26 (boundary) -> good");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 650), r(temperature, 26.1)], [], bad, "temperature = 26.1 -> bad");
    !amb([r(pm25, 36), r(humidity, 55), r(co2, 650), r(temperature, 22)], [], bad, "pm25 = 36 -> bad");
    !amb([r(pm25, 12), r(humidity, 55), r(temperature, 22)], [], unknown, "co2 never received -> unknown");
    !amb([r(pm25, 12), r(humidity, 55), r(co2, 1500), r(temperature, 22)], [co2], unknown, "co2 lost (even if its last value was bad) -> unknown").

+!amb(Readings, Lost, Expected, Name)
<-  .abolish(last_ambient(_, _, _)); .abolish(ambient_lost(_));
    for (.member(r(T, V), Readings)) { +last_ambient(T, V, 1) };
    for (.member(T, Lost)) { +ambient_lost(T) };
    !recompute_env_status;
    ?env_status(S);
    .concat("home ambient: ", Name, N);
    if (S == Expected) { !ok(N, true) } else { !ok(N, got(S)) }.
