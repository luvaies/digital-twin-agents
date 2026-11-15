#!/usr/bin/env python3
"""
Compare the JaCaMo cross-check traces with the Python predictions
================================================================
Reads expected.json (written by generate.py before the runs) and the traces
raw/<id>.log.gz, extracts the agents' alerts and the coordinator's episodes
with scenarios/extract.py (regular expressions, no decision recomputed) and
reports:
  1. alert-by-alert agreement: same driver step, biomarker, value, tier,
     risk score (|diff| < 1e-6) and trend state;
  2. severity: the Python severity without CBR vs the severity of the stored
     episode (the CBR may only raise it, and must say so);
  3. the temporal metrics of tools/temporal_experiment.py (detection rate,
     delay, false alarms per 1000 steps) computed on the same 200 patients
     from the Python alerts and from the JaCaMo alerts.
Writes results.json and results.md next to this file.
"""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "scenarios"))
import temporal_experiment as te  # noqa: E402
import extract as ex  # noqa: E402

RAW = HERE / "raw"


def load_trace(pid: str):
    gz = RAW / f"{pid}.log.gz"
    if not gz.exists():
        return None
    with tempfile.NamedTemporaryFile("wb", suffix=".log", delete=False) as f:
        f.write(gzip.decompress(gz.read_bytes()))
        tmp = Path(f.name)
    try:
        parsed = ex.parse_log(tmp)
        return ex.summarize(parsed), ex.coordinator_episodes(parsed), parsed["header"]
    finally:
        tmp.unlink()


def observed_alerts(s: dict) -> list:
    tiers = {(t["step"], t["marker"]): t["tier"] for t in s["alert_tiers"]}
    out = []
    for a in s["agent_alerts"]:
        out.append(dict(step=a["step"], typ=a["marker"], value=float(a["value"]),
                        tier=tiers.get((a["step"], a["marker"])),
                        agent=a["agent"], env_status=a["env_status"], risk=(None if a["riskscore"] == "unavailable"
                                                else float(a["riskscore"])),
                        trend_state=a.get("trend")))
    return out


def same_but_unknown_ambient(e: dict, o: dict) -> bool:
    """Same alert, but the agent read the ambient as 'unknown' (scored as bad):
    a reading processed before the ambient readings of the same step right
    after a hand-over (README, Known limitations; REPORT §16). Reported
    separately, not counted as identical."""
    return (e["step"] == o["step"] and e["typ"] == o["typ"]
            and abs(e["value"] - o["value"]) < 1e-9 and e["tier"] == o["tier"]
            and e["trend_state"] == o["trend_state"] and o["env_status"] == "unknown")


def same(e: dict, o: dict) -> bool:
    return (e["step"] == o["step"] and e["typ"] == o["typ"]
            and abs(e["value"] - o["value"]) < 1e-9 and e["tier"] == o["tier"]
            and o["risk"] is not None and abs(e["risk"] - o["risk"]) < 1e-6
            and e["trend_state"] == o["trend_state"])


def main() -> None:
    exp = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    rows, missing, bad_runs = [], [], []
    n_exp = n_obs = n_match = n_unknown = 0
    sev = dict(equal=0, raised_by_cbr=0, other=0, unmatched=0)
    cbr_raised = []
    acc_py, acc_jc = te._empty_acc(), te._empty_acc()
    for pid, p in exp["patients"].items():
        tr = load_trace(pid)
        if tr is None:
            missing.append(pid)
            continue
        s, eps, header = tr
        if header.get("exit") != "0" or s["npe_count"] or header.get("dirty") not in ("0", None):
            bad_runs.append((pid, header.get("exit"), s["npe_count"], header.get("dirty")))
        ea, oa = p["expected_alerts"], observed_alerts(s)
        n_exp += len(ea)
        n_obs += len(oa)
        unmatched_o = list(oa)
        diffs = []
        for e in ea:
            m = next((o for o in unmatched_o if same(e, o)), None)
            if m is not None:
                n_match += 1
                unmatched_o.remove(m)
                continue
            m = next((o for o in unmatched_o if same_but_unknown_ambient(e, o)), None)
            if m is not None:
                n_unknown += 1
                unmatched_o.remove(m)
                diffs.append(("same_alert_ambient_unknown", dict(expected=e, observed=m)))
            else:
                diffs.append(("missing_in_jacamo", e))
        diffs += [("extra_in_jacamo", o) for o in unmatched_o]
        # severity of the stored episodes, matched by step and biomarker
        # (the coordinator may store the episode a step later than the alert;
        # HumanHistoryArtifact logs the value with one decimal)
        free = list(s["stored_episodes"])
        for e in ea:
            st = next((x for x in free if x["marker"] == e["typ"] and x["step"] >= e["step"]
                       and abs(float(x["value"]) - e["value"]) <= 0.05 + 1e-9), None)
            if st is not None:
                free.remove(st)
            got = st["severity"] if st is not None else None
            if got is None:
                sev["unmatched"] += 1
            elif got == e["severity_no_cbr"]:
                sev["equal"] += 1
            elif e["severity_no_cbr"] == "urgent" and got == "critical":
                cbr_msgs = [c["text"] for c in s["cbr"] if c["step"] == e["step"]]
                if any("escalating" in t for t in cbr_msgs):
                    sev["raised_by_cbr"] += 1
                    cbr_raised.append((pid, e["step"], e["typ"]))
                else:
                    sev["other"] += 1
            else:
                sev["other"] += 1
        rows.append(dict(pid=pid, expected=len(ea), observed=len(oa),
                         differences=[(k, d) for k, d in diffs]))
        # temporal metrics on this patient, Python vs JaCaMo alert steps
        pp = dict(has_det=p["has_det"], onset=p["onset"], contexts=p["contexts"])
        py_steps = {e["step"] - 1 for e in ea}
        jc_steps = {o["step"] - 1 for o in oa}
        te.score_patient(pp, [t in py_steps for t in range(te.N_STEPS)], acc_py)
        te.score_patient(pp, [t in jc_steps for t in range(te.N_STEPS)], acc_jc)
    res = dict(patients=len(exp["patients"]), traces=len(rows), missing=missing,
               bad_runs=bad_runs, expected_alerts=n_exp, observed_alerts=n_obs,
               matched=n_match, same_alert_ambient_unknown=n_unknown,
               patients_identical=sum(1 for r in rows if not r["differences"]),
               severity=sev, cbr_raised=cbr_raised,
               metrics_python=te.seed_metrics(acc_py),
               metrics_jacamo=te.seed_metrics(acc_jc),
               differences=[r for r in rows if r["differences"]])
    (HERE / "results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    L = ["# Cross-check of the temporal experiment with the real JaCaMo agents", "",
         f"Patients: {res['patients']} (seeds {exp['design']['seeds']}, "
         f"{exp['design']['patients_per_seed']} each, {exp['design']['steps']} steps); "
         f"traces: {res['traces']}; missing: {len(missing)}; runs with exit != 0, "
         f"exceptions or dirty code: {len(bad_runs)}.", "",
         f"Alerts predicted by the Python transcription: {n_exp}; raised by the "
         f"agents: {n_obs}; identical (step, biomarker, value, tier, risk score, "
         f"trend state): {n_match}; same alert but risk scored with the ambient "
         f"'unknown' (read before the ambient readings after a hand-over): {n_unknown}. "
         f"Patients with identical alerts: "
         f"{res['patients_identical']} of {res['traces']}.", "",
         f"Severity of the stored episode vs Python severity without CBR: equal "
         f"{sev['equal']}, raised urgent → critical by the CBR {sev['raised_by_cbr']}, "
         f"other {sev['other']}, alert without stored episode {sev['unmatched']}.", "",
         "| Metric (these patients) | Python | JaCaMo |", "|---|---|---|"]
    for k in ("episodes", "detected", "detection_rate", "delay_mean", "delay_median",
              "fa", "fa_per_1000"):
        a, b = res["metrics_python"]["all"][k], res["metrics_jacamo"]["all"][k]
        f = (lambda x: "n/a" if x is None else (f"{x:.4f}" if isinstance(x, float) else str(x)))
        L.append(f"| {k} | {f(a)} | {f(b)} |")
    L += ["", "## Differences", ""]
    if not res["differences"]:
        L.append("None.")
    for r in res["differences"]:
        L.append(f"- {r['pid']}: " + "; ".join(f"{k} {d}" for k, d in r["differences"]))
    (HERE / "results.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))


if __name__ == "__main__":
    main()
