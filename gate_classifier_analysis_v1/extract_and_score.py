"""Measure END's gate and model judges as classifiers of draft correctness.

Offline only: reads extracted Colab run folders (trials/, trajectories/, evaluations/)
and writes candidates.csv and metrics.json next to this script. No model calls.

Usage: python -I extract_and_score.py <folder containing end_colab_run_* dirs>
"""
import csv
import glob
import json
import os
import random
import sys
from collections import Counter, defaultdict

ADVISORY = "Assessment requires evidence; advisory model negatives do not establish candidate failure"
OUT = os.path.dirname(os.path.abspath(__file__))

RUN_LABELS = {
    "20261125T130625Z": "graded run 1 (4 tasks)",
    "20261125T144958Z": "graded run 2 (4 tasks)",
    "20261125T184809Z": "graded run 3 (4 tasks)",
    "20261126T113821Z": "trials run 1 (4 tasks x3)",
    "20261127T055547Z": "trials run 2 (4 tasks x3)",
    "20261127T081335Z": "12-task run 1",
    "20261128T160112Z": "12-task run 2 (continuation)",
    "20261130T134937Z": "12-task run 3 (clean-first)",
    "20261203T071446Z": "BG-task run",
}


def mean_dims(j):
    dims = (j or {}).get("dimensions") or {}
    vals = [v["score"] if isinstance(v, dict) else v for v in dims.values()]
    vals = [v for v in vals if isinstance(v, (int, float))]
    return sum(vals) / len(vals) if vals else None


def by_cid(items):
    out = {}
    for it in items or []:
        out.setdefault(it.get("candidate_id"), it)  # first record per candidate
    return out


def gate_class(g):
    if g is None:
        return None
    d = g["decision"]
    if d.startswith("ACCEPT"):
        return "ACCEPT"
    reasons = g.get("reasons") or []
    if d == "BLOCKED" and reasons and all(r == ADVISORY for r in reasons):
        return "BLOCKED_ADVISORY_ONLY"
    return d + "_GROUNDED"


def rows_for_run(run_dir):
    key = os.path.basename(run_dir).replace("end_colab_run_", "")
    rows = []
    for tf in sorted(glob.glob(os.path.join(run_dir, "trials", "*.FULL_END_*.json"))):
        trial = json.load(open(tf, encoding="utf-8"))
        end = trial.get("end") or {}
        if not end.get("trajectory_file"):
            continue
        traj = json.loads(open(os.path.join(run_dir, "trajectories", end["trajectory_file"]), encoding="utf-8").readline())
        ev = json.load(open(os.path.join(run_dir, "evaluations", os.path.basename(tf)), encoding="utf-8"))
        gates = by_cid(traj.get("quality_gate_decisions"))
        ver = by_cid(traj.get("verification"))
        prim = by_cid([j for j in traj.get("judgments") or [] if not j.get("adversarial")])
        adv = by_cid(traj.get("adversarial_judgments"))
        checks = by_cid(traj.get("engine_checks"))
        for cid, cev in (ev.get("candidates") or {}).items():
            g = gates.get(cid)
            v, p, a, c = ver.get(cid), prim.get(cid), adv.get(cid), checks.get(cid)
            rows.append({
                "run": key, "run_label": RUN_LABELS.get(key, key), "run_id": trial["run_id"],
                "task": trial["task_id"], "trial": trial.get("trial", 1), "condition": trial["condition"],
                "candidate": cid, "score": cev.get("score"), "format_ok": cev.get("format_ok"),
                "gate": g["decision"] if g else None, "gate_class": gate_class(g),
                "gate_reasons": " | ".join(g.get("reasons") or []) if g else None,
                "verifier_score": v.get("score") if v else None,
                "verifier_passed": v.get("passed") if v else None,
                "primary_verdict": p.get("verdict") if p else None, "primary_mean": mean_dims(p),
                "adversarial_verdict": a.get("verdict") if a else None, "adversarial_mean": mean_dims(a),
                "engine_format_violations": len(c.get("format_violations") or []) if c else None,
                "returned": cid == end.get("returned_candidate_id"),
            })
    return rows


def auc(pos, neg):
    """P(score of a wrong draft < score of a correct draft); ties count half. Lower signal = 'more suspicious'."""
    if not pos or not neg:
        return None
    s = 0.0
    for x in pos:
        for y in neg:
            s += 1.0 if x < y else 0.5 if x == y else 0.0
    return s / (len(pos) * len(neg))


def task_bootstrap_auc(rows, field, n=2000, seed=7):
    tasks = sorted({r["task"] for r in rows})
    by_task = defaultdict(list)
    for r in rows:
        by_task[r["task"]].append(r)
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        sample = [r for t in (rng.choice(tasks) for _ in tasks) for r in by_task[t]]
        pos = [r[field] for r in sample if r["wrong"] and r[field] is not None]
        neg = [r[field] for r in sample if not r["wrong"] and r[field] is not None]
        a = auc(pos, neg)
        if a is not None:
            vals.append(a)
    vals.sort()
    return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)] if vals else None


def confusion(rows, flag):
    """flag(r) True = signal says 'wrong/not ready'. Positive class = draft graded below 1."""
    tp = sum(1 for r in rows if r["wrong"] and flag(r))
    fn = sum(1 for r in rows if r["wrong"] and not flag(r))
    fp = sum(1 for r in rows if not r["wrong"] and flag(r))
    tn = sum(1 for r in rows if not r["wrong"] and not flag(r))
    return {"tp": tp, "fn": fn, "fp": fp, "tn": tn,
            "tpr": round(tp / (tp + fn), 3) if tp + fn else None,
            "fpr": round(fp / (fp + tn), 3) if fp + tn else None,
            "precision": round(tp / (tp + fp), 3) if tp + fp else None}


def metrics(rows):
    rows = [r for r in rows if r["score"] is not None and r["gate"] is not None]
    for r in rows:
        r["wrong"] = r["score"] < 1.0
        r["gate_num"] = {"ACCEPT": 2}.get(r["gate_class"], 1 if r["gate_class"] == "BLOCKED_ADVISORY_ONLY" else 0)
        r["primary_pass"] = 1 if r["primary_verdict"] == "PASS" else 0
        r["adversarial_pass"] = 1 if r["adversarial_verdict"] == "PASS" else 0
    m = {"drafts": len(rows), "wrong": sum(r["wrong"] for r in rows),
         "correct": sum(not r["wrong"] for r in rows),
         "end_runs": len({r["run"] + r["run_id"] for r in rows}), "tasks": len({r["task"] for r in rows})}
    m["gate_class_vs_grade"] = {
        g: {"correct": sum(1 for r in rows if r["gate_class"] == g and not r["wrong"]),
            "wrong": sum(1 for r in rows if r["gate_class"] == g and r["wrong"])}
        for g in sorted({r["gate_class"] for r in rows})}
    m["rules"] = {
        "gate not ACCEPT": confusion(rows, lambda r: r["gate_class"] != "ACCEPT"),
        "gate grounded block (not ACCEPT, not advisory-only)": confusion(
            rows, lambda r: r["gate_class"] not in ("ACCEPT", "BLOCKED_ADVISORY_ONLY")),
        "verifier passed=False": confusion(rows, lambda r: r["verifier_passed"] is False),
        "primary judge not PASS": confusion(rows, lambda r: r["primary_verdict"] != "PASS"),
        "adversarial judge not PASS": confusion(rows, lambda r: r["adversarial_verdict"] != "PASS"),
        "engine format violation": confusion(rows, lambda r: (r["engine_format_violations"] or 0) > 0),
    }
    m["auc_wrong_vs_correct"] = {}
    for f in ["gate_num", "verifier_score", "primary_mean", "adversarial_mean", "primary_pass", "adversarial_pass"]:
        pos = [r[f] for r in rows if r["wrong"] and r[f] is not None]
        neg = [r[f] for r in rows if not r["wrong"] and r[f] is not None]
        a = auc(pos, neg)
        m["auc_wrong_vs_correct"][f] = {"auc": round(a, 3) if a is not None else None,
                                         "n_wrong": len(pos), "n_correct": len(neg),
                                         "task_bootstrap_95ci": task_bootstrap_auc(rows, f)}
    return m, rows


def main(root):
    rows = []
    for d in sorted(glob.glob(os.path.join(root, "end_colab_run_*"))):
        if os.path.isdir(os.path.join(d, "trials")):
            rows.extend(rows_for_run(d))
    native = [r for r in rows if r["condition"] == "FULL_END_NATIVE"]
    ba_native = [r for r in native if r["task"].startswith("BA-")]
    out = {
        "note": "Positive class = draft graded below 1.0 by the frozen task evaluator. Offline; no model calls.",
        "all_native": metrics([dict(r) for r in native])[0],
        "ba_native": metrics([dict(r) for r in ba_native])[0],
        "bg_native": metrics([dict(r) for r in native if r["task"].startswith("BG-")])[0],
        "structured": metrics([dict(r) for r in rows if r["condition"] == "FULL_END_STRUCTURED"])[0],
        "per_run_native": {},
        "c0_only_native": metrics([dict(r) for r in native if r["candidate"] == "C0"])[0],
        "revisions_only_native": metrics([dict(r) for r in native if r["candidate"] != "C0"])[0],
    }
    for run in sorted({r["run"] for r in native}):
        out["per_run_native"][RUN_LABELS.get(run, run)] = metrics([dict(r) for r in native if r["run"] == run])[0]
    with open(os.path.join(OUT, "candidates.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, indent=1)
    print(len(rows), "drafts;", Counter(r["condition"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1])
