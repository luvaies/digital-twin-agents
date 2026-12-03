# JaCaMo ablation runs (A1–A3) — report

Expectations: `scenarios/EXPECTED.md`, section N, committed in `c15cd41`
before any run. Wrappers: `scenarios/ablation/`. Checks:
`python3 scenarios/extract_ablation.py` (detail per check in
`scenario_results/ablation_summary.md` and `.json`). Traces (unedited):
`scenario_results/raw/<run>_abl_run{1,2,3}.log`, run on 2026-12-02 with
`SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh ablation/<run> abl_run<k>`,
each in a new JVM.

## Summary

All 15 traces: exit 0, no exceptions, no inapplicable plans, header
`commit=c15cd41 dirty=0`.

| Run | Ablation | Proof that the ablated plan ran | Ablation checks | §M checks matching §N (expected FAIL that fail) | Repeatable (3 runs) |
|---|---|---|---|---|---|
| `a1_s6_no_cbr` | A1 no CBR | yes, 3/3 | 4/4 × 3 | 6/6 × 3 (3 expected FAIL) | yes |
| `a2_s4b_no_ambient` | A2 no ambient context | yes, 3/3 (one §N prediction on the number of lines was wrong, see below) | 6/6 × 3 | 10/10 × 3 (3 expected FAIL) | yes |
| `a2_s17_no_ambient` | A2 no ambient context | yes, 3/3 (same note) | 6/6 × 3 | 5/5 × 3 (5 expected FAIL) | yes |
| `a3_s10_no_transfer` | A3 no state transfer | yes, 3/3 | 6/6 × 3 | 7/7 × 3 (4 expected FAIL) | yes |
| `a3_s15_no_transfer` | A3 no state transfer | yes, 3/3 | 6/6 × 3 | 7/7 × 3 (6 expected FAIL) | yes |

Totals: 105/105 §M checks with the result §N predicted; 84/84 ablation
checks PASS; proof checks: every one PASS except the original §N count of A2
lines (6 traces), which was a wrong expectation (dated note in §N; the
corrected check passes in the 6 traces).

## Proof line per run

Line numbers are those of `abl_run1`; runs 2 and 3 have the same lines at the
same or adjacent numbers (±1).

- **A1 S6.** `[EMERG] [ABLATION A1] wrapper installed` (line 17), then
  `[EMERG] [ABLATION A1] CBR adjustment skipped for alert alert(controlled_env_agent,…) (spo2): severity kept urgent`
  at line 118 (step 6), and one such line at each of the 8 coordinator
  alerts (steps 6, 7, 131, 132, 256, 257, 381, 382 with urgent/critical
  alternating; step 381 at line 3591, step 382 at line 3626). No `[EMERG] CBR`
  line in any run.
- **A2 S4b.** Three install lines (lines 17–19: EMERG, NON-CTRL-ENV,
  CTRL-ENV); `[EMERG] [ABLATION A2] pollution reading ignored` at line 73
  (step 1; 74 in run 2); `[NON-CTRL-ENV] [ABLATION A2] ambient status bad not
  used: env_status kept unknown` from line 86 (step 1) on, 23 lines. No
  `Environment -> status=` and no `Environmental data updated` line.
- **A2 S17.** As S4b; 25 "not used" lines, `good` at steps 1–9 and `bad` at
  steps 10–13 (pollution 60).
- **A3 S10.** Two install lines; at **every** hand-over:
  line 146 `[CTRL-ENV] [ABLATION A3] Hand-over 1 to non_controlled_env_agent: EMPTY state sent; local state discarded: open alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] …`
  and line 210 `[NON-CTRL-ENV] [ABLATION A3] Hand-over 2 to controlled_env_agent: EMPTY state sent; … open alerts=[] follow-ups=[] …`;
  both `Took over monitoring` lines end `history transferred for 0
  biomarkers`; no production `Hand-over to` line; manager confirms 1 and 2.
- **A3 S15.** Three hand-overs, all ablated: line 67 (1, CTRL-ENV, at start,
  empty), line 231 (2, NON-CTRL-ENV, `intensive monitoring=[glucose]`
  discarded), line 244 (3, CTRL-ENV, empty); three take-overs with 0
  biomarkers; manager confirms 1, 2, 3.

## Results per run (identical in the three repetitions)

### A1 — S6 without CBR

| Step | Severity (stored) | Action | §E (with CBR) |
|---|---|---|---|
| 6, 131, 256 | urgent | doctor | same |
| 7 | critical | 112 (`dispatcher_1`) | same |
| 132, 257 | critical | family (112 in cooldown) | same |
| **381** | **urgent** | **doctor** | critical, 112 |
| **382** | critical | **112** (`dispatcher_2`) | critical, family |

Outcomes and alert tiers unchanged. The CBR's only effect in S6 is to bring
the second 112 call forward by one step (≈1 s, from the 83 reading to the
88 reading) and to replace a doctor call by it. §M checks failing as
expected: triage per alert, CBR messages, episode 6.

### A2 — S4b and S17 without ambient context

- S4b: alert at step 8, `env=unknown`, R = 0.605 (urgent) — the same score as
  with ambient `bad`; doctor called; "COMBINED FACTORS" evaluated but **no
  112** (production: doctor + 112 by the combined escalation). Episode 0
  `urgent/call_doctor`, `noncontrolled/unknown`; outcome stable at 11.
- S17: alerts at 8 and 12, `env=unknown`, R = 0.605 both (production 0.563
  with ambient good at step 8); doctor (8), family (12), **no 112 at step 12**
  (production: 112 by the combined escalation with pollution 60). Outcomes
  improved at 9 and 13.
- Without ambient context the agents' risk score never goes down (unknown is
  scored as bad, §H) and the triage keeps the threshold severity; what is lost
  is the 112 escalation of the combined-factors rule, the only decision in
  these scenarios that depends on the ambient data.

### A3 — S10 and S15 without state transfer

- S10: the non-controlled agent, with no open alert and empty history,
  confirms and alerts again at step 9 (R = 0.6675, urgent, trend
  insufficient history) → family; the controlled agent alerts at step 11 with
  R = 0.531 (warning; trend insufficient history, production 0.5935) → family.
  Three coordinator alerts instead of two; **episode 0 never gets an
  outcome** (its follow-up is discarded at hand-over 1). This is the
  duplicate alert that §F recorded for S10 before the hand-over carried the
  open alert; unlike that version, the controlled agent does alert at
  step 11, because the outgoing monitor discards its stale alert.
- S15: the intensive monitoring of glucose is lost at hand-over 2; at step 10
  the reading of 220 is the normal "#1 of 3" and **no alert is raised** (the
  doctor call of step 10 disappears); the operator's cancellation reaches no
  agent holding it (no CANCELLED line). Steps 12–14 alert as in production
  (R = 0.467, family in cooldown → monitor). Two coordinator alerts instead
  of three; outcomes improved at 9 and 15.

## Differences between runs

None in the decisions (alerts with step, value, ambient, risk score, level and
trend; stored episodes; API calls; outcomes; CBR messages): the signatures of
the three runs are identical for every ablation. The value §N declared
order-dependent (A3 S10 step 11: 0.531 or 0.5604) was 0.531 in the three
runs. Only times, alert ids and line numbers (±1) differ.

## Expectations that were wrong

- **§N, proof table, A2 rows** (dated note added under the table in §N, rows
  unchanged): the "ambient status <S> not used" line was predicted once per
  change of value; it appears at every ambient reading whose recomputation
  gives good or bad (23 lines in S4b, 25 in S17). Cause: the order in which
  the wrapper adds its two plans with `.add_plan(…, begin)` puts the printing
  plan before the silent one. Logging only; `env_status` stayed `unknown` in
  every run and every behavioural check of A2 holds. The wrapper was not
  changed after the runs.

No other expectation of §N was wrong.

## Notes

- The ablation traces are not assigned to any phase by `scenarios/extract.py`
  (their names do not start with a base scenario name), so the §L/§M results
  in `summary.md` are unaffected; running `extract.py` again would only list
  them as unassigned.
- `scenarios/run_scenario.sh` was changed in `c15cd41` (before the runs) so
  that scenarios in a subfolder write their trace in `scenario_results/raw/`.

## A4 — per environment with a shared repository (added 2026-12-03)

Expectations: `scenarios/EXPECTED.md`, section O, committed in `c72a45a`
before any run (with a dated note added after the runs, see below). Wrapper:
`scenarios/ablation/a4_history_only_handover.asl`. Traces (unedited):
`scenario_results/raw/a4_s10_shared_repo_abl_run{1,2,3}.log` and
`a4_s15_shared_repo_abl_run{1,2,3}.log`, run by the author on 2026-12-03 with
`SCENARIO_TIMEOUT=600 scenarios/run_scenario.sh ablation/<run> abl_run<k>`.
Header `commit=ddd1ab2 dirty=0`: `ddd1ab2` is a later commit than `c72a45a`
that adds only `docs/s10_sequence.pdf`, `ESPEC_fase_M_dialogo_112.md`,
`scenario_results/raw/check112.py` and `tests_output.txt` (no change in
`src/`, `scenarios/` or `tools/`), so the code run is the code of `c72a45a`.

A4 removes only the hand-over of the decision state: the outgoing monitor
hands over its recent readings (`history/2`) and keeps its open alerts,
follow-ups and intensive monitoring, which it resumes when the person comes
back. The person's repository H (`store`) is shared by both monitors in
production too.

| Run | Proof that the ablated plan ran | Ablation checks | §M checks matching §O (expected FAIL that fail) | Repeatable (3 runs) |
|---|---|---|---|---|
| `a4_s10_shared_repo` | yes, 3/3 | 7/7 × 3 | 7/7 × 3 (4 expected FAIL) | yes |
| `a4_s15_shared_repo` | yes, 3/3 | 6/7 × 3: the 5 behaviour checks and the corrected comparison pass, the original comparison with production fails (one §O expectation was incomplete, see below) | 7/7 × 3 (1 expected FAIL) | yes |

All six traces: exit 0, no exceptions, no inapplicable plans. Totals with
the 15 earlier traces (`python3 scenarios/extract_ablation.py`): 147/147 §M
checks with the predicted result; ablation checks 123 PASS and 3 FAIL (the
original A4 S15 comparison with production, below); the A2 proof failures of
§N are unchanged.

### Proof lines (line numbers of `abl_run1`)

- **S10.** Install lines 17–18 (CTRL-ENV, NON-CTRL-ENV). Line 146
  `[CTRL-ENV] [ABLATION A4] Hand-over 1 to non_controlled_env_agent: history
  only sent (3 biomarkers); decision state kept here: open
  alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] intensive
  monitoring=[]`; line 147 the non-controlled agent takes over with nothing
  open and history for 3 biomarkers. Line 210 hand-over 2 (NON-CTRL-ENV,
  nothing kept); line 211 `[CTRL-ENV] Took over monitoring: open
  alerts=[alert_open(spo2,1)] follow-ups=[followup(spo2,0,0)] intensive
  monitoring=[] history transferred for 3 biomarkers`: the controlled agent
  resumes its own stale state. No production `Hand-over to` line; manager
  confirms 1 and 2.
- **S15.** Install lines 17–18; three A4 hand-overs (lines 67, 231, 244);
  hand-over 2 (line 231) keeps `intensive monitoring=[glucose]` in the
  non-controlled agent; the three take-overs carry `intensive monitoring=[]`.

### Results (identical in the three repetitions)

**S10** (production: alerts at 6 and 11; A3: 6, 9 and 11):

| Step | A4 | Production |
|---|---|---|
| 6 | controlled alert, R 0.5935 → doctor, episode 0 | same |
| 7–9 | non-controlled #1, #2, confirmed; **ALERT 9**, `env=unknown`, trend available (transferred history), **R 0.605** (urgent) → family (doctor cooldown), CBR cold start, episode 1 | no confirmation, no alert (open alert transferred); episode 0 `stable` at 9 |
| 10 | non-controlled closes its alert; episode 1 `improved` | non-controlled closes the transferred alert |
| 11 (SpO2 88 at home) | **no alert**: the stale `alert_open(spo2,1)` resumed by the controlled agent covers it | controlled alert → family, episode 1 |
| 12 | controlled closes the stale alert; **episode 0 `improved` after 1 follow-up reading**, six steps after its alert | episode 1 `improved` |

Two coordinator alerts as in production, but at 6 and 9 instead of 6 and 11;
API calls doctor (6), family (9). The duplicate alert of A3 at step 9 is
still there: the shared history makes its trend available (R 0.605 instead
of A3's 0.6675) but does not prevent it, because the confirmation counters
and `alert_open` decide, not the history. The SpO2 88 of step 11 never
reaches the coordinator, and episode 0 gets a stale outcome, observed after a
period in another environment where a different alert handled the same
condition.

**S15**: every decision as in production (§G/§L): alerts at 8 (warning,
R 0.467), 10 (urgent, by the intensive monitoring that the non-controlled
agent kept, R 0.617, `env=good`) and 14 (warning, R 0.467); coordinator 8
family, 10 doctor, 14 monitor; outcomes 0, 1, 2 improved at 9, 11, 15; the
operator's cancellation reaches the non-controlled agent ("INTENSIVE
MONITORING of glucose CANCELLED", line 301). A4 is harmless here because the
person returns to the same monitor without any reading in between, so the
state it kept is still current.

### Expectation that was incomplete

- **§O, S15, "decisions equal to the production traces with the step-10 risk
  score allowed to be 0.617 or 0.645"** (dated note added under it in §O;
  text unchanged). The order dependence recorded in §G/§H/§L also changes
  the ambient status of the step-10 alert and the context of the episode it
  stores. The three production traces have `env=unknown`, R 0.645, episode 1
  `noncontrolled/unknown`; the three A4 traces have `env=good`, R 0.617,
  `noncontrolled/good` (the order §G had predicted). Step, value, urgent
  level, trend, severity, action, CBR message, outcomes and API calls are
  identical. The original check fails in the three runs and is kept; the
  corrected check (ambient status of that alert and episode also masked, and
  the pair required to be good/0.617 or unknown/0.645) passes in the three.
  Why the order differs consistently between the two sets of runs was not
  established.

No other expectation of §O was wrong.
