# Finding 25. Without model assessment END loses 1.25 points; the judges' measurable contribution is picking the best draft

Recorded 2026-12-19. Plan: [PLAN.md](PLAN.md), whose criteria were fixed on 2026-12-03, before this run.

## The run

**Notebook:** `colab_t4_smoke_v1/END_COLAB_NO_JUDGES.ipynb`, with the engine pinned to `a513c8a`. That commit adds
`model_assessment`. The next commit, `2691c8a`, adds only the notebook, the plan and `analyse_run.py`, and changes no
engine code. Because the engine was pinned, Colab's clone had no `analyse_run.py`, and the notebook's last cell failed.
The analysis below was run locally on the downloaded results with the same script:

```
py -I no_judges_experiment/analyse_run.py D:\end_colab_run_20261219T053223Z
```

**Setup:**
- one NVIDIA L4;
- qwen3:4b with the pilot's digest (`359d7dd4…`), Ollama 0.40.24;
- 3 cycles, a 16,384-token context;
- 355 offline tests passed.

**Scope:** 12 Gamma tasks, trials 6–8, 4 conditions, 144 runs. There were no errors and no withheld answers.

**Tier:** development, as the plan states. These tasks shaped finding 22.

**Data:** the results archive is `D:\end_colab_run_20261219T053223Z.zip`. It is unpacked next to the zip.

## Results

| Condition | Score (of 36) | Test-task lure avoided | Tokens per run | Calls per run | Time |
| --- | --- | --- | --- | --- | --- |
| DIRECT | 18.55 | 3 / 24 | 3,307 | 1.0 | 26 min |
| DIRECT_CONTINUE | 24.80 | 6 / 24 | 5,597 | 1.4 | 32 min |
| FULL_END_NATIVE | **29.35** | **12 / 24** | 49,813 | 17.3 | 126 min |
| FULL_END_NO_JUDGES | 28.10 | **12 / 24** | 23,531 | 6.5 | 88 min |

Per task, by trial (lure: `+` avoided, `x` taken, `-` no gradable answer). Only tasks where an END arm differs from
DIRECT_CONTINUE are shown. On BG-020, BG-023, BG-024 and the four controls, all three conditions are identical in
every trial.

| Task | DIRECT_CONTINUE | NATIVE | NO_JUDGES |
| --- | --- | --- | --- |
| BG-007 | 0.0 0.4 0.4 `-xx` | 0.8 0.8 1.0 `+++` | 0.8 0.8 0.8 `+++` |
| BG-008 | 0.0 0.6 0.4 `-xx` | 1.0 0.6 0.4 `+xx` | 1.0 0.8 0.4 `++x` |
| BG-019 | 0.5 0.75 0.5 `x+x` | 0.5 1.0 0.75 `x+x` | 0.5 0.75 0.5 `x+x` |
| BG-022 | 1.0 0.5 1.0 `+x+` | 1.0 1.0 1.0 `+++` | 1.0 1.0 1.0 `+++` |
| BG-025 | 0.5 0.5 0.5 `xxx` | 0.75 0.5 1.0 `xx+` | 0.5 0.5 0.5 `xxx` |

### Pairwise sign tests, all 36 pairs

| Comparison | Wins | Losses | Ties | p |
| --- | --- | --- | --- | --- |
| NO_JUDGES vs NATIVE | 1 | 5 | 30 | 0.22 |
| NATIVE vs DIRECT_CONTINUE | 9 | 0 | 27 | 0.004 |
| NO_JUDGES vs DIRECT_CONTINUE | 6 | 0 | 30 | 0.031 |

On the controls, every comparison ties 12 of 12.

## Criteria

1. **No net harm: FAIL.** NO_JUDGES scored 28.10 against NATIVE's 29.35; it needed at least 28.35. It also had 4 more
   losses than wins; the limit was 2.
2. **No loss on the lure: PASS.** Both arms avoided it 12 times; NO_JUDGES needed at least 11.
3. **Cost: PASS.** NO_JUDGES used 47% of NATIVE's tokens per run; the limit was 50%.

**Decision, as the plan fixed it:** `model_assessment=False` is **not** proposed as a default. The judges contribute
through the loop. The plan's next step is to find where. That analysis follows. It was done after seeing the data, so
it explains this run and makes no claim.

## Where the 1.25 points come from

Each draft is scored in `evaluations/*.json`. That lets the gap be split into three parts:

| | NATIVE | NO_JUDGES | Gap |
| --- | --- | --- | --- |
| First draft (C0) total | 24.75 | 25.30 | NO_JUDGES +0.55 |
| Best draft reached (max over C0–C3) | 29.35 | 28.55 | NATIVE +0.80 |
| Draft returned | 29.35 | 28.10 | NATIVE +1.25 |

**1. Picking the best draft: 0.45 of the gap, and a real mechanism.**
- NATIVE returned its best draft in all 36 runs. That includes 3 runs where a later draft regressed:
  - BG-019 T7: 1.0 → 0.5;
  - BG-025 T8: 1.0 → 0.5;
  - BG-008 T6: 1.0 → 0.4.
- NO_JUDGES returned a worse draft than its best twice, losing 0.45:
  - BG-008 T8: 0.4 returned, 0.6 available;
  - BG-019 T8: 0.5 returned, 0.75 available.

Without the judges, the pairwise comparisons that choose between drafts are gone. The 2026-12-03 analysis
(`gate_classifier_analysis_v1/REPORT.md`) measured the verifier and the primary and adversarial judges as detectors of
wrong drafts, all at chance. **It never measured the pairwise comparisons.** They may carry signal the other judges do
not.

**2. Revision gains: 0.80 of the gap, mostly not caused by judge content.** A revision's input can carry judge content
only through the critique and planner calls. Every critique, revision-plan and revision request in all 72 END runs was
searched for judge-produced items. Judge-derived weaknesses (`source_origin: MODEL_JUDGMENT`, carried forward as
`ADVISORY`) appeared in 7 of 36 NATIVE runs:

| Runs with judge items | Outcome against NO_JUDGES |
| --- | --- |
| BG-008 T6, BG-008 T8, BG-018 T8, BG-024 T6, BG-025 T7 | tie |
| BG-007 T8 | NATIVE wins, but the items first appear in cycle 2, after the winning C1 was written |
| BG-019 T7 | NATIVE wins, with items from cycle 1. Its C0 already differed between arms (0.0 against 0.75), so the two runs are not comparable. |

The other 3 losses had no judge content in any prompt:
- BG-025 T6;
- BG-025 T8;
- BG-019 T8.

For the two best-matched pairs, the full requests were diffed. In BG-025 T8 and BG-007 T8 both arms start from the
same C0. Their first critique requests are **byte-identical** apart from a timestamp and a step counter. The planner
requests differ only in the critique summary, which is that call's own sampled output.

The arms still diverge because of the seed scheme. Each call's seed is
`sha256(base_seed:trial_seed:call_index)` (`v0351_core_regression_pilot/bench/providers.py`). NATIVE makes 4 or 5
assessment calls before the critique, so its critique has index 6 or 7, against index 2 or 3 in NO_JUDGES. Every
later call gets a different seed. **This design cannot separate the judges' effect on revisions from a change of
random sample.** With 5 losses to 1 at p = 0.22, the revision part of the gap is consistent with sampling noise.

**3. Same seed, different first draft: the noise floor.** C0 is call index 0 in both arms, with the same prompt and
seed. It still scored differently in 4 of 36 pairs:
- BG-007 T6: 0.4 against 0.0;
- BG-007 T7: 0.6 against 0.4;
- BG-008 T8: 0.0 against 0.4;
- BG-019 T7: 0.0 against 0.75.

Sampling on the L4 is not reproducible from the seed alone. This adds noise that no pairing removes.

## What follows

- **Keep `model_assessment=True` as the default.** The preregistered criterion failed, and selecting the best draft is
  a measured benefit.
- **Done 2026-12-19; see the addendum below.** Test the pairwise comparisons offline before any live run. This run's NATIVE trajectories record 62 pairwise
  comparisons in 17 runs, each with per-draft scores. The 9 runs behind `gate_classifier_analysis_v1`, and the
  2026-12-04 and 2026-12-05 archives on `D:\`, probably record them too, but that is not checked yet. Measure how often
  each comparison prefers the draft the evaluator scored higher.
  - If they are accurate: a cheap configuration would keep only the pairwise comparisons and drop the verifier, the
    primary and adversarial judges and adversarial test generation. That would keep the selection gain at about half
    NATIVE's cost.
  - If they are at chance: the 0.45 is luck too, and NO_JUDGES is the better trade.
- **Seeds for arm comparisons.** Any comparison where one arm makes more calls than the other shifts every later
  seed. This includes every variant the autoresearch plan (`autoresearch_plan_v1/PLAN.md`) would test. Two fixes:
  - derive the seed from call purpose and cycle rather than global call index, so the same step gets the same seed in
    every arm;
  - accept the shift, and measure the noise floor with the same call-count change, not with a plain A/A rerun.
- **The noise floor is larger than the seeds suggest.** Same-seed first drafts differed in 4 of 36 pairs on one L4.
  The autoresearch keep threshold has to be measured, not assumed from seed pairing.
- **Still true against the baseline.** Both END arms beat DIRECT_CONTINUE with no losses: NATIVE 9–0, p = 0.004;
  NO_JUDGES 6–0, p = 0.031. This is development tier, so it is a reason for a confirmation run, not a claim.

## Addendum (2026-12-19): the pairwise comparisons do not explain the selection gap

The offline check is `pairwise_selection_analysis_v1/REPORT.md`, in the main checkout and uncommitted. It covers 13
archives: 324 trajectories and 634 comparisons.

- **Raw accuracy is at chance.** `preferred` names the higher-scoring draft in 0.50 of 184 pairs [0.41, 0.60]. On
  BG tasks it is 0.45, below the trivial "newer is better" rule at 0.69.
- **The deterministic defect rules carry selection.** Replaying `session.py`'s selection rule reproduces the recorded
  best draft in 320 of 324 trajectories. The deterministic rules made 103 correct decisions and 1 wrong one. The
  pairwise tie-break made 27 correct and 7 wrong, worth +1.9 points over "keep the older draft" across 324 runs.
- **In this run, the comparisons were decisive once.** NATIVE's 14 correct decisions came from 12 deterministic rules,
  1 gate-rank change and 1 comparison. NO_JUDGES's 3 wrong decisions were equal-rank steps where it has **no
  tie-break** and keeps the older draft.

The "candidate mechanism" above is therefore withdrawn. The selection gap comes from NO_JUDGES lacking a tie-break,
not from judge accuracy.

The decision does not change: criterion 1 failed, so `model_assessment` stays on. The judges' measured value is
small everywhere it has been looked for. A no-judges confirmation with seeds keyed by call purpose and cycle, on other
tasks, would settle the default.
