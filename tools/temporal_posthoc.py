#!/usr/bin/env python3
"""
POST HOC analyses for tools/temporal_experiment.py
==================================================
These analyses were defined AFTER seeing the results of the main temporal
experiment.  They do not replace it: tools/temporal_results.json/.md are left
untouched.  Rules, thresholds, weights and confirmations are imported from
temporal_experiment.py and are NOT modified. Since 2026-11-12 they are those
of the updated transcription (code of the review of 2026-11-07..11); the
variant trend_confirm no longer exists, and "risk_failures" counts confirm
alerts whose trend is indeterminate (sent anyway).

POST HOC 1  Alerting-step percentage outside detection windows, per variant
            and context (every step counts, no refractory period).
POST HOC 2  Chance-detection control: patients WITHOUT deterioration get a
            fictitious window (onset ~ U{50..220}, 40 steps + 10) and the
            "detection" rate / delay of each variant is computed on it.
POST HOC 3  Autocorrelated-noise sensitivity: AR(1) with rho in {0.5, 0.8,
            0.95} for BOTH the normal physiological variation and the sensor
            noise, keeping the marginal distributions of the original design.

Implementation choices (fixed before running the post hoc analyses):
  - Same 30 seeds and same patients: the patient structure (deterioration
    flag, onset, biomarker, context sequence) is taken from the ORIGINAL
    simulate_patient(Random(seed)) stream, so every scenario sees identical
    patients, onsets and context switches.
  - AR(1) physiology: latent z_t = rho*z_{t-1} + sqrt(1-rho^2)*e_t, z_0~N(0,1),
    mapped through the inverse CDF of the original truncated normal
    (Gaussian copula).  The marginal distribution — hence the marginal SD —
    is exactly the original truncated N(80,12)[55,100] / N(97,1.5)[94,100].
  - AR(1) sensor noise: n_t = sigma_ctx * z_t with z_t a unit-variance AR(1);
    marginal SD = 2.0 (controlled) / 5.0 (noncontrolled); then clamped and
    rounded as in the original.
  - Four independent latent chains per patient (HR physio, SpO2 physio,
    HR noise, SpO2 noise).  Values use a common random-number stream
    Random(1_000_000 + seed) for every rho, so scenarios differ only in rho.
  - Scenario 'ar_rho_0.00' (same AR generator with rho=0) is included only as
    a generator sanity check against the original i.i.d. design.
  - Fictitious windows use a separate stream Random(2_000_000 + seed), fixed
    across scenarios.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from pathlib import Path
from statistics import NormalDist

sys.path.insert(0, str(Path(__file__).resolve().parent))
import temporal_experiment as te  # noqa: E402

OUT_JSON = te.ROOT / "tools" / "temporal_posthoc_results.json"
OUT_MD = te.ROOT / "tools" / "temporal_posthoc_results.md"
MAIN_JSON = te.ROOT / "tools" / "temporal_results.json"

RHOS = [0.5, 0.8, 0.95]
SANITY_RHO = 0.0
_N = NormalDist()


# ---------------------------------------------------------------------------
# AR(1) generator
# ---------------------------------------------------------------------------
class AR1:
    def __init__(self, rng: random.Random, rho: float) -> None:
        self.rng, self.rho = rng, rho
        self.k = math.sqrt(1.0 - rho * rho)
        self.z = te._std_normal(rng)                     # stationary start

    def step(self) -> float:
        z = self.z
        self.z = self.rho * z + self.k * te._std_normal(self.rng)
        return z


def trunc_normal_from_z(z: float, mu: float, sigma: float,
                        lo: float, hi: float) -> float:
    """Gaussian copula: map a N(0,1) latent to the truncated normal."""
    a, b = _N.cdf((lo - mu) / sigma), _N.cdf((hi - mu) / sigma)
    u = a + _N.cdf(z) * (b - a)
    u = min(max(u, 1e-12), 1 - 1e-12)
    return min(hi, max(lo, mu + sigma * _N.inv_cdf(u)))


def ar_values(struct: dict, rng: random.Random, rho: float) -> dict:
    """Regenerate observed HR/SpO2 for a fixed patient structure with AR(1)."""
    hr_p, sp_p, hr_n, sp_n = (AR1(rng, rho) for _ in range(4))
    hr_obs, sp_obs = [], []
    onset, bio = struct["onset"], struct["bio"]
    for t in range(te.N_STEPS):
        ctx = struct["contexts"][t]
        hr_true = trunc_normal_from_z(hr_p.step(), *te.HR_NORMAL)
        sp_true = trunc_normal_from_z(sp_p.step(), *te.SPO2_NORMAL)
        if struct["has_det"] and onset <= t < onset + te.EPISODE_LEN:
            k = t - onset
            a = k / te.RAMP_LEN if k < te.RAMP_LEN else 1.0
            if bio == "hr":
                hr_true = (1 - a) * hr_true + a * te.HR_TARGET
            else:
                sp_true = (1 - a) * sp_true + a * te.SPO2_TARGET
        sig = te.SIGMA_NOISE[ctx]
        hr_obs.append(round(min(te.HR_CLAMP[1], max(te.HR_CLAMP[0],
                                                     hr_true + sig * hr_n.step())), 2))
        sp_obs.append(round(min(te.SPO2_CLAMP[1], max(te.SPO2_CLAMP[0],
                                                       sp_true + sig * sp_n.step())), 2))
    return dict(struct, hr=hr_obs, spo2=sp_obs)


# ---------------------------------------------------------------------------
# POST HOC metrics
# ---------------------------------------------------------------------------
def _window(p: dict):
    if not p["has_det"]:
        return None
    return (p["onset"], p["onset"] + te.EPISODE_LEN - 1 + te.POST_WINDOW)


def _alert_pct_acc():
    return {c: [0, 0] for c in te.CONTEXTS + ["all"]}


def add_alert_pct(p: dict, alerts: list[bool], acc: dict) -> None:
    win = _window(p)
    for t in range(te.N_STEPS):
        if win and win[0] <= t <= win[1]:
            continue
        for c in (p["contexts"][t], "all"):
            acc[c][1] += 1
            acc[c][0] += alerts[t]


def _chance_acc():
    return {c: dict(windows=0, detected=0, delays=[]) for c in te.CONTEXTS + ["all"]}


def add_chance(p: dict, alerts: list[bool], fake_onset: int, acc: dict) -> None:
    end = fake_onset + te.EPISODE_LEN - 1 + te.POST_WINDOW
    delay = None
    for t in range(fake_onset, min(end, te.N_STEPS - 1) + 1):
        if alerts[t]:
            delay = t - fake_onset
            break
    for c in (p["contexts"][fake_onset], "all"):
        acc[c]["windows"] += 1
        if delay is not None:
            acc[c]["detected"] += 1
            acc[c]["delays"].append(delay)


def run_seed(seed: int, rho: float | None) -> dict:
    """rho=None -> original i.i.d. generator (exact main-analysis patients)."""
    srng = random.Random(seed)
    vrng = random.Random(1_000_000 + seed)
    frng = random.Random(2_000_000 + seed)
    main_acc = {v: te._empty_acc() for v in te.VARIANTS}
    pct_acc = {v: _alert_pct_acc() for v in te.VARIANTS}
    ch_acc = {v: _chance_acc() for v in te.VARIANTS}
    risk_fail = esc = 0
    for _ in range(te.N_PATIENTS):
        p = te.simulate_patient(srng)                    # structure (+ iid values)
        fake_onset = frng.randint(te.ONSET_MIN, te.ONSET_MAX)
        if rho is not None:
            p = ar_values(p, vrng, rho)
        alerts, events, ea = te.run_variants(p)
        risk_fail += sum(1 for e in events if e["trend_state"] == "indeterminate")
        esc += ea
        for v in te.VARIANTS:
            te.score_patient(p, alerts[v], main_acc[v])
            add_alert_pct(p, alerts[v], pct_acc[v])
            if not p["has_det"]:
                add_chance(p, alerts[v], fake_onset, ch_acc[v])

    out = dict(main={v: te.seed_metrics(main_acc[v]) for v in te.VARIANTS},
               alert_pct={}, chance={},
               risk_failures=risk_fail, escalations=esc)
    for v in te.VARIANTS:
        out["alert_pct"][v] = {c: (100.0 * a / n if n else None)
                               for c, (a, n) in pct_acc[v].items()}
        out["chance"][v] = {
            c: dict(windows=a["windows"],
                    rate=(a["detected"] / a["windows"]) if a["windows"] else None,
                    delay_mean=statistics.fmean(a["delays"]) if a["delays"] else None,
                    delay_median=statistics.median(a["delays"]) if a["delays"] else None)
            for c, a in ch_acc[v].items()}
    return out


def aggregate_scenario(per_seed: list[dict]) -> dict:
    ctxs = ["all"] + te.CONTEXTS
    main = te.aggregate([{"metrics": s["main"]} for s in per_seed])
    pct = {v: {c: te._agg([s["alert_pct"][v][c] for s in per_seed]) for c in ctxs}
           for v in te.VARIANTS}
    chance = {v: {c: {k: te._agg([s["chance"][v][c][k] for s in per_seed])
                      for k in ("windows", "rate", "delay_mean", "delay_median")}
                  for c in ctxs} for v in te.VARIANTS}
    rf = sum(s["risk_failures"] for s in per_seed)
    ea = sum(s["escalations"] for s in per_seed)
    return dict(main=main, alert_pct=pct, chance=chance,
                risk_failures=dict(total=rf, escalations=ea,
                                   fraction=(rf / ea) if ea else 0.0))


def empirical_lag1(rho: float, n: int = 20000) -> dict:
    """Check: lag-1 autocorrelation and SD of generated physiology/noise."""
    rng = random.Random(42)
    hr, sp, nz = AR1(rng, rho), AR1(rng, rho), AR1(rng, rho)
    xs = [trunc_normal_from_z(hr.step(), *te.HR_NORMAL) for _ in range(n)]
    ys = [trunc_normal_from_z(sp.step(), *te.SPO2_NORMAL) for _ in range(n)]
    ns = [5.0 * nz.step() for _ in range(n)]

    def ac1(a):
        m = statistics.fmean(a)
        num = sum((a[i] - m) * (a[i + 1] - m) for i in range(len(a) - 1))
        return num / sum((x - m) ** 2 for x in a)
    return dict(hr_sd=statistics.stdev(xs), hr_ac1=ac1(xs),
                spo2_sd=statistics.stdev(ys), spo2_ac1=ac1(ys),
                noise5_sd=statistics.stdev(ns), noise5_ac1=ac1(ns))


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _f(d: dict, nd: int = 3) -> str:
    return "n/a" if d["mean"] is None else f"{d['mean']:.{nd}f} ± {d['sd']:.{nd}f}"


def write_md(res: dict) -> None:
    L = ["# Temporal experiment — POST HOC analyses", "",
         "> **POST HOC.** Defined after inspecting the main temporal results "
         "(tools/temporal_results.md), which remain the primary analysis. "
         "Rules, thresholds, weights and confirmations are unchanged.", "",
         "Values: mean ± SD across 30 seeds (200 patients × 300 steps each).", ""]
    ctxs = ["all"] + te.CONTEXTS
    order = res["scenario_order"]
    S = res["scenarios"]

    L += ["## Consistency check", "",
          f"Scenario `iid` reproduces the main-analysis metrics exactly: "
          f"**{res['consistency_with_main']}**.", "",
          "Generator check (20 000 steps, seed 42; original iid SDs: "
          f"HR {res['iid_marginal_sd']['hr']:.2f}, SpO2 "
          f"{res['iid_marginal_sd']['spo2']:.3f}, noise 5.00):", "",
          "| rho | HR SD | HR lag-1 | SpO2 SD | SpO2 lag-1 | noise SD (σ=5) | noise lag-1 |",
          "|---|---|---|---|---|---|---|"]
    for r, g in res["generator_check"].items():
        L.append(f"| {r} | {g['hr_sd']:.2f} | {g['hr_ac1']:.3f} | {g['spo2_sd']:.3f} | "
                 f"{g['spo2_ac1']:.3f} | {g['noise5_sd']:.2f} | {g['noise5_ac1']:.3f} |")
    L.append("")

    L += ["## POST HOC 1 — % of steps alerting outside detection windows "
          "(no refractory)", ""]
    for c in ctxs:
        L += [f"### Context: {c}", "",
              "| Variant | " + " | ".join(order) + " |",
              "|---|" + "---|" * len(order)]
        for v in te.VARIANTS:
            L.append(f"| {v} | " + " | ".join(
                _f(S[s]["alert_pct"][v][c], 2) for s in order) + " |")
        L.append("")

    L += ["## POST HOC 2 — chance-detection control (fictitious windows on "
          "patients without deterioration)", ""]
    for s in order:
        L += [f"### Scenario: {s}", "",
              "| Variant | Context | Windows/seed | Chance 'detection' rate | "
              "Delay mean | Delay median |", "|---|---|---|---|---|---|"]
        for v in te.VARIANTS:
            for c in ctxs:
                m = S[s]["chance"][v][c]
                L.append(f"| {v} | {c} | {_f(m['windows'],1)} | {_f(m['rate'])} | "
                         f"{_f(m['delay_mean'],2)} | {_f(m['delay_median'],2)} |")
        L.append("")

    L += ["## POST HOC 3 — AR(1) sensitivity: main metrics per scenario", ""]
    for c in ctxs:
        L += [f"### Context: {c}", "",
              "| Scenario | Variant | Detection rate | Delay mean | Delay median | "
              "FA / 1000 steps (refractory 20) |", "|---|---|---|---|---|---|"]
        for s in order:
            for v in te.VARIANTS:
                m = S[s]["main"][v][c]
                L.append(f"| {s} | {v} | {_f(m['detection_rate'])} | "
                         f"{_f(m['delay_mean'],2)} | {_f(m['delay_median'],2)} | "
                         f"{_f(m['fa_per_1000'],2)} |")
        L.append("")

    L += ["## confirm alerts with trend 'indeterminate' per scenario", "",
          "The alert is sent; the trend weight goes to the deviation term "
          "(since the review of 2026-11-07..11; before, these alerts failed).", "",
          "| Scenario | Indeterminate | Confirm alerts | Fraction |", "|---|---|---|---|"]
    for s in order:
        r = S[s]["risk_failures"]
        L.append(f"| {s} | {r['total']} | {r['escalations']} | {100*r['fraction']:.2f} % |")
    L += ["", "## Implementation choices", ""]
    L += [f"- {x}" for x in res["implementation_choices"]]
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    scenarios = [("iid", None), (f"ar_rho_{SANITY_RHO:.2f}", SANITY_RHO)] + \
                [(f"ar_rho_{r:.2f}", r) for r in RHOS]
    results = {}
    per_seed_all = {}
    for name, rho in scenarios:
        per_seed = [run_seed(s, rho) for s in te.SEEDS]
        print(f"  scenario {name} done", file=sys.stderr)
        per_seed_all[name] = per_seed
        results[name] = aggregate_scenario(per_seed)

    # Consistency: iid scenario must equal the main analysis
    consistent = None
    if MAIN_JSON.exists():
        main = json.loads(MAIN_JSON.read_text(encoding="utf-8"))
        a = json.dumps(main["aggregate"], sort_keys=True)
        b = json.dumps(json.loads(json.dumps(results["iid"]["main"])), sort_keys=True)
        consistent = (a == b)

    rng = random.Random(42)
    iid_hr = [te.normal_sample(rng, *te.HR_NORMAL) for _ in range(20000)]
    iid_sp = [te.normal_sample(rng, *te.SPO2_NORMAL) for _ in range(20000)]

    res = dict(
        label="POST HOC",
        note=("Analyses defined after inspecting the main temporal results; "
              "the main analysis (tools/temporal_results.*) is unchanged."),
        scenario_order=[n for n, _ in scenarios],
        rhos={n: r for n, r in scenarios},
        implementation_choices=[l.strip() for l in __doc__.split(
            "Implementation choices (fixed before running the post hoc analyses):")[1]
            .strip().split("\n  - ") if l.strip()],
        consistency_with_main=consistent,
        iid_marginal_sd=dict(hr=statistics.stdev(iid_hr), spo2=statistics.stdev(iid_sp)),
        generator_check={f"{r:.2f}": empirical_lag1(r) for r in [SANITY_RHO] + RHOS},
        scenarios=results,
        per_seed=per_seed_all,
    )
    OUT_JSON.write_text(json.dumps(res, indent=2), encoding="utf-8")
    write_md(res)
    print(OUT_MD.read_text(encoding="utf-8"))
    print(f"Written: {OUT_JSON}\n         {OUT_MD}")


if __name__ == "__main__":
    main()
