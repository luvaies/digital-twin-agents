package digital_twin;

import java.util.HashMap;
import java.util.Map;
import java.util.logging.Logger;

import cartago.ArtifactId;
import cartago.OPERATION;
import cartago.ObsProperty;
import cartago.OperationException;
import jason.asSyntax.ASSyntax;

/**
 * EnvSensorArtifact
 *
 * CArtAgO artifact that consolidates readings from two sources:
 *
 *   1. Home ambient sensors (PM2.5, humidity), installed in the controlled
 *      environment (the patient's home)
 *      Operation : push_env_reading(type, rawValue, unit, precision)
 *      Signal    : env_reading(type, value, precision, timestamp)
 *      Received only while the patient is at home (environment 'controlled');
 *      otherwise the sensors are out of reception range and their readings are
 *      discarded (not signalled, not persisted).
 *
 *   2. Wearable / biomarker sensors (glucose, SpO2, HR), which travel with the
 *      patient: always in range, in both environments
 *      Operation : push_reading(type, rawValue, unit, precision, source)
 *      Signal    : reading(type, value, precision, timestamp, source)
 *      Every valid reading is persisted in HumanHistoryArtifact with the
 *      environment in which it was taken.
 *
 * Sensor availability (see RangedSensorArtifact; all terms are atoms):
 *   sensor_status(type, status)      biomarkers: glucose | spo2 | hr
 *   env_sensor_status(type, status)  home ambient: pm25 | humidity
 *   status = out_of_range | waiting | active | lost
 *   lost = no reading for more than 3 x the expected send period of the sensor
 *   (default 5 s, so 15 s), the same in both environments.
 *   Signals sensor_timeout(type) / env_sensor_timeout(type) when a sensor
 *   becomes lost, and sensor_loss_prolonged(type) once when a biomarker sensor
 *   has been silent for more than 10 x its period.
 *
 * Patient location (observable property, atoms):
 *   patient_environment(Env, Seq)  Env = controlled | noncontrolled, Seq = the
 *   transition number from environment_manager. Each monitoring agent is the
 *   active one exactly while Env is its own environment.
 *
 * Canonical units:
 *   pm25     -> µg/m³
 *   humidity -> % (0-100)
 *   glucose  -> mg/dL
 *   spo2     -> % (0-100)
 *   hr       -> bpm
 */
public class EnvSensorArtifact extends RangedSensorArtifact {

    private static final Logger logger =
            Logger.getLogger(EnvSensorArtifact.class.getName());

    // -----------------------------------------------------------------
    // Static normalisation tables — environmental sensors
    // -----------------------------------------------------------------

    private static final Map<String, Double>    ENV_NORM     = new HashMap<>();
    private static final Map<String, double[]>  ENV_RANGES   = new HashMap<>();

    static {
        // PM2.5
        ENV_NORM.put("pm25_ug_m3",    1.0);
        ENV_NORM.put("pm25_ug_m3_",   1.0);    // trailing underscore variant
        ENV_NORM.put("pm25_mg_m3",    1000.0);  // mg -> µg

        // Humidity
        ENV_NORM.put("humidity_pct",  1.0);
        ENV_NORM.put("humidity_%",    1.0);
        ENV_NORM.put("humidity_frac", 100.0);   // 0-1 fraction -> 0-100 %

        // Valid physical ranges (canonical units)
        ENV_RANGES.put("pm25",     new double[]{0.0,   1000.0});
        ENV_RANGES.put("humidity", new double[]{0.0,   100.0});
    }

    // -----------------------------------------------------------------
    // Static normalisation tables — wearable / biomarker sensors
    // -----------------------------------------------------------------

    private static final Map<String, Double>    BIO_NORM        = new HashMap<>();
    private static final Map<String, double[]>  BIO_RANGES      = new HashMap<>();
    private static final Map<String, Double>    SOURCE_RELIABILITY = new HashMap<>();

    static {
        // Glucose
        BIO_NORM.put("glucose_mg_dl",   1.0);
        BIO_NORM.put("glucose_mg_dl_",  1.0);    // trailing underscore variant
        BIO_NORM.put("glucose_mmol_l",  18.0182); // mmol/L -> mg/dL

        // SpO2
        BIO_NORM.put("spo2_pct",        1.0);
        BIO_NORM.put("spo2_%",          1.0);

        // Heart rate
        BIO_NORM.put("hr_bpm",          1.0);
        BIO_NORM.put("hr_hz",           60.0);   // Hz -> bpm

        // Physiological validity ranges (canonical units)
        BIO_RANGES.put("glucose", new double[]{20.0,  600.0});
        BIO_RANGES.put("spo2",    new double[]{50.0,  100.0});
        BIO_RANGES.put("hr",      new double[]{20.0,  300.0});

        // Source reliability multiplier applied to the declared precision
        SOURCE_RELIABILITY.put("glucometer", 1.00);
        SOURCE_RELIABILITY.put("cgm",        0.92);
        SOURCE_RELIABILITY.put("wearable",   0.85);
        SOURCE_RELIABILITY.put("manual",     0.75);
    }

    // -----------------------------------------------------------------
    // Runtime state
    // -----------------------------------------------------------------

    // Running statistics for biomarkers (tracked here so the store is updated
    // directly by the artifact, not by the agents).
    private final Map<String, Long>   bioCount  = new HashMap<>();
    private final Map<String, Double> bioMean   = new HashMap<>();

    /** Cached reference to the shared HumanHistoryArtifact. */
    private volatile ArtifactId storeArtId = null;

    /** patient_environment(Env, Seq): where the patient is (see set_patient_environment). */
    private ObsProperty patientEnvProp;

    /** Default expected send period of every sensor of this artifact (ms). */
    private static final long DEFAULT_PERIOD_MS = 5_000L;

    private static final String[] ENV_TYPES = {"pm25", "humidity"};
    private static final String[] BIO_TYPES = {"glucose", "spo2", "hr"};

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    void init() {
        initEnvironment("controlled");
        patientEnvProp = defineObsProperty("patient_environment",
                ASSyntax.createAtom("controlled"), 0);
        for (String type : ENV_TYPES) {
            registerSensor(type, "env_sensor_status", "env_sensor_timeout", null,
                    "controlled", DEFAULT_PERIOD_MS);
        }
        for (String type : BIO_TYPES) {
            registerSensor(type, "sensor_status", "sensor_timeout", "sensor_loss_prolonged",
                    null, DEFAULT_PERIOD_MS);
        }
        for (String type : BIO_TYPES) {
            bioCount.put(type, 0L);
            bioMean.put(type, 0.0);
        }
        startWatchdog("EnvSensor-Watchdog");
        logger.info("[EnvSensor] Artifact initialised (home ambient + wearable).");
    }

    // -----------------------------------------------------------------
    // Operations — environmental sensors
    // -----------------------------------------------------------------

    /**
     * Receives a raw controlled-environment sensor reading, normalises it and
     * signals agents with an env_reading percept.
     *
     * @param type      "pm25" | "humidity"
     * @param rawValue  raw sensor value
     * @param unit      unit string, e.g. "ug_m3", "mg_m3", "pct", "frac"
     * @param precision declared sensor precision in [0,1]
     */
    @OPERATION
    void push_env_reading(String type, double rawValue, String unit, double precision) {

        String key = buildKey(type, unit);
        Double factor = ENV_NORM.get(key);

        if (factor == null) {
            logger.warning("[EnvSensor] Unknown unit key '" + key
                    + "' for env type '" + type + "'. Reading discarded.");
            return;
        }

        double normalized = rawValue * factor;

        if (!inRange(ENV_RANGES, type, normalized)) {
            logger.warning("[EnvSensor] Value " + normalized
                    + " out of valid range for '" + type + "'. Reading discarded.");
            return;
        }

        if (!receive(type)) {
            logger.fine("[EnvSensor] " + type + " reading not received: home sensors out of range (environment "
                    + environment() + ").");
            return;
        }
        long ts = System.currentTimeMillis();

        signal("env_reading", ASSyntax.createAtom(type), normalized, precision, ts);
        persistEnv(type, normalized, ts);
        logger.fine("[EnvSensor] env_reading(" + type + ", " + normalized
                + ", " + precision + ", " + ts + ")");
    }

    // -----------------------------------------------------------------
    // Operations — wearable / biomarker sensors
    // -----------------------------------------------------------------

    /**
     * Receives a raw wearable biomarker reading, normalises it, adjusts precision
     * by source reliability and signals agents with a reading percept.
     *
     * @param type      "glucose" | "spo2" | "hr"
     * @param rawValue  raw sensor value
     * @param unit      unit string, e.g. "mg_dl", "mmol_l", "pct", "bpm", "hz"
     * @param precision declared sensor precision in [0,1]
     * @param source    "glucometer" | "cgm" | "wearable" | "manual"
     */
    @OPERATION
    void push_reading(String type, double rawValue, String unit,
                      double precision, String source) {

        String key = buildKey(type, unit);
        Double factor = BIO_NORM.get(key);

        if (factor == null) {
            logger.warning("[EnvSensor] Unknown unit key '" + key
                    + "' for biomarker '" + type + "'. Reading discarded.");
            return;
        }

        double normalized = rawValue * factor;

        if (!inRange(BIO_RANGES, type, normalized)) {
            logger.warning("[EnvSensor] Value " + normalized
                    + " out of physiological range for '" + type + "'. Reading discarded.");
            return;
        }

        double reliability    = SOURCE_RELIABILITY.getOrDefault(source, 0.80);
        double finalPrecision = Math.min(1.0, precision * reliability);

        receive(type);   // the wearable is always in range
        long ts = System.currentTimeMillis();

        signal("reading", ASSyntax.createAtom(type), normalized, finalPrecision, ts, ASSyntax.createAtom(source));
        // Update running statistics and persist to HumanHistoryArtifact
        long   n = bioCount.merge(type, 1L, Long::sum);
        double m = bioMean.compute(type, (k, prev) -> prev + (normalized - prev) / n);
        persistBiomarker(type, normalized, m, n, ts);
        logger.fine("[EnvSensor] reading(" + type + ", " + normalized
                + ", " + finalPrecision + ", " + ts + ", " + source + ")");
    }

    // -----------------------------------------------------------------
    // Operations — context
    // -----------------------------------------------------------------

    /**
     * Updates the patient's environment (controlled / noncontrolled). The home
     * ambient sensors are in range only in 'controlled'.
     *
     * @param environment "controlled" | "noncontrolled"
     */
    @OPERATION
    void set_environment(String environment) {
        applyEnvironment(environment);
        patientEnvProp.updateValue(0, ASSyntax.createAtom(environment));
        logger.info("[EnvSensor] Environment updated to: " + environment);
    }

    /**
     * Records where the patient is, with the number of the transition that put
     * the patient there. Published as patient_environment(Env, Seq): the single
     * source of truth from which each monitoring agent perceives whether it is
     * the active one (the decision of what to do stays in the agents).
     *
     * @param environment "controlled" | "noncontrolled"
     * @param seq         transition number assigned by environment_manager
     */
    @OPERATION
    void set_patient_environment(String environment, int seq) {
        applyEnvironment(environment);
        patientEnvProp.updateValues(ASSyntax.createAtom(environment), seq);
        logger.info("[EnvSensor] Patient environment: " + environment + " (transition " + seq + ")");
    }

    /**
     * Sets the expected send period (ms) of a sensor type, or of all with "all".
     * The sensor is lost after 3 periods without a reading.
     */
    @OPERATION
    void set_sensor_period(String type, double periodMs) {
        applyPeriod(type, periodMs);
    }

    // -----------------------------------------------------------------
    // Store persistence helpers
    // -----------------------------------------------------------------

    private void persistBiomarker(String type, double value, double mean, long count, long ts) {
        ArtifactId sid = getStoreArtId();
        if (sid == null) return;
        try {
            execLinkedOp(sid, "update_record",
                    type, value, mean, (double) count, (double) ts, environment());
        } catch (OperationException e) {
            logger.warning("[EnvSensor] Could not persist biomarker " + type + ": " + e.getMessage());
        }
    }

    private void persistEnv(String type, double value, long ts) {
        ArtifactId sid = getStoreArtId();
        if (sid == null) return;
        try {
            execLinkedOp(sid, "update_env_record",
                    type, value, (double) ts, environment());
        } catch (Exception e) {
            logger.warning("[EnvSensor] Could not persist env sensor " + type + ": " + e.getMessage());
        }
    }

    private synchronized ArtifactId getStoreArtId() {
        // Double-checked locking: volatile field + synchronized block avoids
        // acquiring the lock on every call once storeArtId is initialised.
        ArtifactId id = storeArtId;
        if (id == null) {
            try {
                storeArtId = id = lookupArtifact("store");
            } catch (Exception e) {
                logger.warning("[EnvSensor] Store artifact not found: " + e.getMessage());
            }
        }
        return id;
    }

    // -----------------------------------------------------------------
    // Helpers
    // -----------------------------------------------------------------

    private static String buildKey(String type, String unit) {
        return (type + "_" + unit).toLowerCase()
                .replace("/", "_")
                .replace("-", "_")
                .replace(" ", "_");
    }

    private static boolean inRange(Map<String, double[]> ranges, String type, double value) {
        double[] range = ranges.get(type);
        if (range == null) return true;   // unknown type: pass through
        return value >= range[0] && value <= range[1];
    }
}
