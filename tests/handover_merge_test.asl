// Agreed policy 3a: while the transferred state has not arrived, the incoming
// monitor processes readings (it may open its own alert); a late state is
// merged: the newer local alert is kept (no duplicate) and the transferred
// history is appended after the local readings. Coordinator absent on purpose
// (alerts stay pending), production manager and monitors, delayed first
// hand-over (tests/delayed_handover_monitor.asl).
passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB); ?alert_base(non_controlled_env_agent, NB);
    .send(controlled_env_agent, achieve, install_handover_delay);
    .wait(300);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), HomeRef, 2000);
    if (HomeRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)]) {
        !ok("home monitor opens alert(controlled_env_agent, 1)", true)
    } else {
        !ok("home monitor opens alert(controlled_env_agent, 1)", HomeRef)
    };
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(600);
    // three outdoor readings beyond the low threshold while the state is delayed
    push_reading(spo2, 87.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    push_reading(spo2, 87.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    push_reading(spo2, 87.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(non_controlled_env_agent, NB + 1)), Local, 2000);
    .send(controlled_env_agent, askOne, last_value(spo2, 87, _, _, _, _), HomeSaw, 2000);
    if (Local = alert_ref(spo2, alert(non_controlled_env_agent, NB + 1))[source(non_controlled_env_agent)] &
        HomeSaw == false) {
        !ok("before the state arrives: only the outdoor monitor processes readings and alerts", true)
    } else {
        !ok("before the state arrives: only the outdoor monitor processes readings and alerts", got(Local, HomeSaw))
    };
    .wait(6500);   // the delayed hand-over (7 s) is processed and merged
    .send(non_controlled_env_agent, askAll, alert_open(spo2, _), Opens, 2000);
    .send(non_controlled_env_agent, askAll, alert_ref(spo2, _), Refs, 2000);
    .send(non_controlled_env_agent, askOne, history(spo2, _), Hist, 2000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, _), HomeAfter, 2000);
    if (.length(Opens, 1) & Refs = [alert_ref(spo2, alert(non_controlled_env_agent, NB + 1))[source(non_controlled_env_agent)]] &
        HomeAfter == false) {
        !ok("late state merged: one open alert, the newer local one; home monitor cleared", true)
    } else {
        !ok("late state merged: one open alert, the newer local one; home monitor cleared", got(Opens, Refs, HomeAfter))
    };
    if (Hist = history(spo2, [reading(87, _, _, _), reading(87, _, _, _), reading(87, _, _, _), reading(88, _, _, _) | _])[source(non_controlled_env_agent)]) {
        !ok("history = local readings followed by the transferred ones", true)
    } else {
        !ok("history = local readings followed by the transferred ones", Hist)
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL handover merge test aborted");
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
