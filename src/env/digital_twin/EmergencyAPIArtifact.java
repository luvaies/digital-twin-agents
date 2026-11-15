package digital_twin;

import java.util.ArrayList;
import java.util.List;
import java.util.logging.Logger;
import java.util.regex.Pattern;

import cartago.Artifact;
import cartago.OPERATION;
import cartago.OpFeedbackParam;
import jason.asSyntax.ASSyntax;

/**
 * EmergencyAPIArtifact
 *
 * CArtAgO artifact for emergency triage and escalation.
 * Supports multiple levels of intervention:
 * - call_112: Emergency services (critical/life-threatening)
 * - call_doctor: Medical professional contact (urgent)
 * - notify_family: Family/caregiver notification (warning)
 *
 * Intended to be replaced by a real REST/MQTT integration in future versions.
 *
 * STUB: every operation logs the request and immediately signals an
 * acknowledgement with the caller's request id. No message leaves the process,
 * so an acknowledgement here is not evidence that any service was contacted.
 *
 * Closed dialogue with the emergency centre (phase M, stub only): the
 * coordinator announces itself as an automatic representative
 * (announce_proxy) before call_112; call_112 then gives the call a
 * deterministic dispatcher id (dispatcher_1, dispatcher_2, ... in call order)
 * and signals dispatcher_identity(RequestId, DispatcherId) after emergency_ack.
 * The scenario script plays the dispatcher (dispatcher_query*), whose questions
 * reach the coordinator as emergency_query(RequestId, DispatcherId, QueryId,
 * QType); the coordinator answers with answer_query. The artifact decides
 * nothing: it checks the format, logs and signals. The dispatcher id is a
 * correlation, not an authentication.
 */
public class EmergencyAPIArtifact extends Artifact implements EmergencyNotifier {

    private static final Logger logger =
            Logger.getLogger(EmergencyAPIArtifact.class.getName());

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    /** Query types are passed to the agents as atoms: lowercase identifier only. */
    private static final Pattern QTYPE_FORMAT = Pattern.compile("[a-z][a-zA-Z0-9_]*");

    private int    dispatcherCounter = 0;
    private int    queryCounter      = 0;
    private String lastRequestId     = null;
    private String lastDispatcherId  = null;
    /** Answers heard by the simulated emergency centre, in arrival order (stub inspection). */
    private final List<Object[]> answers = new ArrayList<>();

    void init() {
        logger.info("[EmergencyAPI] Artifact initialised.");
    }

    // -----------------------------------------------------------------
    // Operations callable by agents
    // -----------------------------------------------------------------

    /**
     * CRITICAL: Simulates a call to the emergency services (112).
     * Signals emergency_ack back to the emergency_coordinator.
     *
     * @param patientId   patient identifier
     * @param biomarker   biomarker type that triggered the alert
     * @param value       normalised biomarker value
     * @param context     current context (controlled / noncontrolled)
     * @param confidence  combined confidence factor [0,1]
     * @param historyStr  JSON-like string representation of the reading history
     * @param requestId   correlation id, returned in the acknowledgement signal
     */
    @OPERATION
    public void call_112(String patientId, String biomarker, double value,
                        String context, double confidence, String historyStr,
                        String requestId) {

        // Emergency events are expected normal operation — use warning, not severe.
        logger.warning(String.format(
                "[EmergencyAPI] CRITICAL - 112 CALL\n" +
                "  Patient: %s\n" +
                "  Biomarker: %s = %.2f\n" +
                "  Environment: %s\n" +
                "  Confidence: %.2f\n" +
                "  History: %s",
                patientId, biomarker, value, context, confidence, historyStr));

        // Simulate emergency dispatch
        logger.info("[EmergencyAPI] 🚑 Emergency services dispatched for " + biomarker);

        // Signal acknowledgement
        signal("emergency_ack", ASSyntax.createAtom(biomarker), requestId);

        // Dialogue (phase M): the simulated centre identifies the dispatcher of this call
        dispatcherCounter++;
        lastRequestId    = requestId;
        lastDispatcherId = "dispatcher_" + dispatcherCounter;
        logger.info("[EmergencyAPI] DISPATCHER | request=" + requestId + " | dispatcher=" + lastDispatcherId);
        signal("dispatcher_identity", requestId, lastDispatcherId);
    }

    /**
     * URGENT: Contact medical professional (doctor, clinic).
     * Signals doctor_ack back to the emergency_coordinator.
     *
     * @param patientId   patient identifier
     * @param biomarker   biomarker type that triggered the alert
     * @param value       normalised biomarker value
     * @param context     current context (controlled / noncontrolled)
     * @param confidence  combined confidence factor [0,1]
     * @param historyStr  JSON-like string representation of the reading history
     * @param requestId   correlation id, returned in the acknowledgement signal
     */
    @OPERATION
    public void call_doctor(String patientId, String biomarker, double value,
                            String context, double confidence, String historyStr,
                        String requestId) {

        logger.warning(String.format(
                "[EmergencyAPI] ⚠️  URGENT - MEDICAL CONTACT\n" +
                "  Patient: %s\n" +
                "  Biomarker: %s = %.2f\n" +
                "  Environment: %s\n" +
                "  Confidence: %.2f\n" +
                "  Recommendation: Medical evaluation advised\n" +
                "  History: %s",
                patientId, biomarker, value, context, confidence, historyStr));

        // Simulate doctor notification (SMS, app notification, phone call)
        logger.info("[EmergencyAPI] 📞 Medical professional notified for " + biomarker);

        // Signal acknowledgement
        signal("doctor_ack", ASSyntax.createAtom(biomarker), requestId);
    }

    /**
     * WARNING: Notify family member or caregiver.
     * Signals family_ack back to the emergency_coordinator.
     *
     * @param patientId   patient identifier
     * @param biomarker   biomarker type that triggered the alert
     * @param value       normalised biomarker value
     * @param context     current context (controlled / noncontrolled)
     * @param confidence  combined confidence factor [0,1]
     * @param historyStr  JSON-like string representation of the reading history
     * @param requestId   correlation id, returned in the acknowledgement signal
     */
    @OPERATION
    public void notify_family(String patientId, String biomarker, double value,
                              String context, double confidence, String historyStr,
                        String requestId) {

        logger.info(String.format(
                "[EmergencyAPI] ℹ️  WARNING - FAMILY NOTIFICATION\n" +
                "  Patient: %s\n" +
                "  Biomarker: %s = %.2f\n" +
                "  Environment: %s\n" +
                "  Confidence: %.2f\n" +
                "  Action: Monitor patient, check-in recommended\n" +
                "  History: %s",
                patientId, biomarker, value, context, confidence, historyStr));

        // Simulate family notification (SMS, app push, email)
        logger.info("[EmergencyAPI] 📱 Family/caregiver notified for " + biomarker);

        // Signal acknowledgement
        signal("family_ack", ASSyntax.createAtom(biomarker), requestId);
    }

    /**
     * Sensor loss during an open alert: ask the family/caregiver to check on the
     * patient. No measurement is sent, because there is none.
     * Signals family_ack(biomarker, requestId).
     */
    @OPERATION
    public void request_sensor_check(String patientId, String biomarker, String context,
                                     String requestId) {
        logger.warning(String.format(
                "[EmergencyAPI] SENSOR LOSS - CHECK REQUEST\n" +
                "  Patient: %s\n" +
                "  Biomarker sensor without data: %s\n" +
                "  Environment: %s\n" +
                "  Action: check on the patient and the device",
                patientId, biomarker, context));
        logger.info("[EmergencyAPI] 📱 Family/caregiver asked to check patient (sensor loss) for " + biomarker);
        signal("family_ack", ASSyntax.createAtom(biomarker), requestId);
    }

    // -----------------------------------------------------------------
    // Closed dialogue with the emergency centre (phase M, stub)
    // -----------------------------------------------------------------

    /**
     * The coordinator presents itself as an automatic representative of the
     * patient, before call_112. Logs only.
     */
    @OPERATION
    public void announce_proxy(String requestId, String proxyKind, String patientId) {
        logger.info("[EmergencyAPI] CALLER | request=" + requestId + " | kind=" + proxyKind
                + " | on_behalf_of=" + patientId);
    }

    /**
     * Dispatcher question about the last 112 call (scenario script). Signals
     * emergency_query(RequestId, DispatcherId, QueryId, QType); without any 112
     * call the query is dropped (logged, not signalled).
     */
    @OPERATION
    public void dispatcher_query(String qtype) {
        if (lastRequestId == null) {
            logger.info("[EmergencyAPI] QUERY DROPPED | reason=no_call | type=" + qtype);
            return;
        }
        emitQuery(lastRequestId, lastDispatcherId, qtype);
    }

    /** Same, with the request and dispatcher ids given by the script (foreign queries). */
    @OPERATION
    public void dispatcher_query_as(String requestId, String dispatcherId, String qtype) {
        emitQuery(requestId, dispatcherId, qtype);
    }

    /** Same, for the last 112 call but from the fixed dispatcher id dispatcher_x. */
    @OPERATION
    public void dispatcher_query_wrong_dispatcher(String qtype) {
        if (lastRequestId == null) {
            logger.info("[EmergencyAPI] QUERY DROPPED | reason=no_call | type=" + qtype);
            return;
        }
        emitQuery(lastRequestId, "dispatcher_x", qtype);
    }

    private void emitQuery(String requestId, String dispatcherId, String qtype) {
        if (qtype == null || !QTYPE_FORMAT.matcher(qtype).matches()) {
            logger.info("[EmergencyAPI] QUERY DROPPED | reason=bad_format | type=" + qtype);
            return;
        }
        queryCounter++;
        String queryId = "q" + queryCounter;
        logger.info("[EmergencyAPI] QUERY | request=" + requestId + " | dispatcher=" + dispatcherId
                + " | query=" + queryId + " | type=" + qtype);
        signal("emergency_query", requestId, dispatcherId, queryId, ASSyntax.createAtom(qtype));
    }

    /**
     * Answer of the coordinator to a dispatcher question. Logs one line and
     * keeps it for stub inspection; signals nothing. Fails if a field would break
     * the line format (non-ASCII, line break or '|').
     */
    @OPERATION
    public void answer_query(String requestId, String queryId, String qtype, String status,
                             String value, String source, String speaker) {
        for (String f : new String[]{requestId, queryId, qtype, status, value, source, speaker}) {
            if (f == null || !f.chars().allMatch(c -> c >= 0x20 && c < 0x7f && c != '|')) {
                failed("bad_format: answer field " + f);
                return;
            }
        }
        answers.add(new Object[]{requestId, queryId, qtype, status, value, source, speaker});
        logger.info("[EmergencyAPI] ANSWER | request=" + requestId + " | query=" + queryId
                + " | type=" + qtype + " | status=" + status + " | value=" + value
                + " | source=" + source + " | speaker=" + speaker);
    }

    /**
     * Stub inspection (tests only): the answers heard so far, oldest first, each
     * [requestId, queryId, qtype, status, value, source, speaker]. No agent of the
     * system uses it.
     */
    @OPERATION
    public void get_answers(OpFeedbackParam<Object[]> out) {
        out.set(answers.toArray(new Object[0]));
    }
}
