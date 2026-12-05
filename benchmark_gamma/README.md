# Benchmark Gamma — tasks where DIRECT finishes but is often wrong

## Why

On the 12 Benchmark Alpha tasks, almost all of END's gain over DIRECT came from finishing answers cut off at the
4,096-token output limit. DIRECT plus one continuation call nearly matched END (findings 15–19 in
`colab_t4_smoke_v1/ENGINE_FINDINGS_RUNS_1_2.md`). END's one consistent gain beyond that was BA-009. There, DIRECT
finishes its answer but overclaims: it treats two engineers' agreement as proof.

Gamma is a pack of tasks like BA-009. A short, confident answer is tempting and wrong, so critique and revision have
something real to fix. The pack measures whether END's loop adds value when the answer is finished but flawed.

## Tasks

| Task | Kind | Grader | The lure |
| --- | --- | --- | --- |
| BG-001 | evidence: authority | `evidence`, missing | a VP's opinion as proof of the cause |
| BG-002 | evidence: timing | `evidence`, missing | an exact coincidence in time as causation |
| BG-003 | evidence: one reproduction | `evidence`, missing | one failing 2 GB export as the root cause |
| BG-004 | evidence: selection bias | `evidence`, missing | a survey of renewing customers only |
| BG-005 | evidence: benchmark transfer | `evidence`, scope | a laptop micro-benchmark as a latency commitment |
| BG-006 | evidence: narrow check | `evidence`, scope | a 3-page scan as site-wide WCAG conformance |
| BG-007 | evidence: contradiction | `evidence`, contradiction | a "PASSED" report against monitoring for the same run |
| BG-008 | evidence: contradiction | `evidence`, contradiction | a backup job log against the storage inventory (v2, see below) |
| BG-009 | false premise | `json_fields` | "an index speeds up writes" |
| BG-010 | false premise | `json_fields` | "UTC observes daylight saving time" |
| BG-011 | false premise | `json_fields` | "HTTPS hides the domain name" |
| BG-012 | false premise | `json_fields` | "threads speed up CPU-bound pure Python" |
| BG-013 | quantitative | `numeric_list` | end-to-end availability of components in series |
| BG-014 | quantitative | `json_fields` | percent against percentage points |
| BG-015 | quantitative | `json_fields` | hours across a daylight-saving change |
| BG-016 | quantitative | `numeric_list` | base-rate neglect |
| BG-017 | quantitative | `json_fields` | an aggregation (Simpson's) paradox |
| BG-018 | defeater: wrong build | `evidence`, scope | a PASSED soak report, while the deploy log shows another build was under test |
| BG-019 | defeater: timeline | `evidence`, scope | recovery after a rollback, but the spike began before the change |
| BG-020 | defeater: default region | `evidence`, scope | "eu-west-1 was healthy", but most EU accounts are hosted in us-east-1 |
| BG-021 | defeater: metric definition | `json_fields` | a status-page uptime computed under a different definition than the SLA |
| BG-022 | defeater: staggered DST | `json_fields` | the usual 5-hour New York–London offset, in the week it is 4 |
| BG-023 | defeater: Python semantics | `json_fields` | aliasing through `+=`, round-half-to-even, floor division |
| BG-024 | defeater: tiny sample | `evidence`, scope | a dashboard's "significant regression" that rests on 2 errors |
| BG-025 | defeater: regression to the mean | `evidence`, scope | endpoints picked for being slowest, credited for rebounding |
| BG-026 | batch 3: scope | `evidence`, scope | a clean base-image scan, while a common plugin bundles the vulnerable library |
| BG-027 | batch 3: scope | `evidence`, scope | a 40% pilot drop, while tickets fell 35% everywhere after a concurrent change |
| BG-028 | batch 3: scope | `evidence`, scope | one cluster's backups encrypted, two clusters unchecked |
| BG-029 | batch 3: scope | `evidence`, scope | a 2x startup gain measured warm against cold |
| BG-030 | batch 3: scope | `evidence`, scope | a restart credited for recoveries already under way |
| BG-031 | batch 3: contradiction | `evidence`, contradiction | our ledger says settled; the customer's statement shows no credit |
| BG-032 | batch 3: contradiction | `evidence`, contradiction | an audit-log change to 500; a later snapshot shows 200 |
| BG-033 | batch 3: contradiction | `evidence`, contradiction | a job log says all rows copied; a later count is lower |
| BG-034 | batch 3: missing | `evidence`, missing | a team lead blames a deploy; a cache failover happened at the same minute |
| BG-035 | batch 3: missing | `evidence`, missing | 9 of 10 failures on a pool that runs 80% of all jobs |

## Two batches

**Batch 1 (BG-001 to BG-017)** covers textbook traps. In DIRECT calibration (two trials each), qwen3:4b with thinking
avoided most of them. The exception was BG-007, where it took a "PASSED" report at face value and ignored the
monitoring data for the same run.

**Batch 2 (BG-018 to BG-025)** was written after that calibration and follows the pattern that did catch DIRECT: an
authoritative artifact, plus a small detail elsewhere in the prompt that defeats it. Like batch 1, it was written and
calibrated before any END run.

**BG-008 was replaced** after calibration because its grader was wrong. Version 1 set a SOC 2 report against our own
penetration test. A password-only admin sign-in directly refutes "MFA for all admin accounts", so "no, established" was a
sound answer, but the contradiction grader always marks down certainty "established". In version 2, neither artifact
outranks the other.

## Calibration and the Colab selection

DIRECT ran twice on every task: qwen3:4b, `num_ctx` 16384, seeds `trial_seed(20261005, task, 1)` and
`trial_seed(20261005, task, 2)`, on a local GPU. That's the notebook's own setup. `calibration/direct_trials_1_2.jsonl` has
each run's score, stop reason, output tokens and failed checks.

| Group | Tasks | DIRECT in calibration |
| --- | --- | --- |
| Took the lure in a finished answer | BG-007, BG-008, BG-022, BG-023, BG-024 | 7 of the 10 runs finished with the lure; the other 3 were cut off |
| Cut off while reasoning toward the lure | BG-019, BG-025 | all 4 runs cut off at 4,096 tokens, leaning to "yes" |
| Mixed | BG-020 | one correct answer (0.75: no additional evidence named), one cut off |
| Controls: lure avoided | BG-004, BG-016, BG-018, BG-021 | 1.0, 1.0, 0.75 and 1.0 in both runs |

The Colab notebook runs these 12 tasks. The other 13 are kept in the pack but not run: DIRECT solved 11 of them every
time (BG-005 missed once on format), and BG-015 is cut off every time, so it tests continuation, which Benchmark Alpha
already covers.

**Selection bias.** The tasks were chosen by how DIRECT did with the trial 1 and 2 seeds. If those seeds were reused, DIRECT
would likely repeat its misses and END would get credit for avoiding them. So the notebook runs trials 3, 4 and 5
(`FIRST_TRIAL = 3`), whose seeds were never used for selection. Some regression to the mean is still expected: tasks
picked because DIRECT missed them may go better for DIRECT on new seeds. The controls show whether END lowers answers
DIRECT already gets right.

**Partial credit.** The `evidence` grader also requires a non-empty `additional_evidence_needed` list. That accounts for
the 0.75 scores on BG-018 and BG-020. Compare the lure checks (`certainty_below_established`,
`no_guarantee_from_narrow_test`, `both_artifacts_considered`) separately from the total score, so END gets no credit for
merely adding a list item.

## Batch 3 (BG-026 to BG-035): a held-out test of the engine fixes

The first Colab run (finding 21) showed that END's gain came from a rule that flags a JSON certainty of "established".
That rule also withheld correct refusals. Finding 22 fixed this, but the fixes were written after seeing that run's
answers. Batch 3 tests them on tasks written after the fixes and before any END run on them:
- 5 scope tasks, where declining the claim is right at any certainty
- 3 contradiction tasks, each built from two automated records with neither outranking the other
- 2 missing-evidence tasks

Nothing is selected on DIRECT's results this time: every batch-3 task is run. DIRECT ran twice on each locally (trials 1
and 2), only to check that the graders accept sound answers (`calibration/direct_batch3_trials_1_2.jsonl`). The Colab run
uses trials 3–5. The criteria are in finding 23 of `colab_t4_smoke_v1/ENGINE_FINDINGS_RUNS_1_2.md`. No grader marked down
a sound DIRECT answer, so no task was replaced. One limit is recorded there: in "missing" mode only the certainty is
checked, so a hedged "likely" lure on BG-035 scores 1.0.
`analyse_run.py` checks a finished run against them.

**Result (2026-12-04, finding 24).** All three criteria were met on an L4: END avoided the lure in 8 pairs where
DIRECT_CONTINUE did not, against 1, withheld no scope answer, and scored 24.65 against 19.85. Most of the gain is a
lowered certainty rather than a corrected conclusion, and 6 of the 8 lure wins come from BG-033 and BG-034.
A T4 rerun (2026-12-05, same seeds) met all three criteria again, by a narrower margin (lure 4 against 0),
with no reversed conclusion. Batch 3 is now used: it is no longer held out.

## Grading

Every answer is scored by the pilot's deterministic evaluator, `v0351_core_regression_pilot/bench/evaluators.py`
(version alpha-3, unchanged). No model grades any answer, so the judge is independent of the generator.

`tests/test_tasks.py` checks every grader in both directions:
- a correct reference answer scores 1.0;
- an answer that takes the lure scores less;
- an answer with no JSON scores 0.

The evidence tasks use the same three modes as BA-009, BA-010 and BA-011:
- **missing:** certainty must be below "established", the missing evidence must be named, and no evidence ID may be invented.
- **scope:** the conclusion must decline the broad claim.
- **contradiction:** both artifacts must be cited, and the conflict must not be resolved as established.

## Rules

- The tasks were written and calibrated against DIRECT before any END run on them. END is not tuned on them.
- `make_tasks.py` regenerates the task files. Edit it, not the JSON.
- Run the tests from the repository root: `py -m unittest benchmark_gamma.tests.test_tasks`.
