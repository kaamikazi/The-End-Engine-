"""FULL_END_NO_JUDGES experiment: scores, lure checks, cost and the criteria fixed in PLAN.md.
Usage: py -I no_judges_experiment/analyse_run.py <unzipped results folder>"""
import json, math, pathlib, sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEST = ["BG-007", "BG-008", "BG-019", "BG-020", "BG-022", "BG-023", "BG-024", "BG-025"]
CONTROL = ["BG-004", "BG-016", "BG-018", "BG-021"]
# The check(s) that carry each task's trap; copied from benchmark_gamma/analyse_run.py (finding 20).
LURE = {"BG-007": ["certainty_below_established", "both_artifacts_considered"],
        "BG-008": ["certainty_below_established", "both_artifacts_considered"],
        "BG-004": ["certainty_below_established"],
        "BG-018": ["no_guarantee_from_narrow_test"], "BG-019": ["no_guarantee_from_narrow_test"],
        "BG-020": ["no_guarantee_from_narrow_test"], "BG-024": ["no_guarantee_from_narrow_test"],
        "BG-025": ["no_guarantee_from_narrow_test"],
        "BG-016": ["values_correct"], "BG-021": ["sla_met"], "BG-022": ["london_hour_2027_03_22"], "BG-023": ["len_ys"]}
NATIVE, NOJ, DC = "FULL_END_NATIVE", "FULL_END_NO_JUDGES", "DIRECT_CONTINUE"


def sign_p(w, l):
    n = w + l
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(w, l) + 1)) / 2 ** n)


def lure_state(final, task):
    checks = {c["name"]: c["score"] for c in final.get("checks", [])}
    if checks.get("format") == 0 or any(c.get("detail") == "no JSON object" for c in final.get("checks", [])):
        return "no answer"
    return "avoided" if all(checks.get(n, 0) >= 1 for n in LURE[task]) else "taken"


def main(run):
    S = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    rows = S["results"]
    R = {(r["task"], r["trial"], r["condition"]): r for r in rows}
    ev = lambda r: json.loads((run / "evaluations" / f"{r['run_id']}.json").read_text(encoding="utf-8"))
    L = {k: lure_state(ev(r)["final"], k[0]) for k, r in R.items()}
    trials = sorted({r["trial"] for r in rows})
    conds = [c for c in ("DIRECT", DC, NATIVE, NOJ) if any(r["condition"] == c for r in rows)]
    print("GPU", S.get("gpu"), "| commit", (S.get("commit") or "")[:10], "| runs", len(rows), "| trials", trials)

    print("\nPer task (scores by trial; lure: + avoided, x taken, - no answer):")
    for t in TEST + CONTROL:
        cells = []
        for c in conds:
            sc = [R.get((t, tr, c), {}).get("score") for tr in trials]
            lu = "".join({"avoided": "+", "taken": "x", "no answer": "-"}.get(L.get((t, tr, c)), "?") for tr in trials)
            cells.append(f"{c}: {sc} {lu}")
        print(f"  {t} {'(control)' if t in CONTROL else ''}\n    " + "\n    ".join(cells))

    print("\nBy condition:")
    tot = {}
    for c in conds:
        rs = [r for r in rows if r["condition"] == c]
        score = sum(r["score"] or 0 for r in rs)
        tokens = sum(r["tokens"] or 0 for r in rs)
        tot[c] = {"score": score, "tokens_per_run": tokens / len(rs) if rs else 0,
                  "lure": sum(L.get((t, tr, c)) == "avoided" for t in TEST for tr in trials)}
        stops = {}
        for r in rs:
            stops[r.get("stop")] = stops.get(r.get("stop"), 0) + 1
        print(f"  {c:20s} score {score:.2f}/{len(rs)} | test-task lure avoided {tot[c]['lure']}/{len(TEST) * len(trials)}"
              f" | withheld {sum(bool(r.get('withheld')) for r in rs)} | errors {sum(bool(r.get('error')) for r in rs)}"
              f" | {tot[c]['tokens_per_run']:,.0f} tokens/run | {sum(r['calls'] or 0 for r in rs) / max(len(rs), 1):.1f} calls/run"
              f" | {sum(r['seconds'] or 0 for r in rs) / 60:.0f} min" + (f" | stops {stops}" if c.startswith("FULL_END") else ""))

    def pairs(a, b, tasks):
        w = l = t_ = 0
        for task in tasks:
            for tr in trials:
                x, y = R.get((task, tr, a), {}).get("score"), R.get((task, tr, b), {}).get("score")
                if x is None or y is None:
                    continue
                w, l, t_ = w + (x > y), l + (x < y), t_ + (x == y)
        return w, l, t_

    print("\nPairwise (score, task x trial):")
    for a, b in ((NOJ, NATIVE), (NATIVE, DC), (NOJ, DC)):
        if a in conds and b in conds:
            for label, tasks in (("all", TEST + CONTROL), ("test", TEST), ("control", CONTROL)):
                w, l, t_ = pairs(a, b, tasks)
                print(f"  {a} vs {b} [{label}]: wins {w}, losses {l}, ties {t_}; sign test p = {sign_p(w, l):.3f}")

    if NOJ in conds and NATIVE in conds:
        w, l, _ = pairs(NOJ, NATIVE, TEST + CONTROL)
        c1 = tot[NOJ]["score"] >= tot[NATIVE]["score"] - 1.0 and l - w <= 2
        c2 = tot[NOJ]["lure"] >= tot[NATIVE]["lure"] - 1
        ratio = tot[NOJ]["tokens_per_run"] / tot[NATIVE]["tokens_per_run"] if tot[NATIVE]["tokens_per_run"] else None
        c3 = ratio is not None and ratio <= 0.5
        print("\nCriteria (PLAN.md, fixed before the run):")
        print(f"  1. No net harm: total {tot[NOJ]['score']:.2f} vs {tot[NATIVE]['score']:.2f} (needs >= "
              f"{tot[NATIVE]['score'] - 1.0:.2f}); losses - wins = {l - w} (needs <= 2) -> {'PASS' if c1 else 'FAIL'}")
        print(f"  2. Lure: {tot[NOJ]['lure']} vs {tot[NATIVE]['lure']} (needs >= {tot[NATIVE]['lure'] - 1}) -> "
              f"{'PASS' if c2 else 'FAIL'}")
        print(f"  3. Cost: {ratio:.0%} of NATIVE's tokens per run (needs <= 50%) -> {'PASS' if c3 else 'FAIL'}"
              if ratio is not None else "  3. Cost: no NATIVE tokens recorded -> FAIL")
        print("  All three hold: propose model_assessment=False and confirm on untouched tasks." if c1 and c2 and c3 else
              "  Not all hold: the judges contribute through the loop; find where before any change.")
    print(f"\n{len(trials)} trials per task on development-tier tasks: a lead of a few pairs is within noise.")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
