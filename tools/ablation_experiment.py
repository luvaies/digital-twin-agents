#!/usr/bin/env python3
"""
Ablation experiment for the temporal simulation
===============================================
Implements tools/ABLATION_DESIGN.md (written and committed before this code).
Rules, thresholds, weights, windows, seeds and noise streams are imported from
tools/temporal_experiment.py (te) and tools/temporal_posthoc.py (tp), which are
NOT modified. Standard library only (Python 3.10+).

Variants (design section A):
  full                    te.Monitoring unchanged (+ follow-up observer)
  no_confirmation         home rules (direct alerts) in both environments
  no_handover_reset       fresh monitor at every change of environment
  no_handover_isolated    one monitor per environment, state kept while
                          inactive (ABDT-like approximation with OUR rules; it
                          is NOT an implementation of ABDT)
  per_env_shared_repo     no_handover_isolated with ONE history shared by
                          both monitors (design section H, added 2026-12-03);
                          the decision state is not shared
  no_trend                full with the trend weight moved to deviation
  single                  te single rule (= no_confirmation_no_lifecycle)
  baseline                te NEWS2-like rule (reference only)
  kofn_3_3, kofn_2_3      k of the last n readings beyond threshold
  ewma_0.3, ewma_0.5      EWMA of each biomarker beyond threshold

Usage:
  python3 tools/ablation_experiment.py           # unit tests, full run, write
                                                 # tools/ablation_results.*
  python3 tools/ablation_experiment.py --test    # unit tests only
  python3 tools/ablation_experiment.py --quick   # unit tests + 3 seeds; prints
                                                 # the report, writes nothing
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import temporal_experiment as te  # noqa: E402
import temporal_posthoc as tp  # noqa: E402

OUT_JSON = te.ROOT / "tools" / "ablation_results.json"
OUT_MD = te.ROOT / "tools" / "ablation_results.md"
MAIN_JSON = te.ROOT / "tools" / "temporal_results.json"
POSTHOC_JSON = te.ROOT / "tools" / "temporal_posthoc_results.json"

SCENARIOS = [("iid", None), ("ar_rho_0.80", 0.80), ("ar_rho_0.95", 0.95)]
QUICK_SEEDS = [0, 1, 2]

AGENT_VARIANTS = ["full", "no_confirmation", "no_handover_reset",
                  "no_handover_isolated", "per_env_shared_repo", "no_trend"]
PER_ENV = ("no_handover_isolated", "per_env_shared_repo")
BASELINES = ["kofn_3_3", "kofn_2_3", "ewma_0.3", "ewma_0.5"]
VARIANTS = AGENT_VARIANTS + ["single", "baseline"] + BASELINES
LABEL = {"single": "single (= no_confirmation_no_lifecycle)",
         "baseline": "baseline (NEWS2-like, reference)"}
GROUPS = ["all"] + te.CONTEXTS

KOFN = {"kofn_3_3": (3, 3), "kofn_2_3": (2, 3)}
EWMA = {"ewma_0.3": 0.3, "ewma_0.5": 0.5}
# (biomarker, direction) pairs of the single-reading thresholds
PAIRS = [("spo2", "low"), ("hr", "high"), ("hr", "low")]

FOLLOWUP_CATS = ["improved", "worsened", "stable", "superseded", "lost_env",
                 "truncated", "suspended_at_end"]
OUTCOMES = ("improved", "worsened", "stable")

# Two-sided 95 % t critical values (df 1..30) for the paired intervals.
T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
        2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042]

# Design section E: expected rounded values (all-group unless stated).
EXPECTED = {
    ("iid", "full"): dict(detection_rate=(0.993, 3), delay_mean=(18.34, 2),
                          fa_per_1000=(1.41, 2), fa_controlled=(1.52, 2),
                          fa_noncontrolled=(1.30, 2)),
    ("iid", "single"): dict(detection_rate=(1.000, 3), delay_mean=(10.48, 2),
                            fa_per_1000=(19.40, 2), fa_controlled=(0.78, 2),
                            fa_noncontrolled=(39.55, 2)),
    ("iid", "baseline"): dict(detection_rate=(1.000, 3), delay_mean=(2.76, 2),
                              fa_per_1000=(7.09, 2), fa_controlled=(8.17, 2),
                              fa_noncontrolled=(5.93, 2)),
    ("ar_rho_0.80", "full"): dict(detection_rate=(0.979, 3),
                                  delay_mean=(17.82, 2), fa_per_1000=(5.14, 2)),
    ("ar_rho_0.95", "full"): dict(detection_rate=(0.914, 3),
                                  delay_mean=(18.34, 2), fa_per_1000=(4.12, 2)),
}
# our variant name -> te variant name
TE_NAME = {"baseline": "baseline", "single": "single", "full": "confirm"}


# ---------------------------------------------------------------------------
# Follow-up model (design section B)
# ---------------------------------------------------------------------------
class Ledger:
    """One record per alert event of an agent variant: the follow-up category
    it ends in (design B) and when."""

    def __init__(self) -> None:
        self.alerts: list[dict] = []
        self.unaccounted = 0            # follow-up overwritten without category
        self.hist_mismatch = 0          # C10 (section H): steps whose history differs

    def new(self, step: int, ctx: str, typ: str) -> int:
        self.alerts.append(dict(step=step, ctx=ctx, typ=typ, cat=None,
                                out_step=None, suspended=False,
                                after_suspension=False))
        return len(self.alerts) - 1

    def close(self, aid: int, cat: str, step: int | None = None) -> None:
        rec = self.alerts[aid]
        if rec["cat"] is not None:
            raise AssertionError(f"alert {aid} closed twice ({rec['cat']}, {cat})")
        rec["cat"] = cat
        rec["out_step"] = step
        if cat in OUTCOMES:
            rec["after_suspension"] = rec["suspended"]


class Tracked(te.Monitoring):
    """te.Monitoring plus the follow-up model. observe() never changes the
    decision of te.Monitoring.process(); it only records outcomes."""

    def __init__(self, ledger: Ledger, no_trend: bool = False) -> None:
        super().__init__()
        self.ledger = ledger
        self.no_trend = no_trend
        self.fup: dict[str, list] = {}  # typ -> [alert_id, n]

    def _end(self, typ: str, cat: str, step: int | None) -> None:
        aid, _ = self.fup.pop(typ)
        self.ledger.close(aid, cat, step)

    def observe(self, typ: str, v: float, t: int) -> dict | None:
        # B1: closure on a normal value -> improved
        closing = typ in self.open and te.in_normal_range(typ, v)
        if closing and typ in self.fup:
            self._end(typ, "improved", t)
        # B2
        prev = None if closing else self.open.get(typ)
        ev = self.process(typ, v)
        if ev is not None:
            if self.no_trend:            # design A: risk with use_trend=False
                ev["risk"] = ev["risk_no_trend"]
                ev["severity"] = ev["severity_no_trend"]
            # B3
            if typ in self.fup:
                direction = te.direction_for(typ, v)
                if prev is not None and direction == prev[1] and ev["tier"] > prev[0]:
                    self._end(typ, "worsened", t)
                elif prev is not None and direction != prev[1]:
                    self._end(typ, "superseded", t)
                else:                    # cannot happen with the life cycle
                    self.ledger.unaccounted += 1
                    self.fup.pop(typ)
            aid = self.ledger.new(t, self.env, typ)
            ev["id"] = aid
            self.fup[typ] = [aid, 0]     # B0: reply after this reading
            return ev
        # B4: followup_step
        if typ in self.fup:
            direction = te.direction_for(typ, v)
            o = self.open.get(typ)
            if direction is not None and o is not None and direction != o[1]:
                return None              # clause 1: no count
            self.fup[typ][1] += 1
            if self.fup[typ][1] >= 3:    # followup_window(3), N + 1 >= W
                self._end(typ, "stable", t)
        return None

    def lose_all(self) -> None:
        """no_handover_reset: pending follow-ups at a change of environment."""
        for typ in list(self.fup):
            self._end(typ, "lost_env", None)

    def suspend(self) -> None:
        """no_handover_isolated: the monitor becomes inactive."""
        for aid, _ in self.fup.values():
            self.ledger.alerts[aid]["suspended"] = True

    def finish(self, active: bool) -> None:
        for typ in list(self.fup):
            self._end(typ, "truncated" if active else "suspended_at_end", None)


class NoConfirmation(Tracked):
    """Home rules (direct alerts) in both environments."""

    def _check_noncontrolled(self, typ: str, v: float) -> bool:
        return self._check_controlled(typ, v)


def run_agent(p: dict, variant: str) -> tuple[list[bool], list[dict], Ledger]:
    ledger = Ledger()
    cls = NoConfirmation if variant == "no_confirmation" else Tracked
    no_trend = variant == "no_trend"
    flags, events = [], []
    mons, active, mon = None, None, None
    if variant in PER_ENV:
        mons = {c: cls(ledger, no_trend) for c in te.CONTEXTS}
        for c, m in mons.items():
            m.set_environment(c)
        if variant == "per_env_shared_repo":
            # Section H.1: one history object for both monitors. process()
            # replaces entries of this dict, so both see every reading.
            shared = {"hr": [], "spo2": []}
            for m in mons.values():
                m.hist = shared
    else:
        mon = cls(ledger, no_trend)
    for t in range(te.N_STEPS):
        ctx, hr, sp = p["contexts"][t], p["hr"][t], p["spo2"][t]
        if mons is not None:
            if active is not mons[ctx]:
                if active is not None:
                    active.suspend()
                active = mons[ctx]
                active.reset_counters()  # activation reset (asl 626-631)
            m = active
        else:
            if variant == "no_handover_reset" and mon.env is not None and mon.env != ctx:
                mon.lose_all()
                mon = cls(ledger, no_trend)
            mon.set_environment(ctx)
            m = mon
        fired = False
        for typ, v in (("spo2", sp), ("hr", hr)):
            ev = m.observe(typ, v, t)
            if ev is not None:
                ev["step"] = t
                events.append(ev)
                fired = True
        flags.append(fired)
        if variant in ("full", "per_env_shared_repo"):
            # C10: the history in use equals the last readings of the patient
            # (newest first, at most RISK_TREND_MIN_HISTORY), i.e. full's.
            want = {typ: list(reversed(p[typ][max(0, t - te.RISK_TREND_MIN_HISTORY + 1):t + 1]))
                    for typ in ("spo2", "hr")}
            ledger.hist_mismatch += m.hist != want
    if mons is not None:
        for m in mons.values():
            m.finish(active=(m is active))
    else:
        mon.finish(active=True)
    return flags, events, ledger


# ---------------------------------------------------------------------------
# Variants without agents
# ---------------------------------------------------------------------------
def beyond(typ: str, direction: str, v: float) -> bool:
    if typ == "spo2":
        return v < te.THR[("spo2", "low")]
    if direction == "high":
        return v > te.THR[("hr", "high")]
    return v < te.THR[("hr", "low")]


def _edges(series: dict, alarm) -> tuple[list[bool], list[dict]]:
    """alarm(typ, direction, t) -> bool; events on rising edges."""
    prev = {pair: False for pair in PAIRS}
    flags, events = [], []
    for t in range(len(series["spo2"])):
        fired = False
        for typ, d in PAIRS:
            on = alarm(typ, d, t)
            if on and not prev[(typ, d)]:
                events.append(dict(step=t, typ=typ, direction=d))
                fired = True
            prev[(typ, d)] = on
        flags.append(fired)
    return flags, events


def run_kofn(series: dict, k: int, n: int) -> tuple[list[bool], list[dict]]:
    def alarm(typ, d, t):
        window = series[typ][max(0, t - n + 1):t + 1]
        return sum(beyond(typ, d, v) for v in window) >= k
    return _edges(series, alarm)


def run_ewma(series: dict, lam: float) -> tuple[list[bool], list[dict]]:
    e = {}
    for typ in ("spo2", "hr"):
        xs, out = series[typ], []
        for i, x in enumerate(xs):
            out.append(x if i == 0 else lam * x + (1 - lam) * out[-1])
        e[typ] = out
    return _edges(series, lambda typ, d, t: beyond(typ, d, e[typ][t]))


def run_stateless(series: dict, variant: str) -> tuple[list[bool], list[dict]]:
    """single / baseline: every reading satisfying the rule is an event."""
    flags, events = [], []
    for t in range(len(series["spo2"])):
        sp, hr = series["spo2"][t], series["hr"][t]
        if variant == "single":
            hits = [("spo2", te.single_reading_alert("spo2", sp)),
                    ("hr", te.single_reading_alert("hr", hr))]
        else:
            hits = [("spo2", sp < 94), ("hr", hr > 100)]
        fired = False
        for typ, h in hits:
            if h:
                events.append(dict(step=t, typ=typ))
                fired = True
        flags.append(fired)
    return flags, events


def run_variant(p: dict, variant: str):
    if variant in AGENT_VARIANTS:
        return run_agent(p, variant)
    if variant in KOFN:
        return (*run_kofn(p, *KOFN[variant]), None)
    if variant in EWMA:
        return (*run_ewma(p, EWMA[variant]), None)
    return (*run_stateless(p, variant), None)


# ---------------------------------------------------------------------------
# Metrics (design section C)
# ---------------------------------------------------------------------------
def _ev_acc() -> dict:
    return {g: dict(episodes=0, in_window=0, outside=0, steps_out=0) for g in GROUPS}


def _fu_acc() -> dict:
    return {g: dict(alerts=0, after_suspension=0, outcome_steps=[],
                    **{c: 0 for c in FOLLOWUP_CATS}) for g in GROUPS}


def score_events(p: dict, events: list[dict], acc: dict) -> None:
    """C4 (per episode, context at onset) and C5 (outside, context of step)."""
    win = te._window(p)
    if win is not None:
        c0 = p["contexts"][p["onset"]]
        n_in = sum(1 for e in events if win[0] <= e["step"] <= win[1])
        for g in (c0, "all"):
            acc[g]["episodes"] += 1
            acc[g]["in_window"] += n_in
    for t in range(te.N_STEPS):
        if win is None or not (win[0] <= t <= win[1]):
            for g in (p["contexts"][t], "all"):
                acc[g]["steps_out"] += 1
    for e in events:
        if win is None or not (win[0] <= e["step"] <= win[1]):
            for g in (p["contexts"][e["step"]], "all"):
                acc[g]["outside"] += 1


def score_followups(ledger: Ledger, acc: dict) -> None:
    for rec in ledger.alerts:
        for g in (rec["ctx"], "all"):
            a = acc[g]
            a["alerts"] += 1
            if rec["cat"] is None:
                continue                 # counted by check E5
            a[rec["cat"]] += 1
            if rec["cat"] in OUTCOMES:
                a["outcome_steps"].append(rec["out_step"] - rec["step"])
                a["after_suspension"] += rec["after_suspension"]


def _pct(x: int, n: int):
    return 100.0 * x / n if n else None


def seed_summary(accs: dict) -> dict:
    out = {}
    for v in VARIANTS:
        a = accs[v]
        ev = {g: dict(alerts_per_episode=(e["in_window"] / e["episodes"])
                      if e["episodes"] else None,
                      outside_per_1000=(1000.0 * e["outside"] / e["steps_out"])
                      if e["steps_out"] else None,
                      events_in_window=e["in_window"], events_outside=e["outside"])
              for g, e in a["ev"].items()}
        ch = {g: dict(windows=c["windows"],
                      rate=(c["detected"] / c["windows"]) if c["windows"] else None)
              for g, c in a["chance"].items()}
        fu = None
        if v in AGENT_VARIANTS:
            fu = {}
            for g, f in a["fu"].items():
                n_out = sum(f[c] for c in OUTCOMES)
                d = dict(alerts=f["alerts"], outcomes=n_out,
                         counts={c: f[c] for c in FOLLOWUP_CATS},
                         with_outcome_pct=_pct(n_out, f["alerts"]),
                         after_suspension_pct_of_outcomes=_pct(f["after_suspension"], n_out),
                         outcome_delay_mean=statistics.fmean(f["outcome_steps"])
                         if f["outcome_steps"] else None)
                for c in FOLLOWUP_CATS:
                    d[f"{c}_pct"] = _pct(f[c], f["alerts"])
                fu[g] = d
        out[v] = dict(metrics=te.seed_metrics(a["te"]), events=ev, chance=ch,
                      followup=fu)
    return out


def run_seed(seed: int, rho: float | None) -> dict:
    """Same streams as tp.run_seed: structure (and iid values) from
    Random(seed), AR values from Random(1_000_000 + seed), fictitious onsets
    from Random(2_000_000 + seed), one draw per patient in patient order."""
    srng = random.Random(seed)
    vrng = random.Random(1_000_000 + seed)
    frng = random.Random(2_000_000 + seed)
    accs = {v: dict(te=te._empty_acc(), ev=_ev_acc(), chance=tp._chance_acc(),
                    fu=_fu_acc()) for v in VARIANTS}
    checks = dict(patients=0, e3_mismatch={"full": 0, "no_trend": 0,
                                           "single": 0, "baseline": 0},
                  unaccounted=0, uncategorised=0, sum_mismatch=0,
                  no_trend_severity_diff=0, no_trend_event_count_diff=0,
                  shared=_shared_acc())
    for _ in range(te.N_PATIENTS):
        p = te.simulate_patient(srng)
        fake_onset = frng.randint(te.ONSET_MIN, te.ONSET_MAX)
        if rho is not None:
            p = tp.ar_values(p, vrng, rho)
        ref, _, _ = te.run_variants(p)
        checks["patients"] += 1
        results = {v: run_variant(p, v) for v in VARIANTS}
        # E3
        for v, tev in (("full", "confirm"), ("single", "single"),
                       ("baseline", "baseline")):
            checks["e3_mismatch"][v] += results[v][0] != ref[tev]
        checks["e3_mismatch"]["no_trend"] += results["no_trend"][0] != results["full"][0]
        # C8
        ev_f, ev_n = results["full"][1], results["no_trend"][1]
        if len(ev_f) != len(ev_n):
            checks["no_trend_event_count_diff"] += 1
        checks["no_trend_severity_diff"] += sum(
            a["severity"] != b["severity"] for a, b in zip(ev_f, ev_n))
        shared_checks(results, checks["shared"])
        for v, (flags, events, ledger) in results.items():
            a = accs[v]
            te.score_patient(p, flags, a["te"])
            score_events(p, events, a["ev"])
            if not p["has_det"]:
                tp.add_chance(p, flags, fake_onset, a["chance"])
            if ledger is not None:
                # E5
                checks["unaccounted"] += ledger.unaccounted
                checks["uncategorised"] += sum(r["cat"] is None for r in ledger.alerts)
                checks["sum_mismatch"] += len(ledger.alerts) != len(events)
                score_followups(ledger, a["fu"])
    return dict(seed=seed, variants=seed_summary(accs), checks=checks)


# ---------------------------------------------------------------------------
# Section H (2026-12-03): per_env_shared_repo vs no_handover_isolated
# ---------------------------------------------------------------------------
TREND_STATES = ("available", "insufficient_history", "indeterminate")


def _shared_acc() -> dict:
    return dict(h9a_flags=0, h9a_events=0, h9b_followup=0, h9c_severity=0,
                c9_risk_diff=0, paired_events=0, h9e_hist=0, h9e_hist_full=0,
                trend={v: {k: 0 for k in TREND_STATES} for v in ("full",) + PER_ENV})


def shared_checks(results: dict, acc: dict) -> None:
    """H9a-H9c, C9 and C10 for one patient (counts of mismatches)."""
    fi, ei, li = results["no_handover_isolated"]
    fs, es, ls = results["per_env_shared_repo"]
    acc["h9a_flags"] += fi != fs
    key = lambda e: (e["step"], e["typ"], e["tier"])  # noqa: E731
    same = [key(a) for a in ei] == [key(b) for b in es]
    acc["h9a_events"] += not same
    acc["h9b_followup"] += ([(r["cat"], r["out_step"], r["after_suspension"]) for r in li.alerts]
                            != [(r["cat"], r["out_step"], r["after_suspension"]) for r in ls.alerts])
    if same:                     # C9 is defined only when the alert lists match
        acc["paired_events"] += len(es)
        acc["h9c_severity"] += sum(a["severity"] != b["severity"] for a, b in zip(ei, es))
        acc["c9_risk_diff"] += sum(abs(a["risk"] - b["risk"]) > 1e-9 for a, b in zip(ei, es))
    acc["h9e_hist"] += ls.hist_mismatch
    acc["h9e_hist_full"] += results["full"][2].hist_mismatch
    for v in ("full",) + PER_ENV:
        for e in results[v][1]:
            acc["trend"][v][e["trend_state"]] += 1


def shared_summary(per_seed: list[dict]) -> dict:
    tot = _shared_acc()
    for s in per_seed:
        a = s["checks"]["shared"]
        for k, val in a.items():
            if k == "trend":
                for v, d in val.items():
                    for st, n in d.items():
                        tot["trend"][v][st] += n
            else:
                tot[k] += val
    tot["c9_risk_diff_pct"] = _pct(tot["c9_risk_diff"], tot["paired_events"])
    tot["trend_pct"] = {v: {st: _pct(n, sum(d.values())) for st, n in d.items()}
                        for v, d in tot["trend"].items()}
    return tot


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------
def _ci(xs: list) -> dict:
    xs = [x for x in xs if x is not None]
    if not xs:
        return dict(mean=None, lo=None, hi=None, n=0)
    m = statistics.fmean(xs)
    if len(xs) < 2:
        return dict(mean=m, lo=None, hi=None, n=len(xs))
    h = T975[min(len(xs) - 1, 30) - 1] * statistics.stdev(xs) / math.sqrt(len(xs))
    return dict(mean=m, lo=m - h, hi=m + h, n=len(xs))


PAIRED_KEYS = [("metrics", "detection_rate"), ("metrics", "delay_mean"),
               ("metrics", "fa_per_1000"), ("events", "alerts_per_episode"),
               ("events", "outside_per_1000"), ("followup", "with_outcome_pct")]


def aggregate_scenario(per_seed: list[dict]) -> dict:
    te_keys = ["episodes", "detected", "detection_rate", "delay_mean",
               "delay_median", "fa_per_1000"]
    out = {}
    for v in VARIANTS:
        sv = [s["variants"][v] for s in per_seed]
        d = dict(metrics={g: {k: te._agg([x["metrics"][g][k] for x in sv])
                              for k in te_keys} for g in GROUPS},
                 events={g: {k: te._agg([x["events"][g][k] for x in sv])
                             for k in ("alerts_per_episode", "outside_per_1000")}
                         for g in GROUPS},
                 chance={g: te._agg([x["chance"][g]["rate"] for x in sv])
                         for g in GROUPS},
                 followup=None, paired_vs_full=None)
        if v in AGENT_VARIANTS:
            fkeys = (["with_outcome_pct", "after_suspension_pct_of_outcomes",
                      "outcome_delay_mean"] + [f"{c}_pct" for c in FOLLOWUP_CATS])
            d["followup"] = {g: dict(
                {k: te._agg([x["followup"][g][k] for x in sv]) for k in fkeys},
                pooled_counts={c: sum(x["followup"][g]["counts"][c] for x in sv)
                               for c in FOLLOWUP_CATS},
                pooled_alerts=sum(x["followup"][g]["alerts"] for x in sv))
                for g in GROUPS}
        if v != "full":
            pv = {}
            for g in GROUPS:
                pv[g] = {}
                for sec, k in PAIRED_KEYS:
                    if sec == "followup" and v not in AGENT_VARIANTS:
                        continue
                    diffs = []
                    for s in per_seed:
                        a = s["variants"][v][sec][g][k]
                        b = s["variants"]["full"][sec][g][k]
                        diffs.append(None if a is None or b is None else a - b)
                    pv[g][k] = _ci(diffs)
            d["paired_vs_full"] = pv
        out[v] = d
    return out


def te_aggregate(per_seed: list[dict]) -> dict:
    """te.aggregate on our baseline/single/full, under te's variant names."""
    return te.aggregate([{"metrics": {TE_NAME[v]: s["variants"][v]["metrics"]
                                      for v in TE_NAME}} for s in per_seed])


def _canon(x) -> str:
    return json.dumps(json.loads(json.dumps(x)), sort_keys=True)


def reproduction(per_scen: dict, seeds: list[int]) -> dict:
    full_run = seeds == te.SEEDS
    main = json.loads(MAIN_JSON.read_text(encoding="utf-8"))
    post = json.loads(POSTHOC_JSON.read_text(encoding="utf-8"))
    res = dict(full_run=full_run, items=[])

    def add(check, desc, status, detail=""):
        res["items"].append(dict(check=check, description=desc, status=status,
                                 detail=detail))

    for name, _ in SCENARIOS:
        ps = per_scen[name]
        # per-seed exact equality
        bad = []
        for s in ps:
            if name == "iid":
                refm = main["per_seed"][s["seed"]]["metrics"]
            else:
                refm = post["per_seed"][name][s["seed"]]["main"]
            for v, tev in TE_NAME.items():
                if _canon(s["variants"][v]["metrics"]) != _canon(refm[tev]):
                    bad.append(f"seed {s['seed']} {v}")
        cid = "E1" if name == "iid" else "E2"
        src = MAIN_JSON.name if name == "iid" else POSTHOC_JSON.name
        add(cid, f"{name}: per-seed metrics of baseline/single/full equal {src} "
                 f"(seeds {seeds[0]}..{seeds[-1]})",
            "PASS" if not bad else "FAIL", "; ".join(bad[:10]))
        # aggregate exact equality
        if full_run:
            agg = te_aggregate(ps)
            ref = main["aggregate"] if name == "iid" else post["scenarios"][name]["main"]
            add(cid, f"{name}: aggregate of baseline/single/full equals {src}",
                "PASS" if _canon(agg) == _canon(ref) else "FAIL")
        else:
            add(cid, f"{name}: aggregate equality", "n/a (quick run)")
        # E3, E5
        e3 = {k: sum(s["checks"]["e3_mismatch"][k] for s in ps)
              for k in ("full", "no_trend", "single", "baseline")}
        npat = sum(s["checks"]["patients"] for s in ps)
        add("E3", f"{name}: per-step flags identical for every patient "
                  f"(full and single and baseline vs te.run_variants; no_trend vs full)",
            "PASS" if not any(e3.values()) else "FAIL",
            f"patients={npat}; mismatching patients={e3}")
        e5 = {k: sum(s["checks"][k] for s in ps)
              for k in ("unaccounted", "uncategorised", "sum_mismatch")}
        add("E5", f"{name}: follow-up accounting complete",
            "PASS" if not any(e5.values()) else "FAIL", str(e5))
    # E4 rounded values
    for (name, v), exp in EXPECTED.items():
        ps = per_scen[name]
        agg = aggregate_scenario(ps)[v]["metrics"]
        got = dict(detection_rate=agg["all"]["detection_rate"]["mean"],
                   delay_mean=agg["all"]["delay_mean"]["mean"],
                   fa_per_1000=agg["all"]["fa_per_1000"]["mean"],
                   fa_controlled=agg["controlled"]["fa_per_1000"]["mean"],
                   fa_noncontrolled=agg["noncontrolled"]["fa_per_1000"]["mean"])
        parts, ok = [], True
        for k, (val, nd) in exp.items():
            g = round(got[k], nd)
            ok &= g == val
            parts.append(f"{k}: expected {val:.{nd}f}, obtained {got[k]:.{nd}f}")
        add("E4", f"{name} {v}: rounded values of design section E",
            ("PASS" if ok else "FAIL") if full_run else "n/a (quick run)",
            "; ".join(parts))
    blocking = [i for i in res["items"]
                if i["check"] in ("E1", "E2", "E3", "E5") and i["status"] == "FAIL"]
    res["passed"] = not blocking and all(i["status"] != "FAIL" for i in res["items"])
    res["blocking_failed"] = bool(blocking)
    return res


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def _f(d: dict, nd: int = 3) -> str:
    return "n/a" if d is None or d["mean"] is None else f"{d['mean']:.{nd}f} ± {d['sd']:.{nd}f}"


def _ci_s(d: dict, nd: int = 2) -> str:
    if d["mean"] is None:
        return "n/a"
    if d["lo"] is None:
        return f"{d['mean']:+.{nd}f}"
    return f"{d['mean']:+.{nd}f} [{d['lo']:+.{nd}f}, {d['hi']:+.{nd}f}]"


def write_md(res: dict, quick: bool) -> str:
    L = ["# Ablation experiment — results", ""]
    if quick:
        L += [f"> **QUICK RUN ({len(res['seeds'])} seeds) — development only; "
              "not a result.**", ""]
    L += ["Design: tools/ABLATION_DESIGN.md (committed before this code). "
          f"Seeds {res['seeds'][0]}..{res['seeds'][-1]} × {te.N_PATIENTS} "
          f"patients × {te.N_STEPS} steps per scenario. Values are mean ± SD "
          "across seeds; paired differences are variant − full, mean "
          "[95 % t interval].", ""]
    rep = res["reproduction"]
    L += ["## Reproduction checks (design section E)", "",
          "| Check | Description | Status | Detail |", "|---|---|---|---|"]
    for i in rep["items"]:
        L.append(f"| {i['check']} | {i['description']} | **{i['status']}** | "
                 f"{i['detail']} |")
    L += ["", f"Blocking checks (E1, E2, E3, E5) failed: **{rep['blocking_failed']}**.", ""]
    if rep["blocking_failed"]:
        L += ["No ablation table is written because a blocking reproduction "
              "check failed (design section E).", ""]
        return "\n".join(L) + "\n"
    for name, _ in SCENARIOS:
        A = res["scenarios"][name]
        L += [f"## Scenario: {name}", ""]
        for g in GROUPS:
            L += [f"### Detection and alerts — group: {g}", "",
                  "| Variant | Detection rate | Delay mean | Delay median | "
                  "FA / 1000 steps (refractory 20) | Alert events / episode | "
                  "Alert events outside windows / 1000 steps | Chance detection |",
                  "|---|---|---|---|---|---|---|---|"]
            for v in VARIANTS:
                m, e = A[v]["metrics"][g], A[v]["events"][g]
                L.append(f"| {LABEL.get(v, v)} | {_f(m['detection_rate'])} | "
                         f"{_f(m['delay_mean'], 2)} | {_f(m['delay_median'], 2)} | "
                         f"{_f(m['fa_per_1000'], 2)} | {_f(e['alerts_per_episode'], 2)} | "
                         f"{_f(e['outside_per_1000'], 2)} | {_f(A[v]['chance'][g])} |")
            L.append("")
        for g in GROUPS:
            L += [f"### Follow-ups (% of alert events) — group: {g} "
                  "(context of the alert step)", "",
                  "| Variant | Alerts (pooled) | With outcome | Improved | Worsened | "
                  "Stable | Superseded | Lost (change of env.) | Truncated | "
                  "Suspended at end | Outcomes after suspension (% of outcomes) | "
                  "Steps alert→outcome |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for v in AGENT_VARIANTS:
                f = A[v]["followup"][g]
                L.append(f"| {v} | {f['pooled_alerts']} | {_f(f['with_outcome_pct'], 2)} | "
                         + " | ".join(_f(f[f'{c}_pct'], 2) for c in FOLLOWUP_CATS)
                         + f" | {_f(f['after_suspension_pct_of_outcomes'], 2)} | "
                         f"{_f(f['outcome_delay_mean'], 2)} |")
            L += ["", "Variants without the alert life cycle (single, baseline, "
                  "kofn_*, ewma_*): follow-up n/a (design B).", ""]
        L += ["### Paired differences vs full — group: all", "",
              "| Variant | Δ detection | Δ delay mean | Δ FA/1000 | "
              "Δ alerts/episode | Δ outside/1000 | Δ with-outcome % |",
              "|---|---|---|---|---|---|---|"]
        for v in VARIANTS:
            if v == "full":
                continue
            pv = A[v]["paired_vs_full"]["all"]
            wo = _ci_s(pv["with_outcome_pct"]) if "with_outcome_pct" in pv else "n/a"
            L.append(f"| {LABEL.get(v, v)} | {_ci_s(pv['detection_rate'], 3)} | "
                     f"{_ci_s(pv['delay_mean'])} | {_ci_s(pv['fa_per_1000'])} | "
                     f"{_ci_s(pv['alerts_per_episode'])} | "
                     f"{_ci_s(pv['outside_per_1000'])} | {wo} |")
        c8 = res["no_trend_check"][name]
        L += ["", f"no_trend (C8): alert events whose final severity differs from "
              f"full: {c8['severity_diff']}; patients with a different number of "
              f"events: {c8['event_count_diff']}.", ""]
        sh = res["shared_repo_check"][name]
        npat = sum(s["checks"]["patients"] for s in res["per_seed"][name])
        c9_pct = ("n/a" if sh["c9_risk_diff_pct"] is None
                  else f"{sh['c9_risk_diff_pct']:.2f} %")
        L += ["### per_env_shared_repo vs no_handover_isolated (design section H)", "",
              "| Check | Expected | Obtained |", "|---|---|---|",
              f"| H9a: patients whose per-step flags differ | 0 of {npat} | {sh['h9a_flags']} |",
              f"| H9a: patients whose alert events (step, biomarker, tier) differ | 0 | {sh['h9a_events']} |",
              f"| H9b: patients whose follow-up categories differ | 0 | {sh['h9b_followup']} |",
              f"| H9c: paired alert events whose final severity differs | 0 | {sh['h9c_severity']} |",
              f"| H9d / C9: paired alert events whose risk score differs | > 0 and < 15 % | "
              f"{sh['c9_risk_diff']} of {sh['paired_events']} "
              f"({c9_pct}) |",
              f"| H9e / C10: steps where the shared history differs from full's | 0 | {sh['h9e_hist']} |",
              f"| C10 (control): steps where full's history differs from the last readings | 0 | "
              f"{sh['h9e_hist_full']} |", "",
              "Trend state of the alert events (% of each variant's alert events):", "",
              "| Variant | available | insufficient_history | indeterminate | alert events |",
              "|---|---|---|---|---|"]
        for v in ("full",) + PER_ENV:
            tp_ = sh["trend_pct"][v]
            L.append(f"| {v} | " + " | ".join("n/a" if tp_[k] is None else f"{tp_[k]:.2f}"
                                               for k in TREND_STATES)
                     + f" | {sum(sh['trend'][v].values())} |")
        L.append("")
    L += ["## Notes", "",
          "- `single` is the `no_confirmation_no_lifecycle` variant of the design.",
          "- `no_handover_isolated` approximates one agent per environment with "
          "our own rules; it is not an implementation of ABDT.",
          "- `per_env_shared_repo` (design section H, added 2026-12-03) is "
          "`no_handover_isolated` with one history shared by both monitors; "
          "it is not an implementation of ABDT either.",
          "- Episode metrics are attributed to the context at onset; false alarms, "
          "alert events outside windows and follow-ups to the context of the "
          "alert step.", ""]
    return "\n".join(L) + "\n"


def run_all(seeds: list[int]) -> dict:
    per_scen = {}
    for name, rho in SCENARIOS:
        per_scen[name] = []
        for s in seeds:
            per_scen[name].append(run_seed(s, rho))
            print(f"  {name} seed {s:2d} done", file=sys.stderr)
    rep = reproduction(per_scen, seeds)
    res = dict(design="tools/ABLATION_DESIGN.md", seeds=seeds,
               scenarios_rho={n: r for n, r in SCENARIOS},
               reproduction=rep)
    if not rep["blocking_failed"]:
        res["scenarios"] = {n: aggregate_scenario(per_scen[n]) for n, _ in SCENARIOS}
        res["no_trend_check"] = {n: dict(
            severity_diff=sum(s["checks"]["no_trend_severity_diff"] for s in per_scen[n]),
            event_count_diff=sum(s["checks"]["no_trend_event_count_diff"] for s in per_scen[n]))
            for n, _ in SCENARIOS}
        res["shared_repo_check"] = {n: shared_summary(per_scen[n]) for n, _ in SCENARIOS}
    res["per_seed"] = per_scen
    return res


def main(quick: bool) -> int:
    seeds = QUICK_SEEDS if quick else te.SEEDS
    res = run_all(seeds)
    md = write_md(res, quick)
    if quick:
        print(md)
    else:
        OUT_JSON.write_text(json.dumps(res, indent=1), encoding="utf-8")
        OUT_MD.write_text(md, encoding="utf-8")
        print(md)
        print(f"Written: {OUT_JSON}\n         {OUT_MD}")
    return 1 if res["reproduction"]["blocking_failed"] else 0


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------
def _patient(contexts, spo2, hr=None) -> dict:
    n = len(contexts)
    return dict(has_det=False, onset=None, bio=None, contexts=list(contexts),
                spo2=list(spo2), hr=list(hr) if hr else [80.0] * n)


def _run_short(p: dict, variant: str):
    """run_agent on a patient shorter than N_STEPS."""
    saved = te.N_STEPS
    te.N_STEPS = len(p["contexts"])
    try:
        return run_agent(p, variant)
    finally:
        te.N_STEPS = saved


class TestBaselines(unittest.TestCase):
    def test_kofn_3_3(self):
        s = dict(spo2=[95, 89, 89, 95, 89, 89, 89, 89, 95], hr=[80] * 9)
        flags, ev = run_kofn(s, 3, 3)
        self.assertEqual([e["step"] for e in ev], [6])
        self.assertEqual(flags, [False] * 6 + [True, False, False])

    def test_kofn_2_3(self):
        s = dict(spo2=[95, 89, 89, 95, 89, 89, 95, 95, 89], hr=[80] * 9)
        _, ev = run_kofn(s, 2, 3)
        # on at 2 ([95,89,89]), stays on through 6 (every window has two 89),
        # off at 7 ([89,95,95]) and 8 ([95,95,89]): a single rising edge
        self.assertEqual([e["step"] for e in ev], [2])

    def test_kofn_directions_separate(self):
        s = dict(spo2=[97] * 4, hr=[131, 39, 131, 39])
        _, ev = run_kofn(s, 2, 3)
        self.assertEqual([(e["step"], e["direction"]) for e in ev],
                         [(2, "high"), (3, "low")])

    def test_kofn_short_start(self):
        s = dict(spo2=[89, 89], hr=[80, 80])
        self.assertEqual(run_kofn(s, 2, 3)[1][0]["step"], 1)

    def test_ewma(self):
        s = dict(spo2=[97, 83, 83, 97, 97], hr=[130, 131, 80, 80, 80])
        _, ev = run_ewma(s, 0.5)
        # spo2: 97, 90 (not < 90), 86.5 -> edge at 2; hr: 130, 130.5 -> edge at 1
        self.assertEqual(sorted((e["step"], e["typ"]) for e in ev),
                         [(1, "hr"), (2, "spo2")])

    def test_ewma_initial_value(self):
        s = dict(spo2=[89], hr=[80])
        self.assertEqual(len(run_ewma(s, 0.3)[1]), 1)   # e_0 = x_0, rising at 0


class TestFollowup(unittest.TestCase):
    def _cats(self, ledger):
        return [(r["step"], r["typ"], r["cat"], r["out_step"]) for r in ledger.alerts]

    def test_improved(self):
        _, _, lg = _run_short(_patient(["controlled"] * 3, [89, 91, 97]), "full")
        self.assertEqual(self._cats(lg), [(0, "spo2", "improved", 1)])

    def test_worsened(self):
        _, _, lg = _run_short(_patient(["controlled"] * 2, [89, 84]), "full")
        self.assertEqual(self._cats(lg), [(0, "spo2", "worsened", 1),
                                          (1, "spo2", "truncated", None)])

    def test_superseded(self):
        p = _patient(["controlled"] * 2, [97, 97], hr=[131, 39])
        _, _, lg = _run_short(p, "full")
        self.assertEqual(self._cats(lg), [(0, "hr", "superseded", 1),
                                          (1, "hr", "truncated", None)])

    def test_stable_after_three_readings(self):
        _, _, lg = _run_short(_patient(["controlled"] * 5, [89, 88, 88, 88, 88]), "full")
        self.assertEqual(self._cats(lg), [(0, "spo2", "stable", 3)])

    def test_improved_wins_on_third_reading(self):
        _, _, lg = _run_short(_patient(["controlled"] * 4, [89, 88, 88, 95]), "full")
        self.assertEqual(self._cats(lg), [(0, "spo2", "improved", 3)])

    def test_clause1_opposite_reading_does_not_count(self):
        # outdoors: high HR confirmed at step 2; a single low reading (not
        # confirmed) does not advance the follow-up
        p = _patient(["noncontrolled"] * 7, [97] * 7,
                     hr=[140, 140, 140, 39, 140, 140, 140])
        _, _, lg = _run_short(p, "full")
        # counts at steps 4, 5, 6 (not 3)
        self.assertEqual(self._cats(lg), [(2, "hr", "stable", 6)])

    def test_reset_loses_followup_full_keeps_it(self):
        p = _patient(["controlled"] * 2 + ["noncontrolled"] * 2, [89, 88, 88, 88])
        _, _, lg = _run_short(p, "full")
        self.assertEqual(self._cats(lg), [(0, "spo2", "stable", 3)])
        _, ev, lg = _run_short(p, "no_handover_reset")
        self.assertEqual(self._cats(lg), [(0, "spo2", "lost_env", None)])
        self.assertEqual(len(ev), 1)     # outdoors 2 readings < 3 confirmations

    def test_reset_realerts(self):
        p = _patient(["controlled"] * 2 + ["noncontrolled"] * 3 + ["controlled"],
                     [89, 89, 89, 89, 89, 89])
        _, ev_f, _ = _run_short(p, "full")
        _, ev_r, _ = _run_short(p, "no_handover_reset")
        self.assertEqual([e["step"] for e in ev_f], [0])
        self.assertEqual([e["step"] for e in ev_r], [0, 4, 5])

    def test_isolated_resumes_stale_state(self):
        ctx = ["controlled"] * 2 + ["noncontrolled"] * 2 + ["controlled"] * 2
        p = _patient(ctx, [89, 89, 95, 95, 88, 88])
        _, ev, lg = _run_short(p, "no_handover_isolated")
        # the stale open alert covers the 88 at step 4 (no new alert) and the
        # follow-up resumes: stable at step 5, flagged after suspension
        self.assertEqual([e["step"] for e in ev], [0])
        self.assertEqual(self._cats(lg), [(0, "spo2", "stable", 5)])
        self.assertTrue(lg.alerts[0]["after_suspension"])
        # full: the 95 outdoors closes the alert
        _, ev_f, lg_f = _run_short(p, "full")
        self.assertEqual(self._cats(lg_f)[0], (0, "spo2", "improved", 2))
        self.assertEqual([e["step"] for e in ev_f], [0, 4])

    def test_isolated_suspended_at_end(self):
        p = _patient(["controlled"] + ["noncontrolled"] * 2, [89, 97, 97])
        _, _, lg = _run_short(p, "no_handover_isolated")
        self.assertEqual(self._cats(lg), [(0, "spo2", "suspended_at_end", None)])

    def test_isolated_counters_reset_on_activation(self):
        ctx = ["noncontrolled"] * 2 + ["controlled"] + ["noncontrolled"]
        _, ev, _ = _run_short(_patient(ctx, [89, 89, 97, 89]), "no_handover_isolated")
        self.assertEqual(ev, [])         # 2 + 1 readings, not 3 consecutive

    def test_shared_repo_realerts_with_shared_history(self):
        # Section H: at home 97 x 3 then 89 (alert, tier 1); outdoors 89 x 3:
        # the non-controlled monitor has no open alert (decision state not
        # shared) and re-alerts at step 6, like no_handover_isolated, but its
        # history holds the readings taken at home.
        ctx = ["controlled"] * 4 + ["noncontrolled"] * 3
        p = _patient(ctx, [97, 97, 97, 89, 89, 89, 89])
        fi, ei, li = _run_short(p, "no_handover_isolated")
        fs, es, ls = _run_short(p, "per_env_shared_repo")
        _, ef, _ = _run_short(p, "full")
        self.assertEqual([e["step"] for e in ef], [3])          # full: no duplicate
        self.assertEqual([e["step"] for e in es], [3, 6])       # re-alert outdoors
        self.assertEqual(fs, fi)
        self.assertEqual([(e["step"], e["tier"]) for e in es], [(e["step"], e["tier"]) for e in ei])
        self.assertEqual([r["cat"] for r in ls.alerts], [r["cat"] for r in li.alerts])
        # history: shared (5 readings, trend available) vs isolated (3, insufficient)
        self.assertEqual(es[1]["trend_state"], "available")
        self.assertEqual(ei[1]["trend_state"], "insufficient_history")
        risk, state = te.calculate_risk("spo2", 89, [89, 89, 89, 89, 97],
                                        "noncontrolled", "noncontrolled")
        self.assertAlmostEqual(es[1]["risk"], risk)
        self.assertNotAlmostEqual(es[1]["risk"], ei[1]["risk"])
        self.assertEqual(es[1]["severity"], ei[1]["severity"])
        self.assertEqual(ls.hist_mismatch, 0)

    def test_shared_repo_resumes_stale_state(self):
        # The same stale-state behaviour as no_handover_isolated.
        ctx = ["controlled"] * 2 + ["noncontrolled"] * 2 + ["controlled"] * 2
        p = _patient(ctx, [89, 89, 95, 95, 88, 88])
        _, ev, lg = _run_short(p, "per_env_shared_repo")
        self.assertEqual([e["step"] for e in ev], [0])
        self.assertEqual(self._cats(lg), [(0, "spo2", "stable", 5)])
        self.assertTrue(lg.alerts[0]["after_suspension"])

    def test_no_confirmation_direct_outdoors(self):
        _, ev, _ = _run_short(_patient(["noncontrolled"] * 2, [89, 88]), "no_confirmation")
        self.assertEqual([e["step"] for e in ev], [0])


class TestAgainstTe(unittest.TestCase):
    def test_full_matches_te_on_5_patients(self):
        rng = random.Random(0)
        for _ in range(5):
            p = te.simulate_patient(rng)
            ref, ref_events, _ = te.run_variants(p)
            flags, events, ledger = run_agent(p, "full")
            self.assertEqual(flags, ref["confirm"])
            self.assertEqual([(e["step"], e["typ"], e["tier"]) for e in events],
                             [(e["step"], e["typ"], e["tier"]) for e in ref_events])
            self.assertEqual(len(ledger.alerts), len(events))
            self.assertTrue(all(r["cat"] is not None for r in ledger.alerts))
            self.assertEqual(run_agent(p, "no_trend")[0], flags)
            self.assertEqual(run_stateless(p, "single")[0], ref["single"])
            self.assertEqual(run_stateless(p, "baseline")[0], ref["baseline"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--test", action="store_true", help="run unit tests only")
    ap.add_argument("--quick", action="store_true",
                    help="unit tests + 3 seeds; print the report, write nothing")
    args = ap.parse_args()
    if args.test:
        unittest.main(argv=[sys.argv[0], "-v"])
    else:
        result = unittest.main(argv=[sys.argv[0]], exit=False).result
        if not result.wasSuccessful():
            sys.exit("Tests failed; experiment not run.")
        sys.exit(main(args.quick))
