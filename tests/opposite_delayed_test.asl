passed(0).
failed(0).

!run.

+!run
<-  joinWorkspace("wks", _);
    .wait(2000);
    !load_alert_bases; ?alert_base(controlled_env_agent, CB); ?alert_base(non_controlled_env_agent, NB);
    push_reading(hr, 30.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1000);
    push_reading(hr, 160.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(400);
    push_reading(hr, 160.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(2600);
    .send(non_controlled_env_agent, askOne, followup(hr, episode(non_controlled_env_agent, NB + 1), _), Current, 2000);
    .send(non_controlled_env_agent, askOne, followup(hr, episode(controlled_env_agent, CB + 1), _), Old, 2000);
    .send(emergency, askOne, outcome_received(episode(controlled_env_agent, CB + 1), _, _), OldOutcome, 2000);
    if (Current = followup(hr, episode(non_controlled_env_agent, NB + 1), _)[source(non_controlled_env_agent)] &
        Old == false & OldOutcome == false) {
        !ok("late completion cannot replace newer follow-up or invent old outcome", true)
    } else {
        !ok("late completion cannot replace newer follow-up or invent old outcome", got(Current, Old, OldOutcome))
    };
    push_reading(hr, 75.0, "bpm", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    .wait(700);
    .send(emergency, askOne, outcome_received(episode(non_controlled_env_agent, NB + 1), improved, non_controlled_env_agent), Outcome, 2000);
    .send(emergency, askOne, outcome_received(episode(controlled_env_agent, CB + 1), _, _), OldAfter, 2000);
    if (Outcome = outcome_received(episode(non_controlled_env_agent, NB + 1), improved, non_controlled_env_agent)[source(emergency)] &
        OldAfter == false) {
        !ok("recovery reports only the newer episode outcome", true)
    } else {
        !ok("recovery reports only the newer episode outcome", got(Outcome, OldAfter))
    };
    ?passed(P); ?failed(F);
    .print("[TEST] SUMMARY passed=", P, " failed=", F);
    .stopMAS.

-!run
<-  .print("[TEST] FAIL delayed opposite alert test aborted");
    ?passed(P); ?failed(F); F1 = F + 1;
    .print("[TEST] SUMMARY passed=", P, " failed=", F1);
    .stopMAS.

+!ok(Name, true) <- ?passed(P); -passed(P); P1 = P + 1; +passed(P1); .print("[TEST] PASS ", Name).
+!ok(Name, Detail) <- ?failed(F); -failed(F); F1 = F + 1; +failed(F1); .print("[TEST] FAIL ", Name, ": ", Detail).

// Alert ids start at each monitor's start time in ms (alert_id_base/1 in
// common_monitoring.asl): the K-th alert of a monitor is alert(Agent, Base + K);
// the test coordinator names the episode episode(Agent, Base + K).
+!load_alert_bases
<-  !load_alert_base(controlled_env_agent);
    !load_alert_base(non_controlled_env_agent).
+!load_alert_base(A)
<-  .send(A, askOne, alert_id_base(_), Ans, 2000);
    if (Ans = alert_id_base(B)[source(A)]) { +alert_base(A, B) }.
-!load_alert_base(_) <- true.
