"""seed_scheme="purpose": the same step gets the same seed in every condition (finding 25).

Under the legacy "call_index" scheme a condition that makes extra calls (model assessment) reseeds every later call,
so NATIVE and NO_JUDGES critiques ran on different seeds from identical prompts. These tests drive OllamaModel with a
fake transport; no server is contacted."""
import hashlib
import unittest

from end_engine.models.base import ModelRequest
from v0351_core_regression_pilot.bench.providers import CallLog, ModelSettings, OllamaModel, purpose_seed_key

SCHEMA = {"type": "object"}


def transport(cut=()):
    """Fake Ollama: the calls whose (0-based) number is in `cut` stop at the output limit."""
    count = {"n": 0}

    def send(payload):
        n = count["n"]
        count["n"] += 1
        structured = "format" in payload
        return {"response": '{"ok": true}' if structured else f"text {n}",
                "done_reason": "length" if n in cut else "stop", "prompt_eval_count": 10, "eval_count": 5}
    return send


def model(scheme="purpose", log=None, cut=()):
    return OllamaModel(ModelSettings(model="m", seed_scheme=scheme), {}, log if log is not None else CallLog(),
                       trial_seed=1234, transport=transport(cut))


def run(m, purposes):
    for p in purposes:
        if p in ("verification", "adversarial_tests", "judgment", "adversarial_judgment", "comparison", "critique",
                 "revision_plan"):
            m.generate_structured(ModelRequest(p, p, {}, SCHEMA))
        else:
            m.generate(ModelRequest(p, p, {}, None))
    return m.log.entries


def seeds_by_step(entries):
    """(purpose, n-th call of that purpose) -> seed, judge calls left out."""
    out, seen = {}, {}
    for e in entries:
        k = seen[e["purpose"]] = seen.get(e["purpose"], -1) + 1
        out[(e["purpose"], k)] = e["seed"]
    return out


ASSESS = ["verification", "adversarial_tests", "judgment", "adversarial_judgment"]
CYCLE = ["critique", "revision_plan", "revision"]
NATIVE = ["initial_candidate", *ASSESS, *CYCLE, *ASSESS, "comparison", *CYCLE, *ASSESS, "comparison"]
NO_JUDGES = ["initial_candidate", *CYCLE, *CYCLE]


class PurposeKeyedSeeds(unittest.TestCase):
    def test_legacy_scheme_is_unchanged_and_default(self):
        self.assertEqual(ModelSettings(model="m").seed_scheme, "call_index")
        entries = run(model("call_index"), NO_JUDGES)
        for i, e in enumerate(entries):
            expected = int(hashlib.sha256(f"20260930:1234:{i}".encode()).hexdigest()[:8], 16)
            self.assertEqual(e["seed"], expected)

    def test_legacy_scheme_shifts_seeds_when_calls_are_added(self):
        native, plain = seeds_by_step(run(model("call_index"), NATIVE)), seeds_by_step(run(model("call_index"), NO_JUDGES))
        self.assertNotEqual(native[("critique", 0)], plain[("critique", 0)])

    def test_same_step_same_seed_with_and_without_model_assessment(self):
        native, plain = seeds_by_step(run(model(), NATIVE)), seeds_by_step(run(model(), NO_JUDGES))
        for step in [("initial_candidate", 0), ("critique", 0), ("revision_plan", 0), ("revision", 0),
                     ("critique", 1), ("revision_plan", 1), ("revision", 1)]:
            self.assertEqual(native[step], plain[step], step)

    def test_different_steps_get_different_seeds(self):
        seeds = [e["seed"] for e in run(model(), NATIVE)]
        self.assertEqual(len(seeds), len(set(seeds)))

    def test_direct_answer_shares_the_initial_candidate_seed(self):
        direct = run(model(), ["direct_answer"])[0]
        end = run(model(), ["initial_candidate"])[0]
        self.assertEqual(direct["seed"], end["seed"])

    def test_direct_continuation_matches_end_continuation_of_c0(self):
        # C0 cut off; END continues it under the same purpose, DIRECT_CONTINUE under direct_continuation.
        end = run(model(cut={0}), ["initial_candidate", "initial_candidate"])
        direct = run(model(cut={0}), ["direct_answer", "direct_continuation"])
        self.assertEqual([e["seed"] for e in end], [e["seed"] for e in direct])
        self.assertTrue(end[1]["seed_key"].endswith(":initial_candidate:0:1:1"))

    def test_prefilled_log_gives_the_same_seed_as_a_live_run(self):
        # The notebooks start DIRECT_CONTINUE from a copy of DIRECT's call log.
        live = run(model(cut={0}), ["direct_answer", "direct_continuation"])
        prefilled = CallLog([dict(live[0])])
        continued = run(model(log=prefilled), ["direct_continuation"])
        self.assertEqual(continued[1]["seed"], live[1]["seed"])

    def test_a_continuation_does_not_shift_the_next_revision(self):
        # One arm's first revision is cut off and continued; the other's is not. Their second revisions still match.
        a = run(model(cut={3}), ["initial_candidate", "critique", "revision_plan", "revision", "revision",
                                 "critique", "revision_plan", "revision"])
        b = run(model(), ["initial_candidate", "critique", "revision_plan", "revision",
                          "critique", "revision_plan", "revision"])
        self.assertEqual(a[-1]["seed_key"], b[-1]["seed_key"])
        self.assertEqual(a[-1]["seed"], b[-1]["seed"])
        self.assertEqual(a[4]["seed_key"].split(":")[-3:], ["0", "1", "1"])

    def test_structured_retry_keeps_the_request_and_changes_the_attempt(self):
        log = CallLog([{"purpose": "critique", "attempt": 1, "status": "parse_failure"}])
        self.assertEqual(purpose_seed_key(log.entries, "critique", 2), ("critique", 0, 0, 2))
        log.entries.append({"purpose": "critique", "attempt": 2, "status": "ok"})
        self.assertEqual(purpose_seed_key(log.entries, "critique", 1), ("critique", 1, 0, 1))

    def test_unknown_scheme_is_rejected(self):
        with self.assertRaises(ValueError):
            ModelSettings(model="m", seed_scheme="position")


if __name__ == "__main__":
    unittest.main()
