package digital_twin;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.logging.Logger;

import cartago.Artifact;
import cartago.OPERATION;
import cartago.ObsProperty;
import cartago.OpFeedbackParam;

/**
 * HumanHistoryArtifact
 *
 * Shared CArtAgO artifact acting as the authoritative consolidated store for
 * all patient sensor history. Two families of observable properties are exposed:
 *
 *   record(type, lastValue, mean, count, lastTs, lastEnvironment)
 *     Biomarker sensors (wearable): glucose | spo2 | hr
 *
 *   env_record(type, lastValue, lastTs, lastEnvironment)
 *     Environmental / home / non-controlled sensors:
 *       pm25 | humidity |
 *       temperature | co2 | noise | light | motion |
 *       pollution | humidity_outdoor | air_quality_index
 *
 * Operations:
 *   update_record(type, value, mean, count, ts, environment)
 *     — biomarker write; restricted to controlled_env_agent, non_controlled_env_agent
 *   update_env_record(type, value, ts, environment)
 *     — env/home/non-controlled write; same restriction
 *   get_environment_trend(type, lastN, out)
 *     — trend query for any tracked type
 *
 * Episode / learning operations (Russell & Norvig — learning agent architecture):
 *   store_episode(patientId, biomarker, value, environment, envStatus,
 *                 riskScore, riskLevel, action, ts, outId)
 *     — persist a new episode; restricted to emergency
 *   update_outcome(episodeId, outcome, outcomeTs)
 *     — record observed patient outcome for a past episode; restricted to emergency.
 *       "no_data" (acknowledged, nothing observed yet) never overwrites an observed
 *       outcome; fails if the episode does not exist.
 *   update_episode(episodeId, riskLevel, action)
 *     — correct the severity/action of an episode when the coordinator performed a
 *       further action after storing it (e.g. combined-factors escalation to 112)
 *   query_similar_cases(patientId, biomarker, value, environment, envStatus, lastN, out)
 *     — CBR lookup: the N most similar episodes of the SAME patient whose outcome was
 *       observed (improved | stable | worsened), sorted by similarity. Episodes are
 *       kept in memory only (lost on restart). Outcomes are observations after the
 *       triage, not evidence that the action caused them.
 *   get_action_stats(biomarker, action, out)
 *     — success rate [total, successes, rate] for a biomarker+action pair
 *   get_episode_summary(patientId, biomarker, out)
 *     — read only: [total, improved, worsened, stable, unresolved] of the stored
 *       episodes of that patient and biomarker (dialogue with the 112, phase M)
 */
public class HumanHistoryArtifact extends Artifact {

    private static final Logger logger =
            Logger.getLogger(HumanHistoryArtifact.class.getName());

    private static final int TREND_BUFFER_MAX = 20;
    private static final int LOG_HEADER_EVERY = 25;

    private static final Map<String, Set<String>> ALLOWED = Map.ofEntries(
            Map.entry("update_record",       Set.of("controlled_env_agent", "non_controlled_env_agent")),
            Map.entry("update_env_record",   Set.of("controlled_env_agent", "non_controlled_env_agent")),
            Map.entry("get_environment_trend", Set.of("environment_manager", "controlled_env_agent", "non_controlled_env_agent")),
            Map.entry("store_episode",       Set.of("emergency")),
            Map.entry("update_outcome",      Set.of("emergency")),
            Map.entry("update_episode",      Set.of("emergency")),
            Map.entry("query_similar_cases", Set.of("emergency", "controlled_env_agent", "non_controlled_env_agent")),
            Map.entry("get_action_stats",    Set.of("emergency", "controlled_env_agent", "non_controlled_env_agent")),
            Map.entry("get_episode_summary", Set.of("emergency", "controlled_env_agent", "non_controlled_env_agent"))
    );

    /** Biomarker types tracked with full statistics (mean, count). */
    private static final List<String> BIO_TYPES = List.of("glucose", "spo2", "hr");

    /** Environmental/home/non-controlled types tracked with last-value only. */
    private static final List<String> ENV_TYPES = List.of(
            // Controlled env (EnvSensorArtifact)
            "pm25", "humidity",
            // Home (HomeSensorArtifact)
            "temperature", "co2", "noise", "light", "motion",
            // Non-controlled (NonControlledEnvSensorArtifact)
            "pollution", "humidity_outdoor", "air_quality_index"
    );

    private final Map<String, Deque<Double>>  trendBuffer = new HashMap<>();
    private final Map<String, ObsProperty>    recordProps = new HashMap<>();
    private final Map<String, ObsProperty>    envProps    = new HashMap<>();
    private long recordLogCount = 0;
    private long envLogCount    = 0;

    // -----------------------------------------------------------------
    // Episode storage — learning fields
    // -----------------------------------------------------------------

    /** Outcomes observed by the post-alert follow-up; the only ones the CBR may use. */
    private static final Set<String> OBSERVED_OUTCOMES = Set.of("improved", "stable", "worsened");

    /** Maximum number of learning episodes to retain in memory (FIFO eviction). */
    private static final int MAX_EPISODES = 200;

    /**
     * Normalised value ranges per biomarker, used for episode similarity computation.
     * Value closeness = 1 − min(|v1−v2| / range, 1.0)
     */
    private static final Map<String, Double> VALUE_RANGE = Map.of(
            "glucose", 400.0,
            "spo2",     30.0,
            "hr",      150.0
    );

    /** In-memory episode log; oldest entry dropped when MAX_EPISODES is exceeded. */
    private final List<Episode> episodeStore   = new ArrayList<>();
    private long                episodeCounter = 0;

    /**
     * Immutable snapshot of one monitored episode: the situation at decision time
     * plus the triage action taken and the later-observed patient outcome.
     *
     * Fields:
     *   id          — unique episode identifier
     *   patientId   — patient identifier
     *   biomarker   — "glucose" | "spo2" | "hr"
     *   value       — reading value at decision time
     *   environment — "controlled" | "noncontrolled"
     *   envStatus   — "good" | "bad"
     *   riskScore   — computed risk score (0.0–1.0), NaN when the agent could not compute it
     *   riskLevel   — "critical" | "urgent" | "warning" | "monitor"
     *   action      — triage action: "call_112" | "call_doctor" | "notify_family" | "monitor"
     *   timestamp   — epoch ms at decision time
     *   outcome     — "improved" | "stable" | "worsened" | "false_alarm" | "no_data" | "pending"
     *   outcomeTs   — epoch ms when outcome was recorded (0 while pending)
     */
    static class Episode {
        final long   id;
        final String patientId;
        final String biomarker;
        final double value;
        final String environment;
        final String envStatus;
        final double riskScore;
        String riskLevel;
        String action;
        final double timestamp;
        String outcome   = "pending";
        double outcomeTs = 0.0;

        Episode(long id, String patientId, String biomarker, double value,
                String environment, String envStatus, double riskScore,
                String riskLevel, String action, double timestamp) {
            this.id          = id;
            this.patientId   = patientId;
            this.biomarker   = biomarker;
            this.value       = value;
            this.environment = environment;
            this.envStatus   = envStatus;
            this.riskScore   = riskScore;
            this.riskLevel   = riskLevel;
            this.action      = action;
            this.timestamp   = timestamp;
        }
    }

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    void init() {
        for (String type : BIO_TYPES) {
            ObsProperty p = defineObsProperty("record", type, 0.0, 0.0, 0.0, 0.0, "unknown");
            recordProps.put(type, p);
            trendBuffer.put(type, new ArrayDeque<>());
        }
        for (String type : ENV_TYPES) {
            ObsProperty p = defineObsProperty("env_record", type, 0.0, 0.0, "unknown");
            envProps.put(type, p);
            trendBuffer.put(type, new ArrayDeque<>());
        }
        logger.info("[HHA] Initialized. Biomarkers: " + BIO_TYPES
                + "  Env types: " + ENV_TYPES);
    }

    // -----------------------------------------------------------------
    // Operations — biomarker sensors
    // -----------------------------------------------------------------

    /**
     * Update the consolidated record for one biomarker type.
     *
     * @param type  "glucose" | "spo2" | "hr"
     * @param value last normalised value in canonical units
     * @param mean  running mean
     * @param count total reading count (double for Jason compatibility)
     * @param ts    epoch timestamp in ms (double for Jason compatibility)
    * @param environment   "controlled" | "noncontrolled" | "unknown"
     */
    @OPERATION
    void update_record(String type, double value, double mean,
                   double count, double ts, String environment) {

        ObsProperty p = recordProps.get(type);
        if (p == null) {
            failed("unknown_biomarker_type: " + type);
            return;
        }
        p.updateValues(type, value, mean, count, ts, environment);
        appendTrend(type, value);

        logRecordHeaderIfNeeded();

        logger.info(String.format(
            "[HHA] | update_record | type=%-18s | value=%8.2f | mean=%8.2f | n=%5.0f | environment=%-13s |",
                type, value, mean, count, environment));
    }

    // -----------------------------------------------------------------
    // Operations — environmental / home / non-controlled sensors
    // -----------------------------------------------------------------

    /**
     * Update the consolidated record for one environmental, home, or
     * non-controlled sensor type.
     *
     * @param type  sensor type (see ENV_TYPES list in class javadoc)
     * @param value normalised value in canonical units
     * @param ts    epoch timestamp in ms (double for Jason compatibility)
    * @param environment   "controlled" | "noncontrolled" | "unknown"
     */
    @OPERATION
    void update_env_record(String type, double value, double ts, String environment) {

        ObsProperty p = envProps.get(type);
        if (p == null) {
            failed("unknown_env_type: " + type);
            return;
        }
        p.updateValues(type, value, ts, environment);
        appendTrend(type, value);

        logEnvHeaderIfNeeded();

        logger.info(String.format(
            "[HHA] | update_env    | type=%-18s | value=%8.2f | environment=%-13s |",
                type, value, environment));
    }

    // -----------------------------------------------------------------
    // Operations — trend queries
    // -----------------------------------------------------------------

    /**
     * Return the last {@code lastN} values for any tracked sensor type as an
     * ordered array (oldest first).
     *
     * @param type  any biomarker or env type
     * @param lastN number of recent readings requested (capped at buffer size)
     * @param out   output parameter bound to the result array in the calling agent
     */
    @OPERATION
    void get_environment_trend(String type, int lastN, OpFeedbackParam<Object[]> out) {
        checkAccess("get_environment_trend");

        Deque<Double> buf = trendBuffer.getOrDefault(type, new ArrayDeque<>());
        List<Double> all  = new ArrayList<>(buf);
        int from = Math.max(0, all.size() - lastN);
        out.set(all.subList(from, all.size()).toArray(new Object[0]));
    }

    // -----------------------------------------------------------------
    // Operations — episode storage (learning)
    // -----------------------------------------------------------------

    /**
     * Store a new episode: the situation in which a triage action was taken.
     * Called by the emergency coordinator immediately after executing triage.
     * Outcome is initialised to "pending" and must be updated later via
     * {@link #update_outcome(double, String, double)}.
     *
     * @param patientId   patient identifier
     * @param biomarker   "glucose" | "spo2" | "hr"
     * @param value       reading value at decision time
     * @param environment "controlled" | "noncontrolled"
     * @param envStatus   "good" | "bad"
     * @param riskScore   computed risk score (0.0–1.0), or the atom {@code unavailable}
     *                    when the monitoring agent could not compute it (stored as NaN)
     * @param riskLevel   triage severity: "critical" | "urgent" | "warning" | "monitor"
     * @param action      action executed: "call_112" | "call_doctor" | "notify_family" | "monitor"
     * @param ts          epoch timestamp in ms at decision time
     * @param outId       output: assigned episode ID (double for Jason compat)
     */
    @OPERATION
    void store_episode(String patientId, String biomarker, double value,
                       String environment, String envStatus,
                       Object riskScore, String riskLevel, String action,
                       double ts, OpFeedbackParam<Object> outId) {
        checkAccess("store_episode");
        double risk = (riskScore instanceof Number) ? ((Number) riskScore).doubleValue() : Double.NaN;
        Episode ep = new Episode(episodeCounter++, patientId, biomarker, value,
                                 environment, envStatus, risk, riskLevel, action, ts);
        episodeStore.add(ep);
        if (episodeStore.size() > MAX_EPISODES) episodeStore.remove(0);
        outId.set((double) ep.id);
        logger.info(String.format(
            "[HHA] store_episode | id=%d | patient=%s | %s=%.1f | %s/%s | risk=%.3f(%s) | action=%s",
            ep.id, patientId, biomarker, value, environment, envStatus, risk, riskLevel, action));
    }

    /**
     * Record the observed outcome of a past episode.
     * Called by the emergency coordinator on receiving an acknowledgement or
     * after a follow-up reading confirms patient evolution.
     *
     * @param episodeId  ID returned by {@link #store_episode}
     * @param outcome    "improved" | "stable" | "worsened" | "false_alarm" | "no_data"
     * @param outcomeTs  epoch timestamp of the outcome observation
     */
    @OPERATION
    void update_outcome(double episodeId, String outcome, double outcomeTs) {
        checkAccess("update_outcome");
        Episode ep = findEpisode((long) episodeId);
        if (ep == null) {
            failed("episode_not_found: " + (long) episodeId);
            return;
        }
        if ("no_data".equals(outcome) && OBSERVED_OUTCOMES.contains(ep.outcome)) {
            logger.info(String.format("[HHA] update_outcome | id=%d | no_data ignored: outcome %s already observed",
                    ep.id, ep.outcome));
            return;
        }
        if (OBSERVED_OUTCOMES.contains(ep.outcome) && !ep.outcome.equals(outcome)) {
            logger.warning(String.format("[HHA] update_outcome | id=%d | observed outcome %s replaced by %s",
                    ep.id, ep.outcome, outcome));
        }
        ep.outcome   = outcome;
        ep.outcomeTs = outcomeTs;
        logger.info(String.format("[HHA] update_outcome | id=%d | outcome=%s", ep.id, outcome));
    }

    /**
     * Correct the severity and action of a stored episode, when the coordinator
     * performed a further action after storing it (combined-factors escalation).
     */
    @OPERATION
    void update_episode(double episodeId, String riskLevel, String action) {
        checkAccess("update_episode");
        Episode ep = findEpisode((long) episodeId);
        if (ep == null) {
            failed("episode_not_found: " + (long) episodeId);
            return;
        }
        ep.riskLevel = riskLevel;
        ep.action    = action;
        logger.info(String.format("[HHA] update_episode | id=%d | severity=%s | action=%s",
                ep.id, riskLevel, action));
    }

    private Episode findEpisode(long id) {
        for (Episode ep : episodeStore) {
            if (ep.id == id) return ep;
        }
        return null;
    }

    /**
     * Retrieve the {@code lastN} most similar episodes of the same patient for
     * case-based reasoning. Only episodes with an OBSERVED outcome (improved,
     * stable, worsened) are considered: "pending" and "no_data" (acknowledged but
     * not yet observed) say nothing about the evolution and must not enter the
     * denominator of the worsen rate.
     *
     * Similarity formula:
     *   0.70 × value_closeness  (1 − min(|v1−v2| / range, 1.0))
     *   0.15 × environment match (1.0 if same, 0.0 otherwise)
     *   0.15 × envStatus match   (1.0 if same, 0.0 otherwise)
     *
     * Each result element is an Object[] tuple: [episodeId, action, outcome, similarity, severity],
     * where severity is the triage level the episode was stored with (riskLevel).
     *
     * @param patientId   patient identifier (cases of other patients are ignored)
     * @param biomarker   biomarker type
     * @param value       current reading value
     * @param environment current environment
     * @param envStatus   current env quality
     * @param lastN       maximum number of results to return
     * @param out         output: array of [id, action, outcome, similarity, severity] tuples
     */
    @OPERATION
    void query_similar_cases(String patientId, String biomarker, double value,
                             String environment, String envStatus,
                             int lastN, OpFeedbackParam<Object[]> out) {
        checkAccess("query_similar_cases");
        double range = VALUE_RANGE.getOrDefault(biomarker, 100.0);
        List<Object[]> results = new ArrayList<>();
        for (Episode ep : episodeStore) {
            if (!ep.patientId.equals(patientId)) continue;
            if (!ep.biomarker.equals(biomarker)) continue;
            if (!OBSERVED_OUTCOMES.contains(ep.outcome)) continue;
            double valueClose  = 1.0 - Math.min(Math.abs(ep.value - value) / range, 1.0);
            double envMatch    = ep.environment.equals(environment) ? 1.0 : 0.0;
            double statusMatch = ep.envStatus.equals(envStatus)     ? 1.0 : 0.0;
            double similarity  = 0.70 * valueClose + 0.15 * envMatch + 0.15 * statusMatch;
            results.add(new Object[]{(double) ep.id, ep.action, ep.outcome, similarity, ep.riskLevel});
        }
        results.sort((a, b) -> Double.compare((double) b[3], (double) a[3]));
        int n = Math.min(lastN, results.size());
        out.set(results.subList(0, n).toArray(new Object[0]));
    }

    /**
     * Return aggregated success statistics for a given biomarker + triage action pair.
     * An episode is successful when its outcome is "improved" or "stable".
     * Returns {@code -1.0} as success rate when no resolved episodes exist yet.
     *
     * @param biomarker biomarker type
     * @param action    triage action ("call_112" | "call_doctor" | "notify_family" | "monitor")
     * @param out       output: [totalCount, successCount, successRate]
     */
    @OPERATION
    void get_action_stats(String biomarker, String action, OpFeedbackParam<Object[]> out) {
        checkAccess("get_action_stats");
        int total = 0, successes = 0;
        for (Episode ep : episodeStore) {
            if (!ep.biomarker.equals(biomarker)) continue;
            if (!ep.action.equals(action))       continue;
            if (!OBSERVED_OUTCOMES.contains(ep.outcome)) continue;
            total++;
            if ("improved".equals(ep.outcome) || "stable".equals(ep.outcome)) successes++;
        }
        double rate = total > 0 ? (double) successes / total : -1.0;
        out.set(new Object[]{(double) total, (double) successes, rate});
    }

    /**
     * Read-only count of the stored episodes of one patient and biomarker, for
     * the dialogue with the emergency centre: [total, improved, worsened, stable,
     * unresolved] (doubles). {@code unresolved} groups "pending" and "no_data".
     * An episode with any other outcome ("false_alarm", which no agent writes)
     * counts in {@code total} only. Only the episodes still in memory are counted
     * (MAX_EPISODES, FIFO). Nothing is modified.
     */
    @OPERATION
    void get_episode_summary(String patientId, String biomarker, OpFeedbackParam<Object[]> out) {
        checkAccess("get_episode_summary");
        int total = 0, improved = 0, worsened = 0, stable = 0, unresolved = 0;
        for (Episode ep : episodeStore) {
            if (!ep.patientId.equals(patientId)) continue;
            if (!ep.biomarker.equals(biomarker)) continue;
            total++;
            switch (ep.outcome) {
                case "improved": improved++;   break;
                case "worsened": worsened++;   break;
                case "stable":   stable++;     break;
                case "pending":
                case "no_data":  unresolved++; break;
                default:                       break;
            }
        }
        out.set(new Object[]{(double) total, (double) improved, (double) worsened,
                             (double) stable, (double) unresolved});
    }

    // -----------------------------------------------------------------
    // Internal helpers
    // -----------------------------------------------------------------

    private void appendTrend(String type, double value) {
        Deque<Double> buf = trendBuffer.computeIfAbsent(type, k -> new ArrayDeque<>());
        buf.addLast(value);
        if (buf.size() > TREND_BUFFER_MAX) buf.pollFirst();
    }

    private void checkAccess(String operation) {
        String caller = getCurrentOpAgentId().getAgentName();
        if (!ALLOWED.getOrDefault(operation, Set.of()).contains(caller)) {
            failed("access_denied: operation=" + operation + " caller=" + caller);
        }
    }

    private void logRecordHeaderIfNeeded() {
        if ((recordLogCount % LOG_HEADER_EVERY) == 0) {
            logger.info("[HHA] +--------------+--------------------+----------+----------+-------+-------------------+");
            logger.info("[HHA] | op           | type               | value    | mean     | n     | environment       |");
            logger.info("[HHA] +--------------+--------------------+----------+----------+-------+-------------------+");
        }
        recordLogCount++;
    }

    private void logEnvHeaderIfNeeded() {
        if ((envLogCount % LOG_HEADER_EVERY) == 0) {
            logger.info("[HHA] +--------------+--------------------+----------+-------------------+");
            logger.info("[HHA] | op           | type               | value    | environment       |");
            logger.info("[HHA] +--------------+--------------------+----------+-------------------+");
        }
        envLogCount++;
    }
}
