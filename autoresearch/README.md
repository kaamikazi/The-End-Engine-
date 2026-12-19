# autoresearch: the locked scorer and Loop 0

The groundwork for `autoresearch_plan_v1/PLAN.md`, preconditions P3 and P4. This folder does not run the loop. It holds
the parts that must exist, and must not move, before any variant is scored.

| File | What it is |
| --- | --- |
| `lock.py`, `LOCK_MANIFEST.json` | The SHA-256 of every locked file, plus the pinned run settings and the keep rule's constants |
| `check_diff.py` | Pre-check for a variant: classes every changed path as LOCKED, REVIEW, EDITABLE or OUTSIDE |
| `score_run.py` | Loop 1 scorer: one variant against the current best, by the keep rule; logs to `results/loop1.tsv` |
| `loop0/export.py` | Builds `loop0/drafts.jsonl` from Colab run folders |
| `loop0/drafts.jsonl` | 396 recorded FULL_END trajectories (979 drafts) from 14 runs, 2026-11-25 to 2026-12-19 |
| `loop0/baseline.py` | END's current decisions as a Loop 0 variant: draft selection (`prefer`) and draft flagging (`flag`) |
| `loop0/bench.py` | Loop 0 bench: scores a variant offline; logs to `results/loop0.tsv` with `--log` |

## Commands

```
py -I autoresearch/lock.py verify
py -I autoresearch/check_diff.py <base commit> [<head commit>]
py -I autoresearch/loop0/bench.py autoresearch/variants/<name>.py --hypothesis "..." --log
py -I autoresearch/score_run.py <run folder> --baseline BEST --variant V1 --commit <sha> --hypothesis "..."
```

`lock.py build --confirm` rewrites the manifest. Only a person runs it, after reviewing the change that needs it.

## What is locked

These files are hashed, and each scorer refuses to run if any of them differs:
- this folder's scripts and the Loop 0 data;
- the 12 inner-set task files;
- the evaluator chain, runner and seed code (`v0351_core_regression_pilot/bench/*.py`);
- the lure checks (`benchmark_gamma/analyse_run.py`);
- the noise experiment, the source of the threshold;
- the task registry and the sealed holdout's hashes;
- the safety-boundary pack;
- every existing offline test. New test files may be added.

The scorer also refuses a run that does not match the pins in `PINS`:
- model build qwen3:4b, digest `359d7dd4…`;
- Ollama 0.40.24;
- an L4 GPU;
- a 16,384-token context and 3 cycles;
- `seed_scheme="purpose"`;
- trials 9 and 10.

## Keep rule (`RULES`; finding 26)

A variant is kept only if all of these hold:
- the offline tests pass;
- its total gain over the current best on the 12 tasks × 2 seeds is **above 1.50**;
- the lure-avoided count drops by at most 3 of 16;
- it loses at most 1 control pair;
- correct answers withheld do not rise;
- "established" answers that take the lure do not rise;
- tokens per run stay at most 1.5× the current best.

A run that takes more than 2× the baseline's median time scores 0. After 10 scored variants, the campaign stops.

## Editable surface (`check_diff.py`)

- **EDITABLE:** engine settings, the core and cognition modules, prompts, the deterministic checks in
  `end_engine/verification` and `end_engine/quality`, new test files, and `autoresearch/variants/`.
- **REVIEW:** a person applies these:
  - `end_engine/engine.py`: output-integrity withholding and the ledger;
  - `end_engine/quality/session.py`: draft selection and integrity reconciliation;
  - the integrity, revision-integrity and grounding modules;
  - `end_engine/experience/`.

  The loop writes such a change to `autoresearch/proposals/` instead.

The classes are per file. So a change to draft selection, the first Loop 0 experiment, goes through a person even
though it is not an integrity change, because it lives in `session.py`.

## Loop 0 baseline (2026-12-19)

- **Selection:** the baseline replay ends on the recorded best draft in 392 of 396 trajectories. The 4 misses are in
  the earliest runs, which used older selection rules. Over those 392, the drafts it selects score 336.9 in total.
- **Deciding rules:**

  | Rule | Picked the better draft | Picked the worse | Equal |
  | --- | --- | --- | --- |
  | Pairwise tie-break | 35 | 8 | 265 |
  | Safer deterministic tie | 81 | 1 | 47 |
  | Kept a safe best | 47 | 0 | 45 |
  | Gate rank up | 3 | 1 | 13 |
  | Gate rank down | 6 | 2 | 16 |

- **Flagging:** the baseline flags drafts with any deterministic defect. That catches 68% of wrong drafts at a 6.3%
  false-alarm rate, and flags 2 correct final drafts. The gate-classifier analysis reported 79% at 5%, but it counted
  three gate reasons on 475 drafts; this bench counts the defect flags on 979.

## Not built yet

**The Loop 1 notebook.** It waits for P5, the decision on where the loop runs. When it is written, add it to
`LOCKED` in `lock.py` and rebuild the manifest.
