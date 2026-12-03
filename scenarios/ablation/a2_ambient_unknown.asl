// Ablation A2 (no ambient context), monitoring-agent part. Included by
// a2_no_ambient_controlled.asl and a2_no_ambient_noncontrolled.asl after the
// production agent.
//
// The ambient status of the agent stays `unknown` for the whole run: the
// ambient readings are still received and stored (last_ambient/3), and the
// status good/bad is still computed by the production rules, but it is never
// adopted. `unknown` is an existing state of the production code (no current
// ambient reading; §H: scored with the penalty of `bad`, confidence without
// the ambient factor), so no new decision path is introduced and no weight is
// changed. Removing the environment term instead would require changing
// risk_weight/3 and redistributing its weight, i.e. a re-tuning.
//
// Proof in the trace: "[<tag>] [ABLATION A2] ambient status <S> not used"
// each time the production rules would have changed the status to good or
// bad, and no "Environment -> status=" line from this agent.

!install_ablation_a2_monitor.

+!install_ablation_a2_monitor : log_tag(Tag)
<-  // Same status already suppressed: nothing to do (no repeated line).
    .add_plan({
        @ablation_a2_same
        +!set_env_status(S) : S \== unknown & ablation_a2_suppressed(S)
        <-  true
    }, self, begin);
    .add_plan({
        @ablation_a2_suppress
        +!set_env_status(S) : S \== unknown & log_tag(T)
        <-  -ablation_a2_suppressed(_);
            +ablation_a2_suppressed(S);
            .print("[", T, "] [ABLATION A2] ambient status ", S, " not used: env_status kept unknown")
    }, self, begin);
    // The production rules go back to unknown (sensor lost, out of range):
    // forget the suppressed value so that the next good/bad is reported.
    .add_plan({
        @ablation_a2_back_to_unknown
        +!set_env_status(unknown) : ablation_a2_suppressed(_)
        <-  -ablation_a2_suppressed(_)
    }, self, begin);
    .print("[", Tag, "] [ABLATION A2] wrapper installed: ambient status always unknown").
