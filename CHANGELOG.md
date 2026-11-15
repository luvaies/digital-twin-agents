# Changelog

This prototype is a research artefact, not a medical device (see
[doc/MEDICAL_DISCLAIMER.md](doc/MEDICAL_DISCLAIMER.md)). Dates are those of
the development repository; its commit identifiers are recorded in the traces
and mapped to the phases in
[scenario_results/REPORT.md](scenario_results/REPORT.md).

## Unreleased: dialogue with the 112 (2026-11-14 to 2026-11-15)

### Added

- Closed dialogue with the emergency API stub on behalf of the patient
  (phase M). Before every 112 call the coordinator presents itself as the
  patient's automatic representative; the stub gives the call a dispatcher
  id and the scenario script asks questions from a closed set
  (`current_value`, `location`, `previous_episodes`, `consciousness`). The
  coordinator answers with the latest reading or the episode counts and
  their source, answers what it does not hold as unknown, and refuses other
  query types, queries on calls it did not open and queries from another
  dispatcher. Owner decisions D1–D5 (THRESHOLDS.md), pending clinical
  validation. New: `announce_proxy`, `answer_query`,
  `dispatcher_query*` and `get_answers` (stub inspection) in
  `EmergencyAPIArtifact`; `get_episode_summary` in `HumanHistoryArtifact`;
  scenarios S19 and S20; test `dialogue_test`.
- `run_scenario.sh` and `run_tests.sh` use `timeout --foreground`.

### Evaluation

- Phase M (2026-11-14/15): 23 scenarios × 3 runs on a clean commit, 492 of
  492 checks (the 363 of §L included); decisions identical across runs in
  all 23 scenarios; laboratory evaluation unchanged (REPORT §18).

## Unreleased: code review (2026-11-07 to 2026-11-12)

A review checked a list of suspected defects against the code, reproduced
them with the real agents where possible (scenarios S7–S18 and fault-injection
tests), fixed the confirmed ones and applied policy decisions of the project
owner. Phases F–L of the end-to-end demonstration (REPORT §10–§16).

### Fixed (defects of version 1.0, reproduced before the fix)

- **An alert could be blocked by the risk score.** A trend pattern no trend
  rule covers, or an ambient status with no current readings, made the risk
  computation fail and no alert was sent (S7, S9). The alert is now always
  sent: an uncovered trend is `indeterminate` and gives its weight to the
  deviation term, and an alert whose score cannot be computed is sent with
  `RiskScore = unavailable`.
- **Sensor loss had no effect.** The timeout type reached the agents as a
  Java string and was ignored (S8). Losses are now reported to the
  coordinator, without a measurement value.
- **The outdoor agent computed its ambient from the home sensors**, and the
  home sensors kept being received outdoors. Each agent now uses only the
  sensors of its own environment, and sensors are in reception range only in
  the environment where they are installed (`RangedSensorArtifact`).
- **Environment changes duplicated or suppressed alerts** (S10). Open alerts,
  follow-ups, intensive monitoring and recent history are now handed over;
  the active monitor is the one that perceives its environment in
  `patient_environment/2` of `EnvSensorArtifact`, and the incoming monitor
  merges the transferred state. Fault-injection tests (hand-over delayed
  beyond the timeout, rapid return, lost confirmation) failed before and pass
  now.
- **An alert stayed open forever if the coordinator did not answer** (S11).
  Alerts have an id and replies (`accepted`, `completed`, `failed`); they are
  resent up to three times and the coordinator treats a repeated id
  idempotently. After the last attempt the alert is released.
- **Opposite HR readings counted as two confirmations** (S12: 160 then
  30 bpm). Each direction has its own counter.
- **A restarted monitor reused alert ids**, and the coordinator silently took
  its first new alert for a retry (`tests/monitor_restart_test`). Ids now
  start at the agent's start time in ms.
- An outcome for an unknown episode surfaced only as a Jason stack trace; the
  coordinator now logs an error and keeps triaging.
- `./gradlew build` failed: the `jar` and `shadowJar` tasks took the whole
  `build/classes` directory, test output included. They now take the main
  classes only. The Gradle syntax deprecated for Gradle 10 was updated
  (property assignment, no `project` access while tasks run).

### Changed (decisions of the project owner, pending clinical validation)

- An `unknown` ambient is scored with the penalty of `bad` (2026-11-08).
  Before, its weight moved to the deviation term, which made `unknown` weigh
  more than `bad` and could alone push a score past 0.80.
- Home ambient: PM2.5, humidity, CO2 > 1000 ppm, temperature < 18 or > 26 °C.
  Outdoor ambient: pollution > 50 µg/m³, outdoor humidity outside 20–90 %.
  Noise, light and motion are recorded only.
- Combined factors respect the 112 cooldown and are also evaluated when the
  doctor was called recently; no home rule.
- Intensive monitoring (after a warning triage): outdoors, one reading beyond
  a threshold is enough; it moves with the hand-over and lasts until an
  operator cancels it.
- Sensor timeout: three expected send periods, the same in both
  environments; sensor check when readings were awaiting confirmation and on
  a prolonged loss (ten periods).
- Every threshold has its origin documented in [THRESHOLDS.md](THRESHOLDS.md).

### Evaluation

- End-to-end demonstration, phase L (2026-11-12): 21 scenarios × 3 runs on a
  clean commit, 363 of 363 checks; decisions identical across runs in 20 of
  21 scenarios (REPORT §16).
- Temporal experiment: the Python transcription was updated to this code and
  the results regenerated (2026-11-12). The `trend_confirm` variant, which
  required a risk score > 0.50 to alert (a filter no agent applies), was
  replaced by a severity analysis. With the current weights the risk score
  cannot change the severity of an HR or SpO₂ alert (highest score of an
  urgent alert 0.744 < 0.80). The results of version 1.0 are in
  `tools/temporal_results.md` of that version.
- Cross-check of the temporal experiment with the real JaCaMo agents on 200
  of its patients (2026-11-12, `tools/jacamo_crosscheck/`): the 518 alerts of
  the Python transcription and those of the agents are identical, as are the
  severities of the stored episodes and the temporal metrics on these
  patients (REPORT §17).
- The laboratory evaluation (`./gradlew runExperiment`) gives the same 5000
  decisions as in version 1.0.

## 1.0 (2026-11-05)

Code of the end-to-end demonstration phases A–E (REPORT §1–§9): the fixes
needed for the agents to run, one monitoring agent per environment, the alert
life cycle, the post-alert follow-up and the CBR by triage severity.
Laboratory evaluation N = 5000 and temporal experiment of 2026-11-03.
