#!/usr/bin/env python3
"""Sequence diagram of scenario S10 (hand-over and back) built from a real trace.

Reads scenario_results/raw/s10_handoff_m_run1.log (never modified) and writes
  docs/s10_sequence.tex          standalone TikZ figure
  docs/s10_sequence_sources.md   the log line(s) behind every item

Every label that quotes the log is taken from the regex match on the log line
it cites, so a label cannot drift from the trace: if a pattern does not match,
the script stops with an error. Message and operation names that the trace does
not print (e.g. handle_emergency, hand_over, take_over) come from the code; the
sources file gives the code location and the log line that shows the message
was handled.

Usage: python3 tools/s10_sequence.py [trace]
Standard library only, Python 3.10+.
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TRACE = ROOT / "scenario_results" / "raw" / "s10_handoff_m_run1.log"
OUT_TEX = ROOT / "docs" / "s10_sequence.tex"
OUT_MD = ROOT / "docs" / "s10_sequence_sources.md"

# Lifelines, left to right: (key, heading lines, artifact or agent name(s)).
LIFELINES = [
    ("drv", ["scenario_driver"], "agent scenario_driver"),
    ("mgr", ["environment_manager", "(ENV-MGR)"], "agent environment_manager"),
    ("sen", ["sensor artifacts", "env, home, non_ctrl_env"], "artifacts env (wearable), home, non_ctrl_env"),
    ("ctl", ["controlled_env_agent", "(CTRL-ENV)"], "agent controlled_env_agent"),
    ("nct", ["non_controlled_env_agent", "(NON-CTRL-ENV)"], "agent non_controlled_env_agent"),
    ("emg", ["emergency", "(EMERG, coordinator)"], "agent emergency"),
    ("api", ["EmergencyAPIArtifact", "emer_api"], "artifact emer_api"),
    ("hha", ["HumanHistoryArtifact", "store"], "artifact store"),
]
X_GAP = 4.2  # cm between lifelines

# Strip "HH:MM:SS.mmm [logger] LEVEL " from a log line.
PREFIX = re.compile(r"^\d\d:\d\d:\d\d\.\d+ \[[^\]]*\] \S+ ")


@dataclass
class Item:
    kind: str            # msg | op | sig | inf | note | sect
    src: str = ""
    dst: str = ""
    pat: str = ""        # regex searched in the trace from the current anchor
    label: str = ""      # format string; {0}, {1}… are the regex groups
    code: str = ""       # where the name of a message not printed comes from
    anchor: bool = False # this item's line becomes the new search start
    step: str = ""       # step shown in the margin
    title: str = ""      # for sect
    line: int = 0
    text: str = ""
    lines: list[str] = field(default_factory=list)


def M(src, dst, pat, label, code="", step=""):
    """Agent message (solid); the cited line is where it is printed."""
    return Item("msg", src, dst, pat, label, code, step=step)


def OP(src, dst, pat, label, code="", step="", anchor=False):
    """Operation on an artifact (solid, blue)."""
    return Item("op", src, dst, pat, label, code, anchor=anchor, step=step)


def SIG(src, dst, pat, label, code="", step=""):
    """Percept: artifact signal or observable property (dashed)."""
    return Item("sig", src, dst, pat, label, code, step=step)


def INF(src, dst, pat, label, code="", step=""):
    """Message not printed when sent; the cited line shows its effect (dotted)."""
    return Item("inf", src, dst, pat, label, code, step=step)


def N(who, pat, label="{0}", step=""):
    """Note on a lifeline: a line the participant prints."""
    return Item("note", who, who, pat, label, step=step)


def S(title):
    return Item("sect", title=title)


ID = r"alert\(\w+,\d+\)"

ITEMS: list[Item] = [
    S("Step 6 (controlled): first SpO2 88 reading, alert, triage, doctor call"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 6 spo2=88)", "push_reading(spo2, 88)  [{0}]",
       "scenarios/scenario_driver.asl:191 (push_reading on artifact env)", step="6", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308 (linked operation)", step="6"),
    SIG("sen", "ctl", r"\[CTRL-ENV\] Alert state for spo2: open at tier 1",
        "reading(spo2, 88, ..., wearable)", "src/env/digital_twin/EnvSensorArtifact.java:249 (signal reading)", step="6"),
    N("ctl", r"\[CTRL-ENV\] (Alert state for spo2: open at tier 1)", step="6"),
    N("ctl", r"\[CTRL-ENV\] (ALERT spo2 value=88) .*\| (RiskScore=[\d.]+ \(\w+\))", "{0} ... {1}", step="6"),
    M("ctl", "emg", r"\[EMERG\] \S+ +(ALERT received): .*id=(" + ID + ")",
      "achieve handle_emergency({1}, spo2, 88, ...) | EMERG: {0}",
      "src/agt/inc/common_monitoring.asl:865 (handle_emergency/10)", step="6"),
    M("emg", "ctl", r"\[CTRL-ENV\] Alert (" + ID + r") (accepted) by the coordinator",
      "tell alert_status({0}, {1})", "src/agt/emergency_coordinator.asl:90", step="6"),
    N("emg", r"\[EMERG\] \S+ +(URGENT: spo2=88 crosses urgent threshold 90)", step="6"),
    N("emg", r"\[EMERG\] (Final severity: URGENT \(threshold=urgent, risk=warning, score=[\d.]+\))", step="6"),
    N("emg", r"\[EMERG\] (CBR: no resolved episodes yet — cold start, severity unchanged\.)", step="6"),
    N("emg", r"\[EMERG\] \S+ +(URGENT PROTOCOL: Contacting medical professional)", step="6"),
    OP("emg", "hha", r"\[HHA\] (store_episode) \| (id=0) \| .*\| (action=call_doctor)", "{0} {1} {2}",
       "src/agt/emergency_coordinator.asl:299", step="6"),
    OP("emg", "api", r"\[EmergencyAPI\] \S+ +(URGENT - MEDICAL CONTACT)", "call_doctor(patient_001, spo2, 88, ...) | API: {0}",
       "src/agt/emergency_coordinator.asl:346", step="6"),
    N("api", r"\[EmergencyAPI\] \S+ +(Medical professional notified for spo2)", step="6"),
    SIG("api", "emg", r"\[EMERG\] (Doctor acknowledgment received for spo2)", "doctor_ack(spo2, ReqId) | EMERG: {0}",
        "src/env/digital_twin/EmergencyAPIArtifact.java:138 (signal doctor_ack)", step="6"),
    M("emg", "ctl", r"\[CTRL-ENV\] Alert " + ID + r" completed by the coordinator: (action=call_doctor) (episode=0)",
      "tell alert_status(..., completed(call_doctor, 0)) | CTRL-ENV: {0} {1}", "src/agt/emergency_coordinator.asl:118", step="6"),
    N("ctl", r"\[controlled_env_agent\] (Follow-up started for episode 0 \(spo2\))", step="6"),
    OP("emg", "hha", r"\[HHA\] (update_outcome) \| (id=0) \| (outcome=no_data)", "{0} {1} {2}",
       "src/agt/emergency_coordinator.asl:529", step="6"),
    N("emg", r"\[EMERG\] (Episode 0 ack recorded for spo2)", step="6"),

    S("Manual transition 1: controlled -> noncontrolled; hand-over of the open alert and the follow-up"),
    M("drv", "mgr", r"\[DRIVER\] (GOTO noncontrolled before step 7)", "achieve force_transition(noncontrolled) | DRIVER: {0}",
      "scenarios/scenario_driver.asl:100", step="T1"),
    N("mgr", r"\[ENV-MGR\] (Manual transition requested to: noncontrolled)", step="T1"),
    N("mgr", r"\[ENV-MGR\] (SpO2 trend at transition \(last 5 readings\): \[[\d,]+\])", step="T1"),
    N("mgr", r"\[ENV-MGR\] (Environment: noncontrolled)", step="T1"),
    OP("mgr", "sen", r"\[EnvSensor\] (Patient environment: noncontrolled \(transition 1\))",
       "set_patient_environment(noncontrolled, 1); set_environment | {0}",
       "src/agt/context_manager.asl:76 (set_artifacts_environment)", step="T1"),
    SIG("sen", "nct", r"\[NON-CTRL-ENV\] (ACTIVE: patient perceived in noncontrolled \(transition 1\))",
        "patient_environment(noncontrolled, 1) | {0}", "src/env/digital_twin/EnvSensorArtifact.java:144 (observable property)", step="T1"),
    SIG("sen", "ctl", r"\[CTRL-ENV\] (INACTIVE: patient perceived in noncontrolled \(transition 1\))",
        "patient_environment(noncontrolled, 1) | {0}", "src/env/digital_twin/EnvSensorArtifact.java:144 (observable property)", step="T1"),
    M("mgr", "ctl", r"\[CTRL-ENV\] (Hand-over to non_controlled_env_agent):",
      "achieve hand_over(noncontrolled, handover(environment_manager, 1))",
      "src/agt/context_manager.asl:77", step="T1"),
    M("ctl", "nct", r"\[CTRL-ENV\] Hand-over to non_controlled_env_agent: (open alerts=\[[^\]]*\]) (follow-ups=\[[^\]]*\]) (intensive monitoring=\[[^\]]*\])",
      "achieve take_over(noncontrolled, state(...), handover(_, 1)) | {0} | {1} | {2}",
      "src/agt/inc/common_monitoring.asl:1122", step="T1"),
    N("nct", r"\[NON-CTRL-ENV\] (Took over monitoring: open alerts=\[[^\]]*\] follow-ups=\[[^\]]*\]) intensive monitoring=\[\] (history transferred for \d+ biomarkers)",
      "{0} | {1}", step="T1"),
    INF("nct", "mgr", r"\[ENV-MGR\] (Hand-over 1 to non_controlled_env_agent confirmed)",
        "tell takeover_done(noncontrolled, 1)", "src/agt/inc/common_monitoring.asl:1174", step="T1"),

    S("Steps 7-10 (noncontrolled): follow-up of episode 0 completed outdoors"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 7 spo2=88)", "push_reading(spo2, 88)  [{0}]",
       "scenarios/scenario_driver.asl:191", step="7", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308", step="7"),
    SIG("sen", "nct", r"\[HHA\] \| update_record \| type=spo2", "reading(spo2, 88, ..., wearable)",
        "src/env/digital_twin/EnvSensorArtifact.java:249 (no agent line at this step)", step="7"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 8 spo2=88)", "push_reading(spo2, 88)  [{0}]",
       "scenarios/scenario_driver.asl:191", step="8", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308", step="8"),
    SIG("sen", "nct", r"\[HHA\] \| update_record \| type=spo2", "reading(spo2, 88, ..., wearable)",
        "src/env/digital_twin/EnvSensorArtifact.java:249 (no agent line at this step)", step="8"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 9 spo2=88)", "push_reading(spo2, 88)  [{0}]",
       "scenarios/scenario_driver.asl:191", step="9", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308", step="9"),
    SIG("sen", "nct", r"\[non_controlled_env_agent\] Episode 0 outcome", "reading(spo2, 88, ..., wearable)",
        "src/env/digital_twin/EnvSensorArtifact.java:249", step="9"),
    N("nct", r"\[non_controlled_env_agent\] (Episode 0 outcome: stable \(spo2, after 3 follow-up readings\))", step="9"),
    M("nct", "emg", r"\[EMERG\] (Episode 0 outcome recorded: stable \(from non_controlled_env_agent\))",
      "tell episode_outcome(0, stable) | EMERG: {0}", "src/agt/inc/common_monitoring.asl:1046", step="9"),
    OP("emg", "hha", r"\[HHA\] (update_outcome) \| (id=0) \| (outcome=stable)", "{0} {1} {2}",
       "src/agt/emergency_coordinator.asl:544", step="9"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 10 spo2=97)", "push_reading(spo2, 97)  [{0}]",
       "scenarios/scenario_driver.asl:191", step="10", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308", step="10"),
    SIG("sen", "nct", r"\[non_controlled_env_agent\] Alert for spo2 closed", "reading(spo2, 97, ..., wearable)",
        "src/env/digital_twin/EnvSensorArtifact.java:249", step="10"),
    N("nct", r"\[non_controlled_env_agent\] (Alert for spo2 closed: value 97 back in normal range\.)", step="10"),
    N("mgr", r"\[ENV-MGR\] (Hand-over 1 to non_controlled_env_agent confirmed \(noncontrolled\)\.)", step="10"),

    S("Manual transition 2 (return): noncontrolled -> controlled; hand-over with nothing open"),
    M("drv", "mgr", r"\[DRIVER\] (GOTO controlled before step 11)", "achieve force_transition(controlled) | DRIVER: {0}",
      "scenarios/scenario_driver.asl:100", step="T2"),
    N("mgr", r"\[ENV-MGR\] (Manual transition requested to: controlled)", step="T2"),
    N("mgr", r"\[ENV-MGR\] (SpO2 trend at transition \(last 5 readings\): \[[\d,]+\])", step="T2"),
    N("mgr", r"\[ENV-MGR\] (Environment: controlled)", step="T2"),
    OP("mgr", "sen", r"\[EnvSensor\] (Patient environment: controlled \(transition 2\))",
       "set_patient_environment(controlled, 2); set_environment | {0}",
       "src/agt/context_manager.asl:76 (set_artifacts_environment)", step="T2"),
    SIG("sen", "ctl", r"\[CTRL-ENV\] (ACTIVE: patient perceived in controlled \(transition 2\))",
        "patient_environment(controlled, 2) | {0}", "src/env/digital_twin/EnvSensorArtifact.java:144 (observable property)", step="T2"),
    SIG("sen", "nct", r"\[NON-CTRL-ENV\] (INACTIVE: patient perceived in controlled \(transition 2\))",
        "patient_environment(controlled, 2) | {0}", "src/env/digital_twin/EnvSensorArtifact.java:144 (observable property)", step="T2"),
    M("mgr", "nct", r"\[NON-CTRL-ENV\] (Hand-over to controlled_env_agent):",
      "achieve hand_over(controlled, handover(environment_manager, 2))",
      "src/agt/context_manager.asl:77", step="T2"),
    M("nct", "ctl", r"\[NON-CTRL-ENV\] Hand-over to controlled_env_agent: (open alerts=\[[^\]]*\]) (follow-ups=\[[^\]]*\]) (intensive monitoring=\[[^\]]*\])",
      "achieve take_over(controlled, state(...), handover(_, 2)) | {0} | {1} | {2}",
      "src/agt/inc/common_monitoring.asl:1122", step="T2"),
    N("ctl", r"\[CTRL-ENV\] (Took over monitoring: open alerts=\[[^\]]*\] follow-ups=\[[^\]]*\]) intensive monitoring=\[\] (history transferred for \d+ biomarkers)",
      "{0} | {1}", step="T2"),
    INF("ctl", "mgr", r"\[ENV-MGR\] (Hand-over 2 to controlled_env_agent confirmed)",
        "tell takeover_done(controlled, 2)", "src/agt/inc/common_monitoring.asl:1174", step="T2"),

    S("Step 11 (controlled again): new SpO2 88 reading, new alert, family notified"),
    OP("drv", "sen", r"\[DRIVER\] (STEP 11 spo2=88)", "push_reading(spo2, 88)  [{0}]",
       "scenarios/scenario_driver.asl:191", step="11", anchor=True),
    OP("sen", "hha", r"\[HHA\] \| (update_record) \| type=(spo2) +\| value= +([\d,]+) \| mean= +[\d,]+ \| n= +(\d+) \| environment=(\w+)",
       "{0} {1}={2} n={3} {4}", "src/env/digital_twin/EnvSensorArtifact.java:308", step="11"),
    SIG("sen", "ctl", r"\[CTRL-ENV\] Alert state for spo2: open at tier 1",
        "reading(spo2, 88, ..., wearable)", "src/env/digital_twin/EnvSensorArtifact.java:249", step="11"),
    N("ctl", r"\[CTRL-ENV\] (Alert state for spo2: open at tier 1)", step="11"),
    N("ctl", r"\[CTRL-ENV\] (ALERT spo2 value=88) .*\| (RiskScore=[\d.]+ \(\w+\))", "{0} ... {1}", step="11"),
    M("ctl", "emg", r"\[EMERG\] \S+ +(ALERT received): .*id=(" + ID + ")",
      "achieve handle_emergency({1}, spo2, 88, ...) | EMERG: {0}",
      "src/agt/inc/common_monitoring.asl:865", step="11"),
    M("emg", "ctl", r"\[CTRL-ENV\] Alert (" + ID + r") (accepted) by the coordinator",
      "tell alert_status({0}, {1})", "src/agt/emergency_coordinator.asl:90", step="11"),
    N("emg", r"\[EMERG\] \S+ +(URGENT: spo2=88 crosses urgent threshold 90)", step="11"),
    N("emg", r"\[EMERG\] (Final severity: URGENT \(threshold=urgent, risk=warning, score=[\d.]+\))", step="11"),
    N("emg", r"\[EMERG\] (CBR: only 1 matching cases for spo2 \(need 3\) — keeping urgent)", step="11"),
    N("emg", r"\[EMERG\] \S+ +(URGENT: Doctor already contacted for spo2)", step="11"),
    N("emg", r"\[EMERG\] +(Notifying family for awareness)", step="11"),
    OP("emg", "hha", r"\[HHA\] (store_episode) \| (id=1) \| .*\| (action=notify_family)", "{0} {1} {2}",
       "src/agt/emergency_coordinator.asl:299", step="11"),
    OP("emg", "api", r"\[EmergencyAPI\] \S+ +(WARNING - FAMILY NOTIFICATION)", "notify_family(patient_001, spo2, 88, ...) | API: {0}",
       "src/agt/emergency_coordinator.asl:364", step="11"),
    N("api", r"\[EmergencyAPI\] \S+ +(Family/caregiver notified for spo2)", step="11"),
    SIG("api", "emg", r"\[EMERG\] (Family acknowledgment received for spo2)", "family_ack(spo2, ReqId) | EMERG: {0}",
        "src/env/digital_twin/EmergencyAPIArtifact.java:172 (signal family_ack)", step="11"),
    OP("emg", "hha", r"\[HHA\] (update_outcome) \| (id=1) \| (outcome=no_data)", "{0} {1} {2}",
       "src/agt/emergency_coordinator.asl:529", step="11"),
    M("emg", "ctl", r"\[CTRL-ENV\] Alert " + ID + r" completed by the coordinator: (action=notify_family) (episode=1)",
      "tell alert_status(..., completed(notify_family, 1)) | CTRL-ENV: {0} {1}", "src/agt/emergency_coordinator.asl:118", step="11"),
    N("emg", r"\[EMERG\] (Episode 1 ack recorded for spo2)", step="11"),
    N("ctl", r"\[controlled_env_agent\] (Follow-up started for episode 1 \(spo2\))", step="11"),
]


def load(trace: Path) -> list[str]:
    return [PREFIX.sub("", raw.rstrip("\n")) for raw in trace.read_text(encoding="utf-8").splitlines()]


def resolve(lines: list[str]) -> None:
    cursor = 0
    for it in ITEMS:
        if it.kind == "sect":
            continue
        rx = re.compile(it.pat)
        for i in range(cursor, len(lines)):
            m = rx.search(lines[i])
            if m:
                break
        else:
            sys.exit(f"pattern not found after line {cursor + 1}: {it.pat}")
        it.line = i + 1
        it.text = lines[i].strip()
        label = it.label.format(*m.groups())
        it.lines = [re.sub(r"\s+", " ", p).strip() for p in label.split(" | ")]
        if it.anchor:
            cursor = i


TEX_ESC = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "_": r"\_", "#": r"\#",
    "%": r"\%", "&": r"\&", "$": r"\$", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    "—": r"\textemdash{}", "[": "{[}", "]": "{]}",
}


def tex(s: str) -> str:
    return "".join(TEX_ESC.get(c, c) for c in s)


def x_of(key: str) -> float:
    return [k for k, _, _ in LIFELINES].index(key) * X_GAP


STYLE = {"msg": "msg", "op": "op", "sig": "sig", "inf": "inf"}


def build_tex() -> str:
    out = [
        r"% S10 sequence diagram, generated by tools/s10_sequence.py from",
        r"% scenario_results/raw/s10_handoff_m_run1.log. Do not edit by hand:",
        r"% change the generator and run it again. Sources: docs/s10_sequence_sources.md",
        r"\documentclass[tikz,border=8pt]{standalone}",
        r"\usepackage[T1]{fontenc}",
        r"\usepackage[utf8]{inputenc}",
        r"\usepackage{lmodern}",
        r"\usetikzlibrary{arrows.meta}",
        r"\tikzset{",
        r"  lbl/.style={font=\scriptsize\ttfamily, align=center, fill=white, inner sep=1pt},",
        r"  msg/.style={-{Stealth[length=2.2mm]}, thick},",
        r"  op/.style={-{Stealth[length=2.2mm]}, thick, blue!70!black},",
        r"  sig/.style={-{Stealth[length=2.2mm,open]}, thick, dashed, teal!60!black},",
        r"  inf/.style={-{Stealth[length=2.2mm,open]}, thick, dotted, gray},",
        r"  note/.style={font=\scriptsize\ttfamily, draw=black!40, fill=yellow!12, inner sep=1.5pt, align=left},",
        r"  head/.style={draw, thick, fill=black!5, font=\small\ttfamily, align=center, minimum width=3.4cm, minimum height=0.9cm},",
        r"  num/.style={font=\scriptsize\sffamily, anchor=east},",
        r"}",
        r"\begin{document}",
        r"\begin{tikzpicture}",
    ]
    y = 0.0
    rows: list[str] = []
    row_ys: list[float] = []
    n = 0
    last_step = None
    for it in ITEMS:
        if it.kind == "sect":
            y -= 0.55
            rows.append(rf"\draw[black!30, dashed] (-2.6,{y:.2f}) -- ({x_of('hha') + 2.0:.2f},{y:.2f});")
            rows.append(rf"\node[anchor=south west, font=\small\sffamily\bfseries, fill=white, inner sep=1pt] at (-2.6,{y + 0.02:.2f}) {{{tex(it.title)}}};")
            y -= 0.45
            continue
        n += 1
        h = 0.32 * len(it.lines) + (0.30 if it.kind != "note" else 0.12)
        y -= h
        if it.kind == "note":
            body = r"\\".join(tex(p) for p in it.lines)
            rows.append(rf"\node[note, anchor=west] at ({x_of(it.src) + 0.12:.2f},{y + 0.16 * len(it.lines):.2f}) {{{body}}};")
            yref = y + 0.16 * len(it.lines)
        else:
            x1, x2 = x_of(it.src), x_of(it.dst)
            body = r"\\".join(tex(p) for p in it.lines)
            rows.append(rf"\draw[{STYLE[it.kind]}] ({x1:.2f},{y:.2f}) -- ({x2:.2f},{y:.2f})"
                        rf" node[lbl, midway, above=1pt] {{{body}}};")
            yref = y
        step = it.step if it.step != last_step else ""
        last_step = it.step
        margin = rf"\textbf{{{n}}}\,\textcolor{{gray}}{{L{it.line}}}"
        if step:
            margin = rf"\textbf{{step {tex(step)}}}\quad " + margin
        rows.append(rf"\node[num] at (-0.25,{yref:.2f}) {{{margin}}};")
        row_ys.append(y)
        y -= 0.12
    bottom = y - 0.5
    # Lifelines and headings.
    for key, head, _ in LIFELINES:
        x = x_of(key)
        h = r"\\".join(tex(p) for p in head)
        out.append(rf"\node[head] ({key}) at ({x:.2f},0.75) {{{h}}};")
        out.append(rf"\draw[black!35, thick] ({x:.2f},0.3) -- ({x:.2f},{bottom:.2f});")
        out.append(rf"\node[head] at ({x:.2f},{bottom - 0.45:.2f}) {{{h}}};")
    out.extend(rows)
    # Legend.
    ly = bottom - 1.5
    lx = 0.0
    legend = [
        ("msg", "agent message (.send); label = message from the code, line = where it is printed"),
        ("op", "operation on an artifact (incl. linked operation sensor -> store)"),
        ("sig", "percept: artifact signal or observable property"),
        ("inf", "message not printed when sent; line = where its effect is printed"),
    ]
    for i, (st, txt) in enumerate(legend):
        yy = ly - 0.42 * i
        out.append(rf"\draw[{st}] ({lx:.2f},{yy:.2f}) -- ({lx + 1.6:.2f},{yy:.2f});")
        out.append(rf"\node[anchor=west, font=\scriptsize\sffamily] at ({lx + 1.8:.2f},{yy:.2f}) {{{tex(txt)}}};")
    yy = ly - 0.42 * len(legend)
    out.append(rf"\node[note, anchor=west] at ({lx:.2f},{yy:.2f}) {{note}};")
    out.append(rf"\node[anchor=west, font=\scriptsize\sffamily] at ({lx + 1.8:.2f},{yy:.2f}) "
               r"{line printed by that participant (verbatim excerpt)};")
    out.append(rf"\node[anchor=west, font=\scriptsize\sffamily, align=left] at ({lx + 12.0:.2f},{ly - 0.6:.2f}) "
               r"{Margin: item number and line of scenario\_results/raw/s10\_handoff\_m\_run1.log\\"
               r"(trace of commit 4e03fe5). Steps are the driver's STEP numbers; T1, T2 = manual transitions.\\"
               r"HHA update\_env and the glucose/hr update\_record lines are omitted.};")
    out += [r"\end{tikzpicture}", r"\end{document}", ""]
    return "\n".join(out)


KIND_NAME = {"msg": "message", "op": "artifact operation", "sig": "percept", "inf": "message (not printed)", "note": "note"}


def build_md(trace: Path, lines: list[str]) -> str:
    names = {k: d for k, _, d in LIFELINES}
    rel = trace.relative_to(ROOT) if trace.is_relative_to(ROOT) else trace
    out = [
        "# S10 sequence diagram — sources",
        "",
        f"Generated by `tools/s10_sequence.py` from `{rel}` (header: `{lines[0].lstrip('# ').strip()}`).",
        "Figure: `docs/s10_sequence.tex`. Item numbers are those in the left margin of the figure;",
        "`L` is the line number in the trace (1-based, header included). The log text is the",
        "line as printed, without the timestamp and logger prefix.",
        "",
        "Kinds: **message** = `.send` between agents; the label is the message from the code and the",
        "line is where the sender or the receiver prints it. **artifact operation** = an agent (or the",
        "sensor artifact, by linked operation) calls an operation of an artifact. **percept** = artifact",
        "signal or observable property perceived by an agent; it is not printed, the line is the first",
        "one in which the receiving agent acts on it (for steps 7 and 8 the non-controlled agent prints",
        "nothing, so the line is the store update of the same reading). **message (not printed)** =",
        "`takeover_done`, which nobody prints when it is sent; the line is the manager's confirmation,",
        "printed after its hand-over timeout. **note** = a line printed by that participant.",
        "",
        "Not drawn: `update_env` (ambient) and the glucose/hr `update_record` lines of every step,",
        "the start-up lines, the EmergencyAPI message bodies (lines 121-126 and 205-210), the",
        "set_environment lines of the home and smart-city artifacts (140-141, 177-178) and step 12",
        "(lines 217-228: alert closed, episode 1 improved).",
        "",
        "| # | Step | Kind | From → To | Label in the figure | Log line | Log text | Name from code |",
        "|---|---|---|---|---|---|---|---|",
    ]
    n = 0
    for it in ITEMS:
        if it.kind == "sect":
            out.append(f"| | | | | **{it.title}** | | | |")
            continue
        n += 1
        who = names[it.src] if it.kind == "note" else f"{names[it.src]} → {names[it.dst]}"
        label = " / ".join(it.lines).replace("|", "\\|")
        text = it.text.replace("|", "\\|")
        out.append(f"| {n} | {it.step} | {KIND_NAME[it.kind]} | {who} | `{label}` | {it.line} | `{text}` | {it.code} |")
    out.append("")
    return "\n".join(out)


def main() -> None:
    trace = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_TRACE
    lines = load(trace)
    resolve(lines)
    OUT_TEX.parent.mkdir(parents=True, exist_ok=True)
    OUT_TEX.write_text(build_tex(), encoding="utf-8")
    OUT_MD.write_text(build_md(trace, lines), encoding="utf-8")
    items = sum(1 for it in ITEMS if it.kind != "sect")
    print(f"{OUT_TEX.relative_to(ROOT)}, {OUT_MD.relative_to(ROOT)}: {items} items")


if __name__ == "__main__":
    main()
