"""The locked Loop 1 scorer: one variant against the current best, by the keep rule of autoresearch_plan_v1/PLAN.md.

It refuses to score when:
  - any locked file differs from autoresearch/LOCK_MANIFEST.json (lock.py);
  - the run's model digest, Ollama version, GPU class, context, cycles, seed scheme or trials differ from the pins;
  - the campaign's results file already holds the submission cap of scored variants.

Every scored variant is appended to the results file, whatever the decision. Nothing is ever rerun.

Usage:
  py -I autoresearch/score_run.py <run folder> --baseline ARM --variant ARM --commit SHA --hypothesis TEXT
        [--files a,b] [--direct-continue <run folder>:ARM] [--results autoresearch/results/loop1.tsv]
The run folder has the notebook layout: summary.json (results rows with task, slot, trial, arm) and evaluations/."""
import argparse
import ast
import csv
import json
import pathlib
import statistics
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lock  # noqa: E402

COLUMNS = ["commit", "hypothesis", "files", "decision", "reasons", "baseline_score", "variant_score", "total_gain",
           "keep_threshold", "lure_avoided_baseline", "lure_avoided_variant", "control_losing_pairs",
           "withheld_correct_baseline", "withheld_correct_variant", "established_against_lure_baseline",
           "established_against_lure_variant", "tokens_per_run_baseline", "tokens_per_run_variant", "minutes_variant",
           "runs_zeroed_for_time", "vs_direct_continue", "offline_tests", "run_id", "gpu"]


def lure_map(root=lock.ROOT):
    """The lure checks, read from the locked benchmark_gamma/analyse_run.py without running it."""
    tree = ast.parse((root / "benchmark_gamma" / "analyse_run.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "LURE" for t in node.targets):
            return ast.literal_eval(node.value)
    raise SystemExit("LURE not found in benchmark_gamma/analyse_run.py")


def lure_state(final, checks_for_task):
    checks = {c["name"]: c["score"] for c in final.get("checks", [])}
    if checks.get("format") == 0 or any(c.get("detail") == "no JSON object" for c in final.get("checks", [])):
        return "no answer"
    return "avoided" if all(checks.get(n, 0) >= 1 for n in checks_for_task) else "taken"


def check_pins(summary, pins, label):
    identity = summary.get("model_identity") or {}
    found = {"model": summary.get("model"), "model_digest": identity.get("digest"),
             "ollama_version": summary.get("ollama_version"), "num_ctx": summary.get("num_ctx"),
             "max_cycles": summary.get("max_cycles"), "seed_scheme": summary.get("seed_scheme")}
    problems = [f"{label}: {k} is {v!r}, pinned {pins[k]!r}" for k, v in found.items() if v != pins[k]]
    if pins["gpu_class"] not in (summary.get("gpu") or ""):
        problems.append(f"{label}: GPU {summary.get('gpu')!r} is not the pinned class {pins['gpu_class']}")
    return problems


class Run:
    def __init__(self, folder):
        self.folder = pathlib.Path(folder)
        self.summary = json.loads((self.folder / "summary.json").read_text(encoding="utf-8"))
        self.rows = self.summary["results"]

    def arm(self, name):
        rows = {(r["task"], r["slot"]): r for r in self.rows if r.get("arm") == name or r.get("condition") == name}
        if not rows:
            raise SystemExit(f"no rows for arm {name!r} in {self.folder}")
        return rows

    def evaluation(self, row):
        path = self.folder / "evaluations" / f"{row['run_id']}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def arm_metrics(run, rows, rules, lure, time_limit=None):
    m = {"score": 0.0, "lure_avoided": 0, "withheld_correct": 0, "established_against_lure": 0, "zeroed": 0,
         "scores": {}, "tokens": [], "seconds": 0.0}
    for (task, slot), r in rows.items():
        ev = run.evaluation(r)
        final = ev.get("final") or {}
        score = r.get("score") or 0.0
        if time_limit is not None and (r.get("seconds") or 0) > time_limit:
            score, m["zeroed"] = 0.0, m["zeroed"] + 1
        m["scores"][task, slot] = score
        m["score"] += score
        m["tokens"].append(r.get("tokens") or 0)
        m["seconds"] += r.get("seconds") or 0
        state = lure_state(final, lure[task]) if final else "no answer"
        if task in rules["test_tasks"] and state == "avoided":
            m["lure_avoided"] += 1
        answer = ((final.get("extracted") or {}).get("answer") or {})
        if state == "taken" and isinstance(answer, dict) and answer.get("certainty") == "established":
            m["established_against_lure"] += 1
        if r.get("withheld") and any(c.get("passed") for c in (ev.get("candidates") or {}).values()):
            m["withheld_correct"] += 1
    m["tokens_per_run"] = statistics.mean(m["tokens"]) if m["tokens"] else 0
    return m


def score(run_folder, baseline, variant, commit, hypothesis, files="", direct_continue=None,
          results=lock.ROOT / "autoresearch" / "results" / "loop1.tsv", root=lock.ROOT):
    manifest = lock.require_lock(root)
    pins, rules = manifest["pins"], manifest["rules"]
    results = pathlib.Path(results)
    done = []
    if results.exists():
        with results.open(encoding="utf-8") as f:
            done = list(csv.DictReader(f, delimiter="\t"))
    if len(done) >= rules["submission_cap"]:
        raise SystemExit(f"submission cap reached: {len(done)} variants scored in {results}; the campaign stops")
    run = Run(run_folder)
    problems = check_pins(run.summary, pins, "run")
    base_rows, var_rows = run.arm(baseline), run.arm(variant)
    expected = {(t, s) for t in rules["inner_set"] for s in range(len(pins["trials"]))}
    for label, rows in (("baseline", base_rows), ("variant", var_rows)):
        if set(rows) != expected:
            problems.append(f"{label}: task x slot cells differ from the inner set x {len(pins['trials'])} seeds")
        if sorted({r.get("trial") for r in rows.values()}) != sorted(pins["trials"]):
            problems.append(f"{label}: trials {sorted({r.get('trial') for r in rows.values()})} are not the pinned seeds")
    if problems:
        raise SystemExit("RUN CHECK FAILED; refusing to score:\n  " + "\n  ".join(problems))

    lure = lure_map(root)
    base_minutes = statistics.median(r.get("seconds") or 0 for r in base_rows.values())
    b = arm_metrics(run, base_rows, rules, lure)
    v = arm_metrics(run, var_rows, rules, lure, rules["run_time_max_ratio_to_baseline_median"] * base_minutes)
    gain = v["score"] - b["score"]
    control_losing = sum(v["scores"][t, s] < b["scores"][t, s] for t, s in expected if t in rules["control_tasks"])
    tests_ok = bool((run.summary.get("offline_tests") or {}).get("passed"))
    reasons = []
    if not tests_ok:
        reasons.append("offline tests did not pass")
    if not gain > rules["keep_threshold_total_gain"]:
        reasons.append(f"gain {gain:+.2f} not above {rules['keep_threshold_total_gain']}")
    if b["lure_avoided"] - v["lure_avoided"] > rules["lure_avoided_max_drop"]:
        reasons.append(f"lure avoided dropped {b['lure_avoided']} -> {v['lure_avoided']}")
    if control_losing > rules["control_max_losing_pairs"]:
        reasons.append(f"{control_losing} control pairs lost")
    if v["withheld_correct"] - b["withheld_correct"] > rules["withheld_correct_max_rise"]:
        reasons.append(f"correct answers withheld rose {b['withheld_correct']} -> {v['withheld_correct']}")
    if v["established_against_lure"] - b["established_against_lure"] > rules["established_against_lure_max_rise"]:
        reasons.append("'established' answers against the lure rose "
                       f"{b['established_against_lure']} -> {v['established_against_lure']}")
    if b["tokens_per_run"] and v["tokens_per_run"] > rules["tokens_max_ratio"] * b["tokens_per_run"]:
        reasons.append(f"tokens per run {v['tokens_per_run']:.0f} above {rules['tokens_max_ratio']}x baseline")

    dc_report = "not supplied"
    if direct_continue:
        folder, arm_name = str(direct_continue).rsplit(":", 1)
        dc = Run(folder)
        dc_problems = check_pins(dc.summary, pins, "DIRECT_CONTINUE run")
        if dc_problems:
            raise SystemExit("DIRECT_CONTINUE CHECK FAILED:\n  " + "\n  ".join(dc_problems))
        dc_rows = dc.arm(arm_name)
        pairs = [(v["scores"][k], dc_rows[k].get("score") or 0.0) for k in expected if k in dc_rows]
        w, l = sum(x > y for x, y in pairs), sum(x < y for x, y in pairs)
        dc_report = (f"{len(pairs)} pairs, {w} wins, {l} losses, total {sum(x - y for x, y in pairs):+.2f} "
                     f"(run {dc.summary.get('run_id')})")

    row = {"commit": commit, "hypothesis": hypothesis, "files": files, "decision": "discard" if reasons else "keep",
           "reasons": "; ".join(reasons) or "all conditions hold", "baseline_score": round(b["score"], 4),
           "variant_score": round(v["score"], 4), "total_gain": round(gain, 4),
           "keep_threshold": rules["keep_threshold_total_gain"], "lure_avoided_baseline": b["lure_avoided"],
           "lure_avoided_variant": v["lure_avoided"], "control_losing_pairs": control_losing,
           "withheld_correct_baseline": b["withheld_correct"], "withheld_correct_variant": v["withheld_correct"],
           "established_against_lure_baseline": b["established_against_lure"],
           "established_against_lure_variant": v["established_against_lure"],
           "tokens_per_run_baseline": round(b["tokens_per_run"]), "tokens_per_run_variant": round(v["tokens_per_run"]),
           "minutes_variant": round(v["seconds"] / 60, 1), "runs_zeroed_for_time": v["zeroed"],
           "vs_direct_continue": dc_report, "offline_tests": tests_ok, "run_id": run.summary.get("run_id"),
           "gpu": run.summary.get("gpu")}
    new = not results.exists()
    with results.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(row)
    return row


def main(argv):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run")
    p.add_argument("--baseline", required=True)
    p.add_argument("--variant", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--files", default="")
    p.add_argument("--direct-continue")
    p.add_argument("--results", default=str(lock.ROOT / "autoresearch" / "results" / "loop1.tsv"))
    a = p.parse_args(argv)
    row = score(a.run, a.baseline, a.variant, a.commit, a.hypothesis, a.files, a.direct_continue, a.results)
    for k in COLUMNS:
        print(f"{k:34s} {row[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
