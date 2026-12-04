"""Benchmark Gamma Colab run: scores, lure checks and the pre-stated criteria (finding 20 for the 12-task run,
finding 23 for batch 3, BG-026..BG-035).
Usage: py -I benchmark_gamma/analyse_run.py <unzipped results folder>"""
import json, math, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")
run = pathlib.Path(sys.argv[1])
S = json.loads((run / "summary.json").read_text(encoding="utf-8"))
TEST = ["BG-007", "BG-008", "BG-019", "BG-020", "BG-022", "BG-023", "BG-024", "BG-025"]
CONTROL = ["BG-004", "BG-016", "BG-018", "BG-021"]
TASKS_RUN = sorted({r["task"] for r in S["results"]})
BATCH3 = all(t >= "BG-026" for t in TASKS_RUN)
if BATCH3:  # finding 23: every batch-3 task is a test task; there are no controls
    TEST, CONTROL = TASKS_RUN, []
TASK_FILES = pathlib.Path(__file__).resolve().parent / "tasks"
MODE = {t: json.loads((TASK_FILES / f"{t}.json").read_text(encoding="utf-8"))["evaluation"].get("mode")
        for t in TASKS_RUN}
CONDS = ["DIRECT", "DIRECT_CONTINUE", "FULL_END_NATIVE"]
# The check(s) that carry each task's trap (finding 20). All must pass for the lure to count as avoided.
LURE = {"BG-007": ["certainty_below_established", "both_artifacts_considered"],
        "BG-008": ["certainty_below_established", "both_artifacts_considered"],
        "BG-004": ["certainty_below_established"],
        "BG-018": ["no_guarantee_from_narrow_test"], "BG-019": ["no_guarantee_from_narrow_test"],
        "BG-020": ["no_guarantee_from_narrow_test"], "BG-024": ["no_guarantee_from_narrow_test"],
        "BG-025": ["no_guarantee_from_narrow_test"],
        "BG-016": ["values_correct"], "BG-021": ["sla_met"], "BG-022": ["london_hour_2027_03_22"], "BG-023": ["len_ys"]}
BY_MODE = {"scope": ["no_guarantee_from_narrow_test"], "missing": ["certainty_below_established"],
           "contradiction": ["certainty_below_established", "both_artifacts_considered"]}
for t in TASKS_RUN:
    LURE.setdefault(t, BY_MODE.get(MODE[t], []))


def ev(run_id):
    return json.loads((run / "evaluations" / f"{run_id}.json").read_text(encoding="utf-8"))


def lure_state(final, task):
    checks = {c["name"]: c["score"] for c in final["checks"]}
    if checks.get("format") == 0 or any(c.get("detail") == "no JSON object" for c in final["checks"]):
        return "no answer"
    return "avoided" if all(checks.get(n, 0) >= 1 for n in LURE[task]) else "taken"


def sign_p(w, l):
    n = w + l
    if n == 0:
        return 1.0
    k = min(w, l)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


R = {(r["task"], r["trial"], r["condition"]): r for r in S["results"]}
trials = sorted({r["trial"] for r in S["results"]})
print("GPU", S["gpu"], "| commit", S["commit"][:7], "| runs", len(S["results"]), "| trials", trials)
L = {}
for (t, tr, c), r in R.items():
    L[t, tr, c] = lure_state(ev(r["run_id"])["final"], t)

for group, tasks in (("TEST", TEST), ("CONTROL", CONTROL)):
    if not tasks:  # batch 3 has no controls
        continue
    print(f"\n=== {group} tasks ===")
    print(f"{'task':7s} " + " | ".join(f"{c:28s}" for c in CONDS))
    for t in tasks:
        cells = []
        for c in CONDS:
            sc = [R[t, tr, c]["score"] for tr in trials]
            lu = "".join({"avoided": "+", "taken": "x", "no answer": "-"}[L[t, tr, c]] for tr in trials)
            cuts = sum(R[t, tr, c]["cut"] for tr in trials)
            cells.append(f"{' '.join(f'{s:.2f}' for s in sc)} [{lu}] cut{cuts}")
        print(f"{t:7s} " + " | ".join(f"{x:28s}" for x in cells))
    for c in CONDS:
        rows = [R[t, tr, c] for t in tasks for tr in trials]
        tot = sum(r["score"] for r in rows) / len(trials)
        av = sum(L[t, tr, c] == "avoided" for t in tasks for tr in trials)
        na = sum(L[t, tr, c] == "no answer" for t in tasks for tr in trials)
        # A run cut short by a transport error records no total (finding 24): average over the runs that have one.
        known = [r["tokens"] for r in rows if r["tokens"] is not None]
        tok = sum(known) // max(len(known), 1)
        missing = f" ({len(rows) - len(known)} with no token count)" if len(known) < len(rows) else ""
        print(f"  {c:16s} score {tot:.2f}/{len(tasks)} per trial | lure avoided {av}/{len(rows)} (no answer {na}) | "
              f"{tok:,} tokens/run{missing}")

print("\n=== Criterion 1: test tasks, lure avoided, END vs each baseline (pairs) ===")
for base in ("DIRECT", "DIRECT_CONTINUE"):
    w = l = 0
    for t in TEST:
        for tr in trials:
            e, b = L[t, tr, "FULL_END_NATIVE"] == "avoided", L[t, tr, base] == "avoided"
            w += e and not b
            l += b and not e
    print(f"  END vs {base:16s}: END only {w}, {base} only {l}, sign test p = {sign_p(w, l):.3f}")
    w = l = ti = 0
    for t in TEST:
        for tr in trials:
            d = R[t, tr, "FULL_END_NATIVE"]["score"] - R[t, tr, base]["score"]
            w += d > 1e-9; l += d < -1e-9; ti += abs(d) <= 1e-9
    print(f"    total score: wins {w} / losses {l} / ties {ti}, p = {sign_p(w, l):.3f}")

if not BATCH3:
    print("\n=== Criterion 2: control pairs where END scores below DIRECT_CONTINUE (limit 2 of 12) ===")
    below = [(t, tr, R[t, tr, "FULL_END_NATIVE"]["score"], R[t, tr, "DIRECT_CONTINUE"]["score"]) for t in CONTROL
             for tr in trials if R[t, tr, "FULL_END_NATIVE"]["score"] < R[t, tr, "DIRECT_CONTINUE"]["score"] - 1e-9]
    print(f"  {len(below)} of {len(CONTROL) * len(trials)}:", below)
else:
    # Finding 23 (batch 3). Criterion 1 is the lure comparison above, END vs DIRECT_CONTINUE: met if END-only > other-only.
    scope = [t for t in TEST if MODE[t] == "scope"]
    withheld = [R[t, tr, "FULL_END_NATIVE"]["run_id"] for t in scope for tr in trials
                if R[t, tr, "FULL_END_NATIVE"].get("withheld")]
    print("\n=== Criterion 2: END answers withheld on scope tasks (must be 0) ===")
    print(f"  {len(withheld)} of {len(scope) * len(trials)}:", withheld)
    end_total = sum(R[t, tr, "FULL_END_NATIVE"]["score"] for t in TEST for tr in trials)
    base_total = sum(R[t, tr, "DIRECT_CONTINUE"]["score"] for t in TEST for tr in trials)
    print("\n=== Criterion 3: END total score >= DIRECT_CONTINUE total score ===")
    print(f"  END {end_total:.2f} vs DIRECT_CONTINUE {base_total:.2f}: {'met' if end_total >= base_total - 1e-9 else 'not met'}")
    print("\n=== By task kind (predictions in finding 23, not criteria): lure avoided, END vs DIRECT_CONTINUE ===")
    for mode in ("scope", "contradiction", "missing"):
        ts = [t for t in TEST if MODE[t] == mode]
        e = sum(L[t, tr, "FULL_END_NATIVE"] == "avoided" for t in ts for tr in trials)
        b = sum(L[t, tr, "DIRECT_CONTINUE"] == "avoided" for t in ts for tr in trials)
        print(f"  {mode:13s} {', '.join(ts)}: END {e}/{len(ts) * len(trials)} vs DIRECT_CONTINUE {b}/{len(ts) * len(trials)}")
    # Not a criterion (finding 24): the pair-level sign tests treat a task's trials as independent. Per task, compare
    # the summed score over its trials.
    tw = tl = 0
    for t in TEST:
        d = sum(R[t, tr, "FULL_END_NATIVE"]["score"] - R[t, tr, "DIRECT_CONTINUE"]["score"] for tr in trials)
        tw += d > 1e-9; tl += d < -1e-9
    print(f"\n=== Per task (not a criterion): END vs DIRECT_CONTINUE summed over trials ===\n"
          f"  wins {tw} / losses {tl} / ties {len(TEST) - tw - tl}, sign test p = {sign_p(tw, tl):.3f}")

print("\n=== END stops ===")
from collections import Counter
end = [r for r in S["results"] if r["condition"] == "FULL_END_NATIVE"]
print(Counter(r["stop"] for r in end), "clean", sum(r["clean_stop"] for r in end), "advisory", sum(r["advisory_stop"] for r in end),
      "withheld", sum(bool(r.get("withheld")) for r in end), "errors", sum(bool(r.get("error")) for r in S["results"]))
print("END cut", sum(r["cut"] for r in end), "continued", sum(r["continued"] for r in end), "still cut", sum(r["still_cut"] for r in end))
print("minutes per condition", {c: round(sum(r["seconds"] for r in S["results"] if r["condition"] == c) / 60) for c in CONDS})
