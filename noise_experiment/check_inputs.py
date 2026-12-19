"""Why same-seed calls still differ: compare model inputs between arms of a noise-floor run.
Usage: py -I noise_experiment/check_inputs.py <unzipped results folder>
1. For every first draft (C0) that differs between NATIVE_A and NATIVE_A_REPEAT: are prompt, context and seed identical?
   If they are, the difference comes from the GPU, not from the engine.
2. Which model calls carry a wall-clock timestamp in their input (context or prompt), by purpose.
3. For the first critique, NATIVE_A against NO_JUDGES: every context field that differs."""
import collections, json, pathlib, re, sys

TASKS = ["BG-004", "BG-007", "BG-008", "BG-016", "BG-018", "BG-019", "BG-020", "BG-021", "BG-022", "BG-023", "BG-024", "BG-025"]
ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")


def main(run):
    def trial(rid):
        return json.loads((run / "trials" / f"{rid}.json").read_text(encoding="utf-8"))

    def traj(t):
        name = pathlib.Path(t["end"]["trajectory_file"]).name
        return json.loads((run / "trajectories" / name).read_text(encoding="utf-8").splitlines()[0])

    slots = sorted({json.loads(p.read_text(encoding="utf-8"))["slot"] for p in (run / "trials").glob("*.json")})
    print("1. First drafts that differ on a same-seed rerun (NATIVE_A vs NATIVE_A_REPEAT):")
    n = same_input = 0
    for t in TASKS:
        for s in slots:
            ta, tb = trial(f"{t}.S{s}.NATIVE_A"), trial(f"{t}.S{s}.NATIVE_A_REPEAT")
            a, b = traj(ta), traj(tb)
            if a["candidates"][0]["content"] == b["candidates"][0]["content"]:
                continue
            ma, mb, ca, cb = a["model_calls"][0], b["model_calls"][0], ta["calls"][0], tb["calls"][0]
            same = ma["request"]["prompt"] == mb["request"]["prompt"] and ma["request"]["context"] == mb["request"]["context"] \
                and ca["seed"] == cb["seed"]
            n += 1
            same_input += same
            print(f"   {t} S{s}: identical prompt, context and seed: {same}; output tokens {ca['output_tokens']} vs {cb['output_tokens']}")
    print(f"   -> {same_input}/{n} differing first drafts had byte-identical input and seed.")

    print("\n2. Model calls whose input contains a wall-clock timestamp, by purpose (all arms):")
    total, stamped, paths = collections.Counter(), collections.Counter(), collections.Counter()

    def scan(x, path, found):
        if isinstance(x, dict):
            for k, v in x.items():
                scan(v, f"{path}.{k}", found)
        elif isinstance(x, list):
            for v in x:
                scan(v, path + "[]", found)
        elif isinstance(x, str) and ISO.search(x):
            found.add(path)
    for p in sorted((run / "trials").glob("*.json")):
        for m in traj(json.loads(p.read_text(encoding="utf-8")))["model_calls"]:
            purpose, found = m["request"]["purpose"], set()
            scan(m["request"]["context"], "context", found)
            scan(m["request"]["prompt"], "prompt", found)
            total[purpose] += 1
            stamped[purpose] += bool(found)
            paths.update(found)
    for purpose in total:
        print(f"   {purpose:22s} {stamped[purpose]}/{total[purpose]}")
    print("   fields:", dict(paths))

    print("\n3. First critique, NATIVE_A vs NO_JUDGES: context fields that differ")

    def diff(a, b, path=""):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if a.get(k) != b.get(k):
                    yield from diff(a.get(k), b.get(k), f"{path}.{k}")
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    yield from diff(x, y, f"{path}[{i}]")
        else:
            yield path
    fields, pairs, prompt_same = collections.Counter(), 0, 0
    for t in TASKS:
        for s in slots:
            a, b = traj(trial(f"{t}.S{s}.NATIVE_A")), traj(trial(f"{t}.S{s}.NO_JUDGES"))
            ka = next((m for m in a["model_calls"] if m["request"]["purpose"] == "critique"), None)
            kb = next((m for m in b["model_calls"] if m["request"]["purpose"] == "critique"), None)
            if not ka or not kb:
                continue
            pairs += 1
            prompt_same += ka["request"]["prompt"] == kb["request"]["prompt"]
            fields.update(set(diff(ka["request"]["context"], kb["request"]["context"])))
    print(f"   {pairs} pairs; instruction text identical in {prompt_same}; differing fields: {dict(fields)}")


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]))
