// ==========================================
// Controlled Environment Agent
// ==========================================
// Monitors the patient at home (controlled environment).
// Higher confidence in sensor readings, alerts on the first reading.
// Sensors used: the wearable (travels with the patient) and the home ambient
// sensors, which reach the patient only while at home. The smart-city sensors
// of the non-controlled environment are never used by this agent.
// Threshold origins: THRESHOLDS.md (none is clinically validated).

{ include("inc/common_monitoring.asl") }

// --- Initial beliefs
patient_id("patient_001").   // same patient as non_controlled_env_agent: one patient, two environments
own_environment(controlled).
peer_agent(non_controlled_env_agent).
log_tag("CTRL-ENV").

// --- Biomarker thresholds (tighter for controlled environment)
// CRITICAL thresholds aligned with emergency_coordinator
thr(glucose, critical_low, 40).  thr(glucose, critical_high, 400).
thr(glucose, low, 54).           thr(glucose, high, 180).
thr(spo2,    critical, 85).      // Severe hypoxia
thr(spo2,    low, 90).            // Hypoxia threshold
thr(hr,      critical_low, 35).  // Severe bradycardia
thr(hr,      critical_high, 150). // Severe tachycardia
thr(hr,      low, 40).            // Bradycardia
thr(hr,      high, 130).          // Tachycardia

// --- Home ambient (env_status): bad if ANY sensor is beyond its threshold;
// unknown if any of them has no current reading (see common_monitoring.asl).
ambient_sensor(pm25).          // EnvSensorArtifact
ambient_sensor(humidity).      // EnvSensorArtifact
ambient_sensor(co2).           // HomeSensorArtifact
ambient_sensor(temperature).   // HomeSensorArtifact
thr(pm25,        high, 35).    // µg/m3 — origin not documented (= US EPA 24-h PM2.5 standard)
thr(humidity,    low, 30).     // %     — origin not documented
thr(humidity,    high, 80).
thr(co2,         high, 1000).  // ppm   — owner decision 2026-11-07; historical ASHRAE odour-acceptability
                               //         value, NOT a health limit (ASHRAE position document 2022)
thr(temperature, low, 18).     // °C    — owner decision; WHO Housing and Health Guidelines 2018 (cold season)
thr(temperature, high, 26).    // °C    — owner decision; no WHO threshold for heat (comfort/overheating references)
// ambient_bad/2 is only queried for ambient_sensor/1 types.
ambient_bad(T, V) :- thr(T, high, H) & V > H.
ambient_bad(T, V) :- thr(T, low, L) & V < L.
// Noise, light and motion (HomeSensorArtifact) are recorded only.

// No confirmation counters at home: nothing is pending when a sensor is lost.
pending_confirmations(_, 0).

// --- Confidence weights (higher confidence in controlled env)
environment_weight(controlled,    0.98).
environment_weight(noncontrolled, 0.85).

env_weight(good, 1.00).
env_weight(bad,  0.90).

// --- Statistics and history
mean(glucose, 0.0). count(glucose, 0).
mean(spo2,    0.0). count(spo2,    0).
mean(hr,      0.0). count(hr,      0).

history(glucose, []).
history(spo2,    []).
history(hr,      []).

// --- Last known value per biomarker
last_value(glucose, 0, 0.0, 0, wearable, controlled).
last_value(spo2,    0, 0.0, 0, wearable, controlled).
last_value(hr,      0, 0.0, 0, wearable, controlled).

// --- Environment state: unknown until current readings of every home ambient
// sensor arrive (no invented initial values; see common_monitoring.asl).
env_status(unknown).

// --- Active environment (sent by environment_manager)
environment(controlled).

// --- Autostart
!start.

// --- Startup
+!start
<-  joinWorkspace("wks", _);
    focusWhenAvailable("env")[wsp("wks")]; focusWhenAvailable("home")[wsp("wks")]; focusWhenAvailable("store")[wsp("wks")]; focusWhenAvailable("emer_api")[wsp("wks")];
    .print("\n[CTRL-ENV] *************************************************************\n", 
           "[CTRL-ENV] Starting patient monitoring in CONTROLLED environment...\n",
           "[CTRL-ENV] *************************************************************");
    !maintain_patient_safety.

-!start
<-  
    .print("\n[CTRL-ENV] *************************************************************\n",
           "[CTRL-ENV] start plan failed — agent in degraded mode.\n",
           "[CTRL-ENV] *************************************************************").

// --- Environment update at startup (sent by environment_manager).
// Later transitions use the hand-over protocol (!hand_over / !take_over).
+environment(Environment)[source(S)] : S \== self
<-  -environment(Environment)[source(S)];
    .abolish(environment(_));
    +environment(Environment);
    .print("[CTRL-ENV] Environment updated to: ", Environment).

// Convenience alias: allow manual transition command from this agent REPL
// and delegate ownership of the transition to environment_manager.
+!force_transition(NewEnvironment)
<-  .print("[CTRL-ENV] Delegating manual transition request to environment_manager: ", NewEnvironment);
    .send(environment_manager, achieve, force_transition(NewEnvironment)).

// --- Biomarker readings from EnvSensorArtifact (wearable)
// Only processed while the patient is perceived in controlled (active_here,
// patient_environment/2 of EnvSensorArtifact); otherwise the
// non_controlled_env_agent is the one in charge and this agent ignores the reading.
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
    !close_alert_if_normal(Type, Value);
    !check_alert(Type);
    !followup_step(Type).

// Guard fails → input is invalid: log and discard (no failure propagation)
+!process_reading(Type, Value, Precision, Timestamp, _)
<-  .print("[CTRL-ENV] Invalid reading rejected: Type=", Type,
           " Value=", Value, " Precision=", Precision, " Ts=", Timestamp).

-!process_reading(Type, _, _, _, _)
<-  .print("[CTRL-ENV] Failed to process reading for ", Type, ". Ignoring.").

// --- Home ambient readings (PM2.5, humidity from EnvSensorArtifact; persisted there)
+env_reading(Type, V, _, Ts)
<-  !process_ambient_reading(Type, V, Ts).

// --- Smart-home sensor readings (HomeSensorArtifact): recorded in the history;
// co2 and temperature also enter the home ambient status.
+home_reading(Type, Value, Precision, Timestamp)
<-  !record_home_reading(Type, Value, Timestamp);
    !process_ambient_reading(Type, Value, Timestamp).

+!record_home_reading(Type, Value, Timestamp)
<-  update_env_record(Type, Value, Timestamp, controlled)[artifact_name("store"), wsp("wks")].
-!record_home_reading(Type, _, _)
<-  .print("[CTRL-ENV] WARNING: could not record home sensor ", Type, " in the history.").

// --- Mitigations and escalation (direct escalation in controlled env)

// Glucose: CRITICAL hypoglycaemia -> immediate escalation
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

// Glucose high: direct alert in controlled environment (no waiting for confirmation)
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, high, H) & V > H &
    env_status(Env) & not alert_covers(glucose, 1, V)
<-  !escalate(glucose, V, P, Ts, Src, Environment, Env).

// Glucose low: direct alert in controlled environment
+!check_alert(glucose)
:   last_value(glucose, V, P, Ts, Src, Environment) &
    thr(glucose, low, L) & V < L &
    env_status(Env) & not alert_covers(glucose, 1, V)
<-  !escalate(glucose, V, P, Ts, Src, Environment, Env).

// SpO2: critical -> direct alert
+!check_alert(spo2)
:   last_value(spo2, V, P, Ts, Src, Environment) &
    thr(spo2, critical, Crit) & V < Crit & env_status(Env) &
    not alert_covers(spo2, 2, V)
<-  !escalate(spo2, V, P, Ts, Src, Environment, Env).

// SpO2: low -> direct alert (no confirmation needed in controlled env)
+!check_alert(spo2)
:   last_value(spo2, V, P, Ts, Src, Environment) &
    thr(spo2, low, L) & V < L &
    env_status(Env) & not alert_covers(spo2, 1, V)
<-  !escalate(spo2, V, P, Ts, Src, Environment, Env).

// HR: critical high or low -> direct alert
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    ( thr(hr, critical_high, Hc) & V > Hc | thr(hr, critical_low, Lc) & V < Lc ) &
    env_status(Env) & not alert_covers(hr, 2, V)
<-  !escalate(hr, V, P, Ts, Src, Environment, Env).

// HR: high -> direct alert
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, high, H) & V > H &
    env_status(Env) & not alert_covers(hr, 1, V)
<-  !escalate(hr, V, P, Ts, Src, Environment, Env).

// HR: low -> direct alert
+!check_alert(hr)
:   last_value(hr, V, P, Ts, Src, Environment) &
    thr(hr, low, L) & V < L &
    env_status(Env) & not alert_covers(hr, 1, V)
<-  !escalate(hr, V, P, Ts, Src, Environment, Env).

// No alert condition matches: no-op
+!check_alert(_T) : true <- true.

// --- Escalation, alert life cycle, sensor loss, hand-over and
// !maintain_patient_safety: see inc/common_monitoring.asl.

// No confirmation counters in the controlled environment.
+!reset_confirmation_counters <- true.
+!on_sensor_lost(_) <- true.

+!review_patient_baselines
:   mean(glucose, Mg) & count(glucose, Ng) & Ng >= 10 &
    mean(spo2,    Ms) & count(spo2,    Ns) & Ns >= 10 &
    mean(hr,      Mh) & count(hr,      Nh) & Nh >= 10
<-  .print("[CTRL-ENV] Patient baselines available (n>=10):", 
           " glucose=", Mg, " spo2=", Ms, " hr=", Mh,
           ". Threshold personalisation recommended.").

+!review_patient_baselines
<-  .print("[CTRL-ENV] Insufficient history for threshold personalisation (need n>=10 per marker).").
