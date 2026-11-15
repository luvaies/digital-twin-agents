/* ==========================================
 * Sensor Simulator
 *
 * Simulates wearable, controlled-environment and smart-home sensor streams
 * by periodically calling operations on the CArtAgO artifacts:
 *
 *   EnvSensorArtifact (env):
 *     push_reading     — wearable biomarkers (glucose, SpO2, HR)
 *     push_env_reading — controlled-env sensors (PM2.5, humidity)
 *
 *   HomeSensorArtifact (home):
 *     push_home_reading — smart-home sensors (temperature, CO2, noise, light, motion)
 *
 *   NonControlledEnvSensorArtifact (non_ctrl_env):
 *     push_noncontrolled_env_reading — outdoor sensors
 *
 * Values are sent in deliberately mixed units to exercise the normalisation
 * layer in the artefacts:
 *   - glucose in mmol/L  (artefact converts to mg/dL, x18.0182)
 *   - spo2 in pct        (no conversion)
 *   - hr in bpm          (no conversion)
 *   - pm25 in ug_m3      (no conversion)
 *   - humidity in pct    (no conversion)
 *
 * An intentionally invalid spo2 reading (-5.0) is included in the first
 * cycle to verify that the artefact discards it without signalling the monitoring agents.
 * ==========================================
 */

+!start
<-  joinWorkspace("wks", _);
    .print("[SIM] Sensor simulator started.");
    !send_cycle(1).

// Main cycle: send normal readings every 5 seconds
+!send_cycle(Cycle)
<-  .print("[SIM] Cycle ", Cycle);
    // Biomarker readings (mixed units) — via EnvSensorArtifact
    push_reading(glucose, 5.5,  "mmol_L", 0.92, "cgm")[artifact_name("env"), wsp("wks")];
    push_reading(spo2,    98.0, "pct",    0.98, "wearable")[artifact_name("env"), wsp("wks")];
    push_reading(hr,      72.0, "bpm",    0.95, "wearable")[artifact_name("env"), wsp("wks")];
    // Environmental readings (controlled environment) — via EnvSensorArtifact
    push_env_reading(pm25,     12.0, "ug_m3", 0.90)[artifact_name("env"), wsp("wks")];
    push_env_reading(humidity, 55.0, "pct",   0.90)[artifact_name("env"), wsp("wks")];
    // Smart-home sensor readings — via HomeSensorArtifact
    push_home_reading(temperature, 22.0, "celsius", 0.95)[artifact_name("home"), wsp("wks")];
    push_home_reading(co2,         650.0, "ppm",    0.90)[artifact_name("home"), wsp("wks")];
    push_home_reading(noise,       42.0, "dba",     0.85)[artifact_name("home"), wsp("wks")];
    push_home_reading(light,       300.0, "lux",    0.90)[artifact_name("home"), wsp("wks")];
    push_home_reading(motion,      1.0,  "binary", 0.95)[artifact_name("home"), wsp("wks")];
    // Non-controlled environment readings (every 3 cycles = 15 seconds)
    !maybe_send_noncontrolled(Cycle);
    // Inject invalid reading on first cycle to test artefact validation
    !maybe_inject_invalid(Cycle);
    .wait(5000);
    Next = Cycle + 1;
    !send_cycle(Next).

// Failure recovery: restart cycle on unexpected plan failure
-!send_cycle(Cycle)
<-  .print("[SIM] Cycle ", Cycle, " failed. Restarting after 5s.");
    .wait(5000);
    !send_cycle(Cycle).

// Inject an invalid spo2 reading only on cycle 1 to exercise artefact validation
+!maybe_inject_invalid(1)
<-  .print("[SIM] Injecting invalid spo2=-5.0 (should be discarded by artefact)");
    push_reading(spo2, -5.0, "pct", 0.90, "wearable")[artifact_name("env"), wsp("wks")].
+!maybe_inject_invalid(_) <- true.

// Send non-controlled environment readings every 3 cycles (15 seconds)
// European spring conditions: temp 5-25°C, pollution 0-500 µg/m³, AQI 0-500
+!maybe_send_noncontrolled(Cycle)
:   Cycle mod 3 == 0
<-  .print("[SIM] Sending non-controlled env readings (15s interval)");
    // Pollution (PM2.5) - European standard µg/m³
    push_noncontrolled_env_reading(pollution, 35.0, "ug_m3", 0.65)[artifact_name("non_ctrl_env"), wsp("wks")];
    // Temperature - Spring range (5-25°C)
    push_noncontrolled_env_reading(temperature, 18.5, "celsius", 0.70)[artifact_name("non_ctrl_env"), wsp("wks")];
    // Outdoor humidity
    push_noncontrolled_env_reading(humidity_outdoor, 62.0, "pct", 0.68)[artifact_name("non_ctrl_env"), wsp("wks")];
    // Air Quality Index - European scale
    push_noncontrolled_env_reading(air_quality_index, 75.0, "aqi", 0.60)[artifact_name("non_ctrl_env"), wsp("wks")].
+!maybe_send_noncontrolled(_) <- true.

-!start
<-  .print("[SIM] start plan failed — agent in degraded mode.").

// Ignore all percepts from focused artifacts (simulator only writes, not reads)
+sensor_status(_, _) <- true.
-sensor_status(_, _) <- true.
+env_sensor_status(_, _) <- true.
-env_sensor_status(_, _) <- true.
+home_sensor_status(_, _) <- true.
-home_sensor_status(_, _) <- true.
+home_sensor_timeout(_) <- true.
+sensor_loss_prolonged(_) <- true.
+patient_environment(_, _) <- true.
-patient_environment(_, _) <- true.
+noncontrolled_sensor_status(_, _) <- true.
-noncontrolled_sensor_status(_, _) <- true.
+reading(_, _, _, _, _) <- true.
+env_reading(_, _, _, _) <- true.
+noncontrolled_env_reading(_, _, _, _) <- true.
+sensor_timeout(_) <- true.
+env_sensor_timeout(_) <- true.
+noncontrolled_sensor_timeout(_) <- true.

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
