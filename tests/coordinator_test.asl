// ============================================================================
// Coordinator contract tests (real emergency_coordinator + real artifacts)
// ============================================================================
// The probe plays the role of a monitoring agent and checks:
//   1. a repeated alert id (retry) is triaged once and the same result resent;
//   2. RiskScore = unavailable never raises the severity: thresholds decide;
//   3. an alert below every coordinator threshold with unavailable risk is a
//      warning (family), not critical;
//   4. two alerts of the same biomarker sent together get distinct episodes;
//   5. outcomes delivered out of order land on their own episode, and a late
//      retry of the first alert neither calls again nor overwrites its outcome;
//   6. an outcome for a non-existent episode is reported as an error and the
//      coordinator keeps triaging.
// It counts the acknowledgements of the emergency API (one per real call).
// ============================================================================

passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    focusWhenAvailable("emer_api")[wsp("wks")];
    .wait(1500);
    // 1. same id twice
    Msg1 = handle_emergency(alert(controlled_env_agent, 1), "patient_001", spo2, 88.0, controlled, 0.8, [], 0.5935, warning, good);
    .send(emergency, achieve, Msg1);
    .wait(1000);
    .send(emergency, achieve, Msg1);
    .wait(1000);
    .count(alert_status(alert(controlled_env_agent, 1), completed(_, _))[source(emergency)], NC1);
    ?acks(doctor, ND);
    .findall(A, alert_status(alert(controlled_env_agent, 1), completed(A, _))[source(emergency)], Acts1);
    if (NC1 >= 1 & ND == 1 & Acts1 = [call_doctor | _]) {
        !ok("repeated alert id: one doctor call, completed(call_doctor, _) resent", true)
    } else {
        !ok("repeated alert id: one doctor call, completed(call_doctor, _) resent", got(NC1, ND, Acts1))
    };
    // 2. critical value, risk unavailable, ambient unknown -> threshold critical -> 112
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 2), "patient_001", spo2, 84.0, controlled, 0.8, [], unavailable, unavailable, unknown));
    .wait(1000);
    if (alert_status(alert(controlled_env_agent, 2), completed(call_112, _))[source(emergency)]) {
        !ok("risk unavailable + critical threshold -> call_112", true)
    } else {
        .findall(S, alert_status(alert(controlled_env_agent, 2), S)[source(emergency)], L2);
        !ok("risk unavailable + critical threshold -> call_112", L2)
    };
    // 3. glucose 190 (above the agent threshold, below every coordinator threshold)
    .send(emergency, achieve, handle_emergency(alert(controlled_env_agent, 3), "patient_001", glucose, 190.0, controlled, 0.8, [], unavailable, unavailable, good));
    .wait(1000);
    if (alert_status(alert(controlled_env_agent, 3), completed(notify_family, _))[source(emergency)]) {
        !ok("risk unavailable never raises the severity (glucose 190 -> warning, family)", true)
    } else {
        .findall(S, alert_status(alert(controlled_env_agent, 3), S)[source(emergency)], L3);
        !ok("risk unavailable never raises the severity (glucose 190 -> warning, family)", L3)
    };
    !t_concurrent_same_biomarker;
    !t_memory_growth;
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

// 4-6. Episode correlation (C1). The doctor and 112 cooldowns are active after
// tests 1 and 2, so both alerts end in a family notification; what matters is
// that each reply carries its own episode.
+!t_concurrent_same_biomarker
<-  A10 = alert(controlled_env_agent, 10); A11 = alert(controlled_env_agent, 11);
    .send(emergency, achieve, handle_emergency(A10, "patient_001", spo2, 88.0, controlled, 0.8, [], 0.5935, warning, good));
    .send(emergency, achieve, handle_emergency(A11, "patient_001", spo2, 84.0, controlled, 0.8, [], 0.8, critical, good));
    .wait(1500);
    if (alert_status(A10, completed(_, E10))[source(emergency)] & alert_status(A11, completed(_, E11))[source(emergency)]
        & .number(E10) & .number(E11) & E10 \== E11) {
        !ok("two alerts of the same biomarker sent together: distinct episodes", true);
        // 5. outcomes out of order, then a late retry of A10
        .send(emergency, tell, episode_outcome(E11, worsened));
        .send(emergency, tell, episode_outcome(E10, improved));
        .wait(800);
        ?acks(family, NF0);
        .send(emergency, achieve, handle_emergency(A10, "patient_001", spo2, 88.0, controlled, 0.8, [], 0.5935, warning, good));
        .wait(1000);
        ?acks(family, NF1);
        query_similar_cases("patient_001", "spo2", 86.0, "controlled", "good", 50, Cases)[artifact_name("store"), wsp("wks")];
        .findall(O10, .member([E10, _, O10 | _], Cases), Out10);
        .findall(O11, .member([E11, _, O11 | _], Cases), Out11);
        if (Out10 == ["improved"] & Out11 == ["worsened"] & NF1 == NF0) {
            !ok("outcomes out of order land on their own episode; late retry: no new call, outcome kept", true)
        } else {
            !ok("outcomes out of order land on their own episode; late retry: no new call, outcome kept",
                got(e10(E10, Out10), e11(E11, Out11), family_acks(NF0, NF1)))
        }
    } else {
        .findall(S, alert_status(A10, S)[source(emergency)], L10);
        .findall(S, alert_status(A11, S)[source(emergency)], L11);
        !ok("two alerts of the same biomarker sent together: distinct episodes", got(L10, L11))
    };
    // 6. outcome for an episode that does not exist
    .send(emergency, tell, episode_outcome(999, improved));
    .wait(500);
    A12 = alert(controlled_env_agent, 12);
    .send(emergency, achieve, handle_emergency(A12, "patient_001", glucose, 190.0, controlled, 0.8, [], unavailable, unavailable, good));
    .wait(1000);
    if (alert_status(A12, completed(_, E12))[source(emergency)] & .number(E12)) {
        !ok("outcome for a non-existent episode: coordinator keeps triaging", true)
    } else {
        .findall(S, alert_status(A12, S)[source(emergency)], L12);
        !ok("outcome for a non-existent episode: coordinator keeps triaging", L12)
    }.

-!run
<-  .print("[TEST] FAIL coordinator test aborted");
    ?passed(P); ?failed(F);
    F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

// Replies are kept as beliefs. API acks are signals (events, not beliefs),
// so they are counted.
acks(doctor, 0). acks(e112, 0). acks(family, 0).
+alert_status(_, _) <- true.
+doctor_ack(_, _) <- !count_ack(doctor).
+emergency_ack(_, _) <- !count_ack(e112).
+family_ack(_, _) <- !count_ack(family).
@count_ack[atomic]
+!count_ack(K) <- ?acks(K, N); -acks(K, N); N1 = N + 1; +acks(K, N1).
+!intensify_monitoring(_) <- true.


// 7. Coordination memory: one alert_record per distinct alert id (6 here:
// 1, 2, 3, 10, 11, 12; the retries of 1 and 10 add none). The other entries
// are printed to document their growth.
+!t_memory_growth
<-  .send(emergency, askAll, alert_record(_, _), R, 2000);
    .send(emergency, askAll, request_episode(_, _), E, 2000);
    .send(emergency, askAll, last_call(_, _, _), L, 2000);
    .send(emergency, askAll, episode_of(_, _), O, 2000);
    .length(R, NR); .length(E, NE); .length(L, NL); .length(O, NO);
    .print("[TEST] coordinator memory after 8 messages / 6 alert ids: alert_record=", NR,
           " request_episode=", NE, " last_call=", NL, " episode_of=", NO);
    if (NR == 6) { !ok("one alert_record per distinct alert id (retries add none)", true) }
    else { !ok("one alert_record per distinct alert id (retries add none)", NR) }.
