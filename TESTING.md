# Testing guide

## Regression tests

```bash
tests/run_tests.sh      # exit 0 only if every test passes
```

The tests run on the real Jason/CArtAgO runtime with the production agents
and artifacts; there is no transcription into another language. Each test
agent prints `[TEST] PASS …` / `[TEST] FAIL …` and a final
`[TEST] SUMMARY passed=P failed=F`; `run_tests.sh` fails if any summary has
`failed > 0` or is missing (Gradle itself can exit successfully when an
assertion fails). Some tests wait for real retry timeouts, so the whole run
takes a few minutes.

| Test | What it checks |
|---|---|
| `rules_test` | Risk score, deviation, trend (overlapping detectors and their priority, uniqueness on value grids in both glucose contexts), alert tiers, home ambient thresholds, `unknown` ambient scored as `bad` |
| `coordinator_test` | Idempotent retries, `RiskScore = unavailable`, episode correlation with concurrent alerts and late messages, coordination memory |
| `context_transition_test` | Invalid transitions are rejected; monitoring continues |
| `alert_handover_test` | Failed delivery across several hand-overs |
| `alert_peer_absent_test` | Failed delivery without the other monitor |
| `alert_delayed_completion_test` | Completion that arrives after a hand-over |
| `opposite_alert_test` | Direction changes and outdoor confirmations |
| `opposite_delayed_test` | Delayed completion after a direction reversal |
| `handover_timeout_test` | Hand-over delayed beyond the manager's timeout |
| `handover_rapid_test` | Delayed hand-over and rapid return |
| `handover_lost_ack_test` | Take-over confirmation lost |
| `handover_merge_test` | Readings processed before the transferred state arrives; late state merged |
| `monitor_restart_test` | A monitor killed and recreated at run time: its new alert is not taken for a retry |
| `dialogue_test` | Dialogue with the 112 (phase M): a query before any call is dropped; unknown request, unverified sender, type not authorised, consciousness unknown; current value and location with and without a stored reading; previous episodes; a replaced call (D5); queries change no coordination state and make no call |

The hand-over fault tests use the production monitors, manager and
artifacts; a test-only wrapper injects a seven-second delay before the first
hand-over, or discards its confirmation. No production code is changed by
the injection. `monitor_restart_test` uses `.kill_agent` / `.create_agent`
while the coordinator keeps running. `dialogue_test` runs the production
coordinator through a test-only wrapper (`tests/dialogue_coordinator.asl`) that
only shortens the 112 cooldown to 3 s, so that a second 112 call for the same
biomarker can be made; it reads what the stub heard with the inspection
operation `get_answers` of `EmergencyAPIArtifact`, which no production agent
uses. Alert ids are `alert(Agent, N)` with N
continuing from the agent's start time in ms; the tests build them as
`Base + K` with `Base` read from `alert_id_base/1`.

One test can be run on its own:

```bash
./gradlew -q --console=plain runScenario -Pjcm=tests/handover_merge_test.jcm
```

The tests check the implemented design; they do not establish clinical
validity.

## End-to-end scenarios

```bash
scenarios/run_scenario.sh s10_handoff myrun          # one scenario, trace in scenario_results/raw/
SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh s6_cbr_escalation myrun   # about 6.6 min
python3 scenarios/extract.py                         # checks every trace against scenarios/EXPECTED.md
```

See the README ("End-to-end demonstration") and
`scenario_results/REPORT.md`.

## Dialogue with the 112

In a scenario the driver plays the dispatcher of the emergency centre stub;
the elements take no step (each waits 500 ms, asks, and waits 500 ms):

```
ask112(current_value)                                  # last 112 call, its dispatcher
ask112_as("alert(nobody,0)", "dispatcher_1", location) # given request and dispatcher
ask112_wrong_dispatcher(current_value)                 # last 112 call, from dispatcher_x
```

Trace lines (S19): `[EmergencyAPI] CALLER | …` before the 112 call,
`[EmergencyAPI] DISPATCHER | …` after it, and per query
`[EmergencyAPI] QUERY | …`, `[EmergencyAPI] ANSWER | …` and
`[EMERG] DIALOGUE query=… -> status (value, source=…)`.

## Environment transitions by hand

Transitions are manual, in both directions. From the Jason mind inspector of
`environment_manager`:

```asl
!force_transition(noncontrolled)
!force_transition(controlled)
```

or from another agent:

```asl
.send(environment_manager, achieve, force_transition(noncontrolled)).
```

The manager rejects unknown or unspecified environments, keeps the current
one and reports an error. Sensor timeouts never trigger a transition.

A transition first publishes `patient_environment(Env, Seq)` on the `env`
artifact; each monitor is active exactly while it perceives its own
environment there. The home sensors are `out_of_range` outdoors and the
smart-city sensors at home (their readings are discarded); the wearable is
always in range. The outgoing agent then hands its open alerts, follow-ups,
intensive monitoring and recent history to the incoming agent, which merges
them with its own state (README, "Environment hand-over"). If the
confirmation does not arrive within 5 s, `environment_manager` logs an error;
the incoming agent is already active and still merges a late state.
Superseded hand-overs, and late hand-overs for an environment the patient has
already left again, are ignored.

Log lines of a transition (from `scenario_results/raw/s10_handoff_k_run1.log`,
prefixes removed and other lines omitted; the order of lines from different
agents may vary):

```
[ENV-MGR] Manual transition requested to: noncontrolled
[ENV-MGR] SpO2 trend at transition (last 5 readings): [97,97,97,97,88]
[ENV-MGR] Environment: noncontrolled
[NON-CTRL-ENV] ACTIVE: patient perceived in noncontrolled (transition 1).
[CTRL-ENV] INACTIVE: patient perceived in noncontrolled (transition 1).
[HomeSensor] Environment updated to: noncontrolled
[CTRL-ENV] Environment -> status=unknown current=[(humidity = 55),(co2 = 650),(temperature = 22)] missing=[pm25]
[NonCtrlEnvSensor] Environment updated to: noncontrolled (sensors IN range)
[CTRL-ENV] Environment updated to: noncontrolled
[CTRL-ENV] Hand-over to non_controlled_env_agent: open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] intensive monitoring=[]
[NON-CTRL-ENV] Took over monitoring: open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] intensive monitoring=[] history transferred for 3 biomarkers
[ENV-MGR] Hand-over 1 to non_controlled_env_agent confirmed (noncontrolled).
```

The inactive agent's ambient becomes `unknown` sensor by sensor as each one
goes out of range.

## Failed alert delivery

An alert whose delivery exhausts its retries is released by its originating
monitor and, after an id-specific notification, by its peer. The peer
confirms the notification; if it is unavailable after three notification
attempts, the origin logs an error and retains
`failure_notice_unconfirmed(Id)`. There is no alternative emergency delivery
route.

Open alerts keep their low/high direction across a hand-over. A confirmed
condition in the opposite direction creates a new alert even at a lower tier;
repeated readings in the same direction remain suppressed. Outdoor
confirmation requirements still apply.

## Intensive monitoring

The coordinator requests it when it notifies the family after a warning
triage. It stays active, also across environment changes, until an operator
cancels it on the coordinator (mind inspector of `emergency`):

```asl
!cancel_intensive_monitoring(glucose)
```

## Combined-factor thresholds

The combined escalation (low SpO₂ outdoors with high pollution) uses two
initial beliefs of [src/agt/emergency_coordinator.asl](src/agt/emergency_coordinator.asl)
(origins: [THRESHOLDS.md](THRESHOLDS.md); neither is documented or clinically
validated):

```asl
combined_escalation_spo2_threshold(92).
combined_escalation_pollution_threshold(50).
```

To try other values, change them and run the combined-factor scenarios:

```bash
scenarios/run_scenario.sh s4b_combined_88 myrun   # SpO2 88 %, PM 65: the coordinator adds a 112 call
scenarios/run_scenario.sh s4a_combined_91 myrun   # SpO2 91 %, PM 65: no alert (no alert above 90 %)
```
