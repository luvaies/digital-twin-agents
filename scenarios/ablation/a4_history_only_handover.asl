// Ablation A4 (per environment with a shared repository), monitoring-agent part.
// Included by a4_shared_repo_controlled.asl and a4_shared_repo_noncontrolled.asl
// after the production agent.
//
// Question: is the hand-over of the DECISION state needed if the two
// per-environment monitors already share the person's history? (A reviewer may
// say that no_handover_isolated is a straw man, because ABDT approaches often
// share a system-level repository.) In the DTA the history repository is
// already shared: both monitors read and write the same HumanHistoryArtifact
// (store). What the production hand-over moves on top of that is the agent's
// recent readings used for the trend (history/2) and the decision state.
//
// The outgoing monitor runs the production +!hand_over (common_monitoring.asl,
// @hand_over: same guards, same switch of environment/1, same reset of the
// confirmation counters, same hand-over of the recent history, which it clears
// locally, as in production) with one change: it sends NO decision state.
// The state sent is state([], [], Hists, [], []): no open alerts, no
// follow-ups, no intensive monitoring, no alert references. Unlike A3, the
// outgoing monitor KEEPS its decision state (alert_open/2, alert_ref/2,
// alert_direction/2, followup/3, intensive_monitoring/1): it stays with that
// monitor, frozen while it is inactive, and is resumed when the person comes
// back (as `no_handover_isolated` / `per_env_shared_repo` in
// tools/ablation_experiment.py). The incoming monitor is production code: it
// merges the history, keeps whatever stale decision state it already had and
// confirms to the manager.
//
// Proof in the trace: at EVERY hand-over, one
// "[<tag>] [ABLATION A4] Hand-over <seq> to <peer>: history only sent" line
// from the outgoing monitor (instead of the production "Hand-over to" line),
// and "Took over monitoring: ... intensive monitoring=[] history transferred
// for 3 biomarkers" from the incoming monitor.

!install_ablation_a4.

+!install_ablation_a4 : log_tag(Tag)
<-  .add_plan({
        @ablation_a4_hand_over[atomic]
        +!hand_over(New, handover(Manager, Seq))
        :   peer_agent(Peer) & log_tag(T) & last_handover_seq(Last) & Seq > Last & not returned_after(Seq)
        <-  .abolish(environment(_));
            +environment(New);
            -+last_handover_seq(Seq);
            .findall(alert_open(Ty, Ti), alert_open(Ty, Ti), Alerts);
            .findall(followup(Ty, E, N), followup(Ty, E, N), Fups);
            .findall(history(Ty, H), history(Ty, H), Hists);
            .findall(B, intensive_monitoring(B), Intensive);
            for (.member(history(Ty, _), Hists)) {
                -history(Ty, _);
                +history(Ty, [])
            };
            !reset_confirmation_counters;
            .length(Hists, NH);
            .print("[", T, "] Environment updated to: ", New);
            .print("[", T, "] [ABLATION A4] Hand-over ", Seq, " to ", Peer, ": history only sent (", NH,
                   " biomarkers); decision state kept here: open alerts=", Alerts, " follow-ups=", Fups,
                   " intensive monitoring=", Intensive);
            .send(Peer, achieve, take_over(New, state([], [], Hists, [], []), handover(Manager, Seq)))
    }, self, begin);
    .print("[", Tag, "] [ABLATION A4] wrapper installed: hand-over sends the history only; decision state kept by the outgoing monitor").
