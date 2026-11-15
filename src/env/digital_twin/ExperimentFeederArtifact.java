package digital_twin;

import cartago.Artifact;
import cartago.INTERNAL_OPERATION;
import cartago.OPERATION;
import cartago.OpFeedbackParam;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.logging.Logger;

/**
 * ExperimentFeederArtifact — TRL 4 Evaluation Infrastructure
 *
 * CArtAgO artifact that replays a pre-generated CSV of bio-realistic sensor
 * episodes into the JaCaMo artifact bus.  Designed to feed 1000 episodes to
 * the experiment_runner agent for F1-score evaluation.
 *
 * CSV format (dta_input.csv):
 *   episode,type,value,unit,precision,context,gt,gt_prob,severity
 *   0,hr,72.3,bpm,0.85,controlled,0,0.0412,0.0312
 *   1,spo2,96.2,pct,0.85,controlled,0,0.0280,0.0111
 *   ...
 *
 * Signals emitted (identical to EnvSensorArtifact):
 *   reading(type, value, precision, timestamp, "experiment")
 *
 * N&R PEAS role: Environment — feeds pre-defined task environment to the agent.
 */
public class ExperimentFeederArtifact extends Artifact {

    private static final Logger logger =
            Logger.getLogger(ExperimentFeederArtifact.class.getName());

    // Each row: [type, value, precision]
    private final List<double[]>  valueRows   = new ArrayList<>();
    private final List<String>    typeRows    = new ArrayList<>();
    private final List<String>    contextRows = new ArrayList<>();
    private final List<Integer>   gtRows      = new ArrayList<>();   // GT label from Option B severity model

    private int  totalEpisodes = 0;
    private int  replayIndex   = 0;           // used by pull-based get_next_episode
    private volatile boolean running = false;

    // -----------------------------------------------------------------
    // Lifecycle
    // -----------------------------------------------------------------

    void init(String csvPath) {
        loadCsv(csvPath);
        // Print directly to stderr so the message is visible even when
        // JaCaMo logging is redirected to the Swing MAS Console GUI.
        System.err.println("[ExperimentFeeder] Loaded " + totalEpisodes
                + " episodes from " + csvPath);
        System.err.flush();
    }

    // -----------------------------------------------------------------
    // Operations
    // -----------------------------------------------------------------

    /**
     * Replay all CSV episodes into the artifact bus.
     *
     * Delegates to do_replay() via execInternalOp() so that every signal()
     * call is made from within the artifact's own execution context —
     * required by CArtAgO to hold the artifact monitor lock.
     *
     * @param delayMs milliseconds to wait between episodes
     */
    @OPERATION
    void start_experiment(int delayMs) {
        if (running) {
            logger.warning("[ExperimentFeeder] Experiment already running — ignoring.");
            return;
        }
        running = true;
        logger.info(String.format(
                "[ExperimentFeeder] Starting replay of %d episodes (delay=%dms)...",
                totalEpisodes, delayMs));
        execInternalOp("do_replay", 0, delayMs);
    }

    /**
     * Internal operation: emit one episode's signal then queue the next.
     *
     * execInternalOp() posts to the artifact's own operation queue, so
     * signal() is always called under the artifact's monitor lock.
     * Thread.sleep() here blocks only the artifact's thread — acceptable
     * for a controlled experiment replay.
     */
    @INTERNAL_OPERATION
    void do_replay(int index, int delayMs) {
        if (index >= totalEpisodes) {
            signal("experiment_done", totalEpisodes);
            running = false;
            logger.info("[ExperimentFeeder] Replay complete.");
            return;
        }

        String type      = typeRows.get(index);
        double value     = valueRows.get(index)[0];
        double precision = valueRows.get(index)[1];
        // Context atom (controlled / noncontrolled) — CArtAgO converts Java String
        // to a Jason atom automatically; no quotes in the agent trigger.
        String context   = contextRows.get(index);
        long   now       = System.currentTimeMillis();

        // Signal identical to EnvSensorArtifact so monitoring plans fire
        signal("reading", type, value, precision, (double) now, context);

        // Progress: print to stderr with explicit flush every 10 episodes.
        // Uses println (not \r) so every line is visible in Gradle output.
        if (index == 0 || (index + 1) % 10 == 0 || index + 1 == totalEpisodes) {
            int pct    = (int) Math.round((index + 1) * 100.0 / totalEpisodes);
            int filled = pct / 5;
            String bar = "#".repeat(filled) + "-".repeat(20 - filled);
            System.err.println(String.format(
                    "[FEEDER] ep=%4d/%d  [%s]  %3d%%  type=%-5s  value=%.2f",
                    index + 1, totalEpisodes, bar, pct, type, value));
            System.err.flush();
        }

        if (delayMs > 0) {
            try { Thread.sleep(delayMs); }
            catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                running = false;
                return;
            }
        }

        execInternalOp("do_replay", index + 1, delayMs);
    }

    /** Returns the total number of episodes loaded from CSV. */
    @OPERATION
    void get_episode_count(OpFeedbackParam<Integer> count) {
        count.set(totalEpisodes);
    }

    /**
     * Pull-based episode delivery: agent calls this in a loop instead of
     * reacting to pushed signals.  Avoids Jason belief-update events and
     * the associated NPE in JaCaMo 1.3.0's reasoning cycle.
     *
     * Fails (via CArtAgO failed()) when all episodes have been consumed,
     * which causes the Jason plan to fail and triggers the -!run_loop handler.
     */
    @OPERATION
    void get_next_episode(OpFeedbackParam<String> outType,
                          OpFeedbackParam<Double> outValue,
                          OpFeedbackParam<Double> outPrecision,
                          OpFeedbackParam<String> outContext,
                          OpFeedbackParam<Double> outGt) {
        if (replayIndex >= totalEpisodes) {
            // Signal end-of-data to the Jason agent by failing the operation.
            // The -!run_loop handler will call .stopMAS.
            failed("experiment_complete", "All " + totalEpisodes + " episodes consumed");
            return;
        }

        String type      = typeRows.get(replayIndex);
        double value     = valueRows.get(replayIndex)[0];
        double precision = valueRows.get(replayIndex)[1];
        String context   = contextRows.get(replayIndex);
        double gt        = gtRows.get(replayIndex).doubleValue();

        outType.set(type);
        outValue.set(value);
        outPrecision.set(precision);
        outContext.set(context);
        outGt.set(gt);

        // Progress indicator every 100 episodes
        if (replayIndex == 0 || (replayIndex + 1) % 100 == 0 || replayIndex + 1 == totalEpisodes) {
            int pct = (int) Math.round((replayIndex + 1) * 100.0 / totalEpisodes);
            System.err.println(String.format("[FEEDER] ep=%4d/%d  %3d%%  type=%-5s  value=%.2f",
                    replayIndex + 1, totalEpisodes, pct, type, value));
            System.err.flush();
        }

        replayIndex++;
    }

    // -----------------------------------------------------------------
    // Internal helpers
    // -----------------------------------------------------------------

    private void loadCsv(String path) {
        try (BufferedReader br = new BufferedReader(new FileReader(path))) {
            String line = br.readLine(); // skip header
            if (line == null) {
                logger.warning("[ExperimentFeeder] CSV file is empty: " + path);
                return;
            }
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                String[] cols = line.split(",");
                if (cols.length < 5) {
                    logger.warning("[ExperimentFeeder] Skipping malformed row: " + line);
                    continue;
                }
                // cols: episode(0), type(1), value(2), unit(3), precision(4), context(5)[, gt(6), gt_prob(7), severity(8)]
                String type      = cols[1].trim();
                double value     = Double.parseDouble(cols[2].trim());
                double precision = Double.parseDouble(cols[4].trim());
                // context column (col 5) — defaults to "noncontrolled" if absent
                String context   = (cols.length >= 6 && !cols[5].trim().isEmpty())
                                   ? cols[5].trim() : "noncontrolled";
                // gt column (col 6) — GT label from Option B severity model; defaults to 0
                int gt           = (cols.length >= 7 && !cols[6].trim().isEmpty())
                                   ? Integer.parseInt(cols[6].trim()) : 0;
                typeRows.add(type);
                valueRows.add(new double[]{value, precision});
                contextRows.add(context);
                gtRows.add(gt);
                totalEpisodes++;
            }
        } catch (IOException e) {
            logger.severe("[ExperimentFeeder] Cannot read CSV: " + e.getMessage());
        } catch (NumberFormatException e) {
            logger.severe("[ExperimentFeeder] CSV parse error: " + e.getMessage());
        }
    }
}
