// ============================================================================
// Experiment Runner Agent — TRL 4 Evaluation (Pull-Based)
// ============================================================================
//
// Pull-based design: instead of reacting to pushed `reading` signals,
// the agent calls get_next_episode() on the feeder artifact in a synchronous
// loop.  This bypasses the Jason belief-update mechanism that was causing
// a NullPointerException (im.getPlan()) in JaCaMo 1.3.0's deliberate() when
// infrastructure belief-update events arrived with no parent intention.
//
// N&R PEAS role: Performance measure — evaluates DTA decisions against
//                ground truth for Precision/Recall/F1 analysis.
// ============================================================================

{ include("inc/common_monitoring.asl") }

// --- Biomarker thresholds (aligned with non_controlled_env_agent)
thr(spo2,    critical,      85).
thr(spo2,    low,           90).
thr(hr,      critical_low,  35).
thr(hr,      critical_high, 150).
thr(hr,      low,           40).
thr(hr,      high,          130).
thr(glucose, critical_low,  40).
thr(glucose, critical_high, 400).
thr(glucose, low,           54).
thr(glucose, high,          180).

// --- Confidence weights
environment_weight(controlled,    0.98).
environment_weight(noncontrolled, 0.70).
env_weight(good, 0.95).
env_weight(bad,  0.75).

// --- History (accumulates across episodes — models real sequential patient stream)
history(glucose, []).
history(spo2,    []).
history(hr,      []).

// --- Running statistics
mean(glucose, 0.0). count(glucose, 0).
mean(spo2,    0.0). count(spo2,    0).
mean(hr,      0.0). count(hr,      0).

// --- Autostart
!start.

// -----------------------------------------------------------------
// Startup
// -----------------------------------------------------------------

+!start
<-  // Join the workspace FIRST (from plan body, after plan library is loaded).
    // 'focus: wks.feeder' in JCM was removed because it emits workspace-join
    // events before plans load, causing NPE in Jason's deliberate() (im=null).
    joinWorkspace("wks", _);
    .print("[EXPERIMENT] TRL-4 evaluation agent started (pull-based).");
    .print("[EXPERIMENT] Pulling episodes from feeder artifact...");
    !run_loop(0).

-!start
<-  .print("[EXPERIMENT] FATAL: start plan failed.").

// -----------------------------------------------------------------
// Pull-based episode loop
// -----------------------------------------------------------------

// Pull one episode, process it, recurse with N+1.
// get_next_episode fails when all episodes are consumed -> triggers -!run_loop.
+!run_loop(N)
<-  get_next_episode(Type, Value, Precision, Context, Gt)[artifact_name("feeder")];
    !process_episode(N, Type, Value, Precision, Context, Gt);
    N1 = N + 1;
    !run_loop(N1).

// Termination: get_next_episode failed (experiment_complete) -> shut down MAS.
-!run_loop(N)
<-  .print("[EXPERIMENT] =====================================================");
    .print("[EXPERIMENT] Replay complete: ", N, " episodes processed.");
    .print("[EXPERIMENT] Results written to experiment_log.csv");
    .print("[EXPERIMENT] Run: python3 tools/analyze_trl4.py");
    .print("[EXPERIMENT] =====================================================");
    .stopMAS.

// -----------------------------------------------------------------
// Episode processing
// -----------------------------------------------------------------

+!process_episode(N, Type, Value, Precision, Context, Gt)
<-  !compute_dev_score(Type, Value, DevScore);
    !compute_risk_score(Type, DevScore, Context, RiskScore);
    digital_twin.log_csv(N, "decision", Type, Value, RiskScore, Context, Gt).

-!process_episode(N, Type, Value, _, Context, Gt)
<-  digital_twin.log_csv(N, "skip", Type, Value, -1.0, Context, Gt).

// -----------------------------------------------------------------
// Plan-based deviation score.
// Type/Context come from CArtAgO as Java Strings → Jason StringTerms (with quotes).
// Plan heads use "spo2"/"hr"/"glucose" to match correctly.
// Third argument (Score) is the OUTPUT, bound via plan head unification.
// -----------------------------------------------------------------

// SpO2 thresholds: critical=85, low=90
+!compute_dev_score("spo2", V, 1.00) : V < 85 <- true.
+!compute_dev_score("spo2", V, 0.75) : V >= 85 & V < 90 <- true.
+!compute_dev_score("spo2", V, 0.50) : V >= 90 & V < 94 <- true.
+!compute_dev_score("spo2", V, 0.25) : V >= 94 & V < 96 <- true.
+!compute_dev_score("spo2", V, 0.00) : V >= 96 <- true.

// HR thresholds: critical_low=35, low=40, high=130, critical_high=150
+!compute_dev_score("hr", V, 1.00) : V < 35 <- true.
+!compute_dev_score("hr", V, 1.00) : V > 150 <- true.
+!compute_dev_score("hr", V, 0.75) : V >= 35 & V < 40 <- true.
+!compute_dev_score("hr", V, 0.75) : V > 130 & V <= 150 <- true.
+!compute_dev_score("hr", V, 0.50) : V >= 40 & V < 50 <- true.
+!compute_dev_score("hr", V, 0.50) : V > 110 & V <= 130 <- true.
+!compute_dev_score("hr", V, 0.25) : V >= 50 & V < 60 <- true.
+!compute_dev_score("hr", V, 0.25) : V > 100 & V <= 110 <- true.
+!compute_dev_score("hr", V, 0.00) : V >= 60 & V <= 100 <- true.

// Glucose thresholds: critical_low=40, low=54, high=180, critical_high=400
+!compute_dev_score("glucose", V, 1.00) : V < 40 <- true.
+!compute_dev_score("glucose", V, 1.00) : V > 400 <- true.
+!compute_dev_score("glucose", V, 0.75) : V >= 40 & V < 54 <- true.
+!compute_dev_score("glucose", V, 0.75) : V > 250 & V <= 400 <- true.  // fixed: H+70=250 boundary
+!compute_dev_score("glucose", V, 0.50) : V >= 54 & V < 70 <- true.
+!compute_dev_score("glucose", V, 0.50) : V > 180 & V <= 250 <- true.  // borderline zone now reachable
+!compute_dev_score("glucose", V, 0.25) : V >= 70 & V < 80 <- true.
+!compute_dev_score("glucose", V, 0.25) : V > 160 & V <= 180 <- true.
+!compute_dev_score("glucose", V, 0.00) : V >= 80 & V <= 160 <- true.
+!compute_dev_score("glucose", _, 0.50) <- true.  // fallback for unmapped glucose range

// Fallback for unknown types (e.g. future biomarkers not yet defined here)
// Value 0.50 = neutral/moderate; a print is emitted for visibility.
+!compute_dev_score(Type, _, 0.50)
<-  .print("[EXPERIMENT] WARNING: no dev_score plan matched for type=", Type, ". Using 0.50.").

// -----------------------------------------------------------------
// Plan-based risk score with per-biomarker weights.
// Formula: CASE 3 (no trend; wTrend redistributed to wDev).
//   spo2:    wDev=0.45, wTrend=0.25 → wDevAdj=0.70; wEnv=0.30
//   hr:      wDev=0.50, wTrend=0.25 → wDevAdj=0.75; wEnv=0.25
//   glucose: wDev=0.50, wTrend=0.30 → wDevAdj=0.80; wEnv=0.20
// EnvironmentConf: controlled=0.98*0.95=0.931, noncontrolled=0.70*0.95=0.665
// -----------------------------------------------------------------

+!compute_risk_score("spo2", DevScore, "controlled", RiskScore)
<-  EnvPenalty = 1.0 - (0.98 * 0.95);
    RiskScore = 0.70 * DevScore + 0.30 * EnvPenalty.

+!compute_risk_score("hr", DevScore, "controlled", RiskScore)
<-  EnvPenalty = 1.0 - (0.98 * 0.95);
    RiskScore = 0.75 * DevScore + 0.25 * EnvPenalty.

+!compute_risk_score("glucose", DevScore, "controlled", RiskScore)
<-  EnvPenalty = 1.0 - (0.98 * 0.95);
    RiskScore = 0.80 * DevScore + 0.20 * EnvPenalty.

+!compute_risk_score("spo2", DevScore, "noncontrolled", RiskScore)
<-  EnvPenalty = 1.0 - (0.70 * 0.95);
    RiskScore = 0.70 * DevScore + 0.30 * EnvPenalty.

+!compute_risk_score("hr", DevScore, "noncontrolled", RiskScore)
<-  EnvPenalty = 1.0 - (0.70 * 0.95);
    RiskScore = 0.75 * DevScore + 0.25 * EnvPenalty.

+!compute_risk_score("glucose", DevScore, "noncontrolled", RiskScore)
<-  EnvPenalty = 1.0 - (0.70 * 0.95);
    RiskScore = 0.80 * DevScore + 0.20 * EnvPenalty.

// Fallback: unknown type → use spo2 weights (most conservative)
+!compute_risk_score(Type, DevScore, "controlled", RiskScore)
<-  .print("[EXPERIMENT] WARNING: no risk_score plan for type=", Type, ". Using spo2 weights.");
    EnvPenalty = 1.0 - (0.98 * 0.95);
    RiskScore = 0.70 * DevScore + 0.30 * EnvPenalty.

+!compute_risk_score(Type, DevScore, "noncontrolled", RiskScore)
<-  .print("[EXPERIMENT] WARNING: no risk_score plan for type=", Type, ". Using spo2 weights.");
    EnvPenalty = 1.0 - (0.70 * 0.95);
    RiskScore = 0.70 * DevScore + 0.30 * EnvPenalty.

// Fallback: unknown context → conservative noncontrolled weights
+!compute_risk_score(_, DevScore, Context, RiskScore)
<-  .print("[EXPERIMENT] WARNING: unknown context '", Context, "'. Using noncontrolled weights.");
    EnvPenalty = 0.335;
    RiskScore = 0.70 * DevScore + 0.30 * EnvPenalty.

// -----------------------------------------------------------------
// Infrastructure catch-alls -- prevent NPE on unexpected belief updates
// (CArtAgO workspace/focus events, Moise obligations, etc.)
// Logged rather than silently discarded to aid debugging.
// -----------------------------------------------------------------
+E <- .print("[EXPERIMENT] Unexpected percept: ", E).
-E <- .print("[EXPERIMENT] Unexpected belief removal: ", E).
