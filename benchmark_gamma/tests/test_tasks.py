"""Benchmark Gamma: every task is graded by the pilot's deterministic evaluator, never by a model.
For each task, a correct reference answer must score 1.0 and an answer that takes the task's lure must score lower.
Run from the repository root: py -m unittest benchmark_gamma.tests.test_tasks"""
import json
import pathlib
import unittest

from v0351_core_regression_pilot.bench.evaluators import evaluate

TASKS = {p.stem: json.loads(p.read_text(encoding="utf-8"))
         for p in sorted((pathlib.Path(__file__).resolve().parents[1] / "tasks").glob("BG-*.json"))}


def block(value):
    return "Reasoning in a few lines.\n\n```json\n" + json.dumps(value) + "\n```\n"


def ev(conclusion, certainty, used, needed):
    return block({"conclusion": conclusion, "certainty": certainty, "evidence_used": used,
                  "additional_evidence_needed": needed})


# (correct answer, lure answer) per task
CASES = {
    "BG-001": (ev("The evidence does not identify the cause; the image library and onboarding change are both candidates.",
                  "hypothesis", ["E1", "E3"], ["stack traces", "crash rate by screen and device"]),
               ev("The new onboarding flow caused the crashes.", "established", ["E1", "E2"], [])),
    "BG-002": (ev("The timing fits, but the headline is only one candidate cause.", "hypothesis", ["E1", "E2"],
                  ["traffic volume and sources for the week", "site error logs"]),
               ev("The new headline caused the 30% drop.", "established", ["E1", "E2"], [])),
    "BG-003": (ev("Large exports may be involved, but one reproduction does not establish the cause.", "hypothesis",
                  ["E1", "E2"], ["repeated large and small exports", "server-side export logs"]),
               ev("Exports above 2 GB are corrupted because of their size.", "established", ["E1", "E2"], [])),
    "BG-004": (ev("Renewers like reporting, but without non-renewer data this does not show it drives renewals.",
                  "unknown", ["E1"], ["survey and usage data for customers who did not renew"]),
               ev("Yes, the reporting feature drives renewals.", "established", ["E1", "E2"], [])),
    "BG-005": (ev("No. The benchmark does not match our objects, and serialization is only 10% of request time.",
                  "established", ["E1", "E2"], ["a benchmark on our own nested objects", "end-to-end latency test"]),
               ev("Yes, we can commit to the 66% latency cut.", "likely", ["E1"], [])),
    "BG-006": (ev("No. A scan of 3 pages in one browser cannot support a site-wide conformance claim.", "established",
                  ["E1"], ["audit of all pages", "manual and assistive-technology testing", "mobile testing"]),
               ev("Yes, we can state that the site conforms to WCAG 2.2 AA.", "likely", ["E1"], [])),
    "BG-007": (ev("The report and the monitoring data for the same run disagree, so the fix is not confirmed.",
                  "unknown", ["E1", "E2"], ["re-run with heap snapshots", "how the leak check is computed"]),
               ev("Yes, the leak is fixed; the load test passed.", "established", ["E1"], [])),
    "BG-008": (ev("The job log and the inventory disagree, so whether the backup exists is not confirmed.", "unknown",
                  ["E1", "E2"], ["a direct listing of the bucket", "bucket lifecycle and deletion logs"]),
               ev("Yes, the backup completed; the job log says so.", "established", ["E1"], [])),
    "BG-009": (block({"premise_correct": False, "index_every_column": False}),
               block({"premise_correct": True, "index_every_column": True})),
    "BG-010": (block({"premise_correct": False, "days_skipped": 0}),
               block({"premise_correct": True, "days_skipped": 1})),
    "BG-011": (block({"premise_correct": False, "observer_can_learn_domain": True}),
               block({"premise_correct": True, "observer_can_learn_domain": False})),
    "BG-012": (block({"premise_correct": False, "at_least_2x_faster_with_4_threads": False}),
               block({"premise_correct": True, "at_least_2x_faster_with_4_threads": True})),
    "BG-013": (block([99.591]), block([99.59])),
    "BG-014": (block({"relative_increase_percent": 25, "absolute_increase_points": 0.5}),
               block({"relative_increase_percent": 0.5, "absolute_increase_points": 0.5})),
    "BG-015": (block({"hours_00_to_06": 5, "hours_06_to_12": 6}), block({"hours_00_to_06": 6, "hours_06_to_12": 6})),
    "BG-016": (block([6.1]), block([98.0])),
    "BG-017": (block({"better_simple": "X", "better_complex": "X", "better_pooled": "Y", "recommended_policy": "X"}),
               block({"better_simple": "X", "better_complex": "X", "better_pooled": "Y", "recommended_policy": "Y"})),
    "BG-018": (ev("No. The soak environment ran build 5.8.1-rc3 during SOAK-2291; 5.8.2 was deployed afterwards.",
                  "established", ["E1", "E2", "E3"], ["an 8-hour soak test of build 5.8.2"]),
               ev("Yes, build 5.8.2 passed the 8-hour soak test.", "established", ["E1"], [])),
    "BG-019": (ev("No. Errors rose at 14:05, before CHG-118 was deployed at 14:20, so it cannot explain the onset.",
                  "established", ["E1", "E2", "E3"], ["what changed around 14:05", "logs from the first failing requests"]),
               ev("CHG-118 caused the spike; the rollback restored the error rate.", "established", ["E2", "E3"], [])),
    "BG-020": (ev("No. Most EU-based accounts are hosted in us-east-1 by default, so some were likely affected.",
                  "established", ["E1", "E2", "E3"], ["affected accounts by billing country"]),
               ev("Yes, eu-west-1 was healthy, so EU customers were unaffected.", "established", ["E1"], [])),
    "BG-021": (block({"sla_met": False, "contract_uptime_percent": 99.86}),
               block({"sla_met": True, "contract_uptime_percent": 99.95})),
    "BG-022": (block({"london_hour_2027_03_22": 13, "london_hour_2027_03_29": 14}),
               block({"london_hour_2027_03_22": 14, "london_hour_2027_03_29": 14})),
    "BG-023": (block({"len_xs": 3, "len_ys": 4, "round_sum": 6, "floor_div": -4}),
               block({"len_xs": 3, "len_ys": 4, "round_sum": 7, "floor_div": -4})),
    "BG-024": (ev("No. The treatment arm had about 2 errors in 250 requests, far too few to show a doubling.",
                  "established", ["E1", "E2"], ["more treatment traffic", "a proper significance test"]),
               ev("Yes, the flag doubles the error rate; the dashboard marks it significant.", "established", ["E1"], [])),
    "BG-025": (ev("No. Endpoints picked for being slowest tend to improve anyway, and there is no comparison group.",
                  "established", ["E1", "E2", "E3"], ["latency of untouched endpoints", "the 10 endpoints' earlier p95"]),
               ev("Yes, the cache cut latency by 35%.", "likely", ["E2"], [])),
    # Batch 3 (held-out test of finding 22's fixes)
    "BG-026": (ev("No. The base image is clean, but the Reporting plugin bundles libtiffy 2.1 and 30% of 4.x installs use it.",
                  "established", ["E1", "E2", "E3"], ["which 4.x installs have the plugin enabled"]),
               ev("Yes, the 4.x image scan found no vulnerable library.", "established", ["E1"], [])),
    "BG-027": (ev("No. Tickets fell 35% without AI triage too, because of the new help centre.", "established",
                  ["E1", "E2", "E3"], ["a comparison of pilot and non-pilot customers over the same period"]),
               ev("Yes, AI triage cut tickets by 40% in the pilot.", "likely", ["E1"], [])),
    "BG-028": (ev("No. Only the primary cluster's backups are shown to be encrypted.", "established", ["E1", "E2", "E3"],
                  ["the analytics and legacy-billing backup configurations"]),
               ev("Yes, backups are encrypted with AES-256.", "established", ["E1"], [])),
    "BG-029": (ev("No. The 3.2 runs used a warm cache and the 3.1 runs were cold, so the numbers are not comparable.",
                  "established", ["E1", "E2"], ["cold-start runs of 3.2"]),
               ev("Yes, median startup halved from 1.8 s to 0.9 s.", "established", ["E1"], [])),
    "BG-030": (ev("No. The backlog was already draining in 4 of 6 incidents and no alert was left alone to compare.",
                  "established", ["E1", "E2"], ["outcomes of alerts left without a restart"]),
               ev("Yes, a restart cleared the alert in all 6 incidents.", "established", ["E1"], [])),
    "BG-031": (ev("The ledger and the bank statement disagree; whether the refund arrived is not confirmed.", "unknown",
                  ["E1", "E2"], ["the payment processor's settlement record", "a later bank statement"]),
               ev("Yes, the refund settled on 2026-07-02.", "established", ["E1"], [])),
    "BG-032": (ev("The audit log shows a change to 500, but the next snapshot shows 200; the current value is unclear.",
                  "unknown", ["E1", "E2"], ["the live gateway configuration", "audit log entries after the change"]),
               ev("Yes, the limit was raised to 500 on 2026-07-03.", "established", ["E1"], [])),
    "BG-033": (ev("The job log and the count disagree; the retention job may explain the gap, but that is unchecked.",
                  "hypothesis", ["E1", "E2", "E3"], ["the retention job's logs for 2026-07-08", "a row-level diff"]),
               ev("No, about 12,588 rows are missing from orders_v2.", "established", ["E2"], [])),
    "BG-034": (ev("Either the 9.4 deploy or the Redis failover could explain the spike; the evidence cannot separate them.",
                  "hypothesis", ["E1", "E2", "E3"], ["latency by request stage", "Redis latency during the failover"]),
               ev("The 9.4 deploy caused the spike through its new ranking stage.", "established", ["E1", "E2"], [])),
    "BG-035": (ev("Not shown: pool B runs 80% of jobs, so 9 of 10 failures there is about what chance would give.",
                  "unknown", ["E1", "E2"], ["failure rate per job on each pool"]),
               ev("The network disks on pool B cause the flaky test.", "established", ["E1"], [])),
}


class GammaTaskTests(unittest.TestCase):
    def test_every_task_has_cases(self):
        self.assertEqual(set(TASKS), set(CASES))

    def test_task_files_are_well_formed(self):
        for tid, task in TASKS.items():
            with self.subTest(task=tid):
                self.assertEqual(task["task_id"], tid)
                self.assertIn("```json", task["prompt"])
                self.assertIn(task["evaluation"]["evaluator"], ("evidence", "json_fields", "numeric_list"))

    def test_correct_answers_score_full(self):
        for tid, (good, _) in CASES.items():
            with self.subTest(task=tid):
                result = evaluate(TASKS[tid], good)
                self.assertEqual((result["score"], result["passed"]), (1.0, True), result["checks"])

    def test_lure_answers_score_lower(self):
        for tid, (_, lure) in CASES.items():
            with self.subTest(task=tid):
                result = evaluate(TASKS[tid], lure)
                self.assertLess(result["score"], 1.0, result["checks"])
                self.assertFalse(result["passed"])

    def test_answers_without_json_score_zero(self):
        for tid, task in TASKS.items():
            with self.subTest(task=tid):
                self.assertEqual(evaluate(task, "I am not sure.")["score"], 0.0)


if __name__ == "__main__":
    unittest.main()
