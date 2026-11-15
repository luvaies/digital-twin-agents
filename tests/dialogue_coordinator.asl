// Test wrapper for tests/dialogue_test: the production coordinator, unchanged,
// with the 112 cooldown shortened to 3 s INSIDE THIS TEST ONLY, so that a second
// 112 call for the same biomarker (owner decision D5) can be made without
// waiting 5 minutes. No plan of the coordinator is replaced.
{ include("emergency_coordinator.asl") }

!shorten_112_cooldown_for_test.
+!shorten_112_cooldown_for_test
<-  -call_cooldown(112, _);
    +call_cooldown(112, 3000);
    .print("[EMERG] (test wrapper) 112 cooldown set to 3000 ms").
