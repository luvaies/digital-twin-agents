#!/usr/bin/env python3
"""
Temporal experiment (reduced, standalone) — effect of confirmation and trend
============================================================================
Simulates per-patient HR/SpO2 time series and replays four alerting
variants WITHOUT running the JaCaMo multi-agent system.  Standard library only
(Python 3.10+).

Sources of truth (rules are transcribed, not re-tuned). Transcription updated
on 2026-11-12 to the code of the review of 2026-11-07..11 (phases F-K); the
version of 2026-11-03 transcribed the code before that review.
  - src/agt/inc/common_monitoring.asl   deviation_score, trend_candidate +
                                        trend_priority (trend_score),
                                        calculate_risk (missing trend ->
                                        deviation; unknown ambient = bad),
                                        risk_action, alert life cycle
                                        (alert_open/direction/tier,
                                        alert_covers, close_alert_if_normal),
                                        hand-over (history and open alerts move
                                        with the patient; counters reset)
  - src/agt/controlled_env_agent.asl    thresholds, direct alerts,
                                        environment_weight/env_weight
  - src/agt/non_controlled_env_agent.asl thresholds, confirmation counters
                                        (reset_counter_if_normal,
                                        reset_opposite_counter, check_alert,
                                        maybe_escalate), weights
  - src/agt/emergency_coordinator.asl   classify_severity,
                                        resolve_final_severity (CBR not
                                        modelled; see ASSUMPTIONS)
  - src/agt/experiment_runner.asl + log_csv.java (RiskScore > 0.50)
                                        -> equivalent static rule "single"
  - tools/generate_episodes.py          normal distributions, sensor noise,
                                        context switching 15-25 steps

Design (unchanged from 2026-11-03; see ASSUMPTIONS for gaps filled):
  30 seeds (0..29) x 200 patients x 300 steps; one HR + one SpO2 reading/step.
  50 % of patients: one deterioration episode, onset ~ U{50..220}, 40 steps,
  biomarker HR or SpO2 (50/50), linear ramp normal -> target (HR=130 /
  SpO2=87), plateau until the end, then back to normal.

Variants (alert decisions):
  baseline       HR > 100 or SpO2 < 94                 (NEWS2-like)
  single         SpO2 < 90 or HR > 130 or HR < 40      (experiment_runner)
  confirm        the monitoring agents: direct alerts at home, confirmation
                 counters outdoors, one open alert per biomarker
Severity analysis of the confirm alerts ("confirm_severity", replaces the
former trend_confirm variant, which required RiskScore > 0.50 to alert -- a
filter no agent applies): the final severity the coordinator assigns
(max of threshold severity and risk level), computed with the trend term and,
for comparison, with the trend weight moved to the deviation term.

Usage:
  python3 tools/temporal_experiment.py            # run + write results
  python3 tools/temporal_experiment.py --test     # run unit tests only
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "tools" / "temporal_results.json"
OUT_MD = ROOT / "tools" / "temporal_results.md"
LOG_CSV = ROOT / "experiment_log.csv"

# ---------------------------------------------------------------------------
# Experimental design (fixed a priori)
# ---------------------------------------------------------------------------
SEEDS = list(range(30))
N_PATIENTS = 200
N_STEPS = 300
DETERIORATION_RATE = 0.50
ONSET_MIN, ONSET_MAX = 50, 220          # inclusive, uniform integer
EPISODE_LEN = 40
RAMP_LEN = 20                            # ASSUMPTION: ramp 20 steps, plateau 20
POST_WINDOW = 10                         # detection window extends 10 steps
FA_REFRACTORY = 20                       # new alert only after 20 quiet steps
HR_TARGET, SPO2_TARGET = 130.0, 87.0

# --- From generate_episodes.py
CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX = 15, 25
SIGMA_NOISE = {"controlled": 2.0, "noncontrolled": 5.0}
HR_NORMAL = (80.0, 12.0, 55.0, 100.0)    # mu, sigma, lo, hi
SPO2_NORMAL = (97.0, 1.5, 94.0, 100.0)
HR_CLAMP = (30.0, 220.0)
SPO2_CLAMP = (70.0, 100.0)

# --- From the agents (identical for spo2/hr in both monitoring agents)
THR = {
    ("spo2", "critical"): 85, ("spo2", "low"): 90,
    ("hr", "critical_low"): 35, ("hr", "critical_high"): 150,
    ("hr", "low"): 40, ("hr", "high"): 130,
}

# --- From common_monitoring.asl
RISK_WEIGHT = {
    "spo2": {"deviation": 0.45, "trend": 0.25, "environment": 0.30},
    "hr": {"deviation": 0.50, "trend": 0.25, "environment": 0.25},
}
RISK_TREND_MIN_HISTORY = 5               # also the history length cap (limitN)
# risk_action/2 (common_monitoring.asl); used by resolve_final_severity
RISK_CRITICAL, RISK_URGENT = 0.80, 0.60
# emergency_coordinator.asl critical_threshold/3 (urgent_threshold/3 equals
# the agents' low/high thresholds, so every HR/SpO2 alert is at least urgent)
COORD_CRITICAL = {("spo2", "low"): 85, ("hr", "low"): 35, ("hr", "high"): 150}

# environment_weight / env_weight per agent
AGENT_WEIGHTS = {
    "controlled": {
        "environment_weight": {"controlled": 0.98, "noncontrolled": 0.85},
        "env_weight": {"good": 1.00, "bad": 0.90},
    },
    "noncontrolled": {
        "environment_weight": {"controlled": 0.85, "noncontrolled": 0.70},
        "env_weight": {"good": 0.95, "bad": 0.75},
    },
}
ENV_STATUS = "good"                      # ASSUMPTION (see ASSUMPTIONS)

VARIANTS = ["baseline", "single", "confirm"]
CONTEXTS = ["controlled", "noncontrolled"]
SEVERITIES = ["critical", "urgent"]

ASSUMPTIONS = [
    "Normal (non-deteriorating) true values are drawn i.i.d. at every step from "
    "the generate_episodes.py truncated normals: HR~N(80,12) in [55,100], "
    "SpO2~N(97,1.5) in [94,100]; sensor noise sigma=2.0 (controlled) / 5.0 "
    "(noncontrolled), clamped to [30,220] / [70,100] and rounded to 2 decimals.",
    "Deterioration ramp: the user design does not fix the ramp length. It is set "
    "a priori to 20 steps of linear ramp + 20 steps of plateau. During the ramp "
    "true = (1-a)*normal_draw + a*target with a = k/20 (k = 0..19); plateau a = 1. "
    "The non-affected biomarker keeps normal draws.",
    "Episode occupies steps [onset, onset+39]; detection window is "
    "[onset, onset+49] (end + 10). Delay = first alert step in window - onset.",
    "Context starts 'controlled' per patient and switches after U(15,25) steps, "
    "exactly as the generate_episodes.py state machine.",
    "Readings in controlled context go to controlled_env_agent (Environment="
    "controlled); in noncontrolled context to non_controlled_env_agent "
    "(Environment=noncontrolled). On a change of context the hand-over moves "
    "the history and the open alerts (with tier and direction) to the incoming "
    "agent and the incoming agent resets its confirmation counters; the "
    "hand-over is assumed to complete before the next reading (as in every "
    "scenario run without injected faults).",
    "Alert life cycle as in common_monitoring.asl: at most one open alert per "
    "biomarker; a reading of the same or a lower tier in the same direction does "
    "not alert again (outdoors it does not advance the counter either); a higher "
    "tier, or a confirmed opposite direction, raises a new alert; the alert "
    "closes when the value returns to the normal range. The coordinator is "
    "assumed to answer every alert (no delivery failure, no retries); open "
    "alerts close on the value, not on the coordinator's reply.",
    "env_status is fixed to 'good' for both agents: the ambient sensors of each "
    "environment are assumed to report good values before the biomarker "
    "readings of each step (in the JaCaMo cross-check the driver pushes them). "
    "An 'unknown' ambient would be scored as 'bad'.",
    "trend_score uses the explicit priority of common_monitoring.asl "
    "(1.00 > 0.75 > 0.25 > 0.50 > 0.00); a pattern no clause covers is "
    "'indeterminate' and, like a history shorter than 5 readings, gives its "
    "weight to the deviation term. The risk score never blocks an alert.",
    "confirm_severity: for every confirm alert, threshold severity = critical if "
    "beyond the coordinator's critical thresholds (SpO2 < 85, HR < 35 or > 150), "
    "otherwise urgent; final severity = critical if the threshold severity is "
    "critical or RiskScore >= 0.80, otherwise urgent (warning cannot occur for "
    "HR/SpO2 alerts, so intensive monitoring is never requested). The CBR "
    "adjustment (it can raise urgent to critical) is not modelled; it depends on "
    "follow-up outcomes stored by the coordinator and is measured only in the "
    "JaCaMo cross-check. 'no_trend' repeats the computation with the trend "
    "weight moved to the deviation term, to isolate what the trend changes.",
    "Episode-level metrics are attributed to the context active at onset; false "
    "alarms to the context active at the alert step; FA denominators are the "
    "steps outside detection windows in that context.",
    "A new alert event is an alerting step with no alert in the previous 20 "
    "steps; it is a false alarm if it lies outside any detection window.",
]


# ---------------------------------------------------------------------------
# Random helpers (same Box-Muller scheme as generate_episodes.py)
# ---------------------------------------------------------------------------
def _std_normal(rng: random.Random) -> float:
    while True:
        u1, u2 = rng.random(), rng.random()
        if u1 >= 1e-10:
            return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)


def normal_sample(rng: random.Random, mu: float, sigma: float,
                  lo: float, hi: float) -> float:
    for _ in range(10000):
        v = mu + sigma * _std_normal(rng)
        if lo <= v <= hi:
            return v
    return max(lo, min(hi, mu))


def add_noise(rng: random.Random, base: float, context: str,
              lo: float, hi: float) -> float:
    v = base + SIGMA_NOISE[context] * _std_normal(rng)
    return round(max(lo, min(hi, v)), 2)


# ---------------------------------------------------------------------------
# Patient simulation
# ---------------------------------------------------------------------------
def simulate_patient(rng: random.Random) -> dict:
    has_det = rng.random() < DETERIORATION_RATE
    onset = bio = None
    if has_det:
        onset = rng.randint(ONSET_MIN, ONSET_MAX)
        bio = rng.choice(["hr", "spo2"])

    ctx = "controlled"
    timer = 0
    next_switch = rng.uniform(CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX)

    contexts, hr_obs, spo2_obs = [], [], []
    for t in range(N_STEPS):
        if timer >= next_switch:
            ctx = "noncontrolled" if ctx == "controlled" else "controlled"
            timer = 0
            next_switch = rng.uniform(CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX)

        hr_true = normal_sample(rng, *HR_NORMAL)
        spo2_true = normal_sample(rng, *SPO2_NORMAL)
        if has_det and onset <= t < onset + EPISODE_LEN:
            k = t - onset
            a = k / RAMP_LEN if k < RAMP_LEN else 1.0
            if bio == "hr":
                hr_true = (1 - a) * hr_true + a * HR_TARGET
            else:
                spo2_true = (1 - a) * spo2_true + a * SPO2_TARGET

        contexts.append(ctx)
        hr_obs.append(add_noise(rng, hr_true, ctx, *HR_CLAMP))
        spo2_obs.append(add_noise(rng, spo2_true, ctx, *SPO2_CLAMP))
        timer += 1

    return dict(has_det=has_det, onset=onset, bio=bio, contexts=contexts,
                hr=hr_obs, spo2=spo2_obs)


# ---------------------------------------------------------------------------
# Rules transcribed from the .asl files
# ---------------------------------------------------------------------------
def deviation_score(typ: str, v: float) -> float | None:
    """common_monitoring.asl deviation_score/3 (spo2, hr)."""
    if typ == "spo2":
        crit, low = THR[("spo2", "critical")], THR[("spo2", "low")]
        if v < crit:
            return 1.00
        if crit <= v < low:
            return 0.75
        if low <= v < 94:
            return 0.50
        if 94 <= v < 96:
            return 0.25
        if v >= 96:
            return 0.00
        return None
    cl, ch = THR[("hr", "critical_low")], THR[("hr", "critical_high")]
    lo, hi = THR[("hr", "low")], THR[("hr", "high")]
    if v < cl:
        return 1.00
    if v > ch:
        return 1.00
    if cl <= v < lo:
        return 0.75
    if hi < v <= ch:
        return 0.75
    if lo <= v < 50:
        return 0.50
    if 110 < v <= hi:
        return 0.50
    if 50 <= v < 60:
        return 0.25
    if 100 < v <= 110:
        return 0.25
    if 60 <= v <= 100:
        return 0.00
    return None


def trend_score(typ: str, hist: list[float]) -> float | None:
    """common_monitoring.asl trend_score/3; hist = [most_recent, previous, ...].
    Returns None when no clause matches (the Jason rule fails)."""
    if len(hist) < 2:
        return 0.50                       # fallback clauses for [] and [_]
    v1, v2 = hist[0], hist[1]
    v3 = hist[2] if len(hist) >= 3 else None
    d = abs(v1 - v2)
    if typ == "spo2":
        if v1 < v2 and v2 - v1 > 3 and v1 < 94:
            return 1.00
        if v3 is not None and v1 < v2 < v3 and v1 < 94:
            return 0.75
        if v1 > v2 and v1 < 94:
            return 0.25
        if d < 2 and v1 < 94:
            return 0.50
        if d < 2 and v1 >= 94:
            return 0.00
        return None
    # hr
    if v1 > v2 and v1 - v2 > 20 and v1 > 100:
        return 1.00
    if v1 < v2 and v2 - v1 > 15 and v1 < 60:
        return 1.00
    if v3 is not None and ((v1 > v2 > v3 and v1 > 100) or
                           (v1 < v2 < v3 and v1 < 60)):
        return 0.75
    if (v1 < v2 and v1 > 100) or (v1 > v2 and v1 < 60):
        return 0.25
    if d < 10 and (v1 < 60 or v1 > 100):
        return 0.50
    if d < 10 and 60 <= v1 <= 100:
        return 0.00
    return None


def calculate_risk(typ: str, value: float, hist: list[float], agent: str,
                   environment: str, env_status: str = ENV_STATUS,
                   use_trend: bool = True) -> tuple[float, str]:
    """calculate_risk/8 of common_monitoring.asl. Returns (RiskScore,
    TrendState). Never fails: a missing trend (insufficient_history,
    indeterminate) gives its weight to the deviation term; an unknown ambient
    uses the penalty of 'bad' with the normal weight. use_trend=False forces
    the trend weight onto deviation (analysis only, not an agent behaviour)."""
    w = RISK_WEIGHT[typ]
    aw = AGENT_WEIGHTS[agent]
    status = env_status if env_status in aw["env_weight"] else "bad"
    penalty = 1.0 - aw["environment_weight"][environment] * aw["env_weight"][status]
    dev = deviation_score(typ, value)
    if len(hist) < RISK_TREND_MIN_HISTORY:
        state, tr = "insufficient_history", None
    else:
        tr = trend_score(typ, hist)
        state = "available" if tr is not None else "indeterminate"
    if not use_trend or state != "available":
        tr_w, tr = 0.0, 0.0
    else:
        tr_w = w["trend"]
    total = w["deviation"] + w["trend"] + w["environment"]
    r = ((w["deviation"] + (w["trend"] - tr_w)) * dev + tr_w * tr
         + w["environment"] * penalty) / total
    return r, state


def calculate_risk_score(typ: str, value: float, hist: list[float],
                         agent: str, environment: str,
                         env_status: str = ENV_STATUS) -> float:
    return calculate_risk(typ, value, hist, agent, environment, env_status)[0]


def threshold_severity(typ: str, v: float) -> str:
    """classify_severity/5 of the coordinator for an HR/SpO2 alert value."""
    if typ == "spo2":
        return "critical" if v < COORD_CRITICAL[("spo2", "low")] else "urgent"
    if v < COORD_CRITICAL[("hr", "low")] or v > COORD_CRITICAL[("hr", "high")]:
        return "critical"
    return "urgent"


def final_severity(thr_sev: str, risk: float) -> str:
    """resolve_final_severity/4 (thresholds for HR/SpO2 alerts are >= urgent)."""
    return "critical" if thr_sev == "critical" or risk >= RISK_CRITICAL else "urgent"


def baseline_alert(hr: float, spo2: float) -> bool:
    return hr > 100 or spo2 < 94


def single_reading_alert(typ: str, v: float) -> bool:
    if typ == "spo2":
        return v < THR[("spo2", "low")]
    return v > THR[("hr", "high")] or v < THR[("hr", "low")]


def single_alert(hr: float, spo2: float) -> bool:
    return single_reading_alert("hr", hr) or single_reading_alert("spo2", spo2)


def direction_for(typ: str, v: float) -> str | None:
    """alert_direction_for/3."""
    if typ == "spo2":
        return "low" if v < THR[("spo2", "low")] else None
    if v < THR[("hr", "low")]:
        return "low"
    if v > THR[("hr", "high")]:
        return "high"
    return None


def alert_tier(typ: str, v: float) -> int:
    """alert_tier/3 (agent thresholds)."""
    if typ == "spo2":
        return 2 if v < THR[("spo2", "critical")] else 1
    return 2 if (v < THR[("hr", "critical_low")]
                 or v > THR[("hr", "critical_high")]) else 1


def in_normal_range(typ: str, v: float) -> bool:
    if typ == "spo2":
        return v >= THR[("spo2", "low")]
    return THR[("hr", "low")] <= v <= THR[("hr", "high")]


class Monitoring:
    """The two monitoring agents as one patient-level state machine.

    The state that the hand-over moves (history, open alerts with tier and
    direction) is shared; the confirmation counters belong to the
    non-controlled agent and are reset when it becomes active (and by the
    hand-over in general). process() returns the alert raised for a reading,
    or None: dict(typ, value, tier, environment, risk, trend_state)."""

    def __init__(self) -> None:
        self.hist = {"hr": [], "spo2": []}
        self.open = {}                 # typ -> (tier, direction)
        self.env = None
        self.reset_counters()

    def reset_counters(self) -> None:
        self.low_count_spo2 = 0
        self.high_count_hr = 0
        self.low_count_hr = 0

    def set_environment(self, env: str) -> None:
        if env != self.env:
            self.env = env
            self.reset_counters()      # !reset_confirmation_counters on ACTIVE

    def covers(self, typ: str, tier: int, v: float) -> bool:
        """alert_covers/3."""
        if typ not in self.open:
            return False
        o_tier, o_dir = self.open[typ]
        return direction_for(typ, v) == o_dir and o_tier >= tier

    # --- non_controlled_env_agent.asl, counters
    def _reset_if_normal(self, typ: str, v: float) -> None:
        if typ == "spo2":
            if v >= THR[("spo2", "low")]:
                self.low_count_spo2 = 0
        elif THR[("hr", "low")] <= v <= THR[("hr", "high")]:
            self.high_count_hr = 0
            self.low_count_hr = 0

    def _reset_opposite(self, typ: str, v: float) -> None:
        if typ == "hr":
            if v > THR[("hr", "high")]:
                self.low_count_hr = 0
            elif v < THR[("hr", "low")]:
                self.high_count_hr = 0

    def _check_controlled(self, typ: str, v: float) -> bool:
        if typ == "spo2":
            if v < THR[("spo2", "critical")] and not self.covers(typ, 2, v):
                return True
            return v < THR[("spo2", "low")] and not self.covers(typ, 1, v)
        if ((v > THR[("hr", "critical_high")] or v < THR[("hr", "critical_low")])
                and not self.covers(typ, 2, v)):
            return True
        if v > THR[("hr", "high")] and not self.covers(typ, 1, v):
            return True
        return v < THR[("hr", "low")] and not self.covers(typ, 1, v)

    def _check_noncontrolled(self, typ: str, v: float) -> bool:
        """check_alert + maybe_escalate (intensive monitoring never active for
        HR/SpO2, see ASSUMPTIONS). Plan order as in the .asl file."""
        if typ == "spo2":
            crit, low = THR[("spo2", "critical")], THR[("spo2", "low")]
            if v < crit and not self.covers(typ, 2, v):
                self.low_count_spo2 += 1
                return self.low_count_spo2 >= 2
            if crit <= v < low and not self.covers(typ, 1, v):
                self.low_count_spo2 += 1
                return self.low_count_spo2 >= 3
            return False
        hc, lc = THR[("hr", "critical_high")], THR[("hr", "critical_low")]
        hi, lo = THR[("hr", "high")], THR[("hr", "low")]
        if v > hc and not self.covers(typ, 2, v):
            self.high_count_hr += 1
            return self.high_count_hr >= 2
        if v < lc and not self.covers(typ, 2, v):
            self.low_count_hr += 1
            return self.low_count_hr >= 2
        if hi < v <= hc and not self.covers(typ, 1, v):
            self.high_count_hr += 1
            return self.high_count_hr >= 3
        if lc <= v < lo and not self.covers(typ, 1, v):
            self.low_count_hr += 1
            return self.low_count_hr >= 3
        return False

    def process(self, typ: str, v: float) -> dict | None:
        """process_reading of the active agent (self.env)."""
        self.hist[typ] = ([v] + self.hist[typ])[:RISK_TREND_MIN_HISTORY]
        if self.env == "noncontrolled":
            self._reset_if_normal(typ, v)
            self._reset_opposite(typ, v)
        if typ in self.open and in_normal_range(typ, v):     # close_alert_if_normal
            del self.open[typ]
        fire = (self._check_controlled(typ, v) if self.env == "controlled"
                else self._check_noncontrolled(typ, v))
        if not fire:
            return None
        # !escalate: risk with the current history, then alert_open
        risk, state = calculate_risk(typ, v, self.hist[typ], self.env, self.env)
        risk_nt, _ = calculate_risk(typ, v, self.hist[typ], self.env, self.env,
                                    use_trend=False)
        tier = alert_tier(typ, v)
        self.open[typ] = (tier, direction_for(typ, v))
        thr_sev = threshold_severity(typ, v)
        return dict(typ=typ, value=v, tier=tier, environment=self.env,
                    risk=risk, trend_state=state, risk_no_trend=risk_nt,
                    severity=final_severity(thr_sev, risk),
                    severity_no_trend=final_severity(thr_sev, risk_nt),
                    threshold_severity=thr_sev)


def run_variants(p: dict) -> tuple[dict, list, int]:
    """Per-step alert lists for each variant, the list of confirm alerts
    (with step) and the number of confirm alerts."""
    mon = Monitoring()
    out = {v: [] for v in VARIANTS}
    events = []
    for t in range(N_STEPS):
        ctx, hr, sp = p["contexts"][t], p["hr"][t], p["spo2"][t]
        out["baseline"].append(baseline_alert(hr, sp))
        out["single"].append(single_alert(hr, sp))
        mon.set_environment(ctx)
        fired = False
        for typ, v in (("spo2", sp), ("hr", hr)):
            ev = mon.process(typ, v)
            if ev is not None:
                ev["step"] = t
                events.append(ev)
                fired = True
        out["confirm"].append(fired)
    return out, events, len(events)


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _empty_acc() -> dict:
    return {c: dict(episodes=0, detected=0, delays=[], fa=0, steps_out=0)
            for c in CONTEXTS + ["all"]}


def score_patient(p: dict, alerts: list[bool], acc: dict) -> None:
    win = None
    if p["has_det"]:
        win = (p["onset"], p["onset"] + EPISODE_LEN - 1 + POST_WINDOW)
        c0 = p["contexts"][p["onset"]]
        delay = None
        for t in range(win[0], min(win[1], N_STEPS - 1) + 1):
            if alerts[t]:
                delay = t - p["onset"]
                break
        for c in (c0, "all"):
            acc[c]["episodes"] += 1
            if delay is not None:
                acc[c]["detected"] += 1
                acc[c]["delays"].append(delay)

    last_alert = -10 ** 9
    for t in range(N_STEPS):
        inside = win is not None and win[0] <= t <= win[1]
        ctx = p["contexts"][t]
        if not inside:
            acc[ctx]["steps_out"] += 1
            acc["all"]["steps_out"] += 1
        if alerts[t]:
            new_event = (t - last_alert) > FA_REFRACTORY
            last_alert = t
            if new_event and not inside:
                acc[ctx]["fa"] += 1
                acc["all"]["fa"] += 1


def seed_metrics(acc: dict) -> dict:
    res = {}
    for c, a in acc.items():
        res[c] = dict(
            episodes=a["episodes"],
            detected=a["detected"],
            detection_rate=(a["detected"] / a["episodes"]) if a["episodes"] else None,
            delay_mean=statistics.fmean(a["delays"]) if a["delays"] else None,
            delay_median=statistics.median(a["delays"]) if a["delays"] else None,
            fa=a["fa"],
            steps_outside=a["steps_out"],
            fa_per_1000=(1000.0 * a["fa"] / a["steps_out"]) if a["steps_out"] else None,
        )
    return res


def _window(p: dict):
    if not p["has_det"]:
        return None
    return (p["onset"], p["onset"] + EPISODE_LEN - 1 + POST_WINDOW)


def _empty_sev() -> dict:
    """Counts of confirm alerts by group and severity (with/without trend)."""
    return {g: dict(severity={s: 0 for s in SEVERITIES},
                    severity_no_trend={s: 0 for s in SEVERITIES},
                    raised_by_risk=0)
            for g in ("detecting", "in_window", "outside")}


def score_severity(p: dict, events: list, acc: dict) -> None:
    """detecting: the first confirm alert inside the detection window (the one
    that counts for detection and delay); in_window: every confirm alert inside
    the window; outside: every confirm alert outside any window (false-alarm
    alerts, counted without the refractory period)."""
    win = _window(p)
    first = True
    for ev in events:
        inside = win is not None and win[0] <= ev["step"] <= win[1]
        groups = ["in_window"] if inside else ["outside"]
        if inside and first:
            groups.append("detecting")
            first = False
        for g in groups:
            for k in ("severity", "severity_no_trend"):
                acc[g][k][ev[k]] += 1
            if ev["threshold_severity"] == "urgent" and ev["severity"] == "critical":
                acc[g]["raised_by_risk"] += 1


def run_seed(seed: int) -> dict:
    rng = random.Random(seed)
    accs = {v: _empty_acc() for v in VARIANTS}
    sev = _empty_sev()
    n_alerts = indeterminate = 0
    for _ in range(N_PATIENTS):
        p = simulate_patient(rng)
        alerts, events, n = run_variants(p)
        n_alerts += n
        indeterminate += sum(1 for e in events if e["trend_state"] == "indeterminate")
        score_severity(p, events, sev)
        for v in VARIANTS:
            score_patient(p, alerts[v], accs[v])
    return dict(seed=seed,
                metrics={v: seed_metrics(accs[v]) for v in VARIANTS},
                confirm_severity=sev,
                confirm_alerts=n_alerts,
                confirm_alerts_trend_indeterminate=indeterminate)


def _agg(xs: list) -> dict:
    xs = [x for x in xs if x is not None]
    if not xs:
        return dict(mean=None, sd=None, n=0)
    return dict(mean=statistics.fmean(xs),
                sd=statistics.stdev(xs) if len(xs) > 1 else 0.0, n=len(xs))


def aggregate(per_seed: list[dict]) -> dict:
    keys = ["episodes", "detected", "detection_rate", "delay_mean",
            "delay_median", "fa_per_1000"]
    agg = {}
    for v in VARIANTS:
        agg[v] = {}
        for c in ["all"] + CONTEXTS:
            agg[v][c] = {k: _agg([s["metrics"][v][c][k] for s in per_seed])
                         for k in keys}
    return agg


def aggregate_severity(per_seed: list[dict]) -> dict:
    out = {}
    for g in ("detecting", "in_window", "outside"):
        alerts, crit, raised, crit_nt = [], [], [], []
        for sd in per_seed:
            c = sd["confirm_severity"][g]
            n = sum(c["severity"].values())
            alerts.append(n)
            crit.append(c["severity"]["critical"] / n if n else None)
            crit_nt.append(c["severity_no_trend"]["critical"] / n if n else None)
            raised.append(c["raised_by_risk"] / n if n else None)
        out[g] = dict(alerts=_agg(alerts), critical=_agg(crit),
                      critical_no_trend=_agg(crit_nt), raised_by_risk=_agg(raised))
    tot = sum(sd["confirm_alerts"] for sd in per_seed)
    ind = sum(sd["confirm_alerts_trend_indeterminate"] for sd in per_seed)
    out.update(alerts_total=tot, indeterminate_total=ind,
               indeterminate_fraction=(ind / tot) if tot else 0.0)
    return out


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _fmt(d: dict, nd: int = 3) -> str:
    if d["mean"] is None:
        return "n/a"
    return f"{d['mean']:.{nd}f} ± {d['sd']:.{nd}f}"


def write_markdown(res: dict, path: Path) -> None:
    agg = res["aggregate"]
    L = ["# Temporal experiment — results", "",
         f"Design: {len(SEEDS)} seeds × {N_PATIENTS} patients × {N_STEPS} steps; "
         f"{int(DETERIORATION_RATE*100)} % patients with one {EPISODE_LEN}-step "
         f"deterioration (ramp {RAMP_LEN} + plateau {EPISODE_LEN-RAMP_LEN}; "
         f"HR→{HR_TARGET:.0f} or SpO2→{SPO2_TARGET:.0f}). "
         "Values are mean ± SD across seeds.", "",
         "Rules transcribed from the code of the review of 2026-11-07..11 "
         "(phases F–K), transcription updated on 2026-11-12. The results of "
         "2026-11-03 used the code before that review.", ""]
    for c in ["all"] + CONTEXTS:
        L += [f"## Context: {c}", "",
              "| Variant | Episodes/seed | Detected/seed | Detection rate | "
              "Delay mean (steps) | Delay median (steps) | FA / 1000 steps |",
              "|---|---|---|---|---|---|---|"]
        for v in VARIANTS:
            m = agg[v][c]
            L.append(f"| {v} | {_fmt(m['episodes'],1)} | {_fmt(m['detected'],1)} | "
                     f"{_fmt(m['detection_rate'])} | {_fmt(m['delay_mean'],2)} | "
                     f"{_fmt(m['delay_median'],2)} | {_fmt(m['fa_per_1000'],2)} |")
        L.append("")
    cs = res["confirm_severity"]
    L += ["## confirm_severity: severity assigned to the confirm alerts", "",
          "Final severity = max(threshold severity, risk level) as in the "
          "coordinator, without the CBR adjustment. 'Critical' = share of the "
          "alerts of the group triaged critical (mean ± SD across seeds). "
          "'Raised by risk' = share whose threshold severity is urgent but whose "
          "risk score (>= 0.80) makes them critical. 'Without trend' = the same "
          "with the trend weight moved to the deviation term.", "",
          "| Group | Alerts/seed | Critical | Raised by risk | Critical without trend |",
          "|---|---|---|---|---|"]
    for g, label in (("detecting", "first alert in the detection window"),
                     ("in_window", "all alerts in detection windows"),
                     ("outside", "alerts outside any window (false alarms)")):
        m = cs[g]
        L.append(f"| {label} | {_fmt(m['alerts'],1)} | {_fmt(m['critical'])} | "
                 f"{_fmt(m['raised_by_risk'])} | {_fmt(m['critical_no_trend'])} |")
    L += ["", f"Confirm alerts: {cs['alerts_total']} in total; trend "
          f"'indeterminate' (no trend rule covers the pattern; the alert is sent, "
          f"its trend weight goes to deviation) in {cs['indeterminate_total']} "
          f"({100*cs['indeterminate_fraction']:.2f} %).", "",
          "By construction 'raised by risk' is 0 and the trend cannot change "
          "the severity of HR/SpO2 alerts: every such alert is at least urgent "
          "by threshold, and the highest risk score an urgent-by-threshold "
          "alert can reach is 0.74375 (HR outdoors, ambient bad, trend 1.00), "
          "below the 0.80 needed for critical (unit test "
          "test_risk_cannot_raise_urgent_hr_spo2). With the current weights the "
          "risk score changes the final severity only for glucose (not "
          "simulated here) and, in the reduced laboratory pipeline, the alert "
          "decision (RiskScore > 0.50).", "",
          "## Assumptions", ""]
    L += [f"{i+1}. {a}" for i, a in enumerate(ASSUMPTIONS)]
    L += ["", "## Static check", "",
          f"single rule on experiment_log.csv: TP/FP/FN = "
          f"{res['static_check']['tp']}/{res['static_check']['fp']}/"
          f"{res['static_check']['fn']}; matches dta_alert column on all rows: "
          f"{res['static_check']['matches_dta_alert']}", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def static_check_log(path: Path = LOG_CSV) -> dict:
    tp = fp = fn = tn = 0
    mismatches = 0
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["event"] != "decision":
                continue
            pred = single_reading_alert(r["type"], float(r["value"]))
            if pred != (r["dta_alert"] == "true"):
                mismatches += 1
            gt = r["gt_emergency"] == "true"
            tp += pred and gt
            fp += pred and not gt
            fn += (not pred) and gt
            tn += (not pred) and (not gt)
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, mismatches=mismatches,
                matches_dta_alert=(mismatches == 0))


def main() -> None:
    per_seed = []
    for s in SEEDS:
        per_seed.append(run_seed(s))
        print(f"  seed {s:2d} done", file=sys.stderr)
    res = dict(
        transcription="code of the review of 2026-11-07..11 (phases F-K); "
                      "updated 2026-11-12",
        design=dict(seeds=SEEDS, patients=N_PATIENTS, steps=N_STEPS,
                    deterioration_rate=DETERIORATION_RATE,
                    onset=[ONSET_MIN, ONSET_MAX], episode_len=EPISODE_LEN,
                    ramp_len=RAMP_LEN, post_window=POST_WINDOW,
                    fa_refractory=FA_REFRACTORY, hr_target=HR_TARGET,
                    spo2_target=SPO2_TARGET, sigma_noise=SIGMA_NOISE,
                    context_switch=[CONTEXT_SWITCH_MIN, CONTEXT_SWITCH_MAX],
                    env_status=ENV_STATUS),
        assumptions=ASSUMPTIONS,
        aggregate=aggregate(per_seed),
        confirm_severity=aggregate_severity(per_seed),
        static_check=static_check_log(),
        per_seed=per_seed,
    )
    OUT_JSON.write_text(json.dumps(res, indent=2), encoding="utf-8")
    write_markdown(res, OUT_MD)
    print(OUT_MD.read_text(encoding="utf-8"))
    print(f"Written: {OUT_JSON}\n         {OUT_MD}")


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
class TestRules(unittest.TestCase):
    def test_thresholds_single_and_baseline(self):
        self.assertTrue(single_reading_alert("spo2", 89.99))
        self.assertFalse(single_reading_alert("spo2", 90.0))
        self.assertTrue(single_reading_alert("hr", 130.01))
        self.assertFalse(single_reading_alert("hr", 130.0))
        self.assertTrue(single_reading_alert("hr", 39.99))
        self.assertFalse(single_reading_alert("hr", 40.0))
        self.assertTrue(baseline_alert(100.01, 97))
        self.assertFalse(baseline_alert(100.0, 94.0))
        self.assertTrue(baseline_alert(80, 93.99))

    def test_deviation_scores(self):
        self.assertEqual(deviation_score("spo2", 84.9), 1.00)
        self.assertEqual(deviation_score("spo2", 85.0), 0.75)
        self.assertEqual(deviation_score("spo2", 92.0), 0.50)
        self.assertEqual(deviation_score("spo2", 95.0), 0.25)
        self.assertEqual(deviation_score("spo2", 96.0), 0.00)
        self.assertEqual(deviation_score("hr", 151), 1.00)
        self.assertEqual(deviation_score("hr", 140), 0.75)
        self.assertEqual(deviation_score("hr", 130), 0.50)
        self.assertEqual(deviation_score("hr", 105), 0.25)
        self.assertEqual(deviation_score("hr", 80), 0.00)
        self.assertEqual(deviation_score("hr", 37), 0.75)
        self.assertEqual(deviation_score("hr", 34), 1.00)

    def _mon(self, env):
        m = Monitoring()
        m.set_environment(env)
        return m

    def test_controlled_direct_and_life_cycle(self):
        m = self._mon("controlled")
        self.assertIsNotNone(m.process("spo2", 89.0))   # direct alert
        self.assertIsNone(m.process("spo2", 88.0))      # same tier: covered
        ev = m.process("spo2", 84.0)                    # higher tier
        self.assertEqual(ev["tier"], 2)
        self.assertIsNone(m.process("spo2", 91.0))      # closes
        self.assertNotIn("spo2", m.open)
        self.assertIsNotNone(m.process("spo2", 89.0))   # reopens
        self.assertIsNotNone(m.process("hr", 131.0))
        self.assertIsNotNone(m.process("hr", 39.0))     # opposite direction
        self.assertIsNone(m.process("hr", 120.0))

    def test_noncontrolled_confirmations(self):
        m = self._mon("noncontrolled")
        self.assertIsNone(m.process("spo2", 88))
        self.assertIsNone(m.process("spo2", 88))
        self.assertIsNotNone(m.process("spo2", 88))     # 3 confirmations
        self.assertIsNone(m.process("spo2", 88))        # covered, no new alert
        self.assertIsNone(m.process("spo2", 95))        # closes, resets
        self.assertEqual(m.low_count_spo2, 0)
        self.assertIsNone(m.process("spo2", 80))
        self.assertIsNotNone(m.process("spo2", 80))     # critical: 2
        # critical and non-critical share the counter
        m2 = self._mon("noncontrolled")
        m2.process("spo2", 88); m2.process("spo2", 88)
        self.assertEqual(m2.process("spo2", 84)["tier"], 2)
        # HR 160 then 30: opposite directions are not two confirmations
        m3 = self._mon("noncontrolled")
        self.assertIsNone(m3.process("hr", 160))
        self.assertIsNone(m3.process("hr", 30))
        self.assertIsNotNone(m3.process("hr", 30))      # critical low: 2
        # high HR needs 3
        m4 = self._mon("noncontrolled")
        self.assertIsNone(m4.process("hr", 140))
        self.assertIsNone(m4.process("hr", 140))
        self.assertIsNotNone(m4.process("hr", 140))

    def test_hand_over(self):
        # counters reset on a change of environment
        m = self._mon("noncontrolled")
        m.process("spo2", 88); m.process("spo2", 88)
        m.set_environment("controlled"); m.set_environment("noncontrolled")
        self.assertIsNone(m.process("spo2", 88))
        self.assertEqual(m.low_count_spo2, 1)
        # an open alert moves with the patient (no duplicate outdoors)
        m = self._mon("controlled")
        self.assertIsNotNone(m.process("spo2", 89))
        m.set_environment("noncontrolled")
        for _ in range(4):
            self.assertIsNone(m.process("spo2", 88))
        # the history moves too
        self.assertEqual(len(m.hist["spo2"]), 5)

    def test_risk_cannot_raise_urgent_hr_spo2(self):
        """Analytic bound: for an HR/SpO2 alert that is urgent by threshold the
        risk score cannot reach 0.80 (trend at 1.00, worst ambient), so the
        risk never changes the final severity of HR/SpO2 alerts."""
        worst = 0.0
        for typ, dev in (("spo2", 0.75), ("hr", 0.75)):
            w = RISK_WEIGHT[typ]
            for ag, aw in AGENT_WEIGHTS.items():
                pen = 1 - aw["environment_weight"][ag] * aw["env_weight"]["bad"]
                worst = max(worst, w["deviation"] * dev + w["trend"] * 1.0
                            + w["environment"] * pen)
        self.assertAlmostEqual(worst, 0.74375)
        self.assertLess(worst, RISK_CRITICAL)

    def test_severity(self):
        self.assertEqual(threshold_severity("spo2", 84.9), "critical")
        self.assertEqual(threshold_severity("spo2", 88), "urgent")
        self.assertEqual(threshold_severity("hr", 151), "critical")
        self.assertEqual(threshold_severity("hr", 34), "critical")
        self.assertEqual(threshold_severity("hr", 131), "urgent")
        self.assertEqual(final_severity("urgent", 0.80), "critical")
        self.assertEqual(final_severity("urgent", 0.79), "urgent")
        self.assertEqual(final_severity("critical", 0.10), "critical")

    def test_trend_scores(self):
        self.assertEqual(trend_score("spo2", [88, 93, 95]), 1.00)   # rapid drop
        self.assertEqual(trend_score("spo2", [88, 89, 90]), 0.75)   # gradual
        self.assertEqual(trend_score("spo2", [89, 88]), 0.25)       # improving
        self.assertIsNone(trend_score("spo2", [88, 90.5, 89]))      # gap: d in [2,3]
        self.assertEqual(trend_score("hr", [135, 110]), 1.00)
        self.assertEqual(trend_score("hr", [135, 130, 125]), 0.75)
        self.assertEqual(trend_score("hr", [131, 135]), 0.25)
        self.assertIsNone(trend_score("hr", [135, 120, 130]))       # gap
        self.assertEqual(trend_score("hr", [75]), 0.50)

    def test_risk_scores_match_asl_examples(self):
        # hr=140 rising, CASE 1, noncontrolled agent+env, good:
        # 0.50*0.75 + 0.25*1.00 + 0.25*(1-0.70*0.95) = 0.70875
        rs = calculate_risk_score("hr", 140, [140, 115, 100, 90, 80],
                                  "noncontrolled", "noncontrolled")
        self.assertAlmostEqual(rs, 0.70875)
        # spo2=88 stable, controlled agent: 0.45*0.75+0.25*0.5+0.30*0.02
        rs = calculate_risk_score("spo2", 88, [88, 88.5, 88, 90, 91],
                                  "controlled", "controlled")
        self.assertAlmostEqual(rs, 0.4685)
        # CASE 3 (short history) equals experiment_runner formula (controlled
        # runner uses 0.98*0.95; agent uses 0.98*1.00 -> different penalty)
        rs = calculate_risk_score("spo2", 88, [88], "controlled", "controlled")
        self.assertAlmostEqual(rs, 0.70 * 0.75 + 0.30 * 0.02)
        # indeterminate trend: the trend weight goes to deviation (S7 value)
        rs, st = calculate_risk("spo2", 88, [88, 90.5, 89, 95, 96],
                                "controlled", "controlled")
        self.assertEqual(st, "indeterminate")
        self.assertAlmostEqual(rs, 0.70 * 0.75 + 0.30 * 0.02)
        # unknown ambient scores as bad
        self.assertAlmostEqual(
            calculate_risk_score("hr", 140, [140], "noncontrolled",
                                 "noncontrolled", "unknown"),
            calculate_risk_score("hr", 140, [140], "noncontrolled",
                                 "noncontrolled", "bad"))
        # S4b (noncontrolled, ambient bad, stable low): 0.605 in the traces
        self.assertAlmostEqual(
            calculate_risk_score("spo2", 88, [88, 88, 97, 97, 97],
                                 "noncontrolled", "noncontrolled", "bad"), 0.605)
        # S2 (controlled, good, first 88 after 97s): 0.5935 in the traces
        self.assertAlmostEqual(
            calculate_risk_score("spo2", 88, [88, 97, 97, 97, 97],
                                 "controlled", "controlled"), 0.5935)

    def test_single_matches_experiment_log(self):
        if not LOG_CSV.exists():
            self.skipTest("experiment_log.csv not found")
        r = static_check_log()
        self.assertEqual((r["tp"], r["fp"], r["fn"]), (237, 165, 391))
        self.assertTrue(r["matches_dta_alert"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--test", action="store_true", help="run unit tests only")
    args = ap.parse_args()
    if args.test:
        unittest.main(argv=[sys.argv[0], "-v"])
    else:
        result = unittest.main(argv=[sys.argv[0]], exit=False).result
        if not result.wasSuccessful():
            sys.exit("Tests failed; experiment not run.")
        main()
