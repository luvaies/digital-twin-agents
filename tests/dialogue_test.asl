// ============================================================================
// Dialogue with the 112 on behalf of the patient (phase M)
// ============================================================================
// Real emergency_coordinator (tests/dialogue_coordinator.asl only shortens the
// 112 cooldown) and real artifacts, no monitoring agents. The probe plays the
// monitoring agent (alerts, readings, outcomes) and the dispatcher of the
// emergency centre stub (dispatcher_query*). It reads the answers the stub
// heard with get_answers (stub inspection; no production agent uses it).
//   1. a query before any 112 call is dropped by the stub; no answer;
//   2. the refusal and unknown rows: unknown request, unverified sender,
//      not authorised, consciousness (unknown);
//   3. current_value and location with a stored reading; without one, unknown;
//   4. previous_episodes: no episode (store read), one unresolved episode, and
//      episodes with different outcomes;
//   5. after a second 112 call for the same biomarker, a query with the request
//      id of the first call is refused as unknown_request (D5);
//   6. queries change neither alert_record, last_call nor request_episode, and
//      cause no external call.
// ============================================================================

passed(0).
failed(0).
seen(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    focusWhenAvailable("emer_api")[wsp("wks")];
    .wait(1500);
    !t_no_call;
    !t_rows;
    !t_readings;
    !t_episodes;
    !t_isolation;
    !t_replaced_call;
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

// 1. no 112 call yet
+!t_no_call
<-  dispatcher_query(current_value)[artifact_name("emer_api"), wsp("wks")];
    .wait(700);
    get_answers(L)[artifact_name("emer_api"), wsp("wks")];
    .length(L, N);
    if (N == 0) { !ok("query before any 112 call: dropped by the stub, no answer", true) }
    else { !ok("query before any 112 call: dropped by the stub, no answer", L) }.

// 2. a critical SpO2 alert opens a 112 call (dispatcher_1); then the four rows
+!t_rows
<-  Now = system.time;
    update_record(spo2, 83.0, 90.0, 6.0, Now, "controlled")[artifact_name("store"), wsp("wks")];
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 1), "patient_001", spo2, 83.0, controlled, 0.95, [], 0.7, urgent, good));
    .wait(1200);
    if (alert_status(alert(controlled_env_agent, 1), completed(call_112, _))[source(emergency)]) {
        !ok("setup: critical SpO2 alert -> call_112", true)
    } else {
        .findall(S, alert_status(alert(controlled_env_agent, 1), S)[source(emergency)], LS);
        !ok("setup: critical SpO2 alert -> call_112", LS)
    };
    dispatcher_query_as("alert(nobody,0)", "dispatcher_1", current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 1: unknown request (first query id is q1: the dropped query took no id)",
            "q1", "refused", "unknown_request", "none", "dta");
    dispatcher_query_wrong_dispatcher(current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 2: unverified sender (dispatcher_x)", "q2", "refused", "unverified_sender", "none", "dta");
    dispatcher_query(home_address)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 3: home_address not authorised", "q3", "refused", "not_authorised", "none", "dta_for(patient_001)");
    dispatcher_query(consciousness)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 7: consciousness authorised but unknown (D3)", "q4", "unknown", "no_data", "none", "dta_for(patient_001)").

// 3. latest reading; then an HR call without any stored HR reading
+!t_readings
<-  dispatcher_query(current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 4: current_value from the stored reading", "q5", "answered", "83.00", "latest_reading", "dta_for(patient_001)");
    dispatcher_query(location)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 5: location from the stored reading", "q6", "answered", "controlled", "latest_reading", "dta_for(patient_001)");
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 2), "patient_001", hr, 30.0, controlled, 0.95, [], 0.7, urgent, good));
    .wait(1200);
    dispatcher_query(current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 7: current_value without a stored reading is unknown", "q7", "unknown", "no_data", "none", "dta_for(patient_001)");
    dispatcher_query(location)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 7: location without a stored reading is unknown", "q8", "unknown", "no_data", "none", "dta_for(patient_001)").

// 4. episode counts
+!t_episodes
<-  get_episode_summary("patient_001", "glucose", G)[artifact_name("store"), wsp("wks")];
    if (G == [0, 0, 0, 0, 0]) { !ok("get_episode_summary with no episode: [0,0,0,0,0]", true) }
    else { !ok("get_episode_summary with no episode: [0,0,0,0,0]", G) };
    dispatcher_query(previous_episodes)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 6: one HR episode, acknowledged only (unresolved)", "q9", "answered",
            "total=1;improved=0;worsened=0;stable=0;unresolved=1", "history", "dta_for(patient_001)");
    // SpO2 episodes with different outcomes: 1 (112) improved, 3 (doctor)
    // worsened, 4 (family, doctor cooldown) stable, 5 (family) acknowledged only
    ?alert_status(alert(controlled_env_agent, 1), completed(_, E1))[source(emergency)];
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 3), "patient_001", spo2, 88.0, controlled, 0.95, [], 0.59, urgent, good));
    .wait(1000);
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 4), "patient_001", spo2, 88.0, controlled, 0.95, [], 0.59, urgent, good));
    .wait(1000);
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 5), "patient_001", spo2, 89.0, controlled, 0.95, [], 0.59, urgent, good));
    .wait(1000);
    ?alert_status(alert(controlled_env_agent, 3), completed(_, E3))[source(emergency)];
    ?alert_status(alert(controlled_env_agent, 4), completed(_, E4))[source(emergency)];
    .send(emergency, tell, episode_outcome(E1, improved));
    .send(emergency, tell, episode_outcome(E3, worsened));
    .send(emergency, tell, episode_outcome(E4, stable));
    .wait(800);
    dispatcher_query_as("alert(controlled_env_agent,1)", "dispatcher_1", previous_episodes)[artifact_name("emer_api"), wsp("wks")];
    !expect("row 6: SpO2 episodes with different outcomes (call 1, dispatcher_1)", "q10", "answered",
            "total=4;improved=1;worsened=1;stable=1;unresolved=1", "history", "dta_for(patient_001)").

// 6. isolation: same coordination state and no API call after a burst of queries
+!t_isolation
<-  !state(B);
    ?acks(e112, A1); ?acks(doctor, A2); ?acks(family, A3);
    dispatcher_query(current_value)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query(location)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query(previous_episodes)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query(consciousness)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query(home_address)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query_wrong_dispatcher(current_value)[artifact_name("emer_api"), wsp("wks")];
    dispatcher_query_as("alert(nobody,0)", "dispatcher_1", current_value)[artifact_name("emer_api"), wsp("wks")];
    .wait(1500);
    !state(Af);
    ?acks(e112, B1); ?acks(doctor, B2); ?acks(family, B3);
    get_answers(L)[artifact_name("emer_api"), wsp("wks")];
    .length(L, N);
    -seen(_); +seen(N);
    if (B == Af & A1 == B1 & A2 == B2 & A3 == B3 & N == 17) {
        !ok("7 queries: 7 answers; alert_record, last_call, request_episode unchanged; no API call", true)
    } else {
        !ok("7 queries: 7 answers; alert_record, last_call, request_episode unchanged; no API call",
            got(before(B), after(Af), acks(A1, A2, A3, B1, B2, B3), answers(N)))
    }.

+!state(s(NR, NL, NE))
<-  .send(emergency, askAll, alert_record(_, _), R, 2000);
    .send(emergency, askAll, last_call(_, _, _), C, 2000);
    .send(emergency, askAll, request_episode(_, _), E, 2000);
    .length(R, NR); .length(C, NL); .length(E, NE).

// 5. D5: a second 112 call for SpO2 (cooldown 3 s in this test) replaces the first
+!t_replaced_call
<-  .wait(3000);
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 6), "patient_001", spo2, 83.0, controlled, 0.95, [], 0.7, urgent, good));
    .wait(1200);
    if (alert_status(alert(controlled_env_agent, 6), completed(call_112, _))[source(emergency)]) {
        !ok("setup: second SpO2 112 call", true)
    } else {
        .findall(S, alert_status(alert(controlled_env_agent, 6), S)[source(emergency)], LS);
        !ok("setup: second SpO2 112 call", LS)
    };
    dispatcher_query_as("alert(controlled_env_agent,1)", "dispatcher_1", current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("D5: query on the replaced first call is refused as unknown_request", "q18", "refused",
            "unknown_request", "none", "dta");
    dispatcher_query(current_value)[artifact_name("emer_api"), wsp("wks")];
    !expect("D5: the new call (dispatcher_3) is answered", "q19", "answered", "83.00", "latest_reading",
            "dta_for(patient_001)").

// The next answer heard by the stub must be exactly this one.
+!expect(Name, QId, Status, Value, Source, Speaker)
<-  .wait(600);
    get_answers(L)[artifact_name("emer_api"), wsp("wks")];
    .length(L, N);
    ?seen(N0);
    -seen(N0); +seen(N);
    if (N == N0 + 1) {
        .nth(N0, L, A);
        if (A = [_, QId, _, Status, Value, Source, Speaker]) { !ok(Name, true) } else { !ok(Name, A) }
    } else {
        !ok(Name, answers(N0, N, L))
    }.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

acks(doctor, 0). acks(e112, 0). acks(family, 0).
+alert_status(_, _) <- true.
+doctor_ack(_, _) <- !count_ack(doctor).
+emergency_ack(_, _) <- !count_ack(e112).
+family_ack(_, _) <- !count_ack(family).
@count_ack[atomic]
+!count_ack(K) <- ?acks(K, N); -acks(K, N); N1 = N + 1; +acks(K, N1).
+!intensify_monitoring(_) <- true.
