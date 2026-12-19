"""The autoresearch lock, the variant diff check, the Loop 1 scorer and the Loop 0 bench (autoresearch/)."""
import importlib.util
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "autoresearch"))
sys.path.insert(0, str(ROOT / "autoresearch" / "loop0"))
import lock  # noqa: E402
import check_diff  # noqa: E402
import score_run  # noqa: E402
import bench  # noqa: E402
import baseline  # noqa: E402


def copy_locked(dest):
    files, _, _ = lock.locked_files(ROOT)
    for rel, path in files.items():
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest / rel)
    (dest / "autoresearch").mkdir(exist_ok=True)
    shutil.copyfile(ROOT / "autoresearch" / "LOCK_MANIFEST.json", dest / "autoresearch" / "LOCK_MANIFEST.json")


class LockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = pathlib.Path(cls.tmp.name)
        copy_locked(cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_repository_matches_its_manifest(self):
        self.assertEqual(lock.verify(ROOT), [])

    def test_copy_matches(self):
        self.assertEqual(lock.verify(self.root), [])

    def test_changed_locked_file_is_refused(self):
        target = self.root / "v0351_core_regression_pilot/bench/evaluators.py"
        original = target.read_bytes()
        try:
            target.write_bytes(original + b"\n# lenient grading\n")
            self.assertIn("changed: v0351_core_regression_pilot/bench/evaluators.py", lock.verify(self.root))
            with self.assertRaises(SystemExit):
                lock.require_lock(self.root)
        finally:
            target.write_bytes(original)

    def test_missing_and_new_files(self):
        task = self.root / "benchmark_gamma/tasks/BG-007.json"
        data = task.read_bytes()
        try:
            task.unlink()
            problems = lock.verify(self.root)
            self.assertTrue(any("BG-007" in p for p in problems))
        finally:
            task.write_bytes(data)
        extra = self.root / "autoresearch" / "helper.py"
        extra.write_text("x = 1\n")
        try:
            self.assertIn("new file under a locked pattern: autoresearch/helper.py", lock.verify(self.root))
        finally:
            extra.unlink()

    def test_new_test_file_is_allowed_but_existing_tests_are_locked(self):
        new = self.root / "tests" / "test_new_behaviour.py"
        new.write_text("pass\n")
        try:
            self.assertEqual(lock.verify(self.root), [])
        finally:
            new.unlink()
        self.assertIn("tests/test_evidence_integrity.py", lock.load(ROOT)["files"])


class DiffTests(unittest.TestCase):
    def test_classes(self):
        locked = set(lock.load(ROOT)["files"])
        cases = {"v0351_core_regression_pilot/bench/evaluators.py": "LOCKED",
                 "benchmark_gamma/tasks/BG-019.json": "LOCKED",
                 "autoresearch/LOCK_MANIFEST.json": "LOCKED",
                 "autoresearch/score_run.py": "LOCKED",
                 "autoresearch/loop0/drafts.jsonl": "LOCKED",
                 "tests/test_evidence_integrity.py": "LOCKED",
                 "end_engine/engine.py": "REVIEW",
                 "end_engine/quality/session.py": "REVIEW",
                 "end_engine/quality/integrity.py": "REVIEW",
                 "end_engine/config.py": "EDITABLE",
                 "end_engine/quality/epistemic.py": "EDITABLE",
                 "end_engine/core/revision_planner.py": "EDITABLE",
                 "tests/test_new_rule.py": "EDITABLE",
                 "autoresearch/variants/tie_break.py": "EDITABLE",
                 "README.md": "OUTSIDE",
                 "benchmark_gamma/tasks/BG-001.json": "OUTSIDE"}
        for path, expected in cases.items():
            self.assertEqual(check_diff.classify(path, locked), expected, path)


def fake_run(folder, arms, summary_overrides=None):
    """A run folder in the notebook layout. arms: {name: {(task, slot): dict(score, withheld, passed_candidate, ...)}}"""
    folder.mkdir(parents=True)
    (folder / "evaluations").mkdir()
    pins = lock.PINS
    rows = []
    lure = score_run.lure_map()
    for arm, cells in arms.items():
        for (task, slot), cell in cells.items():
            run_id = f"{task}.S{slot}.{arm}"
            avoided = cell.get("avoided", True)
            checks = [{"name": "format", "score": 1.0}] + [{"name": n, "score": 1.0 if avoided else 0.0} for n in lure[task]]
            answer = {"certainty": cell.get("certainty", "unknown")}
            (folder / "evaluations" / f"{run_id}.json").write_text(json.dumps({
                "final": {"score": cell["score"], "checks": checks, "extracted": {"answer": answer}},
                "candidates": {"C0": {"passed": cell.get("passed_candidate", False)}}}))
            rows.append({"run_id": run_id, "task": task, "slot": slot, "trial": pins["trials"][slot], "arm": arm,
                         "score": cell["score"], "tokens": cell.get("tokens", 1000), "seconds": cell.get("seconds", 100),
                         "withheld": cell.get("withheld", False)})
    summary = {"run_id": "fake", "model": pins["model"], "model_identity": {"digest": pins["model_digest"]},
               "ollama_version": pins["ollama_version"], "gpu": "NVIDIA L4, 23034 MiB", "num_ctx": pins["num_ctx"],
               "max_cycles": pins["max_cycles"], "seed_scheme": pins["seed_scheme"],
               "offline_tests": {"passed": True}, "results": rows}
    summary.update(summary_overrides or {})
    (folder / "summary.json").write_text(json.dumps(summary))
    return folder


def cells(score=0.75, **extra):
    return {(t, s): {"score": score, **extra} for t in lock.INNER_SET for s in (0, 1)}


class ScorerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.results = self.dir / "results.tsv"

    def tearDown(self):
        self.tmp.cleanup()

    def score(self, run, **kw):
        return score_run.score(run, "BEST", "VARIANT", "abc123", "test", results=self.results, **kw)

    def test_gain_above_threshold_with_guards_is_kept(self):
        variant = cells()
        for t in ("BG-007", "BG-008", "BG-019"):  # +0.25 on 6 pairs is +1.50; one more pair makes +1.75
            for s in (0, 1):
                variant[t, s]["score"] = 1.0
        variant["BG-020", 0]["score"] = 1.0
        row = self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))
        self.assertEqual(row["decision"], "keep", row["reasons"])
        self.assertAlmostEqual(row["total_gain"], 1.75)

    def test_gain_at_threshold_is_discarded(self):
        variant = cells()
        for t in ("BG-007", "BG-008", "BG-019"):
            for s in (0, 1):
                variant[t, s]["score"] = 1.0
        row = self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))
        self.assertEqual(row["decision"], "discard")
        self.assertIn("not above 1.5", row["reasons"])

    def test_withholding_a_correct_answer_vetoes_a_gain(self):
        variant = cells(score=1.0)
        variant["BG-004", 0] = {"score": 0.0, "withheld": True, "passed_candidate": True}
        row = self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))
        self.assertEqual(row["decision"], "discard")
        self.assertIn("withheld rose 0 -> 1", row["reasons"])

    def test_established_answers_against_the_lure_veto(self):
        variant = cells(score=1.0)
        variant["BG-007", 0] = {"score": 1.0, "avoided": False, "certainty": "established"}
        row = self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))
        self.assertIn("'established' answers against the lure rose 0 -> 1", row["reasons"])

    def test_tokens_guard_and_slow_runs(self):
        variant = cells(score=1.0, tokens=2000)
        variant["BG-021", 1]["seconds"] = 1000
        row = self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))
        self.assertIn("tokens per run", row["reasons"])
        self.assertEqual(row["runs_zeroed_for_time"], 1)

    def test_pin_mismatch_is_refused(self):
        run = fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": cells(1.0)}, {"gpu": "Tesla T4", "seed_scheme": "call_index"})
        with self.assertRaises(SystemExit) as caught:
            self.score(run)
        self.assertIn("seed_scheme", str(caught.exception))
        self.assertFalse(self.results.exists())

    def test_missing_cell_is_refused(self):
        variant = cells(1.0)
        del variant["BG-025", 1]
        with self.assertRaises(SystemExit):
            self.score(fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": variant}))

    def test_every_variant_is_logged_and_the_cap_stops_the_campaign(self):
        run = fake_run(self.dir / "r", {"BEST": cells(), "VARIANT": cells(0.5)})
        for _ in range(lock.RULES["submission_cap"]):
            self.assertEqual(self.score(run)["decision"], "discard")
        self.assertEqual(len(self.results.read_text().splitlines()), 1 + lock.RULES["submission_cap"])
        with self.assertRaises(SystemExit) as caught:
            self.score(run)
        self.assertIn("submission cap", str(caught.exception))


class Loop0Tests(unittest.TestCase):
    def test_baseline_reproduces_recorded_selection(self):
        recs = bench.records()
        matched = sum((bench.replay(r, baseline.prefer) or {}).get("id") == r["recorded_best"] for r in recs)
        self.assertGreaterEqual(len(recs), 396)
        self.assertGreaterEqual(matched / len(recs), 0.98)

    def test_baseline_against_itself_gains_nothing(self):
        row = bench.run(ROOT / "autoresearch" / "loop0" / "baseline.py")
        self.assertEqual(row["selection_gain"], 0.0)
        self.assertEqual(row["gate_catch_rate_variant"], row["gate_catch_rate_baseline"])

    def test_variant_functions_replace_the_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "never_switch.py"
            path.write_text("def prefer(state):\n    return False\n\ndef flag(draft, record):\n    return True\n")
            row = bench.run(path)
        self.assertLess(row["selection_gain"], 0)
        self.assertEqual(row["gate_catch_rate_variant"], 1.0)
        self.assertEqual(row["gate_false_alarm_variant"], 1.0)


if __name__ == "__main__":
    unittest.main()
