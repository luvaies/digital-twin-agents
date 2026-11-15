#!/usr/bin/env python3
"""
TRL 4 Experimental Evaluation — DTA vs Ground Truth
=====================================================
Reads experiment_log.csv (written by digital_twin.log_csv internal action)
and computes binary classification metrics for the 5000-episode experiment.

DTA alert threshold : read from dta_alert column in CSV (computed by log_csv.java)
Baseline            : conventional monitor — hr > 100 bpm OR SpO2 < 94% (NEWS2 clinical standard)
Ground truth        : read from gt_emergency column in CSV (Option B severity model,
                      pre-computed in generate_episodes.py from TRUE physiological
                      values via sigmoid-linked latent severity — never re-derived
                      from the noisy observed value to prevent structural leakage)

Outputs:
  - Confusion matrix  (TP / FP / FN / TN)
  - Recall / F1-score
  - Comparison against NEWS2 baseline
  - Bootstrap 95% CI for Recall, F1 and ΔF1  (--bootstrap, default B=1000)
  - LaTeX tables: dta_results.tex  +  dta_bootstrap.tex  (if --bootstrap)

Usage:
    python3 tools/analyze_trl4.py [experiment_log.csv] [--bootstrap] [--B 1000]

Methodological note on bootstrap:
  The DTA is a deterministic rule system. The appropriate way to report
  confidence intervals is bootstrap resampling (with replacement) of the
  fixed test set — NOT multi-seed regeneration of the synthetic generator.
  Bootstrap estimates the *sampling distribution of the metric* given the
  observed dataset, which is what reviewers expect for a fixed classifier.
  Reference: Efron & Tibshirani (1993), An Introduction to the Bootstrap.
"""

import argparse
import csv
import math
import random
import sys
from pathlib import Path

CSV_FILE      = Path("experiment_log.csv")
TEX_FILE      = Path("dta_results.tex")
BOOT_TEX_FILE = Path("dta_bootstrap.tex")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_div(num: float, den: float) -> float:
    return num / den if den > 0 else 0.0


def compute_metrics(y_true: list, y_pred: list) -> dict:
    if len(y_true) != len(y_pred):
        raise ValueError(
            f"compute_metrics: y_true length ({len(y_true)}) ≠ y_pred length ({len(y_pred)}). "
            "This indicates a CSV parsing bug — check that all rows contain a decision event."
        )
    tp = sum(1 for t, p in zip(y_true, y_pred) if     p and     t)
    fp = sum(1 for t, p in zip(y_true, y_pred) if     p and not t)
    fn = sum(1 for t, p in zip(y_true, y_pred) if not p and     t)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not p and not t)
    precision = _safe_div(tp, tp + fp)
    recall    = _safe_div(tp, tp + fn)
    f1        = _safe_div(2.0 * precision * recall, precision + recall)
    return dict(tp=tp, fp=fp, fn=fn, tn=tn,
                precision=precision, recall=recall, f1=f1)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main(csv_path: Path) -> list:
    if not csv_path.exists():
        print(f"ERROR: {csv_path} not found.\n"
              "Run the experiment first:\n"
              "  python3 tools/generate_episodes.py\n"
              "  ./gradlew runExperiment",
              file=sys.stderr)
        sys.exit(1)

    rows_dta      = []   # (value, type, riskscore, context)
    rows_baseline = []   # (value, type)

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        # Validate required columns before reading any rows.
        # Silently defaulting to "false" when gt_emergency is absent would produce
        # misleading F1 scores (all GT=False → recall=0, precision undefined).
        required_cols = {"gt_emergency", "event", "type", "value", "riskscore"}
        missing = required_cols - set(reader.fieldnames or [])
        if missing:
            print(
                f"ERROR: experiment_log.csv is missing required column(s): {missing}.\n"
                "Re-run the experiment with the current log_csv.java to regenerate.",
                file=sys.stderr)
            sys.exit(1)
        for row in reader:
            if row.get("event") != "decision":
                continue
            try:
                bio_type  = row["type"]
                value     = float(row["value"])
                riskscore = float(row["riskscore"])
                dta_alert = row.get("dta_alert", "false").strip().lower() == "true"
                context   = row.get("context", "unknown")
                # GT from Option B severity model — stored verbatim, never recomputed
                gt_label  = row.get("gt_emergency", "false").strip().lower() == "true"
            except (ValueError, KeyError):
                continue
            rows_dta.append((bio_type, value, riskscore, context, dta_alert, gt_label))

    if not rows_dta:
        print("ERROR: No 'decision' events found in CSV.", file=sys.stderr)
        sys.exit(1)

    # --- Ground truth labels (read from CSV — Option B severity model)
    # GT is pre-computed from true physiology in generate_episodes.py and
    # stored in dta_input.csv, then passed verbatim through the JaCaMo pipeline.
    # This prevents any structural coupling between the observed sensor value
    # the DTA uses and the ground-truth label used for evaluation.
    y_true_dta  = [gt_lbl for _, _, _, _, _, gt_lbl in rows_dta]
    y_pred_dta  = [alert  for _, _, _, _, alert, _ in rows_dta]

    # --- Conventional-monitor baseline (NEWS2 clinical thresholds, no contextual reasoning)
    # hr > 100 bpm (tachycardia) OR SpO2 < 94% (mild hypoxia) — per AHA/NEWS2/WHO guidelines.
    # Alert is computed from the same noisy observation the DTA sees.
    # GT is the same probabilistic label (gt_emergency column) for fair comparison.
    def baseline_alert(bio_type: str, value: float) -> bool:
        return (bio_type == "hr"   and value > 100.0) \
            or (bio_type == "spo2" and value < 94.0)

    y_true_base = [gt_lbl             for _, _, _, _, _, gt_lbl in rows_dta]
    y_pred_base = [baseline_alert(t, v) for t, v, _, _, _, _ in rows_dta]

    m_dta  = compute_metrics(y_true_dta,  y_pred_dta)
    m_base = compute_metrics(y_true_base, y_pred_base)

    n = len(rows_dta)
    improvement = _safe_div(m_dta["f1"] - m_base["f1"], m_base["f1"]) * 100.0

    # --- Per-context metrics
    contexts = sorted(set(ctx for _, _, _, ctx, _, _ in rows_dta))
    ctx_metrics: dict = {}
    for ctx in contexts:
        subset = [(t, v, alert, gt_lbl) for t, v, _, c, alert, gt_lbl in rows_dta if c == ctx]
        if not subset:
            continue
        yt = [gt_lbl for _, _, _, gt_lbl in subset]
        yp = [alert  for _, _, alert, _  in subset]
        ctx_metrics[ctx] = compute_metrics(yt, yp)
        ctx_metrics[ctx]["n"] = len(subset)

    # -----------------------------------------------------------------------
    # Console output — two sections:
    #   Section A: Alert precision analysis (empirical with Option B GT)
    #   Section B: Recall / F1 evaluation (context-sensitive)
    # With Option B (probabilistic GT), Precision is now a genuine empirical
    # metric: FP > 0 is possible because GT is stochastic.  The old FP=0
    # guarantee was an artifact of the circular hard-threshold GT.
    # -----------------------------------------------------------------------

    print("=" * 60)
    print("  DTA TRL-4 Evaluation  —  N={:d} decision events".format(n))
    print("=" * 60)
    print()

    # --- Section A: Alert precision (empirical — GT is now probabilistic)
    print("  [A] ALERT PRECISION ANALYSIS  (empirical, Option B GT)")
    print("  " + "-" * 56)
    print("  FP = {:d}  Precision = {:.4f}".format(m_dta["fp"], m_dta["precision"]))
    print("  GT model: sigmoid(β=8, θ=0.50) on latent severity from true physiology.")
    print("  Precision < 1.0 reflects uncertainty in the probabilistic GT —")
    print("  the DTA can alert on high-risk episodes that were stochastically")
    print("  labelled GT=0 by the severity model (inter-clinician uncertainty).")
    print()

    # --- Section B: Empirical evaluation
    print("  [B] EMPIRICAL EVALUATION (measured, context-sensitive)")
    print("  " + "-" * 56)
    print("  Confusion matrix:")
    print("    TP={tp:4d}  FP={fp:3d}".format(**m_dta))
    print("    FN={fn:4d}  TN={tn:3d}".format(**m_dta))
    print()
    print("  DTA     Recall={recall:.4f}  F1={f1:.4f}  Precision={precision:.4f}".format(**m_dta))
    print("  Baseline NEWS2  Recall={recall:.4f}  F1={f1:.4f}  "
          "[FP={fp:d} false alarms]".format(**m_base))
    print()
    fa_reduction = m_base["fp"] - m_dta["fp"]
    fa_pct = 100.0 * fa_reduction / m_base["fp"] if m_base["fp"] > 0 else 0.0
    print("  False-alarm reduction vs NEWS2: {:d} → {:d}  ({:+.1f} %)".format(
          m_base["fp"], m_dta["fp"], fa_pct))
    print()

    # --- Per-context breakdown
    if ctx_metrics:
        print("  Per-context Recall / F1:")
        print("  {:<18s} {:>6s} {:>6s}  {:>4s} {:>4s} {:>4s} {:>4s}".format(
              "Context", "Rec", "F1", "TP", "FP", "FN", "TN"))
        print("  " + "-" * 52)
        for ctx, m in sorted(ctx_metrics.items()):
            print("  {:<18s} {:>6.4f} {:>6.4f}  {:>4d} {:>4d} {:>4d} {:>4d}  (N={n})".format(
                  ctx, m["recall"], m["f1"],
                  m["tp"], m["fp"], m["fn"], m["tn"], n=m["n"]))
        if len(ctx_metrics) == 2:
            vals = list(ctx_metrics.values())
            delta_f1 = abs(vals[0]["f1"] - vals[1]["f1"])
            print()
            print("  ΔF1 between contexts: {:.4f}  ({})".format(
                  delta_f1,
                  "ROBUST (< 0.05)" if delta_f1 < 0.05 else "WARN: context gap ≥ 0.05"))
        print()

    # --- LaTeX table — all empirical metrics (Option B GT: Precision is genuine)
    # ci_data is injected by the caller when bootstrap is enabled so the main
    # table can include 95% CI columns for Recall and F1.
    return rows_dta, m_dta, m_base, n, ctx_metrics, fa_pct


def _write_main_latex(m_dta: dict, m_base: dict, n: int,
                      ctx_metrics: dict, fa_pct: float,
                      ci_data: dict | None = None) -> None:
    """Write dta_results.tex — with optional 95% CI columns when ci_data given."""
    has_ci = ci_data is not None

    if has_ci:
        col_spec  = "lccccl"
        header    = ("Method & Prec & Recall & F1-score & "
                     "95\\% CI (Recall / F1) & TP/FP/FN \\\\")
        dta_all = (
            "DTA (all contexts) & {dp:.3f} & {dr:.3f} & {df:.3f} & "
            "[{rlo:.3f},{rhi:.3f}] / [{flo:.3f},{fhi:.3f}] & "
            "{dtp}/{dfp}/{dfn} \\\\"
        ).format(
            dp=m_dta["precision"], dr=m_dta["recall"], df=m_dta["f1"],
            rlo=ci_data["recall"]["p025"], rhi=ci_data["recall"]["p975"],
            flo=ci_data["f1"]["p025"],     fhi=ci_data["f1"]["p975"],
            dtp=m_dta["tp"], dfp=m_dta["fp"], dfn=m_dta["fn"],
        )
        baseline_row = (
            "Baseline NEWS2 (hr$>$100 OR SpO$_2$$<$94\\%) "
            "& {bp:.3f} & {br:.3f} & {bf:.3f} & --- & {btp}/{bfp}/{bfn} \\\\"
        ).format(
            bp=m_base["precision"], br=m_base["recall"], bf=m_base["f1"],
            btp=m_base["tp"], bfp=m_base["fp"], bfn=m_base["fn"],
        )
        ncols = 6
        ci_note = (
            " CI: bootstrap 95\\% percentile interval "
            "($B={B}$ resamples, $N={n}$ episodes).".format(
                B=ci_data["B"], n=ci_data["n"])
        )
    else:
        col_spec   = "lcccl"
        header     = "Method & Prec & Recall & F1-score & TP/FP/FN \\\\"
        dta_all = (
            "DTA (all contexts) & {dp:.3f} & {dr:.3f} & {df:.3f} & "
            "{dtp}/{dfp}/{dfn} \\\\"
        ).format(
            dp=m_dta["precision"], dr=m_dta["recall"], df=m_dta["f1"],
            dtp=m_dta["tp"], dfp=m_dta["fp"], dfn=m_dta["fn"],
        )
        baseline_row = (
            "Baseline NEWS2 (hr$>$100 OR SpO$_2$$<$94\\%) "
            "& {bp:.3f} & {br:.3f} & {bf:.3f} & {btp}/{bfp}/{bfn} \\\\"
        ).format(
            bp=m_base["precision"], br=m_base["recall"], bf=m_base["f1"],
            btp=m_base["tp"], bfp=m_base["fp"], bfn=m_base["fn"],
        )
        ncols = 5
        ci_note = ""

    ctx_rows = ""
    for ctx, m in sorted(ctx_metrics.items()):
        ctx_label = ctx.replace("_", "\\_")
        if has_ci:
            ctx_ci = ci_data.get("ctx", {}).get(ctx, {})
            ci_col = (
                "[{rlo:.3f},{rhi:.3f}] / [{flo:.3f},{fhi:.3f}]".format(
                    rlo=ctx_ci.get("recall_p025", 0),
                    rhi=ctx_ci.get("recall_p975", 0),
                    flo=ctx_ci.get("f1_p025", 0),
                    fhi=ctx_ci.get("f1_p975", 0),
                ) if ctx_ci else "---"
            )
            ctx_rows += (
                "DTA ({ctx}) & {p:.3f} & {r:.3f} & {f:.3f} & "
                "{ci_col} & {tp}/{fp}/{fn} \\\\\n"
            ).format(ctx=ctx_label, p=m["precision"], r=m["recall"], f=m["f1"],
                     ci_col=ci_col, tp=m["tp"], fp=m["fp"], fn=m["fn"])
        else:
            ctx_rows += (
                "DTA ({ctx}) & {p:.3f} & {r:.3f} & {f:.3f} & "
                "{tp}/{fp}/{fn} \\\\\n"
            ).format(ctx=ctx_label, p=m["precision"], r=m["recall"], f=m["f1"],
                     tp=m["tp"], fp=m["fp"], fn=m["fn"])

    latex = (
        "\\begin{{table}}[H]\n"
        "\\centering\n"
        "\\caption{{DTA Empirical Evaluation Metrics ($N={n}$ episodes, "
        "context-switching 15--25\\,s).\n"
        "GT: probabilistic severity model [$\\sigma(\\beta=8,\\theta=0.50)$ "
        "on latent physiology].{ci_note}\n"
        "Precision is empirical.}}\n"
        "\\label{{tab:dta_trl4}}\n"
        "\\begin{{tabular}}{{{col_spec}}}\n"
        "\\hline\n"
        "{header}\n"
        "\\hline\n"
        "{dta_all}\n"
        "{ctx_rows}"
        "\\hline\n"
        "{baseline_row}\n"
        "\\hline\n"
        "\\multicolumn{{{ncols}}}{{l}}{{\\small "
        "False alarms: DTA={dfp} vs NEWS2={bfp} ({fared:+.0f}\\%)}}\\\\\n"
        "\\end{{tabular}}\n"
        "\\end{{table}}\n"
    ).format(
        n=n, ci_note=ci_note,
        col_spec=col_spec, header=header,
        dta_all=dta_all, ctx_rows=ctx_rows,
        baseline_row=baseline_row, ncols=ncols,
        dfp=m_dta["fp"], bfp=m_base["fp"], fared=fa_pct,
    )

    TEX_FILE.write_text(latex, encoding="utf-8")
    print(f"  LaTeX table written to {TEX_FILE}")
    print()
    print(latex)


# ---------------------------------------------------------------------------
# Bootstrap confidence intervals
# ---------------------------------------------------------------------------

def _bootstrap_metrics(rows: list, B: int, seed: int = 0) -> dict:
    """
    Bootstrap resampling of the fixed test set.

    rows: list of (bio_type, value, riskscore, context, dta_alert, gt_label) tuples.
    Returns dict with mean, std, p2.5, p97.5 for recall, f1, delta_f1.

    Methodological rationale:
      The DTA is deterministic — its output for any given episode is fixed.
      Resampling the *test set* estimates how stable the aggregate metric
      (F1, Recall) is to the particular sample of 1000 episodes drawn.
      GT labels (Option B) are stored per row — bootstrap preserves their
      coupling with sensor readings without re-derivation.
    """
    rng = random.Random(seed)
    n = len(rows)

    def _metrics_from_rows(sample):
        yt = [gt_lbl for _, _, _, _, _, gt_lbl in sample]
        yp = [alert  for _, _, _, _, alert, _ in sample]
        tp = sum(1 for a, b in zip(yt, yp) if b and a)
        fp = sum(1 for a, b in zip(yt, yp) if b and not a)
        fn = sum(1 for a, b in zip(yt, yp) if not b and a)
        prec = _safe_div(tp, tp + fp)
        rec  = _safe_div(tp, tp + fn)
        f1   = _safe_div(2.0 * prec * rec, prec + rec)
        return rec, f1, fp

    def _ctx_f1(sample, ctx):
        sub = [(alert, gt_lbl) for _, _, _, c, alert, gt_lbl in sample if c == ctx]
        if not sub:
            return 0.0
        yt = [gt_lbl for _, gt_lbl in sub]
        yp = [alert  for alert, _ in sub]
        tp = sum(1 for a, b in zip(yt, yp) if b and a)
        fp = sum(1 for a, b in zip(yt, yp) if b and not a)
        fn = sum(1 for a, b in zip(yt, yp) if not b and a)
        prec = _safe_div(tp, tp + fp)
        rec  = _safe_div(tp, tp + fn)
        return _safe_div(2.0 * prec * rec, prec + rec)

    recalls, f1s, delta_f1s, fps_boot = [], [], [], []
    # per-context: dict of ctx -> list of (recall, f1)
    ctx_boot: dict = {}

    contexts = sorted(set(c for _, _, _, c, _, _ in rows))
    for ctx in contexts:
        ctx_boot[ctx] = {"recalls": [], "f1s": []}

    for _ in range(B):
        sample = [rows[rng.randint(0, n - 1)] for _ in range(n)]
        rec, f1, fp = _metrics_from_rows(sample)
        ctrl_f1 = _ctx_f1(sample, "controlled")
        nc_f1   = _ctx_f1(sample, "noncontrolled")
        recalls.append(rec)
        f1s.append(f1)
        delta_f1s.append(ctrl_f1 - nc_f1)
        fps_boot.append(fp)
        for ctx in contexts:
            sub = [(alert, gt_lbl)
                   for _, _, _, c, alert, gt_lbl in sample if c == ctx]
            if sub:
                yt = [gt_lbl for _, gt_lbl in sub]
                yp = [alert  for alert, _ in sub]
                tp = sum(1 for a, b in zip(yt, yp) if b and a)
                fp_c = sum(1 for a, b in zip(yt, yp) if b and not a)
                fn_c = sum(1 for a, b in zip(yt, yp) if not b and a)
                prec_c = _safe_div(tp, tp + fp_c)
                rec_c  = _safe_div(tp, tp + fn_c)
                f1_c   = _safe_div(2.0 * prec_c * rec_c, prec_c + rec_c)
                ctx_boot[ctx]["recalls"].append(rec_c)
                ctx_boot[ctx]["f1s"].append(f1_c)

    def _stat(xs):
        xs_s = sorted(xs)
        m    = sum(xs) / len(xs)
        sd   = math.sqrt(sum((x - m)**2 for x in xs) / (len(xs) - 1))
        p025 = xs_s[int(0.025 * len(xs))]
        p975 = xs_s[int(0.975 * len(xs))]
        return dict(mean=m, std=sd, p025=p025, p975=p975)

    ctx_ci = {}
    for ctx in contexts:
        if ctx_boot[ctx]["recalls"]:
            rs = _stat(ctx_boot[ctx]["recalls"])
            fs = _stat(ctx_boot[ctx]["f1s"])
            ctx_ci[ctx] = {
                "recall_p025": rs["p025"], "recall_p975": rs["p975"],
                "f1_p025":     fs["p025"], "f1_p975":     fs["p975"],
            }

    return dict(
        B=B, n=n,
        recall=_stat(recalls),
        f1=_stat(f1s),
        delta_f1=_stat(delta_f1s),
        fp_nonzero=sum(1 for f in fps_boot if f > 0),
        ctx=ctx_ci,
    )


def _print_bootstrap(bs: dict) -> None:
    B = bs["B"]
    print("  [C] BOOTSTRAP CONFIDENCE INTERVALS  (B={:d}, 95% CI)".format(B))
    print("  " + "-" * 56)
    print("  Methodological note: bootstrap resamples the fixed 5000-episode")
    print("  test set (with replacement). Estimates sampling distribution of")
    print("  each metric for a deterministic classifier on this dataset.")
    print("  Reference: Efron & Tibshirani (1993).")
    print()
    for key, label in [("recall", "Recall "), ("f1", "F1     "), ("delta_f1", "ΔF1    ")]:
        s = bs[key]
        print("  {label}: {mean:.4f} ± {std:.4f}  95% CI [{p025:.4f}, {p975:.4f}]".format(
              label=label, **s))
    print("  FP>0 in bootstrap: {:d}/{:d} resamples ({:.1f}%)".format(
          bs["fp_nonzero"], B, 100.0 * bs["fp_nonzero"] / B))
    print()


def _write_bootstrap_latex(bs: dict, tex_path: Path) -> None:
    B, n = bs["B"], bs["n"]
    r, f, d = bs["recall"], bs["f1"], bs["delta_f1"]
    latex = (
        "\\begin{{table}}[H]\n"
        "\\centering\n"
        "\\caption{{DTA Bootstrap Confidence Intervals "
        "($N={n}$ episodes, $B={B}$ resamples).\n"
        "Bootstrap resamples the fixed test set with replacement to estimate\n"
        "the sampling distribution of each metric for the deterministic DTA.\n"
        "$\\Delta$F1 is the signed F1 difference (controlled minus non-controlled).}}\n"
        "\\label{{tab:dta_bootstrap}}\n"
        "\\begin{{tabular}}{{lccc}}\n"
        "\\hline\n"
        "Metric & Mean & Std & 95\\% CI \\\\\n"
        "\\hline\n"
        "Recall & {rm:.4f} & {rs:.4f} & [{rp:.4f}, {rq:.4f}] \\\\\n"
        "F1-score & {fm:.4f} & {fs:.4f} & [{fp:.4f}, {fq:.4f}] \\\\\n"
        "$\\Delta$F1 & {dm:.4f} & {ds:.4f} & [{dp:.4f}, {dq:.4f}] \\\\\n"
        "\\hline\n"
        "\\end{{tabular}}\n"
        "\\end{{table}}\n"
    ).format(
        n=n, B=B,
        rm=r["mean"], rs=r["std"], rp=r["p025"], rq=r["p975"],
        fm=f["mean"], fs=f["std"], fp=f["p025"], fq=f["p975"],
        dm=d["mean"], ds=d["std"], dp=d["p025"], dq=d["p975"],
        fpnz=bs["fp_nonzero"], fppc=100.0 * bs["fp_nonzero"] / B,
    )
    tex_path.write_text(latex, encoding="utf-8")
    print(f"  Bootstrap LaTeX table written to {tex_path.name}")
    print()
    print(latex)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="TRL-4 DTA evaluation with optional bootstrap CI")
    parser.add_argument("csv", nargs="?", default=str(CSV_FILE),
                        help="Path to experiment_log.csv")
    parser.add_argument("--bootstrap", action="store_true",
                        help="Compute bootstrap 95%% CI (B resamples)")
    parser.add_argument("--B", type=int, default=1000,
                        help="Number of bootstrap resamples (default: 2000)")
    parser.add_argument("--boot-seed", type=int, default=0,
                        help="Random seed for bootstrap (default: 0)")
    args = parser.parse_args()

    rows_dta, m_dta, m_base, n, ctx_metrics, fa_pct = main(Path(args.csv))

    if args.bootstrap:
        print()
        bs = _bootstrap_metrics(rows_dta, B=args.B, seed=args.boot_seed)
        _print_bootstrap(bs)
        _write_bootstrap_latex(bs, BOOT_TEX_FILE)
        # Re-write the main results table WITH CI columns merged in
        _write_main_latex(m_dta, m_base, n, ctx_metrics, fa_pct, ci_data=bs)
    else:
        _write_main_latex(m_dta, m_base, n, ctx_metrics, fa_pct)
