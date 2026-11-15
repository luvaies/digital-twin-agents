# Cross-check of the temporal experiment with the real JaCaMo agents

Owner decision (2026-11-11): validate the Python transcription of
`tools/temporal_experiment.py` against the real agents on a subset of the
same synthetic patients. Written on 2026-11-12, before any run.

## What is run

- **Patients:** the first 40 patients of seeds 0–4 of the temporal experiment
  (200 patients × 300 steps), generated with the same random stream, so they
  are the same patients as in the main experiment.
- **System:** the production monitoring agents, `environment_manager`, the
  emergency coordinator (with CBR) and the artifacts, one fresh JVM per
  patient. `series_driver.asl` is `scenarios/scenario_driver.asl` with a
  200 ms pause per step instead of 1 s; context changes use the manager's
  manual transition with a 1.5 s pause, so every hand-over completes before
  the next step. Home ambient sensors and the outdoor sensors (PM2.5 20 µg/m³,
  humidity 62 %) report good values every step, before the biomarker
  readings. Glucose is 100 mg/dL throughout.
- **Prediction:** `expected.json`, written by `generate.py` before the runs:
  for every patient, the alerts the Python transcription raises (driver step,
  biomarker, value, tier, risk score, trend state, severity without CBR).

## Expected (written before the runs)

1. The alerts of the agents are identical to the predicted ones (step,
   biomarker, value, tier, risk score within 1e-6, trend state) for every
   patient, except possibly:
   - an alert at the first step after a change of environment whose risk
     score was computed with the ambient `unknown` (scored as `bad`), because
     the biomarker reading was processed before the ambient readings of that
     step (observed in S15 `l_run1`, REPORT §16). Python assumes the ambient
     is good. These are reported separately, with their count.
   Any other difference is a discrepancy between the transcription and the
   agents and will be reported.
2. The severity of each stored episode equals the Python severity without CBR,
   or is raised from urgent to critical by the CBR with a CBR escalation
   message. Python does not model the CBR.
3. Consequently the detection rate, delay and false alarms of the `confirm`
   variant computed from the agents' alerts equal those computed from the
   Python alerts on the same patients.
4. Every run ends with exit 0, without exceptions, on a clean commit
   (`dirty=0`).

Call cooldowns are time-based (1–5 min) and the steps are 200 ms, so the
cooldowns cover most of each run: the external action chosen (doctor, family)
differs from a 1-s run, but alerts and severities do not depend on it.

## Result (2026-11-12, after the runs)

The predictions above are unchanged. 199 runs on `a783e97` and the pilot
`p_s0_000` on `cbca5e2`, all with `dirty=0` (the two commits differ only in
`compare.py`), exit 0 and no exceptions.

1. Alerts: 518 predicted, 518 raised by the agents, 518 identical; none with
   the ambient read as `unknown`. Identical alerts in 200 of 200 patients.
2. Severity of the stored episode equal to the Python severity in 518 of
   518; the CBR raised none.
3. Metrics on these patients, Python and JaCaMo alike: 104 episodes, 104
   detected, mean delay 18.78 steps (median 20), 76 false alarms
   (1.387 per 1000 steps). These are values of this subset, not of the full
   experiment.
4. Every run exit 0, no exceptions, `dirty=0`.

Scope: this checks the alerts of the implemented policy (`confirm`) and the
severity without CBR; `baseline` and `single` are alternative policies no
agent implements. The ambient is always good and glucose normal, so the
ambient term and glucose rules are not exercised, and the CBR never changed a
severity. Details in `results.md` and `results.json`.

## Files

| File | Content |
|---|---|
| `generate.py` | Writes `jcm/*.jcm` and `expected.json` |
| `series_driver.asl` | Driver with a configurable step pause |
| `run_crosscheck.sh` | One JVM per patient; gzipped trace in `raw/` (resumable) |
| `compare.py` | Compares traces and predictions; writes `results.md`, `results.json` |

```bash
python3 tools/jacamo_crosscheck/generate.py
tools/jacamo_crosscheck/run_crosscheck.sh          # about 5 h
python3 tools/jacamo_crosscheck/compare.py
```
