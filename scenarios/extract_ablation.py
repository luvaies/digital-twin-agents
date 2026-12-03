#!/usr/bin/env python3
"""
Check the JaCaMo ablation traces against scenarios/EXPECTED.md, sections N
(A1-A3) and O (A4, added 2026-12-03).

Reads scenario_results/raw/<run>_abl_run<k>.log for the seven ablation runs
(scenarios/ablation/*.jcm). Like scenarios/extract.py it only READS the traces
with regular expressions; it reuses extract.py's parser, summary, coordinator
episodes and the section M checks of the base scenario, without changing them.

For each trace it reports three groups of checks:
  base      the section M checks of the base scenario (S6, S4b, S17, S10, S15),
            each with the result section N (or O) expects (PASS or FAIL); the check
            MATCHES when the observed result is the expected one, so an
            expected failure that fails counts as matching;
  ablation  the behaviour section N (or O) predicts under the ablation;
  proof     the wrapper was installed before its first use, the ablated plan
            executed (one line per use, see sections N and O) and the
            production line it replaces never appears.
Plus, per run, the repeatability of the decisions across the three traces.

Output: scenario_results/ablation_summary.json and ablation_summary.md
Usage:  python3 scenarios/extract_ablation.py
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract as X  # noqa: E402

RAW = X.RAW
OUT_JSON = X.ROOT / "scenario_results" / "ablation_summary.json"
OUT_MD = X.ROOT / "scenario_results" / "ablation_summary.md"
CTRL, NCTRL = X.CTRL, X.NCTRL

RUNS = {
    "a1_s6_no_cbr": ("A1", "s6_cbr_escalation"),
    "a2_s4b_no_ambient": ("A2", "s4b_combined_88"),
    "a2_s17_no_ambient": ("A2", "s17_combined_after_doctor"),
    "a3_s10_no_transfer": ("A3", "s10_handoff"),
    "a3_s15_no_transfer": ("A3", "s15_intensive"),
    # Section O (2026-12-03)
    "a4_s10_shared_repo": ("A4", "s10_handoff"),
    "a4_s15_shared_repo": ("A4", "s15_intensive"),
}

# Section N: base (section M) checks expected to FAIL under the ablation,
# identified by the start of their "expected" text. Every other base check is
# expected to PASS.
EXPECTED_FAIL = {
    "a1_s6_no_cbr": ["triage per alert", "CBR: cold", "episode 6 stored"],
    "a2_s4b_no_ambient": ["non_controlled_env_agent alerts at step 8",
                          "urgent → call_doctor → COMBINED FACTORS",
                          "[§M proxy]"],
    "a2_s17_no_ambient": ["alerts (step, env, R)", "API calls in order", "step 8 COMBINED",
                          "update_episode only", "[§M proxy]"],
    "a3_s10_no_transfer": ["hand-over 1 carries", "steps 7–9", "episode 0 stable", "step 11:"],
    "a3_s15_no_transfer": ["alerts glucose at 8", "confirmations 6 #1", "intensive requested",
                           "hand-overs to controlled", "coordinator: 8 warning", "outcomes: episodes"],
    # Section O
    "a4_s10_shared_repo": ["hand-over 1 carries", "steps 7–9", "episode 0 stable", "step 11:"],
    "a4_s15_shared_repo": ["hand-overs to controlled"],
}

ABL = [
    ("install", re.compile(r"\[(EMERG|CTRL-ENV|NON-CTRL-ENV)\] \[ABLATION (A\d)\] wrapper installed")),
    ("a1_skip", re.compile(r"\[EMERG\] \[ABLATION A1\] CBR adjustment skipped for alert (\S+) \((\w+)\): "
                           r"severity kept (\w+)")),
    ("a2_status", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] \[ABLATION A2\] ambient status (\w+) not used")),
    ("a2_ignored", re.compile(r"\[EMERG\] \[ABLATION A2\] (\w+) reading ignored")),
    ("a3_handover", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] \[ABLATION A3\] Hand-over (\d+) to (\S+): "
                               r"EMPTY state sent; local state discarded: open alerts=(\S*) "
                               r"follow-ups=(\S*) intensive monitoring=(\S*) history of (\d+) biomarkers")),
    ("a4_handover", re.compile(r"\[(CTRL-ENV|NON-CTRL-ENV)\] \[ABLATION A4\] Hand-over (\d+) to (\S+): "
                               r"history only sent \((\d+) biomarkers\); decision state kept here: "
                               r"open alerts=(\S*) follow-ups=(\S*) intensive monitoring=(\S*)")),
]


def ablation_lines(path: Path) -> dict:
    """Ablation lines with trace line number and driver step (same step rule
    as extract.py: the last DRIVER STEP before the line)."""
    out = {k: [] for k, _ in ABL}
    step = 0
    for no, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        m = X.LINE.match(raw)
        if not m:
            continue
        msg = m.group(4)
        ms = re.search(r"\[DRIVER\] STEP (\d+) spo2=", msg)
        if ms:
            step = int(ms.group(1))
            continue
        for kind, rx in ABL:
            mm = rx.search(msg)
            if mm:
                out[kind].append(dict(line=no, step=step, groups=list(mm.groups())))
                break
    return out


def _chk(expected, ok, observed):
    return X._check(expected, ok, observed)


def _events(parsed, kind):
    return [e for e in parsed["events"] if e["kind"] == kind]


def _install_before_use(A, uses):
    """Every tag that uses the ablated plan installed it on an earlier line."""
    inst = {g["groups"][0]: g["line"] for g in A["install"]}
    bad = [(tag, line) for tag, line in uses if tag not in inst or inst[tag] > line]
    return not bad, f"installs={inst} first uses={sorted(set(uses))[:6]} bad={bad}"


def _conf_seq(s):
    out = []
    for c in s["confirmations"]:
        t = c["text"]
        k = 1 if "#1 of 3" in t else 2 if "#2 of 3" in t else 3 if "confirmed after 3" in t else 0
        out.append((c["step"], k))
    return out


def _outs(s):
    return [(o["id"], o["outcome"], o["step"]) for o in s["agent_outcomes"]]


def _stored(s):
    return [(x["id"], x["severity"], x["action"], x["context"]) for x in s["stored_episodes"]]


def _cbr(eps):
    return [(e["step"], (e["cbr"] or "")[:60]) for e in eps]


def _cbr_ok(eps, expected):
    got = _cbr(eps)
    return len(got) == len(expected) and all(st == es and x in c for (st, c), (es, x) in zip(got, expected))


# ---------------------------------------------------------------------------
# Section N, ablation-specific predictions and proof lines
# ---------------------------------------------------------------------------
def checks_a1_s6(s, eps, A, parsed):
    P, B = [], []
    inst = [tuple(g["groups"]) for g in A["install"]]
    skips = [(g["step"], g["groups"][2]) for g in A["a1_skip"]]
    exp_skips = [(6, "urgent"), (7, "critical"), (131, "urgent"), (132, "critical"),
                 (256, "urgent"), (257, "critical"), (381, "urgent"), (382, "critical")]
    P.append(_chk("wrapper installed once: [EMERG] [ABLATION A1]", inst == [("EMERG", "A1")], str(inst)))
    ok, obs = _install_before_use(A, [("EMERG", g["line"]) for g in A["a1_skip"]])
    P.append(_chk("installed before the first use", ok, obs))
    P.append(_chk("'CBR adjustment skipped' x 8: " + str(exp_skips), skips == exp_skips, str(skips)))
    P.append(_chk("no production '[EMERG] CBR' line", not s["cbr"], f"{len(s['cbr'])} CBR lines"))

    acts = [(e["step"], (e["stored"] or {}).get("severity"), [X._short_call(c) for c in e["api_calls"]])
            for e in eps]
    exp = [(6, "urgent", ["doctor"]), (7, "critical", ["112"]), (131, "urgent", ["doctor"]),
           (132, "critical", ["family"]), (256, "urgent", ["doctor"]), (257, "critical", ["family"]),
           (381, "urgent", ["doctor"]), (382, "critical", ["112"])]
    B.append(_chk("triage per alert (stored severity, calls): " + str(exp), acts == exp, str(acts)))
    st = _stored(s)
    B.append(_chk("episode 6 urgent/call_doctor, episode 7 critical/call_112",
                  len(st) == 8 and st[6][1:3] == ("urgent", "call_doctor") and st[7][1:3] == ("critical", "call_112"),
                  str(st[6:])))
    s112 = [a["step"] for a in s["api_calls"] if a["call"] == X.E112]
    B.append(_chk("112 calls at steps 7 and 382", s112 == [7, 382], str(s112)))
    exp_out = [(0, "worsened", 7), (1, "improved", 8), (2, "worsened", 132), (3, "improved", 133),
               (4, "worsened", 257), (5, "improved", 258), (6, "worsened", 382), (7, "improved", 383)]
    got = [(o["id"], o["outcome"], o["step"]) for o in s["outcomes"]]
    B.append(_chk(f"episode outcomes unchanged {exp_out}", got == exp_out, str(got)))
    return P, B


def _a2_proof(s, A, parsed, exp_status):
    P = []
    inst = sorted(tuple(g["groups"]) for g in A["install"])
    P.append(_chk("wrapper installed by CTRL-ENV, NON-CTRL-ENV and EMERG (A2)",
                  inst == [("CTRL-ENV", "A2"), ("EMERG", "A2"), ("NON-CTRL-ENV", "A2")], str(inst)))
    uses = [(g["groups"][0], g["line"]) for g in A["a2_status"]] + [("EMERG", g["line"]) for g in A["a2_ignored"]]
    ok, obs = _install_before_use(A, uses)
    P.append(_chk("installed before the first use", ok, obs))
    got = [(g["groups"][0], g["groups"][1], g["step"]) for g in A["a2_status"]]
    P.append(_chk(f"'ambient status <S> not used': {exp_status}", got == exp_status, str(got)))
    # Corrected prediction (§N, note of 2026-12-02): the line repeats at every
    # recomputation, so check the value per step and where it changes.
    per_step = sorted({(st, v) for _, v, st in got})
    changes = [(v, st) for i, (st, v) in enumerate(per_step) if i == 0 or per_step[i - 1][1] != v]
    exp_changes = [(v, st) for _, v, st in exp_status]
    last = max((st for st, _ in per_step), default=0)
    P.append(_chk(f"(§N note 2026-12-02, corrected) NON-CTRL-ENV only; value per step changes at {exp_changes}; "
                  "at least one line at every step from the first",
                  all(t == "NON-CTRL-ENV" for t, _, _ in got) and changes == exp_changes
                  and [st for st, _ in per_step] == list(range(exp_changes[0][1], last + 1)) if exp_changes else False,
                  f"changes={changes} steps={[st for st, _ in per_step]} lines={len(got)}"))
    ign = [(g["groups"][0], g["step"]) for g in A["a2_ignored"]]
    P.append(_chk("'pollution reading ignored' once, at step 1", ign == [("pollution", 1)], str(ign)))
    P.append(_chk("no production 'Environment -> status=' line and no 'Environmental data updated' line",
                  not s["env_statuses"] and not _events(parsed, "coord_env_data"),
                  f"status lines={len(s['env_statuses'])} env data={len(_events(parsed, 'coord_env_data'))}"))
    return P


def _no_proxy(s):
    return _chk("no CALLER / DISPATCHER line, no 112 call",
                not s["callers"] and not s["dispatchers"] and not s["api_112_lines"],
                f"callers={len(s['callers'])} dispatchers={len(s['dispatchers'])} 112={len(s['api_112_lines'])}")


def checks_a2_s4b(s, eps, A, parsed):
    P = _a2_proof(s, A, parsed, [("NON-CTRL-ENV", "bad", 1)])
    B = []
    nc = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in X._alerts(s, NCTRL)]
    B.append(_chk("one alert: step 8 after #1/#2/confirmed, env=unknown, R 0.605 (urgent); none from controlled",
                  nc == [(8, "unknown", 0.605, "urgent")] and not X._alerts(s, CTRL)
                  and _conf_seq(s) == [(6, 1), (7, 2), (8, 3)], f"{nc} conf={_conf_seq(s)}"))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 8 urgent → doctor → COMBINED FACTORS, no ESCALATING",
                  acts == [(8, "urgent", ["doctor"])] and len(eps) == 1
                  and any("COMBINED FACTORS" in c for c in eps[0]["combined"])
                  and not any("ESCALATING" in c for c in eps[0]["combined"]), X._fmt_eps(eps)))
    B.append(_chk("episode 0 urgent/call_doctor noncontrolled/unknown; no update_episode",
                  _stored(s) == [(0, "urgent", "call_doctor", "noncontrolled/unknown")] and not s["episode_updates"],
                  f"{_stored(s)} updates={len(s['episode_updates'])}"))
    B.append(_chk("API calls: doctor (8) only", X._calls(s) == [(8, "doctor")], str(X._calls(s))))
    B.append(_no_proxy(s))
    B.append(_chk("CBR cold start; outcome episode 0 stable at 11",
                  _cbr_ok(eps, [(8, "cold start")]) and _outs(s) == [(0, "stable", 11)],
                  f"cbr={_cbr(eps)} outcomes={_outs(s)}"))
    return P, B


def checks_a2_s17(s, eps, A, parsed):
    P = _a2_proof(s, A, parsed, [("NON-CTRL-ENV", "good", 1), ("NON-CTRL-ENV", "bad", 10)])
    B = []
    nc = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in X._alerts(s, NCTRL)]
    B.append(_chk("alerts: 8 and 12, env=unknown, R 0.605 (urgent); none from controlled",
                  nc == [(8, "unknown", 0.605, "urgent"), (12, "unknown", 0.605, "urgent")]
                  and not X._alerts(s, CTRL), str(nc)))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 8 urgent doctor, 12 urgent family; COMBINED FACTORS at both, no ESCALATING",
                  acts == [(8, "urgent", ["doctor"]), (12, "urgent", ["family"])] and len(eps) == 2
                  and all(any("COMBINED FACTORS" in c for c in e["combined"]) for e in eps)
                  and not any("ESCALATING" in c for e in eps for c in e["combined"]), X._fmt_eps(eps)))
    B.append(_chk("API calls: doctor (8), family (12)", X._calls(s) == [(8, "doctor"), (12, "family")],
                  str(X._calls(s))))
    B.append(_no_proxy(s))
    B.append(_chk("episodes urgent/call_doctor and urgent/notify_family, noncontrolled/unknown; no update_episode",
                  _stored(s) == [(0, "urgent", "call_doctor", "noncontrolled/unknown"),
                                 (1, "urgent", "notify_family", "noncontrolled/unknown")]
                  and not s["episode_updates"], f"{_stored(s)} updates={len(s['episode_updates'])}"))
    B.append(_chk("CBR: cold start, only 1 matching; outcomes 0 improved (9), 1 improved (13)",
                  _cbr_ok(eps, [(8, "cold start"), (12, "only 1 matching")])
                  and _outs(s) == [(0, "improved", 9), (1, "improved", 13)],
                  f"cbr={_cbr(eps)} outcomes={_outs(s)}"))
    return P, B


def _a3_proof(s, A, parsed, exp_ho):
    P = []
    inst = sorted(tuple(g["groups"]) for g in A["install"])
    P.append(_chk("wrapper installed by CTRL-ENV and NON-CTRL-ENV (A3)",
                  inst == [("CTRL-ENV", "A3"), ("NON-CTRL-ENV", "A3")], str(inst)))
    ok, obs = _install_before_use(A, [(g["groups"][0], g["line"]) for g in A["a3_handover"]])
    P.append(_chk("installed before the first use", ok, obs))
    got = [(int(g["groups"][1]), g["groups"][0], g["groups"][3], g["groups"][4], g["groups"][5])
           for g in A["a3_handover"]]
    P.append(_chk("one 'EMPTY state sent' line at every hand-over (seq, from, alerts, follow-ups, intensive): "
                  + str(exp_ho), got == exp_ho, str(got)))
    tk = [e["text"] for e in _events(parsed, "takeover")]
    P.append(_chk(f"{len(exp_ho)} 'Took over monitoring' lines, all 'history transferred for 0 biomarkers' "
                  "with nothing restored",
                  len(tk) == len(exp_ho) and all("history transferred for 0 biomarkers" in t
                                                 and "open alerts=[] follow-ups=[] intensive monitoring=[]" in t
                                                 for t in tk), str([t[-60:] for t in tk])))
    P.append(_chk("no production 'Hand-over to' line", not s["handovers"], str(len(s["handovers"]))))
    conf = [h["seq"] for h in s["handovers_confirmed"]]
    P.append(_chk("manager confirms every hand-over; no hand-over error",
                  conf == [str(x[0]) for x in exp_ho] and not s["handover_errors"],
                  f"confirmed={conf} errors={len(s['handover_errors'])}"))
    return P


def checks_a3_s10(s, eps, A, parsed):
    P = _a3_proof(s, A, parsed, [(1, "CTRL-ENV", "[alert_open(spo2,1)]", "[followup(spo2,0,0)]", "[]"),
                                 (2, "NON-CTRL-ENV", "[]", "[]", "[]")])
    B = []
    ctrl, nctrl = X._alerts(s, CTRL), X._alerts(s, NCTRL)
    c = [(a["step"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in ctrl]
    B.append(_chk("controlled alerts: 6 (R 0.5935) and 11 (R 0.531 or 0.5604, warning, trend insufficient_history)",
                  len(ctrl) == 2 and c[0][0] == 6 and _near(c[0][1], 0.5935) and c[1][0] == 11
                  and (_near(c[1][1], 0.531) or _near(c[1][1], 0.5604)) and c[1][2] == "warning"
                  and ctrl[1]["trend"] == "insufficient_history", str(c)))
    n = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4), a["risk_level"], a["trend"]) for a in nctrl]
    B.append(_chk("non-controlled: #1 (7), #2 (8), confirmed (9); ALERT 9 env=unknown R 0.6675 (urgent), "
                  "trend insufficient_history",
                  _conf_seq(s) == [(7, 1), (8, 2), (9, 3)]
                  and n == [(9, "unknown", 0.6675, "urgent", "insufficient_history")], f"{_conf_seq(s)} {n}"))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 6 urgent doctor; 9 urgent family (COMBINED, no ESCALATING); 11 urgent family; "
                  "3 coordinator alerts",
                  acts == [(6, "urgent", ["doctor"]), (9, "urgent", ["family"]), (11, "urgent", ["family"])]
                  and any("COMBINED FACTORS" in x for x in eps[1]["combined"])
                  and not any("ESCALATING" in x for e in eps for x in e["combined"]), X._fmt_eps(eps)))
    B.append(_chk("CBR: cold start (6), cold start (9: episode 0 has no outcome), only 1 matching (11)",
                  _cbr_ok(eps, [(6, "cold start"), (9, "cold start"), (11, "only 1 matching")]), str(_cbr(eps))))
    closed = [(x["step"], x["agent"]) for x in s["alerts_closed"]]
    coord_ids = [o["id"] for o in s["outcomes"]]
    B.append(_chk("outcomes: episode 1 improved (10, non-controlled), 2 improved (12, controlled); "
                  "episode 0 never gets an outcome; closed at 10 (non-controlled) and 12 (controlled)",
                  _outs(s) == [(1, "improved", 10), (2, "improved", 12)]
                  and [o["agent"] for o in s["agent_outcomes"]] == [NCTRL, CTRL]
                  and 0 not in coord_ids and closed == [(10, NCTRL), (12, CTRL)],
                  f"outcomes={_outs(s)} coordinator={coord_ids} closed={closed}"))
    B.append(_chk("API calls: doctor (6), family (9), family (11)",
                  X._calls(s) == [(6, "doctor"), (9, "family"), (11, "family")], str(X._calls(s))))
    return P, B


def checks_a3_s15(s, eps, A, parsed):
    P = _a3_proof(s, A, parsed, [(1, "CTRL-ENV", "[]", "[]", "[]"), (2, "NON-CTRL-ENV", "[]", "[]", "[glucose]"),
                                 (3, "CTRL-ENV", "[]", "[]", "[]")])
    B = []
    nc = [(a["step"], a["marker"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in X._alerts(s, NCTRL)]
    B.append(_chk("alerts glucose at 8 and 14 only, R 0.467 (warning); none from controlled",
                  nc == [(8, "glucose", 0.467, "warning"), (14, "glucose", 0.467, "warning")]
                  and not X._alerts(s, CTRL), str(nc)))
    B.append(_chk("confirmations 6 #1, 7 #2, 8 confirmed, 10 #1, 12 #1, 13 #2, 14 confirmed; "
                  "no intensive escalation",
                  _conf_seq(s) == [(6, 1), (7, 2), (8, 3), (10, 1), (12, 1), (13, 2), (14, 3)]
                  and not s["intensive_escalations"],
                  f"{_conf_seq(s)} intensive={[(x['step'], x['marker']) for x in s['intensive_escalations']]}"))
    stt = [(x["tag"], x["marker"], x["state"]) for x in s["intensive_states"]]
    B.append(_chk("intensive requested to non_controlled_env_agent at 8 (ACTIVE); operator cancel at the "
                  "coordinator; no CANCELLED line",
                  [(x["step"], x["to"]) for x in s["coord_intensive_reqs"]] == [(8, NCTRL)]
                  and stt == [("NON-CTRL-ENV", "glucose", "ACTIVE")]
                  and [x["marker"] for x in s["coord_cancels"]] == ["glucose"], f"states={stt}"))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 8 warning family; 14 warning monitor; CBR cold start, only 1 matching",
                  acts == [(8, "warning", ["family"]), (14, "warning", [])]
                  and _cbr_ok(eps, [(8, "cold start"), (14, "only 1 matching")]), f"{acts} cbr={_cbr(eps)}"))
    B.append(_chk("outcomes: episode 0 improved (9), episode 1 improved (15)",
                  _outs(s) == [(0, "improved", 9), (1, "improved", 15)], str(_outs(s))))
    B.append(_chk("API calls: family (8) only", X._calls(s) == [(8, "family")], str(X._calls(s))))
    return P, B


# ---------------------------------------------------------------------------
# Section O (2026-12-03): A4, per environment with a shared repository
# ---------------------------------------------------------------------------
def _a4_proof(s, A, parsed, exp_ho, exp_tk):
    """exp_ho: (seq, from, kept alerts, kept follow-ups, kept intensive) per
    A4 hand-over line; exp_tk: (agent, alerts, follow-ups) per take-over."""
    P = []
    inst = sorted(tuple(g["groups"]) for g in A["install"])
    P.append(_chk("wrapper installed by CTRL-ENV and NON-CTRL-ENV (A4)",
                  inst == [("CTRL-ENV", "A4"), ("NON-CTRL-ENV", "A4")], str(inst)))
    ok, obs = _install_before_use(A, [(g["groups"][0], g["line"]) for g in A["a4_handover"]])
    P.append(_chk("installed before the first use", ok, obs))
    got = [(int(g["groups"][1]), g["groups"][0], g["groups"][4], g["groups"][5], g["groups"][6])
           for g in A["a4_handover"]]
    nh = [g["groups"][3] for g in A["a4_handover"]]
    P.append(_chk("one 'history only sent (3 biomarkers)' line at every hand-over (seq, from, kept alerts, "
                  "kept follow-ups, kept intensive): " + str(exp_ho),
                  got == exp_ho and all(n == "3" for n in nh), f"{got} history={nh}"))
    tk = [(t["agent"], t["alerts"], t["followups"], t["intensive"]) for t in s["takeovers"]]
    tx = [e["text"] for e in _events(parsed, "takeover")]
    P.append(_chk(f"take-overs (agent, open alerts, follow-ups) {exp_tk}, all 'intensive monitoring=[]' and "
                  "'history transferred for 3 biomarkers'",
                  [x[:3] for x in tk] == exp_tk and all(x[3] == "[]" for x in tk)
                  and len(tx) == len(exp_tk) and all("history transferred for 3 biomarkers" in t for t in tx),
                  f"{tk} {[t[-45:] for t in tx]}"))
    P.append(_chk("no production 'Hand-over to' line and no A3 line",
                  not s["handovers"] and not A["a3_handover"],
                  f"production={len(s['handovers'])} a3={len(A['a3_handover'])}"))
    conf = [h["seq"] for h in s["handovers_confirmed"]]
    P.append(_chk("manager confirms every hand-over; no hand-over error",
                  conf == [str(x[0]) for x in exp_ho] and not s["handover_errors"],
                  f"confirmed={conf} errors={len(s['handover_errors'])}"))
    return P


def checks_a4_s10(s, eps, A, parsed):
    P = _a4_proof(s, A, parsed,
                  [(1, "CTRL-ENV", "[alert_open(spo2,1)]", "[followup(spo2,0,0)]", "[]"),
                   (2, "NON-CTRL-ENV", "[]", "[]", "[]")],
                  [(NCTRL, "[]", "[]"), (CTRL, "[alert_open(spo2,1)]", "[followup(spo2,0,0)]")])
    B = []
    ctrl, nctrl = X._alerts(s, CTRL), X._alerts(s, NCTRL)
    c = [(a["step"], round(float(a["riskscore"]), 4), a["risk_level"]) for a in ctrl]
    B.append(_chk("controlled alerts: step 6 only (R 0.5935); NO alert at step 11 (stale alert_open covers it)",
                  len(ctrl) == 1 and c[0][0] == 6 and _near(c[0][1], 0.5935), str(c)))
    n = [(a["step"], a["env_status"], round(float(a["riskscore"]), 4), a["risk_level"], a["trend"]) for a in nctrl]
    B.append(_chk("non-controlled: #1 (7), #2 (8), confirmed (9); ALERT 9 env=unknown R 0.605 (urgent), "
                  "trend available (transferred history)",
                  _conf_seq(s) == [(7, 1), (8, 2), (9, 3)]
                  and n == [(9, "unknown", 0.605, "urgent", "available")], f"{_conf_seq(s)} {n}"))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 6 urgent doctor; 9 urgent family (COMBINED, no ESCALATING); 2 coordinator alerts",
                  acts == [(6, "urgent", ["doctor"]), (9, "urgent", ["family"])] and len(eps) == 2
                  and any("COMBINED FACTORS" in x for x in eps[1]["combined"])
                  and not any("ESCALATING" in x for e in eps for x in e["combined"]), X._fmt_eps(eps)))
    B.append(_chk("CBR: cold start (6), cold start (9: episode 0 has no outcome yet)",
                  _cbr_ok(eps, [(6, "cold start"), (9, "cold start")]), str(_cbr(eps))))
    st = _stored(s)
    B.append(_chk("episodes: 0 urgent/call_doctor controlled/good, 1 urgent/notify_family noncontrolled/unknown",
                  st == [(0, "urgent", "call_doctor", "controlled/good"),
                         (1, "urgent", "notify_family", "noncontrolled/unknown")], str(st)))
    closed = [(x["step"], x["agent"]) for x in s["alerts_closed"]]
    ns = [o.get("n") for o in s["agent_outcomes"]]
    B.append(_chk("outcomes: episode 1 improved (10, non-controlled, after 0 readings), episode 0 improved "
                  "(12, controlled, after 1 follow-up reading); closed at 10 (non-controlled) and 12 (controlled)",
                  _outs(s) == [(1, "improved", 10), (0, "improved", 12)]
                  and [o["agent"] for o in s["agent_outcomes"]] == [NCTRL, CTRL]
                  and [str(x) for x in ns] == ["0", "1"] and closed == [(10, NCTRL), (12, CTRL)],
                  f"outcomes={_outs(s)} n={ns} closed={closed}"))
    B.append(_chk("API calls: doctor (6), family (9)",
                  X._calls(s) == [(6, "doctor"), (9, "family")], str(X._calls(s))))
    return P, B


def _decisions(s, mask_step=None, mask_env=False):
    """The five decision lists of extract.decision_signature (no ids or
    times), with the risk score of the non-controlled alert at mask_step
    replaced when it is one of the order-dependent values of §L.
    mask_env (§O note of 2026-12-03): also mask the ambient status of that
    alert and the ambient part of the context of the episode stored at that
    step, which depend on the same order (good with 0.617, unknown with
    0.645)."""
    r = dict(s)
    if mask_step is not None:
        dep = [a for a in s["agent_alerts"] if a["step"] == mask_step and a["agent"] == NCTRL
               and (_near(a["riskscore"], 0.617) or _near(a["riskscore"], 0.645))]
        extra = dict(env_status="order-dependent") if mask_env else {}
        r["agent_alerts"] = [dict(a, riskscore="order-dependent", **extra) if a in dep else a
                             for a in s["agent_alerts"]]
        if mask_env and dep:
            r["stored_episodes"] = [dict(e, context=e["context"].split("/")[0] + "/order-dependent")
                                    if e["step"] == mask_step and e["context"].split("/")[1] in ("good", "unknown")
                                    else e for e in s["stored_episodes"]]
    return json.dumps(X.decision_signature(r)[:5], sort_keys=True, default=str)


_PROD_CACHE: dict = {}


def _production_decisions(base, mask_step, mask_env=False):
    key = (base, mask_step, mask_env)
    if key not in _PROD_CACHE:
        out = {}
        for path in sorted(RAW.glob(f"{base}_m_run*.log")):
            out[path.stem] = _decisions(X.summarize(X.parse_log(path)), mask_step, mask_env)
        _PROD_CACHE[key] = out
    return _PROD_CACHE[key]


def checks_a4_s15(s, eps, A, parsed):
    P = _a4_proof(s, A, parsed,
                  [(1, "CTRL-ENV", "[]", "[]", "[]"), (2, "NON-CTRL-ENV", "[]", "[]", "[glucose]"),
                   (3, "CTRL-ENV", "[]", "[]", "[]")],
                  [(NCTRL, "[]", "[]"), (CTRL, "[]", "[]"), (NCTRL, "[]", "[]")])
    B = []
    nc = [(a["step"], a["marker"], a["risk_level"]) for a in X._alerts(s, NCTRL)]
    r = [round(float(a["riskscore"]), 4) for a in X._alerts(s, NCTRL)]
    B.append(_chk("alerts glucose at 8 (warning, R 0.467), 10 (urgent, R 0.617 or 0.645), 14 (warning, R 0.467); "
                  "none from controlled",
                  nc == [(8, "glucose", "warning"), (10, "glucose", "urgent"), (14, "glucose", "warning")]
                  and _near(r[0], 0.467) and (_near(r[1], 0.617) or _near(r[1], 0.645)) and _near(r[2], 0.467)
                  and not X._alerts(s, CTRL), f"{nc} R={r}"))
    B.append(_chk("step 10 escalated by the intensive monitoring kept by the non-controlled agent",
                  [(x["step"], x["marker"]) for x in s["intensive_escalations"]] == [(10, "High glucose")],
                  str([(x["step"], x["marker"]) for x in s["intensive_escalations"]])))
    stt = [(x["tag"], x["marker"], x["state"]) for x in s["intensive_states"]]
    B.append(_chk("intensive ACTIVE (8) and CANCELLED by the operator, both in NON-CTRL-ENV",
                  stt == [("NON-CTRL-ENV", "glucose", "ACTIVE"), ("NON-CTRL-ENV", "glucose", "CANCELLED")],
                  str(stt)))
    acts = X._action_seq(eps)
    B.append(_chk("coordinator: 8 warning family; 10 urgent doctor; 14 warning monitor",
                  acts == [(8, "warning", ["family"]), (10, "urgent", ["doctor"]), (14, "warning", [])], str(acts)))
    B.append(_chk("outcomes: episodes 0, 1, 2 improved at 9, 11, 15",
                  _outs(s) == [(0, "improved", 9), (1, "improved", 11), (2, "improved", 15)], str(_outs(s))))
    prod = _production_decisions("s15_intensive", 10)
    mine = _decisions(s, 10)
    same = sorted(k for k, v in prod.items() if v == mine)
    B.append(_chk("decisions (alerts, episodes, outcomes, CBR, API calls) identical to every production trace "
                  "s15_intensive_m_run* (step-10 risk 0.617/0.645 masked)",
                  bool(prod) and len(same) == len(prod), f"identical to {same} of {sorted(prod)}"))
    # Corrected check (§O, note of 2026-12-03): the ambient status of the
    # step-10 alert and of its stored episode depend on the same order as the
    # risk score (good with 0.617, unknown with 0.645).
    prod = _production_decisions("s15_intensive", 10, mask_env=True)
    mine = _decisions(s, 10, mask_env=True)
    same = sorted(k for k, v in prod.items() if v == mine)
    a10 = [(a["env_status"], round(float(a["riskscore"]), 4)) for a in X._alerts(s, NCTRL) if a["step"] == 10]
    B.append(_chk("(§O note 2026-12-03, corrected) decisions identical to every production trace with the step-10 "
                  "risk AND ambient status masked (good/0.617 or unknown/0.645)",
                  bool(prod) and len(same) == len(prod)
                  and a10 in ([("good", 0.617)], [("unknown", 0.645)]),
                  f"identical to {same} of {sorted(prod)}; step 10 here: {a10}"))
    return P, B


def _near(x, y, tol=1e-3):
    return X._near(x, y, tol)


SPECIFIC = {
    "a1_s6_no_cbr": checks_a1_s6,
    "a2_s4b_no_ambient": checks_a2_s4b,
    "a2_s17_no_ambient": checks_a2_s17,
    "a3_s10_no_transfer": checks_a3_s10,
    "a3_s15_no_transfer": checks_a3_s15,
    "a4_s10_shared_repo": checks_a4_s10,
    "a4_s15_shared_repo": checks_a4_s15,
}


def base_checks(run, base, s, eps):
    out = []
    for c in X.checks_M(base, s, eps):
        exp = "FAIL" if any(c["expected"].startswith(p) for p in EXPECTED_FAIL[run]) else "PASS"
        obs = "PASS" if c["result"] == "PASS" else "FAIL"
        out.append(dict(expected=c["expected"], expected_result=exp, observed_result=obs,
                        match=(exp == obs), observed=c["observed"]))
    return out


def signature(run, s):
    """Decisions without ids or times (extract.decision_signature), with the
    order-dependent risk score of A3 S10 step 11 (section N) and of A4 S15
    step 10 (section O) masked."""
    if run == "a4_s15_shared_repo":
        return _decisions(s, 10)
    r = dict(s)
    if run == "a3_s10_no_transfer":
        r["agent_alerts"] = [dict(a, riskscore="order-dependent")
                             if a["step"] == 11 and a["agent"] == CTRL
                             and (_near(a["riskscore"], 0.531) or _near(a["riskscore"], 0.5604)) else a
                             for a in s["agent_alerts"]]
    return json.dumps(X.decision_signature(r), sort_keys=True, default=str)


def main() -> None:
    results = {}
    for path in sorted(RAW.glob("*_abl_run*.log")):
        m = re.fullmatch(r"(.+)_(abl_run\d+)", path.stem)
        if not m or m.group(1) not in RUNS:
            continue
        run, label = m.groups()
        abl, base = RUNS[run]
        parsed = X.parse_log(path)
        s = X.summarize(parsed)
        eps = X.coordinator_episodes(parsed)
        A = ablation_lines(path)
        proof, specific = SPECIFIC[run](s, eps, A, parsed)
        proof.insert(0, X._run_ok(s))
        results[path.stem] = dict(run=run, label=label, ablation=abl, base=base, file=path.name,
                                  commit=s.get("commit"), dirty=s.get("commit_dirty"), exit=s.get("exit"),
                                  proof=proof, ablation_checks=specific,
                                  base_checks=base_checks(run, base, s, eps),
                                  signature=signature(run, s))

    repeat = {}
    for run in RUNS:
        sigs = {k: v["signature"] for k, v in results.items() if v["run"] == run}
        repeat[run] = dict(traces=sorted(sigs), identical=len(set(sigs.values())) <= 1)

    OUT_JSON.write_text(json.dumps(dict(traces=results, repeatability=repeat), indent=2, ensure_ascii=False),
                        encoding="utf-8")
    write_md(results, repeat)

    tot = Counter()
    for r in results.values():
        tot["proof " + ("PASS" if all(c["result"] == "PASS" for c in r["proof"]) else "FAIL")] += 1
        tot.update(f"ablation {c['result']}" for c in r["ablation_checks"])
        tot.update("base " + ("match" if c["match"] else "MISMATCH") for c in r["base_checks"])
    print(f"{len(results)} ablation traces -> {OUT_JSON.name}, {OUT_MD.name}  {dict(tot)}")
    for k, r in results.items():
        for c in r["proof"] + r["ablation_checks"]:
            if c["result"] != "PASS":
                print(f"FALLO {k}: {c['expected'][:90]} | observed: {c['observed'][:120]}")
        for c in r["base_checks"]:
            if not c["match"]:
                print(f"MISMATCH {k}: expected {c['expected_result']} got {c['observed_result']}: "
                      f"{c['expected'][:80]}")
    for run, rp in repeat.items():
        if rp["traces"] and not rp["identical"]:
            print(f"NOT REPEATABLE {run}: {rp['traces']}")


def write_md(results, repeat):
    L = ["# JaCaMo ablation runs — checks against scenarios/EXPECTED.md §N and §O", "",
         "Generated by `python3 scenarios/extract_ablation.py`. Base checks are the §M checks of the base "
         "scenario with the result §N (A1–A3) or §O (A4) expects; `match` means the observed result is the expected one "
         "(an expected FAIL that fails matches).", ""]
    if not results:
        L.append("No ablation trace found (`scenario_results/raw/*_abl_run*.log`).")
    L.append("| Trace | Commit | dirty | exit | Proof | Ablation checks | Base checks matching |")
    L.append("|---|---|---|---|---|---|---|")
    for k, r in results.items():
        p = sum(c["result"] == "PASS" for c in r["proof"])
        a = sum(c["result"] == "PASS" for c in r["ablation_checks"])
        b = sum(c["match"] for c in r["base_checks"])
        L.append(f"| {k} | {r['commit']} | {r['dirty']} | {r['exit']} | {p}/{len(r['proof'])} | "
                 f"{a}/{len(r['ablation_checks'])} | {b}/{len(r['base_checks'])} |")
    L += ["", "Repeatability (decisions identical in the three runs, §N/§O): "
          + ", ".join(f"{run} {'yes' if rp['identical'] else 'NO'} ({len(rp['traces'])})"
                      for run, rp in repeat.items()), ""]
    for k, r in results.items():
        L += [f"## {k} ({r['ablation']} on {r['base']})", "", "| Group | Expected | Result | Observed |",
              "|---|---|---|---|"]
        for grp, cs in (("proof", r["proof"]), ("ablation", r["ablation_checks"])):
            for c in cs:
                L.append(f"| {grp} | {c['expected']} | {c['result']} | {c['observed'][:200]} |")
        for c in r["base_checks"]:
            L.append(f"| base (§M, expected {c['expected_result']}) | {c['expected']} | "
                     f"{'match' if c['match'] else 'MISMATCH'} ({c['observed_result']}) | {c['observed'][:200]} |")
        L.append("")
    OUT_MD.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
