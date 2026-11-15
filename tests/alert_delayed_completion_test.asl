passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(500);
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(3500);
    .send(controlled_env_agent, askOne, alert_pending(alert(controlled_env_agent, CB + 1), _, _, _, _), Pending, 2000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), Ref, 2000);
    .send(non_controlled_env_agent, askOne, followup(spo2, test_episode, 0), Followup, 2000);
    if (Pending == false & Ref = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)] &
        Followup = followup(spo2, test_episode, 0)[source(non_controlled_env_agent)]) {
        !ok("completion after handover transfers episode follow-up to active monitor", true)
    } else {
        !ok("completion after handover transfers episode follow-up to active monitor", got(Pending, Ref, Followup))
    };
    push_reading(spo2, 97.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(non_controlled_env_agent, askOne, alert_open(spo2, _), Open, 2000);
    .send(emergency, askOne, outcome_received(test_episode, improved, non_controlled_env_agent), Outcome, 2000);
    if (Open == false & Outcome = outcome_received(test_episode, improved, non_controlled_env_agent)[source(emergency)]) {
        !ok("active monitor closes alert and reports episode outcome", true)
    } else {
        !ok("active monitor closes alert and reports episode outcome", got(Open, Outcome))
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL delayed completion test aborted");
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
