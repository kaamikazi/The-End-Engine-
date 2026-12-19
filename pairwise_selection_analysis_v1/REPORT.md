# END's pairwise draft comparisons: accuracy, and which rule picks the best draft

Date: 2026-12-19. **Offline: no model was called and no engine code was changed.**
Script: [analyse.py](analyse.py). Per-comparison data: [pairs.csv](pairs.csv). Per-selection-step data:
[steps.csv](steps.csv). All numbers: [metrics.json](metrics.json).

## Question

Finding 25 (`no_judges_experiment/RESULTS.md` on `codex/no-judges-arm`) found that NATIVE always returned its best
draft, while NO_JUDGES missed twice. Together those cost 0.45 points. It suggested that the pairwise comparisons
might be the judges' real contribution, because the 2026-12-03 classifier analysis never measured them. This report
measures them.

## Data

The data is the NATIVE and other model-assessment END runs from 13 Colab archives:
- the 9 runs of `gate_classifier_analysis_v1`, unpacked to `D:\end_colab_runs_extracted\`;
- the 2026-12-04 run and both 2026-12-05 runs;
- the 2026-12-19 no-judges run.

In total that is 324 trajectories and 634 recorded comparisons, 206 of them between drafts the evaluator scored
differently, across 17 tasks. NO_JUDGES runs are left out, because they make no comparisons.

Confidence intervals are 95%, bootstrapped by resampling tasks.

## A. Raw accuracy: at chance

The question: is `preferred` the draft the evaluator scored higher? Only pairs with different scores count, and
only where `preferred` names one of the two drafts.

| Comparisons | Pairs | Preferred is correct | "Always prefer the newer draft" |
| --- | --- | --- | --- |
| All | 184 | **0.50** [0.41, 0.60] | 0.57 [0.44, 0.70] |
| Parent vs revision | 141 | 0.53 [0.45, 0.61] | 0.65 [0.55, 0.74] |
| Current best vs new draft | 43 | 0.40 [0.20, 0.59] | 0.32 [0.15, 0.59] |
| BA tasks | 90 | 0.56 [0.41, 0.70] | 0.46 [0.29, 0.72] |
| BG tasks | 94 | **0.45** [0.34, 0.54] | **0.69** [0.61, 0.78] |

The comparisons tell better drafts from worse ones at chance, like the verifier and judges before them. On BG tasks
they do worse than the trivial "newer is better" rule. Their net labels carry no signal either. Of 62 comparisons
labelled `SEVERE_REGRESSION`, the newer draft actually scored higher in 9, lower in 6, and the same in 47.

## B. What actually picks the best draft

The selection rule of `end_engine/quality/session.py` was replayed from each trajectory's recorded gate decisions,
deterministic defects and comparisons. **The replay reproduced the recorded best draft in 320 of 324
trajectories.** The 4 mismatches are one each in the earliest four archives (2026-11-25 and 11-26). Those archives probably predate
later fixes to the selection rule. Those 4 are left
out below.

Each decision is scored as better, worse or equal: did it keep the draft the evaluator scored higher?

| Deciding rule | Decisions | Better | Worse | Equal |
| --- | --- | --- | --- | --- |
| Deterministic: the new draft has fewer defects, so switch | 95 | 63 | 1 | 31 |
| Deterministic: the new draft has more defects, so keep | 70 | 40 | 0 | 30 |
| Gate ranks the new draft higher, so switch | 15 | 3 | 1 | 11 |
| Gate ranks the new draft lower, so keep | 22 | 4 | 2 | 16 |
| **Pairwise comparison (equal gate rank and defects)** | 265 | 27 | 7 | 231 |

- **The deterministic defect rules do almost all the useful selection:** 103 correct decisions and 1 wrong. NO_JUDGES
  has them too.
- **Gate rank** (partly judge-driven): 7 correct, 3 wrong.
- **The pairwise tie-break** decided 34 steps where the scores differed: 27 right, 7 wrong. 5 of the 27 were steps
  where the comparison named neither draft, so the engine kept the older one by default. Where the comparison did
  pick one, it was right 22 times out of 29. That is better than its raw accuracy in A. With 34 decisions over 13
  archives, the difference may be chance.

**Counterfactual on the 265 tie-break steps,** in summed score of the draft kept:

| Tie-break rule | Summed score |
| --- | --- |
| pairwise comparison (NATIVE) | 206.1 |
| keep the older draft (NO_JUDGES's behaviour) | 204.2 |
| take the newer draft | 200.1 |
| best possible | 208.9 |

Across 324 runs, the pairwise tie-break gains **1.9 points** over keeping the older draft. That is about 0.006 points
per run.

## C. The finding 25 run in particular

| Arm | Better decisions | By which rule | Worse decisions |
| --- | --- | --- | --- |
| NATIVE | 14 | 12 deterministic, 1 gate rank, 1 pairwise | 0 |
| NO_JUDGES | 9 | all 9 deterministic | 3 |

NO_JUDGES's 3 worse decisions (2 runs) were all equal-rank steps with no comparison, where the newer draft scored
higher and the older was kept:
- BG-008 T8: kept 0.4, newer drafts scored 0.6;
- BG-019 T8: kept 0.5, newer draft scored 0.75.

**So finding 25's selection gap does not come from pairwise judgment.** In that run the comparisons were decisive
only once. The gap comes from NO_JUDGES having **no tie-break at all**: at equal gate rank it always keeps the older
draft. On those 3 steps a coin flip would have done as well, in expectation, as a comparator with the accuracy
measured in A.

## What follows

1. **Don't build a "pairwise comparisons only" configuration on this evidence.** The comparisons are at chance as
   judgments (A). Across 13 archives their net value as a tie-break is +1.9 points in 324 runs (B).
2. **What carries draft selection is the deterministic defect rules,** and they need no model call.
3. **For runs without model assessment, the tie-break rule is the open choice.** Measured on the NATIVE tie-break
   steps, "keep the older draft" does better than "take the newer" (204.2 against 200.1). On BG tasks alone, the
   raw pairs favour newer (0.69). This is a ready-made Loop 0 experiment for the autoresearch plan
   (`autoresearch_plan_v1/PLAN.md`): candidate tie-break rules can be replayed on `steps.csv` in seconds. Any rule
   chosen there is still development-tier until confirmed live.
4. **Finding 25's decision stands** (`model_assessment` stays on, because criterion 1 failed). But the judges'
   measured value is now small everywhere it has been looked for:
   - detection: at chance (`gate_classifier_analysis_v1`);
   - comparisons: at chance (A);
   - selection: +1.9 points in 324 runs (B);
   - revision content: indistinguishable from the seed shift (finding 25).

   The next step that would settle the default is a no-judges confirmation run with seeds keyed by call purpose and
   cycle. That removes the seed shift. It should run on tasks other than these 12.
