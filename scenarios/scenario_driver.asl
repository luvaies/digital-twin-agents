// ============================================================================
// Scenario driver — deterministic replacement for sensor_simulator
// ============================================================================
// Pushes a fixed sequence of readings through the REAL artifacts, so the real
// monitoring agents and coordinator process them. No random values.
//
// Beliefs supplied by each scenarios/*.jcm:
//   scenario(Name)          label printed in the trace
//   mode(controlled | noncontrolled)
//   spo2_seq([V1, V2, ...]) one SpO2 value per step (one step per second);
//                           an element hold(V, K) stands for K steps of value V;
//                           v(S, H) is one step with SpO2 S and HR H;
//                           goto(Env) requests a transition to Env (no step);
//                           gap(K) is K seconds without ANY biomarker reading
//                           (ambient readings continue), to provoke a sensor loss;
//                           g(G) is one step with SpO2 97, HR 75 and glucose G;
//                           pollution(PM) changes the outdoor PM2.5 from now on (no step);
//                           home(CO2, T) changes the home CO2 and temperature (no step);
//                           cancel_intensive(B) sends the operator command
//                           !cancel_intensive_monitoring(B) to the coordinator (no step);
//                           the driver also plays the dispatcher of the emergency
//                           centre stub (phase M, no step; each waits 500 ms, asks,
//                           and waits another 500 ms):
//                           ask112(Q) asks Q about the last 112 call, from the
//                           dispatcher announced for it (dispatcher_query);
//                           ask112_as(ReqId, DispId, Q) asks Q with the request and
//                           dispatcher ids given (strings; dispatcher_query_as);
//                           ask112_wrong_dispatcher(Q) asks Q about the last 112
//                           call from dispatcher_x (dispatcher_query_wrong_dispatcher)
//   pollution(PM)           optional: outdoor PM2.5 pushed every step, followed by
//                           outdoor humidity 62 % (the two sensors of the outdoor
//                           ambient status)
//   aqi(AQI)                optional: outdoor air quality index pushed every
//                           step, right AFTER pollution
//
//   indoor_env(false)       optional: do not push the home ambient sensors
//                           (pm25, humidity, co2, temperature) at all
//
// Every sensor is pushed every step; the artifacts deliver the readings only
// while the patient is in the environment where the sensor is installed (home
// sensors at home, smart-city sensors outdoors; the wearable always).
// The expected send period of every sensor is set to sensor_period(Ms)
// (default 2000 ms, so a sensor is lost after 6 s without readings and a loss
// is prolonged after 20 s).
//
// Fixed per step: HR = 75 bpm (unless v(S, H)), glucose = 100 mg/dL (unless
// g(G)), precision 0.95, source wearable; home sensors pm25 = 12 ug/m3,
// humidity = 55 %, co2 = 650 ppm, temperature = 22 °C (unless home(CO2, T)).
// ============================================================================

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
    .wait(1000);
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

+!run([ask112(Q) | Rest], N)
<-  .wait(500);
    .print("[DRIVER] ASK112 ", Q, " before step ", N);
    dispatcher_query(Q)[artifact_name("emer_api"), wsp("wks")];
    .wait(500);
    !run(Rest, N).

+!run([ask112_as(ReqId, DispId, Q) | Rest], N)
<-  .wait(500);
    .print("[DRIVER] ASK112_AS ", ReqId, " ", DispId, " ", Q, " before step ", N);
    dispatcher_query_as(ReqId, DispId, Q)[artifact_name("emer_api"), wsp("wks")];
    .wait(500);
    !run(Rest, N).

+!run([ask112_wrong_dispatcher(Q) | Rest], N)
<-  .wait(500);
    .print("[DRIVER] ASK112_WRONG_DISPATCHER ", Q, " before step ", N);
    dispatcher_query_wrong_dispatcher(Q)[artifact_name("emer_api"), wsp("wks")];
    .wait(500);
    !run(Rest, N).

+!run([g(G) | Rest], N)
<-  -glucose_now(_);
    +glucose_now(G);
    !push_step(N, 97.0, 75.0);
    -glucose_now(_);
    +glucose_now(100.0);
    .wait(1000);
    N1 = N + 1;
    !run(Rest, N1).

+!run([gap(0) | Rest], N)
<-  !run(Rest, N).

+!run([gap(K) | Rest], N)
<-  .print("[DRIVER] GAP no biomarker readings (", K, " s left)");
    !push_indoor_env;
    !maybe_pollution(N);
    .wait(1000);
    K1 = K - 1;
    !run([gap(K1) | Rest], N).

+!run([v(S, H) | Rest], N)
<-  !push_step(N, S, H);
    .wait(1000);
    N1 = N + 1;
    !run(Rest, N1).

+!run([S | Rest], N)
<-  !push_step(N, S);
    .wait(1000);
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
