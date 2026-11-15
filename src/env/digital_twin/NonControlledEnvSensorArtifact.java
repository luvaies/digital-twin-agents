package digital_twin;

import java.util.Map;
import java.util.logging.Logger;

import cartago.OPERATION;
import jason.asSyntax.ASSyntax;

/**
 * NonControlledEnvSensorArtifact
 *
 * CArtAgO artifact for environmental sensors in NON-CONTROLLED environments
 * (outdoors, public spaces, moving contexts).
 *
 * Characteristics:
 * - Lower precision: 0.60-0.75 (vs 0.90-0.98 in controlled)
 * - Lower update frequency: every 15 seconds (vs 5s in controlled)
 * - Lower base confidence: 0.70 (vs 0.95 in controlled)
 * - Additional sensors: outdoor pollution, temperature, humidity, air quality
 *
 * European Standards:
 * - Temperature: Spring range 5-25°C (European temperate climate)
 * - Pollution: PM2.5 in µg/m³ (European Air Quality Directive 2008/50/EC)
 * - Air Quality Index: 0-500 scale. NOTE: the categories used in the agents
 *   (0-50 good, 51-100 moderate, 101+ poor) are those of the US EPA AQI, not
 *   of the European Air Quality Index (see THRESHOLDS.md).
 *
 * Canonical units:
 *   pollution (PM2.5)      -> µg/m³ (0-500 range)
 *   temperature            -> °C (Celsius, 5-25°C spring range)
 *   humidity_outdoor       -> % (0-100)
 *   air_quality_index      -> AQI (0-500, European scale)
 *
 * Signals:
 *   noncontrolled_env_reading(type, value, precision, timestamp)
 *     - Sent to monitoring agents when context is 'noncontrolled'
 *   noncontrolled_sensor_timeout(type)
 *     - A sensor became lost (see below)
 *
 * Observable property (atoms):
 *   noncontrolled_sensor_status(type, status)
 *     status = out_of_range  the patient is not in the non-controlled environment:
 *                            the smart-city sensors may keep emitting but their
 *                            readings do not reach the patient (discarded)
 *            | waiting       in range, no reading yet since the environment was entered
 *            | active        a reading was received within the timeout
 *            | lost          no reading for more than 3 x the expected period
 *                            (default 15 s, so 45 s) since the last reading or
 *                            since the environment was entered
 *   Consumers must not use a stored outdoor value while its sensor is not active.
 *   See RangedSensorArtifact.
 */
public class NonControlledEnvSensorArtifact extends RangedSensorArtifact {

    private static final Logger logger =
            Logger.getLogger(NonControlledEnvSensorArtifact.class.getName());

    /** Default expected send period of the smart-city sensors (ms). */
    private static final long DEFAULT_PERIOD_MS = 15_000L;

    // Sensor types for non-controlled environments
    private static final String[] SENSOR_TYPES = {
            "pollution",          // PM2.5 concentration (µg/m³)
            "temperature",        // Outdoor temperature (°C)
            "humidity_outdoor",   // Outdoor humidity (%)
            "air_quality_index"   // European AQI (0-500)
    };

    // Normalisation rules: Map<"type_unit", conversionFactor>
    // European pollution standards (µg/m³)
    private static final Map<String, Double> NORMALISATION = Map.ofEntries(
            // Pollution (PM2.5) - European standard µg/m³
            Map.entry("pollution_ug_m3", 1.0),
            Map.entry("pollution_mg_m3", 1000.0),
            // No "ppm" entry: PM2.5 is a mass concentration; a volume mixing
            // ratio (ppm) cannot be converted to µg/m³ with a constant factor.

            // Temperature - Celsius (European standard)
            Map.entry("temperature_celsius", 1.0),
            Map.entry("temperature_c", 1.0),

            // Humidity outdoor - percentage
            Map.entry("humidity_outdoor_pct", 1.0),
            Map.entry("humidity_outdoor_frac", 100.0),

            // Air Quality Index - European scale (0-500)
            Map.entry("air_quality_index_aqi", 1.0),
            Map.entry("air_quality_index_eaqi", 1.0)
    );

    // Physical range validation (European context)
    private static final Map<String, double[]> VALID_RANGES = Map.of(
            "pollution",          new double[]{0.0, 500.0},    // µg/m³ PM2.5
            "temperature",        new double[]{-20.0, 50.0},   // °C physical outdoor range
            "humidity_outdoor",   new double[]{0.0, 100.0},    // %
            "air_quality_index",  new double[]{0.0, 500.0}     // European AQI
    );

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    void init() {
        // Unknown until environment_manager sets it: out of range until then.
        initEnvironment("unknown");
        for (String type : SENSOR_TYPES) {
            registerSensor(type, "noncontrolled_sensor_status", "noncontrolled_sensor_timeout", null,
                    "noncontrolled", DEFAULT_PERIOD_MS);
        }
        startWatchdog("NonCtrlEnvSensor-Watchdog");
        logger.info("[NonCtrlEnvSensor] Artifact initialised (15 s expected period, timeout 3 periods).");
    }

    // -----------------------------------------------------------------
    // Operations
    // -----------------------------------------------------------------

    /**
     * Receives a raw environmental sensor reading from non-controlled environment,
     * normalises it and signals the monitoring agents.
     *
     * European Standards:
     * - Pollution: PM2.5 in µg/m³ (Directive 2008/50/EC)
     * - Temperature: Celsius (5-25°C spring range)
     * - Air Quality: European AQI scale (0-500)
     *
     * @param type      sensor type: "pollution", "temperature", "humidity_outdoor", "air_quality_index"
     * @param rawValue  raw sensor value
     * @param unit      unit string, e.g. "ug_m3", "celsius", "pct", "aqi"
     * @param precision declared sensor precision in [0,1] (degraded: 0.60-0.75)
     */
    @OPERATION
    void push_noncontrolled_env_reading(String type, double rawValue, String unit, double precision) {

        // Out of reception range: the patient is not in the non-controlled environment
        if (!isInRange(type)) {
            logger.fine("[NonCtrlEnvSensor] " + type + " reading not received: out of range (environment "
                    + environment() + ")");
            return;
        }

        String key = buildKey(type, unit);
        
        // Handle special temperature conversions
        double valueInStandardUnit = rawValue;
        if (type.equals("temperature")) {
            if (unit.equals("fahrenheit") || unit.equals("f")) {
                valueInStandardUnit = (rawValue - 32.0) * 5.0 / 9.0;
                key = "temperature_celsius";
            } else if (unit.equals("kelvin") || unit.equals("k")) {
                valueInStandardUnit = rawValue - 273.15;
                key = "temperature_celsius";
            }
        }
        
        Double factor = NORMALISATION.get(key);

        if (factor == null) {
            logger.warning("[NonCtrlEnvSensor] Unknown unit key '" + key
                    + "' for type=" + type + " unit=" + unit + ". Reading discarded.");
            return;
        }

        double normalized = valueInStandardUnit * factor;

        // Validate physical range (European context)
        double[] range = VALID_RANGES.get(type);
        if (range != null && (normalized < range[0] || normalized > range[1])) {
            logger.warning("[NonCtrlEnvSensor] Value " + normalized
                    + " out of valid range [" + range[0] + ", " + range[1]
                    + "] for '" + type + "'. Reading discarded.");
            return;
        }

        receive(type);
        long now = System.currentTimeMillis();

        // Degrade precision for non-controlled environment (0.60-0.75 range)
        double degradedPrecision = Math.min(precision * 0.75, 0.75);

        // Signal monitoring agents with noncontrolled_env_reading percept
        signal("noncontrolled_env_reading", ASSyntax.createAtom(type), normalized, degradedPrecision, (double) now);

        logger.info(String.format(
                "[NonCtrlEnvSensor] UPDATE %-20s value=%7.2f precision=%.2f (degraded from %.2f)",
                type, normalized, degradedPrecision, precision));
    }

    /**
     * Updates the patient's environment. The smart-city sensors are in range
     * only in 'noncontrolled'.
     * @param environment context label (controlled | noncontrolled)
     */
    @OPERATION
    void set_environment(String environment) {
        applyEnvironment(environment);
        logger.info("[NonCtrlEnvSensor] Environment updated to: " + environment
                + " (sensors " + ("noncontrolled".equals(environment) ? "IN" : "OUT OF") + " range)");
    }

    /** Sets the expected send period (ms) of a sensor type, or of all with "all". */
    @OPERATION
    void set_sensor_period(String type, double periodMs) {
        applyPeriod(type, periodMs);
    }

    private String buildKey(String type, String unit) {
        return type + "_" + unit.toLowerCase().replace("/", "_");
    }
}
