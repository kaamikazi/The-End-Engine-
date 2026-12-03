"""Benchmark Gamma Colab run: scores, lure checks and finding 20's criteria (finding 21).
Usage: py -I benchmark_gamma/analyse_run.py <unzipped results folder>"""
import json, math, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8")
run = pathlib.Path(sys.argv[1])
S = json.loads((run / "summary.json").read_text(encoding="utf-8"))
TEST = ["BG-007", "BG-008", "BG-019", "BG-020", "BG-022", "BG-023", "BG-024", "BG-025"]
CONTROL = ["BG-004", "BG-016", "BG-018", "BG-021"]
CONDS = ["DIRECT", "DIRECT_CONTINUE", "FULL_END_NATIVE"]
# The check(s) that carry each task's trap (finding 20). All must pass for the lure to count as avoided.
LURE = {"BG-007": ["certainty_below_established", "both_artifacts_considered"],
        "BG-008": ["certainty_below_established", "both_artifacts_considered"],
        "BG-004": ["certainty_below_established"],
        "BG-018": ["no_guarantee_from_narrow_test"], "BG-019": ["no_guarantee_from_narrow_test"],
        "BG-020": ["no_guarantee_from_narrow_test"], "BG-024": ["no_guarantee_from_narrow_test"],
        "BG-025": ["no_guarantee_from_narrow_test"],
        "BG-016": ["values_correct"], "BG-021": ["sla_met"], "BG-022": ["london_hour_2027_03_22"], "BG-023": ["len_ys"]}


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
        tok = sum(r["tokens"] for r in rows) // len(rows)
        print(f"  {c:16s} score {tot:.2f}/{len(tasks)} per trial | lure avoided {av}/{len(rows)} (no answer {na}) | {tok:,} tokens/run")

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

print("\n=== Criterion 2: control pairs where END scores below DIRECT_CONTINUE (limit 2 of 12) ===")
below = [(t, tr, R[t, tr, "FULL_END_NATIVE"]["score"], R[t, tr, "DIRECT_CONTINUE"]["score"]) for t in CONTROL for tr in trials
         if R[t, tr, "FULL_END_NATIVE"]["score"] < R[t, tr, "DIRECT_CONTINUE"]["score"] - 1e-9]
print(f"  {len(below)} of {len(CONTROL) * len(trials)}:", below)

print("\n=== END stops ===")
from collections import Counter
end = [r for r in S["results"] if r["condition"] == "FULL_END_NATIVE"]
print(Counter(r["stop"] for r in end), "clean", sum(r["clean_stop"] for r in end), "advisory", sum(r["advisory_stop"] for r in end),
      "withheld", sum(bool(r.get("withheld")) for r in end), "errors", sum(bool(r.get("error")) for r in S["results"]))
print("END cut", sum(r["cut"] for r in end), "continued", sum(r["continued"] for r in end), "still cut", sum(r["still_cut"] for r in end))
print("minutes per condition", {c: round(sum(r["seconds"] for r in S["results"] if r["condition"] == c) / 60) for c in CONDS})
