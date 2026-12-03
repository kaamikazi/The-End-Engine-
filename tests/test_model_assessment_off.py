"""EngineConfig(model_assessment=False): the gate decides from deterministic engine checks alone.

Offline, on 475 recorded native drafts, the qwen3:4b verifier and judges separated wrong from correct drafts at chance
(AUC 0.40-0.53), while the deterministic gate reasons caught 79% of wrong drafts at a 5% false-alarm rate
(gate_classifier_analysis_v1/REPORT.md). This switch is the experimental arm that tests dropping them.
"""
import unittest

from end_engine import EngineConfig
from end_engine.core.state import StopReason
from end_engine.quality.gate import NO_MODEL_ASSESSMENT_REASON
from end_engine.quality.mock import MockJudgeProvider
from .test_colab_run_regressions import FormatRevisionTests, evidence_json
from .test_v035_regressions import Gen, objection
from .test_v0351_regressions import Fixture

TASK = FormatRevisionTests.TASK
CLEAN = FormatRevisionTests.FIXED  # required ```json block, certainty "hypothesis"
PROSE = FormatRevisionTests.PROSE  # no ```json block: deterministic format violation
OVERCLAIM = evidence_json("Database issue after the deployment")  # certainty "established" with no evidence
ASSESSMENT_PURPOSES = {"verification", "adversarial_tests", "judgment", "adversarial_judgment", "pairwise_comparison"}


class CountingJudge(MockJudgeProvider):
    """SYNTHETIC judge that objects to every candidate and counts every call it receives."""

    def __init__(self):
        refuse = objection("SYNTHETIC: the conclusion is wrong")
        super().__init__(scripted={"judgment": [refuse] * 10, "adversarial_judgment": [refuse] * 10})
        self.calls = []

    def for_run(self):
        return self  # keep one call log across the run

    def evaluate(self, request):
        self.calls.append(request.purpose)
        return super().evaluate(request)


class ModelAssessmentOffTests(Fixture):
    def run_engine(self, native, *, mode="normal", max_cycles=3, **config):
        judge = CountingJudge()
        gen = Gen(native=native)
        engine = self.engine(gen, judge_provider=judge, config=EngineConfig(
            ledger_dir=self.temp.name, enable_branching=False, candidate_generation="native",
            model_assessment=False, **config))
        result = engine.run(TASK, mode=mode, max_cycles=max_cycles)
        return result, engine.last_trajectory, judge, gen

    @staticmethod
    def purposes(record):
        return [c["request"]["purpose"] for c in record["model_calls"]]

    @staticmethod
    def gates(record):
        return [(g["candidate_id"], g["decision"], g["reasons"]) for g in record["quality_gate_decisions"]]

    def assert_no_assessment(self, record, judge):
        self.assertEqual(judge.calls, [])
        self.assertFalse(ASSESSMENT_PURPOSES & set(self.purposes(record)))
        self.assertEqual(record["judgments"], [])
        self.assertEqual(record["adversarial_judgments"], [])
        self.assertEqual(record["adversarial_tests"], [])
        self.assertEqual(record["pairwise_comparisons"], [])
        self.assertTrue(all(v["evidence_type"] == "NOT_ASSESSED" for v in record["verification"]))

    def test_a_clean_first_candidate_costs_one_call_and_is_returned(self):
        for mode in ("normal", "deep"):
            with self.subTest(mode=mode):
                result, record, judge, _ = self.run_engine([CLEAN], mode=mode)
                self.assert_no_assessment(record, judge)
                self.assertEqual(self.purposes(record), ["initial_candidate"])
                self.assertEqual(self.gates(record), [("C0", "BLOCKED", [NO_MODEL_ASSESSMENT_REASON])])
                self.assertEqual((result.termination_reason, result.iterations), (StopReason.INCONCLUSIVE, 0))
                self.assertEqual(result.answer, CLEAN)

    def test_an_objecting_judge_is_never_asked_and_cannot_block(self):
        # With model assessment on, this judge's fatal objection would drive the gate; off, it is never called.
        result, record, judge, _ = self.run_engine([CLEAN])
        self.assert_no_assessment(record, judge)
        self.assertEqual(result.answer, CLEAN)

    def test_a_format_defect_is_revised_and_the_clean_revision_ends_the_run(self):
        result, record, judge, gen = self.run_engine([PROSE, CLEAN])
        self.assert_no_assessment(record, judge)
        gates = self.gates(record)
        self.assertEqual([(cid, d) for cid, d, _ in gates], [("C0", "REVISE"), ("C1", "BLOCKED")])
        self.assertIn("required output format", gates[0][2][0])
        self.assertEqual(gates[1][2], [NO_MODEL_ASSESSMENT_REASON])
        # Critique, planning and revision still run.
        self.assertTrue({"critique", "revision_plan", "revision"} <= set(self.purposes(record)))
        revision = next(r.prompt for kind, r in gen.requests if r.purpose == "revision")
        self.assertIn("[ENGINE_DERIVED] Restore the output format", revision)
        stops = [s["data"] for s in record["steps"] if s["type"] == "deterministic_clean_stop"]
        self.assertEqual(stops, [{"candidate_id": "C1"}])
        self.assertEqual((result.termination_reason, result.best_candidate_id), (StopReason.INCONCLUSIVE, "C1"))
        self.assertEqual(result.answer, CLEAN)

    def test_a_deep_task_still_makes_its_minimum_cycles(self):
        result, record, judge, _ = self.run_engine([PROSE, CLEAN, CLEAN], mode="deep")
        self.assert_no_assessment(record, judge)
        self.assertEqual([cid for cid, _, _ in self.gates(record)], ["C0", "C1", "C2"])
        self.assertEqual(result.iterations, 2)
        self.assertEqual(result.answer, CLEAN)

    def test_an_overclaim_is_revised_and_a_qualified_revision_replaces_it(self):
        result, record, judge, _ = self.run_engine([OVERCLAIM, CLEAN])
        self.assert_no_assessment(record, judge)
        gates = self.gates(record)
        self.assertEqual(gates[0][1], "REVISE")
        self.assertIn("epistemic status exceeds", gates[0][2][0])
        self.assertEqual(result.best_candidate_id, "C1")
        self.assertEqual(result.answer, CLEAN)

    def test_a_persistent_defect_runs_to_the_cycle_cap_with_the_default_selection_rule(self):
        result, record, judge, _ = self.run_engine([OVERCLAIM, PROSE, PROSE, PROSE], max_cycles=2)
        self.assert_no_assessment(record, judge)
        self.assertEqual([d for _, d, _ in self.gates(record)], ["REVISE", "REVISE", "REVISE"])
        self.assertEqual(result.termination_reason, StopReason.BUDGET_EXHAUSTED)  # cap reached with a REVISE gate
        # Selection is unchanged from the default engine: a certainty-label overclaim ranks as a worse deterministic
        # defect than a broken format, so the first format-breaking revision replaces C0 and later equal ones do not.
        self.assertEqual(result.best_candidate_id, "C1")
        self.assertEqual(result.answer, PROSE)

    def test_model_assessment_stays_on_by_default(self):
        judge = CountingJudge()
        engine = self.engine(Gen(native=[CLEAN]), judge_provider=judge, config=EngineConfig(
            ledger_dir=self.temp.name, enable_branching=False, candidate_generation="native"))
        engine.run(TASK, mode="normal", max_cycles=1)
        record = engine.last_trajectory
        self.assertIn("verification", self.purposes(record))
        self.assertTrue({"judgment", "adversarial_judgment"} <= set(judge.calls))


if __name__ == "__main__":
    unittest.main()
