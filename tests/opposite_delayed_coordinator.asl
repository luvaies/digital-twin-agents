+!handle_emergency(Id, _, _, _, _, _, _, _, _, _)[source(Sender)]
<-  Id = alert(Agent, N);
    if (Agent == controlled_env_agent) {
        .wait(3500)
    } else {
        .wait(300)
    };
    .send(Sender, tell, alert_status(Id, completed(test_action, episode(Agent, N)))).

+episode_outcome(Episode, Outcome)[source(Sender)]
<-  +outcome_received(Episode, Outcome, Sender).

+!handle_sensor_loss(_, _, _, _) <- true.
+!handle_sensor_restored(_, _) <- true.
