// Real monitors, manager and artifacts; the coordinator is deliberately absent.
passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB); ?alert_base(non_controlled_env_agent, NB);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(controlled_env_agent, askOne, alert_pending(alert(controlled_env_agent, CB + 1), spo2, 1, _, _), Pending, 2000);
    if (Pending = alert_pending(alert(controlled_env_agent, CB + 1), spo2, 1, _, _)[source(controlled_env_agent)]) {
        !ok("first alert is pending with coordinator absent", true)
    } else {
        !ok("first alert is pending with coordinator absent", Pending)
    };
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1500);
    .send(non_controlled_env_agent, askOne, alert_open(spo2, 1), Before, 2000);
    if (Before = alert_open(spo2, 1)[source(non_controlled_env_agent)]) {
        !ok("open alert is transferred to outdoor monitor", true)
    } else {
        !ok("open alert is transferred to outdoor monitor", Before)
    };
    .send(environment_manager, achieve, force_transition(controlled));
    .wait(1000);
    .send(controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), BackRef, 2000);
    if (BackRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(controlled_env_agent)]) {
        !ok("alert identity survives the return handover", true)
    } else {
        !ok("alert identity survives the return handover", BackRef)
    };
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(controlled_env_agent, CB + 1)), AgainRef, 2000);
    if (AgainRef = alert_ref(spo2, alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)]) {
        !ok("alert identity survives multiple transitions", true)
    } else {
        !ok("alert identity survives multiple transitions", AgainRef)
    };
    .wait(12000);
    .send(controlled_env_agent, askOne, alert_pending(alert(controlled_env_agent, CB + 1), spo2, 1, _, _), OldPending, 2000);
    .send(non_controlled_env_agent, askOne, alert_open(spo2, 1), After, 2000);
    if (OldPending == false & After == false) {
        !ok("exhausted delivery releases transferred alert", true)
    } else {
        !ok("exhausted delivery releases transferred alert", got(OldPending, After))
    };
    .send(non_controlled_env_agent, askOne, failed_delivery(alert(controlled_env_agent, CB + 1)), Tombstone, 2000);
    .send(controlled_env_agent, askOne, failure_notice_pending(alert(controlled_env_agent, CB + 1), spo2, _), NoticePending, 2000);
    .send(controlled_env_agent, askOne, failure_notice_unconfirmed(alert(controlled_env_agent, CB + 1)), Unconfirmed, 2000);
    if (Tombstone = failed_delivery(alert(controlled_env_agent, CB + 1))[source(non_controlled_env_agent)] &
        NoticePending == false & Unconfirmed == false) {
        !ok("peer records and confirms failed delivery", true)
    } else {
        !ok("peer records and confirms failed delivery", got(Tombstone, NoticePending, Unconfirmed))
    };
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(300);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(300);
    push_reading(spo2, 88.0, "pct", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(1000);
    .send(non_controlled_env_agent, askOne, alert_pending(alert(non_controlled_env_agent, NB + 1), spo2, 1, _, _), NewPending, 2000);
    if (NewPending = alert_pending(alert(non_controlled_env_agent, NB + 1), spo2, 1, _, _)[source(non_controlled_env_agent)]) {
        !ok("persistent abnormal readings create a new alert after delivery failure", true)
    } else {
        !ok("persistent abnormal readings create a new alert after delivery failure", NewPending)
    };
    .send(controlled_env_agent, achieve,
          send_failure_notice_to_peer(non_controlled_env_agent, alert(controlled_env_agent, CB + 1), spo2));
    .send(controlled_env_agent, achieve,
          send_failure_notice_to_peer(non_controlled_env_agent, alert(controlled_env_agent, CB + 1), spo2));
    .wait(400);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(non_controlled_env_agent, NB + 1)), NewRef, 2000);
    .send(non_controlled_env_agent, askOne, alert_open(spo2, 1), NewOpen, 2000);
    if (NewRef = alert_ref(spo2, alert(non_controlled_env_agent, NB + 1))[source(non_controlled_env_agent)] &
        NewOpen = alert_open(spo2, 1)[source(non_controlled_env_agent)]) {
        !ok("duplicate old failure notices preserve newer alert", true)
    } else {
        !ok("duplicate old failure notices preserve newer alert", got(NewRef, NewOpen))
    };
    .send(controlled_env_agent, tell,
          alert_status(alert(controlled_env_agent, CB + 1), completed(test_action, late_episode)));
    .wait(400);
    .send(non_controlled_env_agent, askOne, followup(spo2, late_episode, _), LateFollowup, 2000);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(non_controlled_env_agent, NB + 1)), AfterLateReply, 2000);
    if (LateFollowup == false &
        AfterLateReply = alert_ref(spo2, alert(non_controlled_env_agent, NB + 1))[source(non_controlled_env_agent)]) {
        !ok("completion after exhaustion does not alter newer alert or invent a follow-up", true)
    } else {
        !ok("completion after exhaustion does not alter newer alert or invent a follow-up", got(LateFollowup, AfterLateReply))
    };
    .send(non_controlled_env_agent, achieve,
          take_over(noncontrolled,
                    state([alert_open(spo2, 1)], [], [], [], [alert_ref(spo2, alert(controlled_env_agent, CB + 1), low)]),
                    handover(alert_handover_probe, 1)));
    .wait(400);
    .send(non_controlled_env_agent, askOne, alert_ref(spo2, alert(non_controlled_env_agent, NB + 1)), AfterOldSnapshot, 2000);
    if (AfterOldSnapshot = alert_ref(spo2, alert(non_controlled_env_agent, NB + 1))[source(non_controlled_env_agent)]) {
        !ok("stale handover cannot overwrite newer alert", true)
    } else {
        !ok("stale handover cannot overwrite newer alert", AfterOldSnapshot)
    };
    .send(controlled_env_agent, achieve,
          take_over(controlled,
                    state([alert_open(spo2, 1)], [], [], [], [alert_ref(spo2, alert(controlled_env_agent, CB + 1), low)]),
                    handover(alert_handover_probe, 4)));
    .wait(400);
    .send(controlled_env_agent, askOne, alert_open(spo2, 1), FailedSnapshot, 2000);
    if (FailedSnapshot == false) {
        !ok("failure recorded before snapshot prevents restoring alert", true)
    } else {
        !ok("failure recorded before snapshot prevents restoring alert", FailedSnapshot)
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL alert handover test aborted");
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
