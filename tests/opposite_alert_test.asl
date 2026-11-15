passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB); ?alert_base(non_controlled_env_agent, NB);
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1200);
    push_reading(hr, 160.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1200);
    .send(emergency, askOne, alert_record(alert(controlled_env_agent, CB + 1), completed(_, _)), FirstHr, 2000);
    .send(emergency, askOne, alert_record(alert(controlled_env_agent, CB + 2), completed(_, _)), SecondHr, 2000);
    if (FirstHr = alert_record(alert(controlled_env_agent, CB + 1), completed(_, _))[source(emergency)] &
        SecondHr = alert_record(alert(controlled_env_agent, CB + 2), completed(_, _))[source(emergency)]) {
        !ok("opposite critical HR readings reach the coordinator as distinct alerts", true)
    } else {
        !ok("opposite critical HR readings reach the coordinator as distinct alerts", got(FirstHr, SecondHr))
    };
    push_reading(hr, 160.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 2, hr, high, 2, "same-direction repeat and lower tier stay suppressed");
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 3, hr, low, 2, "opposite critical HR alerts in reverse direction");
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 4, hr, high, 1, "opposite lower-tier HR creates an alert");
    push_reading(hr, 160.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 5, hr, high, 2, "same-direction higher-tier HR still escalates");

    push_reading(glucose, 420.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    push_reading(glucose, 30.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 7, glucose, low, 2, "opposite critical glucose alerts");
    push_reading(glucose, 190.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 8, glucose, high, 1, "opposite lower-tier glucose alerts");
    push_reading(glucose, 420.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(controlled_env_agent, 9, glucose, high, 2, "same-direction glucose escalation preserved");

    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1200);
    .send(non_controlled_env_agent, askOne, alert_direction(hr, high), TransferredDirection, 2000);
    if (TransferredDirection = alert_direction(hr, high)[source(non_controlled_env_agent)]) {
        !ok("handover preserves the alert direction", true)
    } else {
        !ok("handover preserves the alert direction", TransferredDirection)
    };
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(500);
    .send(non_controlled_env_agent, askOne, alert_seq(NB + 0), Waiting, 2000);
    if (Waiting = alert_seq(NB + 0)[source(non_controlled_env_agent)]) {
        !ok("opposite critical HR still requires two outdoor readings", true)
    } else {
        !ok("opposite critical HR still requires two outdoor readings", Waiting)
    };
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(non_controlled_env_agent, 1, hr, low, 2, "confirmed opposite critical HR alerts outdoors");
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(350);
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(350);
    .send(non_controlled_env_agent, askOne, alert_seq(NB + 1), StillWaiting, 2000);
    if (StillWaiting = alert_seq(NB + 1)[source(non_controlled_env_agent)]) {
        !ok("opposite lower-tier HR still requires three outdoor readings", true)
    } else {
        !ok("opposite lower-tier HR still requires three outdoor readings", StillWaiting)
    };
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(non_controlled_env_agent, 2, hr, high, 1, "confirmed opposite lower-tier HR alerts outdoors");
    push_reading(glucose, 30.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    !check_alert(non_controlled_env_agent, 3, glucose, low, 2, "opposite critical glucose alerts immediately outdoors");
    push_reading(glucose, 100.0, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(800);
    .send(non_controlled_env_agent, askOne, alert_open(glucose, _), Closed, 2000);
    .send(non_controlled_env_agent, askOne, alert_direction(glucose, _), ClosedDirection, 2000);
    if (Closed == false & ClosedDirection == false) {
        !ok("normal reading closes alert and clears its direction", true)
    } else {
        !ok("normal reading closes alert and clears its direction", got(Closed, ClosedDirection))
    };
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(350);
    push_reading(hr, 140.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(350);
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(600);
    .send(emergency, askOne, alert_record(alert(non_controlled_env_agent, NB + 2), completed(_, _)), HrCompleted, 2000);
    if (HrCompleted = alert_record(alert(non_controlled_env_agent, NB + 2), completed(_, Episode))[source(emergency)]) {
        .send(non_controlled_env_agent, askOne, followup(hr, Episode, 2), AwaitingOpposite, 2000)
    } else {
        AwaitingOpposite = missing_episode
    };
    if (AwaitingOpposite = followup(hr, Episode, 2)[source(non_controlled_env_agent)]) {
        !ok("unconfirmed opposite reading does not count as stable follow-up", true)
    } else {
        !ok("unconfirmed opposite reading does not count as stable follow-up", AwaitingOpposite)
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

+!check_alert(Agent, K, Type, Direction, Tier, Name)
<-  ?alert_base(Agent, Base);
    Seq = Base + K;
    .send(Agent, askOne, alert_seq(Seq), Sequence, 2000);
    .send(Agent, askOne, alert_ref(Type, alert(Agent, Seq)), Ref, 2000);
    .send(Agent, askOne, alert_direction(Type, Direction), Dir, 2000);
    .send(Agent, askOne, alert_open(Type, Tier), Open, 2000);
    .send(emergency, askOne, alert_record(alert(Agent, Seq), completed(_, _)), Completed, 2000);
    if (Sequence = alert_seq(Seq)[source(Agent)] &
        Ref = alert_ref(Type, alert(Agent, Seq))[source(Agent)] &
        Dir = alert_direction(Type, Direction)[source(Agent)] &
        Open = alert_open(Type, Tier)[source(Agent)] &
        Completed = alert_record(alert(Agent, Seq), completed(_, _))[source(emergency)]) {
        !ok(Name, true)
    } else {
        !ok(Name, got(Sequence, Ref, Dir, Open, Completed))
    }.

-!run
<-  .print("[TEST] FAIL opposite alert test aborted");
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
