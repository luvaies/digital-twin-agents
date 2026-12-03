# Properties of the formal description checked on the traces

Written 2026-12-03, before any checker exists (task 11, step 1). The checker
(`tools/check_properties.py`) and its results (`tools/properties_results.md`)
come in later commits. The expectations below are not edited after the
results: a wrong expectation keeps its text and gets a dated note under it.

## 0. Purpose and scope

The article describes the agent as DTA_h = <RT-DTD, H, A, phi_link>, with the
mappings phi_RT->H (readings into the history), phi_RT->A (readings to the
deciding agents), phi_H->A (history used by the agents), phi_A->RT (actions
executed through the real-time device/service layer), and three constraints:
temporal consistency H(t) = H(t-1) U R(t), causality, and closed-loop
execution through RT-DTD. This document turns them into properties over the
lines that the prototype writes to its traces, so that each one can be checked
automatically and fails visibly when the implementation does not satisfy it.

Correspondence with the formal description:

| Property | Formal element |
|---|---|
| P1 mutual exclusion | A (one deciding agent at a time), phi_RT->A |
| P2 hand-over completeness | A (continuity of the decision state across agents) |
| P3 temporal consistency of H | H(t) = H(t-1) U R(t), phi_RT->H, phi_H->A |
| P4 causality | causality constraint |
| P5 closed loop through RT-DTD | phi_A->RT, closed-loop constraint |
| P6 uniqueness | A (idempotent triage, one episode, one outcome, no duplicate alert) |
| P7 dialogue | phi_A->RT (dialogue channel), phi_H->A (answers grounded in H) |

Trace sets:

- (i) release traces: `scenario_results/raw/*_m_run*.log`, 69 traces
  (S1-S20 with S4a/b/c and S5a/b, 3 runs each, commit 4e03fe5, dirty=0);
- (ii) ablation traces: `scenario_results/raw/*_abl_run*.log`, 21 traces
  (A1 S6, A2 S4b, A2 S17, A3 S10, A3 S15, A4 S10, A4 S15, 3 runs each).

`scenario_results/raw` is read only. The traces are not modified.

## 1. Line vocabulary

Each trace line starts with a time stamp and a logger name, followed by the
message. Only the message is used. The patterns below are the messages printed
by the code at v1.0.0 (file and plan given for each). `<B>` is a biomarker
(`spo2`, `hr`, `glucose`). `<Id>` is an alert id `alert(<agent>,<n>)`. Numbers
in HHA lines use a decimal comma (`88,00`); numbers in agent lines use a
decimal point.

Monitoring agents: tag `CTRL-ENV` = `controlled_env_agent`, environment
`controlled`; tag `NON-CTRL-ENV` = `non_controlled_env_agent`, environment
`noncontrolled`. Lines printed with `.my_name` carry the agent name instead of
the tag (`[controlled_env_agent] ...`); both forms identify the same agent.

| Name | Message pattern | Printed by |
|---|---|---|
| STEP | `[DRIVER] STEP <k> spo2=<S> hr=<H> glucose=<G> ...` | scenario driver, before pushing the 3 biomarker readings of step k |
| GAP | `[DRIVER] GAP no biomarker readings (...)` | driver, one second without biomarker readings |
| ASK | `[DRIVER] ASK112... before step <k>` | driver playing the dispatcher (S19, S20) |
| PATIENT_ENV | `[EnvSensor] Patient environment: <E> (transition <k>)` | `EnvSensorArtifact.set_patient_environment` |
| ACTIVE / INACTIVE | `[<Tag>] ACTIVE: patient perceived in <E> (transition <k>).` / `INACTIVE: ...` | `common_monitoring.asl`, `+patient_environment` |
| RECORD | `[HHA] \| update_record \| type=<B> \| value=<v> \| mean=<m> \| n=<n> \| environment=<E> \|` | `HumanHistoryArtifact.update_record`, called by `EnvSensorArtifact.push_reading` for every accepted reading |
| ALERT_STATE | `[<Tag>] Alert state for <B>: open at tier <t>` | `!escalate` |
| ALERT | `[<Tag>] ALERT <B> value=<V> environment=<E> ... id=<Id> ...` | `!escalate` |
| CLOSED | `[<agent>] Alert for <B> closed: value <V> back in normal range.` | `!close_alert_if_normal` |
| RELEASED | `[<Tag>] Failed alert <Id> released for <B>; ...` | `!release_failed_alert` |
| COMPLETED | `[<Tag>] Alert <Id> completed by the coordinator: action=<A> episode=<E>` | `+alert_status(_, completed(...))` |
| RECEIVED | `[EMERG] ⚠️  ALERT received: ... marker=<B> value=<V> ... id=<Id>` | coordinator, `+!handle_emergency` (new id only) |
| SEVERITY | `[EMERG] Final severity: ...` | coordinator, `!resolve_final_severity` |
| EPISODE | `[HHA] store_episode \| id=<E> \| ... \| <B>=<V> \| ... \| action=<A>` | `HumanHistoryArtifact.store_episode` |
| EPISODE_UPD | `[HHA] update_episode \| id=<E> \| severity=... \| action=<A>` | `update_episode` (combined factors) |
| OUTCOME_HHA | `[HHA] update_outcome \| id=<E> \| outcome=<O>` | `update_outcome` |
| OUTCOME_AGT | `[<agent>] Episode <E> outcome: <O> (<B>, after <n> follow-up readings)` | `!send_outcome` |
| ACK | `[EMERG] Episode <E> ack recorded for <B> ...` | `!record_ack_outcome` |
| API ops | `[EmergencyAPI] CRITICAL - 112 CALL`, `⚠️  URGENT - MEDICAL CONTACT`, `ℹ️  WARNING - FAMILY NOTIFICATION`, `SENSOR LOSS - CHECK REQUEST`, each followed by `  Biomarker: <B> = <v>` (or `  Biomarker sensor without data: <B>`) and, except the last, `  History: [reading(...), ...]` | `EmergencyAPIArtifact` operations `call_112`, `call_doctor`, `notify_family`, `request_sensor_check` |
| CALLER / DISPATCHER | `[EmergencyAPI] CALLER \| request=<Id> \| kind=dta \| on_behalf_of=<P>` / `DISPATCHER \| request=<Id> \| dispatcher=<D>` | `announce_proxy`, `call_112` |
| QUERY / ANSWER | `[EmergencyAPI] QUERY \| request=<R> \| dispatcher=<D> \| query=<q> \| type=<T>` / `ANSWER \| request=<R> \| query=<q> \| type=<T> \| status=<S> \| value=<v> \| source=<src> \| speaker=<sp>` | `emitQuery`, `answer_query` |
| DIALOGUE | `[EMERG] DIALOGUE query=<q> type=<T> request=<R> -> <S> (<v>, source=<src>)` | coordinator, `!reply` |
| LOSS reports | `[<Tag>] SENSOR LOST: <B> ...`, `[<Tag>] PROLONGED SENSOR LOSS: <B> ...`, `[<Tag>] SENSOR RESTORED: <B> ...`; coordinator `[EMERG] SENSOR LOSS during open alert: <B> ...`, `SENSOR LOSS with <n> reading(s) awaiting confirmation: <B> ...`, `PROLONGED SENSOR LOSS: <B> ...`, `SENSOR LOSS: <B> ... (no open alert): recorded, no external action.` | `common_monitoring.asl`, `emergency_coordinator.asl` |
| HAND_OVER | production: `[<Tag>] Hand-over to <Peer>: open alerts=<L> follow-ups=<L> intensive monitoring=<L>`; A3: `[<Tag>] [ABLATION A3] Hand-over <k> to <Peer>: EMPTY state sent; local state discarded: open alerts=<L> follow-ups=<L> intensive monitoring=<L> ...`; A4: `[<Tag>] [ABLATION A4] Hand-over <k> to <Peer>: history only sent (<n> biomarkers); decision state kept here: open alerts=<L> follow-ups=<L> intensive monitoring=<L>` | `!hand_over` and the A3/A4 wrappers |
| TAKE_OVER | `[<Tag>] Took over monitoring: open alerts=<L> follow-ups=<L> intensive monitoring=<L> history transferred for <n> biomarkers` | `!take_over` |
| MERGE notes | `Ignoring transferred alert <Id> ...`, `Transferred alert <Id> for <B> not restored ...`, `transferred alert for <B> has no identity ...`, `Transferred follow-up of episode <E> (<B>) not restored ...` | `!take_over` (documented merge rules) |
| HO_CONFIRMED | `[ENV-MGR] Hand-over <k> to <agent> confirmed (<E>).` | `context_manager.asl` |

In every HAND_OVER the three lists describe the decision state of the
outgoing agent at the moment of the hand-over. In production that state is
sent; in A3 it is discarded; in A4 it stays in the outgoing agent.

## 2. Properties

Each property has sub-properties (a, b, ...). A trace **holds** a property
when every applicable sub-property holds. A sub-property is **not applicable**
to a trace when the lines it quantifies over do not occur in it (for example
P2 in a trace without hand-overs). Violations are counted per item named in
the definition (per hand-over, per alert, per API operation, ...), and each
violation is listed with the trace and line number.

### P1 Mutual exclusion

Proposed: "at every moment at most one monitoring agent is active (ACTIVE /
INACTIVE lines per transition sequence number)".

Refinement and why. Taken literally on log order, the proposal is wrong for
the implementation and would report spurious overlaps: the two agents print
ACTIVE/INACTIVE for the same transition from independent intentions, in any
order (in `s15_intensive_m_run1.log`, NON-CTRL-ENV prints ACTIVE for
transition 1 at line 60 and CTRL-ENV prints INACTIVE for it at line 63). The
design guarantee (`common_monitoring.asl`, "ACTIVE AGENT") is that both agents
derive their state from the same percept `patient_environment(E, Seq)`, and
that only the agent for which `active_here` holds processes readings and
sensor events. P1 is therefore checked as agreement per transition plus
exclusion on the decisions themselves:

- **P1a** For every transition k announced by PATIENT_ENV `<E>` (transition k),
  each monitoring agent prints at least one ACTIVE/INACTIVE line for k, all of
  its lines for k agree, and exactly one agent is ACTIVE for k: the one whose
  environment is E. (Transition 0 is printed twice by each agent at start-up;
  that is allowed.) Unit: transition.
- **P1b** Every decision line of a monitoring agent is printed while that
  agent is active, i.e. the last ACTIVE/INACTIVE line of that same agent
  before it is ACTIVE. Decision lines are those produced only under
  `active_here` (reading processing and sensor events): ALERT_STATE, ALERT,
  CLOSED, confirmation lines (`... reading #<n> of <m> required ...`,
  `... confirmed after <n> readings ...`, `... intensive monitoring of <B>
  active: escalating ...`), `Follow-up started for episode <E> (<B>)` (the
  variant without "on behalf of"), SENSOR LOST, PROLONGED SENSOR LOSS and
  SENSOR RESTORED. Not decision lines: COMPLETED, OUTCOME_AGT (they can
  legitimately be printed by an agent that has become inactive: a completion
  arrives to the agent that created the alert, and an outcome kept in
  `outcome_waiting` is sent when the episode id arrives), ambient status
  lines (each agent tracks its own ambient sensors whether active or not),
  and hand-over lines. Unit: decision line.

Expected:

- (i) release: holds in all 69 traces.
- (ii) ablations: holds in all 21. No ablation touches activation: A1 and A2
  change triage inputs, A3 and A4 change only what the hand-over message
  carries. In A4 the outgoing agent keeps `alert_open`/`followup`, but it is
  inactive and does not process readings, so it prints no decision line
  until it is active again.

### P2 Hand-over completeness

Proposed: "the open alerts and follow-ups listed by the outgoing agent at a
hand-over are the ones the incoming agent reports in 'Took over monitoring'
(modulo the documented merge rules)".

Refinement and why. TAKE_OVER prints the incoming agent's state *after* the
merge (`AppliedAlerts`, `AppliedFups`), which also contains the incoming
agent's own items. So the check is inclusion, not equality. Intensive
monitoring is part of the transferred decision state (`!hand_over` sends it)
and is added, so it is included. Hand-overs are paired by order: the i-th
HAND_OVER with the i-th TAKE_OVER and with HO_CONFIRMED i (the production
HAND_OVER line has no sequence number).

- **P2a** Every transition k >= 1 has exactly one HAND_OVER by the agent of the
  environment left, followed by exactly one TAKE_OVER by the agent of the new
  environment, and one HO_CONFIRMED k naming that agent. Unit: transition.
- **P2b** For each hand-over, every `alert_open(<B>,<t>)` and every
  `followup(<B>,<E>,<n>)` in the HAND_OVER lists appears in the TAKE_OVER
  lists, unless the incoming agent printed, between the two lines, a MERGE
  note for that biomarker (failed delivery, newer local alert, no identity,
  newer local follow-up). Every biomarker in the HAND_OVER intensive list
  appears in the TAKE_OVER intensive list. Unit: hand-over (the lost items are
  listed).

Expected:

- (i) release: holds in the 39 traces with a transition after transition 0
  (S3, S4a/b/c, S5b, S9, S10, S12, S14-S18); not applicable in the other 30.
  No MERGE note occurs in the release traces (searched with grep while
  writing this document).
- (ii) ablations:
  - A1 S6: not applicable (no transition after transition 0).
  - A2 S4b, A2 S17: holds (A2 does not change the hand-over; both start in
    the non-controlled environment, so their only hand-over is transition 1
    at the start, with empty lists).
  - A3 S10: **violated once per run (3)**, hand-over 1: the outgoing CTRL-ENV
    lists `alert_open(spo2,1)` and `followup(spo2,0,0)`, the incoming agent
    takes over `[]` and `[]`, because A3 sends an empty state. Hand-over 2 has
    empty lists and holds.
  - A3 S15: **violated once per run (3)**, hand-over 2: intensive monitoring
    `[glucose]` listed by NON-CTRL-ENV, `[]` taken over. Hand-overs 1 and 3
    have empty lists (in hand-over 3 because A3 already discarded it).
  - A4 S10: **violated once per run (3)**, hand-over 1: same items as A3 S10;
    A4 keeps them in the outgoing agent. In hand-over 2 the incoming CTRL-ENV
    reports its own stale `alert_open(spo2,1)`; that is an extra local item,
    allowed by the inclusion rule, so hand-over 2 holds.
  - A4 S15: **violated once per run (3)**, hand-over 2: intensive `[glucose]`
    kept by NON-CTRL-ENV, `[]` taken over.
  - P2a holds in every ablation trace (A3 and A4 still send `take_over`, and
    the manager confirms every hand-over).

### P3 Temporal consistency of H

Proposed: "every accepted reading produces exactly one HHA update_record, and
the record counter n increases by one each time (no record lost or
duplicated)".

Refinement and why. In this implementation the record is written by the
sensor artifact itself (`EnvSensorArtifact.push_reading` ->
`persistBiomarker` -> linked operation `update_record`), not by the agents.
A reading is accepted when it is not discarded for an unknown unit or an
out-of-range value (a WARNING `Reading discarded` line; none occurs in these
traces). So R(t) is given by the STEP lines and H by the RECORD lines. Two
checks are added: the running mean and the environment label, which are part
of the record, and the history that the agents attach to their external
requests, which is the observable form of phi_H->A (the agent's view of H).

- **P3a** For each biomarker B, the RECORD lines of B have n = 1, 2, 3, ...
  without gaps or repetitions, and the i-th RECORD of B has the value of B in
  the i-th STEP line; it lies after that STEP line and before the next STEP
  (or END). GAP lines produce no RECORD. Unit: record or step with a
  mismatch.
- **P3b** The mean in every RECORD equals the running mean of the values of B
  recorded so far (tolerance 0.006, the print has two decimals). Unit: record.
- **P3c** The environment in every RECORD equals the environment of the last
  PATIENT_ENV line before it. Unit: record.
- **P3d** The `History:` list of every API operation that carries one (112
  call, doctor call, family notification) lists, newest first, the values of
  the min(5, n) most recent RECORD lines of that biomarker before the ALERT
  line of the alert that caused the operation (attribution as in P5). 5 is
  `risk_trend_min_history`, the length the agents keep. Unit: API operation.

Expected:

- (i) release: holds in all 69 traces.
- (ii) ablations:
  - P3a, P3b, P3c hold in all 21 (no ablation touches the artifacts).
  - P3d holds in A1, A2, A4 and A3 S15.
  - P3d **violated twice per run in A3 S10 (6)**: the two requests made
    after a hand-over carry only the readings the incoming agent processed
    itself: 3 readings at the step-9 alert of NON-CTRL-ENV (steps 7-9; H has
    9) and 1 reading at the step-11 alert of CTRL-ENV (H has 11). The values
    present agree with H; the violation is the missing part. In A3 S15 the
    alerts come 5 or more steps after the last hand-over, so the history is
    full again.

  Note (2026-12-03, after the results): the expectation "P3d holds in A1" was
  wrong. P3d is violated once in `a1_s6_no_cbr_abl_run3.log` (doctor call at
  line 3594, step 381): the history attached to the call starts with the
  reading of step 381 (88), but the RECORD of that reading is logged after
  the ALERT line (lines 3585-3587), so "the records before the ALERT line"
  are those of steps 376-380. Cause: `EnvSensorArtifact.push_reading`
  signals the `reading` percept to the agents (line 249) before it writes the
  record into H (`persistBiomarker`, line 253), so the agent can decide on a
  reading before H holds it. The history the agent attaches is its own list
  of perceived readings, not a read of H. This is not caused by A1 (it
  removes the CBR adjustment inside the coordinator); it is a race in the
  release code that happened to be visible once in 90 traces and never in
  the 69 release traces. The checker keeps P3d as defined and also reports a
  corrected check, P3d*, in which the H of the alert is the records up to
  and including the record of the alert's step, wherever it is logged within
  the step.

### P4 Causality

Proposed: "every ALERT is preceded by an update_record of the same biomarker
with the same value; every API call is preceded by the coordinator's 'ALERT
received' for that biomarker; no action without a prior observation".

Refinement and why. "Preceded" is anchored to the step: values repeat (88,
88, 88), so "some earlier record with that value" would be satisfied by an
older reading. Sensor-check requests have no ALERT; their observation is the
absence of readings, so their chain is checked separately.

- **P4a** For every ALERT (B, V): the RECORD of B in the current step (the
  last STEP before the ALERT) exists, has value V and precedes the ALERT.
  Unit: alert.
- **P4b** For every RECEIVED (B, V, Id): an ALERT with the same Id, B and V
  precedes it. Unit: received alert.
- **P4c** For every EPISODE (B, V) and every API operation for 112, doctor or
  family: a RECEIVED with the same B and V precedes it (and, for the API
  operation, the RECEIVED of the alert it is attributed to in P5). Unit:
  episode / API operation.
- **P4d** Sensor losses: every SENSOR LOST B of an agent is preceded by a GAP
  line with no RECORD of B between that GAP and the SENSOR LOST; every
  PROLONGED SENSOR LOSS B of an agent is preceded by the artifact line
  `[env] Prolonged loss of sensor <B> ...`; every coordinator loss report for
  B is preceded by the agent's SENSOR LOST B (open / pending reports) or
  PROLONGED SENSOR LOSS B (prolonged report); every SENSOR LOSS - CHECK
  REQUEST for B is preceded by a coordinator loss report for B. Unit: line.

Expected:

- (i) release: holds in all 69 traces.
- (ii) ablations: holds in all 21. A1 and A2 change the decision inside the
  coordinator or the agent, not the chain of messages; A3 and A4 produce a
  duplicate alert in S10, but it is caused by a recorded reading of that step
  like any other alert.

  Note (2026-12-03, after the results): the expectation "holds in all 21" was
  wrong for P4a. P4a is violated once, in `a1_s6_no_cbr_abl_run3.log` line
  3585 (ALERT spo2=88 at step 381): the RECORD of spo2 for step 381 has the
  right value but is logged at line 3587, after the ALERT (same millisecond,
  16.022). Same cause as the P3d note above: the artifact signals the reading
  to the agents before persisting it in H, so the decision is causally after
  the reading (R(t)) but not necessarily after its record in H. The
  refinement "anchored to the step" did not anticipate this order. The
  checker keeps P4a as defined and also reports P4a*, which requires the
  record of the current step with value V to exist within the step,
  whatever its position relative to the ALERT. For the article: the
  implemented order is reading -> (agent decision, H update) concurrently,
  not reading -> H -> decision.

### P5 Closed loop through RT-DTD

Proposed: "every completed alert whose action is not 'monitor' has exactly one
corresponding EmergencyAPIArtifact operation, and no external request is
issued by any other path".

Refinement and why. "Exactly one" is wrong for the combined-factors actions:
`call_doctor_and_112` and `notify_family_and_112` execute two operations
(the base call and then `call_112`, `emergency_coordinator.asl`,
`check_environment_escalation`). The required operations are therefore a
function of the action: `call_112` -> {112}, `call_doctor` -> {doctor},
`notify_family` -> {family}, `call_doctor_and_112` -> {doctor, 112},
`notify_family_and_112` -> {family, 112}, `monitor` -> {}. API lines carry no
alert id except for 112 (CALLER/DISPATCHER `request=<Id>`), so an operation is
attributed to an alert by biomarker and value, inside the window between the
RECEIVED of the alert and its COMPLETED line, first unused match in order;
112 calls are attributed exactly by request id. Sensor-check requests are the
other legitimate path (a separate contract), and the loop is closed when the
acknowledgement comes back.

- **P5a** Every COMPLETED (Id, A, E) with A != monitor has exactly the set of
  API operations required by A attributed to it, for the biomarker and value
  of its RECEIVED, inside its window; COMPLETED with A = monitor has none.
  Unit: completed alert.
- **P5b** Every API operation line (112, doctor, family, sensor check) is
  attributed: to a completed alert (P5a) or, for SENSOR LOSS - CHECK
  REQUEST, one-to-one to a preceding coordinator loss report of the kinds
  open / pending / prolonged for the same biomarker. The report "(no open
  alert): recorded, no external action" has no operation. Any unattributed
  operation is a violation ("other path"). Unit: API operation.
- **P5c** Every completed alert with an episode E and A != monitor has as many
  ACK lines for episode E as API operations attributed to it (the
  acknowledgement of each operation is recorded on its episode). Unit:
  completed alert.

Expected:

- (i) release: holds in all 69 traces. In S11 (no coordinator) no alert is
  completed and no operation occurs, so P5a and P5c are not applicable and
  P5b holds vacuously only if there are no API lines (there are none).
- (ii) ablations: holds in all 21 (none changes the triage protocol or the
  API; A1 changes the severity the coordinator uses, not how it acts on it).

### P6 Uniqueness

Proposed: "each alert is triaged once (idempotent triage on resends), each
episode is stored once and gets at most one outcome".

Refinement and why. Two additions. (1) "Outcome" means an observed outcome
(improved, stable, worsened): every acknowledged episode first gets
`no_data`, by design, and the store never lets `no_data` overwrite an
observed outcome. (2) A system-level uniqueness that the hand-over exists to
guarantee: one alert per condition, whichever agent is active. Without it the
uniqueness of P6 would be checked only per alert id, and the duplicate alert
that A3 and A4 produce (a new id for a condition already alerted) would not
be visible.

- **P6a** Every alert id has exactly one RECEIVED and at most one COMPLETED,
  and no `completion for alert ... arrived after its pending delivery was
  removed` warning. Per trace, the number of SEVERITY lines and of EPISODE
  lines equals the number of distinct ids received (each triage resolves
  severity once and stores one episode). Unit: alert id / trace count.
- **P6b** EPISODE ids are unique and consecutive from 0. Each episode has at
  most one OUTCOME_HHA with an observed outcome, no `observed outcome ...
  replaced by ...` warning, and every observed OUTCOME_HHA matches exactly
  one OUTCOME_AGT with the same episode and outcome. Unit: episode.
- **P6c** No duplicate alert. A condition (B, direction) is open from its
  ALERT until a CLOSED or RELEASED line for B (from either agent) or a later
  ALERT for B that replaces it (higher tier, or opposite direction). An ALERT
  for B while a condition (B, same direction) is open with tier >= the new
  tier is a duplicate. Direction: low if the value is below the low threshold
  (SpO2 90, HR 40, glucose 54; equal in both agents), high otherwise; tier as
  in ALERT_STATE. Unit: alert.

  Note (2026-12-03, written while implementing the checker, before running
  it): "every alert id has exactly one RECEIVED" in P6a is read as "every
  alert id that reaches the coordinator (has at least one RECEIVED) has
  exactly one". An alert that never reaches the coordinator (S11, no
  coordinator) is not triaged at all; that is covered by the delivery
  protocol (retries, FAILED, released), not by idempotent triage. Read
  literally, P6a would count the two undelivered alerts of each S11 run as
  violations. The expectations are unchanged.

Expected:

- (i) release: holds in all 69 traces.
- (ii) ablations:
  - P6a and P6b hold in all 21.
  - P6c holds in A1, A2, A3 S15, A4 S15.
  - P6c **violated once per run in A3 S10 (3)** and **once per run in A4
    S10 (3)**: the step-9 alert of NON-CTRL-ENV is raised while the step-6
    alert (spo2, low, tier 1) is still open, because the incoming agent did
    not receive it. The step-11 alert of A3 is not a duplicate (the step-9
    alert was closed at step 10). In A4 the stale CTRL-ENV alert is closed
    again at step 12; closing an already closed condition is not checked.

### P7 Dialogue

Proposed: "every answer states its source and speaker, and no question
causes an alert, an episode or a call".

Refinement and why. Each question must also get exactly one answer, and the
answered values must come from H (otherwise "states its source" could be
satisfied by a source that is not where the value came from). The proxy
presentation before every 112 call (owner decision D1) is the other dialogue
rule visible in the traces.

- **P7a** Every QUERY has exactly one ANSWER and one DIALOGUE line with the
  same request and query id; no `QUERY DROPPED`. Every ANSWER has a non-empty
  `source` and `speaker`; status `answered` implies source `latest_reading`
  or `history`; status `refused` or `unknown` implies source `none`; the
  speaker is `dta_for(<patient>)`, or `dta` when the request is refused as
  `unknown_request` or `unverified_sender` (no patient is established). The
  DIALOGUE line repeats status, value and source. Unit: query.
- **P7b** Between each ASK line and the ANSWER of its query there is no
  ALERT, RECEIVED, EPISODE, EPISODE_UPD, OUTCOME_HHA, API operation, CALLER
  or DISPATCHER line. Together with P4 and P5 (every action is attributed to
  a recorded reading or a sensor loss), no question causes an action. Unit:
  query.
- **P7c** Answers grounded in H: `current_value` answered = the value of the
  last RECORD of the call's biomarker before the ANSWER (two decimals);
  `location` answered = the environment of that RECORD; `previous_episodes`
  answered `total=..;improved=..;worsened=..;stable=..;unresolved=..` = the
  counts over the EPISODE lines of that biomarker before the ANSWER, with
  each episode's latest OUTCOME_HHA (unresolved = none or `no_data`). The
  biomarker of the call is that of the RECEIVED with the request id.
  Unit: answered query.
- **P7d** Every 112 call is preceded by exactly one CALLER line with
  `kind=dta`, and followed by the DISPATCHER line, both with the request id
  of the alert it is attributed to. Unit: 112 call.

Applicability: P7a-P7c apply only to traces with QUERY lines (S19, S20);
P7d to traces with 112 calls.

Expected:

- (i) release: holds where applicable: P7a-c in the 6 traces of S19 and S20,
  P7d in the 30 traces with a 112 call (S4b, S4c, S5a, S5b, S6 (two calls
  per run), S12, S16, S17, S19, S20); not applicable elsewhere (P7 as a
  whole is not applicable to the other 39 release traces).
- (ii) ablations: no ablation trace has a dialogue, so P7a-c are not
  applicable. P7d holds in A1 S6 (two 112 calls per run) and is not
  applicable to the other ablation traces, which have no 112 call (A2 S4b
  and A2 S17 lose the call that the production S4b and S17 make, see
  ABLATION_REPORT.md).

## 3. Summary of expectations

Violations expected (counts over the 3 runs of each set). Everything else is
expected to hold or to be not applicable.

| Property | Release (69) | A1 S6 | A2 S4b | A2 S17 | A3 S10 | A3 S15 | A4 S10 | A4 S15 |
|---|---|---|---|---|---|---|---|---|
| P1 | holds | holds | holds | holds | holds | holds | holds | holds |
| P2 | holds (39) / n/a (30) | n/a | holds | holds | **3** (P2b) | **3** (P2b) | **3** (P2b) | **3** (P2b) |
| P3 | holds | holds | holds | holds | **6** (P3d) | holds | holds | holds |
| P4 | holds | holds | holds | holds | holds | holds | holds | holds |
| P5 | holds | holds | holds | holds | holds | holds | holds | holds |
| P6 | holds | holds | holds | holds | **3** (P6c) | holds | **3** (P6c) | holds |
| P7 | holds (P7a-c in S19, S20; P7d in the 30 traces with a 112 call) | holds (P7d) | n/a | n/a | n/a | n/a | n/a | n/a |

If any property is violated in the release traces, that is a finding about
the implementation, not about the ablations, and it is reported before any
further work.

Note (2026-12-03, after the results): observed as expected except A1 S6,
where P3 (P3d) and P4 (P4a) are violated once each, in run 3, by the same
alert; see the notes under P3 and P4. No property is violated in the 69
release traces.

## 4. Assumptions

- The order of lines in a trace is the order of the corresponding events for
  lines written by the same thread; across agents only causally related
  lines (a message and its reception, an operation and its signal) are
  assumed ordered. P1 avoids comparing unrelated lines of the two agents; P4
  and P5 compare only causally related lines.
- An `alert(<agent>,<n>)` id is unique within a trace (the sequence starts at
  the agent's start time, `!init_alert_ids`).
- The driver is the only source of biomarker readings in these traces (no
  `sensor_simulator`), so every RECORD must come from a STEP.
- Readings are pushed at least 1.5 s after a transition (`GOTO` waits
  1500 ms), so no reading falls inside a hand-over in these traces.
