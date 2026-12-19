"""Build Loop 0's dataset from extracted Colab run folders: one JSON line per FULL_END trajectory.

Each line holds, per draft, what END's decisions saw (gate decision and reasons, deterministic defects, recorded
pairwise comparisons) and what the frozen evaluator gave it (score, passed). Draft text is not stored.
NO_JUDGES trajectories are left out: they have no gate rank tie-break to replay.

Usage: py -I autoresearch/loop0/export.py <out.jsonl> <run folder> [<run folder> ...]"""
import glob
import json
import os
import sys


def first_by_cid(items):
    out = {}
    for it in items or []:
        out.setdefault(it.get("candidate_id"), it)
    return out


def comparisons(traj):
    typed = [(s["type"], s["data"]) for s in traj.get("steps") or []
             if s.get("type") in ("pairwise_comparison", "best_candidate_comparison")]
    if typed:
        return typed
    return [("pairwise_comparison", c) for c in traj.get("pairwise_comparisons") or []]


def defect_flags(cid, traj, cands):
    epi = first_by_cid(traj.get("epistemic_checks"))
    delta = first_by_cid(traj.get("revision_evidence_deltas"))
    check = first_by_cid(traj.get("engine_checks")).get(cid) or {}
    return {"overclaim": any(c.get("overclaim") for c in (epi.get(cid) or {}).get("checks") or []),
            "reference_violation": bool((delta.get(cid) or {}).get("violations")),
            "leakage": bool(check.get("internal_leakage")),
            "ambiguous_region": (cands.get(cid) or {}).get("answer_region_status") == "AMBIGUOUS",
            "format_violation": bool(check.get("format_violations"))}


def trajectories(run_dir):
    key = os.path.basename(run_dir.rstrip("/\\")).replace("end_colab_run_", "")
    for tf in sorted(glob.glob(os.path.join(run_dir, "trials", "*.json"))):
        trial = json.load(open(tf, encoding="utf-8"))
        condition = trial.get("condition") or ""
        end = trial.get("end") or {}
        if not condition.startswith("FULL_END") or condition == "FULL_END_NO_JUDGES" or not end.get("trajectory_file"):
            continue
        traj = json.loads(open(os.path.join(run_dir, "trajectories", os.path.basename(end["trajectory_file"])),
                               encoding="utf-8").readline())
        ev = json.load(open(os.path.join(run_dir, "evaluations", os.path.basename(tf)), encoding="utf-8"))
        evs = ev.get("candidates") or {}
        cands = {c["candidate_id"]: c for c in traj.get("candidates") or []}
        gates = first_by_cid(traj.get("quality_gate_decisions"))
        order = sorted(cands, key=lambda c: (cands[c].get("iteration") or 0, int(c[1:]) if c[1:].isdigit() else 0))
        drafts = []
        for cid in order:
            g = gates.get(cid)
            drafts.append({"id": cid, "parent": cands[cid].get("parent_candidate_id"),
                           "iteration": cands[cid].get("iteration"),
                           "gate": g["decision"] if g else None, "gate_reasons": (g or {}).get("reasons") or [],
                           "defects": defect_flags(cid, traj, cands),
                           "score": (evs.get(cid) or {}).get("score"), "passed": (evs.get(cid) or {}).get("passed")})
        yield {"run": key, "run_id": trial["run_id"], "task": trial["task_id"], "condition": condition,
               "recorded_best": traj.get("best_candidate_id"), "returned": end.get("returned_candidate_id"),
               "withheld": bool(end) and not trial.get("answer"), "final_score": (ev.get("final") or {}).get("score"),
               "drafts": drafts,
               "comparisons": [{"kind": kind, "from": d.get("from_candidate"), "to": d.get("to_candidate"),
                                "preferred": d.get("preferred"), "net": d.get("net_assessment"),
                                "decisive": d.get("assessment_decisive")} for kind, d in comparisons(traj)]}


def main(out, run_dirs):
    n = 0
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        for run_dir in run_dirs:
            for record in trajectories(run_dir):
                f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                n += 1
    print(f"{n} trajectories from {len(run_dirs)} runs -> {out}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2:])
