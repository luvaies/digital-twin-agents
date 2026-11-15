#!/usr/bin/env python3
"""
Extract facts from the RAW JaCaMo scenario traces (scenario_results/raw/*.log).

This script only READS the traces with regular expressions. It does not
simulate or re-compute any agent decision. Every extracted event keeps the
original trace line number and text so it can be checked against the log.

Each trace is assigned to the phase of scenarios/EXPECTED.md it was run for,
from its label (file name suffix):
    baseline_runN -> section A   (code before any fix, ad8f794)
    runN          -> section B   (fixes A..N, 589677f)
    prefix_runN   -> diagnostic run of s4c before the AQI fix (589677f)
    c_runN        -> section C   (2a004da)
    d_runN        -> section D   (e591d71)
    e_runN        -> section E   (2ea69a8)
    f_runN        -> section F   (review of alert blocking and failure handling)
    before_runN   -> section F, "before this review" predictions: base code
                     4793943 run with the new driver and scenarios S7-S12
    g_runN .. l_runN -> sections G-L
    m_runN        -> section M   (dialogue with the 112: S1-S18 regression + S19, S20)
    anything else -> not assigned to a phase (no checks)
The checks are a literal encoding of the corresponding EXPECTED.md section,
which was written before the runs of that phase.

Output: scenario_results/summary.json and scenario_results/summary.md

Usage: python3 scenarios/extract.py
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "scenario_results" / "raw"
OUT_JSON = ROOT / "scenario_results" / "summary.json"
OUT_MD = ROOT / "scenario_results" / "summary.md"

LINE = re.compile(r"^(\d\d:\d\d:\d\d\.\d{3}) \[([^\]]+)\] (\S+) (.*)$")
AGENT_LOGGER = "jason.asSemantics.TransitionSystem."

# (event kind, regex on the message text). First match wins.
PATTERNS = [
    ("driver_step", re.compile(r"\[DRIVER\] STEP (\d+) spo2=(\S+) hr=(\S+)")),
    # Phase M (only these new lines match; listed first, they take no existing line)
    ("api_caller", re.compile(r"\[EmergencyAPI\] CALLER \| request=(.+?) \| kind=(\S+) \| on_behalf_of=(\S+)$")),
    ("api_dispatcher", re.compile(r"\[EmergencyAPI\] DISPATCHER \| request=(.+?) \| dispatcher=(\S+)$")),
    ("api_answer", re.compile(r"\[EmergencyAPI\] ANSWER \| request=(.+?) \| query=(\S+) \| type=(\S+) \| "
                              r"status=(\S+) \| value=(\S+) \| source=(\S+) \| speaker=(\S+)$")),
    ("api_query", re.compile(r"\[EmergencyAPI\] QUERY \| request=(.+?) \| dispatcher=(\S+) \| query=(\S+) \| type=(\S+)$")),
    ("api_query_dropped", re.compile(r"\[EmergencyAPI\] QUERY DROPPED \| reason=(\S+)")),
    ("coord_dialogue", re.compile(r"\[EMERG\] DIALOGUE query=(\S+) type=(\S+) request=(.+?) -> (\S+) \((.*), source=(\S+)\)$")),
    ("driver_ask", re.compile(r"\[DRIVER\] (ASK112(?:_AS|_WRONG_DISPATCHER)?) (.*) before step (\d+)")),
    # Phase G
    ("env_status_change", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] Environment -> status=(\w+) current=(\[.*?\]) missing=(\[.*?\])")),
    ("intensive_state", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] INTENSIVE MONITORING of (\w+) (ACTIVE|CANCELLED)")),
    ("intensive_escalate", re.compile(r"\[NON-CTRL-ENV\] (.+?) - reading #(\d+) of (\d+) normally required; intensive monitoring")),
    ("coord_intensive_req", re.compile(r"\[EMERG\] Intensive monitoring of (\w+) requested to (\S+)")),
    ("coord_cancel", re.compile(r"\[EMERG\] Operator cancels intensive monitoring of (\w+)")),
    ("coord_112_cooldown", re.compile(r"\[EMERG\] .*112 was already called for (\w+) within the cooldown")),
    ("coord_loss_pending", re.compile(r"\[EMERG\] SENSOR LOSS with (\d+) reading\(s\) awaiting confirmation: (\w+)")),
    ("coord_prolonged", re.compile(r"\[EMERG\] PROLONGED SENSOR LOSS: (\w+)")),
    ("agent_prolonged", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] PROLONGED SENSOR LOSS: (\w+)")),
    ("nonctrl_sensor_line", re.compile(r"\[NON-CTRL-ENV\] Non-controlled sensor: (\w+)=")),
    ("hha_env", re.compile(r"\[HHA\] \| update_env +\| type=(\w+) +\|.*environment=(\w+)")),
    ("hha_record", re.compile(r"\[HHA\] \| update_record \| type=(\w+) +\|.*environment=(\w+)")),
    ("driver_goto", re.compile(r"\[DRIVER\] GOTO (\w+)")),
    ("sensor_lost", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] SENSOR LOST: (\w+)")),
    ("sensor_restored", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] SENSOR RESTORED: (\w+)")),
    ("fallback", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] Fallback for (\w+): (.*)")),
    ("monitoring_state", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] Monitoring state: (\w+)")),
    ("env_sensor_lost", re.compile(r"\] (?:Env|Ambient) sensor (\w+) lost")),
    ("coord_sensor_loss", re.compile(r"\[EMERG\] SENSOR LOSS(?: during open alert)?: (\w+)(.*)")),
    ("coord_sensor_restored", re.compile(r"\[EMERG\] Sensor (\w+) restored")),
    ("api_sensor_check", re.compile(r"\[EmergencyAPI\] .*asked to check patient \(sensor loss\) for (\S+)")),
    ("alert_retry", re.compile(r"Alert (\S+) not completed \((\w+)\) after attempt (\d+); resending \(attempt (\d+) of (\d+)\)")),
    ("alert_failed", re.compile(r"ALERT (\S+) for (\w+) \(tier (\d+)\) FAILED after (\d+) attempts")),
    ("alert_completed", re.compile(r"Alert (\S+) completed by the coordinator: action=(\w+) episode=(\S+)")),
    ("handover", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] Hand-over to (\S+): open alerts=(\S*) follow-ups=(\S*)(?: intensive monitoring=(\S*))?")),
    ("takeover", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] Took over monitoring: open alerts=(\S*) follow-ups=(\S*)(?: intensive monitoring=(\S*))?")),
    ("handover_confirmed", re.compile(r"\[ENV-MGR\] Hand-over (\d+) to (\S+) confirmed")),
    ("handover_error", re.compile(r"\[ENV-MGR\] (ERROR: hand-over.*|WARNING: hand-over.*)")),
    ("update_episode", re.compile(r"\[HHA\] update_episode \| id=(\d+) \| severity=(\w+) \| action=(\w+)")),
    ("driver_pollution", re.compile(r"\[DRIVER\] STEP (\d+) pollution=(\S+)")),
    ("driver_aqi", re.compile(r"\[DRIVER\] STEP (\d+) aqi=(\S+)")),
    ("environment", re.compile(r"\[ENV-MGR\] Environment: (\w+)")),
    ("degraded_start", re.compile(r"start plan failed")),
    ("reading_failed", re.compile(r"Failed to process reading for (\S+)")),
    ("confirmation_pending", re.compile(r"\[NON-CTRL-ENV\] (.+?) - reading #(\d+) of (\d+) required")),
    ("confirmation_reached", re.compile(r"\[NON-CTRL-ENV\] (.+?) confirmed after (\d+) readings")),
    ("agent_alert", re.compile(
        r"\[(CTRL-ENV|NON-CTRL-ENV)\] ALERT (\S+) value=(\S+) environment=(\S+) env=(\S+) "
        r"conf=(\S+) .*?RiskScore=(\S+) \((\w+)\)")),
    ("alert_tier", re.compile(r"Alert state for (\S+): open at tier (\d+)")),
    ("alert_closed", re.compile(r"Alert for (\S+) closed: value (\S+) back in normal range")),
    ("followup_started", re.compile(r"Follow-up started for episode (\d+) \((\S+)\)")),
    ("agent_outcome", re.compile(r"\] Episode (\d+) outcome: (\w+) \((\S+), after (\d+) follow-up")),
    ("escalation_failed", re.compile(r"Escalation failed for (\S+)")),
    ("coord_alert_received", re.compile(
        r"\[EMERG\] .*ALERT received(?: \(legacy format\))?: patient=(\S+) marker=(\S+) value=(\S+)"
        r"(?: environment=(\S+) conf=(\S+) \| RiskScore=(\S+) \((\w+)\))?")),
    ("coord_threshold", re.compile(r"\[EMERG\] .*(CRITICAL|URGENT|WARNING): (\S+)=(\S+) (crosses|with low|borderline)")),
    ("coord_final_severity", re.compile(r"\[EMERG\] Final severity: (\w+)")),
    ("coord_cbr", re.compile(r"\[EMERG\] (CBR.*)")),
    ("coord_protocol", re.compile(
        r"\[EMERG\] .*(CRITICAL PROTOCOL: Calling 112|112 already called recently|"
        r"URGENT PROTOCOL: Contacting medical professional|Doctor already contacted|"
        r"WARNING PROTOCOL: Notifying family|Family already notified|MONITOR: No action)")),
    ("coord_combined", re.compile(r"\[EMERG\] .*(COMBINED FACTORS.*|ESCALATING TO CRITICAL.*)")),
    ("coord_env_data", re.compile(r"\[EMERG\] Environmental data updated: (\S+)=(\S+)")),
    ("coord_ack", re.compile(r"\[EMERG\] Episode (\d+) ack recorded for (\S+)")),
    ("coord_outcome", re.compile(r"\[EMERG\] Episode (\d+) outcome recorded: (\w+) \(from (\S+)\)")),
    ("store_episode", re.compile(
        r"\[HHA\] store_episode \| id=(\d+) \| patient=(\S+) \| (\S+)=(\S+) \| (\S+) \| "
        r"risk=\S+\((\w+)\) \| action=(\w+)")),
    ("api_call", re.compile(r"\[EmergencyAPI\] .*(Emergency services dispatched|Medical professional notified|"
                            r"Family/caregiver notified) for (\S+)")),
    ("triage_failed", re.compile(r"execute_triage failed")),
    ("no_plan", re.compile(r"(No (?:relevant|applicable) plan.*|no relevant plan.*)", re.I)),
    ("parse_error", re.compile(r"error parsing \"([^\"]+)\".*?line (\d+)")),
]

TIMELINE_KINDS = ("env_status_change", "intensive_state", "intensive_escalate", "coord_intensive_req",
                  "coord_cancel", "coord_112_cooldown", "coord_loss_pending", "coord_prolonged",
                  "agent_prolonged", "driver_goto", "sensor_lost", "sensor_restored", "coord_sensor_loss",
                  "api_sensor_check", "alert_retry", "alert_failed", "handover", "takeover",
                  "handover_confirmed", "handover_error", "update_episode", "agent_alert", "alert_tier", "alert_closed", "coord_alert_received",
                  "coord_final_severity", "coord_cbr", "coord_protocol", "coord_combined",
                  "api_call", "confirmation_pending", "confirmation_reached", "environment",
                  "escalation_failed", "reading_failed", "degraded_start", "store_episode",
                  "followup_started", "agent_outcome", "coord_outcome", "coord_ack",
                  "api_caller", "api_dispatcher", "api_answer", "api_query", "api_query_dropped",
                  "coord_dialogue", "driver_ask")


def _grab(rx: str, text: str):
    m = re.search(rx, text)
    return m.group(1) if m else None


def agent_of(logger: str) -> str:
    return logger[len(AGENT_LOGGER):] if logger.startswith(AGENT_LOGGER) else logger


def parse_log(path: Path) -> dict:
    header = {}
    events = []
    npe = 0
    step = 0
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    # Group each timestamped log record with its continuation lines (multi-line
    # .print messages such as the start-up banners), skipping stack traces.
    records = []
    for no, raw in enumerate(lines, 1):
        if raw.startswith("# "):
            for kv in raw[2:].split():
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    header[k] = v
            continue
        if "NullPointerException" in raw and "IntendedMeans.getPlan" in raw:
            npe += 1
            continue
        m = LINE.match(raw)
        if m:
            records.append([no] + list(m.groups()))
        elif records and raw.strip() and not raw.startswith("\tat ") and not raw.startswith("    at "):
            records[-1][4] += " " + raw.strip()
    for no, ts, logger, _level, msg in records:
        for kind, rx in PATTERNS:
            mm = rx.search(msg)
            if mm:
                if kind == "driver_step":
                    step = int(mm.group(1))
                events.append(dict(line=no, time=ts, step=step, source=agent_of(logger),
                                   kind=kind, groups=list(mm.groups()), text=msg.strip()[:300]))
                break
    return dict(file=path.name, header=header, npe_count=npe, events=events)


def summarize(run: dict) -> dict:
    ev = run["events"]
    kinds = Counter(e["kind"] for e in ev)
    alerts = [dict(step=e["step"], agent=e["source"], marker=e["groups"][1], value=e["groups"][2],
                   environment=e["groups"][3], env_status=e["groups"][4], conf=e["groups"][5],
                   riskscore=e["groups"][6], risk_level=e["groups"][7], line=e["line"],
                   id=_grab(r" id=(\S+)", e["text"]), trend=_grab(r" trend=(\w+)", e["text"]),
                   ambient=_grab(r" ambient=(\w+)", e["text"]))
              for e in ev if e["kind"] == "agent_alert"]

    def pick(kind, *names):
        return [dict(step=e["step"], agent=e["source"], line=e["line"], **dict(zip(names, e["groups"])))
                for e in ev if e["kind"] == kind]
    first_low = next((e["step"] for e in ev if e["kind"] == "driver_step"
                      and float(e["groups"][1]) < 97.0), None)
    return dict(
        file=run["file"],
        commit=run["header"].get("commit"),
        commit_dirty=run["header"].get("dirty"),
        exit=run["header"].get("exit"),
        npe_count=run["npe_count"],
        steps=max((e["step"] for e in ev if e["kind"] == "driver_step"), default=0),
        first_low_spo2_step=first_low,
        environments=[e["groups"][0] for e in ev if e["kind"] == "environment"],
        degraded_agents=sorted({e["source"] for e in ev if e["kind"] == "degraded_start"}),
        parse_errors=sorted({f"{e['groups'][0]}:{e['groups'][1]}" for e in ev if e["kind"] == "parse_error"}),
        reading_failures=kinds.get("reading_failed", 0),
        confirmations=[dict(step=e["step"], agent=e["source"], text=e["text"]) for e in ev
                       if e["kind"] in ("confirmation_pending", "confirmation_reached")],
        agent_alerts=alerts,
        alert_tiers=[dict(step=e["step"], agent=e["source"], marker=e["groups"][0],
                          tier=int(e["groups"][1])) for e in ev if e["kind"] == "alert_tier"],
        alerts_closed=[dict(step=e["step"], agent=e["source"], marker=e["groups"][0],
                            value=e["groups"][1]) for e in ev if e["kind"] == "alert_closed"],
        escalation_failures=kinds.get("escalation_failed", 0),
        coordinator_alerts=[dict(step=e["step"], patient=e["groups"][0], marker=e["groups"][1],
                                 value=e["groups"][2], environment=e["groups"][3],
                                 riskscore=e["groups"][5], risk_level=e["groups"][6]) for e in ev
                            if e["kind"] == "coord_alert_received"],
        final_severities=[dict(step=e["step"], severity=e["groups"][0]) for e in ev
                          if e["kind"] == "coord_final_severity"],
        protocols=[dict(step=e["step"], protocol=e["groups"][0]) for e in ev
                   if e["kind"] == "coord_protocol"],
        combined=[dict(step=e["step"], text=e["groups"][0]) for e in ev if e["kind"] == "coord_combined"],
        api_calls=[dict(step=e["step"], call=e["groups"][0], marker=e["groups"][1]) for e in ev
                   if e["kind"] == "api_call"],
        cbr=[dict(step=e["step"], text=e["groups"][0]) for e in ev if e["kind"] == "coord_cbr"],
        stored_episodes=[dict(step=e["step"], id=int(e["groups"][0]), patient=e["groups"][1],
                              marker=e["groups"][2], value=e["groups"][3].replace(",", "."),
                              context=e["groups"][4], severity=e["groups"][5], action=e["groups"][6])
                         for e in ev if e["kind"] == "store_episode"],
        acks=[dict(step=e["step"], line=e["line"], id=int(e["groups"][0])) for e in ev
              if e["kind"] == "coord_ack"],
        followups=[dict(step=e["step"], agent=e["source"], id=int(e["groups"][0])) for e in ev
                   if e["kind"] == "followup_started"],
        outcomes=[dict(step=e["step"], id=int(e["groups"][0]), outcome=e["groups"][1],
                       source=e["groups"][2]) for e in ev if e["kind"] == "coord_outcome"],
        no_plan_warnings=kinds.get("no_plan", 0),
        gotos=pick("driver_goto", "env"),
        sensors_lost=pick("sensor_lost", "tag", "marker"),
        sensors_restored=pick("sensor_restored", "tag", "marker"),
        fallbacks=pick("fallback", "tag", "marker", "text"),
        monitoring_states=pick("monitoring_state", "tag", "state"),
        env_sensors_lost=pick("env_sensor_lost", "type"),
        coord_sensor_losses=pick("coord_sensor_loss", "marker", "rest"),
        coord_sensor_restored=pick("coord_sensor_restored", "marker"),
        api_sensor_checks=pick("api_sensor_check", "marker"),
        alert_retries=pick("alert_retry", "id", "reason", "attempt", "next", "max"),
        alert_failures=pick("alert_failed", "id", "marker", "tier", "attempts"),
        alerts_completed=pick("alert_completed", "id", "action", "episode"),
        handovers=pick("handover", "tag", "to", "alerts", "followups", "intensive"),
        takeovers=pick("takeover", "tag", "alerts", "followups", "intensive"),
        env_statuses=pick("env_status_change", "tag", "status", "current", "missing"),
        intensive_states=pick("intensive_state", "tag", "marker", "state"),
        intensive_escalations=pick("intensive_escalate", "marker", "n", "of"),
        coord_intensive_reqs=pick("coord_intensive_req", "marker", "to"),
        coord_cancels=pick("coord_cancel", "marker"),
        coord_112_cooldowns=pick("coord_112_cooldown", "marker"),
        coord_loss_pending=pick("coord_loss_pending", "n", "marker"),
        coord_prolonged=pick("coord_prolonged", "marker"),
        agent_prolonged=pick("agent_prolonged", "tag", "marker"),
        nonctrl_sensor_lines=pick("nonctrl_sensor_line", "type"),
        hha_env=pick("hha_env", "type", "environment"),
        hha_records=pick("hha_record", "type", "environment"),
        handovers_confirmed=pick("handover_confirmed", "seq", "to"),
        handover_errors=pick("handover_error", "text"),
        episode_updates=pick("update_episode", "id", "severity", "action"),
        agent_outcomes=[dict(step=e["step"], agent=e["source"], id=int(e["groups"][0]), outcome=e["groups"][1],
                             n=int(e["groups"][3])) for e in ev if e["kind"] == "agent_outcome"],
        timeline=[dict(line=e["line"], step=e["step"], source=e["source"], kind=e["kind"], text=e["text"])
                  for e in ev if e["kind"] in TIMELINE_KINDS],
        # phase M
        callers=pick("api_caller", "request", "kind", "patient"),
        dispatchers=pick("api_dispatcher", "request", "dispatcher"),
        answers=pick("api_answer", "request", "query", "qtype", "status", "value", "source", "speaker"),
        queries=pick("api_query", "request", "dispatcher", "query", "qtype"),
        queries_dropped=pick("api_query_dropped", "reason"),
        dialogue_lines=pick("coord_dialogue", "query", "qtype", "request", "status", "value", "source"),
        api_112_lines=[e["line"] for e in ev if e["kind"] == "api_call" and e["groups"][0] == "Emergency services dispatched"],
    )


# ---------------------------------------------------------------------------
# Coordinator episodes: one per "ALERT received", with the coordinator and
# artifact events that follow it until the next "ALERT received".
# The alerting agent is the earliest not-yet-matched agent ALERT line with the
# same marker and value (the patient id cannot be used: since c30898e both
# agents use patient_001).
# ---------------------------------------------------------------------------
def coordinator_episodes(run: dict) -> list:
    eps = []
    pending = []
    for e in run["events"]:
        if e["kind"] == "agent_alert":
            pending.append(e)
        elif e["kind"] == "coord_alert_received":
            g = e["groups"]
            src = next((a for a in pending if a["groups"][1] == g[1] and a["groups"][2] == g[2]), None)
            if src is not None:
                pending.remove(src)
            eps.append(dict(step=e["step"], line=e["line"], patient=g[0],
                            from_agent=src["source"] if src else None,
                            marker=g[1], value=g[2], environment=g[3],
                            riskscore=g[5], risk_level=g[6],
                            final=None, cbr=None, protocols=[], combined=[],
                            api_calls=[], stored=None))
        elif eps:
            ep = eps[-1]
            if e["kind"] == "coord_final_severity" and ep["final"] is None:
                ep["final"] = e["groups"][0].lower()
            elif e["kind"] == "coord_cbr" and ep["cbr"] is None:
                ep["cbr"] = e["groups"][0]
            elif e["kind"] == "coord_protocol":
                ep["protocols"].append(e["groups"][0])
            elif e["kind"] == "coord_combined":
                ep["combined"].append(e["groups"][0])
            elif e["kind"] == "api_call":
                ep["api_calls"].append(e["groups"][0])
            elif e["kind"] == "store_episode" and ep["stored"] is None:
                ep["stored"] = dict(id=int(e["groups"][0]), severity=e["groups"][5],
                                    action=e["groups"][6])
    return eps


# ---------------------------------------------------------------------------
# Check helpers
# ---------------------------------------------------------------------------
DOCTOR = "Medical professional notified"
FAMILY = "Family/caregiver notified"
E112 = "Emergency services dispatched"
CTRL, NCTRL = "controlled_env_agent", "non_controlled_env_agent"


def _near(x, y, tol=1e-3):
    try:
        return abs(float(x) - float(y)) < tol
    except (TypeError, ValueError):
        return False


def _alerts(s, agent):
    return [a for a in s["agent_alerts"] if a["agent"] == agent]


def _eps(eps, agent):
    return [e for e in eps if e["from_agent"] == agent]


def _check(expected, ok, observed):
    return dict(expected=expected, result="PASS" if ok else "FALLO", observed=observed)


def _info(expected, observed):
    return dict(expected=expected, result="NOT ASSERTED", observed=observed)


def _fmt_alerts(lst):
    return "; ".join(f"step {a['step']} R={a['riskscore']} ({a['risk_level']}) env={a['environment']}"
                     for a in lst) or "none"


def _fmt_eps(lst):
    return "; ".join(f"step {e['step']} final={e['final']} cbr='{(e['cbr'] or '')[:40]}' "
                     f"api={e['api_calls']} combined={len(e['combined'])}" for e in lst) or "none"


def _short_call(c):
    return {DOCTOR: "doctor", FAMILY: "family", E112: "112"}.get(c, c)


def _action_seq(eps):
    """[(step, severity before CBR ("Final severity" line), [calls])] for every coordinator alert."""
    return [(e["step"], e["final"], [_short_call(c) for c in e["api_calls"]]) for e in eps]


def _no_alert_checks(s):
    return [
        _check("no ALERT line from any monitoring agent", not s["agent_alerts"],
               _fmt_alerts(s["agent_alerts"])),
        _check("no 'ALERT received' in the coordinator", not s["coordinator_alerts"],
               f"{len(s['coordinator_alerts'])} received"),
        _check("no call to emergency services, doctor or family", not s["api_calls"],
               str([a["call"] for a in s["api_calls"]]) or "none"),
    ]


def _confirm_texts(s):
    return [c["text"] for c in s["confirmations"]]


def _has_confirm_sequence(s, n_expected=1):
    """#1 of 3, #2 of 3 and 'confirmed after 3' appear n_expected times each."""
    t = _confirm_texts(s)
    return (sum("reading #1 of 3" in c for c in t) == n_expected
            and sum("reading #2 of 3" in c for c in t) == n_expected
            and sum("confirmed after 3 readings" in c for c in t) == n_expected)


# ---------------------------------------------------------------------------
# Section B (runN, 589677f)
# ---------------------------------------------------------------------------
def checks_B(scenario: str, s: dict, eps: list) -> list:
    C = []
    ctrl, nctrl = _alerts(s, CTRL), _alerts(s, NCTRL)
    ectrl, enctrl = _eps(eps, CTRL), _eps(eps, NCTRL)
    confs = _confirm_texts(s)
    if scenario in ("s1_normal", "s4a_combined_91"):
        return _no_alert_checks(s)

    first_low = s["first_low_spo2_step"]
    if scenario == "s2_controlled":
        a0 = ctrl[0] if ctrl else None
        C.append(_check("controlled_env_agent alerts at the first 88 reading (step 6), "
                        "R = 0.5935 (warning)",
                        bool(a0) and a0["step"] == first_low and _near(a0["riskscore"], 0.5935)
                        and a0["risk_level"] == "warning", _fmt_alerts(ctrl[:1])))
        e0 = ectrl[0] if ectrl else None
        C.append(_check("coordinator: final urgent, CBR cold start, call_doctor",
                        bool(e0) and e0["final"] == "urgent" and "cold start" in (e0["cbr"] or "")
                        and DOCTOR in e0["api_calls"], _fmt_eps(ectrl[:1])))
        C.append(_check("no combined factors (controlled environment)",
                        not s["combined"], str([c["text"] for c in s["combined"]]) or "none"))
        n0 = nctrl[0] if nctrl else None
        C.append(_check("non_controlled_env_agent alerts at step 8 after 3 confirmations, "
                        "R = 0.520 (warning)",
                        bool(n0) and n0["step"] == first_low + 2 and _near(n0["riskscore"], 0.52025)
                        and n0["risk_level"] == "warning"
                        and any("confirmed after 3 readings" in c for c in confs),
                        _fmt_alerts(nctrl[:1])))
        en0 = enctrl[0] if enctrl else None
        C.append(_check("…→ urgent → doctor cooldown → notify_family",
                        bool(en0) and en0["final"] == "urgent"
                        and any("Doctor already contacted" in p for p in en0["protocols"])
                        and FAMILY in en0["api_calls"], _fmt_eps(enctrl[:1])))
        C.append(_check("no further alerts (exactly one alert per agent)",
                        len(ctrl) == 1 and len(nctrl) == 1,
                        f"controlled={len(ctrl)}, noncontrolled={len(nctrl)}"))
        return C

    if scenario == "s3_noncontrolled":
        C.append(_check("non_controlled_env_agent prints #1 of 3, #2 of 3, confirmed after 3",
                        any("reading #1 of 3" in c for c in confs)
                        and any("reading #2 of 3" in c for c in confs)
                        and any("confirmed after 3 readings" in c for c in confs),
                        " | ".join(confs[:3]) or "none"))
        n0 = nctrl[0] if nctrl else None
        C.append(_check("non_controlled_env_agent escalates at step 8, R = 0.563 (warning)",
                        bool(n0) and n0["step"] == first_low + 2 and _near(n0["riskscore"], 0.563)
                        and n0["risk_level"] == "warning", _fmt_alerts(nctrl[:1])))
        en0 = enctrl[0] if enctrl else None
        C.append(_check("…→ urgent → notify_family",
                        bool(en0) and en0["final"] == "urgent" and FAMILY in en0["api_calls"],
                        _fmt_eps(enctrl[:1])))
        a0 = ctrl[0] if ctrl else None
        C.append(_check("controlled_env_agent also alerts at step 6, without confirmation, "
                        "R = 0.6325 (urgent)",
                        bool(a0) and a0["step"] == first_low and _near(a0["riskscore"], 0.6325)
                        and a0["risk_level"] == "urgent", _fmt_alerts(ctrl[:1])))
        e0 = ectrl[0] if ectrl else None
        C.append(_check("…→ call_doctor → 'COMBINED FACTORS' printed, no escalation (PM 35 ≤ 50)",
                        bool(e0) and DOCTOR in e0["api_calls"]
                        and any("COMBINED FACTORS" in c for c in e0["combined"])
                        and not any("ESCALATING" in c for c in e0["combined"])
                        and E112 not in e0["api_calls"], _fmt_eps(ectrl[:1])))
        first_any = min((a["step"] for a in s["agent_alerts"]), default=None)
        C.append(_check("the intended behaviour (confirmation before escalation) is not met "
                        "(first escalation happens before the 3rd confirmation)",
                        first_any is not None and first_any < first_low + 2,
                        f"first escalation at step {first_any}"))
        return C

    if scenario == "s4b_combined_88":
        a0 = ctrl[0] if ctrl else None
        e0 = ectrl[0] if ectrl else None
        C.append(_check("step 6: controlled_env_agent alerts, R = 0.6325",
                        bool(a0) and a0["step"] == first_low and _near(a0["riskscore"], 0.6325),
                        _fmt_alerts(ctrl[:1])))
        C.append(_check("…→ urgent → call_doctor → COMBINED FACTORS → "
                        "'ESCALATING TO CRITICAL … (65)' → call_112",
                        bool(e0) and e0["final"] == "urgent" and DOCTOR in e0["api_calls"]
                        and any("COMBINED FACTORS" in c for c in e0["combined"])
                        and any("ESCALATING TO CRITICAL" in c and "65" in c for c in e0["combined"])
                        and E112 in e0["api_calls"], _fmt_eps(ectrl[:1])))
        a1 = ctrl[1] if len(ctrl) > 1 else None
        e1 = ectrl[1] if len(ectrl) > 1 else None
        C.append(_check("probably: emergency_ack clears alert_open and controlled_env_agent alerts "
                        "again at step 7, R = 0.5075 → urgent with doctor cooldown → notify_family",
                        bool(a1) and a1["step"] == first_low + 1 and _near(a1["riskscore"], 0.5075)
                        and bool(e1) and e1["final"] == "urgent" and FAMILY in e1["api_calls"],
                        _fmt_alerts(ctrl[1:2]) + " / " + _fmt_eps(ectrl[1:2])))
        n0 = nctrl[0] if nctrl else None
        en0 = enctrl[0] if enctrl else None
        C.append(_check("non_controlled_env_agent alerts at step 8 → notify_family",
                        bool(n0) and n0["step"] == first_low + 2 and bool(en0)
                        and FAMILY in en0["api_calls"],
                        _fmt_alerts(nctrl[:1]) + " / " + _fmt_eps(enctrl[:1])))
        return C
    return C


def checks_A(s: dict) -> list:
    """EXPECTED.md section A (code before fixes A and B)."""
    return [
        _check("every biomarker reading ends in 'Failed to process reading … Ignoring.'",
               s["reading_failures"] > 0, f"{s['reading_failures']} such lines"),
        _check("no ALERT line", not s["agent_alerts"], _fmt_alerts(s["agent_alerts"])),
        _check("the coordinator receives nothing", not s["coordinator_alerts"],
               f"{len(s['coordinator_alerts'])} received"),
    ]


def checks_prefix(scenario: str, s: dict, eps: list) -> list:
    """Diagnostic run of s4c at 589677f, before 4d8ea42 (described in EXPECTED.md §C)."""
    return [
        _check("'COMBINED FACTORS' printed", any("COMBINED FACTORS" in c["text"] for c in s["combined"]),
               str([c["text"][:60] for c in s["combined"]]) or "none"),
        _check("no 'ESCALATING TO CRITICAL' (the AQI reading replaced pollution)",
               not any("ESCALATING" in c["text"] for c in s["combined"]),
               str([c["text"][:60] for c in s["combined"]]) or "none"),
    ]


# ---------------------------------------------------------------------------
# Sections C, D, E: the triage is the same in C, D and E for S1–S5b.
# ---------------------------------------------------------------------------
def _triage_checks_CDE(scenario: str, s: dict, eps: list) -> list:
    C = []
    ctrl, nctrl = _alerts(s, CTRL), _alerts(s, NCTRL)
    tiers = [(t["step"], t["tier"]) for t in s["alert_tiers"]]
    closed = [c["step"] for c in s["alerts_closed"]]
    acts = _action_seq(eps)
    first_low = s["first_low_spo2_step"]

    if scenario in ("s1_normal", "s4a_combined_91"):
        return _no_alert_checks(s)

    if scenario == "s2_controlled":
        a0 = ctrl[0] if ctrl else None
        C.append(_check("only controlled_env_agent alerts: step 6, R = 0.5935 (warning), Tier 1",
                        len(ctrl) == 1 and not nctrl and a0["step"] == first_low
                        and _near(a0["riskscore"], 0.5935) and a0["risk_level"] == "warning"
                        and tiers == [(first_low, 1)], _fmt_alerts(s["agent_alerts"]) + f" tiers={tiers}"))
        C.append(_check("coordinator urgent → call_doctor; no combined factors",
                        acts == [(first_low, "urgent", ["doctor"])] and not s["combined"],
                        f"{acts} combined={len(s['combined'])}"))
        C.append(_check("non_controlled_env_agent prints no confirmation and no ALERT",
                        not s["confirmations"] and not nctrl,
                        f"{len(s['confirmations'])} confirmation lines, {len(nctrl)} alerts"))
        C.append(_check("exactly 1 coordinator alert", len(s["coordinator_alerts"]) == 1,
                        f"{len(s['coordinator_alerts'])}"))
        return C

    if scenario == "s3_noncontrolled":
        n0 = nctrl[0] if nctrl else None
        C.append(_check("controlled_env_agent does not alert", not ctrl, _fmt_alerts(ctrl)))
        C.append(_check("non_controlled_env_agent: #1 of 3 (6), #2 of 3 (7), confirmed and ALERT at 8, "
                        "R = 0.563 (warning)",
                        _has_confirm_sequence(s) and len(nctrl) == 1 and n0["step"] == first_low + 2
                        and _near(n0["riskscore"], 0.563) and n0["risk_level"] == "warning",
                        " | ".join(c[:45] for c in _confirm_texts(s)) + " / " + _fmt_alerts(nctrl)))
        e0 = eps[0] if eps else None
        C.append(_check("coordinator urgent → call_doctor → 'COMBINED FACTORS', no escalation (PM 35)",
                        acts == [(first_low + 2, "urgent", ["doctor"])]
                        and any("COMBINED FACTORS" in c for c in e0["combined"])
                        and not any("ESCALATING" in c for c in e0["combined"]),
                        f"{acts} combined={[c[:30] for c in (e0['combined'] if e0 else [])]}"))
        C.append(_check("exactly 1 coordinator alert (confirmations before escalating are met)",
                        len(s["coordinator_alerts"]) == 1, f"{len(s['coordinator_alerts'])}"))
        return C

    if scenario in ("s4b_combined_88", "s4c_combined_aqi"):
        n0 = nctrl[0] if nctrl else None
        e0 = eps[0] if eps else None
        C.append(_check("no alert from controlled_env_agent", not ctrl, _fmt_alerts(ctrl)))
        C.append(_check("non_controlled_env_agent alerts at step 8 after 3 confirmations, R = 0.563",
                        _has_confirm_sequence(s) and len(nctrl) == 1 and n0["step"] == first_low + 2
                        and _near(n0["riskscore"], 0.563), _fmt_alerts(nctrl)))
        C.append(_check("urgent → call_doctor → COMBINED FACTORS → 'ESCALATING TO CRITICAL … (65 …)' "
                        "→ call_112",
                        bool(e0) and e0["final"] == "urgent" and e0["api_calls"] == [DOCTOR, E112]
                        and any("COMBINED FACTORS" in c for c in e0["combined"])
                        and any("ESCALATING TO CRITICAL" in c and "65" in c for c in e0["combined"]),
                        _fmt_eps(eps[:1])))
        C.append(_check("ack does not close the alert: exactly 1 coordinator alert, no alert in steps 9–12",
                        len(s["coordinator_alerts"]) == 1 and len(s["agent_alerts"]) == 1,
                        f"{len(s['coordinator_alerts'])} coordinator, {len(s['agent_alerts'])} agent alerts"))
        return C

    if scenario == "s5a_reopen_controlled":
        C.append(_check("controlled_env_agent: Tier 1 at 6, closed at 8, Tier 1 at 10, Tier 2 at 11; "
                        "no alert at 7 and 12",
                        tiers == [(6, 1), (10, 1), (11, 2)] and closed == [8] and not nctrl
                        and [a["step"] for a in ctrl] == [6, 10, 11],
                        f"tiers={tiers} closed={closed} alerts={[a['step'] for a in s['agent_alerts']]}"))
        C.append(_check("step 6 urgent → doctor; step 10 urgent → doctor cooldown → family; "
                        "step 11 critical → 112",
                        acts == [(6, "urgent", ["doctor"]), (10, "urgent", ["family"]),
                                 (11, "critical", ["112"])], str(acts)))
        C.append(_check("step 6 R = 0.5935", bool(ctrl) and _near(ctrl[0]["riskscore"], 0.5935),
                        _fmt_alerts(ctrl[:1])))
        C.append(_check("3 coordinator alerts in total", len(s["coordinator_alerts"]) == 3,
                        f"{len(s['coordinator_alerts'])}"))
        return C

    if scenario == "s5b_reopen_noncontrolled":
        C.append(_check("non_controlled_env_agent: confirmations 6–8 → Tier 1 at 8; closed at 9; "
                        "confirmations 10–12 → Tier 1 at 12; Tier 2 at 13; no alert at 14",
                        _has_confirm_sequence(s, 2) and tiers == [(8, 1), (12, 1), (13, 2)]
                        and closed == [9] and [a["step"] for a in nctrl] == [8, 12, 13],
                        f"tiers={tiers} closed={closed} alerts={[a['step'] for a in s['agent_alerts']]}"))
        C.append(_check("step 8 urgent → doctor (combined factors, no escalation); step 12 urgent → "
                        "family; step 13 critical → 112",
                        acts == [(8, "urgent", ["doctor"]), (12, "urgent", ["family"]),
                                 (13, "critical", ["112"])]
                        and bool(eps) and any("COMBINED FACTORS" in c for c in eps[0]["combined"])
                        and not any("ESCALATING" in c["text"] for c in s["combined"]), str(acts)))
        C.append(_check("controlled_env_agent never alerts; 3 coordinator alerts",
                        not ctrl and len(s["coordinator_alerts"]) == 3,
                        f"ctrl alerts={len(ctrl)}, coordinator={len(s['coordinator_alerts'])}"))
        return C
    return C


def checks_C(scenario: str, s: dict, eps: list) -> list:
    C = _triage_checks_CDE(scenario, s, eps)
    if scenario in ("s5a_reopen_controlled", "s5b_reopen_noncontrolled") and len(eps) >= 2:
        C.append(_info("CBR at the second alert: 'only 1 matching cases' if episode 0 already has a "
                       "non-pending outcome (exact count not asserted: ack race)", eps[1]["cbr"] or "none"))
    return C


# Expected follow-up outcomes, section D: {scenario: [(id, outcome, step)]}
OUTCOMES_D = {
    "s1_normal": [], "s4a_combined_91": [],
    "s2_controlled": [(0, "stable", 9)],
    "s3_noncontrolled": [(0, "stable", 11)],
    "s4b_combined_88": [(0, "stable", 11)],
    "s4c_combined_aqi": [(0, "stable", 11)],
    "s5a_reopen_controlled": [(0, "improved", 8), (1, "worsened", 11)],
    "s5b_reopen_noncontrolled": [(0, "improved", 9), (1, "worsened", 13)],
}
CBR_D = {
    "s2_controlled": ["cold start"], "s3_noncontrolled": ["cold start"],
    "s4b_combined_88": ["cold start"], "s4c_combined_aqi": ["cold start"],
    "s5a_reopen_controlled": ["cold start", "only 1 matching", "only 0 matching"],
    "s5b_reopen_noncontrolled": ["cold start", "only 1 matching", "only 0 matching"],
}


def _episode_checks_D(scenario: str, s: dict, eps: list) -> list:
    C = []
    stores = s["stored_episodes"]
    if scenario in ("s1_normal", "s4a_combined_91"):
        C.append(_check("no episode stored, no outcome", not stores and not s["outcomes"],
                        f"{len(stores)} stored, {len(s['outcomes'])} outcomes"))
        return C
    # ack recorded on the episode stored most recently before it
    bad = []
    seen = -1
    ev_order = sorted([("s", x["step"], x["id"], i) for i, x in enumerate(stores)] +
                      [("a", a["step"], a["id"], a["line"]) for a in s["acks"]], key=lambda t: (t[1], t[0] == "a"))
    for kind, _step, i, _ in ev_order:
        if kind == "s":
            seen = max(seen, i)
        elif i != seen:
            bad.append(i)
    C.append(_check("every 'ack recorded' is for the episode just stored (no one-episode lag)",
                    bool(s["acks"]) and not bad,
                    f"acks={[a['id'] for a in s['acks']]} stored={[x['id'] for x in stores]}"))
    C.append(_check("all episodes have patient=patient_001",
                    all(x["patient"] == "patient_001" for x in stores),
                    str(sorted({x['patient'] for x in stores}))))
    C.append(_check("'Follow-up started' for every stored episode",
                    sorted(f["id"] for f in s["followups"]) == sorted(x["id"] for x in stores),
                    f"followups={[f['id'] for f in s['followups']]}"))
    got = [(o["id"], o["outcome"], o["step"]) for o in s["outcomes"]]
    C.append(_check(f"episode outcomes {OUTCOMES_D[scenario]} (id, outcome, step)",
                    got == OUTCOMES_D[scenario], str(got)))
    cbr = [e["cbr"] or "" for e in eps]
    exp = CBR_D[scenario]
    C.append(_check(f"CBR messages in order: {exp}",
                    len(cbr) == len(exp) and all(x in c for x, c in zip(exp, cbr)),
                    " | ".join(c[:45] for c in cbr)))
    return C


def checks_D(scenario: str, s: dict, eps: list) -> list:
    return _triage_checks_CDE(scenario, s, eps) + _episode_checks_D(scenario, s, eps)


# Section E, S6: per cycle (88 step, 83 step, 97 step)
S6_CYCLES = [(6, 7, 8), (131, 132, 133), (256, 257, 258), (381, 382, 383)]


def checks_S6(s: dict, eps: list) -> list:
    C = []
    # Severity AFTER the CBR = severity of the stored episode ("Final severity" is
    # printed by resolve_final_severity, i.e. before the CBR adjustment).
    acts = [(e["step"], (e["stored"] or {}).get("severity"), [_short_call(c) for c in e["api_calls"]])
            for e in eps]
    exp_acts = [(6, "urgent", ["doctor"]), (7, "critical", ["112"]),
                (131, "urgent", ["doctor"]), (132, "critical", ["family"]),
                (256, "urgent", ["doctor"]), (257, "critical", ["family"]),
                (381, "critical", ["112"]), (382, "critical", ["family"])]
    C.append(_check("triage per alert, severity after CBR (stored episode): (6 urgent doctor) (7 critical 112) (131 urgent doctor) "
                    "(132 critical family) (256 urgent doctor) (257 critical family) "
                    "(381 CRITICAL 112) (382 critical family)", acts == exp_acts, str(acts)))
    tiers = [(t["step"], t["tier"]) for t in s["alert_tiers"]]
    closed = [c["step"] for c in s["alerts_closed"]]
    C.append(_check("Tier 1 at each 88, Tier 2 at each 83, alert closed at each first 97",
                    tiers == [(a, t) for c in S6_CYCLES for a, t in ((c[0], 1), (c[1], 2))]
                    and closed == [c[2] for c in S6_CYCLES], f"tiers={tiers} closed={closed}"))
    cbr = [(e["step"], e["cbr"] or "") for e in eps]
    exp_cbr = [(6, "cold start"), (7, "only 0 matching"), (131, "only 1 matching"),
               (132, "only 1 matching"), (256, "only 2 matching"), (257, "only 2 matching"),
               (381, "escalating urgent → critical"), (382, "keeping critical")]
    C.append(_check("CBR: cold, 0, 1, 1, 2, 2, ESCALATE urgent → critical (rate 1), keep critical "
                    "(rate 0)",
                    len(cbr) == len(exp_cbr) and all(st == es and x in c
                                                     for (st, c), (es, x) in zip(cbr, exp_cbr)),
                    " | ".join(f"{st}: {c[:50]}" for st, c in cbr)))
    st = [(x["id"], x["severity"], x["action"], x["value"]) for x in s["stored_episodes"]]
    C.append(_check("episode 6 stored as critical / call_112 with value 88",
                    len(st) > 6 and st[6][1:3] == ("critical", "call_112") and st[6][3].startswith("88"),
                    str(st[6] if len(st) > 6 else st)))
    got = [(o["id"], o["outcome"], o["step"]) for o in s["outcomes"]]
    exp_out = [(0, "worsened", 7), (1, "improved", 8), (2, "worsened", 132), (3, "improved", 133),
               (4, "worsened", 257), (5, "improved", 258), (6, "worsened", 382), (7, "improved", 383)]
    C.append(_check(f"episode outcomes {exp_out}", got == exp_out, str(got)))
    return C


def checks_E(scenario: str, s: dict, eps: list) -> list:
    if scenario == "s6_cbr_escalation":
        return checks_S6(s, eps)
    return checks_D(scenario, s, eps)


# ---------------------------------------------------------------------------
# Section F: regression S1-S6 and new scenarios S7-S12
# ---------------------------------------------------------------------------
NEW_F = ["s7_trend_indeterminate", "s8_sensor_loss", "s9_env_unknown", "s10_handoff",
         "s11_no_coordinator", "s12_hr_direction"]


def _steps(lst):
    return [a["step"] for a in lst]


def checks_F_new(scenario: str, s: dict, eps: list) -> list:
    C = []
    ctrl, nctrl = _alerts(s, CTRL), _alerts(s, NCTRL)
    tiers = [(t["step"], t["tier"]) for t in s["alert_tiers"]]
    closed = [(c["step"], c["agent"]) for c in s["alerts_closed"]]
    acts = _action_seq(eps)
    outs = [(o["id"], o["outcome"], o["step"]) for o in s["agent_outcomes"]]

    if scenario == "s7_trend_indeterminate":
        a = ctrl[0] if ctrl else {}
        C.append(_check("controlled alerts at step 5 (first 88), tier 1, trend=indeterminate, R = 0.531 (warning)",
                        len(ctrl) == 1 and not nctrl and a.get("step") == 5 and a.get("trend") == "indeterminate"
                        and _near(a.get("riskscore"), 0.531) and a.get("risk_level") == "warning"
                        and tiers == [(5, 1)],
                        _fmt_alerts(s["agent_alerts"]) + f" trend={a.get('trend')} tiers={tiers}"))
        C.append(_check("no 'Escalation failed'", s["escalation_failures"] == 0, str(s["escalation_failures"])))
        C.append(_check("coordinator: urgent → call_doctor (cold start); exactly 1 coordinator alert",
                        acts == [(5, "urgent", ["doctor"])] and len(s["coordinator_alerts"]) == 1
                        and bool(eps) and "cold start" in (eps[0]["cbr"] or ""), str(acts)))
        return C

    if scenario == "s8_sensor_loss":
        lost = sorted((x["marker"], x["agent"]) for x in s["sensors_lost"])
        rest = sorted((x["marker"], x["agent"], x["step"]) for x in s["sensors_restored"])
        C.append(_check("step 6: tier-1 alert R = 0.5935 → call_doctor (episode 0); 1 coordinator alert",
                        _steps(ctrl) == [6] and not nctrl and _near(ctrl[0]["riskscore"], 0.5935)
                        and acts == [(6, "urgent", ["doctor"])] and len(s["coordinator_alerts"]) == 1,
                        f"{_fmt_alerts(s['agent_alerts'])} {acts}"))
        C.append(_check("SENSOR LOST for glucose, hr, spo2 by controlled_env_agent only, during the gap (step 6)",
                        lost == [("glucose", CTRL), ("hr", CTRL), ("spo2", CTRL)]
                        and all(x["step"] == 6 for x in s["sensors_lost"]), str(lost)))
        fb = {x["marker"]: x["text"] for x in s["fallbacks"]}
        C.append(_check("fallback lines: spo2/hr no integration, glucose no backup device",
                        "no backup-sensor integration" in fb.get("spo2", "")
                        and "no backup-sensor integration" in fb.get("hr", "")
                        and "no backup device" in fb.get("glucose", ""), str(fb)))
        C.append(_check("'Monitoring state: DEGRADED' printed",
                        any(m["state"] == "DEGRADED" for m in s["monitoring_states"]),
                        str([m["state"] for m in s["monitoring_states"]])))
        cl = {x["marker"]: x["rest"] for x in s["coord_sensor_losses"]}
        C.append(_check("coordinator: spo2 loss during open alert (tier 1) → family check; glucose/hr recorded only",
                        "(tier 1)" in cl.get("spo2", "") and "no open alert" in cl.get("glucose", "")
                        and "no open alert" in cl.get("hr", "")
                        and [x["marker"] for x in s["api_sensor_checks"]] == ["spo2"], str(cl)))
        C.append(_check("no 112 / doctor call caused by the loss (API calls = [doctor at step 6])",
                        [(a["step"], _short_call(a["call"])) for a in s["api_calls"]] == [(6, "doctor")],
                        str([(a["step"], _short_call(a["call"])) for a in s["api_calls"]])))
        C.append(_check("step 7: SENSOR RESTORED x3, alert closed, episode 0 improved after 0 readings",
                        rest == [("glucose", CTRL, 7), ("hr", CTRL, 7), ("spo2", CTRL, 7)]
                        and closed == [(7, CTRL)] and outs == [(0, "improved", 7)]
                        and s["agent_outcomes"][0]["n"] == 0, f"restored={rest} closed={closed} outcomes={outs}"))
        return C

    if scenario == "s9_env_unknown":
        n0 = nctrl[0] if nctrl else {}
        C.append(_check("env sensors pm25 and humidity reported lost",
                        {"pm25", "humidity"} <= {x["type"] for x in s["env_sensors_lost"]},
                        str(sorted({x['type'] for x in s['env_sensors_lost']}))))
        C.append(_check("non-controlled: #1, #2, confirmed and ALERT at step 8, env=unknown, ambient=unknown, "
                        "R = 0.6875 (urgent)",
                        _has_confirm_sequence(s) and len(nctrl) == 1 and n0.get("step") == 8
                        and n0.get("env_status") == "unknown" and n0.get("ambient") == "unknown"
                        and _near(n0.get("riskscore"), 0.6875) and n0.get("risk_level") == "urgent" and not ctrl,
                        _fmt_alerts(s["agent_alerts"]) + f" env={n0.get('env_status')} ambient={n0.get('ambient')}"))
        e0 = eps[0] if eps else None
        st = s["stored_episodes"][0] if s["stored_episodes"] else {}
        C.append(_check("coordinator: urgent → call_doctor → COMBINED FACTORS, no escalation; episode "
                        "noncontrolled/unknown",
                        acts == [(8, "urgent", ["doctor"])] and bool(e0)
                        and any("COMBINED FACTORS" in c for c in e0["combined"])
                        and not any("ESCALATING" in c for c in e0["combined"])
                        and st.get("context") == "noncontrolled/unknown", f"{acts} stored={st.get('context')}"))
        C.append(_check("no 'Escalation failed'; exactly 1 coordinator alert",
                        s["escalation_failures"] == 0 and len(s["coordinator_alerts"]) == 1,
                        f"failed={s['escalation_failures']} coordinator={len(s['coordinator_alerts'])}"))
        return C

    if scenario == "s10_handoff":
        ho = [(h["agent"], h["to"], h["alerts"], h["followups"]) for h in s["handovers"]]
        C.append(_check("step 6: controlled tier-1 alert → call_doctor (episode 0)",
                        bool(ctrl) and ctrl[0]["step"] == 6 and bool(acts) and acts[0] == (6, "urgent", ["doctor"]),
                        f"{_fmt_alerts(ctrl[:1])} {acts[:1]}"))
        C.append(_check("hand-over 1 carries alert_open(spo2,1) and followup(spo2,0,0); hand-over 2 carries nothing",
                        ho == [(CTRL, NCTRL, "[alert_open(spo2,1)]", "[followup(spo2,0,0)]"),
                               (NCTRL, CTRL, "[]", "[]")], str(ho)))
        C.append(_check("manager confirms hand-overs 1 and 2; no hand-over error",
                        [h["seq"] for h in s["handovers_confirmed"]] == ["1", "2"] and not s["handover_errors"],
                        f"{[(h['seq'], h['to']) for h in s['handovers_confirmed']]} errors={len(s['handover_errors'])}"))
        C.append(_check("steps 7–9: no confirmation line and no alert from non_controlled_env_agent",
                        not s["confirmations"] and not nctrl,
                        f"{len(s['confirmations'])} confirmations, {len(nctrl)} alerts"))
        C.append(_check("episode 0 stable at step 9 (non-controlled, after 3 readings); closed at 10 by "
                        "non-controlled; episode 1 improved at 12",
                        outs == [(0, "stable", 9), (1, "improved", 12)]
                        and [o["agent"] for o in s["agent_outcomes"]] == [NCTRL, CTRL]
                        and s["agent_outcomes"][0]["n"] == 3
                        and closed == [(10, NCTRL), (12, CTRL)], f"outcomes={outs} closed={closed}"))
        C.append(_check("step 11: controlled alerts again (tier 1, R = 0.5935) → doctor cooldown → family; "
                        "CBR 'only 1 matching'; 2 coordinator alerts",
                        _steps(ctrl) == [6, 11] and _near(ctrl[1]["riskscore"], 0.5935)
                        and acts == [(6, "urgent", ["doctor"]), (11, "urgent", ["family"])]
                        and len(eps) == 2 and "only 1 matching" in (eps[1]["cbr"] or ""),
                        f"{_fmt_alerts(ctrl)} {acts} cbr={[e['cbr'] for e in eps]}"))
        return C

    if scenario == "s11_no_coordinator":
        # Since phase J the sequence of alert ids starts at the monitor's start
        # time (alert(Agent, Base + K)); before, Base = 0. "alert 1" / "alert 2"
        # are the first and second alert of the run.
        ids = [a["id"] for a in ctrl]
        nums = [int(m.group(1)) for m in (re.fullmatch(r"alert\(controlled_env_agent,(\d+)\)", i or "") for i in ids) if m]
        first = f"alert(controlled_env_agent,{nums[0]})" if nums else None
        C.append(_check("two ALERT lines: alert 1 (alert(controlled_env_agent, Base+1)) at step 6 and "
                        "alert 2 (Base+2) at step 20–23",
                        len(ctrl) == 2 and ctrl[0]["step"] == 6 and 20 <= ctrl[1]["step"] <= 23
                        and len(nums) == 2 and nums[1] == nums[0] + 1,
                        f"{[(a['step'], a['id']) for a in ctrl]}"))
        r = [(x["id"], x["next"]) for x in s["alert_retries"] if x["id"] == first]
        C.append(_check("alert 1 resent as attempt 2 and 3 of 3", first is not None and r == [(first, "2"), (first, "3")], str(r)))
        f = [(x["id"], x["attempts"], x["step"]) for x in s["alert_failures"]]
        C.append(_check("exactly one FAILED line, for alert 1 after 3 attempts, before the second alert",
                        len(f) == 1 and f[0][0] == first and f[0][1] == "3"
                        and len(ctrl) == 2 and f[0][2] <= ctrl[1]["step"], str(f)))
        return C

    if scenario == "s12_hr_direction":
        t = [(c["step"], c["text"]) for c in s["confirmations"]]
        hr = [a for a in nctrl if a["marker"] == "hr"]
        C.append(_check("steps 4 and 5: 'Critical HR - reading #1 of 2' each; step 6 confirmed after 2",
                        [(st, "#1 of 2" in x, "confirmed after 2" in x) for st, x in t]
                        == [(4, True, False), (5, True, False), (6, False, True)], str(t)))
        C.append(_check("ALERT hr value 30 at step 6, tier 2; coordinator critical → 112; 1 coordinator alert",
                        [(a["step"], a["value"]) for a in hr] == [(6, "30")] and tiers == [(6, 2)]
                        and acts == [(6, "critical", ["112"])] and len(s["coordinator_alerts"]) == 1,
                        f"{[(a['step'], a['value']) for a in hr]} tiers={tiers} {acts}"))
        C.append(_check("step 7: alert for hr closed", closed == [(7, NCTRL)], str(closed)))
        return C
    return C


def checks_before(scenario: str, s: dict, eps: list) -> list:
    """Section F, 'Before this review' statements, on the base code."""
    C = []
    ctrl, nctrl = _alerts(s, CTRL), _alerts(s, NCTRL)
    acts = _action_seq(eps)
    if scenario == "s7_trend_indeterminate":
        C.append(_check("step 5: 'Escalation failed for spo2'; the alert only comes with the next reading (step 6)",
                        any(e["kind"] == "escalation_failed" and e["step"] == 5 for e in s["timeline"])
                        and _steps(ctrl) == [6], f"failed={s['escalation_failures']} alerts={_steps(ctrl)}"))
    elif scenario == "s9_env_unknown":
        C.append(_check("step 8: 'Escalation failed for spo2'; nothing reaches the coordinator",
                        any(e["kind"] == "escalation_failed" and e["step"] == 8 for e in s["timeline"])
                        and not s["coordinator_alerts"],
                        f"failed={s['escalation_failures']} coordinator={len(s['coordinator_alerts'])}"))
    elif scenario == "s10_handoff":
        C.append(_check("non-controlled confirms and alerts again at step 9 (duplicate); controlled does NOT "
                        "alert at step 11 (stale alert_open)",
                        _steps(nctrl) == [9] and _steps(ctrl) == [6],
                        f"ctrl={_steps(ctrl)} nctrl={_steps(nctrl)} acts={acts}"))
    elif scenario == "s12_hr_direction":
        t = [(c["step"], c["text"]) for c in s["confirmations"]]
        C.append(_check("'Critical HR confirmed after 2 readings' already at step 5 (160 then 30 bpm)",
                        any(st == 5 and "confirmed after 2" in x for st, x in t), str(t)))
    elif scenario == "s8_sensor_loss":
        C.append(_info("sensor loss on the base code (no assertion written in section F)",
                       f"coordinator alerts={len(s['coordinator_alerts'])} api={[_short_call(a['call']) for a in s['api_calls']]}"))
    elif scenario == "s11_no_coordinator":
        C.append(_info("missing coordinator on the base code (no assertion written in section F)",
                       f"alerts={[(a['step']) for a in ctrl]} escalation_failed={s['escalation_failures']}"))
    return C


def checks_F(scenario: str, s: dict, eps: list) -> list:
    if scenario in NEW_F:
        return checks_F_new(scenario, s, eps)
    if scenario == "s6_cbr_escalation":
        return checks_S6(s, eps)
    return checks_D(scenario, s, eps)


# ---------------------------------------------------------------------------
# Section G: environment model, reception range, owner policies
# ---------------------------------------------------------------------------
NEW_G = ["s13_home_ambient", "s14_reception_range", "s15_intensive", "s16_combined_cooldown",
         "s17_combined_after_doctor", "s18_loss_pending"]
HOME_TYPES = {"pm25", "humidity", "co2", "temperature", "noise", "light", "motion"}
CITY_TYPES = {"pollution", "humidity_outdoor", "air_quality_index"}


def _envs(s, tag):
    return [(x["step"], x["status"]) for x in s["env_statuses"] if x["tag"] == tag]


def _calls(s):
    return [(a["step"], _short_call(a["call"])) for a in s["api_calls"]]


def checks_G_new(scenario: str, s: dict, eps: list) -> list:
    C = []
    ctrl, nctrl = _alerts(s, CTRL), _alerts(s, NCTRL)
    acts = _action_seq(eps)
    outs = [(o["id"], o["outcome"], o["step"]) for o in s["agent_outcomes"]]

    if scenario == "s13_home_ambient":
        C.append(_check("controlled ambient: good (1), bad (4), good (12); no other change",
                        _envs(s, "CTRL-ENV") == [(1, "good"), (4, "bad"), (12, "good")], str(_envs(s, "CTRL-ENV"))))
        got = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in ctrl]
        C.append(_check("alerts: 6 bad 0.6229 urgent; 10 bad 0.6229 urgent; 14 good 0.5935 warning; none outdoors",
                        got == [(6, "bad", 0.6229, "urgent"), (10, "bad", 0.6229, "urgent"),
                                (14, "good", 0.5935, "warning")] and not nctrl, str(got)))
        C.append(_check("coordinator: 6 urgent doctor; 10 and 14 urgent family (doctor cooldown); no combined",
                        acts == [(6, "urgent", ["doctor"]), (10, "urgent", ["family"]), (14, "urgent", ["family"])]
                        and not s["combined"], f"{acts} combined={len(s['combined'])}"))
        C.append(_check("outcomes: episodes 0, 1, 2 improved at 7, 11, 15",
                        outs == [(0, "improved", 7), (1, "improved", 11), (2, "improved", 15)], str(outs)))
        return C

    if scenario == "s14_reception_range":
        C.append(_check("controlled ambient: good (1), unknown (3, leaving), good (8, back)",
                        _envs(s, "CTRL-ENV") == [(1, "good"), (3, "unknown"), (8, "good")], str(_envs(s, "CTRL-ENV"))))
        good_n = [x for x in s["env_statuses"] if x["tag"] == "NON-CTRL-ENV" and x["status"] == "good"]
        C.append(_check("non-controlled ambient: good (4) with exactly pollution and humidity_outdoor, unknown (7)",
                        _envs(s, "NON-CTRL-ENV") == [(4, "good"), (7, "unknown")] and bool(good_n)
                        and "pollution" in good_n[0]["current"] and "humidity_outdoor" in good_n[0]["current"]
                        and not any(t in good_n[0]["current"] for t in ("pm25", "co2")),
                        f"{_envs(s, 'NON-CTRL-ENV')} current={[x['current'] for x in good_n]}"))
        steps_nc = sorted({x["step"] for x in s["nonctrl_sensor_lines"]})
        C.append(_check("'Non-controlled sensor:' lines only in steps 4–7",
                        bool(steps_nc) and all(4 <= st <= 7 for st in steps_nc), str(steps_nc)))
        bad_home = sorted({(x["type"], x["environment"]) for x in s["hha_env"]
                           if x["type"] in HOME_TYPES and x["environment"] != "controlled"})
        bad_city = sorted({(x["type"], x["environment"]) for x in s["hha_env"]
                           if x["type"] in CITY_TYPES and x["environment"] != "noncontrolled"})
        rec_env = sorted({x["environment"] for x in s["hha_records"] if x["type"] == "spo2"})
        C.append(_check("history: home types only with controlled, city types only with noncontrolled; "
                        "wearable recorded in both",
                        not bad_home and not bad_city and rec_env == ["controlled", "noncontrolled"]
                        and any(x["type"] in CITY_TYPES for x in s["hha_env"]),
                        f"home elsewhere={bad_home} city elsewhere={bad_city} wearable envs={rec_env}"))
        C.append(_check("no alert, no SENSOR LOST, no ambient sensor lost; hand-overs 1 and 2 confirmed",
                        not s["agent_alerts"] and not s["sensors_lost"] and not s["env_sensors_lost"]
                        and [h["seq"] for h in s["handovers_confirmed"]] == ["1", "2"] and not s["handover_errors"],
                        f"alerts={len(s['agent_alerts'])} lost={len(s['sensors_lost'])} "
                        f"ambient lost={[x['type'] for x in s['env_sensors_lost']]} "
                        f"confirmed={[h['seq'] for h in s['handovers_confirmed']]}"))
        return C

    if scenario == "s15_intensive":
        got = [(a["step"], a["marker"], a["risk_level"]) for a in nctrl]
        r = [round(float(a["riskscore"]), 4) for a in nctrl]
        C.append(_check("alerts glucose at 8 (warning, R 0.467), 10 (urgent, R 0.617 or 0.65), 14 (warning, R 0.467)",
                        got == [(8, "glucose", "warning"), (10, "glucose", "urgent"), (14, "glucose", "warning")]
                        and len(r) == 3 and _near(r[0], 0.467) and (_near(r[1], 0.617) or _near(r[1], 0.65))
                        and _near(r[2], 0.467) and not ctrl, f"{got} R={r}"))
        t = [(c["step"], c["text"]) for c in s["confirmations"]]
        seq = [(st, ("#1 of 3" in x) and 1 or ("#2 of 3" in x) and 2 or ("confirmed after 3" in x) and 3 or 0)
               for st, x in t]
        C.append(_check("confirmations 6 #1, 7 #2, 8 confirmed; 12 #1, 13 #2, 14 confirmed; step 10 by intensive",
                        seq == [(6, 1), (7, 2), (8, 3), (12, 1), (13, 2), (14, 3)]
                        and [(x["step"], x["marker"]) for x in s["intensive_escalations"]] == [(10, "High glucose")],
                        f"{seq} intensive={[(x['step'], x['marker']) for x in s['intensive_escalations']]}"))
        st = [(x["tag"], x["marker"], x["state"]) for x in s["intensive_states"]]
        C.append(_check("intensive requested to non_controlled_env_agent at 8 (ACTIVE), CANCELLED by the operator; "
                        "only one request",
                        [(x["step"], x["to"]) for x in s["coord_intensive_reqs"]] == [(8, NCTRL)]
                        and st == [("NON-CTRL-ENV", "glucose", "ACTIVE"), ("NON-CTRL-ENV", "glucose", "CANCELLED")]
                        and [x["marker"] for x in s["coord_cancels"]] == ["glucose"],
                        f"req={[(x['step'], x['to']) for x in s['coord_intensive_reqs']]} states={st}"))
        ho = [(h["agent"], h["intensive"]) for h in s["handovers"]]
        tk = [(t["agent"], t["intensive"]) for t in s["takeovers"]]
        C.append(_check("hand-overs to controlled and back carry [glucose]; both take-overs report it",
                        [x for x in ho if x[1] == "[glucose]"] == [(NCTRL, "[glucose]"), (CTRL, "[glucose]")]
                        and [x for x in tk if x[1] == "[glucose]"] == [(CTRL, "[glucose]"), (NCTRL, "[glucose]")],
                        f"handovers={ho} takeovers={tk}"))
        C.append(_check("coordinator: 8 warning family; 10 urgent doctor; 14 warning monitor (family cooldown)",
                        acts == [(8, "warning", ["family"]), (10, "urgent", ["doctor"]), (14, "warning", [])],
                        str(acts)))
        C.append(_check("outcomes: episodes 0, 1, 2 improved at 9, 11, 15",
                        outs == [(0, "improved", 9), (1, "improved", 11), (2, "improved", 15)], str(outs)))
        return C

    if scenario in ("s16_combined_cooldown", "s17_combined_after_doctor"):
        got = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4)) for a in nctrl]
        exp_al = ([(8, "bad", 0.605), (12, "bad", 0.605)] if scenario == "s16_combined_cooldown"
                  else [(8, "good", 0.563), (12, "bad", 0.605)])
        C.append(_check(f"alerts (step, env, R): {exp_al}; controlled never alerts",
                        got == exp_al and not ctrl, str(got)))
        upd = [(x["id"], x["severity"], x["action"]) for x in s["episode_updates"]]
        if scenario == "s16_combined_cooldown":
            C.append(_check("API calls in order: doctor (8), 112 (8), family (12); no second 112",
                            _calls(s) == [(8, "doctor"), (8, "112"), (12, "family")], str(_calls(s))))
            C.append(_check("step 12: COMBINED FACTORS and '112 was already called … not called again'",
                            [x["step"] for x in s["coord_112_cooldowns"]] == [12]
                            and len(eps) == 2 and any("COMBINED FACTORS" in c for c in eps[1]["combined"])
                            and not any("ESCALATING" in c for c in eps[1]["combined"]),
                            f"cooldown lines={[x['step'] for x in s['coord_112_cooldowns']]}"))
            C.append(_check("update_episode only for episode 0: critical / call_doctor_and_112",
                            upd == [("0", "critical", "call_doctor_and_112")], str(upd)))
        else:
            C.append(_check("API calls in order: doctor (8), family (12), 112 (12)",
                            _calls(s) == [(8, "doctor"), (12, "family"), (12, "112")], str(_calls(s))))
            C.append(_check("step 8 COMBINED without escalation; step 12 ESCALATING (60)",
                            len(eps) == 2 and any("COMBINED FACTORS" in c for c in eps[0]["combined"])
                            and not any("ESCALATING" in c for c in eps[0]["combined"])
                            and any("ESCALATING TO CRITICAL" in c and "60" in c for c in eps[1]["combined"]),
                            _fmt_eps(eps)))
            C.append(_check("update_episode only for episode 1: critical / notify_family_and_112",
                            upd == [("1", "critical", "notify_family_and_112")], str(upd)))
        return C

    if scenario == "s18_loss_pending":
        lost = sorted((x["marker"], x["agent"], x["step"]) for x in s["sensors_lost"])
        C.append(_check("SENSOR LOST glucose, hr, spo2 by non_controlled_env_agent only, at step 7",
                        lost == [("glucose", NCTRL, 7), ("hr", NCTRL, 7), ("spo2", NCTRL, 7)], str(lost)))
        cl = {x["marker"]: x["rest"] for x in s["coord_sensor_losses"]}
        C.append(_check("coordinator: spo2 'SENSOR LOSS with 2 reading(s) awaiting confirmation'; "
                        "glucose and hr 'no open alert'",
                        [(x["n"], x["marker"]) for x in s["coord_loss_pending"]] == [("2", "spo2")]
                        and "no open alert" in cl.get("glucose", "") and "no open alert" in cl.get("hr", ""),
                        f"pending={[(x['n'], x['marker']) for x in s['coord_loss_pending']]} other={cl}"))
        C.append(_check("PROLONGED SENSOR LOSS for glucose, hr, spo2 (agent and coordinator)",
                        sorted(x["marker"] for x in s["agent_prolonged"]) == ["glucose", "hr", "spo2"]
                        and sorted(x["marker"] for x in s["coord_prolonged"]) == ["glucose", "hr", "spo2"],
                        f"agent={sorted(x['marker'] for x in s['agent_prolonged'])} "
                        f"coord={sorted(x['marker'] for x in s['coord_prolonged'])}"))
        chk = [x["marker"] for x in s["api_sensor_checks"]]
        C.append(_check("4 sensor checks: spo2 first, then glucose, hr, spo2",
                        len(chk) == 4 and chk[0] == "spo2" and sorted(chk[1:]) == ["glucose", "hr", "spo2"], str(chk)))
        rest = sorted((x["marker"], x["step"]) for x in s["sensors_restored"])
        C.append(_check("step 8: SENSOR RESTORED x3; no alert; no doctor, family or 112 call",
                        rest == [("glucose", 8), ("hr", 8), ("spo2", 8)] and not s["agent_alerts"]
                        and not s["api_calls"], f"restored={rest} alerts={len(s['agent_alerts'])} "
                        f"calls={_calls(s)}"))
        return C
    return C


def checks_H(scenario: str, s: dict, eps: list) -> list:
    """Section H: unknown ambient scored with the penalty of bad."""
    C = checks_G(scenario, s, eps)
    nctrl = _alerts(s, NCTRL)
    got = [(a["step"], a["env_status"], round(float(a["riskscore"]), 5), a["risk_level"]) for a in nctrl]
    if scenario == "s5b_reopen_noncontrolled":
        C.append(_check("alerts env=unknown: 8 R 0.605 urgent, 12 R 0.605 urgent, 13 R 0.8425 critical",
                        got == [(8, "unknown", 0.605, "urgent"), (12, "unknown", 0.605, "urgent"),
                                (13, "unknown", 0.8425, "critical")], str(got)))
    elif scenario == "s12_hr_direction":
        C.append(_check("HR alert at step 6: env=unknown, R 0.74375 (urgent)",
                        got == [(6, "unknown", 0.74375, "urgent")], str(got)))
    elif scenario == "s15_intensive":
        C = [c for c in C if not c["expected"].startswith("alerts glucose at 8")]
        r = [round(float(a["riskscore"]), 4) for a in nctrl]
        lv = [(a["step"], a["risk_level"]) for a in nctrl]
        C.insert(0, _check("alerts glucose at 8 (warning, R 0.467), 10 (urgent, R 0.617 or 0.645), 14 (warning, R 0.467)",
                           lv == [(8, "warning"), (10, "urgent"), (14, "warning")] and len(r) == 3
                           and _near(r[0], 0.467) and (_near(r[1], 0.617) or _near(r[1], 0.645))
                           and _near(r[2], 0.467), f"{lv} R={r}"))
    return C


S13_G_ENV = "controlled ambient: good (1), bad (4), good (12); no other change"


def checks_L(scenario: str, s: dict, eps: list) -> list:
    """Section L: the checks of K (section H on top of G), with the S13 ambient
    prediction of §G replaced by the corrected one written in §L before the
    runs (CO2 returns to normal before the temperature drops at step 8)."""
    C = checks_H(scenario, s, eps)
    if scenario == "s13_home_ambient":
        C = [c for c in C if c["expected"] != S13_G_ENV]
        C.insert(0, _check("controlled ambient: good (1), bad (4), good (8), bad (8), good (12) "
                           "(§L, corrected)",
                           _envs(s, "CTRL-ENV") == [(1, "good"), (4, "bad"), (8, "good"), (8, "bad"),
                                                    (12, "good")], str(_envs(s, "CTRL-ENV"))))
    if s.get("commit_dirty") not in (None, "0"):
        C.append(_check("trace produced on a clean commit (dirty=0)", False,
                        f"commit={s.get('commit')} dirty={s.get('commit_dirty')}"))
    return C


# ---------------------------------------------------------------------------
# Section M: dialogue with the 112 (S19, S20) and S1-S18 regression
# ---------------------------------------------------------------------------
NEW_M = ["s19_dialogue_112", "s20_dialogue_limits"]
CALLS_112_M = {"s4b_combined_88": 1, "s4c_combined_aqi": 1, "s5a_reopen_controlled": 1,
               "s5b_reopen_noncontrolled": 1, "s6_cbr_escalation": 2, "s12_hr_direction": 1,
               "s16_combined_cooldown": 1, "s17_combined_after_doctor": 1}
SPK = "dta_for(patient_001)"


def _proxy_pairs(s):
    """[(CALLER line, request, kind, patient, 112 line, DISPATCHER line, request, dispatcher)]:
    each 112 call line with the nearest CALLER before it and DISPATCHER after it."""
    out = []
    for l112 in s["api_112_lines"]:
        c = max((x for x in s["callers"] if x["line"] < l112), key=lambda x: x["line"], default=None)
        d = min((x for x in s["dispatchers"] if x["line"] > l112), key=lambda x: x["line"], default=None)
        out.append((c and c["line"], c and c["request"], c and c["kind"], c and c["patient"], l112,
                    d and d["line"], d and d["request"], d and d["dispatcher"]))
    return out


def _proxy_check(s, n_calls, dispatchers):
    pairs = _proxy_pairs(s)
    ok = (len(s["api_112_lines"]) == n_calls and len(s["callers"]) == n_calls
          and len(s["dispatchers"]) == n_calls
          and all(p[0] is not None and p[5] is not None and p[1] == p[6] and p[2] == "dta"
                  and p[3] == "patient_001" for p in pairs)
          and [p[7] for p in pairs] == dispatchers
          # the CALLER of a call comes after the previous call's DISPATCHER
          and all(pairs[i][0] > pairs[i - 1][5] for i in range(1, len(pairs))))
    return _check(f"{n_calls} x (CALLER kind=dta on_behalf_of=patient_001 → 112 call → DISPATCHER, same "
                  f"request) with dispatchers {dispatchers}; no other CALLER/DISPATCHER line",
                  ok, f"112 calls={len(s['api_112_lines'])} callers={len(s['callers'])} "
                  f"dispatchers={len(s['dispatchers'])} pairs={[(p[0], p[4], p[5], p[7]) for p in pairs]}")


def _answers(s):
    return [(a["query"], a["qtype"], a["status"], a["value"], a["source"], a["speaker"]) for a in s["answers"]]


def _answer_checks(s, expected, requests):
    got = _answers(s)
    dl = [(d["query"], d["qtype"], d["status"], d["value"], d["source"]) for d in s["dialogue_lines"]]
    reqs = [a["request"] for a in s["answers"]]
    return [
        _check("answers, in order: " + "; ".join(f"{q} {t} {st} {v} source={src} speaker={sp}"
                                                  for q, t, st, v, src, sp in expected),
               got == expected, "; ".join(" ".join(x) for x in got) or "none"),
        _check("answer requests: " + ", ".join(map(str, requests)),
               bool(requests) and None not in requests and reqs == requests, ", ".join(reqs) or "none"),
        _check("one coordinator DIALOGUE line per answer, same query, type, status, value, source",
               dl == [x[:5] for x in expected], str(dl)),
        _check("no QUERY DROPPED line", not s["queries_dropped"], str(s["queries_dropped"])),
    ]


def _run_ok(s):
    return _check("exit 0, no exceptions, no inapplicable plans, clean commit (dirty=0)",
                  s["exit"] == "0" and not s["npe_count"] and not s["no_plan_warnings"]
                  and s.get("commit_dirty") == "0",
                  f"exit={s['exit']} npe={s['npe_count']} no_plan={s['no_plan_warnings']} "
                  f"commit={s.get('commit')} dirty={s.get('commit_dirty')}")


def checks_M_new(scenario: str, s: dict, eps: list) -> list:
    al = [(a["step"], a["agent"], float(a["value"]), a["env_status"], round(float(a["riskscore"]), 5),
           a["risk_level"], a.get("trend")) for a in s["agent_alerts"]]
    tiers = [(t["step"], t["tier"]) for t in s["alert_tiers"]]
    closed = [c["step"] for c in s["alerts_closed"]]
    st = [(e["id"], e["severity"], e["action"]) for e in s["stored_episodes"]]
    oc = [(o["step"], o["id"], o["outcome"]) for o in s["outcomes"]]
    cbr = [(c["step"], c["text"][:60]) for c in s["cbr"]]
    acts = _action_seq(eps)
    calls = [(c["step"], _short_call(c["call"])) for c in s["api_calls"]]
    req = s["dispatchers"][0]["request"] if s["dispatchers"] else None
    C = []
    if scenario == "s19_dialogue_112":
        C.append(_check("alerts: 6 SpO2 88 tier 1 R 0.5935 (warning), 9 SpO2 83 tier 2 R 0.706 (urgent); "
                        "controlled, ambient good, trend available",
                        al == [(6, CTRL, 88.0, "good", 0.5935, "warning", "available"),
                               (9, CTRL, 83.0, "good", 0.706, "urgent", "available")]
                        and tiers == [(6, 1), (9, 2)], f"{al} tiers={tiers}"))
        C.append(_check("coordinator: 6 urgent → doctor (CBR cold start); 9 critical → 112 "
                        "(CBR only 0 matching cases)",
                        acts == [(6, "urgent", ["doctor"]), (9, "critical", ["112"])]
                        and len(cbr) == 2 and "cold start" in cbr[0][1]
                        and cbr[1][1].startswith("CBR: only 0 matching cases for spo2"), f"{acts} cbr={cbr}"))
        C.append(_check("episodes: 0 urgent/call_doctor, 1 critical/call_112",
                        st == [(0, "urgent", "call_doctor"), (1, "critical", "call_112")], str(st)))
        C.append(_check("alert closed at 7 and 11; outcomes: episode 0 improved (7), episode 1 improved (11)",
                        closed == [7, 11] and oc == [(7, 0, "improved"), (11, 1, "improved")],
                        f"closed={closed} outcomes={oc}"))
        C.append(_check("no new alert at step 10 (two coordinator alerts)",
                        len(s["coordinator_alerts"]) == 2 and not any(a[0] == 10 for a in al),
                        f"{len(s['coordinator_alerts'])} coordinator alerts"))
        C.append(_proxy_check(s, 1, ["dispatcher_1"]))
        C += _answer_checks(s, [
            ("q1", "current_value", "answered", "83.00", "latest_reading", SPK),
            ("q2", "location", "answered", "controlled", "latest_reading", SPK),
            ("q3", "previous_episodes", "answered", "total=2;improved=1;worsened=0;stable=0;unresolved=1",
             "history", SPK),
            ("q4", "consciousness", "unknown", "no_data", "none", SPK)], [req] * 4)
        C.append(_check("external calls: doctor (step 6) and 112 (step 9) only; no sensor check",
                        calls == [(6, "doctor"), (9, "112")] and not s["api_sensor_checks"],
                        f"{calls} sensor_checks={len(s['api_sensor_checks'])}"))
    else:
        C.append(_check("alert: 6 SpO2 83 tier 2 R 0.706 (urgent), controlled, ambient good, trend available",
                        al == [(6, CTRL, 83.0, "good", 0.706, "urgent", "available")] and tiers == [(6, 2)],
                        f"{al} tiers={tiers}"))
        C.append(_check("coordinator: 6 critical → 112 (CBR cold start); episode 0 critical/call_112",
                        acts == [(6, "critical", ["112"])] and len(cbr) == 1 and "cold start" in cbr[0][1]
                        and st == [(0, "critical", "call_112")], f"{acts} cbr={cbr} stored={st}"))
        C.append(_check("alert closed at 7; episode 0 improved (7)",
                        closed == [7] and oc == [(7, 0, "improved")], f"closed={closed} outcomes={oc}"))
        C.append(_proxy_check(s, 1, ["dispatcher_1"]))
        C += _answer_checks(s, [
            ("q1", "home_address", "refused", "not_authorised", "none", SPK),
            ("q2", "current_value", "refused", "unknown_request", "none", "dta"),
            ("q3", "current_value", "refused", "unverified_sender", "none", "dta"),
            ("q4", "current_value", "answered", "83.00", "latest_reading", SPK)],
            [req, "alert(nobody,0)", req, req])
        C.append(_check("external calls: 112 (step 6) only; one coordinator alert; no sensor check",
                        calls == [(6, "112")] and len(s["coordinator_alerts"]) == 1
                        and not s["api_sensor_checks"],
                        f"{calls} coordinator alerts={len(s['coordinator_alerts'])} "
                        f"sensor_checks={len(s['api_sensor_checks'])}"))
    C.append(_run_ok(s))
    return C


def checks_M(scenario: str, s: dict, eps: list) -> list:
    """Section M. S1-S18: the checks of §L unchanged, plus one check of the
    CALLER/DISPATCHER lines around each 112 call (counted apart). S19, S20:
    checks_M_new."""
    if scenario in NEW_M:
        return checks_M_new(scenario, s, eps)
    C = checks_L(scenario, s, eps)
    n = CALLS_112_M.get(scenario, 0)
    pc = _proxy_check(s, n, [f"dispatcher_{i}" for i in range(1, n + 1)])
    pc["expected"] = "[§M proxy] " + pc["expected"]
    C.append(pc)
    return C


def decision_signature(r: dict):
    """Decisions of a run, without ids or times: agent alerts, coordinator
    severity/calls, stored episodes, outcomes and CBR messages."""
    al = [(a["step"], a["agent"], a["marker"], a["value"], a["env_status"], a["riskscore"],
           a["risk_level"], a.get("trend")) for a in r["agent_alerts"]]
    st = [(e["step"], e["marker"], e["value"], e["context"], e["severity"], e["action"])
          for e in r["stored_episodes"]]
    oc = [(o["step"], o["agent"], o["id"], o["outcome"]) for o in r["agent_outcomes"]]
    cb = [(c["step"], c["text"]) for c in r["cbr"]]
    calls = sorted((c["step"], c["call"], c["marker"]) for c in r["api_calls"])
    if r.get("phase") == "M":
        ans = [(a["step"], a["query"], a["qtype"], a["status"], a["value"], a["source"], a["speaker"])
               for a in r.get("answers", [])]
        prox = [(c["kind"], c["patient"]) for c in r.get("callers", [])] + \
               [d["dispatcher"] for d in r.get("dispatchers", [])]
        return (al, st, oc, cb, calls, ans, prox)
    return (al, st, oc, cb, calls)


def checks_G(scenario: str, s: dict, eps: list) -> list:
    if scenario in NEW_G:
        return checks_G_new(scenario, s, eps)
    if scenario in ("s4b_combined_88", "s4c_combined_aqi"):
        C = [c for c in checks_F(scenario, s, eps) if "R = 0.563" not in c["expected"]]
        nctrl = _alerts(s, NCTRL)
        n0 = nctrl[0] if nctrl else {}
        C.insert(1, _check("non_controlled_env_agent alerts at step 8 after 3 confirmations, env=bad, "
                           "R = 0.605 (urgent)",
                           _has_confirm_sequence(s) and len(nctrl) == 1 and n0.get("step") == 8
                           and n0.get("env_status") == "bad" and _near(n0.get("riskscore"), 0.605)
                           and n0.get("risk_level") == "urgent", _fmt_alerts(nctrl)
                           + f" env={n0.get('env_status')}"))
        return C
    if scenario == "s9_env_unknown":
        C = []
        nctrl, ctrl = _alerts(s, NCTRL), _alerts(s, CTRL)
        n0 = nctrl[0] if nctrl else {}
        acts = _action_seq(eps)
        st = s["stored_episodes"][0] if s["stored_episodes"] else {}
        C.append(_check("no ambient sensor reported lost (home sensors out of range outdoors)",
                        not s["env_sensors_lost"], str([x["type"] for x in s["env_sensors_lost"]])))
        C.append(_check("non-controlled: #1, #2, confirmed and ALERT at step 8, env=good, R = 0.563 (warning)",
                        _has_confirm_sequence(s) and len(nctrl) == 1 and n0.get("step") == 8
                        and n0.get("env_status") == "good" and _near(n0.get("riskscore"), 0.563)
                        and n0.get("risk_level") == "warning" and not ctrl,
                        _fmt_alerts(s["agent_alerts"]) + f" env={n0.get('env_status')}"))
        C.append(_check("coordinator: urgent → call_doctor → COMBINED FACTORS, no escalation; episode "
                        "noncontrolled/good",
                        acts == [(8, "urgent", ["doctor"])] and bool(eps)
                        and any("COMBINED FACTORS" in c for c in eps[0]["combined"])
                        and not any("ESCALATING" in c for c in eps[0]["combined"])
                        and st.get("context") == "noncontrolled/good", f"{acts} stored={st.get('context')}"))
        return C
    return checks_F(scenario, s, eps)


SCENARIOS = ["s1_normal", "s2_controlled", "s3_noncontrolled", "s4a_combined_91", "s4b_combined_88",
             "s4c_combined_aqi", "s5a_reopen_controlled", "s5b_reopen_noncontrolled", "s6_cbr_escalation"] + NEW_F + NEW_G + NEW_M

PHASES = {
    "A": ("baseline", "Code before any fix (ad8f794)"),
    "B": ("official", "Fixes A–N (589677f)"),
    "pre-fix": ("diagnostic", "s4c before the AQI fix (589677f)"),
    "C": ("official", "Fixes 4d8ea42, c2aeb16, 7ad30ee, 2a004da (2a004da)"),
    "D": ("official", "Fixes 512cdea, c30898e, e591d71 (e591d71)"),
    "E": ("official", "CBR by severity 2ea69a8 (2ea69a8); S1–S5b regression + S6"),
    "before": ("diagnostic", "Base code 4793943 with the new driver: S7–S12 before the review"),
    "F": ("official", "Review of alert blocking and failure handling: S1–S6 regression + S7–S12"),
    "G": ("official", "Environment model, reception range and owner policies: S1–S12 regression + S13–S18"),
    "H": ("official", "Unknown ambient scored as bad (option B): S5b, S10, S12, S15"),
    "I": ("official", "Hand-over with perceived activation and merged state: S2, S3, S10, S14, S15"),
    "J": ("official", "Alert ids unique across restarts: S2, S5a, S10, S11"),
    "K": ("official", "Final regression of the complete chain: S1–S18"),
    "L": ("official", "Publication regression on a clean commit: S1–S18, three runs each"),
    "M": ("official", "Dialogue with the 112 on behalf of the patient: S1–S18 regression + S19, S20, three runs each"),
}


def split_name(stem: str):
    for sc in sorted(SCENARIOS, key=len, reverse=True):
        if stem.startswith(sc + "_"):
            return sc, stem[len(sc) + 1:]
    return stem, ""


def phase_of(label: str):
    if re.fullmatch(r"baseline_run\d+", label):
        return "A"
    if re.fullmatch(r"run\d+", label):
        return "B"
    if re.fullmatch(r"prefix_run\d+", label):
        return "pre-fix"
    if re.fullmatch(r"before_run\d+", label):
        return "before"
    m = re.fullmatch(r"([cdefghijklm])_run\d+", label)
    if m:
        return m.group(1).upper()
    return None


def run_checks(phase, scenario, s, eps):
    if phase == "A":
        return checks_A(s)
    if phase == "B":
        return checks_B(scenario, s, eps)
    if phase == "pre-fix":
        return checks_prefix(scenario, s, eps)
    if phase == "C":
        return checks_C(scenario, s, eps)
    if phase == "D":
        return checks_D(scenario, s, eps)
    if phase == "E":
        return checks_E(scenario, s, eps)
    if phase == "F":
        return checks_F(scenario, s, eps)
    if phase == "G":
        return checks_G(scenario, s, eps)
    if phase in ("H", "I", "J", "K"):
        return checks_H(scenario, s, eps)
    if phase == "L":
        return checks_L(scenario, s, eps)
    if phase == "M":
        return checks_M(scenario, s, eps)
    if phase == "before":
        return checks_before(scenario, s, eps)
    return []


FINDINGS = [
    "## Code changes made during the end-to-end work (one commit each)", "",
    "### Fixes needed for the agents to run at all (phase B)", "",
    "| Id | Commit | Defect | Effect before the fix |", "|---|---|---|---|",
    "| A | 29d2e84 | Artifacts emitted type/source/biomarker as Java `String` → Jason string "
    "terms (`\"spo2\"`) that never unify with the agents' atoms | Readings, env data and acks "
    "ignored |",
    "| B | 29d2e84 | Agents sent `handle_emergency/8`; coordinator defines /9 and /6 | No triage |",
    "| H | a89eb4b | `common_monitoring.asl:36` used Prolog `=<` (Jason: `<=`) | Shared file "
    "rejected; monitoring agents started degraded |",
    "| I | fefcbbd | `+environment(E) <- -+environment(E)` re-triggered itself | Unbounded "
    "intentions (~100 000 in 10 s); readings starved |",
    "| J | 7a3c45d | `focus:` in the JCM raised a Jason NPE per agent and never focused | No "
    "percepts or signals from any artifact |",
    "| K | 1454401 | `-+last_value(...)` removed another biomarker's last value | Alerts on "
    "stale value 0 (\"Critical SpO2\" with SpO2 = 97) |",
    "| L | 4aa8a6b | `limitN/3` had no base case | 6th and later readings dropped |",
    "| M | 34ad94e | `.time(Now)` (Jason `.time` needs 3–4 args) | Every escalation and "
    "post-call step failed; cooldowns never applied |",
    "| N | 589677f | 11 rule/belief queries written without `?` (treated as actions) | "
    "Every escalation failed; CBR never ran |", "",
    "None of these fixes changes thresholds, weights or confirmation rules. The published "
    "evaluation (`./gradlew runExperiment`) was re-run after them and again after all the "
    "changes below (2ea69a8): both times the 5000 logged "
    "decisions are identical to the committed `experiment_log.csv` (timestamps excluded), "
    "DTA 237/165/391 and NEWS2 375/529/253.", "",
    "### Behavioural fixes found by phase B (phases C and D)", "",
    "| Commit | Defect | Effect before the fix | Shown by |", "|---|---|---|---|",
    "| 4d8ea42 | Coordinator `-+last_nonctrl_env(...)` dropped the first belief of any type | "
    "An AQI reading replaced the pollution value; the SpO2 + pollution escalation never fired | "
    "`s4c_combined_aqi_prefix_run1` vs `s4c_combined_aqi_c_run*` |",
    "| c2aeb16 | CBR compared the stored action (string) with an atom | CBR never found matching "
    "cases (superseded by 2ea69a8) | B traces: \"only 0 matching cases\" |",
    "| 7ad30ee | Both monitoring agents processed every reading | In non-controlled, the controlled "
    "agent escalated before the confirmations (S3); duplicate alerts (S2, S4b) | B vs C, S2–S4b |",
    "| 2a004da | `alert_open/1` closed only by the 112 ack | After a doctor/family notification "
    "the biomarker never alerted again, even if it became critical | S5a, S5b |",
    "| 512cdea | Ack signalled inside the call, before `store_episode` | Ack dropped or recorded on "
    "the previous episode | C traces of S5a/S5b (\"cold start\" at the 2nd alert) |",
    "| c30898e | `patient_001` / `patient_002` for the same patient | Episode history split one "
    "patient in two | B–C traces |", "",
    "### New functionality (agreed design, phases D and E)", "",
    "| Commit | Change |", "|---|---|",
    "| e591d71 | Post-alert follow-up: the coordinator tells the alerting agent the episode id; the "
    "agent reports `improved` (value back in the normal range), `worsened` (higher-tier alert) or "
    "`stable` (neither within 3 readings); the coordinator stores it with `update_outcome`. |",
    "| 2ea69a8 | CBR counts past cases with the same triage severity (instead of the default action "
    "for that severity), because call cooldowns change the action actually performed. "
    "`query_similar_cases` returns the severity as a 5th tuple element. |", "",
    "Thresholds, weights, confirmation counts, cooldowns and CBR parameters (min 3 cases, "
    "threshold 0.60, K = 5) were not changed.", "",
    "## Known limitations still present", "",
    "- Combined factors (SpO2 + pollution) are evaluated only in the urgent branch that calls the "
    "doctor. SpO2 in [90, 92) with PM > 50 never escalates because no agent alerts (S4a); an urgent "
    "alert while the doctor is in cooldown does not check combined factors either.",
    "- The monitoring agents perceive the 112 ack twice (directly from the artifact and forwarded "
    "by the coordinator). Since 2a004da the ack is only logged, so it has no effect.",
    "- When the environment changes, the agent that becomes inactive keeps its open alerts, "
    "counters and follow-ups; switching environment during an alert was not tested.",
    "- A follow-up still open when the run ends leaves the episode at `no_data` (last episode of "
    "S5a, S5b).",
    "- If `execute_triage` failed, the coordinator could report a stale episode id to the "
    "alerting agent (not observed).",
    "- The CBR similarity does not filter by patient (one patient in all scenarios).",
    "",
    "## Discrepancies with EXPECTED.md", "",
    "- §A: the prediction 'every reading ends in Failed to process reading' was wrong: no such "
    "line appears. The real cause was defect H (and I, J): the monitoring agents never processed "
    "any reading. The predicted outcome (no alert, coordinator receives nothing) holds.",
    "- §C: at the second alert of S5a/S5b the CBR said 'cold start' instead of 'only 1 matching "
    "cases'. §C had flagged this as not asserted because of the ack race; the trace confirmed the "
    "race, which 512cdea fixed (§D: 'only 1 matching cases' observed).",
    "- EXPECTED.md was never changed after seeing a result.", "",
    "## Limitations of the demonstration", "",
    "- Deterministic, single-patient scenarios with one fixed sequence each; they show that "
    "the decision chain works, not its clinical performance.",
    "- `scenario_driver` replaces `sensor_simulator`; the full `digital_twin_agent.jcm` was "
    "not run.",
    "- Timing between agents is asynchronous; the decisions were identical in every repeated run, "
    "but the order of concurrent log lines can differ and is not guaranteed.",
    "- Trace timestamps are wall-clock log times on the development machine, not response times. "
    "S6 depends on the real cooldowns (2 min doctor, 5 min 112) elapsing in wall-clock time.", "",
]


def _overview_row(r):
    al = "<br>".join(f"{a['step']} {a['agent'].replace('_env_agent', '')} {float(a['riskscore']):.4f} "
                     f"{a['risk_level']}" for a in r["agent_alerts"]) or "—"
    if len(r["agent_alerts"]) > 4:
        al = f"{len(r['agent_alerts'])} alerts at steps " + ", ".join(str(a["step"]) for a in r["agent_alerts"])
    act = "<br>".join(f"{e['step']} {e['final']}: " + ", ".join(_short_call(c) for c in e["api_calls"])
                      for e in r["episodes"]) or "—"
    if len(r["episodes"]) > 4:
        act = "; ".join(f"{e['step']} {e['final']}:" + "+".join(_short_call(c) for c in e["api_calls"])
                        for e in r["episodes"])
    npass = sum(c["result"] == "PASS" for c in r["checks"])
    nassert = sum(c["result"] in ("PASS", "FALLO") for c in r["checks"])
    return (f"| {r['scenario']} | {r['label']} | {r['commit']} | {r['exit']} | {al} | {act} | "
            f"{npass}/{nassert} PASS |")


def write_md(runs: dict) -> None:
    L = ["# End-to-end scenario results (real JaCaMo agents)", "",
         "Generated by `scenarios/extract.py` from the unedited traces in "
         "`scenario_results/raw/`. Expected results: `scenarios/EXPECTED.md`, sections A–M, each "
         "written before the runs of its phase; only the wording of A–E was revised afterwards (2026-11-05).", "",
         "Wall-clock times in the traces are not response times and are not reported here. "
         "`step` = driver step (one deterministic set of readings per second) active when the "
         "event was logged.", ""]

    # Totals
    L += ["## Totals per phase", "",
          "| Phase (EXPECTED.md) | Code | Runs | Checks PASS / asserted | Runs with exit ≠ 0 or NPE |",
          "|---|---|---|---|---|"]
    for ph, (_kind, desc) in PHASES.items():
        rs = [r for r in runs.values() if r["phase"] == ph]
        if not rs:
            continue
        npass = sum(c["result"] == "PASS" for r in rs for c in r["checks"])
        nass = sum(c["result"] in ("PASS", "FALLO") for r in rs for c in r["checks"])
        bad = sum(1 for r in rs if r["exit"] != "0" or r["npe_count"])
        L.append(f"| {ph} | {desc} | {len(rs)} | {npass} / {nass} | {bad} |")
    L.append("")
    L += FINDINGS

    for ph in ("M", "L"):
        rl = [r for r in runs.values() if r["phase"] == ph]
        if not rl:
            continue
        L += [f"## Phase {ph}: repeatability of the decisions", "",
              "Decisions compared across the runs of each scenario: agent alerts (step, agent, "
              "biomarker, value, ambient, risk score, level, trend), stored episodes (severity, "
              "action), API calls, follow-up outcomes and CBR messages"
              + ("; in phase M also the dialogue answers and the CALLER/DISPATCHER lines" if ph == "M" else "")
              + ". Ids and times excluded.", "",
              "| Scenario | Runs | Decisions identical |", "|---|---|---|"]
        for sc in SCENARIOS:
            srs = [r for r in rl if r["scenario"] == sc]
            if not srs:
                continue
            sigs = {json.dumps(decision_signature(r)) for r in srs}
            L.append(f"| {sc} | {len(srs)} | {'yes' if len(sigs) == 1 else 'NO'} |")
        L.append("")

    for ph in ("M", "L", "K", "J", "I", "H", "G", "E", "D", "C", "pre-fix", "B"):
        rs = [r for r in runs.values() if r["phase"] == ph]
        if not rs:
            continue
        L += [f"## Phase {ph}: {PHASES[ph][1]}", "",
              "| Scenario | Run | Commit | Exit | Agent alerts (step, agent, R, level) | "
              "Coordinator (step, final severity: calls) | Checks |", "|---|---|---|---|---|---|---|"]
        for sc in SCENARIOS:
            for r in sorted((r for r in rs if r["scenario"] == sc), key=lambda r: r["label"]):
                L.append(_overview_row(r))
        L.append("")
        for sc in SCENARIOS:
            srs = sorted((r for r in rs if r["scenario"] == sc), key=lambda r: r["label"])
            if not srs:
                continue
            L += [f"### Phase {ph} — {sc}", ""]
            for r in srs:
                L += [f"#### {r['label']} (`raw/{r['file']}`)", "",
                      "| Expected (EXPECTED.md) | Observed in trace | Result |", "|---|---|---|"]
                for c in r["checks"]:
                    L.append(f"| {c['expected']} | {c['observed']} | **{c['result']}** |")
                L.append("")
            r = srs[0]
            L += [f"<details><summary>Timeline of {r['label']} (trace line, step, source, event)</summary>",
                  "", "```"]
            for t in r["timeline"]:
                L.append(f"{t['line']:>5}  step {t['step']:>3}  {t['source'][:28]:<28} {t['text'][:150]}")
            L += ["```", "</details>", ""]

    rs = [r for r in runs.values() if r["phase"] == "A"]
    L += ["## Phase A: code before any fix (ad8f794)", "",
          "| Scenario | Run | Degraded agents | Parse errors | Reading failures | Alerts | "
          "Coordinator | Checks vs EXPECTED.md §A |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rs, key=lambda r: (SCENARIOS.index(r["scenario"]), r["label"])):
        res = ", ".join(f"{c['result']}" for c in r["checks"])
        L.append(f"| {r['scenario']} | {r['label']} | {', '.join(r['degraded_agents']) or '—'} | "
                 f"{', '.join(r['parse_errors']) or '—'} | {r['reading_failures']} | "
                 f"{len(r['agent_alerts'])} | {len(r['coordinator_alerts'])} | {res} |")
    L.append("")
    other = [r["file"] for r in runs.values() if r["phase"] is None]
    if other:
        L += ["Traces not assigned to any phase (no checks): " +
              ", ".join(f"`{f}`" for f in other), ""]
    OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    runs = {}
    for p in sorted(RAW.glob("*.log")):
        scenario, label = split_name(p.stem)
        parsed = parse_log(p)
        s = summarize(parsed)
        phase = phase_of(label)
        eps = coordinator_episodes(parsed)
        chk = run_checks(phase, scenario, s, eps)
        runs[p.stem] = dict(scenario=scenario, label=label, phase=phase,
                            phase_description=PHASES.get(phase, ("", "not assigned to a phase"))[1],
                            episodes=eps, checks=chk, **s)
    OUT_JSON.write_text(json.dumps(runs, indent=2, ensure_ascii=False), encoding="utf-8")
    write_md(runs)
    tot = Counter(c["result"] for r in runs.values() for c in r["checks"])
    print(f"{len(runs)} traces -> {OUT_JSON}, {OUT_MD}  checks: {dict(tot)}")
    for r in runs.values():
        for c in r["checks"]:
            if c["result"] == "FALLO":
                print(f"FALLO {r['file']}: {c['expected'][:80]} | observed: {c['observed'][:120]}")


if __name__ == "__main__":
    main()
