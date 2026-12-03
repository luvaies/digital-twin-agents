// Ablation A2 (no ambient context), coordinator part: the production
// coordinator, unchanged, except that the outdoor ambient readings
// (pollution, air_quality_index) are not recorded. The coordinator then never
// holds last_nonctrl_env/3, which is the production state before the first
// pollution reading: the combined-factors rule (low SpO2 outdoors + high
// pollution -> 112) is evaluated and falls to its "no escalation" plan.
// Without this part, A2 would leave the main use of the ambient context in
// S4b and S17 (the combined escalation, which reads the pollution value
// directly, not the agents' ambient status) intact.
// Proof in the trace: one "[EMERG] [ABLATION A2] <type> reading ignored" line
// for the first reading of each type, and no "Environmental data updated"
// line.
{ include("emergency_coordinator.asl") }

!install_ablation_a2_coordinator.

+!install_ablation_a2_coordinator
<-  .add_plan({
        @ablation_a2_ignore_ambient
        +noncontrolled_env_reading(Type, _, _, _) : Type == pollution | Type == air_quality_index
        <-  !ablation_a2_ignored(Type)
    }, self, begin);
    .print("[EMERG] [ABLATION A2] wrapper installed: outdoor ambient readings not recorded").

+!ablation_a2_ignored(Type) : ablation_a2_ignored_seen(Type) <- true.
+!ablation_a2_ignored(Type)
<-  +ablation_a2_ignored_seen(Type);
    .print("[EMERG] [ABLATION A2] ", Type, " reading ignored: ambient context not used by the coordinator",
           " (later ", Type, " readings are ignored without a line)").
