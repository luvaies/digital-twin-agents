// Ablation A1 (no CBR): the production coordinator, unchanged, with the CBR
// adjustment replaced by one that always keeps the model severity (the
// severity resolved from the thresholds and the risk score). Nothing else is
// replaced: episodes are still stored and their outcomes recorded, so the
// store holds the same cases; they are just never consulted.
// The plan is added at the BEGINNING of the plan library, so it is selected
// before the production +!cbr_adjust (same technique as tests/*.asl).
// Proof in the trace: one "[EMERG] [ABLATION A1] CBR adjustment skipped" line
// per coordinator alert, and no "[EMERG] CBR" line.
{ include("emergency_coordinator.asl") }

!install_ablation_a1.

+!install_ablation_a1
<-  .add_plan({
        @ablation_a1_cbr_adjust
        +!cbr_adjust(AlertId, _, Biomarker, _, _, _, ModelSeverity)
        <-  .print("[EMERG] [ABLATION A1] CBR adjustment skipped for alert ", AlertId,
                   " (", Biomarker, "): severity kept ", ModelSeverity);
            +cbr_result(AlertId, ModelSeverity)
    }, self, begin);
    .print("[EMERG] [ABLATION A1] wrapper installed: CBR adjustment disabled (model severity always kept)").
