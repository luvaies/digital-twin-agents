# Digital Twin Agent

A multi-agent system built with [JaCaMo](https://jacamo-lang.github.io/) that implements a Digital Twin Agent (DTA) for human-centred health monitoring. It combines a continuous stream of sensor readings (simulated in this prototype), historical data and agent-based reasoning to monitor a person across controlled and non-controlled environments and to coordinate emergency responses.

The digital twin is a prototype: the readings come from simulated sensors, synchronisation goes one way (sensors → agents), the agents do not act on the person, and the model is not calibrated with real patient data.

This repository is part of a doctoral research project at [Universidade de Vigo](https://www.uvigo.gal/).

> **Research prototype.** This is not a medical device and must not be used for clinical decisions. See [doc/MEDICAL_DISCLAIMER.md](doc/MEDICAL_DISCLAIMER.md).

## Contents

- [Architecture](#architecture)
- [Requirements](#requirements)
- [Running the system](#running-the-system)
- [Decision logic](#decision-logic)
- [Contracts between agents and artifacts](#contracts-between-agents-and-artifacts)
- [Laboratory evaluation](#laboratory-evaluation)
- [End-to-end demonstration](#end-to-end-demonstration)
- [How to reproduce](#how-to-reproduce)
- [Notes for readers of the article](#notes-for-readers-of-the-article)
- [Project structure](#project-structure)
- [Known limitations](#known-limitations)

## Architecture

The system uses the JaCaMo stack: Jason (BDI agents) and CArtAgO (artifacts).

```text
                     Workspace wks
  ┌────────────────────────────────────────────────┐
  │ EnvSensorArtifact      HomeSensorArtifact      │
  │ NonControlledEnvSensorArtifact                 │
  │ HumanHistoryArtifact   EmergencyAPIArtifact    │
  └───────────────────────┬────────────────────────┘
                          │ signals and observable properties
       ┌──────────────────┼───────────────────┐
       ▼                  ▼                   ▼
controlled_env_agent  non_controlled_env_agent  emergency
       │                  │
       └── common_monitoring.asl (shared risk logic)

environment_manager: tracks the active environment, coordinates the hand-over
sensor_simulator:    injects synthetic readings
```

### Agents

| Agent | Source | Role |
|---|---|---|
| `controlled_env_agent` | `controlled_env_agent.asl` | Monitors the person at home (controlled environment): wearable + home sensors |
| `non_controlled_env_agent` | `non_controlled_env_agent.asl` | Monitors the person outdoors (non-controlled environment, e.g. a smart-city street): wearable + smart-city sensors, with confirmation counters before escalation |
| `emergency` | `emergency_coordinator.asl` | Resolves severity, applies case-based escalation and triggers the response |
| `environment_manager` | `context_manager.asl` | Tracks the active environment; transitions are manual and use a hand-over protocol between the monitoring agents |
| `sensor_simulator` | `sensor_simulator.asl` | Injects synthetic sensor readings |

### Artifacts

| Artifact | Key | Role |
|---|---|---|
| `EnvSensorArtifact` | `wks.env` | Wearable biomarkers (always in range) and the home PM2.5 and humidity sensors |
| `HomeSensorArtifact` | `wks.home` | Smart-home sensors (temperature, CO2, noise, light, motion) |
| `NonControlledEnvSensorArtifact` | `wks.non_ctrl_env` | Smart-city sensors (pollution, temperature, outdoor humidity, AQI) with degraded precision |
| `HumanHistoryArtifact` | `wks.store` | Shared historical record |
| `EmergencyAPIArtifact` | `wks.emer_api` | Stub for emergency services (logs and acknowledges immediately; contacts nobody) |

## Requirements

- Java 21 (configured through the Gradle toolchain)
- Python 3.10 or later, for the evaluation tools
- Gradle wrapper, included in the repository
- JaCaMo 1.3.0, fetched by Gradle

The Python tools use only the standard library.

## Running the system

```bash
# Run the multi-agent system
./gradlew run

# Compile only
./gradlew compileJava
```

### Environment model

- The **wearable** (SpO₂, heart rate, glucose) travels with the patient. Its
  readings are received in both environments and every valid reading is
  recorded in the history with the environment in which it was taken.
- The **home sensors** (PM2.5, humidity, CO2, temperature, noise, light,
  motion) are installed in the controlled environment, the patient's home.
  The **smart-city sensors** (pollution, temperature, outdoor humidity, AQI)
  belong to the non-controlled environment.
- A sensor reaches the patient only while the patient is in the environment
  where it is installed. Outside it, the sensor may keep emitting, but its
  readings are out of reception range: the artifact discards them (not
  signalled, not recorded) and reports the sensor as `out_of_range`. When the
  patient returns, the sensors wait for a new reading before being used again.
- Each monitoring agent uses only the ambient sensors of its own environment.

Environment transitions are manual. From the Jason mind inspector or another agent:

```jason
.send(environment_manager, achieve, force_transition(noncontrolled)).
.send(environment_manager, achieve, force_transition(controlled)).
```

See [TESTING.md](TESTING.md) for additional scenarios.

## Decision logic

### Risk score

The monitoring agents use a weighted heuristic risk score in [0, 1]. It is not
a probability and not a validated utility.

$$R = W_{dev} \cdot D + W_{trend} \cdot T + W_{env} \cdot (1 - C)$$

where $D$ is the deviation score, $T$ the trend score and $C$ the environmental confidence.

| Biomarker | $W_{dev}$ | $W_{trend}$ | $W_{env}$ |
|---|---|---|---|
| SpO₂ | 0.45 | 0.25 | 0.30 |
| Heart rate | 0.50 | 0.25 | 0.25 |
| Glucose | 0.50 | 0.30 | 0.20 |

Missing components are handled explicitly, without inventing values:

| Component | State | Meaning |
|---|---|---|
| Trend | `available` | at least five readings and a trend rule matches |
| | `insufficient_history` | fewer than five readings |
| | `indeterminate` | five readings, but no trend rule covers the pattern (for example SpO₂ 97, 97, 90, 91, 88) |
| Environment | `available` | ambient status `good` or `bad` |
| | `unknown` | some ambient sensor of the agent's environment has no current reading |

- A missing trend (`insufficient_history`, `indeterminate`) gives its weight to the deviation term.
- An `unknown` ambient is never treated as good: the score uses the penalty of the worst known state (`bad`) with the normal environment weight, so `unknown` scores exactly as `bad`, never as `good` and never above `bad` (decision of the project owner; see [CHANGELOG.md](CHANGELOG.md) for the previous rule).

Trend detectors may match simultaneously. The agent selects exactly one score
using the explicit priority: rapidly worsening (1.00), gradually worsening
(0.75), improving (0.25), stable abnormal (0.50), then stable normal (0.00).
For example, an improving reading also matching stable abnormal is classified
as improving. This priority is a prototype design policy, not clinically
validated; patterns matching no detector remain `indeterminate`.

The ambient status of each agent is derived only from current readings of the
sensors of its own environment. It is `bad` if any of them is beyond its
threshold, and `unknown` if any of them has not reported since the patient
entered the environment, has timed out (`lost`) or is out of range.

| Environment | Sensors | Bad if |
|---|---|---|
| Home (`controlled_env_agent`) | PM2.5, humidity, CO2, temperature | PM2.5 > 35 µg/m³, humidity < 30 % or > 80 %, CO2 > 1000 ppm, temperature < 18 °C or > 26 °C |
| Outdoors (`non_controlled_env_agent`) | pollution (PM2.5), outdoor humidity | PM2.5 > 50 µg/m³, humidity < 20 % or > 90 % |

Noise, light, motion, outdoor temperature and AQI are recorded but not used in
decisions. The origin of every threshold, and the fact that none is clinically
validated, is recorded in [THRESHOLDS.md](THRESHOLDS.md).

If the score still cannot be computed, the alert is sent anyway with
`RiskScore = unavailable` and the coordinator decides by thresholds only. A
risk-score problem never blocks an alert that meets a threshold.

| Score | Level |
|---|---|
| ≥ 0.80 | Critical |
| ≥ 0.60 | Urgent |
| ≥ 0.30 | Warning |
| < 0.30 | Monitor |

### Alert thresholds

| Biomarker | Critical | Low or high |
|---|---|---|
| SpO₂ | < 85 % | < 90 % |
| Heart rate | < 35 or > 150 bpm | < 40 or > 130 bpm |
| Glucose | < 40 or > 400 mg/dL | < 54 or > 180 mg/dL (> 200 in the non-controlled environment) |

### Escalation

- **Active environment:** where the patient is, is perceived from the environment: `EnvSensorArtifact` publishes `patient_environment(Env, Seq)`, set by `environment_manager` at each transition. Each monitoring agent processes biomarker readings, and acts on sensor events, only while it perceives its own environment there. Since both monitors perceive the same property, a delayed or lost message cannot leave two monitors active, or none.
- **Controlled environment:** a reading beyond an alert threshold triggers a direct alert.
- **Non-controlled environment:** critical SpO₂ and heart-rate readings need two confirmations. Low and high readings need three. Critical glucose escalates immediately. Confirmations are consecutive readings beyond a threshold in the same direction; critical and non-critical readings of the same direction share the counter. A normal reading, a reading in the opposite direction, a sensor loss or a change of environment resets it. There is no separate time window: since a sensor is lost after three expected periods without a reading, two consecutive confirmations are never further apart than that.
- **Alert life cycle:** each biomarker has at most one open alert, with a direction (low or high) and a tier (1 beyond the low/high thresholds, 2 beyond the critical thresholds). In the same direction, a reading of the same or a lower tier does not alert again, but a higher tier does. An abnormal reading in the opposite direction can create a new alert at any tier, subject to the environment's confirmation policy. The alert closes when the value returns to the normal range.
- **Alert delivery:** every alert has an id. The coordinator replies `accepted`, then `completed(Action, Episode)` or `failed(Reason)`. Without a terminal reply within 5 s, or on `failed`, the same alert (same id) is resent, up to three attempts in total; the coordinator treats a repeated id idempotently. After the last attempt the originating monitor marks the delivery failed, releases the matching open alert and notifies the other monitor, which confirms the notification and releases only an alert with that same id. The notification is retried up to three times at one-second intervals; if not confirmed, an error is logged and `failure_notice_unconfirmed(Id)` is retained until a late confirmation arrives. Subsequent abnormal readings may create a new alert.
- **Combined factors:** outdoors, an urgent SpO₂ alert below 92 % with a current pollution reading above 50 µg/m³ adds a 112 call. It is evaluated both when the coordinator calls the doctor and when the doctor was called recently and the family is notified instead; the stored episode is updated to severity critical, action `call_doctor_and_112` or `notify_family_and_112`. The 112 cooldown is respected: if 112 was called for that biomarker less than 5 minutes ago it is not called again, and the trace says so. The pollution value is used only while its sensor is active. There is no equivalent rule at home. Because no alert is raised above 90 %, the rule applies in practice to SpO₂ 85–90 %.
- **Final severity:** the coordinator takes the highest of the threshold and risk assessments.
- **Follow-up:** after each triage, the alerting agent records the outcome of the episode: *improved* if the value returns to the normal range, *worsened* if a higher-tier alert in the same direction follows, *stable* if neither happens within three applicable readings. A reading in the opposite direction does not count towards stability; when that condition is confirmed and creates an alert, the previous follow-up is superseded without inferring an outcome. A delayed completion cannot start a follow-up for an alert that has since been superseded. These are observations after the triage, not evidence that the action caused them.
- **Case-based reasoning:** the coordinator retrieves the five most similar past episodes of the same patient whose outcome was observed (episodes still `pending` or only acknowledged, `no_data`, are excluded). If at least three have the current severity and at least 60 % of them worsened, the severity is raised one level. Past cases never lower it. Cases with the same severity may have received different actions because of the cooldowns. Episodes are kept in memory only (at most 200) and are lost on restart.
- **Sensor timeout:** a sensor is `lost` after three expected send periods without a reading (wearable and home sensors 5 s, smart-city sensors 15 s in the main application), the same in both environments.
- **Sensor loss:** when a wearable sensor is lost, the active monitoring agent reports `handle_sensor_loss` to the coordinator, without any measurement value. The coordinator asks the family or caregiver to check on the patient if an alert for that biomarker is open, if readings beyond a threshold were awaiting confirmation (`pending(N)`), or when the loss becomes prolonged (ten expected periods without a reading). Otherwise it only records the loss. A sensor loss alone never calls 112. This policy is pending clinical validation.
- **Backup sensors:** a candidate backup device is configured for SpO₂ and heart rate, but no backup-sensor integration exists. The agents record `fallback(Type, unavailable(...))` and do not claim that a backup is in use.
- **Intensive monitoring:** when the coordinator notifies the family (warning), it asks the agent that raised the alert to intensify the monitoring of that biomarker. While active, outdoors one reading beyond a threshold is enough to alert for it, instead of two or three; at home alerts are already raised on the first reading, so there it has no additional effect. It concerns the wearable, so it moves with the hand-over. It lasts until an operator cancels it on the coordinator with `!cancel_intensive_monitoring(Biomarker)`. Sampling rates and thresholds are not changed. Pending clinical validation.
- **Environment hand-over:** on a manual transition the manager first publishes the new patient environment (this activates the incoming monitor) and then asks the outgoing monitor to hand over its open alerts and their ids, follow-ups, intensive monitoring and recent history. The incoming monitor **merges** that state into its own: until it arrives it already processes readings with whatever state it has (agreed policy), so for each biomarker a newer local alert or follow-up is kept, and the transferred history is appended after the local readings. Pending deliveries remain with their originating agent. Each monitor remembers failed ids so a delayed snapshot cannot restore a known failed alert. Superseded hand-overs are ignored using the transition sequence, and a delayed hand-over for an environment the patient has already left again is ignored by the agent that is active again, which keeps its state. If no confirmation arrives within 5 s, the manager logs an error; nothing is forced, and a late state is still merged.

Emergency calls use cooldowns: 5 minutes for 112, 2 minutes for a doctor and 1 minute for family.

## Contracts between agents and artifacts

| From → to | Message or percept | Notes |
|---|---|---|
| `EnvSensorArtifact` → agents | `reading(Type, Value, Precision, Ts, Source)` | Value in canonical units |
| `EnvSensorArtifact` → agents | `env_reading(Type, Value, Precision, Ts)` (home PM2.5, humidity) | Only while the patient is at home |
| sensor artifacts → agents | `sensor_status(Type, S)` (wearable), `env_sensor_status(Type, S)` (home PM2.5, humidity), `home_sensor_status(Type, S)`, `noncontrolled_sensor_status(Type, S)`; S = `out_of_range\|waiting\|active\|lost`; signals `sensor_timeout`, `env_sensor_timeout`, `home_sensor_timeout`, `noncontrolled_sensor_timeout(Type)` and `sensor_loss_prolonged(Type)` (wearable) | Common logic in `RangedSensorArtifact`. `lost`: no reading for 3 × the expected period (`set_sensor_period(Type \| "all", Ms)`), including a sensor that never reported; prolonged after 10 ×. `out_of_range`: installed in another environment. Detection only; agents decide what to do |
| `HomeSensorArtifact` → agents | `home_reading(Type, Value, Precision, Ts)` | Only while the patient is at home |
| `NonControlledEnvSensorArtifact` → agents | `noncontrolled_env_reading(Type, Value, Precision, Ts)` | Only while the patient is outdoors; the timeout counts from entering it |
| `environment_manager` → sensor artifacts | `set_patient_environment(Env, Seq)` on `env`, `set_environment(Env)` on `home` and `non_ctrl_env` | Decides which sensors are in range |
| monitoring agent → `emergency` | `handle_emergency(AlertId, Patient, Type, Value, Env, Conf, History, RiskScore, RiskLevel, EnvStatus)` | AlertId = `alert(Agent, N)`: N continues a sequence that starts at the agent's start time in ms (`alert_id_base/1`), so ids are unique across restarts of a monitor (assuming the clock does not go back). Value always numeric; RiskScore/RiskLevel may be `unavailable`; EnvStatus may be `unknown` |
| `emergency` → monitoring agent | `alert_status(AlertId, accepted \| completed(Action, Episode) \| failed(Reason))` | Episode is `none` if it could not be stored |
| monitoring agent → `emergency` | `handle_sensor_loss(Patient, Type, Env, open(Tier) \| pending(N) \| prolonged \| none)`, `handle_sensor_restored(Patient, Type)` | No measurement value |
| `emergency` → alerting agent | `intensify_monitoring(Biomarker)`; both agents: `cancel_intensive_monitoring(Biomarker)` | An agent that is no longer active forwards the request to the active one |
| monitoring agent → `emergency` | `episode_outcome(Episode, improved \| worsened \| stable)` | Follow-up observation |
| `environment_manager` → `EnvSensorArtifact` | `set_patient_environment(Env, Seq)` → observable property `patient_environment(Env, Seq)` | Set before the hand-over is requested; the monitors derive `active_here` from it |
| `environment_manager` → outgoing agent | `hand_over(NewEnv, handover(Manager, Seq))` | Outgoing agent → incoming: `take_over(NewEnv, state(Alerts, FollowUps, Histories, Intensive, AlertRefs), …)`, where each `alert_ref(Type, Id, Direction)` preserves the alert's direction; incoming → manager: `takeover_done(NewEnv, Seq)` |
| originating monitor → peer | `failed_alert_notice(AlertId, Type)` | The peer records the failed id, releases its matching open alert and replies `failed_alert_ack(AlertId)`; duplicates are safe |
| `emergency` → `EmergencyAPIArtifact` | `call_112`, `call_doctor`, `notify_family` (…, `RequestId`), `request_sensor_check(Patient, Type, Env, RequestId)` | The request id (the alert id) comes back in `emergency_ack`, `doctor_ack`, `family_ack(Type, RequestId)`. The stub acknowledges immediately |
| `emergency` → `HumanHistoryArtifact` | `store_episode`, `update_outcome`, `update_episode`, `query_similar_cases(Patient, …)`, `get_episode_summary(Patient, Type, Out)` | `no_data` never overwrites an observed outcome; `update_outcome` fails for an unknown episode. `get_episode_summary` is read only: `[total, improved, worsened, stable, unresolved]`, unresolved = `pending` or `no_data` |
| `emergency` → `EmergencyAPIArtifact` (dialogue) | `announce_proxy(RequestId, "dta", Patient)` before every `call_112`; `answer_query(RequestId, QueryId, QType, Status, Value, Source, Speaker)` | Status `answered`, `unknown` or `refused`; Source `latest_reading`, `history` or `none`; Speaker `dta_for(<Patient>)`, or `dta` when the query is not for a call of this coordinator. The stub logs (`CALLER`, `ANSWER`) and decides nothing |
| `EmergencyAPIArtifact` → `emergency` (dialogue) | signals `dispatcher_identity(RequestId, DispatcherId)` (after `emergency_ack`), `emergency_query(RequestId, DispatcherId, QueryId, QType)` | Dispatcher ids `dispatcher_1`, `dispatcher_2`, … in call order: a correlation, not an authentication. Queries come from the scenario script (`dispatcher_query`, `dispatcher_query_as`, `dispatcher_query_wrong_dispatcher`); a query without any 112 call is dropped |

Ownership of duplicated state: the active environment is decided by
`environment_manager` and published as `patient_environment/2` on
`EnvSensorArtifact`, which is the single source the monitors perceive (their
`environment/1` belief follows it); open alerts, follow-ups, histories and confirmation counters
belong to the active monitoring agent and move with the hand-over; running
statistics are kept per agent and, separately, by `EnvSensorArtifact` in the
store; episodes belong to `HumanHistoryArtifact` (in memory only).

## Laboratory evaluation

The evaluation is exploratory and uses fully synthetic data. It does not establish clinical performance.

### What is evaluated

`experiment.jcm` runs a reduced pipeline: `experiment_runner` scores each reading independently and logs an alert when the risk score exceeds 0.50.

It does **not** use history, trend, confirmation counters, case-based reasoning, combined factors or the production monitoring agents. Each episode is an independent reading.

With the configured weights, the rule is equivalent to:

```text
alert = SpO2 < 90  OR  HR > 130  OR  HR < 40
```

The environment changes the risk score, but not this alert decision. Differences between environments therefore come from sensor noise.

The baseline is a NEWS2-inspired threshold rule (`HR > 100` or `SpO2 < 94`). It is not the full NEWS2 score.

### Synthetic data

`tools/generate_episodes.py` generates 5000 episodes with `seed=42`:

| Parameter | Value |
|---|---|
| Biomarkers | HR and SpO₂, selected with equal probability |
| Emergency sampling rate | 0.10 |
| Normal distributions | HR ~ N(80, 12²), clipped to [55, 100]; SpO₂ ~ N(97, 1.5²), clipped to [94, 100] |
| Emergency distributions | HR ~ N(130, 8²), clipped to [121, 155]; SpO₂ ~ N(87, 2.5²), clipped to [80, 93] |
| Sensor noise | σ = 2.0 controlled; σ = 5.0 non-controlled |
| Clinical noise | σ = 0.10 |
| Label model | $P(y=1) = \sigma(\beta(s-\theta))$, with β = 8 and θ = 0.50 |
| Environment switching | Every 15–25 episodes |

Latent severity uses the true physiological value, before sensor noise:

- HR: $(x - 70) / 80$
- SpO₂: $(98 - x) / 18$

Labels are generated in advance and passed through the agent without being recomputed.

### Reproducing the results

`experiment_log.csv` is opened in append mode, so **delete it before every run**. Otherwise, results from different runs are combined.

```bash
rm -f experiment_log.csv
./gradlew runExperiment
wc -l experiment_log.csv
python3 tools/analyze_trl4.py --bootstrap --B 1000
```

The log must contain 5001 lines: one header and 5000 decisions.

`./gradlew runExperiment` also runs `tools/analyze_trl4.py --bootstrap` when it finishes (B = 1000 by default), so the last command only repeats that analysis explicitly.

To run the multi-seed and sensitivity analyses:

```bash
python3 tools/reanalysis.py .
```

This writes `tools/reanalysis_results.json`. The script reimplements the decision rule in Python for repeated analysis, so it does not run JaCaMo.

### Temporal experiment

`tools/temporal_experiment.py` is a separate, reduced simulation of patient time series (30 seeds × 200 patients × 300 steps, 50 % with one 40-step deterioration episode). It compares three alerting variants: the NEWS2-inspired baseline, the single-reading rule above and the monitoring agents (direct alerts at home, confirmations outdoors, one open alert per biomarker, state handed over on a change of environment). For the agents' alerts it also reports the severity the coordinator assigns (thresholds and risk score, without the CBR), with and without the trend term. The rules are transcribed from the `.asl` files into Python; it does not run JaCaMo. Its assumptions and the differences from the agents are listed in the results files.

```bash
python3 tools/temporal_experiment.py --test   # unit tests only
python3 tools/temporal_experiment.py          # tests, then the experiment
python3 tools/temporal_posthoc.py             # post hoc analyses
```

The transcription corresponds to the current code. With the current weights the risk score cannot change the severity of an HR or SpO₂ alert: every such alert is at least urgent by threshold, and the highest score an urgent alert can reach is 0.744, below the 0.80 needed for critical (unit test `test_risk_cannot_raise_urgent_hr_spo2`). It changes decisions only for glucose and in the laboratory pipeline.

The transcription is cross-checked against the real agents in `tools/jacamo_crosscheck/`: the same simulated patients (200 of them, first 40 of seeds 0–4) are run through the production JaCaMo agents, one JVM per patient, and their alerts are compared one by one with the alerts the transcription predicts (written before the runs). Result (2026-11-12, 200 runs on a clean commit, all exit 0): the agents raised the 518 predicted alerts and no other, identical in step, biomarker, value, tier, risk score and trend state; the severity of every stored episode equals the predicted one (the CBR raised none); the detection rate, delay and false alarms computed from the agents' alerts equal those of the transcription on these patients. This checks the alerts of the implemented policy (`confirm`); `baseline` and `single` are alternative policies that no agent implements. In these runs the ambient is always good and glucose stays normal. See `tools/jacamo_crosscheck/README.md` and `results.md`.

`tools/temporal_posthoc.py` contains analyses defined **after** inspecting the main temporal results: alerting-step rates without a refractory period, a chance-detection control and a sensitivity analysis with AR(1) autocorrelated noise. They are reported separately and do not replace the main temporal results.

### Generated files

| File | Content |
|---|---|
| `dta_input.csv` | Generated episodes and labels |
| `experiment_log.csv` | Decisions logged by the agent |
| `dta_results.tex` | Main results table |
| `dta_bootstrap.tex` | Bootstrap confidence intervals |
| `tools/reanalysis_results.json` | Multi-seed, sensitivity and label analyses |
| `tools/temporal_results.json`, `tools/temporal_results.md` | Temporal experiment |
| `tools/temporal_posthoc_results.json`, `tools/temporal_posthoc_results.md` | Post hoc temporal analyses |

## End-to-end demonstration

The laboratory evaluation uses a reduced pipeline. The end-to-end demonstration runs the complete chain with the real JaCaMo agents and artifacts: sensor artifacts, monitoring agents, emergency coordinator (thresholds, risk score and case-based reasoning) and emergency API. A deterministic driver (`scenarios/scenario_driver.asl`) replaces `sensor_simulator` and pushes a fixed sequence of readings, one per second.

| Scenario | Environment | Purpose |
|---|---|---|
| `s1_normal` | controlled | No false alarm |
| `s2_controlled` | controlled | Direct alert |
| `s3_noncontrolled` | non-controlled | Three-reading confirmation before escalation |
| `s4a_combined_91` | non-controlled | Borderline SpO₂ with high pollution |
| `s4b_combined_88` | non-controlled | Combined factors escalate to 112 |
| `s4c_combined_aqi` | non-controlled | Pollution and AQI handled separately |
| `s5a_reopen_controlled` | controlled | Alert closes on recovery, reopens and re-escalates |
| `s5b_reopen_noncontrolled` | non-controlled | As above, with confirmations |
| `s6_cbr_escalation` | controlled | Case-based reasoning escalates after repeated worsening (about 6.6 min) |
| `s7_trend_indeterminate` | controlled | SpO₂ 97, 97, 90, 91, 88, 88: the first 88 alerts although no trend rule covers the pattern |
| `s8_sensor_loss` | controlled | Biomarker sensors stop during an open alert, then recover |
| `s9_env_unknown` | non-controlled | No home ambient readings: the outdoor agent uses only the smart-city sensors, so its ambient is good |
| `s10_handoff` | controlled → non-controlled → controlled | Open alert and follow-up handed over and back |
| `s11_no_coordinator` | controlled | Coordinator absent: retries, failure and a new alert |
| `s12_hr_direction` | non-controlled | HR 160 then 30 bpm are not two confirmations |
| `s13_home_ambient` | controlled | CO2 and temperature make the home ambient bad |
| `s14_reception_range` | controlled → non-controlled → controlled | Each environment's sensors reach the patient only there; the wearable is recorded in both |
| `s15_intensive` | non-controlled | Intensive monitoring: one confirmation, kept across hand-overs, manual cancellation |
| `s16_combined_cooldown` | non-controlled | Combined factors respect the 112 cooldown |
| `s17_combined_after_doctor` | non-controlled | Combined factors add 112 after a recent doctor call |
| `s18_loss_pending` | non-controlled | Sensor loss with readings awaiting confirmation, then prolonged loss |
| `s19_dialogue_112` | controlled | The coordinator presents itself to the 112 stub as the patient's automatic representative and answers four dispatcher questions |
| `s20_dialogue_limits` | controlled | Dialogue limits: a query type not authorised, a query on another call and one from another dispatcher are refused |

```bash
# Run one scenario and store its trace in scenario_results/raw/<scenario>_<label>.log
scenarios/run_scenario.sh s2_controlled myrun

# s6 takes about 6.6 minutes; raise the 180 s safety timeout
SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh s6_cbr_escalation myrun

# Rebuild the summary from all traces
python3 scenarios/extract.py
```

Regression tests on the real Jason/CArtAgO runtime cover rules, the coordinator contract, context transitions, failed alert hand-over, an absent peer, delayed completion, opposite-direction alerts, hand-over faults (delay beyond the timeout, rapid return, lost confirmation, readings before the state arrives), a monitor restarted at run time and the dialogue with the 112. They include real retry timeouts and can take over a minute:

```bash
tests/run_tests.sh
```

The expected results were written in `scenarios/EXPECTED.md` before each phase of runs. `scenarios/extract.py` reads the traces with regular expressions, without recomputing any decision, and checks them against those expectations. Current result (phase M, 2026-11-15): the 23 scenarios run three times each on one commit, 492 of 492 checks passed (including the 363 checks of phase L on S1–S18 and the dialogue answers of S19 and S20), and the decisions were identical across the three runs in every scenario. One risk score of S15 depends on the order in which readings of the same step arrive (0.645 with the ambient read as `unknown` right after a hand-over, 0.617 otherwise): phase M observed 0.645 in its three runs, phase L once in three; the triage is the same. [scenario_results/REPORT.md](scenario_results/REPORT.md) describes the method, every phase (A–M) and what the evidence does and does not support.

| File | Content |
|---|---|
| `scenario_results/REPORT.md` | Summary of the demonstration |
| `scenario_results/summary.md` | Checks and timelines per run (`python3 scenarios/extract.py` regenerates it, and `summary.json` with every extracted event) |
| `scenario_results/raw/*.log` | Unedited traces of phase M: the 23 scenarios × 3 runs |
| `scenario_results/s15_order_dependence/*.log` | Unedited traces of S15 in phase L (3 runs, clean tree) and phase M (3 runs, the same files as in `raw/`): the order-dependent risk score at step 10 is 0.645 in `l_run1` and in the three `m` runs, 0.617 in `l_run2` and `l_run3` |
| `scenario_results/check112.py`, `scenario_results/check112_S1-S18_m.txt` | Count of the 112 calls in the phase M traces of S1–S18 and check that a `CALLER` line precedes each one; output: 9 calls per run |

The scenarios use one synthetic patient and fixed sequences. They show that the decision chain works as designed; they do not measure clinical performance, and trace timestamps are not response times.

**Traces in this repository.** Only the traces of phase M and the S15 traces of phase L listed above are included. The traces of the earlier phases that [scenario_results/REPORT.md](scenario_results/REPORT.md) describes (A–L) are not, and `summary.md` was generated from the included traces, so it covers phase M only. Every trace starts with a header `# scenario=… label=… commit=<hash> dirty=<n>`: the hashes are commits of the original local development repository, which do not exist in this repository (it has a single commit); REPORT.md maps them to the phases. `src/` is byte-identical to development commit `4e03fe5`, on which the phase M traces were produced; `scenarios/` adds, in release 1.1.0, the ablation wrappers and sections N and O of EXPECTED.md (see CHANGELOG.md for the development commits of the ablation traces). `SHA256SUMS` lists the SHA-256 hashes of `src/` and `scenarios/` (`sha256sum -c SHA256SUMS`).

## How to reproduce

**Requirements.** Java 21 (Gradle selects it through the toolchain), JaCaMo 1.3.0 (Jason 3.3, CArtAgO 3.1; downloaded by Gradle on the first build, which needs network access), Python 3.10 or later with the standard library only, and the bash utilities `timeout` and `git` for the scripts. Development and the runs reported here used Linux.

```bash
./gradlew compileJava                  # build
sha256sum -c SHA256SUMS                # src/ and scenarios/ unchanged
```

**Regression tests** (14 test agents, 140 checks; real retry timeouts, several minutes in total). The script prints the `[TEST]` lines of each test and exits 0 only if every summary reports `failed=0`:

```bash
tests/run_tests.sh < /dev/null
```

**Scenarios.** `scenarios/run_scenario.sh <scenario> <label>` runs one scenario in a new JVM and writes its trace to `scenario_results/raw/<scenario>_<label>.log`. The extractor assigns the checks by label: a label `m_run<N>` gets the checks of EXPECTED §M (other labels are listed but not checked). Use a git checkout with no changes under `src/`, otherwise the header records `dirty>0` and the check of a clean run fails.

```bash
scenarios/run_scenario.sh s1_normal m_run4 < /dev/null
SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh s6_cbr_escalation m_run4 < /dev/null   # about 6.6 min
scenarios/run_scenario.sh s19_dialogue_112 m_run4 < /dev/null
python3 scenarios/extract.py           # regenerates summary.md and summary.json; prints FALLO lines for failed checks
python3 scenario_results/check112.py 'Emergency services dispatched' \
    $(ls scenario_results/raw/*_m_run[123].log | grep -v '/s19_\|/s20_')   # 9 calls per run
```

The new run is also compared with the existing three in the "Phase M: repeatability of the decisions" section of `summary.md`. Running `extract.py` without new traces regenerates the committed `summary.md` unchanged.

**Laboratory evaluation, temporal experiment and cross-check.** See [Reproducing the results](#reproducing-the-results) and [Temporal experiment](#temporal-experiment): `./gradlew runExperiment` after deleting `experiment_log.csv` (5000 decisions, bootstrap B = 1000), `python3 tools/reanalysis.py .` (the single-reading rule against the logged decisions, and the 30 regenerated datasets of seeds 0–29, generated in memory and not stored), `python3 tools/temporal_experiment.py` (30 seeds × 200 patients) and `python3 tools/temporal_posthoc.py`. The JaCaMo cross-check of the temporal experiment (200 patients) is described in `tools/jacamo_crosscheck/README.md`; its traces are in `tools/jacamo_crosscheck/raw/`.

## Analyses added in release 1.1.0

These analyses support the revised article. `src/` is unchanged; designs and expectations were written before the runs (see CHANGELOG.md).

- **Ablation in the temporal simulation.** `python3 tools/ablation_experiment.py` (all seeds and noise scenarios; `--quick` for 3 seeds, `--test` for the unit tests) writes `tools/ablation_results.md` and `.json`, starting with the reproduction of the published temporal results. Design and hypotheses: `tools/ABLATION_DESIGN.md`.
- **Ablation on JaCaMo.** Run each wrapper scenario of `scenarios/ablation/` three times, for example `SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh ablation/a1_s6_no_cbr abl_run1 < /dev/null`, and check the traces with `python3 scenarios/extract_ablation.py` against sections N and O of `scenarios/EXPECTED.md`. Results: `scenario_results/ABLATION_REPORT.md`.
- **Properties of the formal description.** `python3 tools/check_properties.py` checks P1-P7 (`docs/PROPERTIES.md`) on every trace and writes `tools/properties_results.md`.
- **Timing and autonomy.** `python3 tools/timing_probe.py` reads the release traces and writes `tools/timing_results.md`. The age of the reading at the alert decision comes from a field computed by the agents; the other measures come from trace log times (1 ms resolution, upper bounds of the events).
- **Sequence diagram of S10.** `python3 tools/s10_sequence.py` regenerates `docs/s10_sequence.tex` from the trace; `docs/s10_sequence.pdf` is the compiled figure.

## Notes for readers of the article

### Listings and code

Line numbers refer to the files of this release (`src/` as listed in `SHA256SUMS`).

| Listing in the article | Code |
|---|---|
| Activation of a monitoring agent | `src/agt/inc/common_monitoring.asl:623-637` |
| Combined-risk escalation | `src/agt/emergency_coordinator.asl:437-457` |
| Case-based reasoning (CBR) | `src/agt/emergency_coordinator.asl:215-260` |
| Dialogue with the emergency centre | `src/agt/emergency_coordinator.asl:606-682` |
| A1 | `src/env/digital_twin/NonControlledEnvSensorArtifact.java:132-187` |
| A2 | `src/agt/inc/common_monitoring.asl:285-299` |
| A3 | `src/agt/inc/common_monitoring.asl:258-282`; `conf_factor` at line 149 |
| A4 | `src/agt/inc/common_monitoring.asl:452-530` |

The excerpts shorten comments and some omit log messages. The listings of the activation and of the CBR also omit two elements that do not change the result: the line `-patient_environment(_, _) <- true.` that follows the activation plans (line 638), and the CBR plan for an empty list of cases (lines 209-210). With no cases, the general CBR plan also keeps the severity, because 0 is below `cbr_min_cases(3)`.

### Ambient factors

`environment_weight/2` and `env_weight/2` are not declared in the shared file. Each monitoring agent declares them (`controlled_env_agent.asl:52-56`, `non_controlled_env_agent.asl:45-49`). The shared rule `conf_factor` (`common_monitoring.asl:149`) looks them up in the beliefs of the agent that evaluates it, so the same rule gives the home values in the controlled agent and the outdoor values in the non-controlled agent:

| Agent | `environment_weight` of its own environment | `env_weight` good / bad |
|---|---|---|
| `controlled_env_agent` (home) | 0.98 | 1.00 / 0.90 |
| `non_controlled_env_agent` (outdoors) | 0.70 | 0.95 / 0.75 |

Each agent also declares a weight of 0.85 for the other environment, which is not used in normal operation. An agent processes readings only while `active_here` holds (`controlled_env_agent.asl:115`, `non_controlled_env_agent.asl:127`). The environment it passes to the risk computation is its belief `environment/1`, which while the agent is active is set to its own environment (`common_monitoring.asl:626-628`).

The pipeline of Appendix B (`experiment_runner.asl`) does not use `conf_factor`. Its risk plans (`experiment_runner.asl:148-187`) apply environment weights of 0.98 (controlled) and 0.70 (non-controlled) and a fixed ambient factor of 0.95.

### Number of checks

`scenarios/extract.py` makes 143 distinct checks per set of runs of the 23 scenarios (67 for S1–S6, 26 for S7–S12, 28 for S13–S18 and 22 for S19–S20), 429 over the three runs. REPORT.md gives 492 because it also counts, in each set, 21 checks of the `CALLER`/`DISPATCHER` lines in S1–S18 (marked `[§M proxy]` in `summary.md`). 13 of them are vacuous: their scenario has no 112 call, so the check only confirms that there are no such lines. See also "Known limitations".

## Project structure

```text
digital_twin_agent/
├── digital_twin_agent.jcm       # Full multi-agent application
├── experiment.jcm               # Reduced evaluation
├── scenarios/                   # End-to-end scenarios, driver, expected results, extractor
├── scenario_results/            # Traces, summary and report of the demonstration
├── tests/                       # Regression tests on the Jason/CArtAgO runtime
├── build.gradle
├── src/
│   ├── agt/                     # Jason agents
│   │   └── inc/common_monitoring.asl
│   └── env/digital_twin/        # CArtAgO artifacts
├── tools/
│   ├── generate_episodes.py     # Synthetic data
│   ├── analyze_trl4.py          # Metrics and bootstrap
│   ├── reanalysis.py            # Multi-seed and sensitivity
│   ├── temporal_experiment.py   # Temporal simulation
│   ├── temporal_posthoc.py      # Post hoc temporal analyses
│   └── jacamo_crosscheck/       # Temporal experiment re-run with the real agents (subset)
├── doc/MEDICAL_DISCLAIMER.md
├── THRESHOLDS.md                # Origin of every threshold and parameter
├── CHANGELOG.md
├── TESTING.md
├── docs/                        # Properties P1-P7 and the S10 sequence diagram (v1.1.0)
├── SHA256SUMS                   # SHA-256 of src/ and scenarios/
├── CITATION.cff, .zenodo.json   # Citation and archive metadata
└── LICENSE
```

## Known limitations

- The laboratory evaluation covers a reduced single-reading rule, not the complete architecture. The end-to-end demonstration exercises the complete architecture, but only in deterministic scenarios with one synthetic patient.
- The data are synthetic and independent between episodes, so the JaCaMo evaluation does not cover temporal deterioration. The temporal experiment covers it only in a reduced Python simulation of the rules.
- The evaluation covers HR and SpO₂ only.
- The label parameters are not calibrated with clinical data.
- The emergency service integration is a stub: an acknowledgement is not evidence that anybody was contacted.
- The dialogue with the 112 is a stub with questions from a closed set (current value, location, previous episodes, consciousness), played by the scenario script; it is not a natural-language conversation. The dispatcher id is a correlation, not an authentication. The coordinator presents itself as the patient's automatic representative only in the 112 call, not to the doctor or the family. Consciousness is always answered as unknown: the prototype has no such datum and does not infer it from the motion sensor. Owner decisions D1–D5, pending clinical validation ([THRESHOLDS.md](THRESHOLDS.md)).
- No backup-sensor integration exists. Intensive monitoring only changes the number of confirmations outdoors, and it stays active until someone cancels it.
- Combined factors: SpO₂ between 90 % and 92 % with high pollution does not escalate, because no alert is raised above 90 %. There is no combined rule at home.
- Right after an environment change the ambient of the incoming agent is `unknown` until its own sensors report; an alert in that interval is scored as with a `bad` ambient.
- If the coordinator does not answer, an alert is retried three times and then only logged as failed; there is no alternate path to the family.
- Coordination memory is kept for the life of the agents and grows linearly: in the coordinator, one `alert_record` and one `request_episode` per alert (retries add none) and one `last_call` per external call, measured in `tests/coordinator_test`; in each monitor, one `failed_delivery` mark per failed alert (used to reject delayed snapshots). The episode store is bounded (200). For runs of minutes to hours with tens or hundreds of alerts this is negligible; it is not bounded for long-term operation.
- Restarts. A restarted **monitor** starts with empty state (open alerts, follow-ups, history and counters are lost), but its alert ids do not collide with those of its previous run, so a new alert is not taken by the coordinator for a retry (`tests/monitor_restart_test`). A restarted **coordinator** loses `alert_record` and the cooldowns: a retry of an alert it had already acted on is triaged again and can repeat an external action (not tested). Recovery after an unconfirmed peer notification of a failed alert is not automatic.
- A timeout cannot establish whether the coordinator already performed an external action. A completion received after retries are exhausted is logged but not reconciled; a later alert has a new id and may cause a duplicate external action. Exactly-once delivery is not guaranteed.
- Confirmation counters have no time window of their own; the sensor timeout bounds the time between confirmations.
- Until the transferred state arrives, the incoming monitor works without the outgoing monitor's history, open alert and follow-up (agreed policy: readings are not held back). It can therefore raise an alert for a condition the outgoing monitor had already alerted (a possible duplicate notification, never a lost one), and its trend uses fewer readings. Without injected faults the state arrives before the next reading.
- Activation follows the perceived `patient_environment/2`. The tests show that a reading pushed after the change is processed only by the destination monitor, also with the hand-over delayed beyond the timeout. Readings of the same instant are processed in the order they arrive: right after a change of environment a biomarker reading can be processed before the ambient readings of the same step, so its risk score uses an `unknown` ambient (scored as `bad`); observed in S15 in one of three runs of phase L and in the three runs of phase M, without changing the triage.
- Timing margin of S19 and S20. The scenario script sends no reading while it plays the dispatcher: each `ask112` query waits 500 ms, asks and waits another 500 ms. With the four queries of S19 (between steps 9 and 10) and of S20 (between steps 6 and 7), no sensor sends a reading for about 5 s; in the phase M traces the interval between the driver's `STEP` lines around the queries is 5.018–5.021 s in the six runs. A sensor is lost after more than 3 × its period without a reading, 6 s with the 2000 ms period the driver sets (the watchdog checks every 250 ms). The margin is therefore about 1 s of wall-clock time: one more query, or about 1 s of extra delay on a slow or loaded machine, would make the sensors `lost` (sensor-loss handling) and the run would no longer match EXPECTED §M. EXPECTED §M gives this silence as at most 5 s; the measured intervals are slightly longer. In the six runs the only sensor timeouts are those of noise, light and motion, which the driver never feeds.
- Number of checks. Per set of runs of the 23 scenarios, `scenarios/extract.py` makes 143 distinct checks (67 for S1–S6, 26 for S7–S12, 28 for S13–S18, 22 for S19–S20), 429 over the three runs. The 492 given in this README and in REPORT §18 also count a check of the `CALLER`/`DISPATCHER` lines in every run of S1–S18 (21 per set, marked `[§M proxy]` in `summary.md`): in the 13 scenarios with no 112 call it is vacuous (it only confirms that there are no such lines), and in the other 8 it checks the lines around each call. The 22 checks of S19–S20 include their own check of these lines.
- Thresholds, weights, the sensor-loss policy, intensive monitoring and the CBR parameters are heuristics pending clinical validation; their origins are listed in [THRESHOLDS.md](THRESHOLDS.md).
- One patient: patient ids are per agent, and cooldowns and artifacts are not keyed by patient. Episodes and agent state are lost on restart.

Out of the scope of this prototype (not claimed): persistence of agent state and episodes, several patients, integration with real health services, delivery guarantees beyond at-least-once with idempotent triage while the coordinator keeps its memory, and any clinical validity.

## Citation

To cite this software, use the metadata in [CITATION.cff](CITATION.cff). Citation details of the associated article will be added when it is published.

## Licence

This project is released under the MIT Licence. See [LICENSE](LICENSE).
