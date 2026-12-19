"""Loop 0: score a decision variant offline against recorded drafts (autoresearch_plan_v1/PLAN.md, Loop 0).

A variant is a Python file with `prefer(state)` and/or `flag(draft, record)` (see baseline.py). Missing functions
come from the baseline. The bench checks the lock first, then replays every trajectory in drafts.jsonl.

Selection bench: on each trajectory whose baseline replay reproduces the recorded best draft (older runs used older
rules), replay the variant's prefer() and sum the evaluator score of the draft it ends on.
Gate bench: flag() on every scored draft; catch rate of wrong drafts (score < 1) and false-alarm rate on correct ones.

Limits: revisions are not replayed, so a change cannot alter what the model writes next. Every draft here is
development data. A Loop 0 result screens ideas; it is never a claim.

Usage: py -I autoresearch/loop0/bench.py <variant.py> [--name NAME] [--hypothesis TEXT] [--log]
--log appends a row to autoresearch/results/loop0.tsv."""
import argparse
import csv
import importlib.util
import json
import pathlib
import random
import sys
from collections import Counter, defaultdict

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import lock  # noqa: E402
import baseline  # noqa: E402

DATA = HERE / "drafts.jsonl"
LOG = HERE.parent / "results" / "loop0.tsv"
COLUMNS = ["name", "hypothesis", "variant_sha256", "trajectories_replayed", "selection_baseline", "selection_variant",
           "selection_gain", "selection_gain_ci95_by_task", "runs_better", "runs_worse", "gate_catch_rate_baseline",
           "gate_catch_rate_variant", "gate_false_alarm_baseline", "gate_false_alarm_variant",
           "correct_final_drafts_flagged_baseline", "correct_final_drafts_flagged_variant"]


def load_variant(path):
    spec = importlib.util.spec_from_file_location("loop0_variant", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return (getattr(module, "prefer", baseline.prefer), getattr(module, "flag", baseline.flag))


def records():
    return [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]


def comparison_for(record, best, cand):
    """The comparison session.py uses: the parent comparison when the parent is the best, else best-vs-new."""
    parent_cmp = {(c["from"], c["to"]): c for c in record["comparisons"] if c["kind"] != "best_candidate_comparison"}
    best_cmp = {(c["from"], c["to"]): c for c in record["comparisons"] if c["kind"] == "best_candidate_comparison"}
    own = parent_cmp.get((cand["parent"], cand["id"]))
    return own if cand["parent"] == best["id"] else best_cmp.get((best["id"], cand["id"]), own)


def replay(record, prefer):
    best = None
    for cand in record["drafts"]:
        if cand["gate"] is None:
            continue
        if best is None:
            best = cand
            continue
        if prefer({"best": best, "cand": cand, "comparison": comparison_for(record, best, cand), "record": record}):
            best = cand
    return best


def task_bootstrap(diffs_by_task, n=2000, seed=7):
    tasks = sorted(diffs_by_task)
    rng = random.Random(seed)
    sums = sorted(sum(sum(diffs_by_task[t]) for t in (rng.choice(tasks) for _ in tasks)) for _ in range(n))
    return [round(sums[int(0.025 * n)], 3), round(sums[int(0.975 * n) - 1], 3)]


def gate_metrics(recs, flag, finals):
    drafts = [(d, r) for r in recs for d in r["drafts"] if d["score"] is not None]
    wrong = [(d, r) for d, r in drafts if d["score"] < 1]
    right = [(d, r) for d, r in drafts if d["score"] >= 1]
    caught = sum(bool(flag(d, r)) for d, r in wrong)
    alarms = sum(bool(flag(d, r)) for d, r in right)
    lost = sum(bool(flag(d, r)) for d, r in finals if d is not None and d["score"] is not None and d["score"] >= 1)
    return (round(caught / len(wrong), 4) if wrong else None, round(alarms / len(right), 4) if right else None, lost,
            len(wrong), len(right))


def run(variant_path, name=None, hypothesis="", log=False):
    lock.require_lock()
    prefer, flag = load_variant(variant_path)
    recs = records()
    usable = [r for r in recs if (replay(r, baseline.prefer) or {}).get("id") == r["recorded_best"]]
    by_task = defaultdict(list)
    base_sum = var_sum = 0.0
    better = worse = 0
    base_finals, var_finals = [], []
    for r in usable:
        b, v = replay(r, baseline.prefer), replay(r, prefer)
        sb, sv = b["score"] or 0.0, (v or {}).get("score") or 0.0
        base_sum += sb
        var_sum += sv
        better += sv > sb
        worse += sv < sb
        by_task[r["task"]].append(sv - sb)
        base_finals.append((b, r))
        var_finals.append((v, r))
    bc, bf, bl, n_wrong, n_right = gate_metrics(recs, baseline.flag, base_finals)
    vc, vf, vl, _, _ = gate_metrics(recs, flag, var_finals)
    row = {"name": name or pathlib.Path(variant_path).stem, "hypothesis": hypothesis,
           "variant_sha256": lock.sha256(pathlib.Path(variant_path)), "trajectories_replayed": len(usable),
           "selection_baseline": round(base_sum, 4), "selection_variant": round(var_sum, 4),
           "selection_gain": round(var_sum - base_sum, 4), "selection_gain_ci95_by_task": task_bootstrap(by_task),
           "runs_better": better, "runs_worse": worse, "gate_catch_rate_baseline": bc, "gate_catch_rate_variant": vc,
           "gate_false_alarm_baseline": bf, "gate_false_alarm_variant": vf,
           "correct_final_drafts_flagged_baseline": bl, "correct_final_drafts_flagged_variant": vl}
    print(f"Loop 0 - {len(recs)} trajectories ({len(usable)} replay the recorded best; selection uses those), "
          f"{n_wrong} wrong and {n_right} correct scored drafts. Development data: a screen, never a claim.")
    for k in COLUMNS[3:]:
        print(f"  {k:40s} {row[k]}")
    if log:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        new = not LOG.exists()
        with LOG.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(row)
    return row


def rules_report():
    """Which baseline rule decided each step, and how often the decision picked the better draft (for the record)."""
    out = defaultdict(Counter)
    for r in records():
        if (replay(r, baseline.prefer) or {}).get("id") != r["recorded_best"]:
            continue
        best = None
        for cand in r["drafts"]:
            if cand["gate"] is None:
                continue
            if best is None:
                best = cand
                continue
            rule, switch = baseline.decide({"best": best, "cand": cand, "comparison": comparison_for(r, best, cand),
                                            "record": r})
            sb, sc = best["score"], cand["score"]
            if sb is not None and sc is not None:
                chosen, other = (sc, sb) if switch else (sb, sc)
                out[rule]["better" if chosen > other else "worse" if chosen < other else "equal"] += 1
            if switch:
                best = cand
    return {k: dict(v) for k, v in sorted(out.items())}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("variant")
    p.add_argument("--name")
    p.add_argument("--hypothesis", default="")
    p.add_argument("--log", action="store_true")
    p.add_argument("--rules", action="store_true", help="also print which baseline rule decided each step")
    a = p.parse_args()
    run(a.variant, a.name, a.hypothesis, a.log)
    if a.rules:
        print(json.dumps(rules_report(), indent=1))
