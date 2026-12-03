# Ablation design (written before running)

Status: design only. No ablation code existed and nothing was run when this
file was written (2026-12-02, branch `revision-ablation` from tag `v1.0.0`).
Rule for later edits: expectations in section F are not edited after results
are seen; a wrong expectation is kept and gets a dated note below it.

Purpose. The article presents an architecture with a feasibility
demonstration, not a detection improvement. These ablations measure what each
architectural element (confirmation, alert life cycle, hand-over, trend term)
changes in the alert stream and in the follow-up outcomes that feed the CBR,
and compare the monitoring agents with agent-free baselines that use the same
single-reading thresholds.

Sources read for this design (all at `v1.0.0`):

- `tools/temporal_experiment.py` (imported below as `te`): design constants,
  `ASSUMPTIONS`, `simulate_patient`, `calculate_risk`, `Monitoring`,
  `run_variants`, `score_patient`, `seed_metrics`, `aggregate`.
- `tools/temporal_posthoc.py` (imported as `tp`): `AR1`, `ar_values`,
  `run_seed` (stream layout), POST HOC 2 chance-detection control.
- `src/agt/inc/common_monitoring.asl`: `escalate` (803-867),
  `close_alert_if_normal` (983-992), follow-up (994-1066), hand-over
  (1068-1176), activation (623-638).
- `src/agt/controlled_env_agent.asl` 119-129 and
  `src/agt/non_controlled_env_agent.asl` 131-143 (order of the steps in
  `process_reading`), 278-361 (`check_alert`, `maybe_escalate`).
- `src/agt/emergency_coordinator.asl` 87-118, 290-312, 537-551 (episode id
  returned in `completed(Action, EpId)`; `episode_outcome` stored for the CBR).

Nothing in `src/` is changed. All code lives in `tools/`.

---

## 0. Files and commands (to be written in later tasks)

- `tools/ablation_experiment.py`: imports `te` and `tp` unchanged; standard
  library only, Python 3.10+; `--test` runs unit tests only; the default run
  runs the unit tests, then the reproduction checks of section E, and stops
  with a non-zero exit if any check fails, before any ablation result is
  written.
- Outputs: `tools/ablation_results.json` (aggregates and per-seed values) and
  `tools/ablation_results.md` (tables). Existing result files
  (`tools/temporal_results.*`, `tools/temporal_posthoc_results.*`) are read,
  never written.

## A. Variants

All variants run on exactly the same patients as `te`: seeds 0..29, 200
patients per seed, 300 steps, patient `i` of seed `s` = the `i`-th call of
`te.simulate_patient(random.Random(s))`. Per step the readings are processed in
the order of `te.run_variants`: SpO2 first, then HR. Thresholds, weights,
windows and seeds are those of `te`; nothing is re-tuned.

Definitions used by every variant:

- **Alert event**: one alert raised for one biomarker. Agent variants: one
  call that ends in `escalate` (a non-`None` return of `Monitoring.process`).
  Baselines with an alarm state: a rising edge of the alarm state of one
  (biomarker, direction) pair. Rules without state (`single`, `baseline`):
  every reading that satisfies the rule is one alert event.
- **Per-step alert flag** passed to `te.score_patient`: `True` at step `t` iff
  at least one alert event occurred at `t`. For `confirm`/`full` this is
  exactly `te.run_variants`' `out["confirm"]`; for `single` and `baseline` it
  is exactly `out["single"]` / `out["baseline"]`.

### Agent variants (alert life cycle present)

| Variant | Definition |
|---|---|
| `full` | `te.Monitoring` unchanged, driven as in `te.run_variants` (`set_environment(ctx)` at the start of each step, hand-over complete before the next reading). The follow-up tracker of section B observes it and does not change any decision. |
| `no_confirmation` | Subclass of `te.Monitoring` whose `_check_noncontrolled` returns `self._check_controlled(typ, v)` (direct alerts, home rules, in both environments). Everything else unchanged: life cycle (`covers`, close on normal), shared state across the hand-over, counters (now unused for decisions), risk computed with the active environment's weights. |
| `no_handover_reset` | `te.Monitoring` rules, but at every change of environment (not at step 0) the active monitor is replaced by a fresh `te.Monitoring()` with `set_environment(new_ctx)`: empty history, no open alerts, no follow-ups, counters 0. Pending follow-ups of the outgoing monitor are counted as *lost (change of environment)*. |
| `no_handover_isolated` | Two `te.Monitoring` instances, one fixed to `controlled`, one to `noncontrolled`. Only the instance of the current context processes readings. Each keeps its own history, open alerts and follow-ups while inactive and resumes them when the person returns. Confirmation counters are reset when an instance becomes active again, because in the production agents that reset belongs to activation (`+patient_environment`, common_monitoring.asl 626-631), not to the hand-over. |
| `no_trend` | `full` with the risk computed with `use_trend=False` (trend weight moved to deviation). The risk never gates an alert in the agents, so the alert stream must equal `full`'s; the variant exists to verify that and to compare final severities. |

`no_handover_isolated` approximates "one agent per environment component"
(ABDT-like) using our own rules. It is **not** an implementation of ABDT or
of any published architecture: it removes only the state transfer from our
agents.

### Variants without the alert life cycle

| Variant | Definition |
|---|---|
| `no_confirmation_no_lifecycle` | Identical to `te`'s `single` rule (`te.single_reading_alert`: SpO2 < 90, HR > 130, HR < 40) on every reading. Reported under both names; `single` is used in the reproduction check. |
| `baseline` | `te.baseline_alert` (HR > 100 or SpO2 < 94, NEWS2-like). Kept only as the reference of section E; no alert-event metrics beyond those of C1-C4. |
| `kofn_3_3`, `kofn_2_3` | For each pair (spo2, low), (hr, high), (hr, low): beyond = `v < 90`, `v > 130`, `v < 40` respectively (strict, as `te.single_reading_alert`). Alarm state of the pair at step `t` is on iff at least `k` of the last `n` readings of that biomarker (including `t`; fewer than `n` readings available at the start: count over the available ones) are beyond in that direction. |
| `ewma_0.3`, `ewma_0.5` | Per biomarker, `e_0 = x_0`, `e_t = λ·x_t + (1-λ)·e_{t-1}` on the observed readings. Alarm state of (spo2, low) on iff `e < 90`; (hr, high) iff `e > 130`; (hr, low) iff `e < 40`. |

Baselines are applied identically in both environments: one state per
patient, carried across context changes (no reset, no environment-specific
rule). Alert event = rising edge (off at `t-1`, on at `t`; at `t = 0` "off"
is assumed before the first reading).

## B. Follow-up model (agent variants only)

Transcribed from `common_monitoring.asl` 803-867 and 983-1066 and the order
of `process_reading` (update_history → [outdoors: reset counters] →
close_alert_if_normal → check_alert → followup_step).

Assumption B0 (coordinator answers immediately, as in `te`): every alert is
completed with a stored episode (`EpId ≠ none`) before the next reading. The
reply is asynchronous, so it arrives **after** `followup_step` of the
alerting reading: the alerting reading never counts as a follow-up reading
and `outcome_waiting` never occurs. With B0, `start_followup` always finds
the agent active and the alert current (no transfer, no "not started").

State per monitor and biomarker: at most one follow-up `fup[typ] =
(alert_id, n)`; each alert event gets a unique id.

Per reading `(typ, v)` processed by the active monitor:

1. `closing = typ in open and in_normal_range(typ, v)` (evaluated before
   `process`). If `closing` and `fup[typ]` exists: outcome **improved** for
   that alert; delete `fup[typ]`.
2. `prev = open.get(typ)` after the closure of step 1; call
   `Monitoring.process(typ, v)` (it repeats the closure, harmless).
3. If an alert event `ev` was raised and `prev = (old_tier, old_dir)` exists
   (always the case when `fup[typ]` exists):
   - same direction and `ev.tier > old_tier`: outcome **worsened** for the
     `fup[typ]` alert, if any; delete it;
   - opposite direction: the `fup[typ]` alert, if any, is **superseded** (no
     outcome); delete it.
   Then `fup[typ] = (ev.id, 0)` (B0). Go to the next reading (no
   `followup_step` for this follow-up).
4. Otherwise (no alert raised), `followup_step`: if `fup[typ]` exists:
   - if `te.direction_for(typ, v)` is not `None` and differs from the open
     alert's direction: no change (clause 1, 1051-1054; only HR outdoors can
     reach it, an opposite reading at home alerts directly);
   - else `n += 1`; if `n >= 3` (`followup_window(3)`, clause `N + 1 >= W`):
     outcome **stable**; delete `fup[typ]`.

Hand-over and end of series:

- `full`, `no_confirmation`, `no_trend`: the follow-up moves with the
  patient (`hand_over` transfers `followup(T, E, N)` with its count).
- `no_handover_reset`: every follow-up pending at a change of environment is
  **lost (change of environment)**.
- `no_handover_isolated`: a follow-up stays with its monitor; it is frozen
  while the monitor is inactive and continues counting when the person
  returns. An outcome reported for an alert after its monitor was inactive at
  least once since the alert is additionally flagged **after suspension**.
- At the end of the series (after step 299), each pending follow-up is
  **truncated** if its monitor is the active one, **suspended at end** if not
  (only possible in `no_handover_isolated`). Truncation is not a loss.

Every alert event ends in exactly one category: improved, worsened, stable,
superseded, lost (change of environment), truncated, suspended at end. The
implementation asserts that the categories sum to the number of alert events
per patient; a follow-up overwritten without one of these categories is a bug
(counter `unaccounted`, must be 0).

An outcome (improved, worsened or stable) is an `episode_outcome` reaching
the coordinator, i.e. an episode usable by the CBR. Outcomes are attributed to
the alert, not to the reading where they are observed.

Variants without the life cycle (`single`, `baseline`, `kofn_*`, `ewma_*`)
have no follow-up: the outcomes are defined by the life cycle (improved =
closure of an open alert, worsened = higher tier over an open alert), so
their follow-up metrics are reported as "n/a", not as 0.

## C. Metrics

For each scenario (section D), variant and group `all`, `controlled`,
`noncontrolled`; per seed, then mean ± SD across the 30 seeds (`te._agg`).

C1-C3. Detection rate, mean (and median) delay, false-alarm events per 1000
steps: `te.score_patient` and `te.seed_metrics` unchanged, on the per-step
alert flags of section A (window `[onset, onset+49]`, refractory 20, episode
attributed to the context at onset, false alarms to the context of the alert
step, denominator = steps outside windows in that context).

C4. Alert events per deterioration episode: alert events (section A, per
biomarker, no refractory) with step inside the detection window of the
patient, divided by the number of episodes; both attributed to the context
at onset.

C5. Alert events outside windows per 1000 steps: alert events (no refractory)
at steps outside any detection window, per 1000 steps outside windows;
attributed to the context of the alert step.

C6. Follow-ups (agent variants): percentage of the variant's alert events in
each category of section B (improved, worsened, stable, their sum "with
outcome", superseded, lost (change of environment), truncated, suspended at
end), grouped by the context of the alert step; plus the share of outcomes
flagged "after suspension" and the mean number of steps from alert to
outcome. Percentages per seed, then mean ± SD; pooled counts also stored in
the JSON.

C7 (secondary). Chance-detection rate: POST HOC 2 protocol of `tp`
unchanged (fictitious onset from `random.Random(2_000_000 + seed)`, one draw
per patient in patient order, used only for patients without deterioration).

C8 (`no_trend` only). Number of alert events whose final severity
(`te.final_severity`) differs from `full`'s (expected 0).

Paired comparison: for C1-C6, the per-seed difference variant − `full` (same
seed, same patients), reported as mean and 95 % interval mean ± 2.045·SD/√30
(t, 29 df). Descriptive only; no hypothesis test, no correction for multiple
comparisons.

## D. Noise scenarios

- `iid`: values from `te.simulate_patient(random.Random(seed))`, as the main
  experiment.
- `ar_rho_0.80`, `ar_rho_0.95`: exactly as `tp.run_seed(seed, rho)`: structure
  from `te.simulate_patient(Random(seed))`, values from
  `tp.ar_values(p, vrng, rho)` with one `vrng = Random(1_000_000 + seed)`
  consumed by all patients of the seed in order. Same patients, onsets and
  context sequences in all scenarios.

## E. Reproduction checks (must pass before any ablation result is used)

Values verified on 2026-12-02 in the files cited.

From `tools/temporal_results.md` (section "Context: all" and the per-context
tables), scenario `iid`:

| Variant | Detection | Delay mean | FA/1000 all | FA/1000 controlled | FA/1000 noncontrolled |
|---|---|---|---|---|---|
| `full` (= `confirm`) | 0.993 | 18.34 | 1.41 | 1.52 | 1.30 |
| `single` | 1.000 | 10.48 | 19.40 | 0.78 | 39.55 |
| `baseline` | 1.000 | 2.76 | 7.09 | 8.17 | 5.93 |

From `tools/temporal_posthoc_results.md` (POST HOC 3, "Context: all"),
`full` (= `confirm`):

| Scenario | Detection | Delay mean | FA/1000 |
|---|---|---|---|
| `ar_rho_0.80` | 0.979 | 17.82 | 5.14 |
| `ar_rho_0.95` | 0.914 | 18.34 | 4.12 |

Checks:

- E1 (exact): in `iid`, the aggregate (`te.aggregate`) of `baseline`, `single`
  and `full` equals `["aggregate"]` of `tools/temporal_results.json` for
  `baseline`, `single`, `confirm` (JSON comparison with sorted keys, as `tp`'s
  consistency check).
- E2 (exact): in `ar_rho_0.80` and `ar_rho_0.95`, the aggregate of `full`
  equals `["scenarios"][name]["main"]["confirm"]` of
  `tools/temporal_posthoc_results.json`; the same for `single` and `baseline`.
- E3 (exact): for every patient of every scenario, the per-step flags of
  `full` equal `te.run_variants(p)[0]["confirm"]`, and those of `no_trend`
  equal `full`'s.
- E4: the rounded values in the two tables above are printed next to the
  recomputed ones.
- E5: the follow-up accounting has `unaccounted = 0` everywhere.

If E1-E3 or E5 fail, no ablation table is written.

## F. Hypotheses (written before running)

Numeric criteria refer to the `iid` scenario, group `all` unless stated.
"Within ±x" compares means across seeds. Where the expectation differs from
the example given in the task, the reason is stated.

| ID | Variant | Expected change | Expected NOT to change |
|---|---|---|---|
| H1 | `no_trend` | None at all. | Alert stream identical to `full` for every patient (E3); C1-C6 identical; C8 = 0 (risk cannot raise an HR/SpO2 alert to critical: bound 0.74375 < 0.80, `te` unit test). |
| H2a | `no_confirmation` | FA/1000 noncontrolled ≥ 10 × `full` (≥ 13.0); FA/1000 all ≥ 5 × `full` (≥ 7.0). | — |
| H2b | `no_confirmation` | Delay mean shorter than `full` by ≥ 4 steps (all); noncontrolled delay within ±2 steps of `single` (8.43). Detection ≥ `full`. | — |
| H2c | `no_confirmation` | — | FA/1000 controlled not higher than `full` + 0.3 (home rules unchanged; the shared refractory may even lower it, as for `single`, 0.78). |
| H3 | `no_confirmation` vs `single` (effect of the life cycle) | C4 (alerts per episode) at least 40 % lower than `single`. C5 lower than `single`, but by less than C4 in relative terms (isolated noise readings close the alert at the next reading). | Detection within ±0.005 and delay within ±1 step of `single`; FA/1000 (refractory) within ±25 % of `single`. |
| H4a | `no_handover_reset`, `no_handover_isolated` | C4 higher than `full` (paired 95 % interval above 0): the incoming monitor re-alerts on a condition already alerted. C5 ≥ `full`. | Detection within ±0.01, delay within ±1.0 step, FA/1000 within ±0.3 of `full`. Superseded share within ±1 percentage point of `full`. |
| H4b | `no_handover_reset` | Lost (change of environment) between 4 % and 15 % of alert events; with-outcome share lower than `full` by about the same amount. | Truncated share within ±0.5 pp of `full`. |
| H4c | `no_handover_isolated` | Lost = 0 by construction; outcomes after suspension > 0 and between 2 % and 15 % of outcomes; suspended at end ≤ 1 % of alerts; mean steps from alert to outcome longer than `full`. | — |
| H5a | `kofn_3_3` | Noncontrolled FA/1000 within ±0.5 of `full` (1.30): outdoors `full` also needs 3 consecutive beyond-threshold readings for tier 1. Controlled FA/1000 lower than `full` (1.52); controlled delay longer than `full`. | — |
| H5b | `kofn_3_3` | Detection lower than `full` by ≥ 0.03 overall, in BOTH contexts at onset, with the misses concentrated in HR episodes. Reason: `HR_TARGET` = 130 equals the HR threshold (> 130), so on the plateau each reading is beyond with probability ≈ 0.5 in both environments; 3 consecutive within ≈ 20 plateau readings fails with probability ≈ 0.21. `full` avoids this because the patient spends part of each window at home, where one reading is enough. This contradicts the task's example ("close to full outdoors") for detection; for FA the example is kept (H5a). | — |
| H6 | `kofn_2_3` | Detection ≥ 0.98; delay shorter than `kofn_3_3`; noncontrolled FA/1000 ≥ 3 × `full` (≈ 3·p² per step with p ≈ 0.09 for SpO2 outdoors). | — |
| H7a | `ewma_0.3` | FA/1000 ≤ `full` (smoothing reduces the outdoor SpO2 SD from ≈ 5.2 to ≈ 2.2); detection ≥ 0.98; delay within ±4 steps of `full`. | — |
| H7b | `ewma_0.5` | FA/1000 higher than `ewma_0.3` and higher than `full`; delay shorter than `ewma_0.3`. | — |
| H8 | AR scenarios (lower confidence) | FA/1000 of `full`, `kofn_*` and `ewma_*` higher than in `iid`; the relative increase from `iid` to `ar_rho_0.95` is larger for `ewma_0.3` than for `full`. `no_confirmation` stays the agent variant with the highest FA. | `no_trend` identical to `full` (H1) in every scenario. Lost share of `no_handover_reset` within ±5 pp of its `iid` value. |

### Notes added after the results (2026-12-02)

The table above is unchanged. Results: `tools/ablation_results.md` (full
run, all reproduction checks PASS).

- **H4a, part "C5 ≥ full" — not supported.** C5 is equal to `full`, not
  higher: `no_handover_reset` Δ = 0.000 [0.000, 0.000] and
  `no_handover_isolated` Δ = −0.001 [−0.002, +0.001] alerts outside windows
  per 1000 steps (iid). Why the expectation was wrong: the duplicate alerts
  caused by the missing hand-over need an abnormal condition that persists
  across a change of environment; outside detection windows (noise only) such
  runs almost never span a change, so the extra alerts fall inside windows
  (C4: +0.27 and +0.22 per episode). The other parts of H4a held.
- **H5a, part "noncontrolled FA/1000 within ±0.5 of `full`" — not supported.**
  `kofn_3_3` gives 0.62 vs 1.30 (difference 0.68). Why the expectation was
  wrong: it assumed that outdoors `full` needs 3 consecutive readings; it
  does only for tier 1. A post hoc count (not part of this design) of
  `full`'s noncontrolled alerts outside windows in iid found 1067 alerts, all
  SpO2: 392 tier 1, 675 tier 2 (SpO2 < 85, confirmed with 2 readings, the
  counter shared with tier 1), of which 636 did not have 3 consecutive
  readings below 90. The other parts of H5a (controlled FA lower, controlled
  delay longer) held.
- **H5b — supported; the biomarker part was checked post hoc.** The design
  has no per-biomarker breakdown. A post hoc count over the iid patients:
  `kofn_3_3` misses 309 of 1551 HR episodes (0.199; predicted ≈ 0.21) and 0
  of 1501 SpO2 episodes.

## G. Prior exposure (these hypotheses are not blind)

Before this design was written, the authors ran an exploratory version of
similar ablations and saw its results: `full` 0.993 detection / 18.3 steps
mean delay / 1.41 FA per 1000 steps, and, without hand-over, 8.4 % of
follow-ups without an outcome. The exact definitions used in that run are not
part of this design and its code is not reused. The writer of this design
also had the published results of `tools/temporal_results.md` and
`tools/temporal_posthoc_results.md` in front of them (including 416.5 confirm
alerts per seed inside detection windows, ≈ 4.1 per episode). Hypotheses
H4b and H2-H3 are therefore informed by those numbers, and none of the
hypotheses should be presented as a blind prediction.

## H. Addendum (2026-12-03): `per_env_shared_repo`

*Written 2026-12-03, before any code for this variant existed and before it
was run. Sections A–G above are unchanged. The same rule applies: this
section is not edited after its results are seen; wrong expectations get
dated notes below it.*

**Why.** A reviewer may say that `no_handover_isolated` is a straw man,
because Table 2 of the article says that ABDT approaches often share a
system-level repository. This variant keeps one monitor per environment and
gives both the same history repository, but hands over no decision state.
Like `no_handover_isolated`, it uses our own rules and is **not** an
implementation of ABDT or of any published architecture.

### H.1 Definition (temporal simulation)

`per_env_shared_repo`: exactly `no_handover_isolated` (section A: two
`Tracked` monitors, one fixed to each context; only the monitor of the
current context processes readings; confirmation counters reset when a
monitor becomes active again; follow-ups stay with their monitor, frozen
while it is inactive, flagged "after suspension" if their outcome comes
after it, and at the end truncated if the monitor is active, suspended at end
if not), with one change:

- **Shared history.** Both monitors use one history object: after creating
  the two monitors, `shared = {"hr": [], "spo2": []}` and `m.hist = shared`
  for both. `te.Monitoring.process` assigns `self.hist[typ] = ...`, i.e. it
  replaces an entry of that dict, so every reading processed by either
  monitor is seen by the other one (the incoming monitor sees the recent
  readings, including those taken in the other environment).
- **Not shared, not handed over (decision state):** open alerts
  (`self.open`), follow-ups (`self.fup`), confirmation counters, and (in the
  agents) intensive monitoring. The incoming monitor resumes its own stale
  decision state from its last activation; the outgoing monitor's open alerts
  and follow-ups stay with it.

Relation to the code: in the JaCaMo prototype the person's repository H
(`HumanHistoryArtifact`, artifact `store`) is already shared by both
monitors. What the production hand-over moves on top of it is (i) the recent
readings each agent keeps for the trend (`history/2`, five per biomarker, the
`hist` of the simulation) and (ii) the decision state. `per_env_shared_repo`
keeps (i) and removes (ii); JaCaMo ablation A4 (`scenarios/EXPECTED.md`,
section O) does the same in the real agents.

### H.2 Metrics

C1–C7 of section C, unchanged, in every scenario of section D, plus:

- **C9 (this variant only).** Paired with `no_handover_isolated` alert by
  alert (valid only if H9a holds, so that the two alert lists are the same):
  number and percentage of alert events whose risk score differs (|Δ| >
  1e-9) and whose final severity (`te.final_severity`) differs; percentage of
  alert events with trend state `insufficient_history` and `indeterminate`
  for `full`, `no_handover_isolated` and `per_env_shared_repo`.
- **C10 (invariant, reported as a check).** At every step, the shared
  history equals the history of the single monitor of `full` (both contain
  the last five readings of the patient, whichever monitor processed them).
  Consequence: the risk of every alert event of this variant equals the risk
  that `full`'s history gives for that reading.

The paired-difference table (vs `full`) of section C includes the variant.

### H.3 Hypotheses (written before running)

Same conventions as section F (iid, group `all`, unless stated).

| ID | Expected | Expected NOT to change |
|---|---|---|
| H9a (exact) | — | Per-step alert flags and alert events identical to `no_handover_isolated` for every patient in every scenario; therefore C1–C7 identical to `no_handover_isolated` (paired difference exactly 0). In particular, vs `full` (iid): alert events per episode +0.22 (as `no_handover_isolated`: 4.31 vs 4.09), with-outcome share −0.09 pp, outcomes after suspension 7.93 % of outcomes, steps alert→outcome 3.39 (`full` 1.78). |
| H9b (exact) | — | Follow-up category of every alert event identical to `no_handover_isolated` (same improved / worsened / stable / superseded / truncated / suspended-at-end, same "after suspension" flags). |
| H9c (exact) | — | Final severity identical to `no_handover_isolated` for every alert event (C9 severity differences = 0): the risk cannot make an HR/SpO2 alert critical (bound 0.74375 < 0.80, H1), so the severity is the threshold severity. |
| H9d | Risk score differs from `no_handover_isolated` in more than 0 and fewer than 15 % of alert events (low confidence: the share was not estimated beforehand). Share with `insufficient_history`: `per_env_shared_repo` = `full` ≤ `no_handover_isolated` (exact, by C10). | — |
| H9e (exact) | C10 holds at every step of every patient. | — |

**Why H9a–H9c.** In the agents' rules (and in `te.Monitoring`) the history
enters only the trend term of the risk score, and the risk score never gates
an alert, a closure or a follow-up step (section F, H1). Alerts per episode,
re-alerts after a return, delayed outcomes and outcomes after suspension are
all produced by the decision state (open alerts, follow-ups, counters), which
this variant does not share. So sharing the history repository cannot remove
the duplicates or the stale outcomes that `no_handover_isolated` shows; it
can only change the risk score (H9d). This is the point the variant is meant
to test: what the DTA's hand-over adds over a shared repository is the
transfer of the decision state. If H9a fails, the implementation is wrong or
the claim that history never gates a decision is wrong; either is reported,
not tuned.

Where H9d's differences are expected: alerts raised at the first one or two
readings after a re-activation (the trend uses the last two or three
readings; in `no_handover_isolated` they still include readings from before
the monitor's suspension), and alerts during the first four readings of the
first activation of the non-controlled monitor (empty history there,
`insufficient_history`; five readings in the shared history).

### H.4 Prior exposure

This addendum was written after the results of sections A–G were seen
(`tools/ablation_results.md`, commit `760d55a`): the values quoted in H9a are
copied from that file, not predicted, and H9a–H9c follow from reading the
code rather than from any new experiment. The only quantitative prediction
made here without seeing data is the bound of H9d. The writer had also seen
the JaCaMo ablation traces of A3 (`scenario_results/ABLATION_REPORT.md`) before
writing section O of `scenarios/EXPECTED.md`.

### H.5 Implementation notes (for the next task)

- `run_agent(p, "per_env_shared_repo")` follows the `no_handover_isolated`
  branch and then sets the shared `hist` on both monitors; nothing else
  changes. The variant is added to `AGENT_VARIANTS` after
  `no_handover_isolated`.
- Unit tests: a hand-made sequence where the incoming monitor re-alerts
  (stale state) while the history is shared (the incoming monitor's `hist`
  contains the readings processed by the other monitor); the risk of that
  re-alert equals `te.calculate_risk` with the full history.
- The reproduction checks of section E must still pass (they do not involve
  this variant).

### Notes added after the results (2026-12-03)

Section H above is unchanged. Results: `tools/ablation_results.md` (full
run, 30 seeds × 3 scenarios; every reproduction check of section E PASS;
the aggregates of all the earlier variants are identical to those of commit
`760d55a`).

- **H9a — supported (exact), in the three scenarios.** 0 of 6000 patients
  with different per-step flags or alert events; all C1–C7 values equal to
  `no_handover_isolated`. iid vs `full`: alerts per episode +0.22 [+0.20,
  +0.24] (4.31 vs 4.09), with-outcome −0.09 pp, outcomes after suspension
  7.93 %, steps alert→outcome 3.39 (`full` 1.78). AR 0.80: +0.41
  alerts/episode; AR 0.95: +0.48.
- **H9b, H9c, H9e — supported (exact).** 0 patients with different follow-up
  categories; 0 alert events with a different final severity; 0 steps where
  the shared history differs from `full`'s (and 0 for the control on `full`).
- **H9d — risk part supported; the `insufficient_history` part was wrongly
  worded.** Alert events whose risk score differs from
  `no_handover_isolated`: 1044 of 15573 (6.70 %, iid), 1416 of 19682 (7.19 %,
  AR 0.80), 1556 of 16440 (9.46 %, AR 0.95): inside the predicted (0, 15 %).
  The prediction "share with `insufficient_history`: `per_env_shared_repo` =
  `full`" does not hold as a share: 0.19 % vs 0.20 % (iid), 0.12 % vs 0.13 %,
  0.09 % vs 0.10 %. Why: the **counts** are equal (30, 24, 15 alert events in
  both; `no_handover_isolated` 57, 311, 405), as C10 implies (insufficient
  history occurs only at the first four readings of the series, where the two
  variants raise the same alerts), but the denominators differ, because
  `per_env_shared_repo` has the extra (duplicate) alert events of
  `no_handover_isolated`. The "≤ `no_handover_isolated`" part holds.

Conclusion for the reviewer's point: giving the two per-environment monitors
one shared history changes only the risk score of 7–9 % of the alerts and
nothing else; the duplicate alerts, the delayed outcomes and the outcomes
after suspension are those of `no_handover_isolated`, because they come from
the decision state, which a shared repository does not carry.
