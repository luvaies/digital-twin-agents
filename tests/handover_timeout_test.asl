// Tests a delayed hand-over against the production manager and monitors.
// The controlled monitor's test wrapper delays the first hand_over event only.
passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB);
    .send(controlled_env_agent, achieve, install_handover_delay);
    .wait(300);
    .send(controlled_env_agent, askOne, handover_delay_installed, Installed, 2000);
    if (Installed = handover_delay_installed[source(controlled_env_agent)]) {
        !ok("fault injection installed", true)
    } else {
        !ok("fault injection installed", Installed)
    };
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), BeforeRef, 2000);
    .send(controlled_env_agent, askOne, followup(spo2, _, _), BeforeFollowup, 2000);
    .send(controlled_env_agent, askOne, history(spo2, _), BeforeHistory, 2000);
    if (BeforeRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)] &
        BeforeFollowup = followup(spo2, _, _)[source(controlled_env_agent)] &
        BeforeHistory = history(spo2, [reading(88, _, _, _) | _])[source(controlled_env_agent)]) {
        !ok("original monitor has open alert, follow-up and reading history", true)
    } else {
        !ok("original monitor has open alert, follow-up and reading history", got(BeforeRef, BeforeFollowup, BeforeHistory))
    };
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(5800);
    .send(environment_manager, askOne, environment_state(noncontrolled), Manager, 2000);
    .send(controlled_env_agent, askOne, active_here, ActiveHome, 2000);
    .send(non_controlled_env_agent, askOne, active_here, ActiveOutside, 2000);
    if (Manager = environment_state(noncontrolled)[source(environment_manager)] &
        ActiveHome == false & ActiveOutside = active_here[source(non_controlled_env_agent)]) {
        !ok("exactly the destination monitor is active after timeout", true)
    } else {
        !ok("exactly the destination monitor is active after timeout", got(Manager, ActiveHome, ActiveOutside))
    };
    push_reading(hr, 75.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    .send(controlled_env_agent, askOne, last_value(hr, 75, _, _, _, controlled), ReadHome, 2000);
    .send(non_controlled_env_agent, askOne, last_value(hr, 75, _, _, _, noncontrolled), ReadOutside, 2000);
    if (ReadHome == false & ReadOutside = last_value(hr, 75, _, _, _, noncontrolled)[source(non_controlled_env_agent)]) {
        !ok("reading during timeout is processed only by destination monitor", true)
    } else {
        !ok("reading during timeout is processed only by destination monitor", got(ReadHome, ReadOutside))
    };
    .wait(1500);
    .send(controlled_env_agent, askOne, environment(noncontrolled), HomeUpdated, 2000);
    .send(non_controlled_env_agent, askOne, last_handover_seq(1), Seq, 2000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), AfterRef, 2000);
    .send(non_controlled_env_agent, askOne, followup(spo2, _, _), AfterFollowup, 2000);
    .send(non_controlled_env_agent, askOne, history(spo2, _), AfterHistory, 2000);
    if (HomeUpdated = environment(noncontrolled)[source(controlled_env_agent)] &
        Seq = last_handover_seq(1)[source(non_controlled_env_agent)]) {
        !ok("delayed production hand-over reached destination after fallback", true)
    } else {
        !ok("delayed production hand-over reached destination after fallback", got(HomeUpdated, Seq))
    };
    if (AfterRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)] &
        AfterFollowup = followup(spo2, _, _)[source(non_controlled_env_agent)] &
        AfterHistory = history(spo2, [reading(88, _, _, _) | _])[source(non_controlled_env_agent)]) {
        !ok("delayed hand-over preserves alert, follow-up and history", true)
    } else {
        !ok("delayed hand-over preserves alert, follow-up and history", got(AfterRef, AfterFollowup, AfterHistory))
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL handover timeout test aborted");
    ?passed(P); ?failed(F); F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

// Alert ids start at each monitor's start time in ms (alert_id_base/1 in
// common_monitoring.asl): the K-th alert of a monitor is alert(Agent, Base + K).
+!load_alert_bases
<-  !load_alert_base(controlled_env_agent);
    !load_alert_base(non_controlled_env_agent).
+!load_alert_base(A)
<-  .send(A, askOne, alert_id_base(_), Ans, 2000);
    if (Ans = alert_id_base(B)[source(A)]) { +alert_base(A, B) }.
-!load_alert_base(_) <- true.   // monitor deliberately absent in this test
