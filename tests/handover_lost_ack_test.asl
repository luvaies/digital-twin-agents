passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB);
    .send(environment_manager, achieve, install_ack_loss);
    .wait(300);
    .send(environment_manager, askOne, ack_loss_installed, Installed, 2000);
    if (Installed = ack_loss_installed[source(environment_manager)]) {
        !ok("confirmation-loss injection installed", true)
    } else {
        !ok("confirmation-loss injection installed", Installed)
    };
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1200);
    .send(environment_manager, askOne, test_ack_dropped, Dropped, 2000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), Before, 2000);
    if (Dropped = test_ack_dropped[source(environment_manager)] &
        Before = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)]) {
        !ok("snapshot arrived but its confirmation was dropped", true)
    } else {
        !ok("snapshot arrived but its confirmation was dropped", got(Dropped, Before))
    };
    .wait(5000);
    .send(controlled_env_agent, askOne, active_here, ActiveHome, 2000);
    .send(non_controlled_env_agent, askOne, active_here, ActiveOutside, 2000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), After, 2000);
    .send(non_controlled_env_agent, askOne, followup(spo2, _, _), Followup, 2000);
    .send(non_controlled_env_agent, askOne, history(spo2, _), History, 2000);
    if (ActiveHome == false & ActiveOutside = active_here[source(non_controlled_env_agent)] &
        After = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)] &
        Followup = followup(spo2, _, _)[source(non_controlled_env_agent)] &
        History = history(spo2, [reading(88, _, _, _) | _])[source(non_controlled_env_agent)]) {
        !ok("timeout fallback preserves previously transferred state and one active monitor", true)
    } else {
        !ok("timeout fallback preserves previously transferred state and one active monitor",
            got(ActiveHome, ActiveOutside, After, Followup, History))
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL lost confirmation test aborted");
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
