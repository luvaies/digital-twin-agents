// End-to-end transition checks with the real monitors, manager and artifacts.
passed(0).
failed(0).
emergency_acks(0).
family_acks(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    focusWhenAvailable("env")[wsp("wks")];
    focusWhenAvailable("home")[wsp("wks")];
    focusWhenAvailable("non_ctrl_env")[wsp("wks")];
    focusWhenAvailable("store")[wsp("wks")];
    focusWhenAvailable("emer_api")[wsp("wks")];
    .wait(2000);

    // An invalid destination must not change the manager, monitors or sensor range.
    .send(environment_manager, achieve, force_transition(invalid));
    .wait(500);
    !check_context(controlled, 0);
    .send(environment_manager, achieve, transition(invalid));
    .send(environment_manager, achieve, force_transition(_));
    .wait(500);
    !check_context(controlled, 0);
    if (home_sensor_status(co2, waiting) & noncontrolled_sensor_status(pollution, out_of_range)) {
        !ok("invalid destination leaves home sensors in range", true)
    } else {
        !ok("invalid destination leaves home sensors in range", wrong_sensor_range)
    };
    push_reading(spo2, 83.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(controlled_env_agent, askOne, alert_open(spo2, 2), AlertHome, 2000);
    ?emergency_acks(CallsHome);
    .findall(record(T, V, M, N, Ts, E), record(T, V, M, N, Ts, E), RecordsHome);
    if (AlertHome = alert_open(spo2, 2)[source(controlled_env_agent)] & CallsHome == 1 &
        record("spo2", 83, _, _, _, "controlled")) {
        !ok("controlled monitor processes and dispatches critical reading after rejection", true)
    } else {
        !ok("controlled monitor processes and dispatches critical reading after rejection",
            got(AlertHome, CallsHome, RecordsHome))
    };

    // Recovery closes the first alert before checking the other environment.
    push_reading(spo2, 97.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(500);
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1500);
    !check_context(noncontrolled, 1);
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(300);
    !check_context(noncontrolled, 1);
    if (home_sensor_status(co2, out_of_range) & noncontrolled_sensor_status(pollution, waiting)) {
        !ok("valid transition changes sensor range", true)
    } else {
        !ok("valid transition changes sensor range", wrong_sensor_range)
    };

    .send(environment_manager, achieve, force_transition(unknown));
    .wait(500);
    !check_context(noncontrolled, 1);
    if (home_sensor_status(co2, out_of_range) & noncontrolled_sensor_status(pollution, waiting)) {
        !ok("invalid destination leaves outdoor sensors in range", true)
    } else {
        !ok("invalid destination leaves outdoor sensors in range", wrong_sensor_range)
    };
    push_reading(spo2, 83.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    push_reading(spo2, 83.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(non_controlled_env_agent, askOne, alert_open(spo2, 2), AlertOutside, 2000);
    ?family_acks(CallsOutside);
    .findall(record(T, V, M, N, Ts, E), record(T, V, M, N, Ts, E), RecordsOutside);
    if (AlertOutside = alert_open(spo2, 2)[source(non_controlled_env_agent)] &
        CallsOutside == 1 & record("spo2", 83, _, _, _, "noncontrolled")) {
        !ok("outdoor monitor processes and dispatches critical readings after rejection", true)
    } else {
        !ok("outdoor monitor processes and dispatches critical readings after rejection",
            got(AlertOutside, CallsOutside, RecordsOutside))
    };
    .send(environment_manager, achieve, force_transition(controlled));
    .wait(1500);
    !check_context(controlled, 2);
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

+!check_context(Expected, Seq)
<-  .send(environment_manager, askOne, environment_state(_), Manager, 2000);
    .send(environment_manager, askOne, transition_seq(_), Sequence, 2000);
    .send(controlled_env_agent, askOne, environment(_), Home, 2000);
    .send(non_controlled_env_agent, askOne, environment(_), Outside, 2000);
    if (Manager = environment_state(Expected)[source(environment_manager)] &
        Sequence = transition_seq(Seq)[source(environment_manager)] &
        Home = environment(Expected)[source(controlled_env_agent)] &
        Outside = environment(Expected)[source(non_controlled_env_agent)]) {
        !ok("manager and monitors retain expected context and transition sequence", true)
    } else {
        !ok("manager and monitors retain expected context and transition sequence",
            got(Expected, Seq, Manager, Sequence, Home, Outside))
    }.

-!run
<-  .print("[TEST] FAIL context transition test aborted");
    ?passed(P); ?failed(F);
    F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

@count_emergency_ack[atomic]
+emergency_ack(_, _) <- ?emergency_acks(N); -emergency_acks(N); N1 = N + 1; +emergency_acks(N1).
@count_family_ack[atomic]
+family_ack(_, _) <- ?family_acks(N); -family_acks(N); N1 = N + 1; +family_acks(N1).
