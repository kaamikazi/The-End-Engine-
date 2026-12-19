# Results: the noise floor (finding 26)

Run `20261219T102651Z`. Commit `f74fac2`, on an NVIDIA L4 with Ollama 0.40.24. qwen3:4b's model build (digest `359d7dd4…`)
matches the pilot's. `seed_scheme="purpose"`. The 365 offline tests passed.

All 96 runs finished, with no errors, missing scores or withheld answers. The run took 5.5 hours. The analysis was run
again locally with `analyse_noise.py` and matches the notebook's output byte for byte. The files are
`analysis_20261219.txt` and `noise_metrics_20261219.json`; the input check is in `inputs_20261219.txt`.

These are development-tier tasks. The numbers set thresholds and choose the next step; they are not claims about END.

## The preregistered results (`PLAN.md`)

| Arm | Score (24 runs) | Lure avoided (test, of 16) | Tokens per run | Calls per run |
| --- | --- | --- | --- | --- |
| NATIVE_A | 20.05 | 10 | 47,860 | 17.9 |
| NATIVE_A_REPEAT (same seeds) | 20.15 | 12 | 57,277 | 19.9 |
| NATIVE_B (other seeds) | 19.15 | 9 | 47,632 | 17.8 |
| NO_JUDGES (NATIVE_A's seeds) | 20.30 | 10 | 25,570 | 6.4 |

Each row below is compared with NATIVE_A, over 24 task × slot pairs:

| Comparison | Differing pairs | Wins / losses | Total difference | Pair SD | 95% sign-flip threshold |
| --- | --- | --- | --- | --- | --- |
| NATIVE_A_REPEAT | 6 | 3 / 3 | +0.10 | 0.117 | **T_same = 0.90** |
| NATIVE_B | 7 | 2 / 5 | −0.90 | 0.151 | **T_diff = 1.50** |
| NO_JUDGES | 4 | 2 / 2 | +0.25 | 0.128 | — |

**The keep threshold for autoresearch is T_diff = 1.50.** It applies to these 12 tasks with 2 seeds per variant. A
variant must gain more than 1.5 points in total over the current best to be kept.

**The judges.** D = NATIVE_A − NO_JUDGES = −0.25, which is within ±1.50. PLAN.md's reading for this case: there is no
evidence on these tasks that the judges change the score. Together with finding 25, this is the case for the
confirmation run on untouched tasks, Gamma batch 4. No default changes before that.
- Cost, reported only: NO_JUDGES used 53% of NATIVE_A's tokens and 36% of its calls.
- It took 60 minutes against NATIVE_A's 84.

## Why same-seed runs still differ (`check_inputs.py`)

PLAN.md expected the rerun to be close to deterministic, and NO_JUDGES's first critique to have an identical input.
Neither held. There are two separate causes.

**1. The GPU is not deterministic from the seed.**
- C0 text was identical in 17 of 24 rerun pairs, compared with 32 of 36 in finding 25.
- In all 7 pairs that differed, the prompt, context and seed were byte-identical. Output lengths still differed, by
  up to 1,496 tokens (BG-021 S0: 2,199 against 3,695).
- So no change to the engine can make END's runs repeatable on this setup. The variation comes from Ollama/llama.cpp
  on the L4.

**2. The engine puts a wall-clock timestamp into model inputs.**
- `render` serialises the request context into the prompt (`v0351_core_regression_pilot/bench/providers.py:132`).
- The candidate object in that context carries `created_at` (`end_engine/core/state.py:101`). The timestamp therefore
  reaches the model in every verification, critique and revision-plan call: 484 of 484 such calls in this run.
- Those calls cannot repeat between runs, whatever their seed.
- The first critique also differed between NATIVE_A and NO_JUDGES in `question.parent_step`, a ledger step counter
  that the judge calls advance (41 against 20).
- So in all 13 pairs, NO_JUDGES's first critique had the same seed and the same instruction text but a different
  input, and 0 of 13 responses were identical.

**Neither cause changes the preregistered results.** The rule uses the measured spread of the score whatever its
source, and T_diff is the threshold the plan fixed. But PLAN.md's statement that NO_JUDGES and NATIVE "draw the same
seed at every shared step" holds only for the seed. From the first post-draft call on, their inputs differ.

## What this means for the autoresearch plan

- **P4 is done.** The keep threshold is T_diff = 1.50 on these 12 tasks × 2 seeds. For other task sets, the pair SD
  is about 0.15 per task × slot pair.
- **The lure guard needs an allowance.** The same configuration avoided the lure 9, 10 and 12 times of 16. Against
  NATIVE_A, the reseeded copy dropped by 1, so a guard of "lure-avoided count does not drop" rejects unchanged
  configurations on seed noise alone. A suggested replacement, to be fixed in P3 before the first variant: "drops by
  no more than 3".
- **The token guard holds.** A plain rerun used 1.2× NATIVE_A's tokens, inside the 1.5× guard.
- **Finding 25 in this light.** Its NO_JUDGES-vs-NATIVE gap was 1.25 over 12 tasks × 3 seeds. Scaled to 3 seeds
  (×√1.5), T_diff is about 1.8, so that gap is within seed noise. This rescaling is not preregistered.
- **The timestamp fix is optional.** Removing `created_at` and `parent_step` from model-facing context would remove
  noise the engine adds itself. It would not make runs deterministic, because of cause 1. It also changes what the
  model sees, so the threshold would have to be measured again afterwards.
