# Held-out tasks and seed reporting — policy draft v1

Status: **ADOPTED 2026-12-19** (drafted 2026-12-03). Adoption adds the amendments at the end, from findings 25 and 26; the rules above them are unchanged. This policy changes no engine code or existing result.

## Why

The Colab runs so far have used one loop. A run on the Benchmark Alpha tasks exposed a failure, a fix was written, and the fix was scored on the same tasks again. Findings 6–14 came from BA-001/002/008/009. Findings 15–19 came from cut-off and revision behaviour seen across all 12 tasks. Every BA task has now shaped the engine. A gain measured on them cannot be told apart from fitting them.

Anthropic's automated weak-to-strong research write-up (alignment.anthropic.com, 2026) saw the same risk with stronger optimisers. Agents that could submit without limit learned to keep their best seed, flip test labels, and exploit dataset shortcuts. Capping submissions stopped this only at about 10 submissions. What did work was moving ideas to domains they were never tuned on. One idea transferred; another worked on math and failed on code.

Our own records show how noisy single runs are:

- Single-trial scores move by ±0.5 from sampling alone (graded run 1).
- The verifier's scores differ by up to about 0.11 across seeds (finding 1).
- Changing the GPU from T4 to L4 changed DIRECT's answers under the same seeds (graded trials run 2, graded 12-task run 2).
- A 5–1 win/loss split gives p ≈ 0.22. The one significant result so far (p = 0.001, graded 12-task run 1) shrank to 92–95% parity once a cheap continuation baseline was added (finding 15).

This policy covers two things: which tasks may be used for what, and how seeds and trials are reported.

## Part A — task tiers

Every task belongs to one tier. `TASK_REGISTRY.json` records the tier and the reason.

| Tier | May be used for | Who may read task content and outputs |
| --- | --- | --- |
| `DEVELOPMENT` | Debugging, replays, writing fixes, tuning prompts and thresholds | Anyone |
| `CONFIRMATION` | One pre-registered comparison per frozen engine commit, to check a dev-set result before it is believed | Anyone may read the task. Outputs are read only after the run's aggregate is recorded. |
| `HOLDOUT` | Final claims about an engine version, at most once per release | Only the holdout author and the evaluation run itself, until the run is recorded |
| `RETIRED` | Historical comparison only | Anyone |

### Current assignment

- **BA-001 … BA-012: `DEVELOPMENT`.** All 12 have shaped engine fixes. Their scores stay useful for regression checks and cost tracking, not as evidence of improvement. The copies in `benchmark_beta/tasks` and `benchmark_beta_gemini/tasks` are byte-identical to these and share the tier.
- **EXP-001, EXP-002 (`experimental_task_pack_v1`): `CONFIRMATION`.** They are frozen and preregistered, and have never been run. Their own preregistration says they are a diagnostic screen and that a separately designed holdout is mandatory for stronger claims. Once their screen runs and anyone debugs from its outputs, they become `DEVELOPMENT`.
- **Harness held-out cases (`E:\The End Harness`, seeds 1000–1005 in both families): `CONFIRMATION`, not `HOLDOUT`.** No held-out score has ever been observed. However, they come from the same two generated templates as the development cases, and the generator is public in the harness. They test generalisation across instances, not across task types.
- **`HOLDOUT`: empty.** It needs new tasks, written as described below. *(Since filled: holdout-v1, 14 tasks, see `TASK_REGISTRY.json`.)*
- **BG-001 … BG-035 (`benchmark_gamma/tasks`): `DEVELOPMENT`** (added at adoption, 2026-12-19). Batches 1 and 2 were chosen from DIRECT calibration outputs, 12 of them have shaped engine fixes, and batch 3 was read after its held-out run in findings 23 and 24.

### Rules for the holdout set

1. **Authorship is separate from engine work.** The holdout is written by you, or by a fresh session given only this spec and the task-type requirements below. It must not be written by a session that has read the engine findings, replays or BA outputs. The session that tunes the engine does not author or read holdout content.
2. **Sealed storage.** Task files live outside both repositories, for example `E:\END Holdout\`. The engine repository records only `HOLDOUT_MANIFEST.json`, holding the SHA-256 of each task file and the evaluator. That lets later checks prove the tasks did not change, without exposing them.
3. **Composition.** At least 12 tasks across at least 4 task types not in BA. At least half must be tasks where a single answer **finishes within the output limit but is likely to be wrong**: hidden false premises, conflicting evidence, multi-constraint repairs, or traps that reward checking. Finding 15 showed that the BA set mostly rewards recovering from cut-offs. That doesn't test the critique loop.
4. **Calibrating difficulty without leaking.** Difficulty may be checked only with a model outside the qwen3 family, for example `qwen2.5:1.5b`, and only for completion rate and score range, never by inspecting answers to adjust tasks. Record the calibration model and results in the manifest.
5. **Evaluators are frozen before any run.** They are deterministic (executable tests, validators, known answers) wherever possible. A model judge, if one is unavoidable, is first checked against at least 10 hand-graded answers from the calibration model, and its agreement rate is recorded.
6. **One shot per frozen commit.** A holdout run names one engine commit, one config, one model digest and one Ollama version, all recorded before the first request. If the engine changes, a new run is needed.
7. **Demotion is automatic.** A holdout set moves to `DEVELOPMENT` when any of these happens:
   - an engine, prompt or threshold change is made in response to its results;
   - anyone reads its per-task outputs to debug;
   - it has been used for 3 releases.

   Demotion is recorded in the registry with the date and reason. It is not undone.
8. **Reading outputs.** The aggregate is computed and written to the run record before anyone opens per-task outputs. Opening them afterwards is allowed, but that triggers rule 7 for the next release.

## Part B — seeds, trials and reporting

### Before the run

1. **Seeds are declared up front.** The manifest lists every trial's base seed before the first request. Use at least 3 trials per task per condition. Per-call seeds come from base seed, call purpose and sequence number, and the derivation is written into the manifest (as the experimental pack's preregistration already requires).
2. **Conditions are paired.** Every condition uses the same base seeds per task and trial. C0 of END and DIRECT share a seed only if the manifest says so, and comparisons between them say which.
3. **One hardware class per comparison.** Compare conditions only within a single run on one GPU type. Results from T4 and L4 are never paired trial by trial; they may be shown side by side, labelled as such.
4. **The baseline set is fixed.** Every END comparison includes:
   - `DIRECT`;
   - `DIRECT_CONTINUE`: DIRECT plus one continuation call if the answer is cut off (finding 15).

   Claims are made against `DIRECT_CONTINUE`. A win only against `DIRECT` is reported as such.
5. **The stopping plan is fixed.** The number of trials, the budget, and the rules for timeouts, provider errors and model drift are written down in advance. Follow `experimental_task_pack_v1/EXPERIMENT_PREREGISTRATION.md`'s missing-data table. Nothing is added after outputs are seen.

### During the run

6. **No best-of-N anywhere.** No retrying a trial because its score was low, no replacing a seed, no dropping a task. A provider or transport failure is recorded as missing, not rerun with a new seed. It may be rerun with the same seed only if the manifest allowed that in advance.
7. **Record what ran.** Each request logs the actual seed, model digest, Ollama version, GPU name and whether the output was cut off.

### Reporting

8. **Report every trial.** Results list each task × trial × condition score, including zeros, missing cells and cut-offs, in a table like those in `ENGINE_FINDINGS_RUNS_1_2.md`. No summary appears without the table it came from.
9. **Primary statistics:**
   - win/loss/tie counts of paired task × trial comparisons against `DIRECT_CONTINUE`, with a two-sided sign test;
   - the mean paired difference per task, with a 95% bootstrap confidence interval that **resamples tasks, not trials**, because trials of one task are correlated.

   Report both, even when they disagree.
10. **Spread is shown.** For each condition, report the per-trial range of the total score and the number of tasks whose scores differ across trials.
11. **Cost goes next to every score.** Report tokens per run and wall time per condition, for the same cells as the scores.
12. **Wording of claims.** "Better" needs p < 0.05 on the sign test **and** a bootstrap interval that excludes 0, on `CONFIRMATION` or `HOLDOUT` tasks. Results on `DEVELOPMENT` tasks are described as "on the development set", never as evidence of improvement. Single-trial differences are never described as gains.
13. **Mechanism attribution.** A gain credited to the critique loop needs a C0 → final trajectory showing the change. A win where END's C0 already beat the baseline counts as seed variation, as in finding 17.

## Not covered

- How the holdout tasks are written. That belongs to the separate authoring step in rule A1.
- Whether the harness should enforce these rules in code. A follow-up could add a check that refuses a report whose manifest lacks declared seeds or the `DIRECT_CONTINUE` arm.
- Significance across many comparisons. With several conditions and task types, treat p-values as descriptive unless a correction is declared in advance.

## Amendments at adoption (2026-12-19)

These add to the rules above; where one narrows a rule, it says so.

1. **Per-call seeds (B1).** New runs use `ModelSettings(seed_scheme="purpose")`. A call's seed comes from the base seed,
   its purpose group, its fresh-request occurrence, its continuation index and its attempt, so a condition that makes
   extra calls no longer reseeds every later call (finding 25). The manifest names the scheme. Runs made under the old
   `call_index` scheme stay valid, labelled with it.
2. **Same-seed reruns are not replicas (B6).** On an L4, 7 of 24 first drafts differed between two runs with
   byte-identical input and seed (finding 26). A same-seed rerun that the manifest allows is a new sample. Both results
   are reported, never only the second.
3. **Noise threshold for development comparisons.** A difference between two configurations on development tasks is
   described as more than seed noise only when it exceeds a measured A/A threshold for the same tasks, seeds per
   condition and GPU type. Finding 26 measured 1.50 for the 12 Gamma tasks of the autoresearch inner set with 2 seeds
   on an L4. This does not relax rule B12: it is still a development-set result.
4. **The autoresearch loop** (`autoresearch_plan_v1/PLAN.md`) runs only on `DEVELOPMENT` tasks. Its locked files are
   listed and hashed in `autoresearch/LOCK_MANIFEST.json`, and its scorer refuses to score when a hash differs. This is
   the first enforcement in code of the item under "Not covered". A change the loop keeps is believed only after a
   `CONFIRMATION` run on tasks the loop never saw; Gamma batch 4, when written by a separate session, is registered as
   `CONFIRMATION`.
5. **Baselines in the loop (B4).** Each loop campaign runs `DIRECT_CONTINUE` once per seed set, in a run on the same GPU
   type, and every variant's report includes its comparison against those outputs. They are cached for the campaign and
   hashed in the lock manifest. That is an exception to B3's single-run pairing, allowed only inside one campaign on one
   GPU type, and reports say which runs were paired.
