// Ablation A3 (no state transfer at hand-over), monitoring-agent part.
// Included by a3_no_transfer_controlled.asl and a3_no_transfer_noncontrolled.asl
// after the production agent.
//
// The outgoing monitor runs the production +!hand_over (common_monitoring.asl,
// @hand_over) with one change: the state sent to the incoming monitor is
// EMPTY (no open alerts, follow-ups, history, intensive monitoring or alert
// references). The outgoing monitor still discards its local state, exactly as
// in production, so the state is lost (as `no_handover_reset` in
// tools/ablation_experiment.py). The guards (sequence numbers, return after a
// later transition) and the take-over on the incoming side are unchanged: the
// incoming monitor merges an empty state and confirms to the manager.
//
// Proof in the trace: at EVERY hand-over, one
// "[<tag>] [ABLATION A3] Hand-over <seq> to <peer>: EMPTY state sent" line
// from the outgoing monitor (instead of the production "Hand-over to" line)
// and "Took over monitoring: ... history transferred for 0 biomarkers" from
// the incoming monitor.

!install_ablation_a3.

+!install_ablation_a3 : log_tag(Tag)
<-  .add_plan({
        @ablation_a3_hand_over[atomic]
        +!hand_over(New, handover(Manager, Seq))
        :   peer_agent(Peer) & log_tag(T) & last_handover_seq(Last) & Seq > Last & not returned_after(Seq)
        <-  .abolish(environment(_));
            +environment(New);
            -+last_handover_seq(Seq);
            .findall(alert_open(Ty, Ti), alert_open(Ty, Ti), Alerts);
            .findall(followup(Ty, E, N), followup(Ty, E, N), Fups);
            .findall(history(Ty, H), history(Ty, H), Hists);
            .findall(B, intensive_monitoring(B), Intensive);
            .abolish(alert_open(_, _));
            .abolish(alert_ref(_, _));
            .abolish(alert_direction(_, _));
            .abolish(followup(_, _, _));
            .abolish(intensive_monitoring(_));
            for (.member(history(Ty, _), Hists)) {
                -history(Ty, _);
                +history(Ty, [])
            };
            !reset_confirmation_counters;
            .length(Hists, NH);
            .print("[", T, "] Environment updated to: ", New);
            .print("[", T, "] [ABLATION A3] Hand-over ", Seq, " to ", Peer, ": EMPTY state sent; local state discarded:",
                   " open alerts=", Alerts, " follow-ups=", Fups, " intensive monitoring=", Intensive,
                   " history of ", NH, " biomarkers");
            .send(Peer, achieve, take_over(New, state([], [], [], [], []), handover(Manager, Seq)))
    }, self, begin);
    .print("[", Tag, "] [ABLATION A3] wrapper installed: hand-over sends an empty state").
