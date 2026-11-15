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
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), Before, 2000);
    if (Before = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)]) {
        !ok("original alert is open before rapid transitions", true)
    } else {
        !ok("original alert is open before rapid transitions", Before)
    };
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1000);
    .send(environment_manager, achieve, force_transition(controlled));
    .wait(1000);
    .send(environment_manager, askOne, environment_state(controlled), Manager, 2000);
    .send(controlled_env_agent, askOne, active_here, ActiveHome, 2000);
    .send(non_controlled_env_agent, askOne, active_here, ActiveOutside, 2000);
    if (Manager = environment_state(controlled)[source(environment_manager)] &
        ActiveHome = active_here[source(controlled_env_agent)] & ActiveOutside == false) {
        !ok("return transition leaves only the controlled monitor active", true)
    } else {
        !ok("return transition leaves only the controlled monitor active", got(Manager, ActiveHome, ActiveOutside))
    };
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), EarlyRef, 2000);
    .send(controlled_env_agent, askOne, followup(spo2, _, _), EarlyFollowup, 2000);
    if (EarlyRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)] &
        EarlyFollowup = followup(spo2, _, _)[source(controlled_env_agent)]) {
        !ok("rapid return preserves original alert and follow-up", true)
    } else {
        !ok("rapid return preserves original alert and follow-up", got(EarlyRef, EarlyFollowup))
    };
    .wait(6000);
    .send(controlled_env_agent, askOne, active_here, AfterHome, 2000);
    .send(non_controlled_env_agent, askOne, active_here, AfterOutside, 2000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), AfterRef, 2000);
    if (AfterHome = active_here[source(controlled_env_agent)] & AfterOutside == false) {
        !ok("late first transition does not reactivate the outdoor monitor", true)
    } else {
        !ok("late first transition does not reactivate the outdoor monitor", got(AfterHome, AfterOutside))
    };
    if (AfterRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)]) {
        !ok("original alert survives the late first transition", true)
    } else {
        !ok("original alert survives the late first transition", AfterRef)
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL rapid transition test aborted");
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
