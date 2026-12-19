# Experiment: how much does END's score move when nothing changes? (noise floor, P4)

Written 2026-12-19, **before any run of this experiment**. The measures, thresholds and decision rule below are fixed
now and must not change once outputs exist. Changing one means a new plan with a new date, and this plan's results are
reported as well.

## Why

Two separate needs.

1. **The autoresearch plan (`autoresearch_plan_v1/PLAN.md`, step P4) needs a keep threshold.** A variant is kept only
   if its gain is larger than the score movement of the same configuration rerun. That movement has never been
   measured. Finding 25 found two sources of it:
   - Per-call seeds followed the global call index, so a condition with extra calls reseeded every later call. This is
     fixed by `ModelSettings(seed_scheme="purpose")` on this branch.
   - Same-seed first drafts still differed in 4 of 36 pairs on one L4. The GPU is not deterministic from the seed.
2. **Finding 25 could not separate the judges' effect from the seed shift.** With purpose-keyed seeds, NATIVE and
   NO_JUDGES draw the same seed at every shared step: the first draft, every critique, plan and revision. Any
   difference left comes from the judges' calls and outputs, plus the GPU noise measured here.

## Arms

All arms run in one Colab session, on one L4, with:
- the same model build;
- `seed_scheme="purpose"`;
- 3 cycles and a 16,384-token context.

| Arm | Configuration | Trials (seed sets) | Paired with |
| --- | --- | --- | --- |
| NATIVE_A | `FULL_END_NATIVE`, model assessment on | 9, 10 | — |
| NATIVE_A_REPEAT | the same | 9, 10 again | NATIVE_A: same seeds, a plain rerun |
| NATIVE_B | the same | 11, 12 | NATIVE_A, by task and slot: different seeds |
| NO_JUDGES | `FULL_END_NATIVE` with `model_assessment=False` | 9, 10 | NATIVE_A: same seeds |

- A **slot** is the first or second trial of an arm. NATIVE_A's trial 9 pairs with NATIVE_B's trial 11.
- Within each task and slot, the order of the arms is shuffled with `random.Random(f"{PILOT_SEED}|{task}|{slot}|noise")`
  and recorded. Drift during the session then does not fall on one arm.
- `INCLUDE_NO_JUDGES = False` drops the fourth arm, saving about an hour. Measures 1–3 do not need it.

**Tasks:** the 12 Benchmark Gamma tasks of finding 25.
- Test tasks: BG-007, BG-008, BG-019, BG-020, BG-022, BG-023, BG-024, BG-025.
- Controls: BG-004, BG-016, BG-018, BG-021.

Trials 9–12 are fresh. Trials 1–8 were used before. This is development tier, so nothing here is a claim about END.

## Measures (computed by `analyse_noise.py`)

For each comparison X (NATIVE_A_REPEAT, NATIVE_B, NO_JUDGES, each against NATIVE_A), over 24 task × slot pairs:

1. **Pair counts:** wins, losses, ties, and how many pairs differ at all. The two-sided sign test is also reported.
2. **Total difference:** the sum over the 24 pairs of (X − NATIVE_A).
3. **Noise threshold T(X),** computed only for the two A/A comparisons, NATIVE_A_REPEAT and NATIVE_B:
   1. Sum the pair differences within each task, giving d_t.
   2. The null distribution of the total is Σ s_t·d_t over all 2^12 sign assignments s_t = ±1. Tasks are flipped
      whole, because the slots of one task are correlated.
   3. T(X) is the 95th percentile of |Σ s_t·d_t|.

   This gives **T_same**, from the rerun, and **T_diff**, from different seeds. Also reported: the standard deviation
   of the 24 pair differences, so the threshold can be recomputed for another task set.
4. **Determinism checks:**
   - For NATIVE_A against NATIVE_A_REPEAT: in how many pairs C0's text is byte-identical, and in how many C0's score
     is equal.
   - For NATIVE_A against NO_JUDGES: in how many pairs the first critique call has the same seed key and seed, and in
     how many its response is byte-identical.
5. **Lure avoided** (on the 8 test tasks, with `benchmark_gamma`'s lure checks), tokens per run, stop reasons,
   withheld answers and errors, per arm.

## Fixed now: how the results are used

**For the autoresearch plan.** The keep threshold for an experiment on these 12 tasks × 2 seeds is **T_diff**. A
variant that changes a prompt or a decision diverges from the baseline at its first changed call. From there on the
comparison behaves like a different-seed comparison, not like a rerun. The rule: a variant is kept only if its total
gain over the current best is **greater than T_diff**, and every guard metric of the plan holds. For another task set
or seed count, T_diff is recomputed the same way from this run's NATIVE_B pairs on those tasks, if they are among the
12. Otherwise it is measured again.

**For the judges (NO_JUDGES against NATIVE_A).** The threshold is also T_diff. Only the first critique is guaranteed
an identical input, so later cycles can diverge as soon as judge items enter a prompt. With D = total(NATIVE_A) −
total(NO_JUDGES):

| Result | Reading | Next step |
| --- | --- | --- |
| D > T_diff | The judges add score beyond seed noise on these development tasks | Keep `model_assessment=True`. Locate the effect: the first critique is shared, so compare the first cycle where judge items enter a prompt. |
| \|D\| ≤ T_diff | No evidence on these tasks that the judges change the score | Together with finding 25, this is the case for a confirmation run (NO_JUDGES against NATIVE, purpose seeds) on tasks no session has tuned on, Gamma batch 4. No default changes before that. |
| D < −T_diff | NO_JUDGES scores higher beyond seed noise | The same confirmation run, which now also tests a gain |

The cost criterion of finding 25 is reported again (NO_JUDGES's tokens as a share of NATIVE_A's), but decides nothing.

**Not allowed after outputs exist:**
- rerunning a trial;
- replacing a seed;
- dropping a task;
- switching between T_same and T_diff for a decision fixed above.

A transport or provider failure is reported as missing and not rerun.

## How to run

1. Open `colab_t4_smoke_v1/END_COLAB_NOISE_FLOOR.ipynb` in Colab and select an **L4** GPU. On a T4 it takes about twice
   as long, which is past what one session reliably lasts.
2. Run all. The notebook clones `codex/purpose-keyed-seeds`, pinned to the commit named in its section 1.
3. Expect about 5 hours on an L4 with all four arms, or 4 hours without NO_JUDGES. That estimate comes from finding
   25's L4 timings: 3.5 minutes per NATIVE run and 2.4 per NO_JUDGES run.
4. The notebook prints the analysis at the end. Offline, run it with
   `py -I noise_experiment/analyse_noise.py <unzipped results folder>`.
