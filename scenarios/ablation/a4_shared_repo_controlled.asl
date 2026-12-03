// Ablation A4 (per environment with a shared repository: history handed
// over, decision state kept by the outgoing monitor): production
// controlled_env_agent; see a4_history_only_handover.asl.
{ include("controlled_env_agent.asl") }
{ include("a4_history_only_handover.asl") }
