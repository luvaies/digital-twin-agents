# Thresholds and parameters: where they come from

This prototype is a research artefact, **not a medical device**. No threshold,
weight or policy below has been clinically validated for this system. This
file records, for each value used in a decision, where it is defined and what
origin could be found for it (sources checked on 2026-11-07; the file was
updated with the owner decisions of 2026-11-08, reviewed on 2026-11-11, coincidences and the EU directive checked on 2026-11-12, and the dialogue decisions D1–D5 added on 2026-11-14). "Origin not documented"
means that neither the code, its comments nor the repository cite a source;
where the value coincides with a published reference, the coincidence is noted
but it is not evidence that the reference was the source.

Status labels:
- **published reference**: the value is taken from, or equal to, a cited source;
  the source is about a different purpose (population guidance, building
  ventilation…), not about this system;
- **owner decision**: chosen by the project owner during the code review
  (2026-11-07 to 2026-11-14; the date of each decision is given where it is used);
- **not documented**: origin unknown;
- **design parameter**: internal parameter of the prototype, no external source.

## Biomarker thresholds (wearable)

Defined in `src/agt/controlled_env_agent.asl` and
`src/agt/non_controlled_env_agent.asl` (alerting, `thr/3`) and
`src/agt/emergency_coordinator.asl` (triage, `critical_threshold/3`,
`urgent_threshold/3`).

| Value | Where | Use | Origin | Status |
|---|---|---|---|---|
| Glucose < 54 mg/dL | both agents (low), coordinator (urgent low) | alert / urgent | Level 2 ("clinically significant") hypoglycaemia, International Hypoglycaemia Study Group 2017, adopted by the ADA Standards of Care | published reference |
| Glucose > 180 mg/dL | controlled agent (high) | alert | Upper limit of the time-in-range target 70–180 mg/dL, international CGM consensus (Battelino et al., *Diabetes Care* 2019) | published reference |
| Glucose > 250 mg/dL | coordinator (urgent high) | urgent | Level 2 hyperglycaemia ("very high") of the same CGM consensus | published reference |
| Glucose > 200 mg/dL | non-controlled agent (high) | alert | Coincidence (C3) | not documented |
| Glucose < 40 / > 400 mg/dL | both agents, coordinator | critical | Comments say "severe hypoglycaemia" / "DKA risk"; no source | not documented |
| SpO2 < 90 % | both agents (low), coordinator (urgent) | alert / urgent | Commonly used definition of hypoxaemia; no source cited in the code. Not a NEWS2 band boundary | not documented |
| SpO2 < 85 % | both agents, coordinator | critical | — | not documented |
| HR < 40 / > 130 bpm | both agents, coordinator | alert / urgent | Coincidence (C1) | not documented |
| HR < 35 / > 150 bpm | both agents, coordinator | critical | — | not documented |

### Coincidences with published references (not origins)

Checked on 2026-11-12. These values were in the code (git history) before the references were
looked up; the coincidence is noted to give context and is **not** evidence
that the reference was the source, nor that the threshold is appropriate for
this system. The comparisons in the code are strict (`Value < L`,
`Value > H`).

- **C1. HR > 130 / < 40 bpm.** NEWS2 (Royal College of Physicians, December
  2017, observation chart, pulse) scores 3 at ≥ 131 and at ≤ 40 beats/min
  (2 at 111–130, 1 at 91–110 and 41–50). HR > 130 coincides with the ≥ 131
  band for integer readings; HR < 40 does not include 40, which NEWS2 scores 3.
  NEWS2 is an aggregate score for acute illness in adults in hospital, not a
  single-biomarker alert rule for home or street monitoring.
- **C2. SpO2 < 92 % (combined factors).** NEWS2 SpO2 Scale 1 scores 3 at
  ≤ 91 % (2 at 92–93, 1 at 94–95). It coincides for integer readings. The
  alert thresholds SpO2 < 90 % and < 85 % are not NEWS2 boundaries.
- **C3. Glucose > 200 mg/dL (outdoors).** The ADA Standards of Care use a
  random plasma glucose ≥ 200 mg/dL, in a patient with classic symptoms of
  hyperglycaemia, as one **diagnostic** criterion for diabetes. It is not an
  alert or monitoring threshold.

No published coincidence was found for HR < 35 / > 150, SpO2 < 85 % or
glucose < 40 / > 400 mg/dL.

## Ambient thresholds

Each agent uses only the sensors of its own environment (see README,
"Environment model").

### Home (controlled environment) — `controlled_env_agent.asl`

The home ambient is **bad** if any value is beyond its threshold and
**unknown** if any of the four sensors has no current reading.

| Value | Sensor | Origin | Status |
|---|---|---|---|
| PM2.5 > 35 µg/m³ | `pm25` (EnvSensorArtifact) | Equal to the US EPA 24-hour PM2.5 standard (35 µg/m³, 2006), which is an outdoor air-quality standard; not cited in the code | not documented |
| Humidity < 30 % or > 80 % | `humidity` (EnvSensorArtifact) | — | not documented |
| CO2 > 1000 ppm | `co2` (HomeSensorArtifact) | Chosen by the owner. 1000 ppm is a historical ASHRAE value tied to the acceptability of human bioeffluent odours. ASHRAE's Position Document on Indoor Carbon Dioxide (2022) states that its standards set no CO2 limit, that 1000 ppm is not a health-based limit, and that the evidence of direct effects at common indoor levels is inconsistent; Standard 62.1 mentions health risks only above about 5000 ppm. | owner decision |
| Temperature < 18 °C | `temperature` (HomeSensorArtifact) | Chosen by the owner. WHO Housing and Health Guidelines (2018), strong recommendation: at least 18 °C indoors in the cold season in temperate or colder climates; a higher minimum may be needed for vulnerable groups (older people, children, chronic disease). | owner decision |
| Temperature > 26 °C | `temperature` (HomeSensorArtifact) | Chosen by the owner. The WHO guidelines give **no** heat threshold (insufficient evidence; conditional recommendation to protect from excess indoor heat). 26 °C is used in building overheating criteria, e.g. the CIBSE TM59 (2017) bedroom night test (not above 26 °C for more than 1 % of night hours), which is a design criterion, not a health limit. | owner decision |

Noise, light and motion (HomeSensorArtifact) are recorded in the history only.

### Outdoors (non-controlled environment) — `non_controlled_env_agent.asl`

The outdoor ambient is **bad** if any value is beyond its threshold and
**unknown** if any of the two sensors has no current reading. Owner decision
(2026-11-07): reuse the values this agent already had; before the review they
were applied to the home PM2.5/humidity sensors.

| Value | Sensor | Origin | Status |
|---|---|---|---|
| PM2.5 > 50 µg/m³ | `pollution` (NonControlledEnvSensorArtifact) | — | not documented (owner decision to keep it) |
| Humidity < 20 % or > 90 % | `humidity_outdoor` | — | not documented (owner decision to keep it) |

Informative log lines only (no effect on decisions):

| Value | Origin |
|---|---|
| PM2.5 > 25 µg/m³ | Annual limit value of Directive 2008/50/EC (it is an annual mean, not a short-term threshold). Directive (EU) 2024/2881 (recast, 23 October 2024, in force since 10 December 2024) merges and replaces 2008/50/EC and lowers the annual PM2.5 limit to 10 µg/m³ by 2030, with a new daily limit of 25 µg/m³ not to be exceeded more than 18 times a year. For comparison, the WHO 2021 air-quality guideline is 5 µg/m³ annual and 15 µg/m³ 24-hour. Owner decision 2026-11-11: the log line is kept unchanged. |
| Outdoor temperature < 10 or > 24 °C | not documented |
| AQI > 100 | "Unhealthy for sensitive groups" in the **US EPA** AQI (0–50 good, 51–100 moderate, 101–150). The code comments called it the "European AQI", but the European Air Quality Index uses different bands. |

## Coordinator policy parameters — `emergency_coordinator.asl`

| Value | Use | Status |
|---|---|---|
| Combined factors: SpO2 < 92 % outdoors and current PM2.5 > 50 µg/m³ → add a 112 call | escalation | not documented; SpO2 coincidence (C2). In practice it applies to SpO2 85–90 (no alert above 90, critical below 85). Owner decisions 2026-11-07: respect the 112 cooldown; also evaluate when the doctor was called recently; no home rule. |
| Cooldowns: 112 5 min, doctor 2 min, family 1 min | spam prevention | not documented |
| Risk score → action: ≥ 0.80 critical, ≥ 0.60 urgent, ≥ 0.30 warning | hybrid triage | design parameter |
| CBR: at least 3 past cases, worsened rate ≥ 0.60, K = 5 | escalation only | design parameter |
| Intensive monitoring: one confirmation outdoors for that biomarker, until cancelled manually | warning triage | owner decision (pending clinical validation) |

## Dialogue with the 112 — `emergency_coordinator.asl`

Owner decisions of 2026-11-14 for the closed dialogue with the emergency
centre stub (phase M). They are policies of the prototype, not clinical or
regulatory rules.

| Id | Decision | Status |
|---|---|---|
| D1 | The coordinator presents itself as an automatic representative of the patient only in the 112 call; doctor and family calls are unchanged | owner decision (pending clinical validation) |
| D2 | Authorised query types: `current_value`, `location`, `previous_episodes`, `consciousness`; any other is refused | owner decision (pending clinical validation) |
| D3 | `consciousness` is authorised but there is no such datum: answered `unknown`, never inferred from the motion sensor | owner decision (pending clinical validation) |
| D4 | The dispatcher id announced by the centre with the call is a correlation, not an authentication | owner decision (pending clinical validation) |
| D5 | A dialogue stays open while its call exists; the next 112 call for the same biomarker replaces it; no time limit of its own | owner decision (pending clinical validation) |

## Monitoring-agent parameters

| Value | Where | Status |
|---|---|---|
| Confirmations outdoors: 3 (low/high), 2 (critical SpO2 and HR); none at home | non-controlled agent | not documented |
| Risk weights (deviation, trend, ambient): SpO2 0.45/0.25/0.30, HR 0.50/0.25/0.25, glucose 0.50/0.30/0.20 | `common_monitoring.asl` | design parameter (the comments give a qualitative rationale only) |
| Unknown ambient scored with the penalty of `bad` (worst known state), normal weight | `common_monitoring.asl` | owner decision 2026-11-08 (pending clinical validation) |
| Missing trend: its weight goes to deviation | `common_monitoring.asl` | design parameter |
| Confidence weights (environment 0.98/0.85 and 0.85/0.70; ambient good/bad 1.00/0.90 and 0.95/0.75) | both agents | design parameter |
| Follow-up window: 3 readings | `common_monitoring.asl` | design parameter |
| Alert delivery: 5 s per attempt, 3 attempts | `common_monitoring.asl` | owner decision (automatic retry), values are design parameters |

## Sensor availability

| Value | Where | Status |
|---|---|---|
| Lost after 3 × the expected send period, the same in both environments | `RangedSensorArtifact` | owner decision 2026-11-07 (technical) |
| Prolonged loss after 10 × the period → sensor check | `RangedSensorArtifact`, coordinator | owner decision 2026-11-07 |
| Expected periods: wearable and home sensors 5 s, smart-city sensors 15 s (main application); 2 s in the scenarios | artifacts, `scenario_driver.asl` | design parameter (they match the simulators) |
| Wearable loss with readings awaiting confirmation → sensor check | `common_monitoring.asl`, coordinator | owner decision 2026-11-07 |

## Sources

- International Hypoglycaemia Study Group. Glucose concentrations of less than 3.0 mmol/L (54 mg/dL) should be reported in clinical trials. *Diabetes Care* 2017;40:155–157.
- Battelino T. et al. Clinical targets for continuous glucose monitoring data interpretation: recommendations from the international consensus on time in range. *Diabetes Care* 2019;42:1593–1603.
- ASHRAE. Position Document on Indoor Carbon Dioxide (approved 2022): <https://www.ashrae.org/file%20library/about/position%20documents/pd_indoorcarbondioxide_2022.pdf>; ASHRAE Technical FAQ on CO2: <https://www.ashrae.org/file%20library/technical%20resources/technical%20faqs/tc-04.03-faq-35.docx>.
- WHO Housing and Health Guidelines (2018): <https://www.ncbi.nlm.nih.gov/books/NBK535294/> (cold), <https://www.ncbi.nlm.nih.gov/books/NBK535285/> (heat).
- CIBSE TM59 (2017), Design methodology for the assessment of overheating risk in homes (summary: <https://www.cibsejournal.com/technical/using-tm59-to-assess-overheating-risk-in-homes/>). A 2026 edition revises the bedroom criterion.
- Directive 2008/50/EC on ambient air quality and cleaner air for Europe (PM2.5 annual limit value 25 µg/m³).
- Directive (EU) 2024/2881 of 23 October 2024 on ambient air quality and cleaner air for Europe (recast). Checked on 2026-11-12 through the Council of the EU (<https://www.consilium.europa.eu/en/policies/air-quality/>) and the EEA (<https://www.eea.europa.eu/en/analysis/publications/air-quality-status-report-2025/benchmark-analysis-against-the-standards-in-the-revised-directive-eu-2024-2881>); the Official Journal text could not be retrieved. Member States must transpose it by 11 December 2026 according to secondary sources (not checked against the Official Journal).
- Royal College of Physicians. National Early Warning Score (NEWS) 2. Standardising the assessment of acute-illness severity in the NHS. Executive summary and recommendations, December 2017 (observation chart): <https://www.rcp.ac.uk/media/ctulqqbn/news2-executive-summary_0.pdf>.
- American Diabetes Association. Standards of Care in Diabetes, "Diagnosis and Classification of Diabetes" (criteria for the diagnosis of diabetes; checked in editions 2016–2023).
- WHO global air quality guidelines (2021).
- US EPA National Ambient Air Quality Standards for PM2.5 (24-hour standard 35 µg/m³, 2006) and the Air Quality Index categories.
