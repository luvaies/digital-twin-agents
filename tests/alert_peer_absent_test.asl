passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(19000);
    .send(controlled_env_agent, askOne, alert_open(spo2, 1), Open, 2000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, _), Ref, 2000);
    .send(controlled_env_agent, askOne, alert_direction(spo2, _), Direction, 2000);
    .send(controlled_env_agent, askOne, failed_delivery(alert(controlled_env_agent, CB + 1)), Failed, 2000);
    .send(controlled_env_agent, askOne, failure_notice_unconfirmed(alert(controlled_env_agent, CB + 1)), Unconfirmed, 2000);
    if (Open == false & Ref == false & Direction == false &
        Failed = failed_delivery(alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)] &
        Unconfirmed = failure_notice_unconfirmed(alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)]) {
        !ok("local alert released and absent peer explicitly unconfirmed", true)
    } else {
        !ok("local alert released and absent peer explicitly unconfirmed", got(Open, Ref, Direction, Failed, Unconfirmed))
    };
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 2)), NewRef, 2000);
    if (NewRef = alert_ref(spo2, alert(controlled_env_agent, CB + 2))[source(controlled_env_agent)]) {
        !ok("new alert is created without a handover", true)
    } else {
        !ok("new alert is created without a handover", NewRef)
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL absent-peer test aborted");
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
