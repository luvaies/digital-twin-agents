package digital_twin;

import jason.asSemantics.DefaultInternalAction;
import jason.asSemantics.TransitionSystem;
import jason.asSemantics.Unifier;
import jason.asSyntax.NumberTerm;
import jason.asSyntax.Term;

import java.io.File;
import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.util.Locale;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Custom Jason internal action for experimental CSV logging (TRL 4).
 *
 * <p><strong>NAMING CONSTRAINT</strong>: This class MUST remain named {@code log_csv} (snake_case).
 * Jason maps internal action names to class names directly:
 * {@code digital_twin.log_csv} in an ASL file resolves to this class.
 * Renaming to {@code LogCsv} would silently break all ASL call sites.
 *
 * Usage in ASL rules:
 *   digital_twin.log_csv(Episode, Event, Type, Value, RiskScore, Context)
 *
 * Output file: experiment_log.csv (appended, created on first call)
 * Columns: episode,timestamp,context,event,type,value,riskscore,dta_alert,gt_emergency
 *
 * DTA alert threshold : RiskScore > 0.50
 * Ground truth        : read from dta_input.csv (Option B severity model,
 *                       pre-computed during generation, passed verbatim by
 *                       the agent to avoid any re-derivation from observed value)
 * Context             : controlled | noncontrolled (from ExperimentFeederArtifact)
 */
public class log_csv extends DefaultInternalAction {

    private static final String CSV_FILE = "experiment_log.csv";
    private static final ReentrantLock LOCK = new ReentrantLock();

    @Override
    public Object execute(TransitionSystem ts, Unifier un, Term[] args) throws Exception {
        String episode   = termToString(args[0]);
        String event     = termToString(args[1]);
        String type      = termToString(args[2]);
        // Use instanceof check before cast to avoid ClassCastException when an
        // agent mistakenly passes a non-numeric term (e.g. an atom or string).
        if (!(args[3] instanceof NumberTerm) || !(args[4] instanceof NumberTerm)) {
            ts.getAg().getLogger().warning(
                "[log_csv] args[3] or args[4] are not NumberTerms: " +
                args[3].getClass().getSimpleName() + ", " + args[4].getClass().getSimpleName());
            return false;
        }
        double value     = ((NumberTerm) args[3]).solve();
        double riskScore = ((NumberTerm) args[4]).solve();
        // args[5] = Context atom (controlled / noncontrolled)
        String context   = (args.length > 5) ? termToString(args[5]) : "unknown";
        // args[6] = GT label (0.0 / 1.0) from Option B severity model,
        // pre-computed in generate_episodes.py and passed verbatim — never
        // re-derived from the observed `value` to prevent structural leakage.
        boolean gtEmergency = (args.length > 6)
                && (args[6] instanceof NumberTerm)
                && ((NumberTerm) args[6]).solve() > 0.5;

        long    timestamp   = System.currentTimeMillis();
        boolean dtaAlert    = riskScore > 0.50;  // alert at moderate→high risk boundary

        LOCK.lock();
        try {
            // Resolve path relative to the JVM working directory (project root when
            // launched via ./gradlew) so the file is always easy to find.
            String cwd    = System.getProperty("user.dir");
            File csvFile  = new File(cwd, CSV_FILE);
            boolean needsHeader = !csvFile.exists() || csvFile.length() == 0;
            // Print directly to stderr (bypasses MASConsoleLogHandler GUI) so the
            // path is always visible in the terminal even when logging goes to a
            // Swing window.
            if (needsHeader) {
                System.err.println("[log_csv] Writing results to: " + csvFile.getAbsolutePath());
                System.err.flush();
            }
            try (PrintWriter w = new PrintWriter(new FileWriter(csvFile, true))) {
                if (needsHeader) {
                    w.println("episode,timestamp,context,event,type,value,riskscore,dta_alert,gt_emergency");
                }
                w.printf(Locale.US, "%s,%d,%s,%s,%s,%.4f,%.4f,%b,%b%n",
                        episode, timestamp, context, event, type, value, riskScore, dtaAlert, gtEmergency);
            } catch (IOException e) {
                ts.getAg().getLogger().warning("[log_csv] I/O error: " + e.getMessage());
            }
        } finally {
            LOCK.unlock();
        }
        return true;
    }

    /** Strips surrounding double-quotes from Jason string literals; passes atoms through unchanged. */
    private static String termToString(Term t) {
        String s = t.toString();
        if (s.startsWith("\"") && s.endsWith("\"") && s.length() >= 2) {
            return s.substring(1, s.length() - 1);
        }
        return s;
    }
}
