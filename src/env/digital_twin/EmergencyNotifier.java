package digital_twin;

/**
 * EmergencyNotifier — interface for emergency escalation operations.
 *
 * <p>Defines the escalation operations used by the Digital-Twin Agent system.
 * The current implementation is {@link EmergencyAPIArtifact} (stub/simulation).
 * A production version would implement this interface with real REST/MQTT calls
 * to emergency dispatch services, telemedicine platforms, and family notification apps.
 *
 * <p>Common arguments:
 * <ul>
 *   <li>{@code patientId}   — patient identifier (from wearable/home sensor config)</li>
 *   <li>{@code biomarker}   — biomarker type that triggered the escalation (spo2/hr/glucose)</li>
 *   <li>{@code value}       — normalised biomarker reading at the time of the alert</li>
 *   <li>{@code context}     — monitoring context at alert time (controlled/noncontrolled)</li>
 *   <li>{@code confidence}  — combined sensor + environment confidence [0,1]</li>
 *   <li>{@code historyStr}  — recent reading history (JSON-like string for audit trail)</li>
 *   <li>{@code requestId}   — correlation id chosen by the caller; it is returned in the
 *       acknowledgement signal so the caller can match the ack to its request</li>
 * </ul>
 *
 * <p>Contract: an operation that returns normally means the request was handed to
 * the service. The acknowledgement signal ({@code emergency_ack}, {@code doctor_ack},
 * {@code family_ack}, each with {@code (biomarker, requestId)}) means the service
 * acknowledged it. Neither means that help reached the patient. An operation that
 * cannot hand over the request must fail.
 */
public interface EmergencyNotifier {

    /** CRITICAL escalation: contact emergency services (European emergency number 112). */
    void call_112(String patientId, String biomarker, double value,
                  String context, double confidence, String historyStr, String requestId);

    /** URGENT escalation: contact the patient's medical professional. */
    void call_doctor(String patientId, String biomarker, double value,
                     String context, double confidence, String historyStr, String requestId);

    /** WARNING escalation: notify family member or designated caregiver. */
    void notify_family(String patientId, String biomarker, double value,
                       String context, double confidence, String historyStr, String requestId);

    /**
     * Ask the family member or caregiver to check on the patient because a biomarker
     * sensor stopped reporting while an alert for it was open. Carries no measurement.
     */
    void request_sensor_check(String patientId, String biomarker, String context,
                              String requestId);

    /**
     * Dialogue (phase M): the caller presents itself as an automatic
     * representative ({@code proxyKind}) of {@code patientId}, before call_112.
     */
    void announce_proxy(String requestId, String proxyKind, String patientId);

    /**
     * Dialogue (phase M): answer to the question {@code queryId} of the
     * dispatcher on the call {@code requestId}. {@code status} is answered,
     * unknown or refused; {@code source} says where the value comes from.
     */
    void answer_query(String requestId, String queryId, String qtype, String status,
                      String value, String source, String speaker);
}
