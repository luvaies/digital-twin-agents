// =========================
// Emergency Coordinator with Triage Logic
// =========================
// Triage system with multiple severity levels:
// - CRITICAL: Immediate 112 call (life-threatening)
// - URGENT: Medical contact + prepare 112 (serious but stable)
// - WARNING: Family/caregiver notification + intensive monitoring request to
//            the agent that raised the alert (until cancelled manually with
//            !cancel_intensive_monitoring(Biomarker) on this agent)
// - SENSOR_LOSS: separate contract (handle_sensor_loss/4); family/caregiver
//                sensor check when an alert is open, when readings were awaiting
//                confirmation, or when the loss is prolonged
// Threshold origins: THRESHOLDS.md (none is clinically validated).
//
// Factors considered:
// - Biomarker severity thresholds
// - Confidence level (sensor quality, context)
// - Recent call history (avoid spam)
// - Sensor availability (reported by the monitoring agents)
// - Environment (controlled environment = more reliable)
// - Environmental factors (pollution + low SpO2 = more urgent)
// =========================

// --- Initial beliefs: Severity thresholds ---

// Glucose thresholds (mg/dL)
critical_threshold(glucose, low, 40).       // Severe hypoglycemia
critical_threshold(glucose, high, 400).     // DKA risk
urgent_threshold(glucose, low, 54).         // Hypoglycemia
urgent_threshold(glucose, high, 250).       // Hyperglycemia

// SpO2 thresholds (%)
critical_threshold(spo2, low, 85).          // Severe hypoxia
urgent_threshold(spo2, low, 90).            // Hypoxia

// Heart Rate thresholds (bpm)
critical_threshold(hr, low, 35).            // Severe bradycardia
critical_threshold(hr, high, 150).          // Severe tachycardia
urgent_threshold(hr, low, 40).              // Bradycardia
urgent_threshold(hr, high, 130).            // Tachycardia

// Time windows for spam prevention (milliseconds)
call_cooldown(112, 300000).                 // 5 minutes between 112 calls
call_cooldown(doctor, 120000).              // 2 minutes between doctor calls
call_cooldown(family, 60000).               // 1 minute between family notifications

// Combined factors escalation thresholds (origin not documented, see THRESHOLDS.md)
combined_escalation_spo2_threshold(92).     // SpO2 below this in non-controlled env triggers escalation check
combined_escalation_pollution_threshold(50). // PM above this escalates low SpO2 scenario to critical

// Action executed when the combined factors add a 112 call (agreed policy 3)
with_112(call_doctor,   call_doctor_and_112).
with_112(notify_family, notify_family_and_112).

// --- Startup ---

+!start
<-  joinWorkspace("wks", _);
    focusWhenAvailable("emer_api")[wsp("wks")]; focusWhenAvailable("store")[wsp("wks")]; focusWhenAvailable("non_ctrl_env")[wsp("wks")];
    .print("[EMERG] Emergency coordinator initialized with TRIAGE system.");
    .print("[EMERG] Severity levels: CRITICAL → URGENT → WARNING → MONITOR; sensor loss handled separately").

-!start
<-  .print("[EMERG] start plan failed — agent in degraded mode.").

// =========================
// TRIAGE LOGIC
// =========================

// Main entry point. Contract with the monitoring agents:
//   handle_emergency(AlertId, PatientId, Biomarker, Value, Environment,
//                    Confidence, History, RiskScore, RiskLevel, EnvStatus)
//   Value is always a number (a sensor loss uses handle_sensor_loss/4).
//   RiskScore / RiskLevel may be the atom `unavailable`: the alert is then
//   triaged by thresholds only. EnvStatus may be `unknown`.
// Replies to the sender (alert_status/2): accepted, completed(Action, EpisodeId)
// or failed(Reason). A repeated AlertId (retry) is handled idempotently: a
// completed alert is not triaged again, its result is resent.
+!handle_emergency(AlertId, _, _, _, _, _, _, _, _, _)[source(Sender)]
:   alert_record(AlertId, completed(Action, EpId))
<-  .print("[EMERG] Alert ", AlertId, " already completed (retry); resending the result.");
    .send(Sender, tell, alert_status(AlertId, completed(Action, EpId))).
+!handle_emergency(AlertId, _, _, _, _, _, _, _, _, _)[source(Sender)]
:   alert_record(AlertId, in_progress)
<-  .send(Sender, tell, alert_status(AlertId, accepted)).

+!handle_emergency(AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, RiskLevel, EnvStatus)[source(Sender)]
<-  -alert_record(AlertId, _);
    +alert_record(AlertId, in_progress);
    .send(Sender, tell, alert_status(AlertId, accepted));
    .print("[EMERG] ⚠️  ALERT received: patient=", PatientId,
           " marker=", Biomarker, " value=", Value,
           " environment=", Environment, " conf=", Confidence,
           " | RiskScore=", RiskScore, " (", RiskLevel, ")", " id=", AlertId);
    
    // Step 1: Threshold-based severity classification (clinical decision rules)
    !classify_severity(Biomarker, Value, Environment, Confidence, ThresholdSeverity);
    
    // Step 2: Hybrid decision — final severity is the maximum of both assessments
    !resolve_final_severity(ThresholdSeverity, RiskLevel, RiskScore, ModelSeverity);
    
    // Step 3: CBR adjustment — consult past similar episodes of this patient;
    //         escalate if most of those triaged with the same severity were
    //         later observed to worsen (observational, not causal).
    //         Safety invariant: CBR can only escalate, never de-escalate severity.
    !cbr_adjust(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, ModelSeverity);
    ?cbr_result(AlertId, FinalSeverity);
    -cbr_result(AlertId, FinalSeverity);
    
    // Step 4: Execute triage protocol for the resolved severity level
    !execute_triage(FinalSeverity, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus);
    ?triage_result(AlertId, Action, EpId);
    -triage_result(AlertId, Action, EpId);
    
    // Step 5: tell the alerting agent the result and the episode to follow up
    -alert_record(AlertId, in_progress);
    +alert_record(AlertId, completed(Action, EpId));
    .send(Sender, tell, alert_status(AlertId, completed(Action, EpId))).

-!handle_emergency(AlertId, _, Biomarker, _, _, _, _, _, _, _)[source(Sender)]
<-  -alert_record(AlertId, _);
    +alert_record(AlertId, failed);
    -cbr_result(AlertId, _);
    -triage_result(AlertId, _, _);
    .print("[EMERG] ERROR: triage of alert ", AlertId, " (", Biomarker, ") failed; reporting failure to ", Sender);
    .send(Sender, tell, alert_status(AlertId, failed(triage_error))).

// Hybrid severity resolution.
// The final severity is the maximum (most conservative) of the threshold-based
// and risk-score-based assessments, ensuring neither method can under-classify alone.
// With RiskScore = unavailable only the threshold assessment is used.
+!resolve_final_severity(ThresholdSev, RiskLevel, RiskScore, critical)
:   (ThresholdSev == critical | RiskLevel == critical | (.number(RiskScore) & RiskScore >= 0.80))
<-  .print("[EMERG] Final severity: CRITICAL (threshold=", ThresholdSev, 
           ", risk=", RiskLevel, ", score=", RiskScore, ")").

+!resolve_final_severity(ThresholdSev, RiskLevel, RiskScore, urgent)
:   ((ThresholdSev == urgent | ThresholdSev == critical) | 
    (RiskLevel == urgent | RiskLevel == critical) | 
    (.number(RiskScore) & RiskScore >= 0.60))
<-  .print("[EMERG] Final severity: URGENT (threshold=", ThresholdSev, 
           ", risk=", RiskLevel, ", score=", RiskScore, ")").

+!resolve_final_severity(ThresholdSev, RiskLevel, RiskScore, warning)
:   (ThresholdSev == warning | RiskLevel == warning | (.number(RiskScore) & RiskScore >= 0.30))
<-  .print("[EMERG] Final severity: WARNING (threshold=", ThresholdSev, 
           ", risk=", RiskLevel, ", score=", RiskScore, ")").

+!resolve_final_severity(_, _, _, monitor)
<-  .print("[EMERG] Final severity: MONITOR (no threshold or risk concern)").

// =========================
// CASE-BASED REASONING (CBR) ADJUSTMENT
// =========================
// Russell & Norvig — learning agent: the performance element uses past episodes
// to improve the current decision before acting.
//
// The outcomes are observations made after each triage (follow-up of the
// alerting agent); they are not evidence that the action taken caused them,
// and cases triaged with the same severity may have received different actions
// (cooldowns). The CBR is a heuristic and has not been validated clinically.
//
// Algorithm:
//   1. Retrieve the K most similar episodes of the same patient with an
//      observed outcome (query_similar_cases, K=5; pending and no_data excluded).
//   2. Keep the episodes triaged with the same severity as ModelSeverity
//      (whatever action the cooldowns finally allowed).
//   3. Count how many of them have outcome "worsened".
//   4. If worsen_rate >= CBR_ESCALATION_THRESHOLD → escalate one level.
//      Safety invariant: never de-escalate (CBR only adds caution, never removes it).
//   5. If no resolved episodes exist yet → pass through unchanged (cold start).
//
// Tuning:
//   cbr_min_cases/1        — minimum resolved episodes required to act on CBR (avoid
//                            acting on too little evidence).
//   cbr_escalation_threshold/1 — fraction of worsened cases that triggers escalation.
//   cbr_lookup_k/1         — number of similar cases retrieved per query.

cbr_min_cases(3).          // Need at least 3 resolved episodes to use CBR
cbr_escalation_threshold(0.60). // Escalate if >= 60 % of similar cases worsened
cbr_lookup_k(5).           // Retrieve top-5 similar cases

// Severity order used for one-level escalation (Russell & Norvig utility ordering)
severity_order(monitor,  0).
severity_order(warning,  1).
severity_order(urgent,   2).
severity_order(critical, 3).

// Next severity level (for escalation by one step)
next_severity(monitor,  warning).
next_severity(warning,  urgent).
next_severity(urgent,   critical).
next_severity(critical, critical).  // Already at maximum; no further escalation

// MAIN CBR PLAN — query similar cases and decide whether to escalate.
// The result is left in cbr_result(AlertId, FinalSeverity).
+!cbr_adjust(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, ModelSeverity)
<-  ?cbr_lookup_k(K);
    query_similar_cases(PatientId, Biomarker, Value, Environment, EnvStatus, K, Cases)[artifact_name("store"), wsp("wks")];
    !cbr_evaluate(Biomarker, ModelSeverity, Cases, FinalSeverity);
    +cbr_result(AlertId, FinalSeverity).

// Failure handler: if the artifact call fails (e.g. store not yet available), pass through
-!cbr_adjust(AlertId, _, _, _, _, _, ModelSeverity)
<-  .print("[EMERG] CBR query failed — using model severity unchanged.");
    +cbr_result(AlertId, ModelSeverity).

// CASE: No cases returned — cold start, use model severity as-is
+!cbr_evaluate(_, ModelSeverity, [], ModelSeverity)
<-  .print("[EMERG] CBR: no resolved episodes yet — cold start, severity unchanged.").

// CASE: Cases available — count worsened outcomes among cases of the same severity
// Each case row is [id, action, outcome, similarity, severity] (strings for
// action, outcome and severity), so compare against the string form.
+!cbr_evaluate(Biomarker, ModelSeverity, Cases, FinalSeverity)
<-  ?cbr_min_cases(MinCases);
    ?cbr_escalation_threshold(Threshold);
    .term2string(ModelSeverity, SeverityStr);
    
    // Count how many of the retrieved cases had the same severity AND worsened
    .findall(1,
        .member(CaseRow, Cases) &
        .nth(4, CaseRow, SeverityStr) &       // same triage severity
        .nth(2, CaseRow, "worsened"),          // outcome was worsened
        WorsenedList);
    .length(WorsenedList, NWorsened);
    
    // Count how many had the same severity at all (denominator)
    .findall(1,
        .member(CaseRow, Cases) &
        .nth(4, CaseRow, SeverityStr),
        SameActionList);
    .length(SameActionList, NAction);
    
    !cbr_decide(Biomarker, ModelSeverity, NAction, NWorsened, MinCases, Threshold, FinalSeverity).

// CASE: Not enough cases with this severity — insufficient evidence, keep severity
+!cbr_decide(Biomarker, ModelSeverity, NAction, _, MinCases, _, ModelSeverity)
:   NAction < MinCases
<-  .print("[EMERG] CBR: only ", NAction, " matching cases for ", Biomarker,
           " (need ", MinCases, ") — keeping ", ModelSeverity).

// CASE: Enough cases but worsen rate below threshold — keep severity
+!cbr_decide(Biomarker, ModelSeverity, NAction, NWorsened, _, Threshold, ModelSeverity)
:   NAction > 0 & (NWorsened / NAction) < Threshold
<-  Rate = NWorsened / NAction;
    .print("[EMERG] CBR: worsen rate ", Rate, " < threshold ", Threshold,
           " for ", Biomarker, " — keeping ", ModelSeverity).

// CASE: Worsen rate >= threshold — escalate one level (safety invariant)
+!cbr_decide(Biomarker, ModelSeverity, NAction, NWorsened, _, Threshold, EscalatedSeverity)
:   NAction > 0 & (NWorsened / NAction) >= Threshold
<-  Rate = NWorsened / NAction;
    ?next_severity(ModelSeverity, EscalatedSeverity);
    if (EscalatedSeverity == ModelSeverity) {
        .print("[EMERG] CBR: worsen rate ", Rate, " >= threshold — already at CRITICAL, no further escalation.")
    } else {
        .print("[EMERG] CBR: worsen rate ", Rate, " >= threshold — escalating ",
               ModelSeverity, " → ", EscalatedSeverity, " for ", Biomarker)
    }.

// =========================
// SEVERITY CLASSIFICATION (Threshold-based)
// =========================

// CRITICAL LEVEL: Life-threatening conditions requiring immediate 112 call
+!classify_severity(Biomarker, Value, Environment, Confidence, critical)
:   critical_threshold(Biomarker, Direction, Threshold) &
    ((Direction == low & Value < Threshold) | (Direction == high & Value > Threshold))
<-  .print("[EMERG] 🚨 CRITICAL: ", Biomarker, "=", Value, " crosses critical threshold ", Threshold).

// URGENT LEVEL: Serious but manageable with medical intervention
+!classify_severity(Biomarker, Value, Environment, Confidence, urgent)
:   urgent_threshold(Biomarker, Direction, Threshold) &
    ((Direction == low & Value < Threshold) | (Direction == high & Value > Threshold))
<-  .print("[EMERG] ⚠️  URGENT: ", Biomarker, "=", Value, " crosses urgent threshold ", Threshold).

// LOW CONFIDENCE: Degraded sensor data (non-controlled env, low precision)
+!classify_severity(Biomarker, Value, Environment, Confidence, warning)
:   Confidence < 0.50
<-  .print("[EMERG] ⚠️  WARNING: ", Biomarker, "=", Value, " with low confidence ", Confidence).

// DEFAULT: Borderline warning level
+!classify_severity(Biomarker, Value, Environment, Confidence, warning)
<-  .print("[EMERG] ⚠️  WARNING: ", Biomarker, "=", Value, " borderline condition").

// =========================
// TRIAGE EXECUTION
// =========================
// Every branch leaves triage_result(AlertId, Action, EpisodeId).
// The episode is stored BEFORE the call (the stub acknowledges inside the
// call), but a storage failure never prevents the call: the episode id is
// then `none` (no CBR record, no follow-up) and the failure is logged.
// The request id passed to the emergency API is the alert id as a string;
// the API returns it in its acknowledgement (see request_episode/2).

+!store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, Severity, Action)
<-  Now = system.time;
    store_episode(PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, Severity, Action, Now, EpId)[artifact_name("store"), wsp("wks")];
    .term2string(AlertId, ReqId);
    -request_episode(ReqId, _);
    +request_episode(ReqId, EpId);
    +episode_of(AlertId, EpId).
-!store_episode_safe(AlertId, _, Biomarker, _, _, _, _, _, _)
<-  .print("[EMERG] ERROR: could not store the episode for alert ", AlertId, " (", Biomarker,
           "); the triage action goes ahead without an episode (no CBR record, no follow-up).");
    +episode_of(AlertId, none).

+!finish_triage(AlertId, Action)
<-  ?episode_of(AlertId, EpId);
    -episode_of(AlertId, EpId);
    +triage_result(AlertId, Action, EpId).

// --- CRITICAL: Immediate 112 call ---
+!execute_triage(critical, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
:   not recent_call(112, Biomarker)
<-  .print("[EMERG] 🚨 CRITICAL PROTOCOL: Calling 112 immediately (RiskScore=", RiskScore, ")");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "critical", "call_112");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    !present_as_proxy(ReqId, PatientId);
    call_112(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    !open_dialogue(ReqId, PatientId, Biomarker);
    Now = system.time;
    +last_call(112, Biomarker, Now);
    !finish_triage(AlertId, call_112).

// CRITICAL but recent call already made: notify family + monitor
+!execute_triage(critical, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
:   recent_call(112, Biomarker)
<-  .print("[EMERG] 🚨 CRITICAL: 112 already called recently for ", Biomarker, " (RiskScore=", RiskScore, ")");
    .print("[EMERG]    Notifying family and continuing intensive monitoring");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "critical", "notify_family");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    notify_family(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    !finish_triage(AlertId, notify_family).

// --- URGENT: Contact doctor, prepare for 112 ---
+!execute_triage(urgent, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
:   not recent_call(doctor, Biomarker)
<-  .print("[EMERG] ⚠️  URGENT PROTOCOL: Contacting medical professional (RiskScore=", RiskScore, ")");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "urgent", "call_doctor");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    call_doctor(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    Now = system.time;
    +last_call(doctor, Biomarker, Now);
    ?episode_of(AlertId, EpId);
    // Check if multiple urgent factors combine to critical
    !check_combined_factors(AlertId, EpId, PatientId, Biomarker, Value, Environment, Confidence, History, call_doctor);
    ?combined_action(AlertId, Action);
    -combined_action(AlertId, Action);
    !finish_triage(AlertId, Action).

// URGENT but doctor already called recently: notify family
+!execute_triage(urgent, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
:   recent_call(doctor, Biomarker)
<-  .print("[EMERG] ⚠️  URGENT: Doctor already contacted for ", Biomarker, " (RiskScore=", RiskScore, ")");
    .print("[EMERG]    Notifying family for awareness");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "urgent", "notify_family");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    notify_family(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    ?episode_of(AlertId, EpId);
    // Agreed policy 3b: the combined factors are also evaluated here.
    !check_combined_factors(AlertId, EpId, PatientId, Biomarker, Value, Environment, Confidence, History, notify_family);
    ?combined_action(AlertId, Action);
    -combined_action(AlertId, Action);
    !finish_triage(AlertId, Action).

// --- WARNING: Notify family/caregiver + intensive monitoring ---
+!execute_triage(warning, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
:   not recent_call(family, Biomarker)
<-  .print("[EMERG] ⚠️  WARNING PROTOCOL: Notifying family/caregiver (RiskScore=", RiskScore, ")");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "warning", "notify_family");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    notify_family(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    Now = system.time;
    +last_call(family, Biomarker, Now);
    // Ask the agent that raised the alert to intensify monitoring (it forwards
    // the request if the patient has changed environment meanwhile).
    // Auxiliary message: its failure must not mark the triage as failed.
    !request_intensive_monitoring(AlertId, Biomarker);
    !finish_triage(AlertId, notify_family).

// WARNING but family already notified: log only
+!execute_triage(warning, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
<-  .print("[EMERG] ⚠️  WARNING: Family already notified, continuing monitoring (RiskScore=", RiskScore, ")");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "warning", "monitor");
    !finish_triage(AlertId, monitor).

// --- MONITOR: No action required ---
// Russell & Norvig: even "do nothing" decisions are recorded as episodes
// so the agent can learn when monitoring (vs acting) leads to better outcomes.
+!execute_triage(monitor, AlertId, PatientId, Biomarker, Value, Environment, Confidence, History, RiskScore, EnvStatus)
<-  .print("[EMERG] ✅ MONITOR: No action required for ", Biomarker, " (RiskScore=", RiskScore, ")");
    !store_episode_safe(AlertId, PatientId, Biomarker, Value, Environment, EnvStatus, RiskScore, "monitor", "monitor");
    !finish_triage(AlertId, monitor).

+!request_intensive_monitoring(alert(Agent, _), Biomarker)
<-  .send(Agent, achieve, intensify_monitoring(Biomarker));
    .print("[EMERG] Intensive monitoring of ", Biomarker, " requested to ", Agent,
           " (until cancelled with !cancel_intensive_monitoring(", Biomarker, "))").
-!request_intensive_monitoring(AlertId, Biomarker)
<-  .print("[EMERG] WARNING: could not request intensive monitoring of ", Biomarker, " for alert ", AlertId).

// Operator command (manual cancellation, agreed policy 4):
//   !cancel_intensive_monitoring(Biomarker)
// sent to both monitoring agents; the one that holds it cancels it.
+!cancel_intensive_monitoring(Biomarker)
<-  .print("[EMERG] Operator cancels intensive monitoring of ", Biomarker);
    !send_cancel_intensive(controlled_env_agent, Biomarker);
    !send_cancel_intensive(non_controlled_env_agent, Biomarker).
+!send_cancel_intensive(Agent, Biomarker)
<-  .send(Agent, achieve, cancel_intensive_monitoring(Biomarker)).
-!send_cancel_intensive(Agent, Biomarker)
<-  .print("[EMERG] WARNING: could not send the cancellation of intensive monitoring of ", Biomarker, " to ", Agent).

// A failure of execute_triage propagates to handle_emergency, which reports
// alert_status(AlertId, failed(triage_error)) to the alerting agent.

// =========================
// COMBINED FACTORS ANALYSIS
// =========================
// Low SpO2 outdoors + high CURRENT pollution adds a 112 call (agreed policy 3):
//   - evaluated in the urgent branch, both when the doctor is called and when
//     the doctor was called recently (then the family is notified);
//   - the 112 cooldown is respected: if 112 was called for this biomarker
//     within call_cooldown(112, _), it is not called again;
//   - outdoors only (no equivalent rule at home).
// The alert value can only be below 90 (the alert threshold), so in practice the
// rule applies to SpO2 85-90 (below 85 the triage is already critical).
// Leaves combined_action(AlertId, Action), Action = BaseAction or with_112/2 of it.

+!check_combined_factors(AlertId, EpId, PatientId, Biomarker, Value, Environment, Confidence, History, BaseAction)
:   Biomarker == spo2 &
    combined_escalation_spo2_threshold(Spo2Threshold) &
    Value < Spo2Threshold &
    Environment == noncontrolled
<-  .print("[EMERG] 🔍 COMBINED FACTORS: Low SpO2 in non-controlled environment");
    .print("[EMERG]    Checking environmental pollution levels...");
    !check_environment_escalation(AlertId, EpId, PatientId, Biomarker, Value, Environment, Confidence, History, BaseAction).

+!check_combined_factors(AlertId, _, _, _, _, _, _, _, BaseAction)
<-  +combined_action(AlertId, BaseAction).  // Default: no escalation

// The pollution value is used only while its sensor is active
// (noncontrolled_sensor_status(pollution, active), i.e. a reading within the
// sensor timeout while the patient is in the non-controlled environment).
high_current_pollution(PM) :-
    last_nonctrl_env(pollution, PM, _) &
    noncontrolled_sensor_status(pollution, active) &
    combined_escalation_pollution_threshold(PMThreshold) &
    PM > PMThreshold.

+!check_environment_escalation(AlertId, _, _, Biomarker, Value, _, _, _, BaseAction)
:   high_current_pollution(PM) & recent_call(112, Biomarker)
<-  .print("[EMERG]    Combined factors met (SpO2 ", Value, "% + pollution ", PM,
           " µg/m³) but 112 was already called for ", Biomarker, " within the cooldown: not called again.");
    +combined_action(AlertId, BaseAction).

+!check_environment_escalation(AlertId, EpId, PatientId, Biomarker, Value, Environment, Confidence, History, BaseAction)
:   high_current_pollution(PM) & with_112(BaseAction, Action)
<-  .print("[EMERG] 🚨 ESCALATING TO CRITICAL: Low SpO2 (", Value, "%) + High pollution (", PM, " µg/m³)");
    .term2string(History, Hstr);
    .term2string(AlertId, ReqId);
    !present_as_proxy(ReqId, PatientId);
    call_112(PatientId, Biomarker, Value, Environment, Confidence, Hstr, ReqId)[artifact_name("emer_api"), wsp("wks")];
    !open_dialogue(ReqId, PatientId, Biomarker);
    Now = system.time;
    +last_call(112, Biomarker, Now);
    !record_combined_escalation(EpId, Action);
    +combined_action(AlertId, Action).

+!check_environment_escalation(AlertId, _, _, _, _, _, _, _, BaseAction)
:   last_nonctrl_env(pollution, _, _) &
    noncontrolled_sensor_status(pollution, Status) & Status \== active
<-  .print("[EMERG]    Pollution value not current (sensor ", Status, "): combined factors not applied.");
    +combined_action(AlertId, BaseAction).

+!check_environment_escalation(AlertId, _, _, _, _, _, _, _, BaseAction)
<-  +combined_action(AlertId, BaseAction).  // No escalation needed

// The stored episode must show what was actually done (for the CBR).
+!record_combined_escalation(none, _) <- true.
+!record_combined_escalation(EpId, Action)
<-  .term2string(Action, AStr);
    update_episode(EpId, "critical", AStr)[artifact_name("store"), wsp("wks")].
-!record_combined_escalation(EpId, _)
<-  .print("[EMERG] ERROR: could not record the combined-factors escalation on episode ", EpId).

// =========================
// CALL COOLDOWN LOGIC
// =========================

// Check if a call was made recently (within cooldown period)
recent_call(CallType, Biomarker)
:-  last_call(CallType, Biomarker, LastTime) &
    call_cooldown(CallType, Cooldown) &
    Now = system.time &
    (Now - LastTime) < Cooldown.

// =========================
// ACKNOWLEDGMENT HANDLING
// =========================

// Acks from EmergencyAPIArtifact carry the request id of the call (the alert id
// as a string), so each ack is matched to its own episode. After an ack the
// episode outcome is "no_data" (acknowledged, nothing observed yet); the
// monitoring agent that raised the alert later records improved / worsened /
// stable, and the store never lets no_data overwrite an observed outcome.
// The stub acknowledges immediately; an ack is not evidence that help arrived.
+emergency_ack(Type, ReqId)
<-  !record_ack_outcome(Type, ReqId).

+doctor_ack(Type, ReqId)
<-  .print("[EMERG] Doctor acknowledgment received for ", Type);
    !record_ack_outcome(Type, ReqId).

+family_ack(Type, ReqId)
<-  .print("[EMERG] Family acknowledgment received for ", Type);
    !record_ack_outcome(Type, ReqId).

+!record_ack_outcome(Type, ReqId)
:   request_episode(ReqId, EpId) & EpId \== none
<-  Now = system.time;
    update_outcome(EpId, "no_data", Now)[artifact_name("store"), wsp("wks")];
    .print("[EMERG] Episode ", EpId, " ack recorded for ", Type, " (patient outcome pending follow-up)").
+!record_ack_outcome(_, _) <- true.   // e.g. sensor-check requests have no episode
-!record_ack_outcome(Type, ReqId)
<-  .print("[EMERG] ERROR: could not record the ack ", ReqId, " for ", Type).

// Outcome observed by the monitoring agent that raised the alert
// (improved | worsened | stable), recorded on the episode for the CBR.
+episode_outcome(EpId, Outcome)[source(S)]
<-  -episode_outcome(EpId, Outcome)[source(S)];
    !record_outcome(EpId, Outcome, S).

+!record_outcome(EpId, Outcome, S)
<-  .term2string(Outcome, OutcomeStr);
    Now = system.time;
    update_outcome(EpId, OutcomeStr, Now)[artifact_name("store"), wsp("wks")];
    .print("[EMERG] Episode ", EpId, " outcome recorded: ", Outcome, " (from ", S, ")").
// e.g. unknown episode id: reported, never silent
-!record_outcome(EpId, Outcome, S)[error_msg(M)]
<-  .print("[EMERG] ERROR: could not record outcome ", Outcome, " for episode ", EpId, " (from ", S, "): ", M).
-!record_outcome(EpId, Outcome, S)
<-  .print("[EMERG] ERROR: could not record outcome ", Outcome, " for episode ", EpId, " (from ", S, ")").
-episode_outcome(_, _) <- true.

// =========================
// SENSOR LOSS (separate contract: no measurement value)
// =========================
// Agreed policy (pending clinical validation): a biomarker sensor lost while
// an alert for it is open → ask the family/caregiver to check on the patient;
// without an open alert → record only. A sensor loss alone never calls 112.
+!handle_sensor_loss(PatientId, Biomarker, Environment, open(Tier))[source(S)]
<-  .print("[EMERG] SENSOR LOSS during open alert: ", Biomarker, " (tier ", Tier, ") in ", Environment,
           ", reported by ", S, ". Asking family/caregiver to check on the patient.");
    !request_sensor_check(PatientId, Biomarker, Environment).
// Agreed policy 7a: readings beyond a threshold were awaiting confirmation.
+!handle_sensor_loss(PatientId, Biomarker, Environment, pending(N))[source(S)]
<-  .print("[EMERG] SENSOR LOSS with ", N, " reading(s) awaiting confirmation: ", Biomarker, " in ", Environment,
           ", reported by ", S, ". Asking family/caregiver to check on the patient.");
    !request_sensor_check(PatientId, Biomarker, Environment).
// Agreed policy 7b: the sensor has been silent for more than 10 x its period.
+!handle_sensor_loss(PatientId, Biomarker, Environment, prolonged)[source(S)]
<-  .print("[EMERG] PROLONGED SENSOR LOSS: ", Biomarker, " in ", Environment,
           ", reported by ", S, ". Asking family/caregiver to check the sensor.");
    !request_sensor_check(PatientId, Biomarker, Environment).
+!handle_sensor_loss(_, Biomarker, Environment, none)[source(S)]
<-  .print("[EMERG] SENSOR LOSS: ", Biomarker, " in ", Environment, ", reported by ", S,
           " (no open alert): recorded, no external action.").
-!handle_sensor_loss(_, Biomarker, _, _)
<-  .print("[EMERG] ERROR: could not handle the sensor loss for ", Biomarker).

+!request_sensor_check(PatientId, Biomarker, Environment)
<-  Now = system.time;
    .term2string(sensor_check(Biomarker, Now), ReqId);
    request_sensor_check(PatientId, Biomarker, Environment, ReqId)[artifact_name("emer_api"), wsp("wks")].

+!handle_sensor_restored(_, Biomarker)[source(S)]
<-  .print("[EMERG] Sensor ", Biomarker, " restored (reported by ", S, ").").

// =========================
// DIALOGUE WITH THE EMERGENCY CENTRE (phase M, stub)
// =========================
// Owner decisions D1-D5 (pending clinical validation, THRESHOLDS.md):
//   D1 the coordinator presents itself as an automatic representative of the
//      patient only in the 112 call (doctor and family calls are unchanged);
//   D2 authorised query types: dialogue_allowed/1 below; any other is refused;
//   D3 consciousness is authorised but there is no such datum: always unknown
//      (it is not inferred from the motion sensor);
//   D4 the dispatcher id announced by the centre with the call is a
//      correlation, not an authentication;
//   D5 a dialogue stays open while its call exists; the next 112 call for the
//      same biomarker replaces it. No time limit of its own.
// The coordinator answers only with what it holds (latest reading of the store,
// episode counts) and states the source of every value; what it does not hold
// is answered as unknown. The dialogue never changes alert_record, last_call,
// request_episode or the episodes, and a query never triggers an external call.
// The artifact only transports and logs: every decision is below.

dialogue_allowed(current_value).
dialogue_allowed(location).
dialogue_allowed(previous_episodes).
dialogue_allowed(consciousness).

// Speaker of an answer on behalf of a patient: dta_for(<PatientId>)
proxy_speaker(PatientId, Speaker) :- .concat("dta_for(", PatientId, ")", Speaker).

// Latest reading of a biomarker in the store (record/6 of HumanHistoryArtifact)
latest_reading(Biomarker, Value, Environment) :-
    .term2string(Biomarker, B) & record(B, Value, _, Count, _, Environment) & Count > 0.

// D1: presentation immediately before every 112 call. Its failure never
// prevents the call.
+!present_as_proxy(ReqId, PatientId)
<-  announce_proxy(ReqId, "dta", PatientId)[artifact_name("emer_api"), wsp("wks")].
-!present_as_proxy(ReqId, _)
<-  .print("[EMERG] ERROR: could not announce the automatic representative for request ", ReqId,
           "; the 112 call goes ahead.").

// D5: the new call opens the dialogue and replaces the one of the previous
// 112 call for the same biomarker.
+!open_dialogue(ReqId, PatientId, Biomarker)
<-  .findall(Old, open_call(Old, _, Biomarker), Olds);
    for (.member(O, Olds)) {
        -open_call(O, _, Biomarker);
        .abolish(dispatcher_of(O, _))
    };
    +open_call(ReqId, PatientId, Biomarker).

// D4: dispatcher announced by the centre for a call
+dispatcher_identity(ReqId, DispId)
<-  +dispatcher_of(ReqId, DispId).

+emergency_query(ReqId, DispId, QId, QType)
<-  !dialogue_answer(ReqId, DispId, QId, QType).

// Evaluated in this order; the first applicable plan answers.
// 1. not a call opened by this coordinator (or replaced by a later one)
+!dialogue_answer(ReqId, _, QId, QType)
:   not open_call(ReqId, _, _)
<-  !reply(ReqId, QId, QType, "refused", "unknown_request", "none", "dta").
// 2. not the dispatcher announced for that call
+!dialogue_answer(ReqId, DispId, QId, QType)
:   not dispatcher_of(ReqId, DispId)
<-  !reply(ReqId, QId, QType, "refused", "unverified_sender", "none", "dta").
// 3. query type not authorised (D2)
+!dialogue_answer(ReqId, _, QId, QType)
:   open_call(ReqId, PatientId, _) & not dialogue_allowed(QType) & proxy_speaker(PatientId, Sp)
<-  !reply(ReqId, QId, QType, "refused", "not_authorised", "none", Sp).
// 4. current value: latest reading of the biomarker of the call
+!dialogue_answer(ReqId, _, QId, current_value)
:   open_call(ReqId, PatientId, Biomarker) & latest_reading(Biomarker, Value, _)
    & proxy_speaker(PatientId, Sp)
<-  !two_decimals(Value, V);
    !reply(ReqId, QId, current_value, "answered", V, "latest_reading", Sp).
// 5. location: environment of that latest reading
+!dialogue_answer(ReqId, _, QId, location)
:   open_call(ReqId, PatientId, Biomarker) & latest_reading(Biomarker, _, Env)
    & proxy_speaker(PatientId, Sp)
<-  !reply(ReqId, QId, location, "answered", Env, "latest_reading", Sp).
// 6. previous episodes of this patient and biomarker (stored episodes)
+!dialogue_answer(ReqId, _, QId, previous_episodes)
:   open_call(ReqId, PatientId, Biomarker) & proxy_speaker(PatientId, Sp)
<-  !episode_summary(QId, PatientId, Biomarker);
    ?summary_result(QId, Summary);
    -summary_result(QId, Summary);
    if (Summary == none) {
        !reply(ReqId, QId, previous_episodes, "unknown", "no_data", "none", Sp)
    } else {
        !reply(ReqId, QId, previous_episodes, "answered", Summary, "history", Sp)
    }.
// 7. any other authorised query (consciousness, D3) or no reading: unknown
+!dialogue_answer(ReqId, _, QId, QType)
:   open_call(ReqId, PatientId, _) & proxy_speaker(PatientId, Sp)
<-  !reply(ReqId, QId, QType, "unknown", "no_data", "none", Sp).

-!dialogue_answer(ReqId, _, QId, QType)
<-  .print("[EMERG] ERROR: could not answer query ", QId, " (", QType, ") of request ", ReqId, ".").

+!reply(ReqId, QId, QType, Status, Value, Source, Speaker)
<-  .term2string(QType, QT);
    answer_query(ReqId, QId, QT, Status, Value, Source, Speaker)[artifact_name("emer_api"), wsp("wks")];
    .print("[EMERG] DIALOGUE query=", QId, " type=", QT, " request=", ReqId, " -> ",
           Status, " (", Value, ", source=", Source, ")").

// Leaves summary_result(QId, Summary): "total=<n>;improved=<n>;worsened=<n>;
// stable=<n>;unresolved=<n>", or none if the store cannot be read (the query is
// then answered as unknown).
+!episode_summary(QId, PatientId, Biomarker)
<-  .term2string(Biomarker, B);
    get_episode_summary(PatientId, B, Counts)[artifact_name("store"), wsp("wks")];
    .nth(0, Counts, T); .nth(1, Counts, I); .nth(2, Counts, W); .nth(3, Counts, S); .nth(4, Counts, U);
    .concat("total=", T, ";improved=", I, ";worsened=", W, ";stable=", S, ";unresolved=", U, Summary);
    +summary_result(QId, Summary).
-!episode_summary(QId, PatientId, Biomarker)
<-  .print("[EMERG] ERROR: could not read the episodes of ", PatientId, " for ", Biomarker,
           "; the query is answered as unknown.");
    +summary_result(QId, none).

// Value with two decimals, as text (e.g. 83 -> "83.00"); values are >= 0.
+!two_decimals(Value, Text)
<-  C = math.round(Value * 100);
    I = math.floor(C / 100);
    F = C - I * 100;
    if (F < 10) { .concat(I, ".0", F, Text) } else { .concat(I, ".", F, Text) }.

// =========================
// PERCEPTS FROM ARTIFACTS & AGENTS
// =========================

// Record observable property updates from HumanHistoryArtifact
+record(_, _, _, _, _, _) <- true.
-record(_, _, _, _, _, _) <- true.

// Non-controlled environment readings (for combined factors analysis)
+last_nonctrl_env(Type, Value, Precision)
<-  .print("[EMERG] Environmental data updated: ", Type, "=", Value).
-last_nonctrl_env(_, _, _) <- true.

+noncontrolled_env_reading(Type, Value, Precision, Timestamp)
:   Type == pollution | Type == air_quality_index
<-  -last_nonctrl_env(Type, _, _);           // replace only this Type (-+ would drop
    +last_nonctrl_env(Type, Value, Precision). // the first last_nonctrl_env/3 of any Type)
+noncontrolled_env_reading(_, _, _, _) <- true.  // Ignore temperature/humidity

// Moise catch-alls
+role_adopted(_, _) <- true.
+role_released(_, _) <- true.
+mission_adopted(_, _) <- true.
+obligation(_, _, _, _) <- true.
+permission(_, _, _, _) <- true.
+scheme_adopted(_) <- true.
-role_adopted(_, _) <- true.
-mission_adopted(_, _) <- true.
-obligation(_, _, _, _) <- true.

!start.
