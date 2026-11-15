// A monitoring agent is restarted while the coordinator keeps running.
// Its first alert after the restart must be triaged as a NEW alert, not taken
// for a retry of an alert of its previous run (silent suppression).
// Production monitors, manager, coordinator and artifacts.
passed(0).
failed(0).
acks(doctor, 0). acks(e112, 0). acks(family, 0).

!run.

+!run
<-  joinWorkspace("wks", _);
    focusWhenAvailable("emer_api")[wsp("wks")];
    .wait(2500);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1500);
    ?acks(doctor, D1);
    if (D1 == 1) { !ok("first run: alert triaged, doctor called", true) } else { !ok("first run: alert triaged, doctor called", D1) };
    .kill_agent(controlled_env_agent);
    .wait(800);
    .create_agent(controlled_env_agent, "controlled_env_agent.asl");
    .wait(3000);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1500);
    ?acks(family, F2); ?acks(doctor, D2);
    // doctor in cooldown (2 min) -> a new urgent alert notifies the family
    if (F2 == 1 & D2 == 1) {
        !ok("after restart: the new alert is triaged (doctor cooldown -> family)", true)
    } else {
        !ok("after restart: the new alert is triaged (doctor cooldown -> family)", acks(doctor(D2), family(F2)))
    };
    .send(emergency, askAll, alert_record(_, _), Records, 2000);
    .length(Records, NR);
    .print("[TEST] coordinator alert_record entries: ", NR, " ", Records);
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run[error_msg(M)]
<-  .print("[TEST] FAIL monitor restart test aborted: ", M);
    ?passed(P); ?failed(F); F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

+doctor_ack(_, _) <- !count_ack(doctor).
+emergency_ack(_, _) <- !count_ack(e112).
+family_ack(_, _) <- !count_ack(family).
@count_ack[atomic]
+!count_ack(K) <- ?acks(K, N); -acks(K, N); N1 = N + 1; +acks(K, N1).
