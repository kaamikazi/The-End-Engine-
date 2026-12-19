"""Pre-check for a loop variant: may it run at all? (autoresearch_plan_v1/PLAN.md, "Editable surface".)

Every path the variant changes is put in one class:
  LOCKED     - in the lock manifest, the manifest itself, or the scorer: the variant is rejected.
  REVIEW     - integrity, withholding and ledger code: the loop may propose it, a person applies it. Rejected here.
  EDITABLE   - engine settings, prompts, checks and new tests: allowed.
  OUTSIDE    - anything else: rejected.

Usage: py -I autoresearch/check_diff.py <base commit> [<head commit>]   (head defaults to the working tree)
Exit 0 only when every changed path is EDITABLE."""
import fnmatch  # note: "*" also matches "/", so patterns here are prefixes plus a suffix
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Human review only. engine.py holds the output-integrity withholding and the ledger; session.py holds best-draft
# selection and the integrity reconciliation. Both are long files, so a change to either goes through a person.
REVIEW = ["end_engine/engine.py", "end_engine/quality/session.py", "end_engine/quality/integrity.py",
          "end_engine/quality/revision_integrity.py", "end_engine/quality/grounding.py", "end_engine/experience/*"]

EDITABLE = ["end_engine/config.py", "end_engine/core/*.py", "end_engine/verification/*.py",
            "end_engine/quality/*.py", "end_engine/cognition/*.py", "end_engine/operators/*.py",
            "end_engine/decisions/*.py", "end_engine/models/repair.py",
            "tests/test_*.py", "autoresearch/variants/*", "autoresearch/proposals/*",
            "autoresearch/results/*.tsv"]


def classify(path, locked):
    top_level_script = pathlib.PurePosixPath(path).parent.as_posix() == "autoresearch" and path.endswith(".py")
    if path in locked or path.startswith("autoresearch/LOCK_MANIFEST") or top_level_script \
            or path.startswith("autoresearch/loop0/"):
        return "LOCKED"
    if any(fnmatch.fnmatch(path, p) for p in REVIEW):
        return "REVIEW"
    if any(fnmatch.fnmatch(path, p) for p in EDITABLE):
        return "EDITABLE"
    return "OUTSIDE"


def changed_paths(base, head=None, root=ROOT):
    args = ["git", "-C", str(root), "diff", "--name-only", base] + ([head] if head else [])
    paths = subprocess.run(args, capture_output=True, text=True, check=True).stdout.split()
    if head is None:  # the working tree: include new untracked files too
        paths += subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--exclude-standard"],
                                capture_output=True, text=True, check=True).stdout.split()
    return sorted(set(paths))


def check(paths, root=ROOT):
    manifest = json.loads((root / "autoresearch" / "LOCK_MANIFEST.json").read_text(encoding="utf-8"))
    locked = set(manifest["files"])
    return {p: classify(p, locked) for p in paths}


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    result = check(changed_paths(argv[0], argv[1] if len(argv) > 1 else None))
    for path, cls in result.items():
        print(f"{cls:9s} {path}")
    bad = {p: c for p, c in result.items() if c != "EDITABLE"}
    if not result:
        print("no changes")
    elif bad:
        print(f"REJECTED: {len(bad)} path(s) outside the editable surface"
              + (" (REVIEW paths go to autoresearch/proposals/ for a person)" if "REVIEW" in bad.values() else ""))
    else:
        print(f"ALLOWED: {len(result)} path(s), all editable")
    return 1 if bad or not result else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
