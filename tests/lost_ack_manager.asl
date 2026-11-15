// Production manager with a test-only interceptor for the first confirmation.
{ include("context_manager.asl") }

+!install_ack_loss
<-  .add_plan({
        @test_lost_ack
        +takeover_done(noncontrolled, 1)[source(Sender)]
        <- -takeover_done(noncontrolled, 1)[source(Sender)];
           +test_ack_dropped;
           .print("[TEST-INJECT] Dropped first take-over confirmation")
    }, self, begin);
    +ack_loss_installed.
