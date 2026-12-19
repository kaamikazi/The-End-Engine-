# END's gate and model judges as classifiers of draft correctness

Date: 2026-12-03. **This analysis is offline: no model was called and no engine code was changed.** Script: [extract_and_score.py](extract_and_score.py). Per-draft data: [candidates.csv](candidates.csv). All numbers: [metrics.json](metrics.json).

## Question

Each draft END produces gets judged by:
- a gate decision;
- an LLM verifier;
- a primary judge and an adversarial judge;
- the engine's own deterministic checks.

The frozen task evaluator gives each draft a score. If these signals work, they should tell wrong drafts from correct ones. This report asks how well each one does. The method follows the papers this session reviewed: SHADE-Arena and Egler, Schulman & Carlini 2025. It treats the gate as a classifier and reports detection rate, false-alarm rate and AUC.

## Data

- **Runs:** 9 recorded Colab runs, archived in `D:\end engincolab\end_colab_run_2026112[5-8]*`, `…1130…` and `…1203…`. Graded runs 1–3, both trials runs and the three 12-task runs are on BA tasks. The 2026-12-03 run is on BG tasks.
- **Drafts:** 475 FULL_END_NATIVE drafts from 180 END runs over 24 tasks. Of those, 201 are wrong and 274 correct. There are also 36 structured-mode drafts, reported separately in `metrics.json`.
- **Definitions:**
  - "Wrong" means the evaluator scored the draft below 1.0.
  - "Flagged" means the signal says the draft is not ready.
  - AUC is the probability that the signal rates a randomly chosen wrong draft below a randomly chosen correct one. 0.5 is chance.
  - The 95% intervals are bootstrapped by resampling tasks, because drafts from one task are correlated.

## Results (native mode, all 475 drafts)

| Signal | Catches wrong drafts (TPR) | Flags correct drafts (FPR) | AUC [95% CI] |
| --- | --- | --- | --- |
| Gate: anything but ACCEPT | 99% | **93%** | — |
| Gate, ordinal (ACCEPT > advisory-only BLOCK > grounded BLOCK/REVISE) | — | — | **0.83** [0.71, 0.90] |
| Gate reasons from deterministic engine checks only¹ | **79%** | **5%** | — |
| Verifier `passed=False` | 99.5% | 98% | 0.53 [0.38, 0.65] (score) |
| Primary judge not PASS | 25% | 32% | 0.40 [0.26, 0.55] (mean dims) |
| Adversarial judge not PASS | 88% | 83% | 0.52 [0.43, 0.62] (mean dims) |

¹ The three deterministic reasons are format violation, ambiguous answer region, and epistemic status exceeding the evidence.

### 1. All of the gate's useful signal comes from the deterministic checks

- **Deterministic reasons:** 79% of wrong drafts caught at a 5% false-alarm rate.
- **Adding the model-derived reasons** (high-severity weaknesses, untested assumptions, model negatives) catches **one** more wrong draft: 79.1% against 78.6%.
- **"Unresolved high-severity weaknesses remain" looks strong but isn't independent.** It reads 72 wrong against 11 correct. But 82 of its 83 occurrences come with a deterministic reason. Of the 43 wrong drafts the deterministic checks miss, it catches 1.
- **The advisory-only reason doesn't separate wrong from correct.** "Assessment requires evidence; advisory model negatives do not establish candidate failure" is on 215 correct drafts and 38 wrong ones. That's 85% correct, close to the 58% base rate of correct drafts. Finding 13's "BLOCKED on correct drafts" is the general case, not a few exceptions.

### 2. The three model judges score no better than chance

- **Every model signal's 95% interval contains 0.5.**
- **On BG tasks the primary judge is inverted:** AUC 0.22 [0.02, 0.37]. It scores wrong drafts *higher* than correct ones.
- **Even on the harder sub-question, the judges add nothing.** Among the 253 drafts that pass every deterministic check and were blocked only on advisory grounds (38 wrong, 215 correct), the AUCs are 0.49 (verifier), 0.37 (primary) and 0.53 (adversarial). This is exactly where an independent check is needed, and the judges contribute nothing there.
- **They don't rank drafts either.** The verifier fails 98% of correct drafts, and its scores cluster on a few values (0.5, 0.8, 0.2, 0.6).
- **The judges are qwen3:4b judging qwen3:4b.** The configuration records `different_model_identity: false`. These results hold for that same-model setup only, not for model judges in general.

### 3. The wrong drafts that get through are partial-credit content errors

- **43 wrong drafts pass every deterministic check.** Most score 0.5–0.8 rather than 0.
- **They cluster on a few tasks:** BA-007 (7), BA-010 (5), BG-007, BG-024 and BG-025 (4 each), BA-006 (3) and BG-023 (3).
- **What they are:** wrong values in a structured answer. For example, BA-006 T1 C3 used `payment_id` as the dedup key where the correct key is `event_id`. Format and epistemic checks can't see errors like this.
- **Accepted wrong drafts are rare.** Only 2 of 201 wrong drafts reached ACCEPT: BA-008 T1 C0 in trials run 2, and BA-006 T1 C3 in the continuation run (finding 17).

### 4. Robustness

- **The pooled pattern holds on these subsets:** BA only (387 drafts), BG only (88), first drafts only (180) and revisions only (295). The gate's ordinal AUC stays between 0.79 and 0.88, and no model judge's interval excludes 0.5 in the positive direction.
- **Per run, the verifier is the exception** (`metrics.json → per_run_native`):
  - The gate's AUC ranges from 0.73 to 0.96.
  - The primary and adversarial judges stay between 0.22 and 0.65 in every run.
  - The verifier scores 0.66–0.90 on the five early 4-task runs (14–43 drafts each), then falls to 0.38–0.57 on the three 12-task runs and the BG run.
  - Those 4-task runs contain BA-009's format failures. Most likely the verifier there was tracking format breakage that the deterministic checks already catch, but that is not established. The early runs are small, and the samples are too small for per-run intervals to mean much.
- **Deterministic false alarms, 14 correct drafts:**
  - 11 are epistemic-status flags on correctly cautious answers ("No, the evidence does not cover…"). These come from the same negation weakness as finding 6.
  - 1 is a format flag.
  - 2 are ambiguous-region flags.

## What this means

1. **As detectors, the verifier and both judges cost calls and add no information.** Each evaluation runs four of these model calls: verification, adversarial tests and two judges. Finding 17's cost breakdown counts the same four. On this evidence they could leave the gate or stop decision without losing any accuracy.
2. **This analysis doesn't show they're useless to the loop.** Their findings also feed critique and revision planning, and this analysis measured them only as detectors. Whether revisions get worse without them needs a graded run: same tasks, judges removed from the gate and stop logic, with critique left unchanged.
3. **The 43 escaping wrong drafts need task-specific executable checks, not more model opinion.** One example is validating each field of a structured answer against constraints stated in the task. SHADE-Arena's suggestions, averaging repeated queries and better prompts, reduce noise. They can't create a signal where the AUC is 0.5, so repeated sampling isn't worth testing first.
4. **Fix the 11 epistemic false alarms on negated, cautious answers.** These are the deterministic checks' main false-positive source.

## Limitations

- **All BA tasks are DEVELOPMENT tier** (`evaluation_policy_v1/TASK_REGISTRY.json`). Several engine checks were designed on them, so the deterministic checks' 79% / 5% likely overstates how they'd do on new tasks.
- **BG tasks are not in the task registry.** Their tier and origin need recording.
- **Drafts within a run aren't independent.** The task-level bootstrap allows for task clustering, not for clustering within a run.
- **"Wrong" is a binary cut at 1.0.** A 0.8 draft counts the same as a 0.
- **Same-model judges only.** A different or larger judge model was not tested.
