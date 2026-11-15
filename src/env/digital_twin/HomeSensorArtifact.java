package digital_twin;

import java.util.HashMap;
import java.util.Map;
import java.util.logging.Logger;

import cartago.OPERATION;
import jason.asSyntax.ASSyntax;

/**
 * HomeSensorArtifact
 *
 * CArtAgO artifact for fixed smart-home sensors installed in the patient's
 * home (ambient assisted living, AAL context).
 *
 * These sensors complement the wearable biomarkers and basic env sensors
 * (PM2.5, humidity) already handled by EnvSensorArtifact.  They characterise
 * the domestic environment at a finer level (intended for fall detection,
 * activity inference and thermal/air-quality safety; only the last is used).
 *
 * Operation : push_home_reading(type, rawValue, unit, precision)
 * Signal    : home_reading(type, value, precision, timestamp)   (type is an atom)
 *
 * The sensors are installed at home: their readings are received only while
 * the patient is in the controlled environment; otherwise they are out of
 * reception range and discarded (see RangedSensorArtifact).
 * Observable property: home_sensor_status(type, out_of_range | waiting | active | lost)
 * Signal when a sensor becomes lost: home_sensor_timeout(type)
 * lost = no reading for more than 3 x the expected period (default 5 s).
 *
 * Use in decisions: temperature and co2 enter the home ambient status of the
 * controlled_env_agent (see THRESHOLDS.md); noise, light and motion are only
 * recorded in the history (fall detection / activity inference are not
 * implemented).
 *
 * Canonical units:
 *   temperature  -> °C
 *   co2          -> ppm
 *   noise        -> dB(A)
 *   light        -> lux
 *   motion       -> 0.0 (none) | 1.0 (detected)   [binary]
 */
public class HomeSensorArtifact extends RangedSensorArtifact {

    private static final Logger logger =
            Logger.getLogger(HomeSensorArtifact.class.getName());

    // -----------------------------------------------------------------
    // Normalisation tables
    // -----------------------------------------------------------------

    /** Conversion factors to canonical units.  Key: "type_unit" (lowercase). */
    private static final Map<String, Double>   NORM    = new HashMap<>();

    /** Valid physical ranges [min, max] in canonical units. */
    private static final Map<String, double[]> RANGES  = new HashMap<>();

    static {
        // Indoor temperature
        NORM.put("temperature_celsius", 1.0);
        NORM.put("temperature_c",       1.0);
        // Fahrenheit and Kelvin are handled explicitly in the operation

        // CO2 concentration
        NORM.put("co2_ppm", 1.0);

        // Noise level
        NORM.put("noise_db",  1.0);
        NORM.put("noise_dba", 1.0);

        // Illuminance
        NORM.put("light_lux", 1.0);

        // Motion (binary: 0 = no motion, 1 = motion detected)
        NORM.put("motion_bool",   1.0);
        NORM.put("motion_binary", 1.0);

        // Valid physical ranges
        RANGES.put("temperature", new double[]{ 5.0,  45.0});   // °C indoor
        RANGES.put("co2",         new double[]{300.0, 5000.0}); // ppm (300 = fresh air, >2500 = danger)
        RANGES.put("noise",       new double[]{ 0.0,  130.0}); // dB(A)
        RANGES.put("light",       new double[]{ 0.0, 100000.0}); // lux
        RANGES.put("motion",      new double[]{ 0.0,  1.0});   // binary
    }

    // -----------------------------------------------------------------
    // Runtime state
    // -----------------------------------------------------------------

    /** Default expected send period of the home sensors (ms). */
    private static final long DEFAULT_PERIOD_MS = 5_000L;

    private static final String[] SENSOR_TYPES =
            {"temperature", "co2", "noise", "light", "motion"};

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    void init() {
        initEnvironment("controlled");
        for (String type : SENSOR_TYPES) {
            registerSensor(type, "home_sensor_status", "home_sensor_timeout", null,
                    "controlled", DEFAULT_PERIOD_MS);
        }
        startWatchdog("HomeSensor-Watchdog");
        logger.info("[HomeSensor] Artifact initialised (temperature, CO2, noise, light, motion).");
    }

    /** Updates the patient's environment; home sensors are in range only in 'controlled'. */
    @OPERATION
    void set_environment(String environment) {
        applyEnvironment(environment);
        logger.info("[HomeSensor] Environment updated to: " + environment);
    }

    /** Sets the expected send period (ms) of a sensor type, or of all with "all". */
    @OPERATION
    void set_sensor_period(String type, double periodMs) {
        applyPeriod(type, periodMs);
    }

    // -----------------------------------------------------------------
    // Operations
    // -----------------------------------------------------------------

    /**
     * Receives a raw home sensor reading, normalises it and signals agents with
     * a home_reading percept.
     *
     * <p>Special unit handling:
     * <ul>
     *   <li>temperature: accepts "celsius"/"c", "fahrenheit"/"f", "kelvin"/"k"</li>
     * </ul>
     *
     * @param type      sensor type: "temperature" | "co2" | "noise" | "light" | "motion"
     * @param rawValue  raw sensor value
     * @param unit      unit string, e.g. "celsius", "ppm", "db", "lux", "binary"
     * @param precision declared sensor precision in [0,1]
     */
    @OPERATION
    void push_home_reading(String type, double rawValue, String unit, double precision) {

        // Temperature unit conversion (special cases not handled by static table)
        double valueInCanonical = rawValue;
        String resolvedUnit = unit.toLowerCase().replace("-", "_").replace(" ", "_");

        if ("temperature".equals(type)) {
            if ("fahrenheit".equals(resolvedUnit) || "f".equals(resolvedUnit)) {
                valueInCanonical = (rawValue - 32.0) * 5.0 / 9.0;
                resolvedUnit = "celsius";
            } else if ("kelvin".equals(resolvedUnit) || "k".equals(resolvedUnit)) {
                valueInCanonical = rawValue - 273.15;
                resolvedUnit = "celsius";
            }
        }

        String key = buildKey(type, resolvedUnit);
        Double factor = NORM.get(key);

        if (factor == null) {
            logger.warning("[HomeSensor] Unknown unit key '" + key
                    + "' for type '" + type + "'. Reading discarded.");
            return;
        }

        valueInCanonical = valueInCanonical * factor;

        if (!inRange(type, valueInCanonical)) {
            logger.warning("[HomeSensor] Value " + valueInCanonical
                    + " out of valid range for '" + type + "'. Reading discarded.");
            return;
        }

        if (precision < 0.0 || precision > 1.0) {
            logger.warning("[HomeSensor] Invalid precision " + precision
                    + " for '" + type + "'. Clamped to [0,1].");
            precision = Math.max(0.0, Math.min(1.0, precision));
        }

        if (!receive(type)) {
            logger.fine("[HomeSensor] " + type + " reading not received: home sensors out of range (environment "
                    + environment() + ").");
            return;
        }
        long ts = System.currentTimeMillis();

        signal("home_reading", ASSyntax.createAtom(type), valueInCanonical, precision, ts);
        logger.fine("[HomeSensor] home_reading(" + type + ", " + valueInCanonical
                + ", " + precision + ", " + ts + ")");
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

    private static boolean inRange(String type, double value) {
        double[] range = RANGES.get(type);
        if (range == null) return true;   // unknown type: pass through
        return value >= range[0] && value <= range[1];
    }
}
