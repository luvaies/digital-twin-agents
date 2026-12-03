#!/usr/bin/env python3
"""
Check the properties P1-P7 of docs/PROPERTIES.md on the scenario traces
=======================================================================
docs/PROPERTIES.md (committed before this file) defines every property in
terms of trace lines and states the expected result on the release traces
(scenario_results/raw/*_m_run*.log) and on the ablation traces
(scenario_results/raw/*_abl_run*.log). This script checks every property on
every trace and writes tools/properties_results.md: a table property x trace
set (holds / violated (count) / not applicable), the comparison with the
expectations of PROPERTIES.md section 3, and the list of violations with trace
and line number. The traces are only read. Standard library only, Python 3.10+.

Usage:
  python3 tools/check_properties.py          # self-tests, check, write results
  python3 tools/check_properties.py --test   # self-tests only
  python3 tools/check_properties.py --print  # self-tests, check, print only
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import unittest
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "scenario_results" / "raw"
OUT_MD = ROOT / "tools" / "properties_results.md"

PROPS = ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
SUBS = {
    "P1": ["P1a", "P1b"],
    "P2": ["P2a", "P2b"],
    "P3": ["P3a", "P3b", "P3c", "P3d"],
    "P4": ["P4a", "P4b", "P4c", "P4d"],
    "P5": ["P5a", "P5b", "P5c"],
    "P6": ["P6a", "P6b", "P6c"],
    "P7": ["P7a", "P7b", "P7c", "P7d"],
}
# Corrected checks added after the results (dated notes of 2026-12-03 under P3
# and P4 in PROPERTIES.md). Reported separately; they do not replace P3d/P4a
# and do not enter the property status.
CORRECTED = {"P3d*": "P3d", "P4a*": "P4a"}
BIOMARKERS = ("spo2", "hr", "glucose")
HISTORY_LEN = 5            # risk_trend_min_history (common_monitoring.asl)
LOW = {"spo2": 90.0, "hr": 40.0, "glucose": 54.0}   # thr(B, low, _), both agents
MEAN_TOL = 0.006           # mean printed with two decimals
VAL_TOL = 1e-6

# --- agents -------------------------------------------------------------------
AGENT_OF = {"CTRL-ENV": "ctrl", "NON-CTRL-ENV": "nonctrl",
            "controlled_env_agent": "ctrl", "non_controlled_env_agent": "nonctrl"}
ENV_OF = {"ctrl": "controlled", "nonctrl": "noncontrolled"}
AGENT_FOR_ENV = {v: k for k, v in ENV_OF.items()}
TAG = r"(CTRL-ENV|NON-CTRL-ENV)"
NAME = r"(controlled_env_agent|non_controlled_env_agent|CTRL-ENV|NON-CTRL-ENV)"
AID = r"(alert\([^)]*\))"
NUM = r"(-?[\d]+(?:[.,]\d+)?(?:E-?\d+)?)"

# --- expectations, transcribed from docs/PROPERTIES.md section 3 ---------------
# (trace set, sub-property) -> expected number of violations; all others 0.
EXPECTED_VIOLATIONS = {
    ("a3_s10_no_transfer", "P2b"): 3,
    ("a3_s15_no_transfer", "P2b"): 3,
    ("a4_s10_shared_repo", "P2b"): 3,
    ("a4_s15_shared_repo", "P2b"): 3,
    ("a3_s10_no_transfer", "P3d"): 6,
    ("a3_s10_no_transfer", "P6c"): 3,
    ("a4_s10_shared_repo", "P6c"): 3,
}
# (trace set, property) -> expected number of traces where it is not applicable
# (stated in PROPERTIES.md for P2 and P7 only; not compared for the others).
EXPECTED_NA = {
    ("release", "P2"): 30, ("release", "P7"): 39,
    ("a1_s6_no_cbr", "P2"): 3, ("a1_s6_no_cbr", "P7"): 0,
    ("a2_s4b_no_ambient", "P2"): 0, ("a2_s4b_no_ambient", "P7"): 3,
    ("a2_s17_no_ambient", "P2"): 0, ("a2_s17_no_ambient", "P7"): 3,
    ("a3_s10_no_transfer", "P2"): 0, ("a3_s10_no_transfer", "P7"): 3,
    ("a3_s15_no_transfer", "P2"): 0, ("a3_s15_no_transfer", "P7"): 3,
    ("a4_s10_shared_repo", "P2"): 0, ("a4_s10_shared_repo", "P7"): 3,
    ("a4_s15_shared_repo", "P2"): 0, ("a4_s15_shared_repo", "P7"): 3,
}
SET_ORDER = ["release", "a1_s6_no_cbr", "a2_s4b_no_ambient", "a2_s17_no_ambient",
             "a3_s10_no_transfer", "a3_s15_no_transfer",
             "a4_s10_shared_repo", "a4_s15_shared_repo"]
SET_LABEL = {"release": "Release (69)", "a1_s6_no_cbr": "A1 S6",
             "a2_s4b_no_ambient": "A2 S4b", "a2_s17_no_ambient": "A2 S17",
             "a3_s10_no_transfer": "A3 S10", "a3_s15_no_transfer": "A3 S15",
             "a4_s10_shared_repo": "A4 S10", "a4_s15_shared_repo": "A4 S15"}

# --- line patterns (docs/PROPERTIES.md section 1) ------------------------------
PREFIX = re.compile(r"^\d\d:\d\d:\d\d\.\d+ \[[^\]]*\] \S+ (.*)$")
R = {k: re.compile(v) for k, v in {
    "STEP": r"^\[DRIVER\] STEP (\d+) spo2=" + NUM + r" hr=" + NUM + r" glucose=" + NUM,
    "GAP": r"^\[DRIVER\] GAP ",
    "END": r"^\[DRIVER\] END steps=",
    "ASK": r"^\[DRIVER\] ASK112",
    "PENV": r"^\[EnvSensor\] Patient environment: (\w+) \(transition (\d+)\)",
    "ACT": r"^\[" + TAG + r"\] (ACTIVE|INACTIVE): patient perceived in (\w+) \(transition (\d+)\)\.",
    "RECORD": r"^\[HHA\] \| update_record \| type=(\w+)\s*\| value=\s*" + NUM
              + r" \| mean=\s*" + NUM + r" \| n=\s*(\d+) \| environment=(\w+)",
    "ALERT_STATE": r"^\[" + TAG + r"\] Alert state for (\w+): open at tier (\d+)",
    "ALERT": r"^\[" + TAG + r"\] ALERT (\w+) value=" + NUM + r" environment=(\w+) .*id=" + AID,
    "CLOSED": r"^\[" + NAME + r"\] Alert for (\w+) closed: value",
    "RELEASED": r"^\[" + TAG + r"\] Failed alert " + AID + r" released for (\w+);",
    "COMPLETED": r"^\[" + TAG + r"\] Alert " + AID
                 + r" completed by the coordinator: action=(\w+) episode=(\w+)",
    "LATE_COMPLETION": r"^\[MONITOR\] WARNING: completion for alert",
    "RECEIVED": r"^\[EMERG\] \S+\s+ALERT received: patient=(\S+) marker=(\w+) value=" + NUM
                + r" .*id=" + AID,
    "SEVERITY": r"^\[EMERG\] Final severity:",
    "EPISODE": r"^\[HHA\] store_episode \| id=(\d+) \| patient=\S+ \| (\w+)=" + NUM
               + r" \| .* action=(\w+)",
    "EPISODE_UPD": r"^\[HHA\] update_episode \| id=(\d+) \| severity=\w+ \| action=(\w+)",
    "OUTCOME_HHA": r"^\[HHA\] update_outcome \| id=(\d+) \| outcome=(\w+)",
    "REPLACED": r"^\[HHA\] update_outcome \| id=\d+ \| observed outcome",
    "OUTCOME_AGT": r"^\[" + NAME + r"\] Episode (\d+) outcome: (\w+) \((\w+), after",
    "ACK": r"^\[EMERG\] Episode (\d+) ack recorded for (\w+)",
    "API_112": r"^\[EmergencyAPI\] CRITICAL - 112 CALL\s*$",
    "API_DOCTOR": r"^\[EmergencyAPI\] \S*\s*URGENT - MEDICAL CONTACT\s*$",
    "API_FAMILY": r"^\[EmergencyAPI\] \S*\s*WARNING - FAMILY NOTIFICATION\s*$",
    "API_CHECK": r"^\[EmergencyAPI\] SENSOR LOSS - CHECK REQUEST\s*$",
    "CONT_BIO": r"^  Biomarker: (\w+) = " + NUM,
    "CONT_BIO_NODATA": r"^  Biomarker sensor without data: (\w+)",
    "CONT_HIST": r"^  History: \[(.*)\]\s*$",
    "CALLER": r"^\[EmergencyAPI\] CALLER \| request=" + AID + r" \| kind=(\w+) \| on_behalf_of=(\S+)",
    "DISPATCHER": r"^\[EmergencyAPI\] DISPATCHER \| request=" + AID + r" \| dispatcher=(\S+)",
    "QUERY": r"^\[EmergencyAPI\] QUERY \| request=(\S+) \| dispatcher=(\S+) \| query=(\w+) \| type=(\w+)",
    "QUERY_DROPPED": r"^\[EmergencyAPI\] QUERY DROPPED",
    "ANSWER": r"^\[EmergencyAPI\] ANSWER \| request=(\S+) \| query=(\w+) \| type=(\w+) \| status=(\w*)"
              r" \| value=(.*?) \| source=(.*?) \| speaker=(.*?)\s*$",
    "DIALOGUE": r"^\[EMERG\] DIALOGUE query=(\w+) type=(\w+) request=(\S+) -> (\w+) \((.*), source=(\w*)\)\s*$",
    "LOST": r"^\[" + TAG + r"\] SENSOR LOST: (\w+) ",
    "PROLONGED_AGT": r"^\[" + TAG + r"\] PROLONGED SENSOR LOSS: (\w+) ",
    "RESTORED": r"^\[" + TAG + r"\] SENSOR RESTORED: (\w+) ",
    "ENV_PROLONGED": r"^\[env\] Prolonged loss of sensor (\w+) ",
    "EMERG_LOSS_OPEN": r"^\[EMERG\] SENSOR LOSS during open alert: (\w+) ",
    "EMERG_LOSS_PENDING": r"^\[EMERG\] SENSOR LOSS with \d+ reading\(s\) awaiting confirmation: (\w+) ",
    "EMERG_LOSS_PROLONGED": r"^\[EMERG\] PROLONGED SENSOR LOSS: (\w+) ",
    "EMERG_LOSS_NONE": r"^\[EMERG\] SENSOR LOSS: (\w+) in .*\(no open alert\)",
    "CONFIRMATION": r"^\[" + TAG + r"\] .*(?:reading #\d+ of \d+ (?:normally )?required"
                    r"|confirmed after \d+ readings)",
    "FOLLOWUP_START": r"^\[" + NAME + r"\] Follow-up started for episode (\d+) \((\w+)\)\s*$",
    "HAND_OVER": r"^\[" + TAG + r"\] (?:\[ABLATION A\d\] )?Hand-over (?:(\d+) )?to (\w+): .*?"
                 r"open alerts=(\[.*?\]) follow-ups=(\[.*?\]) intensive monitoring=(\[.*?\])",
    "TAKE_OVER": r"^\[" + TAG + r"\] Took over monitoring: open alerts=(\[.*?\]) follow-ups=(\[.*?\])"
                 r" intensive monitoring=(\[.*?\]) history transferred for (\d+)",
    "MERGE_FAILED": r"^\[" + TAG + r"\] Ignoring transferred alert " + AID,
    "MERGE_NEWER_ALERT": r"^\[" + TAG + r"\] Transferred alert " + AID + r" for (\w+) not restored",
    "MERGE_NO_ID": r"^\[" + TAG + r"\] ERROR: transferred alert for (\w+) has no identity",
    "MERGE_NEWER_FUP": r"^\[" + TAG + r"\] Transferred follow-up of episode \d+ \((\w+)\) not restored",
    "HO_CONFIRMED": r"^\[ENV-MGR\] Hand-over (\d+) to (\w+) confirmed \((\w+)\)",
}.items()}

API_KINDS = (("API_112", "112"), ("API_DOCTOR", "doctor"),
             ("API_FAMILY", "family"), ("API_CHECK", "check"))
ACTION_OPS = {"call_112": ["112"], "call_doctor": ["doctor"], "notify_family": ["family"],
              "call_doctor_and_112": ["doctor", "112"],
              "notify_family_and_112": ["family", "112"], "monitor": []}


def num(s: str) -> float:
    return float(s.replace(",", "."))


def items(lst: str) -> list[str]:
    """'[alert_open(spo2,1),followup(spo2,0,0)]' -> ['alert_open(spo2,1)', ...]."""
    inner = lst.strip()[1:-1].strip()
    out, depth, cur = [], 0, ""
    for ch in inner:
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        depth += (ch == "(") - (ch == ")")
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def item_biomarker(it: str) -> str:
    m = re.match(r"\w+\((\w+)", it)
    return m.group(1) if m else it


# --- trace model --------------------------------------------------------------
@dataclass
class Ev:
    kind: str
    line: int
    g: tuple
    extra: dict = field(default_factory=dict)


@dataclass
class Trace:
    name: str
    group: str
    evs: list[Ev]

    def of(self, *kinds: str) -> list[Ev]:
        return [e for e in self.evs if e.kind in kinds]


def parse(text: str, name: str = "synthetic", group: str = "synthetic") -> Trace:
    evs: list[Ev] = []
    api: Ev | None = None
    for no, raw in enumerate(text.splitlines(), start=1):
        m = PREFIX.match(raw)
        msg = m.group(1) if m else raw
        if api is not None and msg.startswith("  "):
            for k in ("CONT_BIO", "CONT_BIO_NODATA", "CONT_HIST"):
                mm = R[k].match(msg)
                if mm:
                    if k == "CONT_BIO":
                        api.extra["b"], api.extra["v"] = mm.group(1), num(mm.group(2))
                    elif k == "CONT_BIO_NODATA":
                        api.extra["b"], api.extra["v"] = mm.group(1), None
                    else:
                        api.extra["hist"] = [num(x) for x in
                                             re.findall(r"reading\((-?[\d.]+(?:E-?\d+)?),", mm.group(1))]
            continue
        api = None
        for k, kind in API_KINDS:
            if R[k].match(msg):
                api = Ev("API", no, (kind,), {"b": None, "v": None, "hist": None})
                evs.append(api)
                break
        if api is not None:
            continue
        for k, rx in R.items():
            if k.startswith(("API_", "CONT_")):
                continue
            mm = rx.match(msg)
            if mm:
                evs.append(Ev(k, no, mm.groups()))
                # a line may match one pattern only, except the decision tags
                break
    return Trace(name, group, evs)


def load_traces() -> list[Trace]:
    out = []
    for p in sorted(RAW.glob("*_m_run*.log")):
        out.append(parse(p.read_text(encoding="utf-8"), p.name, "release"))
    for p in sorted(RAW.glob("*_abl_run*.log")):
        out.append(parse(p.read_text(encoding="utf-8"), p.name, p.name.split("_abl_run")[0]))
    return out


# --- results ------------------------------------------------------------------
class Res:
    """Per trace: sub-property -> list of violations, or None when not applicable."""

    def __init__(self, trace: Trace):
        self.trace = trace
        self.sub: dict[str, list[tuple[int, str]] | None] = {}

    def na(self, sp: str):
        self.sub[sp] = None

    def ok(self, sp: str):
        self.sub.setdefault(sp, [])

    def bad(self, sp: str, line: int, msg: str):
        cur = self.sub.get(sp)
        if cur is None:
            cur = []
            self.sub[sp] = cur
        cur.append((line, msg))

    def prop_status(self, p: str):
        subs = [self.sub.get(s) for s in SUBS[p]]
        if all(s is None for s in subs):
            return None
        return sum(len(s) for s in subs if s is not None)


def last_before(evs: list[Ev], line: int) -> Ev | None:
    cand = None
    for e in evs:
        if e.line < line:
            cand = e
        else:
            break
    return cand


# --- P1 -----------------------------------------------------------------------
def check_p1(t: Trace, r: Res):
    penv = t.of("PENV")
    acts = t.of("ACT")
    if not penv:
        r.na("P1a")
    else:
        r.ok("P1a")
        trans = {}
        for e in penv:
            env, k = e.g[0], int(e.g[1])
            if k in trans and trans[k][0] != env:
                r.bad("P1a", e.line, f"transition {k} announced with two environments")
            trans.setdefault(k, (env, e.line))
        by_k = defaultdict(lambda: defaultdict(list))
        for e in acts:
            by_k[int(e.g[3])][AGENT_OF[e.g[0]]].append(e)
        for k in sorted(set(by_k) - set(trans)):
            r.bad("P1a", by_k[k][next(iter(by_k[k]))][0].line, f"ACTIVE/INACTIVE for unannounced transition {k}")
        for k, (env, line) in sorted(trans.items()):
            actives = []
            for ag in ("ctrl", "nonctrl"):
                lines = by_k[k].get(ag, [])
                if not lines:
                    r.bad("P1a", line, f"transition {k}: no ACTIVE/INACTIVE line of {ag}")
                    continue
                states = {e.g[1] for e in lines}
                envs = {e.g[2] for e in lines}
                if len(states) > 1:
                    r.bad("P1a", lines[0].line, f"transition {k}: {ag} printed both ACTIVE and INACTIVE")
                if envs != {env}:
                    r.bad("P1a", lines[0].line, f"transition {k}: {ag} perceived {envs}, announced {env}")
                if "ACTIVE" in states:
                    actives.append(ag)
            if actives and actives != [AGENT_FOR_ENV.get(env)]:
                r.bad("P1a", line, f"transition {k} ({env}): ACTIVE agents {actives}")
            elif not actives and by_k[k]:
                r.bad("P1a", line, f"transition {k} ({env}): no ACTIVE agent")
    # P1b
    decision = {"ALERT_STATE", "ALERT", "CLOSED", "CONFIRMATION", "FOLLOWUP_START",
                "LOST", "PROLONGED_AGT", "RESTORED"}
    state: dict[str, str | None] = {"ctrl": None, "nonctrl": None}
    seen = False
    for e in t.evs:
        if e.kind == "ACT":
            state[AGENT_OF[e.g[0]]] = e.g[1]
        elif e.kind in decision:
            seen = True
            ag = AGENT_OF[e.g[0]]
            if state[ag] != "ACTIVE":
                r.bad("P1b", e.line, f"{e.kind} by {ag} while its last perceived state is {state[ag]}")
    if seen:
        r.ok("P1b")
    else:
        r.na("P1b")


# --- P2 -----------------------------------------------------------------------
def check_p2(t: Trace, r: Res):
    trans = []
    seen = set()
    for e in t.of("PENV"):
        k = int(e.g[1])
        if k not in seen:
            seen.add(k)
            trans.append((k, e.g[0], e.line))
    trans.sort()
    later = [x for x in trans if x[0] >= 1]
    hos, tos = t.of("HAND_OVER"), t.of("TAKE_OVER")
    confs = {int(e.g[0]): e for e in t.of("HO_CONFIRMED")}
    if not later and not hos and not tos:
        r.na("P2a")
        r.na("P2b")
        return
    r.ok("P2a")
    r.ok("P2b")
    if not (len(later) == len(hos) == len(tos)):
        r.bad("P2a", (hos or tos or [Ev("", later[0][2], ())])[0].line,
              f"{len(later)} transitions, {len(hos)} hand-over lines, {len(tos)} take-over lines")
    env_before = {k: env for k, env, _ in trans}
    alert_type = {e.g[4]: e.g[1] for e in t.of("ALERT")}
    for i, (k, env, pline) in enumerate(later):
        if i >= len(hos) or i >= len(tos):
            break
        ho, to = hos[i], tos[i]
        out_ag, in_ag = AGENT_OF[ho.g[0]], AGENT_OF[to.g[0]]
        prev_env = env_before.get(k - 1)
        if ho.g[1] is not None and int(ho.g[1]) != k:
            r.bad("P2a", ho.line, f"hand-over {ho.g[1]} paired with transition {k}")
        if prev_env and out_ag != AGENT_FOR_ENV.get(prev_env):
            r.bad("P2a", ho.line, f"transition {k}: hand-over by {out_ag}, environment left {prev_env}")
        if in_ag != AGENT_FOR_ENV.get(env) or AGENT_OF.get(ho.g[2]) != in_ag:
            r.bad("P2a", to.line, f"transition {k} to {env}: hand-over to {ho.g[2]}, take-over by {in_ag}")
        if to.line < ho.line:
            r.bad("P2a", to.line, f"transition {k}: take-over before hand-over (line {ho.line})")
        c = confs.get(k)
        if c is None:
            r.bad("P2a", to.line, f"transition {k}: no 'Hand-over {k} ... confirmed' line")
        elif AGENT_OF.get(c.g[1]) != in_ag or c.g[2] != env:
            r.bad("P2a", c.line, f"transition {k}: confirmation names {c.g[1]} ({c.g[2]})")
        # P2b
        excused_a, excused_f = set(), set()
        for e in t.evs:
            if ho.line < e.line < to.line and e.kind.startswith("MERGE_") and AGENT_OF[e.g[0]] == in_ag:
                if e.kind == "MERGE_FAILED":
                    excused_a.add(alert_type.get(e.g[1], "?"))
                elif e.kind in ("MERGE_NEWER_ALERT",):
                    excused_a.add(e.g[2])
                elif e.kind == "MERGE_NO_ID":
                    excused_a.add(e.g[1])
                else:
                    excused_f.add(e.g[1])
        sent_a, sent_f, sent_i = items(ho.g[3]), items(ho.g[4]), items(ho.g[5])
        got_a, got_f, got_i = set(items(to.g[1])), set(items(to.g[2])), set(items(to.g[3]))
        lost = [a for a in sent_a if a not in got_a and item_biomarker(a) not in excused_a]
        lost += [f for f in sent_f if f not in got_f and item_biomarker(f) not in excused_f]
        lost += [f"intensive({b})" for b in sent_i if b not in got_i]
        if lost:
            r.bad("P2b", to.line, f"hand-over {k} (line {ho.line}) -> take-over: lost {lost}")


# --- P3 -----------------------------------------------------------------------
def step_end(t: Trace, line: int) -> int:
    """Line of the first STEP/GAP/END after `line` (end of the current step)."""
    for e in t.evs:
        if e.line > line and e.kind in ("STEP", "GAP", "END"):
            return e.line
    return 10 ** 9


def records(t: Trace) -> dict[str, list[Ev]]:
    out = defaultdict(list)
    for e in t.of("RECORD"):
        out[e.g[0]].append(e)
    return out


def check_p3(t: Trace, r: Res, attrib: dict[int, str]):
    steps = t.of("STEP")
    recs = records(t)
    end = t.of("END")
    end_line = end[0].line if end else 10 ** 9
    if not steps and not any(recs.values()):
        for s in ("P3a", "P3b", "P3c"):
            r.na(s)
    else:
        for s in ("P3a", "P3b", "P3c"):
            r.ok(s)
        bounds = [s.line for s in steps] + [end_line]
        idx = {"spo2": 1, "hr": 2, "glucose": 3}
        penv = t.of("PENV")
        for b in BIOMARKERS:
            rs = recs.get(b, [])
            total = 0.0
            for i, e in enumerate(rs):
                n, v, mean, env = int(e.g[3]), num(e.g[1]), num(e.g[2]), e.g[4]
                if n != i + 1:
                    r.bad("P3a", e.line, f"{b} record n={n}, expected {i + 1}")
                if i < len(steps):
                    sv = num(steps[i].g[idx[b]])
                    if abs(sv - v) > VAL_TOL:
                        r.bad("P3a", e.line, f"{b} record {i + 1} value {v}, step {steps[i].g[0]} has {sv}")
                    if not (bounds[i] < e.line < bounds[i + 1]):
                        r.bad("P3a", e.line, f"{b} record {i + 1} outside step {steps[i].g[0]} "
                                             f"(lines {bounds[i]}-{bounds[i + 1]})")
                else:
                    r.bad("P3a", e.line, f"{b} record {i + 1} without a step")
                total += v
                if abs(total / (i + 1) - mean) > MEAN_TOL:
                    r.bad("P3b", e.line, f"{b} mean {mean}, running mean {total / (i + 1):.4f}")
                pe = last_before(penv, e.line)
                if pe is None or pe.g[0] != env:
                    r.bad("P3c", e.line, f"{b} record environment {env}, patient in "
                                         f"{pe.g[0] if pe else 'unknown'}")
            for s in steps[len(rs):]:
                r.bad("P3a", s.line, f"step {s.g[0]} has no {b} record")
    # P3d
    alerts = {e.g[4]: e for e in t.of("ALERT")}
    ops = [e for e in t.of("API") if e.g[0] != "check"]
    if not ops:
        r.na("P3d")
        r.na("P3d*")
        return
    r.ok("P3d")
    r.ok("P3d*")
    for op in ops:
        aid = attrib.get(op.line)
        if aid is None or aid not in alerts:
            r.bad("P3d", op.line, f"{op.g[0]} operation not attributed to an alert: history not checked")
            r.bad("P3d*", op.line, f"{op.g[0]} operation not attributed to an alert: history not checked")
            continue
        al = alerts[aid]
        b = al.g[1]
        got = op.extra.get("hist") or []
        for sp, limit in (("P3d", al.line), ("P3d*", step_end(t, al.line))):
            prior = [num(e.g[1]) for e in recs.get(b, []) if e.line < limit]
            want = list(reversed(prior[-HISTORY_LEN:]))
            if len(got) != len(want) or any(abs(x - y) > VAL_TOL for x, y in zip(got, want)):
                agree = all(abs(x - y) <= VAL_TOL for x, y in zip(got, want))
                r.bad(sp, op.line, f"{op.g[0]} for {aid}: history {got}, H gives {want}"
                                   + (" (values agree, readings missing)" if agree and len(got) < len(want) else ""))


# --- P5 attribution (used by P3d, P4c, P5, P7d) -------------------------------
def attribute(t: Trace):
    """Returns (op line -> alert id, completion results, sensor-check matches)."""
    received = {}
    for e in t.of("RECEIVED"):
        received.setdefault(e.g[3], e)
    ops = t.of("API")
    disp = t.of("DISPATCHER")
    req_of_112 = {}
    for op in ops:
        if op.g[0] == "112":
            nxt = next((d for d in disp if d.line > op.line), None)
            req_of_112[op.line] = nxt.g[0] if nxt else None
    used: dict[int, str] = {}
    comp_res = []   # (completion ev, received ev|None, required, attributed op lines, missing)
    comps = sorted(t.of("COMPLETED"), key=lambda c: received[c.g[1]].line if c.g[1] in received else c.line)
    for c in comps:
        aid, action = c.g[1], c.g[2]
        rec = received.get(aid)
        req = ACTION_OPS.get(action)
        got, missing = [], []
        if rec is None or req is None:
            comp_res.append((c, rec, req, got, ["no RECEIVED" if rec is None else f"unknown action {action}"]))
            continue
        b, v = rec.g[1], num(rec.g[2])
        for kind in req:
            cand = None
            for op in ops:
                if op.line in used or op.g[0] != kind or not (rec.line < op.line < c.line):
                    continue
                if kind == "112":
                    if req_of_112.get(op.line) == aid:
                        cand = op
                        break
                elif op.extra.get("b") == b and op.extra.get("v") is not None and abs(op.extra["v"] - v) < 0.006:
                    cand = op
                    break
            if cand is None:
                missing.append(kind)
            else:
                used[cand.line] = aid
                got.append(cand.line)
        comp_res.append((c, rec, req, got, missing))
    # sensor checks
    reports = [e for e in t.evs if e.kind in ("EMERG_LOSS_OPEN", "EMERG_LOSS_PENDING", "EMERG_LOSS_PROLONGED")]
    rep_used: set[int] = set()
    check_match = {}
    for op in ops:
        if op.g[0] != "check":
            continue
        rep = next((x for x in reports if x.line < op.line and x.line not in rep_used
                    and x.g[0] == op.extra.get("b")), None)
        if rep is not None:
            rep_used.add(rep.line)
            check_match[op.line] = rep.line
    unmatched_reports = [x for x in reports if x.line not in rep_used]
    return used, comp_res, check_match, unmatched_reports, req_of_112


# --- P4 -----------------------------------------------------------------------
def check_p4(t: Trace, r: Res, attrib: dict[int, str]):
    steps = t.of("STEP")
    recs = records(t)
    alerts = t.of("ALERT")
    if alerts:
        r.ok("P4a")
        r.ok("P4a*")
        for a in alerts:
            b, v = a.g[1], num(a.g[2])
            st = last_before(steps, a.line)
            if st is None:
                r.bad("P4a", a.line, f"ALERT {b}={v} before any step")
                r.bad("P4a*", a.line, f"ALERT {b}={v} before any step")
                continue
            for sp, limit in (("P4a", a.line), ("P4a*", step_end(t, st.line))):
                here = [e for e in recs.get(b, []) if st.line < e.line < limit]
                where = "before it" if sp == "P4a" else "within the step"
                if not here:
                    r.bad(sp, a.line, f"ALERT {b}={v}: no {b} record of step {st.g[0]} {where}")
                elif abs(num(here[-1].g[1]) - v) > VAL_TOL:
                    r.bad(sp, a.line, f"ALERT {b}={v}: step {st.g[0]} record has {here[-1].g[1]}")
    else:
        r.na("P4a")
        r.na("P4a*")
    rec_evs = t.of("RECEIVED")
    if rec_evs:
        r.ok("P4b")
        by_id = {}
        for a in alerts:
            by_id.setdefault(a.g[4], a)
        for e in rec_evs:
            a = by_id.get(e.g[3])
            if a is None or a.line > e.line or a.g[1] != e.g[1] or abs(num(a.g[2]) - num(e.g[2])) > VAL_TOL:
                r.bad("P4b", e.line, f"RECEIVED {e.g[1]}={e.g[2]} {e.g[3]} without a matching earlier ALERT")
    else:
        r.na("P4b")
    eps = t.of("EPISODE")
    ops = [e for e in t.of("API") if e.g[0] != "check"]
    if eps or ops:
        r.ok("P4c")
        rec_by_id = {e.g[3]: e for e in rec_evs}
        for e in eps:
            b, v = e.g[1], num(e.g[2])
            if not any(x.line < e.line and x.g[1] == b and abs(num(x.g[2]) - v) < 0.006 for x in rec_evs):
                r.bad("P4c", e.line, f"episode {e.g[0]} ({b}={v}) without an earlier RECEIVED")
        for op in ops:
            aid = attrib.get(op.line)
            if aid is not None and aid in rec_by_id and rec_by_id[aid].line < op.line:
                continue
            b, v = op.extra.get("b"), op.extra.get("v")
            if not any(x.line < op.line and x.g[1] == b and v is not None and abs(num(x.g[2]) - v) < 0.006
                       for x in rec_evs):
                r.bad("P4c", op.line, f"{op.g[0]} operation for {b}={v} without an earlier RECEIVED")
    else:
        r.na("P4c")
    # P4d
    losses = [e for e in t.evs if e.kind in ("LOST", "PROLONGED_AGT", "EMERG_LOSS_OPEN", "EMERG_LOSS_PENDING",
                                             "EMERG_LOSS_PROLONGED", "EMERG_LOSS_NONE")
              or (e.kind == "API" and e.g[0] == "check")]
    if not losses:
        r.na("P4d")
        return
    r.ok("P4d")
    gaps = t.of("GAP")

    def last_rec(b, line):
        e = last_before(recs.get(b, []), line)
        return e.line if e else 0

    for e in losses:
        if e.kind == "API":
            b = e.extra.get("b")
            if not any(x.line < e.line and x.g[0] == b for x in t.evs
                       if x.kind in ("EMERG_LOSS_OPEN", "EMERG_LOSS_PENDING", "EMERG_LOSS_PROLONGED")):
                r.bad("P4d", e.line, f"sensor check for {b} without a coordinator loss report")
            continue
        b = e.g[1] if e.kind in ("LOST", "PROLONGED_AGT") else e.g[0]
        lr = last_rec(b, e.line)
        if e.kind == "LOST":
            g = last_before(gaps, e.line)
            if g is None or g.line < lr:
                r.bad("P4d", e.line, f"SENSOR LOST {b} without a GAP after the last {b} record (line {lr})")
        elif e.kind == "PROLONGED_AGT":
            if not any(lr < x.line < e.line and x.g[0] == b for x in t.of("ENV_PROLONGED")):
                r.bad("P4d", e.line, f"PROLONGED SENSOR LOSS {b} without the artifact's prolonged-loss line")
        else:
            need = "PROLONGED_AGT" if e.kind == "EMERG_LOSS_PROLONGED" else "LOST"
            if not any(lr < x.line < e.line and x.g[1] == b for x in t.of(need)):
                r.bad("P4d", e.line, f"coordinator loss report for {b} without the agent's {need} line")


# --- P5 -----------------------------------------------------------------------
def check_p5(t: Trace, r: Res, att):
    used, comp_res, check_match, unmatched_reports, _ = att
    ops = t.of("API")
    if not comp_res:
        r.na("P5a")
    else:
        r.ok("P5a")
        for c, rec, req, got, missing in comp_res:
            if missing:
                r.bad("P5a", c.line, f"{c.g[1]} action={c.g[2]}: missing {missing}")
    reports = [e for e in t.evs if e.kind in ("EMERG_LOSS_OPEN", "EMERG_LOSS_PENDING", "EMERG_LOSS_PROLONGED")]
    if not ops and not reports:
        r.na("P5b")
    else:
        r.ok("P5b")
        for op in ops:
            if op.g[0] == "check":
                if op.line not in check_match:
                    r.bad("P5b", op.line, f"sensor check for {op.extra.get('b')} without a loss report")
            elif op.line not in used:
                r.bad("P5b", op.line, f"{op.g[0]} operation for {op.extra.get('b')}={op.extra.get('v')}"
                                      f" not attributed to any completed alert (other path)")
        for rep in unmatched_reports:
            r.bad("P5b", rep.line, f"loss report for {rep.g[0]} without a sensor-check request")
    acks = Counter(e.g[0] for e in t.of("ACK"))
    targets = [(c, got) for c, rec, req, got, missing in comp_res if c.g[2] != "monitor" and c.g[3] != "none"]
    if not targets:
        r.na("P5c")
    else:
        r.ok("P5c")
        for c, got in targets:
            ep = c.g[3]
            if acks.get(ep, 0) != len(got):
                r.bad("P5c", c.line, f"episode {ep}: {acks.get(ep, 0)} acks recorded, {len(got)} operations")


# --- P6 -----------------------------------------------------------------------
def check_p6(t: Trace, r: Res):
    recv = t.of("RECEIVED")
    comps = t.of("COMPLETED")
    if not recv and not comps:
        r.na("P6a")
    else:
        r.ok("P6a")
        cnt = Counter(e.g[3] for e in recv)
        for aid, n in cnt.items():
            if n != 1:
                line = next(e.line for e in recv if e.g[3] == aid)
                r.bad("P6a", line, f"{aid} received {n} times")
        ccnt = Counter(e.g[1] for e in comps)
        for aid, n in ccnt.items():
            if n > 1:
                line = next(e.line for e in comps if e.g[1] == aid)
                r.bad("P6a", line, f"{aid} completed {n} times")
        for e in t.of("LATE_COMPLETION"):
            r.bad("P6a", e.line, "late or duplicate completion warning")
        nsev, nep = len(t.of("SEVERITY")), len(t.of("EPISODE"))
        if nsev != len(cnt):
            r.bad("P6a", (recv or comps)[0].line, f"{nsev} 'Final severity' lines for {len(cnt)} received alerts")
        if nep != len(cnt):
            r.bad("P6a", (recv or comps)[0].line, f"{nep} episodes stored for {len(cnt)} received alerts")
    eps = t.of("EPISODE")
    if not eps:
        r.na("P6b")
    else:
        r.ok("P6b")
        ids = [int(e.g[0]) for e in eps]
        if ids != list(range(len(ids))):
            r.bad("P6b", eps[0].line, f"episode ids {ids}")
        observed = defaultdict(list)
        for e in t.of("OUTCOME_HHA"):
            if e.g[1] in ("improved", "stable", "worsened"):
                observed[e.g[0]].append(e)
        agt = Counter((e.g[1], e.g[2]) for e in t.of("OUTCOME_AGT"))
        for ep, lst in observed.items():
            if len(lst) > 1:
                r.bad("P6b", lst[1].line, f"episode {ep}: {len(lst)} observed outcomes")
            for e in lst:
                if agt.get((ep, e.g[1]), 0) != 1:
                    r.bad("P6b", e.line, f"episode {ep} outcome {e.g[1]}: {agt.get((ep, e.g[1]), 0)} agent lines")
        for e in t.of("REPLACED"):
            r.bad("P6b", e.line, "observed outcome replaced")
    alerts = t.of("ALERT")
    if not alerts:
        r.na("P6c")
        return
    r.ok("P6c")
    tier_of: dict[tuple, int] = {}
    open_: dict[str, tuple] = {}
    for e in t.evs:
        if e.kind == "ALERT_STATE":
            tier_of[(AGENT_OF[e.g[0]], e.g[1])] = int(e.g[2])
        elif e.kind == "ALERT":
            ag, b, v = AGENT_OF[e.g[0]], e.g[1], num(e.g[2])
            tier = tier_of.get((ag, b), 1)
            d = "low" if v < LOW[b] else "high"
            cur = open_.get(b)
            if cur and cur[0] == d and cur[1] >= tier:
                r.bad("P6c", e.line, f"duplicate alert {b}={v} (tier {tier}, {d}) while the alert of line "
                                     f"{cur[2]} (tier {cur[1]}) is open")
            open_[b] = (d, tier, e.line)
        elif e.kind == "CLOSED":
            open_.pop(e.g[1], None)
        elif e.kind == "RELEASED":
            open_.pop(e.g[2], None)


# --- P7 -----------------------------------------------------------------------
def check_p7(t: Trace, r: Res, att):
    _, _, _, _, req_of_112 = att
    queries = t.of("QUERY")
    answers = t.of("ANSWER")
    dialog = t.of("DIALOGUE")
    received = {e.g[3]: e for e in t.of("RECEIVED")}
    if not queries and not answers and not t.of("QUERY_DROPPED"):
        for s in ("P7a", "P7b", "P7c"):
            r.na(s)
    else:
        for s in ("P7a", "P7b", "P7c"):
            r.ok(s)
        for e in t.of("QUERY_DROPPED"):
            r.bad("P7a", e.line, "query dropped")
        callers = {e.g[0]: e for e in t.of("CALLER")}
        for q in queries:
            req, qid = q.g[0], q.g[2]
            ans = [a for a in answers if a.g[0] == req and a.g[1] == qid]
            dia = [d for d in dialog if d.g[2] == req and d.g[0] == qid]
            if len(ans) != 1 or len(dia) != 1:
                r.bad("P7a", q.line, f"{qid}: {len(ans)} answers, {len(dia)} dialogue lines")
            if not ans:
                continue
            a = ans[0]
            status, value, source, speaker = a.g[3], a.g[4], a.g[5], a.g[6]
            if not source or not speaker:
                r.bad("P7a", a.line, f"{qid}: empty source or speaker")
            if status == "answered" and source not in ("latest_reading", "history"):
                r.bad("P7a", a.line, f"{qid}: answered with source {source}")
            if status in ("refused", "unknown") and source != "none":
                r.bad("P7a", a.line, f"{qid}: {status} with source {source}")
            if status == "refused" and value in ("unknown_request", "unverified_sender"):
                if speaker != "dta":
                    r.bad("P7a", a.line, f"{qid}: speaker {speaker}, expected dta")
            else:
                patient = callers[req].g[2] if req in callers else None
                if not re.fullmatch(r"dta_for\(\S+\)", speaker) or (patient and speaker != f"dta_for({patient})"):
                    r.bad("P7a", a.line, f"{qid}: speaker {speaker}")
            if dia and (dia[0].g[3], dia[0].g[4], dia[0].g[5]) != (status, value, source):
                r.bad("P7a", dia[0].line, f"{qid}: dialogue line differs from the answer")
            # P7c
            if status == "answered":
                rec = received.get(req)
                if rec is None:
                    r.bad("P7c", a.line, f"{qid}: answered for a request that is not a received alert")
                    continue
                b = rec.g[1]
                lr = last_before(records(t).get(b, []), a.line)
                qtype = a.g[2]
                if qtype == "current_value":
                    want = f"{num(lr.g[1]):.2f}" if lr else None
                    if value != want:
                        r.bad("P7c", a.line, f"{qid}: current_value {value}, H gives {want}")
                elif qtype == "location":
                    want = lr.g[4] if lr else None
                    if value != want:
                        r.bad("P7c", a.line, f"{qid}: location {value}, H gives {want}")
                elif qtype == "previous_episodes":
                    eps = [e.g[0] for e in t.of("EPISODE") if e.line < a.line and e.g[1] == b]
                    last = {}
                    for e in t.of("OUTCOME_HHA"):
                        if e.line < a.line:
                            last[e.g[0]] = e.g[1]
                    c = Counter(last.get(ep, "pending") for ep in eps)
                    want = (f"total={len(eps)};improved={c['improved']};worsened={c['worsened']};"
                            f"stable={c['stable']};unresolved={len(eps) - c['improved'] - c['worsened'] - c['stable']}")
                    if value != want:
                        r.bad("P7c", a.line, f"{qid}: previous_episodes {value}, H gives {want}")
        # P7b
        asks = t.of("ASK")
        forbidden = {"ALERT", "RECEIVED", "EPISODE", "EPISODE_UPD", "OUTCOME_HHA", "API", "CALLER", "DISPATCHER"}
        for i, ask in enumerate(asks):
            q = queries[i] if i < len(queries) else None
            a = next((x for x in answers if q and x.g[0] == q.g[0] and x.g[1] == q.g[2]), None)
            if q is None or a is None:
                r.bad("P7b", ask.line, "question without query/answer pair")
                continue
            for e in t.evs:
                if ask.line < e.line < a.line and e.kind in forbidden:
                    r.bad("P7b", e.line, f"{e.kind} between question (line {ask.line}) and answer (line {a.line})")
    # P7d
    calls = [op for op in t.of("API") if op.g[0] == "112"]
    if not calls:
        r.na("P7d")
        return
    r.ok("P7d")
    callers = t.of("CALLER")
    ccount = Counter(e.g[0] for e in callers)
    ncalls = Counter(req_of_112.get(op.line) for op in calls)
    for op in calls:
        req = req_of_112.get(op.line)
        prev = last_before(callers, op.line)
        if req is None:
            r.bad("P7d", op.line, "112 call without a DISPATCHER line after it")
            continue
        if prev is None or prev.g[0] != req or prev.g[1] != "dta":
            r.bad("P7d", op.line, f"112 call for {req}: preceding CALLER is "
                                  f"{(prev.g[0], prev.g[1]) if prev else None}")
        if ccount[req] != ncalls[req]:
            r.bad("P7d", op.line, f"112 call for {req}: {ccount[req]} CALLER lines for {ncalls[req]} calls")
        if req not in received:
            r.bad("P7d", op.line, f"112 call for {req}: request id is not a received alert")


def check_trace(t: Trace) -> Res:
    r = Res(t)
    att = attribute(t)
    check_p1(t, r)
    check_p2(t, r)
    check_p3(t, r, att[0])
    check_p4(t, r, att[0])
    check_p5(t, r, att)
    check_p6(t, r)
    check_p7(t, r, att)
    return r


# --- report -------------------------------------------------------------------
def cell(results: list[Res], key: str, is_sub: bool) -> tuple[str, int, int, int]:
    n_na = n_hold = n_bad = viol = 0
    for r in results:
        if is_sub:
            s = r.sub.get(key)
            v = None if s is None else len(s)
        else:
            v = r.prop_status(key)
        if v is None:
            n_na += 1
        elif v == 0:
            n_hold += 1
        else:
            n_bad += 1
            viol += v
    if n_bad:
        txt = f"**violated ({viol}; {n_bad} of {len(results)} traces)**"
    elif n_hold:
        txt = f"holds ({n_hold})" + (f", n/a ({n_na})" if n_na else "")
    else:
        txt = "n/a"
    return txt, viol, n_na, n_bad


def git_head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def report(results: list[Res]) -> tuple[str, list[str]]:
    by_set = defaultdict(list)
    for r in results:
        by_set[r.trace.group].append(r)
    sets = [s for s in SET_ORDER if s in by_set] + sorted(set(by_set) - set(SET_ORDER))
    L = []
    L.append("# Properties P1-P7 checked on the scenario traces")
    L.append("")
    L.append("Generated by `python3 tools/check_properties.py` (HEAD at generation: "
             f"{git_head()}). Definitions and expectations: `docs/PROPERTIES.md` "
             "(commit a92ef55, written before this checker). Traces: "
             f"{len(by_set.get('release', []))} release traces (`*_m_run*.log`) and "
             f"{sum(len(v) for k, v in by_set.items() if k != 'release')} ablation traces "
             "(`*_abl_run*.log`) in `scenario_results/raw` (read only).")
    L.append("")
    L.append("Cell: `holds (n)` = holds in n traces; `n/a (m)` = not applicable in m traces; "
             "`violated (c; k of n traces)` = c violations in k traces. Violations are counted "
             "per unit as defined in PROPERTIES.md.")
    L.append("")
    L.append("## 1. Property x trace set")
    L.append("")
    L.append("| Property | " + " | ".join(SET_LABEL.get(s, s) for s in sets) + " |")
    L.append("|---" * (len(sets) + 1) + "|")
    for p in PROPS:
        L.append(f"| {p} | " + " | ".join(cell(by_set[s], p, False)[0] for s in sets) + " |")
    L.append("")
    L.append("## 2. Sub-property x trace set")
    L.append("")
    L.append("| Sub-property | " + " | ".join(SET_LABEL.get(s, s) for s in sets) + " |")
    L.append("|---" * (len(sets) + 1) + "|")
    for p in PROPS:
        for sp in SUBS[p]:
            L.append(f"| {sp} | " + " | ".join(cell(by_set[s], sp, True)[0] for s in sets) + " |")
    L.append("")
    # release per scenario
    L.append("## 3. Release traces per scenario")
    L.append("")
    scen = defaultdict(list)
    for r in by_set.get("release", []):
        scen[r.trace.name.split("_m_run")[0]].append(r)
    L.append("| Scenario | " + " | ".join(PROPS) + " |")
    L.append("|---" * (len(PROPS) + 1) + "|")

    def skey(s):
        m = re.match(r"s(\d+)(\w?)_", s)
        return (int(m.group(1)), m.group(2)) if m else (999, s)
    for s in sorted(scen, key=skey):
        L.append(f"| {s} | " + " | ".join(cell(scen[s], p, False)[0] for p in PROPS) + " |")
    L.append("")
    # comparison with expectations
    L.append("## 4. Comparison with the expectations of PROPERTIES.md (section 3)")
    L.append("")
    L.append("| Trace set | Sub-property | Expected violations | Observed | Match |")
    L.append("|---|---|---|---|---|")
    mismatches = []
    for s in sets:
        for p in PROPS:
            for sp in SUBS[p]:
                exp = EXPECTED_VIOLATIONS.get((s, sp), 0)
                _, obs, _, _ = cell(by_set[s], sp, True)
                if exp or obs:
                    ok = exp == obs
                    L.append(f"| {SET_LABEL.get(s, s)} | {sp} | {exp} | {obs} | {'yes' if ok else '**NO**'} |")
                    if not ok:
                        mismatches.append(f"{SET_LABEL.get(s, s)} {sp}: expected {exp} violations, observed {obs}")
    L.append("")
    L.append("All other (trace set, sub-property) pairs: expected 0 violations, observed 0, unless listed "
             "as a mismatch below.")
    L.append("")
    L.append("Applicability stated in PROPERTIES.md (P2 and P7):")
    L.append("")
    L.append("| Trace set | Property | Expected n/a traces | Observed n/a traces | Match |")
    L.append("|---|---|---|---|---|")
    for (s, p), exp in sorted(EXPECTED_NA.items(), key=lambda x: (SET_ORDER.index(x[0][0]), x[0][1])):
        if s not in by_set:
            continue
        _, _, nna, _ = cell(by_set[s], p, False)
        ok = exp == nna
        L.append(f"| {SET_LABEL.get(s, s)} | {p} | {exp} | {nna} | {'yes' if ok else '**NO**'} |")
        if not ok:
            mismatches.append(f"{SET_LABEL.get(s, s)} {p}: expected n/a in {exp} traces, observed {nna}")
    L.append("")
    L.append("Mismatches: " + ("none." if not mismatches else ""))
    for m in mismatches:
        L.append(f"- {m}")
    L.append("")
    L.append("Each mismatch has a dated note (2026-12-03) under the property in PROPERTIES.md; the "
             "expectations are not edited.")
    L.append("")
    L.append("### 4b. Corrected checks (dated notes of 2026-12-03, after the results)")
    L.append("")
    L.append("`P3d*`: the H of an alert is the records up to the end of the alert's step (the artifact "
             "signals a reading before it writes its record). `P4a*`: the record of the alert's step must "
             "exist within the step with the alert's value, whatever its position relative to the ALERT "
             "line. Shown for information; P3d and P4a above are unchanged.")
    L.append("")
    L.append("| Check | " + " | ".join(SET_LABEL.get(s, s) for s in sets) + " |")
    L.append("|---" * (len(sets) + 1) + "|")
    for sp in CORRECTED:
        L.append(f"| {sp} (vs {CORRECTED[sp]}) | " + " | ".join(cell(by_set[s], sp, True)[0] for s in sets) + " |")
    L.append("")
    # violations list
    L.append("## 5. Violations (trace, line, sub-property)")
    L.append("")
    nviol = 0
    for r in sorted(results, key=lambda r: (SET_ORDER.index(r.trace.group) if r.trace.group in SET_ORDER
                                            else 99, r.trace.name)):
        for sp in [x for p in PROPS for x in SUBS[p]] + list(CORRECTED):
            for line, msg in r.sub.get(sp) or []:
                L.append(f"- `{r.trace.name}:{line}` {sp}: {msg}")
                nviol += 1
    if not nviol:
        L.append("None.")
    L.append("")
    return "\n".join(L), mismatches


# --- self-tests -----------------------------------------------------------------
def _p(msg: str) -> str:
    return "00:00:00.000 [x] INFORMACIÓN " + msg


BASE = [
    "[EnvSensor] Patient environment: controlled (transition 0)",
    "[CTRL-ENV] ACTIVE: patient perceived in controlled (transition 0).",
    "[NON-CTRL-ENV] INACTIVE: patient perceived in controlled (transition 0).",
]


def _step(k, s=97, h=75, g=100, env="controlled", n=None):
    n = n or k
    return [f"[DRIVER] STEP {k} spo2={s} hr={h} glucose={g} pm25=12",
            f"[HHA] | update_record | type=glucose            | value=  {g},00 | mean=  {g},00 | n=    {n} | environment={env}    |",
            f"[HHA] | update_record | type=hr                 | value=   {h},00 | mean=   {h},00 | n=    {n} | environment={env}    |",
            f"[HHA] | update_record | type=spo2               | value=   {s},00 | mean=   {s},00 | n=    {n} | environment={env}    |"]


class TestChecker(unittest.TestCase):
    def run_lines(self, lines):
        return check_trace(parse("\n".join(_p(x) if not x.startswith("  ") else x for x in lines)))

    def test_clean_trace_holds(self):
        r = self.run_lines(BASE + _step(1) + _step(2) + ["[DRIVER] END steps=2"])
        for sp in ("P1a", "P3a", "P3b", "P3c"):
            self.assertEqual(r.sub[sp], [], sp)
        self.assertIsNone(r.sub["P2a"])
        self.assertIsNone(r.prop_status("P7"))

    def test_lost_record_detected(self):
        lines = BASE + _step(1) + _step(2)[:3] + ["[DRIVER] END steps=2"]
        r = self.run_lines(lines)
        self.assertTrue(any("no spo2 record" in m for _, m in r.sub["P3a"]))

    def test_decision_by_inactive_agent(self):
        lines = BASE + _step(1) + ["[NON-CTRL-ENV] Alert state for spo2: open at tier 1"]
        r = self.run_lines(lines)
        self.assertEqual(len(r.sub["P1b"]), 1)

    def test_handover_loss_and_duplicate(self):
        lines = BASE + _step(1, s=88) + [
            "[CTRL-ENV] Alert state for spo2: open at tier 1",
            "[CTRL-ENV] ALERT spo2 value=88 environment=controlled env=good id=alert(controlled_env_agent,1) trend=x",
            "[EnvSensor] Patient environment: noncontrolled (transition 1)",
            "[NON-CTRL-ENV] ACTIVE: patient perceived in noncontrolled (transition 1).",
            "[CTRL-ENV] INACTIVE: patient perceived in noncontrolled (transition 1).",
            "[CTRL-ENV] [ABLATION A3] Hand-over 1 to non_controlled_env_agent: EMPTY state sent; local state "
            "discarded: open alerts=[alert_open(spo2,1)] follow-ups=[] intensive monitoring=[glucose] history of 3",
            "[NON-CTRL-ENV] Took over monitoring: open alerts=[] follow-ups=[] intensive monitoring=[] history "
            "transferred for 0 biomarkers",
            "[ENV-MGR] Hand-over 1 to non_controlled_env_agent confirmed (noncontrolled).",
        ] + _step(2, s=88, env="noncontrolled") + [
            "[NON-CTRL-ENV] Alert state for spo2: open at tier 1",
            "[NON-CTRL-ENV] ALERT spo2 value=88 environment=noncontrolled env=good id=alert(non_controlled_env_agent,1) x",
        ]
        r = self.run_lines(lines)
        self.assertEqual(r.sub["P2a"], [])
        self.assertEqual(len(r.sub["P2b"]), 1)
        self.assertIn("intensive(glucose)", r.sub["P2b"][0][1])
        self.assertEqual(len(r.sub["P6c"]), 1)
        self.assertEqual(r.sub["P4a"], [])

    def test_closed_loop_attribution(self):
        aid = "alert(controlled_env_agent,7)"
        lines = BASE + _step(1, s=88) + [
            "[CTRL-ENV] Alert state for spo2: open at tier 1",
            f"[CTRL-ENV] ALERT spo2 value=88 environment=controlled env=good id={aid} trend=x",
            f"[EMERG] ⚠️  ALERT received: patient=patient_001 marker=spo2 value=88 environment=controlled conf=0.7"
            f" | RiskScore=0.6 (urgent) id={aid}",
            "[EMERG] Final severity: URGENT (x)",
            "[HHA] store_episode | id=0 | patient=patient_001 | spo2=88,0 | controlled/good | risk=0,6(urgent)"
            " | action=call_doctor",
            "[EmergencyAPI] ⚠️  URGENT - MEDICAL CONTACT",
            "  Patient: patient_001",
            "  Biomarker: spo2 = 88,00",
            "  History: [reading(88,0.8,1,wearable)]",
            "[EMERG] Episode 0 ack recorded for spo2 (patient outcome pending follow-up)",
            f"[CTRL-ENV] Alert {aid} completed by the coordinator: action=call_doctor episode=0",
            "[EmergencyAPI] ℹ️  WARNING - FAMILY NOTIFICATION",
            "  Biomarker: spo2 = 88,00",
            "  History: [reading(88,0.8,1,wearable)]",
        ]
        r = self.run_lines(lines)
        self.assertEqual(r.sub["P5a"], [])
        self.assertEqual(r.sub["P5c"], [])
        self.assertEqual(r.sub["P6a"], [])
        self.assertEqual(len(r.sub["P5b"]), 1)          # the family notification: other path
        self.assertEqual(r.sub["P3d"][0][0], 19)        # its history cannot be checked
        self.assertEqual(len(r.sub["P3d"]), 1)

    def test_items(self):
        self.assertEqual(items("[alert_open(spo2,1),followup(spo2,0,0)]"),
                         ["alert_open(spo2,1)", "followup(spo2,0,0)"])
        self.assertEqual(items("[]"), [])


def main(print_only: bool) -> int:
    traces = load_traces()
    results = [check_trace(t) for t in traces]
    text, mismatches = report(results)
    if print_only:
        print(text)
    else:
        OUT_MD.write_text(text, encoding="utf-8")
        print(f"wrote {OUT_MD.relative_to(ROOT)} ({len(traces)} traces)")
    print(f"mismatches with PROPERTIES.md: {len(mismatches)}")
    for m in mismatches:
        print("  " + m)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--test", action="store_true", help="run the self-tests only")
    ap.add_argument("--print", dest="print_only", action="store_true", help="print the report, write nothing")
    args = ap.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestChecker)
    ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
    if args.test or not ok:
        sys.exit(0 if ok else 1)
    sys.exit(main(args.print_only))
