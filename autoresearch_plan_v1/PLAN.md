# Autoresearch for the END Engine — plan v1

Status: **DRAFT, not started.** Written 2026-12-19. No code, run or task was changed to write it.
Inspiration: [karpathy/autoresearch](https://github.com/karpathy/autoresearch).

## The idea

In autoresearch, an agent improves a training script on its own, overnight. Each experiment goes like this:

1. It edits `train.py`.
2. It trains for a fixed 5 minutes.
3. It reads one number, `val_bpb`.
4. It keeps the change with a git commit if the number got lower. Otherwise it throws the change away with `git reset`.
5. It repeats, about 12 times an hour.

Two other files frame the loop. `prepare.py` holds the data and the scoring code, and the agent may not edit it.
`program.md` holds the human's instructions to the agent.

This plan adapts that loop to END. The agent edits the engine, a locked scorer runs the result, and only changes that
beat the noise and break no guard are kept.

## What carries over and what does not

| | autoresearch | END today |
| --- | --- | --- |
| Score | `val_bpb`: one objective number, low noise | Task evaluator score. A single trial moves ±0.5 from sampling alone (evaluation policy, Part B). |
| Time per experiment | 5 minutes | One END run takes about 5.7 minutes on a T4: Gamma took 206 minutes for 36 END runs. 16 runs take 1–1.5 hours. |
| What the agent edits | `train.py` | Not defined yet. See "Editable surface" below. |
| What is locked | `prepare.py`, but only by instruction | Not defined yet. Here it must be enforced, not just asked for. See "Locked scorer". |
| Model signals | none | The qwen3:4b verifier and judges score at chance (AUC 0.40–0.53, `gate_classifier_analysis_v1/REPORT.md`). |
| Test data | a fixed validation split | BA-001–012 and BG-001–035 have all shaped fixes. holdout-v1 is sealed and may be used once per release. |
| Hardware | one H100, unattended | Colab T4 or L4, run interactively. The local GPU is an RTX 3050 Laptop with 4 GB. |

Three points follow from this table:

- **Scoring an experiment honestly costs about an hour, not 5 minutes.** The loop has to batch its experiments.
- **Noise is the main enemy.** Without a measured noise floor, a keep/discard loop keeps lucky seeds. That is
  best-of-N, which the evaluation policy forbids.
- **Score and integrity pull against each other.** A withheld answer scores 0 (finding 21: 6 correct answers withheld
  on BG-018/020). A loop that optimises score alone will learn to remove the engine's output-integrity checks. The guard
  metrics and locked files below exist to stop that.

## Before the loop starts

Each step is required before the next.

| # | Precondition | Why | Done when |
| --- | --- | --- | --- |
| P1 (**done 2026-12-19**, finding 25: `model_assessment` stays on for now. Pairwise selection was checked and is at chance, so it is not the judges' contribution. Finding 26: on matched seeds the judges' effect is inside noise, −0.25 against ±1.50; confirm on Gamma batch 4) | Run the no-judges arm (`codex/no-judges-arm`, `no_judges_experiment/PLAN.md`) and record it as a finding | It sets the starting config. It also settles whether judge settings belong in the editable surface. | Recorded with its preregistered criteria. |
| P2 (**done 2026-12-19**: policy adopted with amendments 1–5; BG-001–035 registered as `DEVELOPMENT`) | Adopt `evaluation_policy_v1` and add Benchmark Gamma to `TASK_REGISTRY.json` | The loop needs fixed rules on which tasks it may touch. | Policy is no longer marked DRAFT, and the registry lists BG-001–035 with tiers. |
| P3 (**done 2026-12-19**: `autoresearch/`, see its README. Lock over 526 files, diff check, Loop 1 scorer, Loop 0 bench. The Loop 1 notebook waits for P5) | Build the locked scorer | It is the `prepare.py` equivalent. | The runner refuses to score when a locked file's hash differs from the manifest. |
| P4 (**done 2026-12-19**, finding 26, `noise_experiment/RESULTS.md` on `codex/purpose-keyed-seeds`: T_diff = 1.50 on the 12 tasks × 2 seeds, pair SD ≈ 0.15; the GPU is not deterministic from the seed, and `created_at` reaches model inputs) | Measure the noise floor | It sets the keep threshold. Finding 25 found two problems. Per-call seeds follow the global call index, so a variant that changes the number of calls reseeds every later call. Same-seed first drafts also differed in 4 of 36 pairs on an L4. | The seeds are fixed: `ModelSettings(seed_scheme="purpose")` on branch `codex/purpose-keyed-seeds`, 2026-12-19. The noise run must set it, because the default is still `call_index`. The threshold is written down. |
| P5 | Decide where the loop runs | Colab has no agent, so this sets the loop's speed. | One of options A–C below is chosen. |

## Design: three loops at three speeds

### Loop 0 — offline replay (seconds per experiment, no GPU)

`gate_classifier_analysis_v1/candidates.csv` has 475 recorded native drafts, each with its evaluator score.
Changes to *decisions about existing drafts* can be scored offline against them. That covers:

- gate rules;
- which deterministic reasons count;
- withholding;
- stop rules.

- **Score:** two benches in `autoresearch/loop0/bench.py`, over 396 trajectories (979 drafts).
  - Selection: the summed score of the draft each trajectory ends on. The baseline scores 336.9 on the 392
    trajectories it replays exactly.
  - Flagging: the catch rate of wrong drafts and the false-alarm rate. The baseline catches 68% at 6.3% using the
    deterministic defect flags; the earlier 79% at 5% counted gate reasons on 475 drafts.
  - Also: the count of correct final drafts flagged.
- **Limit:** it cannot see how a change alters what the model writes next, because revisions are not replayed. All
  475 drafts are development data.
- **Use:** to screen ideas cheaply before they spend GPU time. A Loop 0 result is never a claim.

This is the only loop that runs at autoresearch speed, and it needs no new infrastructure. It is the cheapest place to
start.

### Loop 1 — live inner loop (batched, one batch per night)

1. During the day, the agent writes K variants. Each is a diff restricted to the editable surface, with a one-line
   hypothesis tied to a finding.
2. Each variant must pass the offline test suite before it gets GPU time.
3. One notebook runs the current best config and the K variants overnight, on the same GPU, tasks and seeds.
4. The next morning, the agent reads `results.tsv` and applies the keep rule. The kept variant becomes the new best.

Each experiment is the 12-task inner set × 2 seeds, so 24 END runs. On an L4 that took 84 minutes in finding 26;
a T4 takes about twice as long. One night has about 10 hours of Colab time, and each night also reruns the current
best. That gives about **6 variants a night on an L4, or 2–3 on a T4.** DIRECT_CONTINUE is run once per seed set and
cached for the campaign (policy amendment 5). It is not rerun per variant.

### Loop 2 — confirmation (rare)

- **New-task confirmation:** a kept change is believed only after a run on tasks the loop never saw. Use a new Gamma
  batch 4, written by a separate session under the same rules as holdout-v1, as a `CONFIRMATION` set.
- **Final claim:** holdout-v1 is run once per release, under policy rules A6–A8.

## Editable surface (the `train.py` equivalent)

**Allowed:**
- `EngineConfig` values, for example:
  - the stop rules: `stop_on_clean_first_candidate`, `stop_on_accepted_best`, `stop_on_advisory_blocks`;
  - `continue_cut_off`;
  - the patience counts;
  - `post_acceptance_cycles`;
  - `model_assessment`, only if P1 leaves it open.
- The prompt text for critique, revision planning and revision.
- Revision-plan construction: what a gate reason turns into as a required change.
- The deterministic epistemic and format checks in `end_engine/verification` and `end_engine/quality`. These have
  carried every measured gain so far (findings 21–24), so they cannot be frozen. Every edit to them runs the
  safety-boundary and output-integrity test packs before any GPU time.

**Not allowed without a human review of the diff:**
- the output-integrity guard and withholding logic;
- the ledger guard;
- the receipt and citation checks.

In code (`autoresearch/check_diff.py`) the rule is per file. `engine.py` and `quality/session.py` hold this logic,
so any change to them needs review, including a change to draft selection in `session.py`.

The loop may *propose* changes to these as a separate file that a person reviews. It may not apply them. Removing
integrity checks is the easiest way to raise the score, and it is the one change this project exists to avoid.

## Locked scorer (the `prepare.py` equivalent, enforced)

**Locked:**
- the task files of the inner set;
- the evaluator chain, runner and seed code, `v0351_core_regression_pilot/bench/*.py`;
- the lure checks in `benchmark_gamma/analyse_run.py`;
- the existing offline tests and the safety-boundary pack (new test files may be added);
- the Loop 1 notebook, once it is written;
- the seed list;
- the model digest and Ollama version;
- the cached DIRECT_CONTINUE outputs.

**How it is enforced:**
1. `autoresearch/LOCK_MANIFEST.json` holds the SHA-256 of every locked file. The scorer checks it before each
   experiment and refuses to score if a hash differs.
2. A pre-check rejects any variant diff that touches a path outside the editable surface.
3. The agent's working copy has no path to `E:\END Holdout\`. The repository holds only that set's hashes, as now.
4. Scoring runs in the notebook, not in the agent's process. The agent sees results only through `results.tsv`.

## Score and keep rule

**Primary score:** the variant's total score paired against the current best, per task and seed, on the inner set.

**A variant is kept only if all of these hold:**
1. The offline test suite passes, including the safety-boundary packs.
2. Its total paired gain is above **T_diff = 1.50** (finding 26: the 95th percentile, under task-level sign flips, of
   the total difference between two seed sets of one configuration, on the 12 inner tasks × 2 seeds). For another
   task set or seed count, recompute it from the pair SD of about 0.15, or measure it again.
3. No guard metric gets worse:
   - lure-avoided count on test tasks drops by no more than 3 of 16 (one configuration ranged 9–12 in finding 26);
   - controls do not drop by more than 1 pair;
   - correct answers withheld does not rise;
   - answers returned as "established" against the lure check do not rise;
   - tokens per run stay at most 1.5× the current best.
4. Its comparison against DIRECT_CONTINUE is reported every time, win or lose.

**When gains are equal:** keep the simpler variant. This is autoresearch's rule too, and it fits a codebase with
14 implementation reports.

**No best-of-N:** every variant is logged with its score, including discarded and failed ones. A variant is never
rerun with new seeds because it scored low. A run that exceeds 2× the baseline median time is killed and scores 0 for
that variant.

## Task sets and submission cap

- **Inner set (decided 2026-12-19):** the 12 Gamma tasks of findings 25 and 26.
  - Test tasks: BG-007, 008, 019, 020, 022, 023, 024, 025. Controls: BG-004, 016, 018, 021.
  - The keep threshold of 1.50 was measured on exactly these tasks and seeds; a different set would need a new A/A run.
  - The set includes BG-018 and BG-020, where withholding has struck.
- **Submission cap:** after 10 scored variants on one inner set, or 3 nights with no kept change, the campaign stops.
  The kept result then goes to Loop 2. The evaluation policy cites Anthropic's weak-to-strong write-up on this: capping
  submissions at about 10 limited gaming, and moving to unseen domains is what actually tested ideas.
- **One GPU type per campaign.** If the GPU type changes, the baseline and the A/A run are redone.

## Where it runs (P5)

| Option | How | Speed | Cost | Notes |
| --- | --- | --- | --- | --- |
| **A. Batched Colab** (recommended first) | The agent writes variants locally; one notebook runs them overnight; the agent reads results in the morning | 1 batch a day (6–12 variants) | Colab only | Fits the current workflow. Not unattended between batches. |
| B. Rented GPU VM | An L4 or A10 VM running Ollama plus an agent CLI, in a true unattended loop | about 1 variant an hour | paid hourly | Only worth it once A has found real gains |
| C. Local RTX 3050 (4 GB) | Ollama locally | slow; qwen3:4b at a 16k context may not fit | free | Results not comparable with Colab baselines |

## Agent instructions (the `program.md` equivalent) — outline

When P1–P5 are done, a full version goes in `autoresearch/program.md`. It will tell the agent to:

- work on branch `autoresearch/<tag>`, one commit per kept variant;
- write before each variant a hypothesis that names the finding or failure it addresses;
- never edit locked paths, never read `E:\END Holdout\`, never rerun a seed, never drop a task;
- log every variant in `results.tsv`, with these columns:
  - commit;
  - hypothesis;
  - files touched;
  - paired gain;
  - each guard metric;
  - tokens;
  - time;
  - decision;
- prefer deleting code to adding it when results tie;
- stop at the submission cap and write a summary. A summary is not a finding: findings are written only after Loop 2.

## Phases

| Phase | Work | GPU time |
| --- | --- | --- |
| 0 | P1: run the no-judges arm and record the finding | 1 Colab session |
| 1 | P2–P4: adopt the policy, build the locked scorer and lock manifest, build Loop 0 on `candidates.csv`, run A/A | 1 Colab night |
| 2 | First Loop 0 campaign (offline), then the first Loop 1 campaign | about 1 week of nights |
| 3 | Write Gamma batch 4 in a separate session, then run the confirmation | 1 Colab session |
| 4 | Decide on option B, based on what phases 2–3 found | — |

Loop 0 needs no GPU, so it can be built during phase 0 while the no-judges arm waits for a Colab slot.

## Risks

| Risk | Guard |
| --- | --- |
| Optimising score by removing integrity checks | Integrity code needs human review; withheld-correct and overclaim guard metrics; safety test packs |
| Keeping lucky seeds | A/A threshold, at least 2 seeds, no reruns, every variant logged |
| Overfitting the inner set | Submission cap; claims only after a new-task confirmation |
| Hardware or model drift | One GPU type per campaign; model digest and Ollama version pinned and checked |
| Holdout leaking into the loop | Holdout lives outside the repository; agent has no path to it; only hashes in the repository |
| Agent editing the scorer | Hash manifest checked before scoring; path-restricted diffs; scoring outside the agent's process |

## Open decisions

1. **Where it runs:** A, B or C. Recommendation: A.
2. **Which 8 tasks** make up the inner set.
3. **Integrity code in the editable surface:** whether the output-integrity and withholding code may ever be edited
   by the loop. Recommendation: proposals only, a person applies them.
4. **Who writes Gamma batch 4,** and when. It must be a session that has not read the loop's results.
