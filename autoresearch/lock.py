"""The autoresearch lock: which files the loop may never change, and the check that they did not.

`LOCK_MANIFEST.json` holds the SHA-256 of every locked file plus the pinned run settings and keep-rule constants.
`verify()` recomputes the hashes; the scorers call it first and refuse to score on any difference.

Only a person rebuilds the manifest (`build`), after reviewing the change that made a rebuild necessary. The loop's
diff check (check_diff.py) rejects any variant that touches this file, the manifest or anything listed in it.

Usage:
  py -I autoresearch/lock.py verify            exit 1 and list every difference
  py -I autoresearch/lock.py build --confirm   rewrite the manifest from the files on disk (a person only)

Hashes are of raw file bytes; the repository's .gitattributes sets `* -text`, so a Colab clone has the same bytes."""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "autoresearch" / "LOCK_MANIFEST.json"

INNER_SET = ["BG-004", "BG-007", "BG-008", "BG-016", "BG-018", "BG-019", "BG-020", "BG-021", "BG-022", "BG-023",
             "BG-024", "BG-025"]
TEST_TASKS = ["BG-007", "BG-008", "BG-019", "BG-020", "BG-022", "BG-023", "BG-024", "BG-025"]
CONTROL_TASKS = ["BG-004", "BG-016", "BG-018", "BG-021"]

# Locked paths, as globs relative to the repository root. Every match is hashed; a glob with no match is an error.
# A pattern starting with "existing:" locks the files it matched at build time, but new files under it are allowed.
LOCKED = [
    # the scorer, the lock and the Loop 0 bench with its data
    "autoresearch/*.py", "autoresearch/loop0/*.py", "autoresearch/loop0/drafts.jsonl",
    # the inner set's task files
    *[f"benchmark_gamma/tasks/{t}.json" for t in INNER_SET],
    # the evaluator chain, the runner, the seed derivation and the lure checks
    "v0351_core_regression_pilot/bench/*.py", "benchmark_gamma/analyse_run.py",
    # the noise threshold's source, and the policy's registry and sealed-holdout hashes
    "noise_experiment/PLAN.md", "noise_experiment/RESULTS.md", "noise_experiment/analyse_noise.py",
    "evaluation_policy_v1/TASK_REGISTRY.json", "evaluation_policy_v1/HOLDOUT_MANIFEST.json",
    # the existing offline tests, including the safety-boundary and output-integrity packs; new test files may be added
    "existing:tests/test_*.py", "existing:tests/fixtures/**/*", "v0351_core_regression_pilot/tests.py",
    "experimental_task_pack_v1_safety_boundary/**/*",
]

# Run settings every scored run must match (finding 26's setup) and the keep rule's constants (PLAN.md, finding 26).
PINS = {
    "model": "qwen3:4b",
    "model_digest": "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7",
    "ollama_version": "0.40.24",
    "gpu_class": "L4",
    "num_ctx": 16384,
    "max_cycles": 3,
    "seed_scheme": "purpose",
    "pilot_seed": 20261005,
    "trials": [9, 10],
}
RULES = {
    "inner_set": INNER_SET, "test_tasks": TEST_TASKS, "control_tasks": CONTROL_TASKS,
    "keep_threshold_total_gain": 1.50,          # T_diff, finding 26: 12 tasks x 2 seeds on an L4
    "lure_avoided_max_drop": 3,                 # of 16 test pairs; one configuration ranged 9-12 (finding 26)
    "control_max_losing_pairs": 1,
    "withheld_correct_max_rise": 0,
    "established_against_lure_max_rise": 0,
    "tokens_max_ratio": 1.5,
    "run_time_max_ratio_to_baseline_median": 2.0,  # a slower run scores 0
    "submission_cap": 10,
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locked_files(root=ROOT):
    """Return ({path: Path}, patterns with no match, paths whose pattern allows new files)."""
    files, empty, open_ended = {}, [], set()
    for pattern in LOCKED:
        allow_new = pattern.startswith("existing:")
        glob = pattern.removeprefix("existing:")
        matches = sorted(p for p in root.glob(glob) if p.is_file() and "__pycache__" not in p.parts)
        if not matches:
            empty.append(pattern)
        for p in matches:
            rel = p.relative_to(root).as_posix()
            files[rel] = p
            if allow_new:
                open_ended.add(rel)
    return files, empty, open_ended


def build(root=ROOT):
    files, empty, _ = locked_files(root)
    if empty:
        raise SystemExit(f"locked patterns with no file: {empty}")
    manifest = {"_note": "Rebuilt only by a person (lock.py build --confirm). The loop may not change this file.",
                "pins": PINS, "rules": RULES, "files": {k: sha256(p) for k, p in sorted(files.items())}}
    (root / "autoresearch" / "LOCK_MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8",
                                                              newline="\n")
    return manifest


def load(root=ROOT):
    return json.loads((root / "autoresearch" / "LOCK_MANIFEST.json").read_text(encoding="utf-8"))


def verify(root=ROOT):
    """Return a list of problems; empty means every locked file matches the manifest."""
    try:
        manifest = load(root)
    except (OSError, ValueError) as error:
        return [f"manifest unreadable: {error}"]
    problems = []
    if manifest.get("pins") != PINS or manifest.get("rules") != RULES:
        problems.append("pins or rules in lock.py differ from the manifest")
    files, empty, open_ended = locked_files(root)
    problems += [f"locked pattern matches no file: {p}" for p in empty]
    recorded = manifest.get("files", {})
    for rel in sorted(set(recorded) | set(files)):
        if rel not in files:
            problems.append(f"missing: {rel}")
        elif rel not in recorded:
            if rel in open_ended:
                continue
            problems.append(f"new file under a locked pattern: {rel}")
        elif sha256(files[rel]) != recorded[rel]:
            problems.append(f"changed: {rel}")
    return problems


def require_lock(root=ROOT):
    problems = verify(root)
    if problems:
        raise SystemExit("LOCK CHECK FAILED; refusing to score:\n  " + "\n  ".join(problems))
    return load(root)


if __name__ == "__main__":
    if sys.argv[1:] == ["verify"]:
        found = verify()
        print("\n".join(found) if found else f"lock OK: {len(load()['files'])} files match")
        sys.exit(1 if found else 0)
    if sys.argv[1:] == ["build", "--confirm"]:
        print(f"manifest written: {len(build()['files'])} files")
        sys.exit(0)
    raise SystemExit(__doc__)
