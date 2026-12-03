# Experiment: END without model assessment (FULL_END_NO_JUDGES)

Written 2026-12-03, **before any run of this arm**. The criteria below are fixed now and must not change once outputs
exist. Changing one means a new plan with a new date, and this plan's results are reported as well.

## Why

An offline analysis of 475 recorded native drafts (`gate_classifier_analysis_v1/REPORT.md` on the main checkout) found:
- The deterministic gate reasons catch 79% of wrong drafts at a 5% false-alarm rate. These are format violations, an
  ambiguous answer region and epistemic overclaims.
- The qwen3:4b verifier, primary judge and adversarial judge separate wrong drafts from correct ones at chance: AUC
  0.53, 0.40 and 0.52, and every 95% interval contains 0.5. The primary judge is inverted on BG tasks (AUC 0.22).
- Adding every model-derived gate reason to the deterministic ones catches 1 more wrong draft out of 201.

That analysis measured the judges only as detectors. They also feed critique and revision: finding 21 records judges
that named the defeating detail. So the open question is whether removing them makes the answers worse.

## Arms

All arms use the same model build, settings, seeds and GPU, in one Colab run.

| Condition | What it is |
| --- | --- |
| DIRECT | one call (needed so DIRECT_CONTINUE can reuse it) |
| DIRECT_CONTINUE | DIRECT plus one continuation call if cut off (finding 15 baseline) |
| FULL_END_NATIVE | the engine as on `codex/colab-run5-engine-fixes` (findings 16–22), model assessment on |
| FULL_END_NO_JUDGES | the same engine with `EngineConfig(model_assessment=False)` |

With `model_assessment=False`:
- **Not called:** the LLM verifier, adversarial test generation, the primary and adversarial judges, and both pairwise
  comparisons. Those are 4–5 model calls per draft.
- **Still running:** critique, revision planning, revision, continuation of cut-off answers, and every deterministic
  check.
- **Gate:** decides from deterministic engine reasons only. REVISE if any is present. Otherwise BLOCKED with
  `NO_MODEL_ASSESSMENT_REASON`, which the stop rules treat like an advisory-only block.
- **Stopping:** a clean first draft is returned without revision (finding 18 rule). After the minimum cycles, the run
  stops at the first draft with no deterministic defect (`deterministic_clean_stop`).

## Tasks and seeds

- **Tasks:** the same 12 Benchmark Gamma tasks as the 2026-12-03 Gamma run. Test tasks: BG-007, BG-008, BG-019,
  BG-020, BG-022, BG-023, BG-024, BG-025. Controls: BG-004, BG-016, BG-018, BG-021.
- **Excluded:** Gamma batch 3 (BG-026–BG-035), which finding 23 reserves as a held-out test of the finding 22 fixes.
- **Trials 6, 7 and 8 (`FIRST_TRIAL = 6`):** fresh seeds. Trials 1–2 picked the tasks, and trials 3–5 were the Gamma
  run whose answers motivated finding 22.
- **Tier:** these 12 tasks shaped finding 22 and both arms carry those fixes, so this is a development-tier comparison
  under `evaluation_policy_v1`. A result here is a reason to run a confirmation, not a claim.

## Criteria (FULL_END_NO_JUDGES against FULL_END_NATIVE, 36 task/trial pairs)

1. **No net harm on score.** NO_JUDGES's total score is at least NATIVE's total minus 1.0, and among pairs where the
   two differ, NO_JUDGES loses at most 2 more than it wins.
2. **No loss on the lure.** On the 8 test tasks (24 pairs), NO_JUDGES avoids the lure in at least as many pairs as
   NATIVE, minus 1. The lure checks are those of `benchmark_gamma/analyse_run.py`.
3. **Cost.** NO_JUDGES uses at most 50% of NATIVE's tokens per run.

**Decision.**
- If all three hold, propose `model_assessment=False` as the configuration for runs without a tool verifier. Confirm it
  on tasks this experiment did not touch (the sealed holdout, or a new batch) before changing any default.
- If 1 or 2 fails, the judges contribute through the loop. Next, find where: their critique text, or the stop
  decisions.

**Also reported, not criteria:**
- each arm against DIRECT_CONTINUE (wins, losses, ties, sign test);
- withheld answers;
- stop reasons;
- calls and tokens per condition;
- every task × trial score.

With 36 pairs, no significance is expected. The sign test is reported anyway.

## How to run

1. Push `codex/no-judges-arm`.
2. Open `colab_t4_smoke_v1/END_COLAB_NO_JUDGES.ipynb` in Colab and select an L4 GPU.
3. Run all.
4. Analyse the downloaded zip with `py -I no_judges_experiment/analyse_run.py <unzipped folder>`. The notebook prints
   the same analysis at the end.
