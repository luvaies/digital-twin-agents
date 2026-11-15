// ============================================================================
// Series driver -- cross-check of the temporal experiment (generated copy of
// scenarios/scenario_driver.asl, 2026-11-12). Identical, except that the pause
// after each step is step_ms(Ms) instead of 1000 ms, so a 300-step patient
// runs in about a minute. The goto pause (1500 ms) is unchanged, so every
// hand-over completes before the next step. Time-based behaviour (call
// cooldowns) is therefore compressed; it changes which external call is made,
// not whether an alert is raised or its severity.
// ============================================================================
step_wait(W) :- step_ms(W).
step_wait(1000) :- not step_ms(_).

+!start
<-  joinWorkspace("wks", _);
    ?scenario(Name);
    .print("[DRIVER] SCENARIO ", Name, " starting");
    .wait(2000);                      // let the other agents start
    !set_sensor_periods;
    !set_mode;
    ?spo2_seq(Seq);
    !run(Seq, 1).

+!set_mode
:   mode(noncontrolled)
<-  .print("[DRIVER] requesting transition to noncontrolled");
    .send(environment_manager, achieve, force_transition(noncontrolled));
    .wait(1500).
+!set_mode <- .print("[DRIVER] staying in controlled").

sensor_period_ms(P) :- sensor_period(P).
sensor_period_ms(2000) :- not sensor_period(_).
home_values(C, T) :- home_now(C, T).
home_values(650.0, 22.0) :- not home_now(_, _).
glucose_now(100.0).

+!set_sensor_periods
<-  ?sensor_period_ms(P);
    set_sensor_period("all", P)[artifact_name("env"), wsp("wks")];
    set_sensor_period("all", P)[artifact_name("home"), wsp("wks")];
    set_sensor_period("all", P)[artifact_name("non_ctrl_env"), wsp("wks")];
    .print("[DRIVER] sensor period ", P, " ms for every sensor").

+!run([], N)
<-  Steps = N - 1;
    .print("[DRIVER] END steps=", Steps);
    .wait(4000);                      // let in-flight intentions finish
    .print("[DRIVER] STOP");
    .stopMAS.

+!run([hold(_, 0) | Rest], N)
<-  !run(Rest, N).

+!run([hold(V, K) | Rest], N)
<-  !push_step(N, V);
    ?step_wait(W); .wait(W);
    N1 = N + 1;
    K1 = K - 1;
    !run([hold(V, K1) | Rest], N1).

+!run([goto(Env) | Rest], N)
<-  .print("[DRIVER] GOTO ", Env, " before step ", N);
    .send(environment_manager, achieve, force_transition(Env));
    .wait(1500);
    !run(Rest, N).

+!run([pollution(PM) | Rest], N)
<-  .print("[DRIVER] POLLUTION ", PM, " from step ", N);
    -pollution(_);
    +pollution(PM);
    !run(Rest, N).

+!run([home(C, T) | Rest], N)
<-  .print("[DRIVER] HOME co2=", C, " temperature=", T, " from step ", N);
    -home_now(_, _);
    +home_now(C, T);
    !run(Rest, N).

+!run([cancel_intensive(B) | Rest], N)
<-  .print("[DRIVER] CANCEL intensive monitoring of ", B, " before step ", N);
    .send(emergency, achieve, cancel_intensive_monitoring(B));
    .wait(500);
    !run(Rest, N).

+!run([g(G) | Rest], N)
<-  -glucose_now(_);
    +glucose_now(G);
    !push_step(N, 97.0, 75.0);
    -glucose_now(_);
    +glucose_now(100.0);
    ?step_wait(W); .wait(W);
    N1 = N + 1;
    !run(Rest, N1).

+!run([gap(0) | Rest], N)
<-  !run(Rest, N).

+!run([gap(K) | Rest], N)
<-  .print("[DRIVER] GAP no biomarker readings (", K, " s left)");
    !push_indoor_env;
    !maybe_pollution(N);
    ?step_wait(W); .wait(W);
    K1 = K - 1;
    !run([gap(K1) | Rest], N).

+!run([v(S, H) | Rest], N)
<-  !push_step(N, S, H);
    ?step_wait(W); .wait(W);
    N1 = N + 1;
    !run(Rest, N1).

+!run([S | Rest], N)
<-  !push_step(N, S);
    ?step_wait(W); .wait(W);
    N1 = N + 1;
    !run(Rest, N1).

+!push_step(N, S)
<-  !push_step(N, S, 75.0).

+!push_step(N, S, H)
<-  ?glucose_now(G);
    ?home_values(C, T);
    .print("[DRIVER] STEP ", N, " spo2=", S, " hr=", H, " glucose=", G, " pm25=12 humidity=55 co2=", C, " temperature=", T);
    !push_readings(N, S, H).

+!push_readings(N, S, H)
<-  !push_indoor_env;
    !maybe_pollution(N);
    ?glucose_now(G);
    push_reading(glucose, G, "mg_dl", 0.95, "wearable")[artifact_name("env"), wsp("wks")];
    push_reading(hr,       H,    "bpm",   0.95, "wearable")[artifact_name("env"), wsp("wks")];
    push_reading(spo2,     S,    "pct",   0.95, "wearable")[artifact_name("env"), wsp("wks")].

+!push_indoor_env : indoor_env(false) <- true.
+!push_indoor_env
<-  push_env_reading(pm25,     12.0, "ug_m3", 0.90)[artifact_name("env"), wsp("wks")];
    push_env_reading(humidity, 55.0, "pct",   0.90)[artifact_name("env"), wsp("wks")];
    ?home_values(C, T);
    push_home_reading(co2,         C, "ppm",     0.90)[artifact_name("home"), wsp("wks")];
    push_home_reading(temperature, T, "celsius", 0.95)[artifact_name("home"), wsp("wks")].

+!maybe_pollution(N)
:   pollution(PM)
<-  .print("[DRIVER] STEP ", N, " pollution=", PM);
    push_noncontrolled_env_reading(pollution, PM, "ug_m3", 0.65)[artifact_name("non_ctrl_env"), wsp("wks")];
    !maybe_aqi(N);
    push_noncontrolled_env_reading(humidity_outdoor, 62.0, "pct", 0.65)[artifact_name("non_ctrl_env"), wsp("wks")].
+!maybe_pollution(_) <- true.

+!maybe_aqi(N)
:   aqi(AQI)
<-  .print("[DRIVER] STEP ", N, " aqi=", AQI);
    push_noncontrolled_env_reading(air_quality_index, AQI, "aqi", 0.65)[artifact_name("non_ctrl_env"), wsp("wks")].
+!maybe_aqi(_) <- true.

-!start <- .print("[DRIVER] start plan failed").

!start.
