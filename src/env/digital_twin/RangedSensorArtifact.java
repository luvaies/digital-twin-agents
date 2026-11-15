package digital_twin;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

import cartago.Artifact;
import cartago.ObsProperty;
import jason.asSyntax.ASSyntax;

/**
 * RangedSensorArtifact
 *
 * Common sensor-availability machinery for the sensor artifacts
 * (EnvSensorArtifact, HomeSensorArtifact, NonControlledEnvSensorArtifact).
 *
 * Reception range. Each sensor either travels with the patient (the wearable:
 * always in range) or is installed in one environment (home sensors in
 * 'controlled', smart-city sensors in 'noncontrolled'). A sensor installed in
 * another environment than the patient's current one may keep emitting, but
 * its readings do not reach the patient's gateway: they are discarded here,
 * not signalled and not persisted.
 *
 * Status per sensor (observable property propName(type, status), atoms):
 *   out_of_range  installed in another environment than the current one
 *   waiting       in range, no reading yet since it came into range (or since start)
 *   active        a reading was received within the timeout
 *   lost          no reading for more than TIMEOUT_FACTOR x the expected send
 *                 period of that sensor (also when it never sent a first reading)
 * Signals: timeoutSignal(type) when a sensor becomes lost and, for the sensors
 * that declare it, prolongedSignal(type) once per loss when the sensor has
 * been silent for more than PROLONGED_FACTOR x its period.
 *
 * The timeout depends only on the sensor (its expected period), not on the
 * environment. Periods are configurable at run time (set_sensor_period).
 * The artifact only detects; what to do about a loss is decided by the agents.
 */
public abstract class RangedSensorArtifact extends Artifact {

    /** A sensor is lost after this many expected periods without a reading. */
    public static final int TIMEOUT_FACTOR = 3;
    /** A loss is prolonged after this many expected periods without a reading. */
    public static final int PROLONGED_FACTOR = 10;
    private static final long TICK_MS = 250L;

    private static final Logger logger = Logger.getLogger(RangedSensorArtifact.class.getName());

    private static final class Sensor {
        final String type;
        final String timeoutSignal;
        final String prolongedSignal;   // null: no prolonged-loss signal
        final String rangeEnv;          // null: always in range (travels with the patient)
        volatile long periodMs;
        volatile long last;
        volatile String status;
        volatile boolean prolongedSent;
        ObsProperty prop;

        Sensor(String type, String timeoutSignal, String prolongedSignal, String rangeEnv, long periodMs) {
            this.type = type;
            this.timeoutSignal = timeoutSignal;
            this.prolongedSignal = prolongedSignal;
            this.rangeEnv = rangeEnv;
            this.periodMs = periodMs;
        }
    }

    private final Map<String, Sensor> sensors = new ConcurrentHashMap<>();
    private volatile String currentEnvironment;
    private volatile Thread watchdog;

    /** Must be called from init() before any sensor is registered. */
    protected void initEnvironment(String environment) {
        currentEnvironment = environment;
    }

    protected String environment() {
        return currentEnvironment;
    }

    /** Must be called from init(). */
    protected void registerSensor(String type, String propName, String timeoutSignal,
                                  String prolongedSignal, String rangeEnv, long periodMs) {
        Sensor s = new Sensor(type, timeoutSignal, prolongedSignal, rangeEnv, periodMs);
        s.last = System.currentTimeMillis();
        s.status = inRange(s) ? "waiting" : "out_of_range";
        s.prop = defineObsProperty(propName, ASSyntax.createAtom(type), ASSyntax.createAtom(s.status));
        sensors.put(type, s);
    }

    private boolean inRange(Sensor s) {
        return s.rangeEnv == null || s.rangeEnv.equals(currentEnvironment);
    }

    /** True when the sensor is in reception range of the patient. */
    protected boolean isInRange(String type) {
        Sensor s = sensors.get(type);
        return s == null || inRange(s);
    }

    /**
     * Registers a valid reading. Must be called inside an operation.
     * @return false when the sensor is out of range: the reading was not received
     *         and must be neither signalled nor persisted.
     */
    protected boolean receive(String type) {
        Sensor s = sensors.get(type);
        if (s == null) return true;
        if (!inRange(s)) return false;
        s.last = System.currentTimeMillis();
        s.prolongedSent = false;
        setStatus(s, "active");
        return true;
    }

    /** Changes the patient's environment. Must be called inside an operation. */
    protected void applyEnvironment(String environment) {
        currentEnvironment = environment;
        long now = System.currentTimeMillis();
        for (Sensor s : sensors.values()) {
            if (!inRange(s)) {
                setStatus(s, "out_of_range");
            } else if ("out_of_range".equals(s.status)) {
                // Coming into range: earlier readings are not evidence that the
                // sensor works now; the timeout counts from this moment.
                s.last = now;
                s.prolongedSent = false;
                setStatus(s, "waiting");
            }
        }
    }

    /**
     * Sets the expected send period of one sensor type, or of all of them
     * with type "all". Must be called inside an operation.
     */
    protected void applyPeriod(String type, double periodMs) {
        if (!(periodMs > 0)) {
            failed("invalid_period: " + periodMs);
            return;
        }
        boolean found = false;
        long now = System.currentTimeMillis();
        for (Sensor s : sensors.values()) {
            if ("all".equals(type) || s.type.equals(type)) {
                s.periodMs = (long) periodMs;
                // A sensor still waiting for its first reading waits from the
                // moment its period is (re)configured.
                if ("waiting".equals(s.status)) s.last = now;
                found = true;
            }
        }
        if (!found) {
            failed("unknown_sensor_type: " + type);
        }
    }

    /** Must be called inside an operation or an external session. */
    private void setStatus(Sensor s, String newStatus) {
        if (newStatus.equals(s.status)) return;
        s.status = newStatus;
        s.prop.updateValues(ASSyntax.createAtom(s.type), ASSyntax.createAtom(newStatus));
    }

    protected void startWatchdog(String name) {
        Thread t = new Thread(() -> {
            while (!Thread.currentThread().isInterrupted()) {
                try {
                    Thread.sleep(TICK_MS);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    break;
                }
                for (Sensor s : sensors.values()) {
                    check(s);
                }
            }
        });
        t.setDaemon(true);
        t.setName(name);
        watchdog = t;
        t.start();
    }

    private boolean becomesLost(Sensor s, long now) {
        return ("waiting".equals(s.status) || "active".equals(s.status))
                && now - s.last > TIMEOUT_FACTOR * s.periodMs;
    }

    private boolean becomesProlonged(Sensor s, long now) {
        return "lost".equals(s.status) && s.prolongedSignal != null && !s.prolongedSent
                && now - s.last > PROLONGED_FACTOR * s.periodMs;
    }

    private void check(Sensor s) {
        long now = System.currentTimeMillis();
        if (!becomesLost(s, now) && !becomesProlonged(s, now)) return;
        boolean ok = false;
        try {
            beginExtSession();
            // Re-check inside the session: a reading or an environment change
            // may have happened meanwhile.
            long again = System.currentTimeMillis();
            if (becomesLost(s, again)) {
                setStatus(s, "lost");
                signal(s.timeoutSignal, ASSyntax.createAtom(s.type));
                logger.warning("[" + getId().getName() + "] Timeout for sensor " + s.type
                        + " (no reading for more than " + TIMEOUT_FACTOR + " x " + s.periodMs + " ms)");
            } else if (becomesProlonged(s, again)) {
                s.prolongedSent = true;
                signal(s.prolongedSignal, ASSyntax.createAtom(s.type));
                logger.warning("[" + getId().getName() + "] Prolonged loss of sensor " + s.type
                        + " (no reading for more than " + PROLONGED_FACTOR + " x " + s.periodMs + " ms)");
            }
            ok = true;
        } catch (Exception e) {
            logger.severe("[" + getId().getName() + "] Watchdog error for " + s.type + ": " + e.getMessage());
        } finally {
            if (ok) endExtSession(); else endExtSessionWithFailure();
        }
    }

    @Override
    protected void dispose() {
        Thread t = watchdog;
        if (t != null) t.interrupt();
    }
}
