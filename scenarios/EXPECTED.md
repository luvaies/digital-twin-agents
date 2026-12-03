# Expected results of the end-to-end scenarios

Each section below was written before the scenarios of its phase were run,
from reading the code only, and was not changed after the results were seen.
Later sections were appended; earlier ones were left as they were.

*Editorial note (2026-11-05): wording and layout were revised for
publication. Every prediction (steps, values, actions, outcomes, including
those that turned out to be wrong) is unchanged from the version written
before each phase.*

Common inputs in every scenario (deterministic, one step per second):
HR = 75 bpm, glucose = 100 mg/dL, precision 0.95, source `wearable`;
controlled-environment sensors PM2.5 = 12 µg/m³ and humidity = 55 %.
S1 has 12 steps with SpO2 = 97. S2–S4 have 5 steps with SpO2 = 97 followed by
7 steps at the low value.

Wall-clock times in the traces are log times, not response times. The order
of log lines from concurrent agents may vary between runs.

---

## A. Original code, before fixes A and B

*Written 2026-11-03 22:58 (+01:00).*

In S1–S4 every biomarker reading should end with "Failed to process reading …
Ignoring." in both monitoring agents. The artifacts emit the biomarker type as
a Java `String`, which Jason receives as the string term `"spo2"`; it does not
unify with the atom `spo2` used in `mean/2`, `history/2` and `thr/3`. No alert
is raised and the coordinator receives nothing, so S2, S3 and S4 fail against
the intended behaviour.

## B. With fixes A (atoms in artifact signals) and B (ninth argument EnvStatus)

*Written 2026-11-03 22:58 (+01:00), together with section A.*

**S1. Normal, controlled environment** (SpO2 97, HR 75, glucose 100).
No `ALERT` line, no "ALERT received" in the coordinator and no call.

**S2. Deterioration, controlled environment** (SpO2 88 from step 6).
- `controlled_env_agent` alerts at the first 88 reading (step 6), with
  RiskScore = 0.45·0.75 + 0.25·1.00 (rapid drop) + 0.30·0.02 = 0.5935, level
  warning.
- The coordinator classifies the threshold as urgent, resolves the final
  severity as urgent, finds no past cases (CBR cold start) and calls the
  doctor. Combined factors are not evaluated, as the environment is
  controlled.
- Because both agents process every reading, `non_controlled_env_agent` also
  alerts at step 8 after three confirmations (R = 0.520, warning). The
  coordinator resolves it as urgent and, with the doctor already called,
  notifies the family.
- No further alerts follow, since `alert_open` stays set after the doctor and
  family acknowledgements.

**S3. Deterioration, non-controlled environment** (transition first,
pollution = 35).
- `non_controlled_env_agent` prints "reading #1 of 3", "#2 of 3" and
  "confirmed after 3 readings", and escalates at step 8 (R = 0.563, warning).
  The coordinator resolves it as urgent and notifies the family.
- However, `controlled_env_agent` also processes the step-6 reading and alerts
  without confirmation (R = 0.45·0.75 + 0.25·1 + 0.30·0.15 = 0.6325, urgent).
  The coordinator calls the doctor and prints "COMBINED FACTORS" without
  escalating, since PM 35 does not exceed 50.
- The intended behaviour, confirmation before escalation, is therefore not
  met.

**S4a** (SpO2 = 91, pollution = 65, non-controlled). No agent alerts, because
91 is not below 90, so the coordinator never evaluates combined factors. The
current logic does not allow this escalation.

**S4b** (SpO2 = 88, pollution = 65, non-controlled).
- At step 6 `controlled_env_agent` alerts (R = 0.6325). The coordinator
  resolves it as urgent, calls the doctor, evaluates combined factors and
  prints "ESCALATING TO CRITICAL … High pollution (65)", then calls 112.
- The 112 acknowledgement (`emergency_ack`) clears `alert_open`, so
  `controlled_env_agent` probably alerts again at step 7 (R = 0.5075). The
  coordinator resolves it as urgent and, with the doctor in cooldown,
  notifies the family.
- `non_controlled_env_agent` alerts at step 8 and the family is notified.

---

## C. With fixes 4d8ea42, c2aeb16, 7ad30ee and 2a004da

*Written 2026-11-04, after these four commits and before running any scenario
on them.* The only run made on this group of changes beforehand was
`s4c_combined_aqi_prefix_run1`, at 589677f, before the fixes. It showed
"COMBINED FACTORS" without "ESCALATING TO CRITICAL": the AQI reading had
replaced the pollution value in the coordinator.

Changes covered:
- **4d8ea42** — the coordinator keeps pollution and AQI as separate beliefs.
- **c2aeb16** — the CBR compares the planned action as a string.
- **7ad30ee** — each monitoring agent processes biomarker readings only when
  `environment/1` is its own (`controlled_env_agent` → controlled,
  `non_controlled_env_agent` → noncontrolled).
- **2a004da** — `alert_open(Type, Tier)`, where tier 1 means beyond the
  low/high thresholds and tier 2 beyond the critical thresholds. A reading of
  the same or a lower tier does not raise a new alert; a higher tier does.
  The alert closes when the value returns to the normal range, and
  acknowledgements no longer close it.

New scenarios:
- **S4c** — S4b plus AQI = 20, pushed right after pollution at every step.
- **S5a** (controlled) — SpO2 97×5, 88, 88, 97, 97, 88, 83, 83 (12 steps).
- **S5b** (non-controlled, no pollution) — SpO2 97×5, 88, 88, 88, 97, 88, 88,
  88, 83, 83 (14 steps).

Risk scores are predicted only where the history of the alerting agent is the
same as in the section B runs.

**S1.** No alerts and no coordinator episodes (unchanged).

**S2 (controlled).**
- Only `controlled_env_agent` alerts: step 6, R = 0.5935 (warning), tier 1.
  The coordinator resolves it as urgent and calls the doctor; no combined
  factors.
- `non_controlled_env_agent` prints no confirmation messages and no alert.
- Exactly one coordinator alert and one episode. No further alerts while SpO2
  stays at 88.

**S3 (non-controlled, pollution 35).**
- `controlled_env_agent` does not alert.
- `non_controlled_env_agent` prints "#1 of 3" at step 6, "#2 of 3" at step 7
  and "confirmed after 3 readings" with an alert at step 8 (R = 0.563,
  warning).
- The coordinator resolves it as urgent; the doctor has not been called
  before, so it calls the doctor, then evaluates combined factors without
  escalating (PM 35 does not exceed 50).
- Exactly one coordinator alert. Confirmation before escalation is now met.

**S4a (SpO2 91, PM 65).** No alerts (unchanged).

**S4b (SpO2 88, PM 65).**
- No alert from `controlled_env_agent`.
- `non_controlled_env_agent` alerts at step 8 after three confirmations
  (R = 0.563). The coordinator resolves it as urgent, calls the doctor,
  evaluates combined factors, prints "ESCALATING TO CRITICAL … (65 …)" and
  calls 112.
- The monitoring agents log the 112 acknowledgement without closing the
  alert, so no further alerts follow in steps 9–12. Exactly one coordinator
  alert.
- Compared with section B, the escalation moves from step 6 to step 8.

**S4c (S4b + AQI 20).** Same as S4b, including "ESCALATING TO CRITICAL", since
the AQI value no longer replaces pollution.

**S5a (controlled: close, reopen, higher tier).**
- Step 6: alert at tier 1 (R = 0.5935); urgent; the doctor is called.
- Step 7 (88): no alert.
- Step 8 (97): "Alert for spo2 closed".
- Step 9 (97): nothing.
- Step 10 (88): a new tier-1 alert; urgent; the doctor is in cooldown (2 min),
  so the family is notified. The CBR should report "only 1 matching cases …
  (need 3)" if the step-6 episode already has a non-pending outcome (before
  fix c2aeb16 the count was always 0). The exact count is not asserted
  because of the acknowledgement race described below.
- Step 11 (83): alert at tier 2 (re-escalation); the threshold is critical
  and 112 is called.
- Step 12 (83): no alert.
- Three coordinator alerts in total.

**S5b (non-controlled: close, reopen, higher tier).**
- Steps 6–8: "#1 of 3", "#2 of 3", confirmed, and a tier-1 alert at step 8.
  The coordinator resolves it as urgent, calls the doctor and evaluates
  combined factors without escalating (no pollution data).
- Step 9 (97): "Alert for spo2 closed"; the counter is reset.
- Steps 10–12: "#1 of 3", "#2 of 3", confirmed, and a tier-1 alert at
  step 12; urgent; the doctor is in cooldown, so the family is notified.
- Step 13 (83): the critical plan finds the counter already at 3; it becomes
  4 ≥ 2, so a tier-2 alert is raised at once; critical; 112 is called.
- Step 14 (83): no alert.
- Three coordinator alerts in total. `controlled_env_agent` never alerts.

*Known limitation noted before running:* the acknowledgement signal is raised
inside the call operation, so `record_ack_outcome` may update the previous
episode instead of the new one (seen in the section B traces, where the
family acknowledgement for episode 2 was recorded on episode 1). It is not
fixed in this phase and only affects which episode receives the outcome
"no_data".

---

## D. With 512cdea (episode stored before the call), c30898e (one patient id) and e591d71 (post-alert follow-up)

*Written 2026-11-04, after these commits and before running any scenario on
them.* Section C results observed: everything as expected, except that the
CBR reported "cold start" at the second alert of S5a/S5b, because the doctor
acknowledgement was handled before `store_episode` (the race noted at the end
of section C).

Alerts, triage actions and steps are the same as in section C for every
scenario. The changes are:

- Each episode receives "Episode N ack recorded" for its own id, right after
  it is stored (no lag of one episode).
- All episodes carry `patient=patient_001`.
- After each stored episode the alerting agent prints "Follow-up started for
  episode N" and later "Episode N outcome: X", and the coordinator prints
  "Episode N outcome recorded: X".

Expected outcomes (follow-up readings are counted after the alert reading):

| Scenario | Episode (step, action) | Outcome | When |
|---|---|---|---|
| S1, S4a | none | — | — |
| S2 | 0 (6, call_doctor) | stable | step 9 (3 readings) |
| S3 | 0 (8, call_doctor) | stable | step 11 |
| S4b | 0 (8, call_doctor) | stable | step 11 (the 112 acknowledgement of the combined escalation only writes no_data on episode 0 before that) |
| S4c | same as S4b | stable | step 11 |
| S5a | 0 (6, call_doctor) | improved | step 8 (after 1 reading) |
| S5a | 1 (10, notify_family) | worsened | step 11 (after 0 readings) |
| S5a | 2 (11, call_112) | none (only 1 reading before the end) | — |
| S5b | 0 (8, call_doctor) | improved | step 9 (after 0 readings) |
| S5b | 1 (12, notify_family) | worsened | step 13 |
| S5b | 2 (13, call_112) | none | — |

CBR messages:
- First alert of each scenario: "no resolved episodes yet — cold start".
- S5a step 10 and S5b step 12 (urgent, planned action call_doctor): episode 0
  is resolved (improved), so "only 1 matching cases for spo2 (need 3) —
  keeping urgent".
- S5a step 11 and S5b step 13 (critical, planned action call_112): there is no
  call_112 case, so "only 0 matching cases … keeping critical".
- No scenario reaches `cbr_min_cases(3)`, so the CBR never escalates here.

---

## E. With 2ea69a8 (CBR compares cases by triage severity) — scenario S6

*Written 2026-11-04, after 2ea69a8 and before running any scenario on it.*
Section D results observed: everything as expected (24 of 24 runs).

No change in the triage of S1–S5b is expected. In S5a/S5b the CBR counts are
the same as in section D (steps 10/12: one urgent case; steps 11/13: no
critical case), because there the planned action and the stored severity
happen to select the same episodes. S1–S5b are re-run once each as a
regression check.

**S6 (controlled, CBR escalation).** SpO2 97×5, then four cycles of 88, 83,
97, with 122 steps of 97 after each of the first three cycles (about 126 s
between cycles, so the 120 s doctor cooldown has expired at each 88 reading),
and 97, 97 at the end: 385 steps, about 6.5 min. The 88 readings are at steps
6, 131, 256 and 381.

| Cycle | Step 88 (tier 1) | CBR (urgent cases among top 5) | Action | Step 83 (tier 2) | CBR (critical) | Action | Step 97 |
|---|---|---|---|---|---|---|---|
| 1 | 6 | cold start | call_doctor (ep 0) | 7: ep 0 worsened | 0 critical cases | call_112 (ep 1) | 8: ep 1 improved |
| 2 | 131 | 1 case (need 3); keep urgent | call_doctor (ep 2) | 132: ep 2 worsened | 1 case; keep | 112 in cooldown, so notify_family (ep 3) | 133: ep 3 improved |
| 3 | 256 | 2 cases; keep urgent | call_doctor (ep 4) | 257: ep 4 worsened | 2 cases; keep | notify_family (ep 5) | 258: ep 5 improved |
| 4 | 381 | **3 cases, all worsened, rate 1.0 ≥ 0.60: "escalating urgent → critical"** | **call_112** (ep 6, severity critical, value 88); 112 was last called at step 7, more than 300 s earlier | 382: ep 6 worsened | 3 critical cases, none worsened (ep 1, 3, 5 improved); keep | 112 in cooldown, so notify_family (ep 7) | 383: ep 7 improved |

Reasoning for cycle 4: the similarity to the value 88 is 1.0 for the urgent
episodes at 88 (ep 0, 2, 4) and 0.883 for the critical episodes at 83 (value
range 30), so the top 5 contains the three urgent cases. At step 382 the top 5
for the value 83 is ep 1, 3 and 5 (similarity 1.0) plus two of the cases at
88; ties keep insertion order, so these are ep 0 and ep 2 (urgent), and the
critical count is 3 with none worsened.

Not asserted: the exact risk scores, and whether the CBR at an 83 step
already sees the "worsened" outcome of the same step (the outcome and the new
alert are sent in that order but handled concurrently); neither changes the
decisions above. The margin of about 6 s on the doctor cooldown (about 126 s
against 120 s) and of 74 s on the 112 cooldown rely on each step taking at
least 1 s, which `.wait(1000)` guarantees.

---

## F. Review of alert-blocking and failure handling — regression and S7–S12

*Written 2026-11-07, after the changes of this review and before running any
scenario on them.* The changes are not committed yet; the traces record the
base commit and `dirty>0`. Policy decisions taken by the project owner for
this phase: ambient status unknown → its weight moves to deviation; alert
delivery → automatic retry with the same id; sensor loss → family/caregiver
check only if an alert for that biomarker is open; environment change →
hand-over of open alerts, follow-ups and history.

Changes covered (see README, "Contracts"):
- the alert is always sent once `check_alert` decides it: a risk score that
  cannot be computed is sent as `unavailable`; an uncovered trend pattern is
  `indeterminate` and handled like insufficient history; ambient status
  `unknown` moves its weight to deviation;
- `handle_emergency/10` with an alert id; replies `accepted`,
  `completed(Action, EpisodeId)`, `failed(Reason)`; retries; idempotent
  coordinator; the episode id now arrives in `completed` (the line
  "Follow-up started for episode N" is unchanged);
- artifact sensor states as atoms (`sensor_status`, `env_sensor_status`,
  `noncontrolled_sensor_status`); sensor loss as `handle_sensor_loss/4`;
- hand-over protocol between the monitoring agents;
- CBR only uses episodes of the same patient with an observed outcome;
- HR critical-low uses the low counter; opposite-direction readings reset
  the other counter.

### Regression S1–S6 (one run each, label `f_run1`)

All checks of section D (S1–S5b) and section E (S6) hold unchanged: same
alerting steps, risk scores (S2 0.5935, S3/S4b/S4c 0.563, S5a step 6
0.5935), triage actions, episode ids, follow-up outcomes and CBR messages.
Lines that change but are not asserted by those checks: the agent ALERT line
gains `id=… trend=… ambient=…`; in non-controlled scenarios the controlled
agent prints the hand-over and the non-controlled agent "Took over
monitoring"; in S4b/S4c the store prints `update_episode | id=0 |
severity=critical | action=call_doctor_and_112`.

### New scenarios (one run each, label `f_run1`)

**S7 `s7_trend_indeterminate`** (controlled; SpO2 97, 97, 90, 91, 88, 88).
- `controlled_env_agent` alerts at **step 5** (the first 88), tier 1,
  `trend=indeterminate`, R = 0.531 (warning). No "Escalation failed".
- Coordinator: urgent threshold, final urgent, CBR cold start, call_doctor
  (episode 0). Step 6: no new alert. Exactly one coordinator alert.
- Before this review (same sequence, ad hoc run on the base commit):
  "Escalation failed for spo2" at step 5 and no alert when no reading follows.

**S8 `s8_sensor_loss`** (controlled; 97 × 5, 88, 12 s without biomarker
readings, 97, 97).
- Step 6: tier-1 alert, R = 0.5935, call_doctor (episode 0), follow-up started.
- During the gap: `controlled_env_agent` prints "SENSOR LOST" for glucose, hr
  and spo2, a fallback line for each ("no backup-sensor integration" for spo2
  and hr, "no backup device configured" for glucose) and "Monitoring state:
  DEGRADED". The coordinator prints "SENSOR LOSS during open alert: spo2
  (tier 1)" and the API "Family/caregiver asked to check patient (sensor
  loss) for spo2"; for glucose and hr "no open alert: recorded, no external
  action". No 112 call and no doctor call caused by the loss.
- `non_controlled_env_agent` prints no SENSOR LOST line.
- Step 7 (97): "SENSOR RESTORED" for the three sensors, "Alert for spo2
  closed", "Episode 0 outcome: improved (spo2, after 0 follow-up readings)".
- Exactly one coordinator alert.

**S9 `s9_env_unknown`** (non-controlled; no pm25/humidity readings at all;
PM 35; SpO2 97 × 5, 88 × 4).
- `env_status` stays unknown; "Env sensor pm25 lost" and "Env sensor humidity
  lost" appear.
- `non_controlled_env_agent`: #1 of 3 (6), #2 of 3 (7), confirmed and ALERT
  at step 8 with `env=unknown`, `ambient=unknown`, R = 0.6875 (urgent).
- Coordinator: urgent, CBR cold start, call_doctor, COMBINED FACTORS without
  escalation (PM 35); episode stored as `noncontrolled/unknown`.
- Step 9: no new alert. Exactly one coordinator alert.
- Before this review: "Escalation failed for spo2" at step 8, nothing reaches
  the coordinator (no `env_weight(unknown, _)`).

**S10 `s10_handoff`** (controlled; 97 × 5, 88, → noncontrolled, 88, 88, 88,
97, → controlled, 88, 97; steps are numbered without the transitions).
- Step 6: controlled tier-1 alert, R = 0.5935, call_doctor (episode 0).
- First transition: controlled prints "Hand-over to non_controlled_env_agent:
  open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)]"; the
  non-controlled agent "Took over monitoring"; the manager "Hand-over 1 …
  confirmed".
- Steps 7–9: no confirmation line and no alert (the transferred alert covers
  tier 1). Step 9: `non_controlled_env_agent` prints "Episode 0 outcome:
  stable (spo2, after 3 follow-up readings)".
- Step 10 (97): `non_controlled_env_agent` closes the alert.
- Second transition: "Hand-over 2 … confirmed".
- Step 11 (88): `controlled_env_agent` alerts again (tier 1; with the
  transferred history the trend is a drop of 9, R = 0.5935); doctor in
  cooldown → notify_family (episode 1); CBR "only 1 matching cases".
- Step 12 (97): alert closed, "Episode 1 outcome: improved".
- Two coordinator alerts in total.
- Before this review: the non-controlled agent would confirm and alert again
  at step 9 (duplicate) and the controlled agent would NOT alert at step 11
  (stale `alert_open`).

**S11 `s11_no_coordinator`** (controlled; no `emergency` agent; 97 × 5,
88 × 22).
- Step 6: ALERT `alert(controlled_env_agent,1)`.
- About 5 s and 10 s later: "resending (attempt 2 of 3)" and "(attempt 3 of
  3)"; about 15 s after step 6: "ALERT alert(controlled_env_agent,1) for spo2
  (tier 1) FAILED after 3 attempts".
- The next 88 reading (step 20–23) raises ALERT `alert(controlled_env_agent,2)`.
- Exactly two ALERT lines and one FAILED line. Whether the send itself
  reports an error is not asserted.

**S12 `s12_hr_direction`** (non-controlled; 97 × 3, then HR 160, 30, 30, then
75).
- Step 4: "Critical HR - reading #1 of 2". Step 5 (opposite direction):
  "Critical HR - reading #1 of 2" again. Step 6: "Critical HR confirmed after
  2 readings", ALERT hr value 30, tier 2; coordinator critical → call_112.
- Step 7: alert for hr closed. Exactly one coordinator alert.
- Before this review: confirmed at step 5 (160 and 30 shared the HIGH counter).

Not asserted in any scenario: exact confidence values, the order of lines of
concurrent agents, and the exact second at which the watchdog reports a loss.

## G. Environment model, sensor reception range and owner policies — regression and S13–S18

*Written 2026-11-07, after the changes of this phase and before running any
scenario on them.* The changes are not committed; the traces record the base
commit and `dirty>0`. The predicted risk scores were computed beforehand with
the real rules (`calculate_risk/8` on the Jason interpreter), not read from a
scenario trace.

Environment model stated by the project owner: the wearable travels with the
patient and is read (and recorded in the history) in both environments; the
home sensors (PM2.5, humidity, CO2, temperature, noise, light, motion) reach
the patient only at home, and the smart-city sensors (pollution, temperature,
outdoor humidity, AQI) only outdoors. No agent uses the ambient sensors of the
other environment.

Policies decided by the owner for this phase (thresholds: `THRESHOLDS.md`,
none clinically validated):
1. outdoor ambient = `pollution` > 50 µg/m³ or `humidity_outdoor` outside
   20–90 % → bad (values the non-controlled agent already had, previously
   applied to the home sensors);
2. home ambient = PM2.5 > 35, humidity outside 30–80 %, CO2 > 1000 ppm or
   temperature < 18 / > 26 °C → bad; unknown if any of the four has no current
   reading;
3. combined factors: the 112 cooldown is respected; they are also evaluated
   when the doctor was called recently (the family is notified); no home rule;
4. intensive monitoring (warning triage): outdoors, one reading beyond a
   threshold is enough for that biomarker; it travels in the hand-over; it lasts
   until `!cancel_intensive_monitoring(B)` on the coordinator;
5. no separate confirmation window (the sensor timeout acts as one);
6. sensor timeout = 3 × expected send period, the same in both environments;
   the scenario driver sets the period of every sensor to 2000 ms (lost after
   6 s, prolonged after 20 s);
7. wearable loss with readings awaiting confirmation → sensor check
   (`handle_sensor_loss(…, pending(N))`); prolonged loss (10 × period) → sensor
   check (`prolonged`); no alternate alert path if the coordinator fails.

Driver changes: every step also pushes CO2 650 ppm and temperature 22 °C
(home) and, when `pollution(PM)` is set, outdoor humidity 62 % after the
pollution (and after the AQI, if any). New step elements `g(G)`,
`pollution(PM)`, `home(CO2, T)`, `cancel_intensive(B)`.

### Regression S1–S12 (one run each, label `g_run1`)

Unchanged — every check of section F holds: S1, S2 (0.5935), S3 (0.563: the
outdoor ambient with pollution 35 and humidity 62 is good, as the home ambient
was before), S4a, S5a, S6, S7, S8, S10, S11, S12. Notes:
- S5b and S12 push no smart-city reading: the outdoor ambient is unknown
  (risk scores change, e.g. S5b step 8 R = 0.6875 urgent, but no check of
  section F asserts them; the triage actions are the same). In S5b the alert of
  step 12 (doctor in cooldown → family) now also prints "COMBINED FACTORS",
  without escalation (no pollution data).
- S8: the sensors are lost 6 s (instead of 5 s) into the 12-s gap; no
  prolonged loss (12 s < 20 s).
- S10: after returning home (step 11) the home ambient is unknown until the
  four home readings of step 11 are processed; they are pushed before the
  biomarkers, so the alert of step 11 is predicted with ambient good and
  R = 0.5935 as in section F. (If a biomarker reading were processed first, the
  ambient would be unknown and R = 0.8125, critical: that would be a FALLO of
  this prediction.)

Changed by policy 1:
- **S4b, S4c** (pollution 65 > 50): outdoor ambient **bad**; the alert of step
  8 has `env=bad`, **R = 0.605 (urgent)** instead of 0.563 (warning). Triage,
  combined escalation (doctor + 112), episode outcome and CBR as in section F.
- **S9** (`indoor_env(false)`, pollution 35): the outdoor ambient is now
  computed from the smart-city sensors and is **good**; no ambient sensor is
  reported lost (the home sensors are out of range outdoors). Alert at step 8
  after 3 confirmations, `env=good`, R = 0.563 (warning); coordinator urgent →
  doctor → COMBINED FACTORS, no escalation; stored context
  `noncontrolled/good`. The unknown-ambient case is now covered by S5b/S12.

### New scenarios (one run each, label `g_run1`)

**S13 `s13_home_ambient`** (controlled; 97 × 3, CO2 1200, 97, 97, 88, 97,
temperature 17 (CO2 650), 97, 97, 88, 97, temperature 22, 97, 97, 88, 97).
- `controlled_env_agent` prints "Environment -> status=" good (step 1), bad
  (step 4), good (step 12), and no other status change.
- Alerts at steps 6 and 10 with `env=bad`, R = 0.6229 (urgent); at step 14
  with `env=good`, R = 0.5935 (warning).
- Coordinator: step 6 urgent → doctor; step 10 and 14 urgent with the doctor in
  cooldown → family (no combined factors: controlled environment).
- Outcomes: episodes 0, 1, 2 improved at steps 7, 11, 15.

**S14 `s14_reception_range`** (controlled, pollution 30 pushed every step;
97 × 3, to noncontrolled, 97 × 4, to controlled, 97 × 3).
- `controlled_env_agent`: ambient good (step 1), unknown when the patient
  leaves (step 3), good again after returning (step 8).
- `non_controlled_env_agent`: ambient good from step 4 with exactly
  `pollution` and `humidity_outdoor`, unknown when the patient returns home
  (step 7); its "Non-controlled sensor:" lines appear only in steps 4–7.
- History (`[HHA] update_env`): home types (pm25, humidity, co2, temperature)
  only with `environment=controlled`; smart-city types (pollution,
  humidity_outdoor) only with `environment=noncontrolled`. Wearable records
  (`update_record`) with both `environment=controlled` and
  `environment=noncontrolled`.
- No alert, no SENSOR LOST, no ambient sensor lost; hand-overs 1 and 2
  confirmed.

**S15 `s15_intensive`** (noncontrolled, pollution 30; 97 × 5, glucose 220 × 3,
150, to controlled, to noncontrolled, 220, 150, cancel, 220 × 3, 100).
- Steps 6–8: "High glucose - reading #1 of 3", #2, confirmed; ALERT glucose
  220 at step 8, R = 0.467 (warning). Coordinator: warning (borderline,
  confidence 0.537) → family; intensive monitoring requested to
  `non_controlled_env_agent`, which prints "INTENSIVE MONITORING of glucose
  ACTIVE".
- Step 9: alert closed. Both hand-overs carry `intensive monitoring=[glucose]`
  and both take-overs report it.
- Step 10: "reading #1 of 3 normally required; intensive monitoring of glucose
  active: escalating now"; ALERT at step 10 (one reading), urgent risk:
  R = 0.617 with ambient good (or 0.65 if the outdoor readings of that step are
  processed after the glucose reading; urgent in both cases). Coordinator:
  urgent → doctor.
- Step 11: closed. Cancellation: the non-controlled agent prints "INTENSIVE
  MONITORING of glucose CANCELLED".
- Steps 12–14: #1 of 3, #2 of 3, confirmed; ALERT at step 14, R = 0.467
  (warning); coordinator: family already notified (< 1 min) → monitor (no new
  intensive request).
- Outcomes: episodes 0, 1, 2 improved at steps 9, 11, 15.

**S16 `s16_combined_cooldown`** (noncontrolled, pollution 60; 97 × 5, 88 × 3,
97, 88 × 3, 97).
- Alerts at steps 8 and 12, `env=bad`, R = 0.605 (urgent).
- Step 8: urgent → doctor → COMBINED FACTORS → ESCALATING (60) → 112;
  `update_episode | id=0 | severity=critical | action=call_doctor_and_112`.
- Step 12: doctor in cooldown → family → COMBINED FACTORS → "112 was already
  called … within the cooldown: not called again"; no second 112.
- API calls in order: doctor (8), 112 (8), family (12).

**S17 `s17_combined_after_doctor`** (noncontrolled, pollution 30, then 60 from
step 10; 97 × 5, 88 × 3, 97, 88 × 3, 97).
- Step 8: `env=good`, R = 0.563 (warning risk; urgent threshold) → doctor →
  COMBINED FACTORS, no escalation (pollution 30).
- Step 12: `env=bad`, R = 0.605 (urgent) → doctor in cooldown → family →
  COMBINED FACTORS → ESCALATING (60) → 112;
  `update_episode | id=1 | severity=critical | action=notify_family_and_112`.
- API calls in order: doctor (8), family (12), 112 (12).

**S18 `s18_loss_pending`** (noncontrolled, pollution 30; 97 × 5, 88, 88, 26 s
without biomarker readings, 97, 97).
- Steps 6–7: "Low SpO2 - reading #1 of 3", #2; no alert.
- During the gap (step 7): `non_controlled_env_agent` "SENSOR LOST" for
  glucose, hr and spo2. Coordinator: spo2 "SENSOR LOSS with 2 reading(s)
  awaiting confirmation" → sensor check for spo2; glucose and hr "no open
  alert: recorded, no external action".
- Later in the gap: "PROLONGED SENSOR LOSS" for the three sensors (agent and
  coordinator), each followed by a sensor check.
- Sensor checks in total: spo2 (pending), then glucose, hr and spo2
  (prolonged) — 4. Step 8: SENSOR RESTORED × 3. No alert, no doctor, family
  or 112 call. `controlled_env_agent` prints no SENSOR LOST line.

## H. Unknown ambient scored as the worst known state (option B)

*Written 2026-11-08, after the change and before running any scenario on it.*
Owner decision: an `unknown` ambient status is never treated as good; the
risk score uses the penalty of `bad` with the normal environment weight
(before: the environment weight moved to the deviation term, which made
`unknown` weigh more than `bad` and could alone push a score past 0.80). The
trend rule is unchanged (a missing trend still moves its weight to deviation).
Confidence (`conf`) is unchanged. Scores computed beforehand with the real
rules. Only the runs where an alert can have ambient `unknown` are repeated
(label `h_run1`); every other scenario has ambient good or bad at its alerts
and is unaffected.

- **S5b** (no smart-city readings, ambient unknown): every check of §F/§G
  holds; alerts with `env=unknown`: step 8 R = 0.605 (urgent), step 12
  R = 0.605 (urgent), step 13 R = 0.8425 (critical). Triage unchanged
  (doctor, family, 112).
- **S12** (ambient unknown): every check holds; the HR alert of step 6 has
  `env=unknown`, R = 0.74375 (urgent); coordinator critical by threshold → 112.
- **S10**: every check of §G holds (step 11 ambient good, R = 0.5935). If the
  step-11 biomarker were processed before the home readings, R would now be
  0.6229 (urgent), no longer 0.8125 (critical).
- **S15**: every check of §G holds; the alert of step 10 has R = 0.617 with
  ambient good, or 0.645 if the outdoor readings of that step were processed
  after the glucose reading (before option B: 0.65).

## I. Hand-over: activation perceived from the environment, state merged

*Written 2026-11-11, after the change and before running any scenario on it.*
Reproduced before the change with fault injection (tests
`handover_timeout_test` 3/6, `handover_rapid_test` 4/6): with the first
hand-over delayed beyond the 5-s timeout both monitors processed the same
reading and the transferred alert, follow-up and history were lost; a rapid
return overwrote the original state with an empty transfer. Changes (owner
decision): `EnvSensorArtifact` publishes `patient_environment(Env, Seq)`, set
by `environment_manager` before it asks for the hand-over, and each monitor
is active exactly while it perceives its own environment; `take_over` merges
instead of replacing (newer local alert and follow-up kept, transferred history
appended); a late hand-over for an environment the patient has already left
again is ignored; the manager no longer forces an empty take-over on timeout,
it only reports it; readings arriving before the transferred state are
processed by the incoming monitor (policy 3a).

Without injected faults the hand-over completes before the next reading, so
the scenarios with transitions behave as in §G/§H (label `i_run1`): every
check of S10, S14 and S15 holds, and S2 (controlled start) and S3
(non-controlled start through a transition) are unchanged. New lines, not
asserted: "ACTIVE: patient perceived in …" / "INACTIVE: …" from the monitors.

## J. Alert ids unique across restarts

*Written 2026-11-11, after the change and before running any scenario on it.*
Reproduced before the change (`tests/monitor_restart_test`, real
`.kill_agent` / `.create_agent` of `controlled_env_agent` while the
coordinator keeps running): the first alert after the restart reused
`alert(controlled_env_agent,1)`, the coordinator answered "already completed
(retry)" and nobody was notified. Change (owner decision): the format
`alert(Agent, N)` is kept, and the sequence starts at the agent's start time
in ms (`alert_id_base/1`), so the K-th alert of a run is `alert(Agent, Base+K)`.
Tests were adapted mechanically (`Base + K` instead of `K`), with the same
assertions.

Scenarios (label `j_run1`): every check of §G/§H holds for S2, S5a and S10;
S11 holds with "alert 1/2" read as the first and second alert of the run
(Base+1, Base+2): resent as attempts 2 and 3, one FAILED line, a new alert at
steps 20–23. Only the printed ids change.

## K. Final regression of the complete chain (2026-11-11)

*Written before the runs.* Code: phases F–J (not committed; traces record the
base commit and `dirty>0`). Every scenario S1–S18 is run once (label
`k_run1`) and checked against the latest predictions for it: §G for every
scenario, with the §H values for S5b, S12 and S15 and the §J reading of the
alert ids for S11. Expected: every check passes except the known prediction
error of §G for S13 (the home ambient is briefly `good` at step 8 because CO2
returns to normal before the temperature drops; reported in REPORT §11).

## L. Publication regression on a clean commit, three runs per scenario (2026-11-12)

*Written 2026-11-12, before the runs.* Code: commit `33659ac` (the review of
phases F–K, committed on 2026-11-12), plus the commit that adds this section
and its checks in `scenarios/extract.py`; neither changes agents, artifacts or
the driver. Every scenario S1–S18 is run three times (labels `l_run1`,
`l_run2`, `l_run3`), each in a new JVM, from a clean working tree: every trace
header must record `dirty=0`.

Expected:
- every check of §K holds in every run (§G, with the §H values for S5b, S12
  and S15 and the §J reading of the alert ids for S11);
- **S13, corrected prediction.** §G predicted no ambient change at step 8.
  That prediction was wrong (REPORT §11): CO2 returns to 650 ppm before the
  temperature drops to 17 °C in the same step, so the home ambient is `good`
  and then `bad` at step 8. Prediction for §L: controlled ambient good (1),
  bad (4), good (8), bad (8), good (12). The §G prediction stays as it was;
  §K counted it as failed;
- exit 0, no exceptions and no inapplicable plans in every run;
- **repeatability:** within each scenario the decisions are identical in the
  three runs (agent alerts with step, value, ambient, risk score, level and
  trend; stored episodes with severity and action; API calls; follow-up
  outcomes; CBR messages; ids and times excluded). Two values depend on the
  order in which readings of the same step are processed and may differ
  between runs without being a defect (§H): S10 step 11 (R = 0.5935 with
  ambient good, 0.6229 otherwise) and S15 step 10 (R = 0.617 or 0.645). In
  every earlier run the first value was observed; a different value in a run
  will be reported, not hidden.

## M. Closed dialogue with the 112 on behalf of the patient (2026-11-14)

*Written 2026-11-14, before any run of S19 or S20 and before the phase M
runs.* Code: commits `08437a4` (dialogue in the coordinator, the emergency API
stub, the store and the driver; scenarios S19 and S20) and `6efe9d1` (test
`dialogue_test`), plus the commit that adds this section and its checks. The
monitoring agents, the environment manager, the experiment runner and the
shared monitoring file are unchanged since phase L (`363bd2c`). Every scenario
S1–S20 is run three times (labels `m_run1`, `m_run2`, `m_run3`), each in a new
JVM, from a clean working tree.

**Owner decisions (pending clinical validation), confirmed on 2026-11-14:**

| Id | Decision |
|---|---|
| D1 | The DTA presents itself as an automatic representative only in the 112 call. Doctor and family calls are unchanged (documented limitation). |
| D2 | Authorised query types: `current_value`, `location`, `previous_episodes`, `consciousness`. Any other is refused. |
| D3 | `consciousness` is authorised but the prototype has no such datum: answered `unknown`. It is not inferred from the motion sensor. |
| D4 | The dispatcher identity is an id the stub announces when it accepts the call. It is a correlation, not an authentication. |
| D5 | A dialogue stays open while the call that opened it exists; the next 112 call for the same biomarker replaces it. No time limit of its own. |

The risk scores below were computed before the runs with the transcription of
the agents' rules in `tools/temporal_experiment.py` (`Monitoring`, controlled
environment, ambient good, HR 75), which raised the same alerts as the agents
in the cross-check of REPORT §17; the same prefixes give the same values in the
§L traces (S2 and S5a: SpO2 88 after 97×5 → R = 0.5935; S5a: 83 → 0.706).
Each `ask112` adds 1 s without readings, so after the step before the queries
no sensor is silent for more than 5 s (timeout 3 × 2 s): no sensor loss.

### S19 `s19_dialogue_112`

Sequence: 97×5, 88, 97, 97, 83, ask112(current_value), ask112(location),
ask112(previous_episodes), ask112(consciousness), 83, 97, 97. Controlled.

- Step 6 (88): `controlled_env_agent` alert, tier 1, R = 0.5935 (risk level
  `warning`), trend available; coordinator: threshold urgent, final urgent,
  CBR cold start, doctor called; episode 0 stored `urgent`/`call_doctor`.
- Step 7 (97): alert closed; episode 0 outcome `improved`.
- Step 9 (83): alert, tier 2, R = 0.706 (risk level `urgent`); coordinator:
  threshold critical, final critical, CBR "only 0 matching cases for spo2"
  (episode 0 has severity urgent), 112 called; episode 1 stored
  `critical`/`call_112` before the call. Exactly one `CALLER` line
  (`kind=dta`, `on_behalf_of=patient_001`) before the 112 call line, and one
  `DISPATCHER` line with `dispatcher=dispatcher_1` and the same request after
  it.
- Queries, in this order, all on the request of that 112 call:

  | Query | Type | Status | Value | Source | Speaker |
  |---|---|---|---|---|---|
  | q1 | `current_value` | `answered` | `83.00` | `latest_reading` | `dta_for(patient_001)` |
  | q2 | `location` | `answered` | `controlled` | `latest_reading` | `dta_for(patient_001)` |
  | q3 | `previous_episodes` | `answered` | `total=2;improved=1;worsened=0;stable=0;unresolved=1` | `history` | `dta_for(patient_001)` |
  | q4 | `consciousness` | `unknown` | `no_data` | `none` | `dta_for(patient_001)` |

  q3, from the code: episode 0 has outcome `improved` since step 7 (the alert
  is closed by the first follow-up reading, 97, and the coordinator records
  it on receipt); episode 1 is stored before the 112 call and its outcome is
  `no_data` after the acknowledgement, so it is unresolved; its follow-up has
  no reading until step 10, after the queries. Hence total 2, improved 1,
  unresolved 1, as in the specification.
- Step 10 (83): no new alert (the open tier-2 alert covers it).
- Step 11 (97): alert closed; episode 1 outcome `improved`.
- Two coordinator alerts; external calls: doctor (step 6) and 112 (step 9)
  only; the queries cause none (no family notification, no sensor check).

### S20 `s20_dialogue_limits`

Sequence: 97×5, 83, ask112(home_address), ask112_as("alert(nobody,0)",
"dispatcher_1", current_value), ask112_wrong_dispatcher(current_value),
ask112(current_value), 97, 97. Controlled.

- Step 6 (83): alert, tier 2, R = 0.706 (`urgent`); coordinator: threshold
  critical, final critical, CBR cold start, 112 called; episode 0 stored
  `critical`/`call_112`; one `CALLER` before the call and `DISPATCHER …
  dispatcher_1` after it.
- Queries:

  | Query | Type | Request | Status | Value | Source | Speaker |
  |---|---|---|---|---|---|---|
  | q1 | `home_address` | the 112 call | `refused` | `not_authorised` | `none` | `dta_for(patient_001)` |
  | q2 | `current_value` | `alert(nobody,0)` | `refused` | `unknown_request` | `none` | `dta` |
  | q3 | `current_value` | the 112 call, from `dispatcher_x` | `refused` | `unverified_sender` | `none` | `dta` |
  | q4 | `current_value` | the 112 call | `answered` | `83.00` | `latest_reading` | `dta_for(patient_001)` |

- Step 7 (97): alert closed; episode 0 outcome `improved`.
- One coordinator alert; the 112 call is the only external call.

### S19 and S20

Exit 0, no exceptions and no inapplicable plans; no `QUERY DROPPED` line.

### Regression S1–S18

- Every check of §L holds in every run (121 per run, 363 per set of three).
- The new lines are not captured by any existing expression of
  `scenarios/extract.py`. A `CALLER` line precedes and a `DISPATCHER` line
  follows each 112 call, with the same request, and there are no others:
  one pair in S4b, S4c, S5a, S5b, S12, S16 and S17, two in S6
  (`dispatcher_1`, `dispatcher_2`), none elsewhere. Checked as one extra check
  per run, counted apart from the 121.

### All scenarios

- Every trace header records the same commit and `dirty=0`.
- **Repeatability:** within each scenario the decisions are identical in the
  three runs (as in §L, plus the dialogue answers), except the two values that
  §L documented as order-dependent: S10 step 11 and S15 step 10.
- The laboratory evaluation (`./gradlew runExperiment`) gives the same 5000
  decisions as the committed `experiment_log.csv`.

## N. Ablations (2026-12)

*Written 2026-12-02, before any ablation run, from reading the code only.*
Code: the release code (`src/` unchanged since `53ae9eb`, v1.0.0) plus the
wrappers in `scenarios/ablation/`, committed together with this section. Each
ablation is a wrapper in the style of `tests/*.asl`: the production agent is
included unchanged and the ablated plan is added at the beginning of the plan
library (`.add_plan(…, self, begin)`) by an initial goal, so it is selected
before the production plan. Each run uses the driver beliefs of its base
scenario unchanged (same readings, same order). Five runs, three times each
(label `abl_run1`–`abl_run3`), each in a new JVM, from a clean working tree:

| Run | Ablation | Base scenario | Wrapped agents |
|---|---|---|---|
| `a1_s6_no_cbr` | A1 no CBR | S6 `s6_cbr_escalation` | `emergency` |
| `a2_s4b_no_ambient` | A2 no ambient context | S4b `s4b_combined_88` | both monitors, `emergency` |
| `a2_s17_no_ambient` | A2 no ambient context | S17 `s17_combined_after_doctor` | both monitors, `emergency` |
| `a3_s10_no_transfer` | A3 no state transfer | S10 `s10_handoff` | both monitors |
| `a3_s15_no_transfer` | A3 no state transfer | S15 `s15_intensive` | both monitors |

Run with `scenarios/run_scenario.sh ablation/<run> abl_run<k>`; the trace is
`scenario_results/raw/<run>_abl_run<k>.log`. Checked by
`scenarios/extract_ablation.py`.

**Definitions of the ablations.**

- **A1 (no CBR).** `+!cbr_adjust` is replaced by a plan that leaves the model
  severity (threshold and risk score, `resolve_final_severity`) unchanged and
  prints `[EMERG] [ABLATION A1] CBR adjustment skipped for alert <id> (<b>):
  severity kept <s>`. Episodes are still stored and their outcomes recorded;
  the case base is never queried.
- **A2 (no ambient context).** Two parts, both needed because the ambient
  context reaches the decisions by two independent paths:
  (a) monitors: the ambient status stays `unknown` for the whole run (the
  production rules still compute good/bad, the wrapper does not adopt it and
  prints `[<tag>] [ABLATION A2] ambient status <S> not used` when the
  computed status changes to good or bad). **Choice:** `unknown` rather than
  removing the environment term, because `unknown` is an existing production
  state (no current ambient reading; risk scored with the penalty of `bad`
  per §H, confidence without the ambient factor) and needs no change of
  weights; removing the term would mean changing `risk_weight/3` and
  redistributing its 0.20–0.30, i.e. a re-tuning (rule 3). Consequence, stated
  beforehand: without ambient data the risk is scored as in a bad ambient, so
  A2 makes the agents' risk score more conservative, never less.
  (b) coordinator: the outdoor readings `pollution` and `air_quality_index`
  are not recorded (`last_nonctrl_env/3` never exists), which is the
  production state before the first pollution reading; the coordinator prints
  `[EMERG] [ABLATION A2] <type> reading ignored` once per type. The
  combined-factors rule is still evaluated and takes its "no escalation" plan.
  Without (b), S4b and S17 would keep their 112 escalation, which reads the
  pollution value directly and not the agents' ambient status.
- **A3 (no state transfer at hand-over).** The outgoing monitor runs the
  production `+!hand_over` (same guards, same discarding of its local state)
  but sends `state([], [], [], [], [])`: open alerts, follow-ups, history,
  intensive monitoring and alert references are lost. Instead of the
  production line `Hand-over to <peer>: …` it prints
  `[<tag>] [ABLATION A3] Hand-over <seq> to <peer>: EMPTY state sent; local
  state discarded: open alerts=… follow-ups=… intensive monitoring=… history
  of <n> biomarkers`. The incoming monitor is production code: it merges the
  empty state, prints `Took over monitoring: … history transferred for 0
  biomarkers` and confirms to the manager. Note: the scenarios that start
  outdoors (S4b, S15, S17) begin with a hand-over controlled →
  non-controlled before step 1; in S15 that is the first of three A3
  hand-overs.

**Proof that the ablated plan ran** (checked in every run):

| Run | Install lines | Lines proving the ablated plan executed |
|---|---|---|
| A1 S6 | `[EMERG] [ABLATION A1] wrapper installed` × 1 | `[ABLATION A1] CBR adjustment skipped` × 8, one per coordinator alert (steps 6, 7, 131, 132, 256, 257, 381, 382), before the `store_episode` of that alert; no `[EMERG] CBR` line |
| A2 S4b | `[ABLATION A2] wrapper installed` × 3 (CTRL-ENV, NON-CTRL-ENV, EMERG) | `[NON-CTRL-ENV] [ABLATION A2] ambient status bad not used` × 1 (step 1); `[EMERG] [ABLATION A2] pollution reading ignored` × 1 (step 1); no `Environment -> status=` and no `Environmental data updated` line |
| A2 S17 | as S4b | `[NON-CTRL-ENV] … ambient status good not used` (step 1) and `… ambient status bad not used` (step 10, pollution 60); `pollution reading ignored` × 1 (step 1); no `Environment -> status=` and no `Environmental data updated` line |
| A3 S10 | `[ABLATION A3] wrapper installed` × 2 | `[ABLATION A3] Hand-over <seq> … EMPTY state sent` at **every** hand-over: 1 from CTRL-ENV, 2 from NON-CTRL-ENV; every `Took over monitoring` line ends `history transferred for 0 biomarkers`; no production `Hand-over to` line |
| A3 S15 | as S10 | `[ABLATION A3] Hand-over … EMPTY state sent` × 3: 1 CTRL-ENV (start), 2 NON-CTRL-ENV, 3 CTRL-ENV; 3 `Took over monitoring … for 0 biomarkers`; no production `Hand-over to` line |

*Note added 2026-12-02, after the `abl_run1`–`abl_run3` runs (the rows above
are unchanged).* The A2 rows were wrong about the **number** of "ambient
status <S> not used" lines: the line appears at every ambient reading whose
recomputation gives good or bad (S4b: 1 at step 1, then 2 per step; S17: the
same, `good` up to step 9 and `bad` from step 10), not only when the value
changes. Cause, in the wrapper (`a2_ambient_unknown.asl`): the plan meant to
stay silent on a repeated value (`@ablation_a2_same`) was added first and the
printing plan (`@ablation_a2_suppress`) second, both with
`.add_plan(…, begin)`, so the printing plan ended up first and, its context
also holding, is always selected. The ablation itself is not affected:
`env_status` stayed `unknown` in every run (no `Environment -> status=` line,
every alert `env=unknown`). The wrapper is left as it was run.
`extract_ablation.py` keeps the original check (it fails) and adds the
corrected one: one or more lines per step, with `bad` at every step in S4b and
`good` (steps 1–9) / `bad` (steps 10–13) in S17.

An install line that appears after the first use of the plan, or a
production line that the wrapper replaces (`[EMERG] CBR…` in A1,
`Environment -> status=` or `Environmental data updated` in A2, `Hand-over
to` in A3), means the ablation did not apply to that run: the run is then
invalid, not a result.

### A1 — S6 without CBR (`a1_s6_no_cbr`)

Same readings as §E (controlled; 88 at 6, 131, 256, 381; 83 one step later;
97 after each). Cycles 1–3 are decided as in §E: the CBR only kept the
severity there ("cold start", "only N matching cases"), so removing it
changes nothing but the CBR lines.

| Step | Alert | Severity (stored) | Action | Episode |
|---|---|---|---|---|
| 6 | 88, tier 1 | urgent | call_doctor | 0 |
| 7 | 83, tier 2 | critical | call_112 (`dispatcher_1`) | 1 |
| 131 | 88 | urgent | call_doctor | 2 |
| 132 | 83 | critical | 112 in cooldown → notify_family | 3 |
| 256 | 88 | urgent | call_doctor | 4 |
| 257 | 83 | critical | notify_family | 5 |
| **381** | 88 | **urgent** (§E: critical by CBR) | **call_doctor** (last doctor call at 256, ≈125 s > 120 s) | 6 `urgent`/`call_doctor` |
| **382** | 83 | critical | **call_112** (`dispatcher_2`): the last 112 call was at step 7, ≈375 s > 300 s | 7 `critical`/`call_112` |

- Outcomes unchanged: 0 worsened (7), 1 improved (8), 2 worsened (132),
  3 improved (133), 4 worsened (257), 5 improved (258), 6 worsened (382),
  7 improved (383). Tiers and closures unchanged.
- Effect of the CBR measured by this run: in cycle 4 the 112 call is made at
  the 83 reading (step 382) instead of the 88 reading (step 381), one step
  (≈1 s) later, and the doctor is called at 381. The number of 112 calls is
  the same (2). This depends on the scenario: the 112 cooldown had expired
  by step 382; with an 83 that did not come, there would be no 112 call.

§M checks of S6 (6): expected PASS — tiers and closures; episode outcomes;
`[§M proxy]` 2 × CALLER/112/DISPATCHER with `dispatcher_1`, `dispatcher_2`.
Expected **FAIL** — "triage per alert" (381 urgent doctor, 382 critical 112),
"CBR: cold, 0, 1, …, ESCALATE …" (no CBR line at all), "episode 6 stored as
critical / call_112" (urgent / call_doctor).

### A2 — S4b without ambient context (`a2_s4b_no_ambient`)

Non-controlled from before step 1, pollution 65 every step; 97 × 5, 88 × 7.

- Step 1: the non-controlled ambient would be `bad` (pollution 65 > 50):
  "ambient status bad not used"; `env_status` stays `unknown`. The coordinator
  ignores the pollution reading ("pollution reading ignored", once).
- Steps 6–8: "Low SpO2 - reading #1 of 3", #2, confirmed (confirmation does
  not depend on the ambient); ALERT spo2 88 at step 8, tier 1,
  **`env=unknown`**, trend available (stable abnormal), **R = 0.605
  (urgent)**: the same score as with `bad` (§H). `conf` without the ambient
  factor (not asserted).
- Coordinator, step 8: threshold urgent → final urgent; CBR cold start;
  call_doctor; "COMBINED FACTORS: Low SpO2 in non-controlled environment"
  (SpO2 88 < 92, outdoors) but **no "ESCALATING TO CRITICAL" and no 112
  call** (no pollution value). Episode 0 stored `urgent`/`call_doctor`,
  context `noncontrolled/unknown`; **no `update_episode`**; no CALLER or
  DISPATCHER line.
- Steps 9–11: follow-up; episode 0 `stable` at step 11. Step 12: no alert.
- API calls: doctor (8) only.

§M checks of S4b (10): expected PASS — no alert from the controlled agent;
"ack does not close the alert"; ack for the episode just stored; patient ids;
follow-up for every episode; outcomes `[(0, stable, 11)]`; CBR `['cold
start']`. Expected **FAIL** — "alerts at step 8 … env=bad, R = 0.605"
(env=unknown; R unchanged); "urgent → call_doctor → COMBINED FACTORS →
ESCALATING (65) → call_112" (no escalation); `[§M proxy]` 1 × 112 (none).

### A2 — S17 without ambient context (`a2_s17_no_ambient`)

Non-controlled, pollution 30, then 60 from step 10; 97 × 5, 88 × 3, 97,
88 × 3, 97.

- Step 1: "ambient status good not used"; step 10: "ambient status bad not
  used". Pollution ignored by the coordinator.
- Step 8: ALERT after 3 confirmations, **`env=unknown`, R = 0.605
  (urgent)** (§G: good, 0.563 warning). Final severity urgent in both cases
  (threshold); call_doctor; COMBINED FACTORS, no escalation (as in §G, but
  here for lack of data, not because 30 ≤ 50). Episode 0 `urgent`/
  `call_doctor`, `noncontrolled/unknown`.
- Step 9 (97): alert closed, episode 0 `improved`.
- Step 12: ALERT, `env=unknown`, R = 0.605 (urgent) (§G: bad, 0.605);
  doctor in cooldown → notify_family; CBR "only 1 matching cases"; COMBINED
  FACTORS, **no ESCALATING, no 112** (§G: escalation with pollution 60).
  Episode 1 `urgent`/`notify_family`; **no `update_episode`**.
- Step 13 (97): alert closed, episode 1 `improved`.
- API calls: doctor (8), family (12). No CALLER or DISPATCHER line.

§M checks of S17 (5): all expected **FAIL** — alerts (env unknown at both
steps, R 0.605 at step 8); API calls (no 112 at 12); "step 12 ESCALATING
(60)"; "update_episode only for episode 1"; `[§M proxy]` 1 × 112 (none).

### A3 — S10 without state transfer (`a3_s10_no_transfer`)

Controlled; 97 × 5, 88, → noncontrolled, 88, 88, 88, 97, → controlled, 88,
97. No smart-city readings (outdoor ambient unknown, as in §F/§G).

- Step 6: controlled tier-1 alert, R = 0.5935 → call_doctor, episode 0,
  follow-up started by the controlled agent (unchanged).
- First transition: `[CTRL-ENV] [ABLATION A3] Hand-over 1 to
  non_controlled_env_agent: EMPTY state sent; local state discarded: open
  alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] …`; the
  non-controlled agent "Took over monitoring: open alerts=[] follow-ups=[] …
  history transferred for 0 biomarkers"; manager "Hand-over 1 … confirmed".
- Steps 7–9: the non-controlled agent has no open alert and an empty history:
  "Low SpO2 - reading #1 of 3", #2, confirmed; **ALERT at step 9**, tier 1,
  `env=unknown`, trend `insufficient_history` (3 readings),
  **R = (0.45 + 0.25) × 0.75 + 0.30 × 0.475 = 0.6675 (urgent)**. Coordinator:
  urgent; CBR cold start (episode 0 has no outcome: its follow-up was
  discarded); doctor in cooldown → notify_family; COMBINED FACTORS, no
  escalation (no pollution data). Episode 1 `urgent`/`notify_family`,
  `noncontrolled/unknown`.
- Step 10 (97): the non-controlled agent closes the alert; episode 1
  `improved`.
- Second transition: `[NON-CTRL-ENV] [ABLATION A3] Hand-over 2 …: EMPTY …
  open alerts=[] follow-ups=[]`; "Took over … for 0 biomarkers"; "Hand-over
  2 … confirmed".
- Step 11 (88): the controlled agent's history was emptied at hand-over 1, so
  the trend is `insufficient_history`: ALERT tier 1, **R = 0.531 (warning)**
  with ambient good (0.7 × 0.75 + 0.30 × 0.02), or 0.5604 (warning) if the
  biomarker is processed before the home readings of the step (same order
  dependence as §L; warning in both cases). Coordinator: urgent (threshold);
  CBR "only 1 matching cases" (episode 1, improved); doctor in cooldown →
  notify_family; episode 2.
- Step 12 (97): alert closed; episode 2 `improved`.
- **Episode 0 never gets an outcome** (stays `no_data`). Three coordinator
  alerts (6, 9, 11), API calls doctor (6), family (9), family (11).
- Relation to earlier behaviour: §F ("Before this review") recorded S10
  before the hand-over carried the open alert: the non-controlled agent
  confirmed and alerted again at step 9 (the same duplicate predicted here)
  and the controlled agent did NOT alert at step 11 because its stale
  `alert_open` survived. A3 differs in the second point: the outgoing monitor
  discards its state, so the controlled agent does alert at step 11. (The
  task statement placed that record in §M; it is in §F, with §I describing
  the current hand-over.)

§M checks of S10 (7): expected PASS — step 6 alert → call_doctor; manager
confirms hand-overs 1 and 2, no hand-over error; `[§M proxy]` 0 × 112.
Expected **FAIL** — "hand-over 1 carries alert_open… followup…" (no production
hand-over line); "steps 7–9: no confirmation line and no alert"; "episode 0
stable at step 9 … episode 1 improved at 12"; "step 11: … R = 0.5935 …;
2 coordinator alerts".

### A3 — S15 without state transfer (`a3_s15_no_transfer`)

Non-controlled from before step 1 (hand-over 1 controlled → non-controlled,
empty in production too), pollution 30; 97 × 5, glucose 220 × 3, 150, →
controlled, → noncontrolled, 220, 150, cancel, 220 × 3, 100.

- Hand-over 1 (start): `[CTRL-ENV] [ABLATION A3] Hand-over 1 …: EMPTY …
  open alerts=[] follow-ups=[] intensive monitoring=[]` (nothing to lose).
- Steps 6–8: #1, #2, confirmed; ALERT glucose 220 at step 8, R = 0.467
  (warning) (unchanged); coordinator: warning → family; intensive monitoring
  requested to `non_controlled_env_agent`: "INTENSIVE MONITORING of glucose
  ACTIVE". Step 9 (150): closed; episode 0 `improved`.
- Hand-over 2 (→ controlled): `[NON-CTRL-ENV] [ABLATION A3] Hand-over 2 …
  EMPTY … intensive monitoring=[glucose]`: the intensive monitoring is lost.
  Hand-over 3 (→ noncontrolled): `[CTRL-ENV] [ABLATION A3] Hand-over 3 …
  intensive monitoring=[]`.
- Step 10 (220): **"High glucose - reading #1 of 3 required. Awaiting
  confirmation."** — no intensive escalation, **no alert** (§G: alert at 10,
  urgent, doctor). Step 11 (150): normal; counter reset; no outcome (no
  episode open).
- Cancellation: the coordinator prints "Operator cancels intensive monitoring
  of glucose"; **no agent prints "CANCELLED"** (neither holds it; the
  production plan for that case is silent).
- Steps 12–14: #1, #2, confirmed; ALERT at step 14, R = 0.467 (warning): the
  history [220, 220, 220, 150, 220] (steps 14–10, collected after the
  hand-over emptied it) is the same as in production, so the score is too.
  Coordinator: warning; CBR "only 1 matching cases" (episode 0); family
  already notified (< 1 min) → monitor; episode 1 `warning`/`monitor`.
- Step 15 (100): closed; episode 1 `improved`.
- Two coordinator alerts (8, 14); API calls: family (8) only (§G: family 8,
  doctor 10). The glucose excursion of steps 10–11 is not reported.

§M checks of S15 (7): expected PASS — `[§M proxy]` 0 × 112. Expected **FAIL**
— alerts at 8, 10, 14 (8 and 14 only); confirmations "step 10 by intensive"
(normal #1 at 10, then 12–14); intensive ACTIVE then CANCELLED (no
CANCELLED); hand-overs carry `[glucose]` (no production hand-over line, take-overs
carry `[]`); coordinator "8 family, 10 doctor, 14 monitor" (8 family, 14
monitor); outcomes 0, 1, 2 at 9, 11, 15 (0 at 9, 1 at 15).

### All ablation runs

- Exit 0, no exceptions, no inapplicable plans; trace header `dirty=0`
  (no change in `src/`) and the commit that adds this section.
- **Repeatability:** within each run the decisions are identical in the three
  repetitions, except the order-dependent value of A3 S10 step 11 (0.531 or
  0.5604, warning in both).
- No run changes any production file; `scenarios/extract.py` and the §L/§M
  results are not affected (the ablation traces are not assigned to any
  phase there).

## O. Ablation A4 (2026-12-03)

*Written 2026-12-03, before any A4 run, from reading the code and with the
results of §N (A1–A3) already seen.* Section N is unchanged. Code: the
release code (`src/` unchanged since v1.0.0) plus the wrapper
`scenarios/ablation/a4_history_only_handover.asl`, committed together with
this section. Same method as §N (wrapper added with `.add_plan(…, self,
begin)` by an initial goal; driver beliefs of the base scenario unchanged).
Two runs, three times each (label `abl_run1`–`abl_run3`), each in a new JVM:

| Run | Ablation | Base scenario | Wrapped agents |
|---|---|---|---|
| `a4_s10_shared_repo` | A4 per environment, shared repository | S10 `s10_handoff` | both monitors |
| `a4_s15_shared_repo` | A4 per environment, shared repository | S15 `s15_intensive` | both monitors |

Run with `SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh ablation/<run>
abl_run<k>`; checked by `scenarios/extract_ablation.py`.

**Definition of A4 (per environment with a shared repository).** Counterpart
of `per_env_shared_repo` (`tools/ABLATION_DESIGN.md`, section H). The
person's repository H (`store`) is shared by both monitors in production
too; A4 removes only the hand-over of the **decision state**. The outgoing
monitor runs the production `+!hand_over` (same guards, environment switch,
counter reset; it hands over its recent readings `history/2` and clears them
locally, as in production) but sends `state([], [], Hists, [], [])` and
**keeps** its open alerts, alert references and directions, follow-ups and
intensive monitoring. That state is frozen while the monitor is inactive
(only the active monitor processes readings) and is resumed when the person
comes back. Instead of the production `Hand-over to <peer>: …` line it
prints `[<tag>] [ABLATION A4] Hand-over <seq> to <peer>: history only sent
(3 biomarkers); decision state kept here: open alerts=… follow-ups=…
intensive monitoring=…`. The incoming monitor is production code: it merges
the history, keeps its own (possibly stale) decision state, prints `Took over
monitoring: open alerts=<its own> follow-ups=<its own> intensive
monitoring=[] history transferred for 3 biomarkers` (the open alerts and
follow-ups printed are those it holds after the merge; the intensive list is
the transferred one) and confirms to the manager.

**Proof that the ablated plan ran** (checked in every run):

| Run | Install lines | Lines proving the ablated plan executed |
|---|---|---|
| A4 S10 | `[ABLATION A4] wrapper installed` × 2 (CTRL-ENV, NON-CTRL-ENV) | `[ABLATION A4] Hand-over <seq> … history only sent (3 biomarkers)` at **every** hand-over: 1 from CTRL-ENV (kept: `[alert_open(spo2,1)]`, `[followup(spo2,0,0)]`, `[]`), 2 from NON-CTRL-ENV (kept: `[]`, `[]`, `[]`); take-over 1 (NON-CTRL-ENV) `open alerts=[] follow-ups=[] intensive monitoring=[] history transferred for 3 biomarkers`; take-over 2 (CTRL-ENV) `open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] intensive monitoring=[] history transferred for 3 biomarkers` (its own stale state); no production `Hand-over to` line; no A3 line |
| A4 S15 | as S10 | `[ABLATION A4] Hand-over …` × 3: 1 CTRL-ENV (kept `[]`, `[]`, `[]`), 2 NON-CTRL-ENV (kept `[]`, `[]`, `[glucose]`), 3 CTRL-ENV (kept `[]`, `[]`, `[]`); 3 take-overs, all `open alerts=[] follow-ups=[] intensive monitoring=[] history transferred for 3 biomarkers`; no production `Hand-over to` line |

As in §N, an install line after the first use, or a production `Hand-over
to` line, makes the run invalid.

### A4 — S10 with a shared repository (`a4_s10_shared_repo`)

Controlled; 97 × 5, 88, → noncontrolled, 88, 88, 88, 97, → controlled, 88,
97. No smart-city readings (outdoor ambient unknown).

- Step 6: unchanged (controlled tier-1 alert, R = 0.5935 → call_doctor,
  episode 0, follow-up started by the controlled agent).
- Hand-over 1: `[CTRL-ENV] [ABLATION A4] Hand-over 1 to
  non_controlled_env_agent: history only sent (3 biomarkers); decision state
  kept here: open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)]
  intensive monitoring=[]`; the non-controlled agent "Took over monitoring:
  open alerts=[] follow-ups=[] intensive monitoring=[] history transferred
  for 3 biomarkers".
- Steps 7–9: as A3 for the decisions (no open alert in the non-controlled
  agent): #1 (7), #2 (8), confirmed; **ALERT at step 9**, tier 1,
  `env=unknown`, but now with the transferred history: SpO2 history 88, 88,
  88, 88, 97 (newest first, 5 readings), trend **available**, stable abnormal
  0.50: **R = 0.45 × 0.75 + 0.25 × 0.50 + 0.30 × 0.475 = 0.605 (urgent)**
  (A3: 0.6675 with insufficient history). Coordinator: urgent; CBR cold start
  (episode 0 has no outcome: its follow-up is frozen in the controlled
  agent); doctor in cooldown → notify_family; COMBINED FACTORS, no escalation
  (no pollution data). Episode 1 `urgent`/`notify_family`,
  `noncontrolled/unknown`; follow-up started by the non-controlled agent.
- Step 10 (97): the non-controlled agent closes its alert; episode 1
  `improved` (after 0 follow-up readings).
- Hand-over 2: `[NON-CTRL-ENV] [ABLATION A4] Hand-over 2 to
  controlled_env_agent: history only sent (3 biomarkers); decision state
  kept here: open alerts=[] follow-ups=[] intensive monitoring=[]`; the
  controlled agent "Took over monitoring: **open
  alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)]** intensive
  monitoring=[] history transferred for 3 biomarkers": it resumes the alert
  and follow-up of step 6, stale (the condition was handled outdoors by
  episode 1 and closed at step 10).
- Step 11 (88): the stale `alert_open(spo2,1)` (direction low) covers the
  reading: **no alert** (production: alert → family, episode 1). The
  follow-up of episode 0 counts the reading (n = 1); no line.
- Step 12 (97): the controlled agent closes the stale alert: "Alert for spo2
  closed: value 97 back in normal range."; **episode 0 `improved`** "after 1
  follow-up readings" (production: episode 0 `stable` at step 9, outdoors).
- Two coordinator alerts (6 controlled, 9 non-controlled), API calls doctor
  (6), family (9). Outcomes: episode 1 improved (10, non-controlled),
  episode 0 improved (12, controlled). The SpO2 88 of step 11 never reaches
  the coordinator, and episode 0's outcome is observed six steps after its
  alert, after a period in another environment where a different alert
  handled the same condition.
- Comparison: same number of coordinator alerts as production (2) but at
  steps 6 and 9 instead of 6 and 11; the duplicate of A3 at step 9 is still
  there (the shared history does not prevent it: the confirmation counters
  and `alert_open` decide, not the history); unlike A3, episode 0 does get an
  outcome, a stale one. Same pattern as the earlier S10 recorded in §F
  ("Before this review": duplicate at step 9, no alert at step 11 because of
  the stale `alert_open`).

§M checks of S10 (7): expected PASS — step 6 alert → call_doctor; manager
confirms hand-overs 1 and 2, no hand-over error; `[§M proxy]` 0 × 112.
Expected **FAIL** — "hand-over 1 carries alert_open… followup…" (no
production hand-over line); "steps 7–9: no confirmation line and no alert";
"episode 0 stable at step 9 …"; "step 11: controlled alerts again …".

### A4 — S15 with a shared repository (`a4_s15_shared_repo`)

Non-controlled from before step 1, pollution 30; 97 × 5, glucose 220 × 3,
150, → controlled, → noncontrolled, 220, 150, cancel, 220 × 3, 100.

- Hand-over 1 (start): A4 line from CTRL-ENV, nothing kept.
- Steps 6–8: #1, #2, confirmed; ALERT glucose 220 at step 8, R = 0.467
  (warning); coordinator: warning → family; intensive monitoring requested
  to `non_controlled_env_agent`: "INTENSIVE MONITORING of glucose ACTIVE".
  Step 9 (150): closed; episode 0 `improved`.
- Hand-over 2 (→ controlled): A4 line from NON-CTRL-ENV, **kept
  `intensive monitoring=[glucose]`**; the controlled agent takes over with
  `intensive monitoring=[]`. Hand-over 3 (→ noncontrolled), immediately
  after, no reading in between: A4 line from CTRL-ENV, nothing kept; the
  non-controlled agent takes over with `intensive monitoring=[]` but **still
  holds its own `intensive_monitoring(glucose)`** from before hand-over 2.
- Therefore every decision is as in production (§G/§H/§L): step 10 (220)
  "High glucose - reading #1 of 3 normally required; intensive monitoring of
  glucose active: escalating now.", ALERT urgent, R = 0.645 or 0.617 (the
  order dependence recorded in §L; the history went to the controlled agent
  and came back, as in production) → doctor (CBR "only 0 matching cases");
  step 11 closed, episode 1 improved; the operator's cancellation reaches the
  non-controlled agent, which prints "INTENSIVE MONITORING of glucose
  CANCELLED (by emergency)"; steps 12–14 #1, #2, confirmed, ALERT at 14
  R = 0.467 (warning) → monitor (family cooldown), CBR "only 1 matching";
  step 15 closed, episode 2 improved.
- Three coordinator alerts (8, 10, 14), API calls family (8), doctor (10).
  The decisions (alerts, stored episodes, outcomes, CBR messages, API calls)
  are expected to equal those of the production traces
  `s15_intensive_m_run1`–`m_run3`, with the step-10 risk score allowed to be
  0.617 or 0.645.
- Why A4 is harmless here and harmful in S10: in S15 the person returns to
  the same monitor without any reading in between, so the state it kept is
  still current; in S10 the condition evolved while the monitor was inactive
  (alert closed outdoors), so the state it resumes is stale.

§M checks of S15 (7): expected PASS — alerts at 8, 10, 14; confirmations with
step 10 by intensive; intensive ACTIVE then CANCELLED; coordinator "8 family,
10 doctor, 14 monitor"; outcomes 0, 1, 2 at 9, 11, 15; `[§M proxy]` 0 × 112.
Expected **FAIL** — "hand-overs to controlled and back carry [glucose]; both
take-overs report it" (no production hand-over line; the take-overs carry
`[]`).

*Note added 2026-12-03, after the `abl_run1`–`abl_run3` runs (the text above
is unchanged).* The expectation that the decisions equal those of the
production traces "with the step-10 risk score allowed to be 0.617 or 0.645"
was incomplete: the order dependence recorded in §G/§H/§L also changes the
**ambient status** of that alert and the context of the episode it stores.
If the outdoor readings of step 10 are processed before the glucose reading,
the alert has `env=good`, R = 0.617 and episode 1 is stored as
`noncontrolled/good`; if after, `env=unknown`, R = 0.645 and
`noncontrolled/unknown`. The three production traces (`s15_intensive_m_run1`–
`m_run3`) have unknown/0.645; the three A4 traces have good/0.617 (the order
§G had predicted). Everything else is identical: step, value, urgent level,
trend, severity, `call_doctor`, CBR "only 0 matching cases", outcomes and API
calls. Why the order differs consistently between the two sets of runs was
not established (the A4 take-over transfers no intensive monitoring, so the
incoming agent's atomic take-over does less work, which may shift when it
handles the step-10 percepts; this is a guess, not checked).
`extract_ablation.py` keeps the original check (it fails in the three runs)
and adds the corrected one, which also masks the ambient status of that alert
and of its stored episode and requires the pair to be good/0.617 or
unknown/0.645.

### All A4 runs

- Exit 0, no exceptions, no inapplicable plans; trace header `dirty=0` and
  the commit that adds this section.
- **Repeatability:** within each run the decisions are identical in the
  three repetitions, except the order-dependent step-10 risk score of S15
  (0.617 or 0.645, urgent in both). A4 S10 has no order-dependent value:
  the step-9 alert is outdoors (no home readings in the score) and step 11
  raises no alert.
