#!/usr/bin/env python3
"""Timing and autonomy measures over the unedited release traces.

Reads scenario_results/raw/*_m_run*.log (69 traces of v1.0.0, read only) and
reports n, median, p95 and max of:

  a) age of the reading when the alert decision is taken (staleness field of
     the ALERT line, computed by the agent, minutes -> ms);
  b) latency from the reading to the call to EmergencyAPIArtifact for the
     same alert (log times);
  c) sensor-loss detection delay beyond 3 expected periods (log times), with
     the analytical bound of RangedSensorArtifact;
  d) hand-over time: ENV-MGR transition line -> "Took over monitoring" of the
     incoming agent (log times);
  e) autonomy: alerts completed by the coordinator without human input, and
     alerts that failed and were released (S11).

Usage: python3 tools/timing_probe.py   (writes tools/timing_results.md)
Standard library only.
"""

import glob
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "scenario_results", "raw")
OUT = os.path.join(ROOT, "tools", "timing_results.md")

# Constants transcribed from src/env/digital_twin/RangedSensorArtifact.java
TIMEOUT_FACTOR = 3
TICK_MS = 250

TS_RE = re.compile(r"^(\d\d):(\d\d):(\d\d)\.(\d{3}) \[([^\]]+)\] \S+ (.*)$")
BIOMARKERS = ("spo2", "hr", "glucose")


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

def read_trace(path):
    """Returns a list of (t_ms, logger, message, continuation_lines).

    Times are milliseconds since midnight of the first line, with day
    roll-over handled (a run may cross 00:00)."""
    entries = []
    offset = 0
    last = None
    with open(path, encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.rstrip("\n")
            m = TS_RE.match(line)
            if m:
                h, mi, s, ms = (int(x) for x in m.groups()[:4])
                t = ((h * 60 + mi) * 60 + s) * 1000 + ms + offset
                if last is not None and t < last - 12 * 3600 * 1000:
                    offset += 24 * 3600 * 1000
                    t += 24 * 3600 * 1000
                last = t
                entries.append([t, m.group(5), m.group(6), []])
            elif entries:
                entries[-1][3].append(line)
    return entries


def pct(values, q):
    """Percentile with linear interpolation (same as numpy's default)."""
    v = sorted(values)
    if not v:
        return float("nan")
    k = (len(v) - 1) * q
    lo = int(k)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def summary(values):
    if not values:
        return {"n": 0, "median": None, "p95": None, "max": None, "min": None}
    return {"n": len(values), "median": statistics.median(values),
            "p95": pct(values, 0.95), "max": max(values), "min": min(values)}


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------

ALERT_RE = re.compile(r"\] ALERT (\w+) value=(\S+) .* staleness=(\S+)min id=(alert\([^)]*\))")
RECV_RE = re.compile(r"\[EMERG\] .*ALERT received: .* marker=(\w+) .* id=(alert\([^)]*\))")
DONE_RE = re.compile(r"\] Alert (alert\([^)]*\)) completed by the coordinator: action=(\w+) episode=(\S+)")
RELEASED_RE = re.compile(r"\] Failed alert (alert\([^)]*\)) released for (\w+)")
NOTDONE_RE = re.compile(r"\] Alert (alert\([^)]*\)) not completed \((\w+)\) after attempt (\d+)")
API_HDR_RE = re.compile(r"\[EmergencyAPI\] .*(CRITICAL - 112 CALL|URGENT - MEDICAL CONTACT|WARNING - FAMILY NOTIFICATION)")
API_BIO_RE = re.compile(r"^\s*Biomarker: (\w+) = ")
CALLER_RE = re.compile(r"\[EmergencyAPI\] CALLER \| request=(alert\([^)]*\))")
HHA_REC_RE = re.compile(r"\| update_record \| type=(\w+)\s*\| value=\s*([\d,.]+)")
TIMEOUT_RE = re.compile(r"\[(\w+)\] Timeout for sensor (\w+) \(no reading for more than (\d+) x (\d+) ms\)")
ENVMGR_RE = re.compile(r"\[ENV-MGR\] Environment: (\w+)$")
TOOK_RE = re.compile(r"\[([A-Z-]+)\] Took over monitoring:")
CONFIRMED_RE = re.compile(r"\[ENV-MGR\] Hand-over (\d+) to (\w+) confirmed")
DRIVER_HUMAN_RE = re.compile(r"\[DRIVER\] (ASK\w*|CANCEL)\b")
DIALOGUE_RE = re.compile(r"\[EMERG\] DIALOGUE query=\S+ type=\S+ request=\S+ -> (\w+)")
API_ACTION = {"CRITICAL - 112 CALL": "call_112",
              "URGENT - MEDICAL CONTACT": "call_doctor",
              "WARNING - FAMILY NOTIFICATION": "notify_family"}
AGENT_OF_TAG = {"CTRL-ENV": "controlled_env_agent", "NON-CTRL-ENV": "non_controlled_env_agent"}


def analyse(path):
    name = os.path.basename(path)
    E = read_trace(path)
    res = defaultdict(list)

    last_record = {}         # biomarker -> (t, value) of last HHA update_record
    alerts = {}              # id -> dict
    api_calls = []           # (t, biomarker, action, index)
    callers = {}             # id -> t
    human_events = []        # t
    transitions = []         # (t, new environment)
    takeovers = []           # (t, agent tag)
    confirmed = []           # (t, seq, agent)
    envmgr_started_seen = False

    for i, (t, logger, msg, cont) in enumerate(E):
        m = HHA_REC_RE.search(msg)
        if m:
            last_record[m.group(1)] = (t, float(m.group(2).replace(",", ".")))
            continue
        m = ALERT_RE.search(msg)
        if m:
            typ, val, stale, aid = m.groups()
            rec = last_record.get(typ)
            alerts[aid] = {"type": typ, "value": float(val), "t_alert": t,
                           "staleness_ms": float(stale) * 60000.0,
                           "t_reading": rec[0] if rec else None,
                           "reading_value": rec[1] if rec else None}
            continue
        m = RECV_RE.search(msg)
        if m:
            a = alerts.setdefault(m.group(2), {"type": m.group(1)})
            a.setdefault("t_recv", t)
            continue
        m = DONE_RE.search(msg)
        if m:
            a = alerts.setdefault(m.group(1), {})
            a["t_done"] = t
            a["action"] = m.group(2)
            continue
        m = RELEASED_RE.search(msg)
        if m:
            alerts.setdefault(m.group(1), {})["released"] = t
            continue
        m = NOTDONE_RE.search(msg)
        if m:
            alerts.setdefault(m.group(1), {}).setdefault("not_completed", []).append(
                (t, m.group(2), int(m.group(3))))
            continue
        m = API_HDR_RE.search(msg)
        if m:
            bio = None
            for c in cont:
                mb = API_BIO_RE.match(c)
                if mb:
                    bio = mb.group(1)
                    break
            api_calls.append((t, bio, API_ACTION[m.group(1)], i))
            continue
        m = CALLER_RE.search(msg)
        if m:
            callers[m.group(1)] = t
            continue
        m = DIALOGUE_RE.search(msg)
        if m:
            res["e_dialogue"].append(m.group(1))
            continue
        if DRIVER_HUMAN_RE.search(msg):
            human_events.append((t, DRIVER_HUMAN_RE.search(msg).group(1)))
            continue
        m = ENVMGR_RE.search(msg)
        if m:
            # The first one is printed by the start plan, before
            # "Environment manager started.": it is not a transition.
            if envmgr_started_seen:
                transitions.append((t, m.group(1), i))
            continue
        if "[ENV-MGR] Environment manager started." in msg:
            envmgr_started_seen = True
            continue
        m = TOOK_RE.search(msg)
        if m:
            takeovers.append((t, m.group(1), i))
            continue
        m = CONFIRMED_RE.search(msg)
        if m:
            confirmed.append((t, int(m.group(1)), m.group(2)))
            continue
        m = TIMEOUT_RE.search(msg)
        if m:
            art, typ, factor, period = m.groups()
            rec = last_record.get(typ) if typ in BIOMARKERS else None
            if rec is None:
                res["c_excluded"].append((name, art, typ,
                                          "biomarker without a logged reading" if typ in BIOMARKERS
                                          else "ambient sensor: reading times not logged at INFO"))
            else:
                beyond = t - rec[0] - int(factor) * int(period)
                res["c"].append(beyond)
                res["c_rows"].append((name, typ, int(period), t - rec[0], beyond))
            continue

    # a) staleness field
    for aid, a in alerts.items():
        if "staleness_ms" in a:
            res["a"].append(a["staleness_ms"])
            if a.get("t_reading") is not None:
                # consistency check: log time of the ALERT line minus the log
                # time of the reading (not reported as a), for comparison
                res["a_logcheck"].append(a["t_alert"] - a["t_reading"])
                if a["reading_value"] != a["value"]:
                    res["a_value_mismatch"].append((name, aid))

    # b) reading -> API call of the same alert. The API call is the first
    # EmergencyAPI header (112 / doctor / family) for the alert's biomarker
    # after the coordinator's "ALERT received ... id=<alert>" and not after its
    # "completed by the coordinator" line. It is ambiguous when another alert
    # for the same biomarker is in progress in that interval.
    for aid, a in alerts.items():
        if "t_recv" not in a or "t_done" not in a:
            continue
        if a.get("action") == "monitor":
            res["b_no_call"].append((name, aid))
            continue
        cands = [c for c in api_calls if c[1] == a["type"] and a["t_recv"] <= c[0] <= a["t_done"]]
        others = [b for bid, b in alerts.items() if bid != aid and b.get("type") == a["type"]
                  and "t_recv" in b and "t_done" in b
                  and b["t_recv"] <= a["t_done"] and a["t_recv"] <= b["t_done"]]
        if not cands:
            res["b_unpaired"].append((name, aid, a.get("action")))
            continue
        if others:
            res["b_ambiguous"].append((name, aid))
            continue
        call = cands[0]
        if a.get("t_reading") is None:
            res["b_unpaired"].append((name, aid, "no reading line"))
            continue
        lat = call[0] - a["t_reading"]
        res["b"].append(lat)
        res["b_rows"].append((name, aid, a["type"], call[2], a.get("action"), lat,
                              call[0] - a["t_alert"]))
        # the call-to-reading latency using the agent's ts instead of the log
        # time of the reading (ALERT log time - staleness)
        res["b_ts"].append(call[0] - (a["t_alert"] - a["staleness_ms"]))
        if call[2] == "call_112" and aid in callers:
            res["b_112_id_checked"].append(aid)

    # d) hand-over
    for k, (t, env, idx) in enumerate(transitions):
        nxt = transitions[k + 1][0] if k + 1 < len(transitions) else float("inf")
        tk = [x for x in takeovers if x[0] >= t and x[2] > idx and x[0] < nxt]
        expected_tag = "CTRL-ENV" if env == "controlled" else "NON-CTRL-ENV"
        if not tk:
            res["d_unpaired"].append((name, t, env))
            continue
        if tk[0][1] != expected_tag:
            res["d_wrong_agent"].append((name, t, env, tk[0][1]))
            continue
        res["d"].append(tk[0][0] - t)
        res["d_rows"].append((name, env, tk[0][0] - t))
        cf = [c for c in confirmed if c[0] >= t and c[0] < nxt]
        if cf:
            res["d_confirmed"].append(cf[0][0] - t)

    # e) autonomy
    for aid, a in alerts.items():
        if "t_alert" not in a:
            continue
        res["e_alerts"].append((name, aid))
        if "t_done" in a:
            human = [h for h in human_events if a["t_alert"] <= h[0] <= a["t_done"]]
            if human:
                res["e_completed_with_human"].append((name, aid, [h[1] for h in human]))
            else:
                res["e_completed_no_human"].append((name, aid, a.get("action")))
            res["e_alert_to_done"].append(a["t_done"] - a["t_alert"])
        elif "released" in a:
            res["e_released"].append((name, aid, a.get("not_completed", [])))
        else:
            res["e_other"].append((name, aid, a.get("not_completed", [])))
    res["e_human_events"] = [(name, h[1]) for h in human_events]
    return res


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def fmt(x, d=1):
    return "—" if x is None else f"{x:.{d}f}"


def row(label, values, source, d=1):
    s = summary(values)
    return (f"| {label} | {s['n']} | {fmt(s['median'], d)} | {fmt(s['p95'], d)} | "
            f"{fmt(s['max'], d)} | {source} |")


def main():
    paths = sorted(glob.glob(os.path.join(RAW, "*_m_run*.log")))
    if len(paths) != 69:
        print(f"WARNING: expected 69 traces, found {len(paths)}", file=sys.stderr)
    R = defaultdict(list)
    for p in paths:
        r = analyse(p)
        for k, v in r.items():
            R[k].extend(v)

    actions = Counter(x[2] for x in R["e_completed_no_human"])
    human_kinds = Counter(k for _, k in R["e_human_events"])
    n_alerts = len(R["e_alerts"])
    n_done = len(R["e_completed_no_human"]) + len(R["e_completed_with_human"])
    released_scen = Counter(x[0].split("_m_run")[0] for x in R["e_released"])
    c_periods = sorted({x[2] for x in R["c_rows"]})

    L = []
    L.append("# Timing and autonomy measures over the release traces")
    L.append("")
    L.append("Generated by `python3 tools/timing_probe.py` from the "
             f"{len(paths)} unedited traces `scenario_results/raw/*_m_run*.log` "
             "(release runs, v1.0.0). The traces are only read. Times in ms.")
    L.append("")
    L.append("Log times have a resolution of 1 ms and are written by java.util.logging "
             "when the line is logged; they are an upper bound of the moment the event "
             "happened (a line is logged after the action it reports, within the same "
             "operation or plan step).")
    L.append("")
    L.append("## Summary")
    L.append("")
    L.append("| Measure | n | median | p95 | max | Source of the value |")
    L.append("|---|---|---|---|---|---|")
    L.append(row("a) Age of the reading at the alert decision", R["a"],
                 "**field computed by the agent** (`staleness`, minutes x 60000)", 2))
    L.append(row("b) Reading -> EmergencyAPIArtifact call", R["b"], "trace log times"))
    L.append(row("c) Sensor-loss detection beyond 3 periods", R["c"], "trace log times"))
    L.append(row("d) Hand-over: transition -> \"Took over monitoring\"", R["d"], "trace log times"))
    L.append("")
    L.append(f"e) Autonomy: {n_alerts} alerts raised; {n_done} completed by the coordinator "
             f"({len(R['e_completed_no_human'])} with no human input between the alert and "
             f"its completion, {len(R['e_completed_with_human'])} with human input in that "
             f"interval); {len(R['e_released'])} failed and released; "
             f"{len(R['e_other'])} in neither state at the end of the trace.")
    L.append("")

    # a
    L.append("## a) Age of the reading when the alert decision is taken")
    L.append("")
    L.append("Source: the `staleness=<x>min` field of the ALERT line "
             "(`src/agt/inc/common_monitoring.asl`, `+!escalate`, computed at line 814 "
             "as `(Now - SafeTs) / 60000.0` and printed at line 862). `Ts` is the "
             "timestamp the sensor artifact attaches to the reading "
             "(`EnvSensorArtifact.push_reading`, `System.currentTimeMillis()`); `Now` is "
             "`system.time` when `+!escalate` starts, i.e. after the alert decision "
             "(`check_alert`). Converted to ms by x 60000. This is a value computed by the "
             "agent, not a log time.")
    L.append("")
    sa = summary(R["a"])
    L.append(f"n = {sa['n']}; min {fmt(sa['min'], 2)}, median {fmt(sa['median'], 2)}, "
             f"p95 {fmt(sa['p95'], 2)}, max {fmt(sa['max'], 2)} ms. "
             f"Values: {dict(sorted(Counter(round(x, 3) for x in R['a']).items()))} "
             "(value in ms: count).")
    L.append("")
    sl = summary(R["a_logcheck"])
    L.append(f"Cross-check with log times (not the measure a): log time of the ALERT line "
             f"minus log time of the last `HHA update_record` of the same biomarker, "
             f"n = {sl['n']}, median {fmt(sl['median'])}, p95 {fmt(sl['p95'])}, "
             f"max {fmt(sl['max'])} ms. Alerts whose preceding record has a different value: "
             f"{len(R['a_value_mismatch'])}.")
    L.append("")

    # b
    L.append("## b) Latency from the reading to the call to EmergencyAPIArtifact")
    L.append("")
    L.append("How the two ends are logged:")
    L.append("")
    L.append("- The reading timestamp `ts` itself is only logged at level FINE "
             "(`EnvSensorArtifact.push_reading`), which is not in the traces. In the same "
             "operation, right after taking `ts`, the reading is persisted and "
             "`HumanHistoryArtifact` logs `| update_record | type=<biomarker> | value=...`. "
             "The reading time used is the log time of the last `update_record` of the "
             "alert's biomarker before the ALERT line (its value is checked to be the "
             "alert's value, see a).")
    L.append("- The API call is the header line that `EmergencyAPIArtifact` logs at the "
             "start of the operation: `CRITICAL - 112 CALL` (`call_112`), "
             "`URGENT - MEDICAL CONTACT` (`call_doctor`) or "
             "`WARNING - FAMILY NOTIFICATION` (`notify_family`); the biomarker is on its "
             "`Biomarker:` continuation line. These lines carry no alert id.")
    L.append("- Pairing: for each alert, the coordinator's `ALERT received ... id=<alert>` "
             "and the agent's `Alert <alert> completed by the coordinator: action=<A>` "
             "delimit the triage; the API call is the first header line for the alert's "
             "biomarker inside that interval. An alert is excluded as ambiguous if another "
             "alert for the same biomarker is being triaged in an overlapping interval. "
             "Alerts completed with `action=monitor` make no API call and are excluded. "
             "For 112 calls the pairing is also confirmed by the alert id in the "
             "`CALLER | request=<alert>` line.")
    L.append("")
    sb = summary(R["b"])
    sbt = summary(R["b_ts"])
    L.append(f"Result (log times): n = {sb['n']}; median {fmt(sb['median'])}, "
             f"p95 {fmt(sb['p95'])}, max {fmt(sb['max'])} ms (min {fmt(sb['min'])}).")
    L.append("")
    L.append(f"Same latency with the reading time taken as `ALERT log time - staleness` "
             f"(mixes a log time and an agent field): median {fmt(sbt['median'])}, "
             f"p95 {fmt(sbt['p95'])}, max {fmt(sbt['max'])} ms.")
    L.append("")
    by_act = defaultdict(list)
    for r in R["b_rows"]:
        by_act[r[3]].append(r[5])
    L.append("| API operation | n | median | p95 | max |")
    L.append("|---|---|---|---|---|")
    for k in sorted(by_act):
        s = summary(by_act[k])
        L.append(f"| {k} | {s['n']} | {fmt(s['median'])} | {fmt(s['p95'])} | {fmt(s['max'])} |")
    L.append("")
    L.append(f"Excluded: {len(R['b_no_call'])} alerts completed with action=monitor (no call); "
             f"{len(R['b_ambiguous'])} ambiguous; {len(R['b_unpaired'])} without a matching "
             f"call; alerts not completed (see e) have no call. 112 calls confirmed by alert "
             f"id: {len(R['b_112_id_checked'])}.")
    if R["b_unpaired"]:
        L.append("")
        L.append("Unpaired: " + "; ".join(f"{n} {a} ({x})" for n, a, x in R["b_unpaired"]))
    if R["b_ambiguous"]:
        L.append("")
        L.append("Ambiguous: " + "; ".join(f"{n} {a}" for n, a in R["b_ambiguous"]))
    top = sorted(R["b_rows"], key=lambda r: -r[5])[:5]
    L.append("")
    L.append("Largest five: " + "; ".join(
        f"{r[0]} {r[2]} {r[3]} {r[5]} ms (ALERT line -> call {r[6]} ms)" for r in top) + ".")
    L.append("")

    # c
    L.append("## c) Sensor-loss detection delay beyond 3 expected periods")
    L.append("")
    L.append("Code (`src/env/digital_twin/RangedSensorArtifact.java`): a watchdog thread "
             f"sleeps TICK_MS = {TICK_MS} ms, then checks every sensor; a sensor becomes "
             f"lost when `now - last > TIMEOUT_FACTOR x periodMs` (TIMEOUT_FACTOR = "
             f"{TIMEOUT_FACTOR}); `last` is set by `receive()` in the reading operation. "
             "**Analytical bound:** the first check after `last + 3P` happens at most one "
             f"tick later, so the delay beyond 3P is in (0, {TICK_MS}] ms plus the time of "
             "one pass of the loop and of `beginExtSession()` (not bounded by the code; "
             "a few ms when the artifact is not busy). With the ticks not aligned to the "
             "readings, the delay is expected to be roughly uniform within that interval "
             "across runs, but within one run it is fixed by the phase of the watchdog.")
    L.append("")
    L.append("Measured (log times): `Timeout for sensor <b> (no reading for more than 3 x P ms)` "
             "minus the last `HHA update_record` of the same biomarker, minus 3P. The "
             "`update_record` line is logged after `last` is set, so the measure slightly "
             "underestimates the true delay (by the time between `receive()` and the HHA "
             "log line, ~1 ms). Ambient sensors are excluded: their reading times are not "
             "logged at INFO (and the home motion/light/noise sensors never send readings "
             "in the traces).")
    L.append("")
    sc = summary(R["c"])
    L.append(f"Result: n = {sc['n']} (biomarker sensors; periods P = {c_periods} ms); "
             f"min {fmt(sc['min'])}, median {fmt(sc['median'])}, p95 {fmt(sc['p95'])}, "
             f"max {fmt(sc['max'])} ms beyond 3P.")
    L.append("")
    L.append("| Trace | Sensor | P (ms) | Silence before timeout (ms) | Beyond 3P (ms) |")
    L.append("|---|---|---|---|---|")
    for r in R["c_rows"]:
        L.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |")
    L.append("")
    exc = Counter((x[1], x[2], x[3]) for x in R["c_excluded"])
    L.append("Excluded timeouts: " + "; ".join(
        f"[{a}] {t}: {n} ({why})" for (a, t, why), n in sorted(exc.items())) + ".")
    L.append("")

    # d
    L.append("## d) Hand-over time")
    L.append("")
    L.append("Start: `[ENV-MGR] Environment: <new>` (`context_manager.asl`, `+!transition`), "
             "printed before the artifacts are updated and before `hand_over` is sent to "
             "the outgoing monitor; the first such line of each trace is printed by the "
             "start plan and is not a transition. End: the first `Took over monitoring` "
             "line after it, printed by the incoming agent at the end of `+!take_over`, "
             "after the transferred state has been merged. The ENV-MGR line "
             "`Hand-over <n> to <agent> confirmed` is not used: it is written by "
             "`!verify_handover` after a fixed `.wait(handover_timeout)` and measures the "
             "wait, not the hand-over.")
    L.append("")
    sd = summary(R["d"])
    scf = summary(R["d_confirmed"])
    L.append(f"Result (log times): n = {sd['n']}; min {fmt(sd['min'])}, median {fmt(sd['median'])}, "
             f"p95 {fmt(sd['p95'])}, max {fmt(sd['max'])} ms.")
    L.append("")
    L.append(f"For contrast, transition -> `confirmed` line: n = {scf['n']}, median "
             f"{fmt(scf['median'])}, max {fmt(scf['max'])} ms (the fixed wait).")
    L.append("")
    L.append(f"Transitions without a take-over before the next transition or the end: "
             f"{len(R['d_unpaired'])}; take-over by the wrong agent: {len(R['d_wrong_agent'])}.")
    if R["d_unpaired"]:
        L.append("")
        L.append("Unpaired: " + "; ".join(f"{n} -> {e}" for n, _, e in R["d_unpaired"]))
    L.append("")

    # e
    L.append("## e) Autonomy")
    L.append("")
    L.append("An alert is one ALERT line of a monitoring agent (`alert(<agent>, <n>)`). "
             "Completed = the agent logs `Alert <id> completed by the coordinator`. "
             "Human input = a scenario-driver event that stands for a person: "
             "`[DRIVER] ASK` (a question from the emergency-centre operator, phase M "
             "dialogue) or `[DRIVER] CANCEL intensive` (an operator cancels intensive "
             "monitoring). Acknowledgements from doctor, family and 112 are simulated by "
             "`EmergencyAPIArtifact` in the same operation and are not counted as human "
             "input (in a deployment they would be). No alert waits for a human answer "
             "in the code: the coordinator replies `completed` at the end of the triage.")
    L.append("")
    L.append("| | Count |")
    L.append("|---|---|")
    L.append(f"| Alerts raised | {n_alerts} |")
    L.append(f"| Completed by the coordinator | {n_done} ({100.0 * n_done / n_alerts:.1f} %) |")
    L.append(f"| — with no human input between alert and completion | "
             f"{len(R['e_completed_no_human'])} ({100.0 * len(R['e_completed_no_human']) / n_alerts:.1f} %) |")
    L.append(f"| — with human input in that interval | {len(R['e_completed_with_human'])} |")
    L.append(f"| Failed and released (no coordinator reply after 3 attempts) | {len(R['e_released'])} |")
    L.append(f"| Neither completed nor released at the end of the trace | {len(R['e_other'])} |")
    L.append("")
    L.append(f"Actions of the completed alerts: {dict(sorted(actions.items()))}.")
    L.append("")
    L.append(f"Human-input events in the traces: {dict(sorted(human_kinds.items()))}; "
             "none falls inside an alert's triage interval unless stated above.")
    L.append("")
    dlg = Counter(R["e_dialogue"])
    L.append(f"Questions of the emergency-centre operator (`[DRIVER] ASK112`, S19-S20) all "
             f"arrive after the 112 alert has been completed; the coordinator answers each "
             f"one without human input: {dict(sorted(dlg.items()))} "
             f"(n = {sum(dlg.values())}; `unknown` and `refused` are answers given by the "
             "coordinator, not failures).")
    L.append("")
    se = summary(R["e_alert_to_done"])
    L.append(f"ALERT line -> completion line (log times): n = {se['n']}, median "
             f"{fmt(se['median'])}, p95 {fmt(se['p95'])}, max {fmt(se['max'])} ms.")
    L.append("")
    L.append(f"Released alerts by scenario: {dict(sorted(released_scen.items()))}.")
    for n, aid, nc in R["e_released"]:
        L.append(f"- {n}: {aid}, attempts not completed: "
                 + ", ".join(f"{r} after attempt {k}" for _, r, k in nc))
    if R["e_other"]:
        L.append("")
        L.append("The alerts in neither state are the second alert of each S11 run: the "
                 "third attempt was sent and the trace ends (driver STOP) before "
                 "`alert_retry_timeout` (5000 ms, common_monitoring.asl line 770) expires, "
                 "so the release is not observed. They are not counted as released.")
    for n, aid, nc in R["e_other"]:
        L.append(f"- (neither) {n}: {aid}, attempts not completed: "
                 + ", ".join(f"{r} after attempt {k}" for _, r, k in nc))
    L.append("")

    # comparison
    L.append("## Comparison with the earlier exploratory values")
    L.append("")
    L.append("Not used to tune anything; listed only to explain differences.")
    L.append("")
    L.append("| Measure | Exploratory | This probe |")
    L.append("|---|---|---|")
    L.append(f"| a | median 1 ms, p95 7 ms, n=117 | median {fmt(sa['median'], 2)}, "
             f"p95 {fmt(sa['p95'], 2)}, n={sa['n']} |")
    L.append(f"| b | p50 17, p95 31, max 169 ms, n=108 | p50 {fmt(sb['median'])}, "
             f"p95 {fmt(sb['p95'])}, max {fmt(sb['max'])}, n={sb['n']} |")
    L.append(f"| c | 163-174 ms beyond 3P, n=18 | {fmt(sc['min'])}-{fmt(sc['max'])}, n={sc['n']} |")
    L.append(f"| d | p50 10, max 19 ms, n=51 | p50 {fmt(sd['median'])}, max {fmt(sd['max'])}, "
             f"n={sd['n']} |")
    L.append("")
    L.append("The probe reproduces n exactly for a, b, c and d and the values of a. For b, "
             "c and d the values are lower than the exploratory ones (b by ~7 ms at the "
             "median, d by ~2 ms; c spans 150-169 instead of 163-174). The exploratory "
             "definitions of the start and end lines are not recorded; two candidates "
             "were tried and did not reproduce them (reading time = last `[DRIVER] STEP` "
             "line for c; start = `[DRIVER] GOTO` for d, which exists for only 18 of the 51 "
             "transitions). The difference is left unexplained; the values above follow "
             "the pairings stated in each section.")
    L.append("")

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("\n".join(L[:14]))
    print(f"\nWritten {OUT}")


if __name__ == "__main__":
    main()
