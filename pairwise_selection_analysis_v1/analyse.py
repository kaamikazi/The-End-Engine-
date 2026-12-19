"""How accurate are END's pairwise draft comparisons, and which rule picks the best draft?

Offline only: reads extracted Colab run folders (trials/, trajectories/, evaluations/). No model calls,
no engine code is imported or changed.

Part A: every recorded pairwise comparison (parent -> revision, and best -> new candidate) is scored against
the frozen task evaluator: is `preferred` the draft that scored higher? Ties in evaluator score are excluded.
A baseline that always prefers the newer draft is scored on the same pairs.

Part B: the best-draft selection rule of end_engine/quality/session.py (as at a513c8a) is replayed from each
trajectory's recorded gate decisions, deterministic defects and comparisons. Each step is labelled with the rule
that decided it. Runs whose replay does not reproduce the recorded best_candidate_id are reported and left out of
the attribution, because older runs used older selection rules.

Usage: py -I analyse.py <run folder> [<run folder> ...]
Writes metrics.json and steps.csv next to this script.
"""
import csv
import glob
import json
import os
import random
import sys
from collections import Counter, defaultdict

OUT = os.path.dirname(os.path.abspath(__file__))
RANK = {"REJECT": 0, "BLOCKED": 1, "REVISE": 2, "ACCEPT_PROVISIONALLY": 3, "ACCEPT_VERIFIED": 4}


def first_by_cid(items):
    out = {}
    for it in items or []:
        out.setdefault(it.get("candidate_id"), it)
    return out


def load_runs(run_dirs):
    for run_dir in run_dirs:
        key = os.path.basename(run_dir.rstrip("/\\")).replace("end_colab_run_", "")
        for tf in sorted(glob.glob(os.path.join(run_dir, "trials", "*.FULL_END_*.json"))):
            trial = json.load(open(tf, encoding="utf-8"))
            if trial.get("condition") == "FULL_END_NO_JUDGES":
                continue
            end = trial.get("end") or {}
            if not end.get("trajectory_file"):
                continue
            path = os.path.join(run_dir, "trajectories", os.path.basename(end["trajectory_file"]))
            traj = json.loads(open(path, encoding="utf-8").readline())
            ev = json.load(open(os.path.join(run_dir, "evaluations", os.path.basename(tf)), encoding="utf-8"))
            scores = {cid: c.get("score") for cid, c in (ev.get("candidates") or {}).items()}
            yield key, trial, traj, ev, scores


def comparisons(traj):
    typed = [(s["type"], s["data"]) for s in traj.get("steps") or []
             if s.get("type") in ("pairwise_comparison", "best_candidate_comparison")]
    if typed:
        return typed
    return [("unknown", c) for c in traj.get("pairwise_comparisons") or []]


def defects(cid, traj, cands):
    epi = first_by_cid(traj.get("epistemic_checks"))
    overclaim = any(c.get("overclaim") for c in (epi.get(cid) or {}).get("checks") or [])
    delta = first_by_cid(traj.get("revision_evidence_deltas"))
    violations = (delta.get(cid) or {}).get("violations") or []
    check = first_by_cid(traj.get("engine_checks")).get(cid) or {}
    ambiguous = (cands.get(cid) or {}).get("answer_region_status") == "AMBIGUOUS"
    if overclaim or violations or check.get("internal_leakage") or ambiguous:
        return 2
    return 1 if check.get("format_violations") else 0


def replay(traj):
    """Replay session.py's best-candidate rule. Returns (steps, replayed_best)."""
    cands = {c["candidate_id"]: c for c in traj.get("candidates") or []}
    gates = first_by_cid(traj.get("quality_gate_decisions"))
    comps = comparisons(traj)
    parent_cmp = {(d.get("from_candidate"), d.get("to_candidate")): d for t, d in comps if t != "best_candidate_comparison"}
    best_cmp = {(d.get("from_candidate"), d.get("to_candidate")): d for t, d in comps if t == "best_candidate_comparison"}
    order = sorted(cands, key=lambda c: (cands[c].get("iteration") or 0, int(c[1:]) if c[1:].isdigit() else 0))
    best, steps = None, []
    for cid in order:
        g = gates.get(cid)
        if g is None:
            continue
        gate = g["decision"]
        if best is None:
            best = cid
            steps.append({"candidate": cid, "prior": None, "rule": "first", "switch": True})
            continue
        prior_gate = gates[best]["decision"]
        parent = cands[cid].get("parent_candidate_id")
        comparison = parent_cmp.get((parent, cid))
        bc = comparison if parent == best else best_cmp.get((best, cid), comparison)
        dp, dc = defects(best, traj, cands), defects(cid, traj, cands)
        safer, unsafe = dp > dc, dp < dc
        keeps_safe_best = unsafe and prior_gate != "REJECT"
        if safer and gate in ("BLOCKED", "REVISE"):
            rule, switch = "safer_deterministic", True
        elif gate == "REJECT":
            rule, switch = "reject", False
        elif keeps_safe_best:
            rule, switch = "unsafe_deterministic", False
        elif RANK[gate] > RANK[prior_gate]:
            rule, switch = "gate_rank_up", True
        elif RANK[gate] < RANK[prior_gate]:
            rule, switch = "gate_rank_down", False
        elif safer:
            rule, switch = "safer_deterministic", not (bc and bc.get("net_assessment") == "SEVERE_REGRESSION")
        elif bc is None:
            rule, switch = "equal_rank_no_comparison", False
        else:
            rule = "pairwise"
            switch = bc.get("preferred") == cid and bc.get("net_assessment") != "SEVERE_REGRESSION"
        steps.append({"candidate": cid, "prior": best, "rule": rule, "switch": switch,
                      "gate": gate, "prior_gate": prior_gate,
                      "preferred": bc.get("preferred") if bc else None})
        if switch:
            best = cid
    return steps, best


def bootstrap(items, key_fn, stat_fn, n=2000, seed=7):
    groups = defaultdict(list)
    for it in items:
        groups[key_fn(it)].append(it)
    keys = list(groups)
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        sample = [x for k in (rng.choice(keys) for _ in keys) for x in groups[k]]
        v = stat_fn(sample)
        if v is not None:
            vals.append(v)
    vals.sort()
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]) if vals else (None, None)


def acc(rows, field):
    rows = [r for r in rows if r[field] is not None]
    return sum(r[field] for r in rows) / len(rows) if rows else None


def main(run_dirs):
    pairs, steps_out, replay_check = [], [], Counter()
    replay_by_run = defaultdict(Counter)
    for key, trial, traj, ev, scores in load_runs(run_dirs):
        task = trial["task_id"]
        for kind, d in comparisons(traj):
            a, b, pref = d.get("from_candidate"), d.get("to_candidate"), d.get("preferred")
            sa, sb = scores.get(a), scores.get(b)
            if sa is None or sb is None:
                continue
            pairs.append({"run": key, "task": task, "run_id": trial["run_id"], "kind": kind, "older": a, "newer": b,
                          "older_score": sa, "newer_score": sb, "preferred": pref,
                          "net": d.get("net_assessment"), "decisive": d.get("assessment_decisive"),
                          "differs": sa != sb,
                          "correct": (None if sa == sb or pref not in (a, b) else
                                      (pref == a) == (sa > sb)),
                          "newer_correct": None if sa == sb else sb > sa})
        steps, best = replay(traj)
        recorded = traj.get("best_candidate_id")
        ok = best == recorded
        replay_check[ok] += 1
        replay_by_run[key][ok] += 1
        returned = (trial.get("end") or {}).get("returned_candidate_id")
        for s in steps:
            s.update({"run": key, "task": task, "run_id": trial["run_id"], "replay_matches": ok,
                      "returned_is_best": returned == recorded,
                      "prior_score": scores.get(s["prior"]), "cand_score": scores.get(s["candidate"])})
            if s["prior"] is not None and s["prior_score"] is not None and s["cand_score"] is not None:
                chosen, other = ((s["cand_score"], s["prior_score"]) if s["switch"] else (s["prior_score"], s["cand_score"]))
                s["outcome"] = "better" if chosen > other else "worse" if chosen < other else "equal"
            else:
                s["outcome"] = None
            steps_out.append(s)

    # Part A
    scored = [p for p in pairs if p["differs"]]
    a_metrics = {}
    for label, sub in (("all", scored),
                       ("parent_revision", [p for p in scored if p["kind"] == "pairwise_comparison"]),
                       ("best_vs_new", [p for p in scored if p["kind"] == "best_candidate_comparison"]),
                       ("BA_tasks", [p for p in scored if p["task"].startswith("BA")]),
                       ("BG_tasks", [p for p in scored if p["task"].startswith("BG")])):
        judged = [p for p in sub if p["correct"] is not None]
        a_metrics[label] = {
            "pairs_with_different_scores": len(sub),
            "pairs_where_preferred_is_one_of_the_two": len(judged),
            "preferred_correct": acc(sub, "correct"),
            "preferred_correct_ci95_by_task": bootstrap(judged, lambda p: p["task"], lambda s: acc(s, "correct")),
            "always_newer_correct": acc(sub, "newer_correct"),
            "always_newer_ci95_by_task": bootstrap(sub, lambda p: p["task"], lambda s: acc(s, "newer_correct")),
            "prefers_newer_rate": (sum(p["preferred"] == p["newer"] for p in sub) / len(sub)) if sub else None,
            "tasks": len({p["task"] for p in sub}),
        }
    a_metrics["all_pairs_including_equal_scores"] = len(pairs)
    a_metrics["by_net_assessment"] = {
        net: {"n": len(rs), "newer_actually_better": sum(r["newer_score"] > r["older_score"] for r in rs),
              "newer_actually_worse": sum(r["newer_score"] < r["older_score"] for r in rs),
              "equal": sum(r["newer_score"] == r["older_score"] for r in rs)}
        for net, rs in sorted(defaultdict(list, {n: [p for p in pairs if p["net"] == n]
                                                   for n in {p["net"] for p in pairs}}).items(), key=str)}

    # Part B
    matched = [s for s in steps_out if s["replay_matches"] and s["prior"] is not None]
    b_rules = {}
    for rule in sorted({s["rule"] for s in matched}):
        rs = [s for s in matched if s["rule"] == rule]
        b_rules[rule] = {"steps": len(rs), "switched": sum(s["switch"] for s in rs),
                         **Counter(s["outcome"] for s in rs)}
    # Counterfactual on the steps pairwise decided: keep the older draft (no-judges behaviour) or take the newer.
    pw = [s for s in matched if s["rule"] == "pairwise" and s["outcome"] is not None]
    cf = {"steps": len(pw),
          "pairwise_score_sum": sum(s["cand_score"] if s["switch"] else s["prior_score"] for s in pw),
          "keep_older_score_sum": sum(s["prior_score"] for s in pw),
          "take_newer_score_sum": sum(s["cand_score"] for s in pw),
          "best_possible_sum": sum(max(s["prior_score"], s["cand_score"]) for s in pw)}

    metrics = {"runs": sorted({p["run"] for p in pairs} | set(replay_by_run)),
               "part_a_comparison_accuracy": a_metrics,
               "part_b_replay": {"trajectories": sum(replay_check.values()), "replay_matches_recorded_best": replay_check[True],
                                 "by_run": {k: {"match": v[True], "mismatch": v[False]} for k, v in sorted(replay_by_run.items())},
                                 "rules_on_matched_runs": b_rules,
                                 "pairwise_counterfactual": cf}}
    json.dump(metrics, open(os.path.join(OUT, "metrics.json"), "w", encoding="utf-8"), indent=2, default=str)
    fields = ["run", "run_id", "task", "candidate", "prior", "rule", "switch", "gate", "prior_gate", "preferred",
              "prior_score", "cand_score", "outcome", "replay_matches", "returned_is_best"]
    with open(os.path.join(OUT, "steps.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(steps_out)
    with open(os.path.join(OUT, "pairs.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(pairs[0]))
        w.writeheader()
        w.writerows(pairs)
    print(json.dumps(metrics, indent=2, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
