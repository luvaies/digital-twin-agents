#!/usr/bin/env python3
"""
TRL 4 Episode Generator  —  Option B: Probabilistic GT via Latent Severity Model
=================================================================================
Generates dta_input.csv with 1000 bio-realistic HR/SpO2 episodes.

Physiological distributions:
  - 90 % normal episodes : HR ~ N(80, 12²) clipped [55,100]
                           SpO2 ~ N(97, 1.5²) clipped [94,100]
  - 10 % emergency seeded: HR ~ N(130, 8²)  clipped [121,155]
                           SpO2 ~ N(87, 2.5²) clipped [80,93]

Ground truth model (probabilistic — independent of DTA and NEWS2 baseline):
  1. Latent severity s_t = f(x_true) + ε,  ε ~ N(0, σ²_clinical)
     Computed on TRUE physiological value BEFORE sensor noise is added.
  2. P(y_t=1 | s_t) = sigmoid(β·(s_t − θ))  with β=8, θ=0.50
  3. y_t ~ Bernoulli(P(y_t=1 | s_t))  — stochastic, not a hard threshold

Anti-leakage guarantee:
  The DTA receives only the noisy observation x_obs = x_true + ε_sensor.
  The latent severity s_t is computed from x_true and never exposed.
  The GT label y_t is stored in dta_input.csv and passed verbatim through
  the JaCaMo pipeline without re-derivation from the observed value.

Output columns:
  episode, type, value, unit, precision, context, gt, gt_prob, severity
"""

import csv
import random
import time
from pathlib import Path

# Reproducibility
random.seed(42)

N_EPISODES        = 5000
EMERGENCY_RATE    = 0.10      # controls physiological distribution sampling (not GT directly)
PRECISION_NORMAL  = 0.85      # wearable sensor precision (wearable source)
CSV_PATH          = Path("dta_input.csv")

# Context-switch timing: each episode represents ~1 second of real time.
# The context switches after a uniformly distributed interval [15, 25] episodes.
CONTEXT_SWITCH_MIN = 15   # seconds / episodes
CONTEXT_SWITCH_MAX = 25

# Gaussian sensor noise added on top of the physiological base value.
# Controlled environment: low noise (calibrated clinic/home sensors).
# Noncontrolled: higher noise (outdoor wearables, movement artefact).
SIGMA_NOISE_CONTROLLED    = 2.0
SIGMA_NOISE_NONCONTROLLED = 5.0

# ---------------------------------------------------------------------------
# Ground truth model parameters  (Option B — Severity + Sigmoid)
# ---------------------------------------------------------------------------
#
# Severity s_t ∈ [0, 1] is a latent variable computed from the TRUE
# physiological value (before sensor noise).  GT is sampled probabilistically
# via a sigmoid link function — never a hard threshold on the observed value.
#
# Sigmoid parameters:
#   β = 8   — steepness (β→∞ recovers hard threshold, β→0 → uniform)
#   θ = 0.50 — inflection point (s_t=θ → 50% GT probability)
# Calibration: ~10-12% overall GT-positive prevalence.
#
# Severity normalisation (per bio-type, on TRUE value):
#   HR:   s = (HR_true − HR_SEV_REF)  / HR_SEV_RANGE    (higher HR → higher risk)
#   SpO2: s = (SPO2_SEV_REF − SpO2_true) / SPO2_SEV_RANGE (lower SpO2 → higher risk)

BETA              = 8.0    # sigmoid steepness
THETA             = 0.50   # severity threshold at P(y=1)=0.5
SIGMA_CLINICAL    = 0.10   # inter-clinician uncertainty: ε ~ N(0, σ_c²)

HR_SEV_REF        = 70.0   # resting normal HR reference
HR_SEV_RANGE      = 80.0   # 70→150 bpm clinical range

SPO2_SEV_REF      = 98.0   # healthy SpO2 reference
SPO2_SEV_RANGE    = 18.0   # 98→80% clinical range


import math


# ---------------------------------------------------------------------------
# GT model helpers
# ---------------------------------------------------------------------------

def sigmoid(x: float) -> float:
    """Numerically stable logistic sigmoid."""
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    ex = math.exp(x)
    return ex / (1.0 + ex)


def compute_severity(bio_type: str, base_value: float) -> float:
    """
    Latent severity score s_t in [0, 1]+ computed from the TRUE physiological
    value (BEFORE sensor noise is added).  Never exposed to the DTA.

    Intrinsic clinical uncertainty ε ~ N(0, SIGMA_CLINICAL²) models the fact
    that two clinicians seeing the same physiology may disagree on severity.
    """
    if bio_type == "hr":
        raw = (base_value - HR_SEV_REF) / HR_SEV_RANGE
    else:  # spo2
        raw = (SPO2_SEV_REF - base_value) / SPO2_SEV_RANGE
    raw = max(0.0, min(1.0, raw))   # clip to [0,1] before clinical noise
    # Box-Muller normal sample for clinical uncertainty
    while True:
        u1, u2 = random.random(), random.random()
        if u1 > 1e-10:
            break
    noise = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
    return raw + SIGMA_CLINICAL * noise


# ---------------------------------------------------------------------------

def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def normal_sample(mu: float, sigma: float, lo: float, hi: float) -> float:
    """Box-Muller normal sample, clamped to physiological range.
    Falls back to clamp(mu, lo, hi) after 10000 retries (should never happen
    in practice, but avoids an infinite loop on degenerate distributions)."""
    for _ in range(10000):
        u1, u2 = random.random(), random.random()
        if u1 < 1e-10:
            continue
        z = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
        v = mu + sigma * z
        if lo <= v <= hi:
            return v
    # Fallback: clamp mu to valid range (extreme sigma or very tight bounds)
    return clamp(mu, lo, hi)


def add_context_noise(base_value: float, context: str,
                      lo: float, hi: float) -> float:
    """Add Gaussian sensor noise scaled by context quality."""
    sigma = (SIGMA_NOISE_CONTROLLED if context == "controlled"
             else SIGMA_NOISE_NONCONTROLLED)
    while True:
        u1, u2 = random.random(), random.random()
        if u1 < 1e-10:
            continue  # retry instead of substituting a deterministic value
        noise = math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)
        return round(clamp(base_value + sigma * noise, lo, hi), 2)


def generate_episode(ep_idx: int, is_emergency: bool, context: str) -> dict:
    """Generate one synthetic episode with context-dependent sensor noise."""
    bio_type = random.choice(["hr", "spo2"])

    if is_emergency:
        if bio_type == "hr":
            # True physiological HR in emergency range
            base  = normal_sample(130.0, 8.0, 121.0, 155.0)
            unit  = "bpm"
            lo, hi = 30.0, 220.0
        else:  # spo2
            base  = normal_sample(87.0,  2.5, 80.0,  93.0)
            unit  = "pct"
            lo, hi = 70.0, 100.0
        precision = round(random.uniform(0.78, 0.90), 2)
    else:
        if bio_type == "hr":
            base  = normal_sample(80.0,  12.0, 55.0, 100.0)
            unit  = "bpm"
            lo, hi = 30.0, 220.0
        else:  # spo2
            base  = normal_sample(97.0,  1.5,  94.0, 100.0)
            unit  = "pct"
            lo, hi = 70.0, 100.0
        precision = round(random.uniform(0.82, 0.92), 2)

    # Ground truth — derived from TRUE physiology via latent severity model.
    # The DTA receives only `observed` (noisy); `severity`, `gt_prob`, `gt`
    # are computed here and stored in the CSV but NEVER re-derived inside the
    # JaCaMo pipeline.  This eliminates structural leakage between GT and DTA.
    severity = compute_severity(bio_type, base)
    gt_prob  = sigmoid(BETA * (severity - THETA))
    gt_label = 1 if random.random() < gt_prob else 0

    # Observed value = true physiology + context-dependent sensor noise
    observed = add_context_noise(base, context, lo, hi)

    return {
        "episode":   ep_idx,
        "type":      bio_type,
        "value":     observed,        # noisy sensor reading — only this reaches DTA
        "unit":      unit,
        "precision": precision,
        "context":   context,
        "gt":        gt_label,        # probabilistic GT label (0/1)
        "gt_prob":   round(gt_prob, 4),
        "severity":  round(clamp(severity, 0.0, 1.5), 4),
    }


def main() -> None:
    episodes = []
    n_emergency = 0

    # Context-switch state machine
    context_state = "controlled"
    context_timer = 0
    next_switch   = random.uniform(CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX)
    context_counts = {"controlled": 0, "noncontrolled": 0}

    for i in range(N_EPISODES):
        # Advance context timer; switch if threshold reached
        if context_timer >= next_switch:
            context_state = ("noncontrolled" if context_state == "controlled"
                             else "controlled")
            context_timer = 0
            next_switch   = random.uniform(CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX)

        is_emergency = random.random() < EMERGENCY_RATE
        if is_emergency:
            n_emergency += 1

        episodes.append(generate_episode(i, is_emergency, context_state))
        context_counts[context_state] += 1
        context_timer += 1   # 1 episode ≈ 1 second

    n_gt = sum(ep["gt"] for ep in episodes)

    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["episode", "type", "value", "unit", "precision",
                           "context", "gt", "gt_prob", "severity"])
        writer.writeheader()
        writer.writerows(episodes)

    print(f"Generated {N_EPISODES} episodes → {CSV_PATH}")
    print(f"  Emergency seeded (physio dist)  : {n_emergency} ({n_emergency/N_EPISODES*100:.1f} %)")
    print(f"  GT-positive (probabilistic, y=1): {n_gt}  ({n_gt/N_EPISODES*100:.1f} %)")
    print(f"  Controlled    episodes: {context_counts['controlled']}")
    print(f"  Noncontrolled episodes: {context_counts['noncontrolled']}")
    print(f"  Sensor noise: controlled σ={SIGMA_NOISE_CONTROLLED}, "
          f"noncontrolled σ={SIGMA_NOISE_NONCONTROLLED}")
    print(f"  GT model: sigmoid(β={BETA}·(s−{THETA})), σ_clinical={SIGMA_CLINICAL}")
    print()
    print("Next steps:")
    print("  ./gradlew runExperiment   # replays CSV through JaCaMo agent")
    print("  python3 tools/analyze_trl4.py   # computes F1-score per context")


if __name__ == "__main__":
    main()
