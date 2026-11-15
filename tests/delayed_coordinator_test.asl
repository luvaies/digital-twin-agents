// Coordinator test double: replies after the transition, before retry timeout.
+!handle_emergency(Id, _, _, _, _, _, _, _, _, _)[source(Sender)]
<-  .wait(2500);
    .send(Sender, tell, alert_status(Id, completed(test_action, test_episode))).

+episode_outcome(Episode, Outcome)[source(Sender)]
<-  +outcome_received(Episode, Outcome, Sender).

+!handle_sensor_loss(_, _, _, _) <- true.
+!handle_sensor_restored(_, _) <- true.
