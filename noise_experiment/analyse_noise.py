"""Noise-floor experiment: pair differences, sign-flip thresholds, determinism checks and the rule fixed in PLAN.md.
Usage: py -I noise_experiment/analyse_noise.py <unzipped results folder>
Writes noise_metrics.json into that folder."""
import itertools, json, math, pathlib, statistics, sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

TEST = ["BG-007", "BG-008", "BG-019", "BG-020", "BG-022", "BG-023", "BG-024", "BG-025"]
CONTROL = ["BG-004", "BG-016", "BG-018", "BG-021"]
# The check(s) that carry each task's trap; the same as benchmark_gamma/analyse_run.py and no_judges_experiment.
LURE = {"BG-007": ["certainty_below_established", "both_artifacts_considered"],
        "BG-008": ["certainty_below_established", "both_artifacts_considered"],
        "BG-004": ["certainty_below_established"],
        "BG-018": ["no_guarantee_from_narrow_test"], "BG-019": ["no_guarantee_from_narrow_test"],
        "BG-020": ["no_guarantee_from_narrow_test"], "BG-024": ["no_guarantee_from_narrow_test"],
        "BG-025": ["no_guarantee_from_narrow_test"],
        "BG-016": ["values_correct"], "BG-021": ["sla_met"], "BG-022": ["london_hour_2027_03_22"], "BG-023": ["len_ys"]}
BASE, REPEAT, OTHER_SEEDS, NOJ = "NATIVE_A", "NATIVE_A_REPEAT", "NATIVE_B", "NO_JUDGES"


def sign_p(w, l):
    n = w + l
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(w, l) + 1)) / 2 ** n)


def lure_state(final, task):
    checks = {c["name"]: c["score"] for c in final.get("checks", [])}
    if checks.get("format") == 0 or any(c.get("detail") == "no JSON object" for c in final.get("checks", [])):
        return "no answer"
    return "avoided" if all(checks.get(n, 0) >= 1 for n in LURE[task]) else "taken"


def sign_flip_threshold(per_task, q=0.95):
    """95th percentile of |sum of s_t * d_t| over every assignment of s_t = +-1 (exact for up to 20 tasks)."""
    d = [v for v in per_task.values()]
    if not d:
        return None
    totals = sorted(abs(sum(s * x for s, x in zip(signs, d))) for signs in itertools.product((1, -1), repeat=len(d)))
    return totals[min(len(totals) - 1, math.ceil(q * len(totals)) - 1)]


def load(run):
    S = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    rows = S["results"]
    R = {(r["task"], r["slot"], r["arm"]): r for r in rows}
    cache = {}

    def trial(r):
        if r["run_id"] not in cache:
            p = run / "trials" / f"{r['run_id']}.json"
            cache[r["run_id"]] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        return cache[r["run_id"]]

    def evaluation(r):
        p = run / "evaluations" / f"{r['run_id']}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    def trajectory(r):
        f = ((trial(r).get("end") or {}).get("trajectory_file"))
        p = run / "trajectories" / pathlib.Path(f).name if f else None
        return json.loads(p.read_text(encoding="utf-8").splitlines()[0]) if p and p.exists() else {}
    return S, rows, R, trial, evaluation, trajectory


def first_critique(trial_record, traj):
    call = next((c for c in trial_record.get("calls", []) if c.get("purpose") == "critique"), None)
    response = next(((m.get("response") or {}).get("content") for m in traj.get("model_calls", [])
                     if (m.get("request") or {}).get("purpose") == "critique"), None)
    return call, response


def main(run):
    S, rows, R, trial, evaluation, trajectory = load(run)
    tasks = [t for t in TEST + CONTROL if any(r["task"] == t for r in rows)]
    slots = sorted({r["slot"] for r in rows})
    arms = [a for a in (BASE, REPEAT, OTHER_SEEDS, NOJ) if any(r["arm"] == a for r in rows)]
    lure = {k: lure_state(evaluation(r).get("final", {}), k[0]) for k, r in R.items()}
    metrics = {"run_id": S.get("run_id"), "commit": S.get("commit"), "gpu": S.get("gpu"),
               "seed_scheme": S.get("seed_scheme"), "arms": {}, "comparisons": {}}
    print("GPU", S.get("gpu"), "| commit", (S.get("commit") or "")[:10], "| seed scheme", S.get("seed_scheme"),
          "| runs", len(rows), "| slots", slots)
    if S.get("seed_scheme") != "purpose":
        print("WARNING: this run did not use seed_scheme='purpose'; PLAN.md's rule assumes it.")

    print("\nPer task (scores by slot; lure: + avoided, x taken, - no answer):")
    for t in tasks:
        cells = []
        for a in arms:
            sc = [R.get((t, s, a), {}).get("score") for s in slots]
            lu = "".join({"avoided": "+", "taken": "x", "no answer": "-"}.get(lure.get((t, s, a)), "?") for s in slots)
            cells.append(f"{a}: {sc} {lu}")
        print(f"  {t} {'(control)' if t in CONTROL else ''}\n    " + "\n    ".join(cells))

    print("\nBy arm:")
    for a in arms:
        rs = [r for r in rows if r["arm"] == a]
        stops = {}
        for r in rs:
            stops[r.get("stop")] = stops.get(r.get("stop"), 0) + 1
        m = {"runs": len(rs), "score": round(sum(r["score"] or 0 for r in rs), 4),
             "missing_scores": sum(r["score"] is None for r in rs),
             "lure_avoided_test": sum(lure.get((t, s, a)) == "avoided" for t in TEST for s in slots),
             "tokens_per_run": round(sum(r["tokens"] or 0 for r in rs) / max(len(rs), 1)),
             "calls_per_run": round(sum(r["calls"] or 0 for r in rs) / max(len(rs), 1), 1),
             "minutes": round(sum(r["seconds"] or 0 for r in rs) / 60), "withheld": sum(bool(r.get("withheld")) for r in rs),
             "errors": sum(bool(r.get("error")) for r in rs), "stops": stops}
        metrics["arms"][a] = m
        print(f"  {a:16s} score {m['score']:.2f}/{len(rs)} | lure avoided {m['lure_avoided_test']}/{len(TEST) * len(slots)}"
              f" | withheld {m['withheld']} | errors {m['errors']} | missing {m['missing_scores']}"
              f" | {m['tokens_per_run']:,} tokens/run | {m['calls_per_run']} calls/run | {m['minutes']} min | stops {stops}")

    print("\nAgainst NATIVE_A (24 task x slot pairs when complete):")
    for a in arms[1:]:
        diffs, per_task = [], {}
        for t in tasks:
            for s in slots:
                x, y = R.get((t, s, a), {}).get("score"), R.get((t, s, BASE), {}).get("score")
                if x is None or y is None:
                    continue
                diffs.append(x - y)
                per_task[t] = per_task.get(t, 0) + (x - y)
        w, l = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
        c = {"pairs": len(diffs), "wins": w, "losses": l, "ties": len(diffs) - w - l, "sign_p": round(sign_p(w, l), 4),
             "total_difference": round(sum(diffs), 4),
             "pair_sd": round(statistics.pstdev(diffs), 4) if diffs else None,
             "per_task_difference": {k: round(v, 4) for k, v in per_task.items()}}
        if a in (REPEAT, OTHER_SEEDS):
            c["threshold_95"] = round(sign_flip_threshold(per_task), 4)
        metrics["comparisons"][a] = c
        print(f"  {a:16s} differing pairs {w + l}/{len(diffs)} (wins {w}, losses {l}), total {c['total_difference']:+.2f},"
              f" sign test p = {c['sign_p']:.3f}, pair SD {c['pair_sd']}"
              + (f", sign-flip 95% threshold {c['threshold_95']:.2f}" if "threshold_95" in c else ""))

    if REPEAT in arms:
        same_text = same_score = n = scored = 0
        for t in tasks:
            for s in slots:
                a, b = R.get((t, s, BASE)), R.get((t, s, REPEAT))
                if not a or not b:
                    continue
                ca = (trajectory(a).get("candidates") or [{}])[0].get("content")
                cb = (trajectory(b).get("candidates") or [{}])[0].get("content")
                sa = ((evaluation(a).get("candidates") or {}).get("C0") or {}).get("score")
                sb = ((evaluation(b).get("candidates") or {}).get("C0") or {}).get("score")
                n += 1
                same_text += ca is not None and ca == cb
                if sa is not None and sb is not None:
                    scored += 1
                    same_score += sa == sb
        metrics["determinism_rerun"] = {"pairs": n, "c0_text_identical": same_text, "pairs_with_c0_scores": scored,
                                        "c0_score_equal": same_score}
        print(f"\nRerun determinism (NATIVE_A vs NATIVE_A_REPEAT): C0 text identical in {same_text}/{n} pairs,"
              f" C0 score equal in {same_score}/{scored} pairs with both C0 scores.")
    if NOJ in arms:
        same_key = same_resp = n = 0
        for t in tasks:
            for s in slots:
                a, b = R.get((t, s, BASE)), R.get((t, s, NOJ))
                if not a or not b:
                    continue
                (ca, ra), (cb, rb) = first_critique(trial(a), trajectory(a)), first_critique(trial(b), trajectory(b))
                if ca is None or cb is None:
                    continue
                n += 1
                same_key += ca.get("seed_key") == cb.get("seed_key") and ca.get("seed") == cb.get("seed")
                same_resp += ra is not None and ra == rb
        metrics["determinism_first_critique"] = {"pairs_with_a_critique_in_both": n, "same_seed": same_key,
                                                 "response_identical": same_resp}
        print(f"First critique (NATIVE_A vs NO_JUDGES): same seed key and seed in {same_key}/{n} pairs,"
              f" response identical in {same_resp}/{n}.")

    t_diff = metrics["comparisons"].get(OTHER_SEEDS, {}).get("threshold_95")
    t_same = metrics["comparisons"].get(REPEAT, {}).get("threshold_95")
    print("\nFixed in PLAN.md:")
    print(f"  Keep threshold for autoresearch on these tasks x {len(slots)} seeds: T_diff = {t_diff}"
          f" (T_same = {t_same}, reported only).")
    if NOJ in arms and t_diff is not None:
        d = metrics["arms"][BASE]["score"] - metrics["arms"][NOJ]["score"]
        if d > t_diff:
            verdict = "D > T_diff: the judges add score beyond seed noise on these tasks. Keep model_assessment=True; locate the effect."
        elif d < -t_diff:
            verdict = "D < -T_diff: NO_JUDGES scores higher beyond seed noise. Confirm on untouched tasks (Gamma batch 4)."
        else:
            verdict = "|D| <= T_diff: no evidence the judges change the score here. Confirm on untouched tasks (Gamma batch 4) before any default change."
        ratio = metrics["arms"][NOJ]["tokens_per_run"] / metrics["arms"][BASE]["tokens_per_run"] if metrics["arms"][BASE]["tokens_per_run"] else None
        metrics["judges"] = {"D": round(d, 4), "T_diff": t_diff, "verdict": verdict, "token_ratio": ratio}
        print(f"  Judges: D = NATIVE_A - NO_JUDGES = {d:+.2f} against T_diff {t_diff:.2f} -> {verdict}")
        if ratio is not None:
            print(f"  Cost (reported, decides nothing): NO_JUDGES uses {ratio:.0%} of NATIVE_A's tokens per run.")
    missing = sum(r["score"] is None for r in rows) + sum(bool(r.get("error")) for r in rows)
    if missing:
        print(f"\n{missing} runs are missing a score or failed; they are left out of every pair, not rerun (PLAN.md).")
    print("\nDevelopment-tier tasks: these numbers set thresholds and the next step; they are not claims about END.")
    (run / "noise_metrics.json").write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
