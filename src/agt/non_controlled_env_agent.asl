// ==========================================
// Non-Controlled Environment Agent
// ==========================================
// Monitors the patient outdoors (non-controlled environment, e.g. a smart-city
// street). More conservative: requires several confirmations before escalating.
// Sensors used: the wearable (travels with the patient) and the smart-city
// sensors, which reach the patient only while outdoors. The home sensors of the
// controlled environment are never used by this agent.
// Threshold origins: THRESHOLDS.md (none is clinically validated).

{ include("inc/common_monitoring.asl") }

// --- Initial beliefs
patient_id("patient_001").   // same patient as controlled_env_agent: one patient, two environments
own_environment(noncontrolled).
peer_agent(controlled_env_agent).
log_tag("NON-CTRL-ENV").

// --- Biomarker thresholds (wider tolerance for non-controlled environment)
// CRITICAL thresholds aligned with emergency_coordinator
thr(glucose, critical_low, 40).  thr(glucose, critical_high, 400).
thr(glucose, low, 54).           thr(glucose, high, 200).  // Wider range
thr(spo2,    critical, 85).      // Severe hypoxia
thr(spo2,    low, 90).            // Lower threshold for non-controlled
thr(hr,      critical_low, 35).  // Severe bradycardia  
thr(hr,      critical_high, 150). // Severe tachycardia
thr(hr,      low, 40).            // Wider range
thr(hr,      high, 130).

// --- Outdoor ambient (env_status) from the smart-city sensors
// (NonControlledEnvSensorArtifact): bad if ANY is beyond its threshold, unknown
// if any has no current reading. Owner decision 2026-11-07: reuse the values
// this agent already had (they were applied to the HOME PM2.5/humidity before).
ambient_sensor(pollution).          // PM2.5, µg/m3
ambient_sensor(humidity_outdoor).   // %
thr(pollution,        high, 50).    // µg/m3 — origin not documented
thr(humidity_outdoor, low, 20).     // %     — origin not documented
thr(humidity_outdoor, high, 90).
// ambient_bad/2 is only queried for ambient_sensor/1 types.
ambient_bad(T, V) :- thr(T, high, H) & V > H.
ambient_bad(T, V) :- thr(T, low, L) & V < L.
// temperature and air_quality_index are recorded and logged, not used in env_status.

// --- Confidence weights (lower confidence in non-controlled env)
environment_weight(controlled,    0.85).
environment_weight(noncontrolled, 0.70).  // Lower base confidence

env_weight(good, 0.95).
env_weight(bad,  0.75).  // Significantly lower in bad conditions


// --- Statistics and history
mean(glucose, 0.0). count(glucose, 0).
mean(spo2,    0.0). count(spo2,    0).
mean(hr,      0.0). count(hr,      0).

history(glucose, []).
history(spo2,    []).
history(hr,      []).

// --- Last known value per biomarker
last_value(glucose, 0, 0.0, 0, wearable, noncontrolled).
last_value(spo2,    0, 0.0, 0, wearable, noncontrolled).
last_value(hr,      0, 0.0, 0, wearable, noncontrolled).

// --- Environment state: unknown until current pollution and humidity_outdoor
// readings arrive (see common_monitoring.asl).
env_status(unknown).

// --- Active environment (sent by environment_manager)
environment(noncontrolled).

// --- Confirmation counters: consecutive readings beyond a threshold, per
// biomarker and direction. Critical and non-critical readings of the same
// direction share the counter (as for SpO2). A reading in the opposite
// direction, a normal reading, a sensor loss or a change of environment
// resets it.
low_count(spo2, 0).
low_count(glucose, 0).
high_count(hr, 0).
high_count(glucose, 0).
low_count_hr(hr, 0).

// Readings beyond a threshold still awaiting confirmation (reported when the
// sensor is lost, agreed policy 7a).
pending_confirmations(spo2,    C) :- low_count(spo2, C).
pending_confirmations(glucose, C) :- low_count(glucose, L) & high_count(glucose, H) & C = math.max(L, H).
pending_confirmations(hr,      C) :- high_count(hr, H) & low_count_hr(hr, L) & C = math.max(H, L).
pending_confirmations(_,       0).

// --- Autostart
!start.

// --- Startup
+!start
<-  joinWorkspace("wks", _);
    focusWhenAvailable("env")[wsp("wks")]; focusWhenAvailable("non_ctrl_env")[wsp("wks")]; focusWhenAvailable("store")[wsp("wks")]; focusWhenAvailable("emer_api")[wsp("wks")];
    .print("\n[NON-CTRL-ENV] *************************************************************\n",
           "[NON-CTRL-ENV] Starting patient monitoring in NON-CONTROLLED environment...\n",
           "[NON-CTRL-ENV] Using conservative thresholds and multi-reading confirmation.\n",
           "[NON-CTRL-ENV] *************************************************************\n");
    !maintain_patient_safety.

-!start
<-  .print("\n[NON-CTRL-ENV] *************************************************************\n",
           "\n[NON-CTRL-ENV] start plan failed — agent in degraded mode.\n",
           "[NON-CTRL-ENV] *************************************************************\n").

// --- Environment update at startup (sent by environment_manager).
// Later transitions use the hand-over protocol (!hand_over / !take_over).
+environment(Environment)[source(S)] : S \== self
<-  -environment(Environment)[source(S)];
    .abolish(environment(_));
    +environment(Environment);
    .print("[NON-CTRL-ENV] Environment updated to: ", Environment).

// Convenience alias: allow manual transition command from this agent REPL
// and delegate ownership of the transition to environment_manager.
+!force_transition(NewEnvironment)
<-  .print("[NON-CTRL-ENV] Delegating manual transition request to environment_manager: ", NewEnvironment);
    .send(environment_manager, achieve, force_transition(NewEnvironment)).

// --- Biomarker readings from EnvSensorArtifact (wearable)
// Only processed while the patient is perceived in noncontrolled (active_here,
// patient_environment/2 of EnvSensorArtifact); otherwise the
// controlled_env_agent is the one in charge and this agent ignores the reading.
+reading(Type, Value, Precision, Timestamp, Source) : active_here
<-  !process_reading(Type, Value, Precision, Timestamp, Source).
+reading(_, _, _, _, _) <- true.

+!process_reading(Type, Value, Precision, Timestamp, Source)
:   Value >= 0 & Precision >= 0 & Precision <= 1.0 & Timestamp > 0
<-  !sensor_reading_seen(Type);
    !update_statistics(Type, Value);
    !update_history(Type, Value, Precision, Timestamp, Source);
    ?environment(Environment);
    -last_value(Type, _, _, _, _, _);
    +last_value(Type, Value, Precision, Timestamp, Source, Environment);
    !reset_counter_if_normal(Type, Value);
    !reset_opposite_counter(Type, Value);
    !close_alert_if_normal(Type, Value);
    !check_alert(Type);
    !followup_step(Type).

// Guard fails → input is invalid: log and discard (no failure propagation)
+!process_reading(Type, Value, Precision, Timestamp, _)
<-  .print("[NON-CTRL-ENV] Invalid reading rejected: Type=", Type,
           " Value=", Value, " Precision=", Precision, " Ts=", Timestamp).

-!process_reading(Type, _, _, _, _)
<-  .print("[NON-CTRL-ENV] Failed to process reading for ", Type, ". Ignoring.").

// --- Reset mitigation counters on normal reading (USED for confirmation logic)
+!reset_counter_if_normal(spo2, Value)
:   thr(spo2, low, L) & Value >= L
<-  -low_count(spo2, _);
    +low_count(spo2, 0).
+!reset_counter_if_normal(spo2, _) <- true.

+!reset_counter_if_normal(glucose, Value)
:   thr(glucose, low, L) & thr(glucose, high, H) & Value >= L & Value <= H
<-  -low_count(glucose, _);
    +low_count(glucose, 0);
    -high_count(glucose, _);
    +high_count(glucose, 0).
+!reset_counter_if_normal(glucose, _) <- true.

+!reset_counter_if_normal(hr, Value)
:   thr(hr, high, Hh) & thr(hr, low, Hl) & Value <= Hh & Value >= Hl
<-  -high_count(hr, _);
    +high_count(hr, 0);
    -low_count_hr(hr, _);
    +low_count_hr(hr, 0).
+!reset_counter_if_normal(hr, _) <- true.

+!reset_counter_if_normal(_, _) <- true.

// A reading beyond one threshold breaks the run of readings beyond the opposite one.
+!reset_opposite_counter(glucose, V) : thr(glucose, high, H) & V > H
<-  -low_count(glucose, _); +low_count(glucose, 0).
+!reset_opposite_counter(glucose, V) : thr(glucose, low, L) & V < L
<-  -high_count(glucose, _); +high_count(glucose, 0).
+!reset_opposite_counter(hr, V) : thr(hr, high, H) & V > H
<-  -low_count_hr(hr, _); +low_count_hr(hr, 0).
+!reset_opposite_counter(hr, V) : thr(hr, low, L) & V < L
<-  -high_count(hr, _); +high_count(hr, 0).
+!reset_opposite_counter(_, _) <- true.

+!reset_confirmation_counters
<-  .abolish(low_count(_, _)); .abolish(high_count(_, _)); .abolish(low_count_hr(_, _));
    +low_count(spo2, 0); +low_count(glucose, 0);
    +high_count(hr, 0); +high_count(glucose, 0); +low_count_hr(hr, 0).

// Readings separated by a sensor loss are not consecutive.
+!on_sensor_lost(spo2)    <- -low_count(spo2, _); +low_count(spo2, 0).
+!on_sensor_lost(glucose) <- -low_count(glucose, _); +low_count(glucose, 0);
                             -high_count(glucose, _); +high_count(glucose, 0).
+!on_sensor_lost(hr)      <- -high_count(hr, _); +high_count(hr, 0);
                             -low_count_hr(hr, _); +low_count_hr(hr, 0).
+!on_sensor_lost(_) <- true.

// --- Home ambient readings (EnvSensorArtifact): never used by this agent. It
// focuses that artifact only for the wearable; while the patient is at home the
// controlled_env_agent is the one that uses them.
+env_reading(_, _, _, _) <- true.

// --- Non-controlled environmental readings (degraded quality sensors)
+noncontrolled_env_reading(Type, Value, Precision, Timestamp)
<-  !process_noncontrolled_env_reading(Type, Value, Precision, Timestamp).

+!process_noncontrolled_env_reading(Type, Value, Precision, Timestamp)
<-  -last_nonctrl_env(Type, _, _);
    +last_nonctrl_env(Type, Value, Precision);
    ?environment(Environment);
    update_env_record(Type, Value, Timestamp, Environment)[artifact_name("store"), wsp("wks")];
    .print("[NON-CTRL-ENV] Non-controlled sensor: ", Type, "=", Value, " (precision=", Precision, ")");
    !process_ambient_reading(Type, Value, Timestamp);
    !analyze_noncontrolled_environment.

-!process_noncontrolled_env_reading(_, _, _, _)
<-  .print("[NON-CTRL-ENV] Failed to process non-controlled env reading. Ignoring.").

// Analyze environmental conditions from degraded sensors
+!analyze_noncontrolled_environment
:   last_nonctrl_env(pollution, PM, _) & last_nonctrl_env(temperature, Temp, _) &
    last_nonctrl_env(air_quality_index, AQI, _)
<-  // 25 µg/m³ is the ANNUAL PM2.5 limit value of Directive 2008/50/EC (not a
    // daily limit); used here only as an informative log threshold.
    // Informative log thresholds only (origins in THRESHOLDS.md):
    // temperature outside 10-24 °C: origin not documented;
    // AQI > 100: "unhealthy for sensitive groups" in the US EPA AQI (not the European AQI).
    if (PM > 25) {
        .print("[NON-CTRL-ENV] ⚠️  High pollution detected: PM2.5=", PM, " µg/m³ (above 25, the EU annual limit value)");
    };
    if (Temp < 10 | Temp > 24) {
        .print("[NON-CTRL-ENV] ⚠️  Uncomfortable temperature: ", Temp, "°C");
    };
    if (AQI > 100) {
        .print("[NON-CTRL-ENV] ⚠️  Poor air quality: AQI=", AQI);
    }.
+!analyze_noncontrolled_environment <- true.

// --- Mitigations and escalation (CONSERVATIVE - requires confirmations)

// Glucose: CRITICAL hypoglycaemia -> immediate escalation even in non-controlled
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, critical_low, CritLow) & V < CritLow &
    env_status(Env) & not alert_covers(glucose, 2, V)
<-  !escalate(glucose, V, P, Ts, Src, Environment, Env).

// Glucose: CRITICAL hyperglycaemia -> immediate escalation
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, critical_high, CritHigh) & V > CritHigh &
    env_status(Env) & not alert_covers(glucose, 2, V)
<-  !escalate(glucose, V, P, Ts, Src, Environment, Env).

// Glucose high: requires 3 confirmations in non-controlled env
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, high, H) & V > H &
    high_count(glucose, C) & not alert_covers(glucose, 1, V)
<-  C1 = C + 1;
    -high_count(glucose, C);
    +high_count(glucose, C1);
    !maybe_escalate(C1, 3, glucose, V, P, Ts, Src, Environment, "High glucose").

// Glucose low: requires 3 confirmations
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, low, L) & V < L &
    low_count(glucose, C) & not alert_covers(glucose, 1, V)
<-  C1 = C + 1;
    -low_count(glucose, C);
    +low_count(glucose, C1);
    !maybe_escalate(C1, 3, glucose, V, P, Ts, Src, Environment, "Low glucose").

// SpO2: critical -> requires 2 confirmations (even for critical)
+!check_alert(spo2)
:   last_value(spo2, V, P, Ts, Src, Environment) &
    thr(spo2, critical, Crit) & V < Crit &
    low_count(spo2, C) & not alert_covers(spo2, 2, V)
<-  C1 = C + 1;
    -low_count(spo2, C);
    +low_count(spo2, C1);
    !maybe_escalate(C1, 2, spo2, V, P, Ts, Src, Environment, "Critical SpO2").

// SpO2: low -> requires 3 confirmations
+!check_alert(spo2)
:   last_value(spo2, V, P, Ts, Src, Environment) &
    thr(spo2, low, L) & V < L &
    thr(spo2, critical, Crit) & V >= Crit &
    low_count(spo2, C) & not alert_covers(spo2, 1, V)
<-  C1 = C + 1;
    -low_count(spo2, C);
    +low_count(spo2, C1);
    !maybe_escalate(C1, 3, spo2, V, P, Ts, Src, Environment, "Low SpO2").

// HR: critical high -> requires 2 confirmations (shares the high counter)
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, critical_high, Hc) & V > Hc &
    high_count(hr, C) & not alert_covers(hr, 2, V)
<-  C1 = C + 1;
    -high_count(hr, C);
    +high_count(hr, C1);
    !maybe_escalate(C1, 2, hr, V, P, Ts, Src, Environment, "Critical HR").

// HR: critical low -> requires 2 confirmations (shares the low counter).
// Before: it used the HIGH counter, so 160 then 30 bpm counted as two
// confirmations of the same condition.
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, critical_low, Lc) & V < Lc &
    low_count_hr(hr, C) & not alert_covers(hr, 2, V)
<-  C1 = C + 1;
    -low_count_hr(hr, C);
    +low_count_hr(hr, C1);
    !maybe_escalate(C1, 2, hr, V, P, Ts, Src, Environment, "Critical HR").

// HR: high -> requires 3 confirmations
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, high, H) & V > H &
    thr(hr, critical_high, Hc) & V <= Hc &
    high_count(hr, C) & not alert_covers(hr, 1, V)
<-  C1 = C + 1;
    -high_count(hr, C);
    +high_count(hr, C1);
    !maybe_escalate(C1, 3, hr, V, P, Ts, Src, Environment, "High HR").

// HR: low -> requires 3 confirmations
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, low, L) & V < L &
    thr(hr, critical_low, Lc) & V >= Lc &
    low_count_hr(hr, C) & not alert_covers(hr, 1, V)
<-  C1 = C + 1;
    -low_count_hr(hr, C);
    +low_count_hr(hr, C1);
    !maybe_escalate(C1, 3, hr, V, P, Ts, Src, Environment, "Low HR").

// No alert condition matches: no-op
+!check_alert(_T) : true <- true.

// Multi-reading confirmation helper.
// Intensive monitoring of Type (agreed policy 4): one reading is enough.
+!maybe_escalate(C1, Threshold, Type, V, P, Ts, Src, Environment, Marker)
:   C1 < Threshold & intensive_monitoring(Type) & env_status(Env)
<-  .print("[NON-CTRL-ENV] ", Marker, " - reading #", C1, " of ", Threshold,
           " normally required; intensive monitoring of ", Type, " active: escalating now.");
    !escalate(Type, V, P, Ts, Src, Environment, Env).
+!maybe_escalate(C1, Threshold, Type, V, P, Ts, Src, Environment, Marker)
:   C1 >= Threshold & env_status(Env)
<-  .print("[NON-CTRL-ENV] ", Marker, " confirmed after ", C1, " readings. Escalating.");
    !escalate(Type, V, P, Ts, Src, Environment, Env).

+!maybe_escalate(C1, Threshold, _Type, _V, _P, _Ts, _Src, _Ctx, Marker)
<-  .print("[NON-CTRL-ENV] ", Marker, " - reading #", C1, 
           " of ", Threshold, " required. Awaiting confirmation.").

// --- Escalation, alert life cycle, sensor loss, hand-over and
// !maintain_patient_safety: see inc/common_monitoring.asl.

// Smart-city sensor availability: noncontrolled_sensor_status/2 is handled in
// common_monitoring.asl (ambient status).

+!review_patient_baselines
:   mean(glucose, Mg) & count(glucose, Ng) & Ng >= 15 &  // More data needed
    mean(spo2,    Ms) & count(spo2,    Ns) & Ns >= 15 &
    mean(hr,      Mh) & count(hr,      Nh) & Nh >= 15
<-  .print("[NON-CTRL-ENV] Patient baselines available (n>=15):", 
           " glucose=", Mg, " spo2=", Ms, " hr=", Mh,
           ". Threshold personalisation recommended.").

+!review_patient_baselines
<-  .print("[NON-CTRL-ENV] Insufficient history for threshold personalisation (need n>=15 per marker).").
