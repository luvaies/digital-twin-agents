// =========================
// Environment Manager
//
// Environment transitions are MANUAL by design.
// Operators explicitly trigger transitions via force_transition/1
// to avoid accidental context changes caused by transient sensor loss.
// =========================

// Local belief: current context of the controlled space
environment_state(controlled).

// Monitoring agent in charge of each environment
monitor_of(controlled,    controlled_env_agent).
monitor_of(noncontrolled, non_controlled_env_agent).

// Time to wait for the incoming agent to confirm the hand-over (ms)
handover_timeout(5000).
transition_seq(0).

// --- Startup
+!start
<-  joinWorkspace("wks", _);
    focusWhenAvailable("env")[wsp("wks")]; focusWhenAvailable("store")[wsp("wks")];
    .print("[ENV-MGR] Environment: controlled");
    .print("[ENV-MGR] Environment manager started.");
    .print("[ENV-MGR] \n*************************************************************\n",
                    "To trigger a context transition, use: !force_transition(NewEnvironment)\n",
                    "Example: !force_transition(noncontrolled)\n",
                    "Example: !force_transition(controlled)\n", 
                    "*************************************************************\n");
    .send(controlled_env_agent, tell, environment(controlled));
    .send(non_controlled_env_agent, tell, environment(controlled));
    !set_artifacts_environment(controlled, 0).

-!start
<-  .print("[ENV-MGR] start plan failed — agent in degraded mode.").

// --- Manual transition (for testing/debugging)
+!force_transition(NewEnvironment)
<-  .print("[ENV-MGR] Manual transition requested to: ", NewEnvironment);
    !transition(NewEnvironment).

// --- Apply context transition (idempotent guard prevents duplicate updates)
// 1. The artifacts are updated first. EnvSensorArtifact publishes
//    patient_environment(New, Seq): from then on each monitoring agent
//    PERCEIVES whether it is the active one, so exactly one monitor processes
//    readings even if a message below is delayed.
// 2. The outgoing monitor is asked to hand over its state (open alerts,
//    follow-ups, history, intensive monitoring); the incoming monitor MERGES it
//    and confirms with takeover_done/2 (see common_monitoring.asl).
// 3. The confirmation is checked asynchronously (no blocking, no polling
//    loop). A missing confirmation is reported; nothing is forced, because the
//    incoming monitor is already active and merges the state if it arrives late.
+!transition(NewEnvironment)
:   not .ground(NewEnvironment)
<-  .print("[ENV-MGR] ERROR: transition rejected: environment must be specified. Current environment unchanged.").

+!transition(NewEnvironment)
:   .ground(NewEnvironment) & not monitor_of(NewEnvironment, _)
<-  .print("[ENV-MGR] ERROR: transition rejected: unknown environment ", NewEnvironment,
           ". Current environment unchanged.").

+!transition(NewEnvironment)
:   .ground(NewEnvironment) & monitor_of(NewEnvironment, _) &
    environment_state(OldEnvironment) & OldEnvironment \== NewEnvironment &
    monitor_of(OldEnvironment, Outgoing)
<-  // Log SpO2 trend as diagnostic context; failure here must NOT block the transition.
    !log_spo2_trend_at_transition;
    -+environment_state(NewEnvironment);
    .print("[ENV-MGR] Environment: ", NewEnvironment);
    ?transition_seq(N);
    -transition_seq(N);
    Seq = N + 1;
    +transition_seq(Seq);
    .my_name(Me);
    !set_artifacts_environment(NewEnvironment, Seq);
    .send(Outgoing, achieve, hand_over(NewEnvironment, handover(Me, Seq)));
    !!verify_handover(NewEnvironment, Seq).

// The sensor artifacts decide which sensors are in reception range of the
// patient: home sensors (env: pm25/humidity, home) only in controlled,
// smart-city sensors (non_ctrl_env) only in noncontrolled; the wearable always.
+!set_artifacts_environment(E, Seq)
<-  !set_patient_environment(E, Seq);
    !set_artifact_environment(home, E);
    !set_artifact_environment(non_ctrl_env, E).
+!set_patient_environment(E, Seq)
<-  set_patient_environment(E, Seq)[artifact_name("env"), wsp("wks")].
-!set_patient_environment(E, Seq)
<-  .print("[ENV-MGR] ERROR: could not publish patient environment ", E, " (transition ", Seq,
           ") on artifact env: the monitors keep perceiving the previous environment.").
+!set_artifact_environment(Art, E)
<-  .term2string(Art, ArtName);
    set_environment(E)[artifact_name(ArtName), wsp("wks")].
-!set_artifact_environment(Art, E)
<-  .print("[ENV-MGR] WARNING: could not set environment ", E, " on artifact ", Art, " (not present?).").

+!verify_handover(NewEnvironment, Seq)
<-  ?handover_timeout(T);
    .wait(T);
    !check_handover(NewEnvironment, Seq).

+!check_handover(NewEnvironment, Seq) : takeover_done(NewEnvironment, Seq)[source(A)]
<-  .print("[ENV-MGR] Hand-over ", Seq, " to ", A, " confirmed (", NewEnvironment, ").").
+!check_handover(NewEnvironment, Seq)
:   transition_seq(Seq) & monitor_of(NewEnvironment, Incoming)
<-  .print("[ENV-MGR] ERROR: hand-over ", Seq, " to ", Incoming, " not confirmed within the timeout. ",
           Incoming, " is active (it perceives the patient environment) but works without the transferred ",
           "state until it arrives; a late state is merged.").
+!check_handover(NewEnvironment, Seq)
<-  .print("[ENV-MGR] WARNING: hand-over ", Seq, " (", NewEnvironment, ") not confirmed; superseded by a later transition.").

// Sub-goal: query SpO2 trend from the shared store for diagnostic logging.
// Isolated so failure (e.g. store not yet available at startup) only produces
// a warning instead of propagating through !transition and blocking it.
+!log_spo2_trend_at_transition
<-  get_environment_trend(spo2, 5, Trend)[artifact_name("store"), wsp("wks")];
    .print("[ENV-MGR] SpO2 trend at transition (last 5 readings): ", Trend).

-!log_spo2_trend_at_transition
<-  .print("[ENV-MGR] WARNING: could not read SpO2 trend at transition (store not ready?).").

// Already in target context: nothing to do
+!transition(NewEnvironment)
:   .ground(NewEnvironment) & monitor_of(NewEnvironment, _) & environment_state(NewEnvironment)
<-  true.

+takeover_done(_, _) <- true.

// Ignore percepts that environment_manager does not need to act on
+sensor_status(_, _) <- true.
-sensor_status(_, _) <- true.
+env_sensor_status(_, _) <- true.
-env_sensor_status(_, _) <- true.
+sensor_timeout(_) <- true.
+env_sensor_timeout(_) <- true.
+home_sensor_status(_, _) <- true.
-home_sensor_status(_, _) <- true.
+sensor_loss_prolonged(_) <- true.
+patient_environment(_, _) <- true.
-patient_environment(_, _) <- true.
+home_sensor_timeout(_) <- true.
+reading(_, _, _, _, _) <- true.
+env_reading(_, _, _, _) <- true.
+record(_, _, _, _, _, _) <- true.
-record(_, _, _, _, _, _) <- true.

// Moise catch-alls
+role_adopted(_, _) <- true.
+role_released(_, _) <- true.
+mission_adopted(_, _) <- true.
+obligation(_, _, _, _) <- true.
+permission(_, _, _, _) <- true.
+scheme_adopted(_) <- true.
-role_adopted(_, _) <- true.
-mission_adopted(_, _) <- true.
-obligation(_, _, _, _) <- true.

!start.
