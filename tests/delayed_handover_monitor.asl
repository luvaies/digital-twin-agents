// Production monitor with a test-only delay inserted before the first hand-over.
{ include("controlled_env_agent.asl") }

+!install_handover_delay
<-  .add_plan({
        @test_delayed_handover
        +!hand_over(New, handover(Manager, 1))[source(environment_manager)]
        <- .print("[TEST-INJECT] Delaying first hand-over by 7 seconds");
           .wait(7000);
           !hand_over(New, handover(Manager, 1))
    }, self, begin);
    +handover_delay_installed.
