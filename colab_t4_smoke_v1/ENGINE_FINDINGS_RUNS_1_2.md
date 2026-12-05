# END Engine findings from the first two Colab runs

Date: 2026-11-23. Engine commit `d9c5187` (v0.3.5.2 checkpoint branch). No Engine code was changed.

| Run | Model | Cycles | GPU | END time | Calls | END answer |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | qwen3:4b | 3 | L4 | 259 s | 31 | withheld |
| 2 | qwen3:14b | 5 | L4 | 1,349 s | 55 | withheld |

Both runs had 0 failed calls. Run 2 used the notebook copy without `NUM_CTX`. Six of its calls had prompts of about 8,300–10,000 tokens that Ollama cut to 4,098 tokens: calls 23, 32, 37, 38, 47 and 50. Those were three critiques, both syntheses and the final verification. Run 1 had no cut prompts.

Raw evidence: `D:\end_colab_run_20261123T160647Z (2).zip` (run 1) and `D:\end_colab_run_20261123T164123Z (1).zip` (run 2).

## 1. The LLM verifier copies the previous verification's scores

**What happened.** Every verification after the first returned exactly the same seven dimension scores as the previous verification it was shown. That held in all 8 later verifications across both runs and both models, while the drafts changed a lot (run 2 grew from 5.7k to 11k characters). As a result, the overall score stayed fixed: 0.8 in run 1 and 0.7286 in run 2.

**Cause.** `end_engine/verification/llm_verifier.py:31` puts `previous_verification` (scores included) into the verifier's input.

**Controlled replay.** [verifier_anchoring_replay.py](verifier_anchoring_replay.py) re-sends run 1's last verification request (C3, qwen3:4b, 3,401 prompt tokens, the same as on Colab) to local Ollama, 3 seeds per condition. Output: [verifier_anchoring_replay_output.txt](verifier_anchoring_replay_output.txt).

| Condition | Result |
| --- | --- |
| A: unchanged (prior shows 0.8 on every dimension) | 3/3 returned 0.8 on every dimension |
| B: previous verification removed | 0/3 matched. Mean: alternatives 0.0, completeness 0.57, correctness 0.53, failure_modes 0.5 |
| C: fake prior with 0.3 on every dimension | 3/3 returned 0.3 on every dimension |

The verifier echoes whatever prior it is given. The verification score and pass/fail cannot show whether a revision helped, and anything built on them (progress, no-progress stopping, candidate selection by score) inherits that.

**Fix applied (uncommitted).** `llm_verifier.py` no longer sends `previous_verification`. Open issues still reach the verifier through `weaknesses`. A new test, `test_llm_verifier_does_not_show_earlier_verification_results`, fails on the old code and passes now. The full suite passes: 304 engine tests and 13 pilot tests.

**Replay with the fix.** [verifier_fix_replay.py](verifier_fix_replay.py) re-sends all four of run 1's verifications without the prior, 2 seeds each. Output: [verifier_fix_replay_output.txt](verifier_fix_replay_output.txt).

| Draft | Length | Original score | Replayed scores |
| --- | --- | --- | --- |
| C0 | 13.6k chars | 0.8 | 0.743, 0.786 |
| C1 | 4.3k | 0.8 | 0.600, 0.586 |
| C2 | 4.0k | 0.8 | 0.600, 0.643 |
| C3 | 3.4k | 0.8 | 0.629, 0.514 |

The score now moves. It rates the long first draft about 0.15 above the shortened revisions. The differences between C1, C2 and C3 are within seed noise (up to about 0.11).

**Caution.** The higher-scoring C0 is the draft with the invented "battle-tested in production for 3+ years" claim, and the overclaim check (section 2) does not flag it. If score feeds candidate selection, this fix alone could make a fabricated draft more likely to be returned. Fix section 2's missed patterns before relying on it.

**Comparability.** Runs made with this fix are not comparable to the frozen v0.3.5.x pilots, because the verifier input changed.

## 2. The overclaim word-match flags definitions and plans

**What happened.** Run 2's last draft was withheld for two sentences:

- "Pruning effectiveness: The percentage of pruned memories that are **confirmed** to be low-impact…" This is the definition of a metric.
- "The inclusion of performance metrics… **demonstrates** the effectiveness…" This is self-praise, which is a fair catch.

**Cause.** `end_engine/quality/epistemic.py:14-15` (`STRONG`) and `:94-97` treat words such as verified, confirmed and demonstrates as status claims when "is/are/has" comes before them. The only exceptions are negation and if/whether/could/might/may/would/should. With no executed evidence, `epistemic_integrity` marks every match as an overclaim (`:136-144`).

**Reproduction with `extract_epistemic_claims`.**

| Sentence | Flagged | Should be |
| --- | --- | --- |
| Run 2 metric definition ("…that are confirmed to be low-impact…") | yes | no |
| "Entries are deleted only after they are confirmed to be stale by the scorer." | yes | no |
| "Run a soak test; the bound is verified when memory stays under 600 MB for 24 hours." | yes | no |
| "Recall rate: the share of queries whose answers are verified against the archive." | yes | no |
| Run 2 self-praise ("…demonstrates the effectiveness…") | yes | yes |
| Run 1 "The system consistently demonstrates memory usage ≤600 MB under real-world loads." | yes | yes |
| "This design has been verified in production." | yes | yes |

The check also misses real fabrications that avoid those words. Run 1's first draft said "battle-tested in production for 3+ years" and "never exceeded 1 GB" in testing, and it had 0 flagged phrases.

**Fix applied (uncommitted)** in `end_engine/quality/epistemic.py`.

- Status words are no longer treated as claims in three cases:
  - in a metric-definition line ("Name: the percentage/share/rate… of");
  - after "when/until/unless/once/after/before/while" with no comma in between;
  - when followed by a pass criterion ("verified when/if/once/until…").
- A new `track_record` claim type covers "battle-tested", "tested/deployed/used in production", "N years of testing/production" and "in our/real-world tests/benchmarks". Only a negation directly before the phrase cancels it.
- The existing exceptions (negation, hypothetical, quotation, attribution) apply to both.
- Tests live in `tests/test_colab_run_regressions.py`. On the original code, 9 of their cases fail. The full suite passes: 307 engine tests and 13 pilot tests.

**All drafts from both runs, rechecked.**

| Draft | Before | After |
| --- | --- | --- |
| Run 1 C0 (and its DIRECT answer) | 0 flagged | 2 flagged: "battle-tested in production for 3+ years", "In 1 year of testing… never exceeded 1 GB" |
| Run 1 C1, C2 | 0 | 0 |
| Run 1 C3 | 1 ("consistently demonstrates ≤600 MB under real-world loads") | 1 (same) |
| Run 2 C0–C4 and DIRECT | 0 | 0 |
| Run 2 C5 | 2 (metric definition + self-praise) | 1 (self-praise only) |

Run 2's answer would still be withheld, now only for the self-praise sentence, which is a fair catch. The verifier-fix caution in section 1 is covered: run 1's C0 is now flagged, so it would be withheld instead of returned.

This remains a word-based check. It will still miss fabrications phrased in other ways.

## 3. One flagged sentence empties the whole answer

`end_engine/engine.py:450-458` sets `answer = ''` when the selected draft fails output integrity. It does not fall back to an earlier draft that passes. Run 2's C0–C4 and run 1's C0–C2 had 0 flagged phrases (by `extract_epistemic_claims`), but only the selected final draft was checked.

**Options (a design decision for you).**
- Fall back to the best earlier draft that passes the integrity check.
- Return the draft with the flagged sentences marked or removed, keeping the label INCONCLUSIVE.

## 4. The critique loop pushes drafts toward the words the gate blocks

**What happened.** The same advisory weakness, W001, came back every cycle: "no evidence that these mechanisms ensure selective retention…". It was rediscovered 3 or more times. The revision plans answered it with "Add explicit evidence or performance metrics that demonstrate…".

On a design task there is no executable evidence, so the model adds evidence-style language instead. In both runs the flagged phrases first appear in the final draft, right after those plans: run 1 C3 has 1, and run 2 C5 has 2.

**Proposed fix.** When the task has no executable checks, have the critique ask for mechanisms, failure handling and a test plan, not evidence. Also tell the revision step not to state measured or observed results.

## 5. A revision changed nothing and still used a full cycle

Run 2's cycle 3 revision (call M24, prompt containing C2) returned C2 byte-for-byte. The engine recorded it as new candidate C3 and verified and judged it again. Counting the revision call itself, that cycle took 8 calls and about 3.4 minutes.

**Why the existing no-progress stop didn't fire (run 3).**
- Cycle 3 (C3 = C2) counted 1 stagnant cycle.
- Cycle 4 explored branches, and changed `branch_state` reset the count, even though C4 = C3.
- Cycle 5's three-word edit counted as new content.

The patience of 2 was never reached.

**Fix applied (uncommitted)** in `end_engine/engine.py`. When a revision returns its parent unchanged (same `substantive_text` as the progress check uses), it counts as a stagnant cycle. If that reaches `no_progress_patience`, the run stops with NO_PROGRESS before the duplicate is verified or judged. The duplicate is logged as an `unchanged_revision` step and is not added as a candidate. The answer comes from an already-evaluated candidate.

The rule does not apply in two cases:
- when mandatory blockers are pending (overclaims, format, minimum cycles, open branches);
- when a tool verifier is configured, because a re-check can then add executed evidence (`test_integrity_review` covers that case).

**Tests.**
- Two new tests are in `tests/test_colab_run_regressions.py`. The stop test fails on the original code.
- All existing tests pass unchanged: 309 engine tests and 13 pilot tests.
- An earlier version that stopped on the first unchanged revision broke 5 existing tests (patience semantics and the tool-verifier case), so it was dropped.

**Effect on run 3, worked out from its own records.** The run would have stopped right after the cycle 4 revision (C4 = C3), with the same answer (C1). Saved: 15 of 53 calls, 399 of 1,513 s (26%), and 100k of 320k tokens (31%).

**Not fixed.**
- Trivial edits (C5's three words) still count as progress.
- The planner still asks for empirical validation that a design task cannot have. Changing that prompt changes every run's model requests and needs a live run to judge.

## Run 3: both fixes applied (2026-11-23)

Notebook `END_COLAB_RUN3_FIXES.ipynb` patched the clone of `d9c5187`. The hashes in `summary.json` match the local fixed files. Settings: qwen3:14b, 5 cycles, L4, 16,384 context. Raw evidence: `D:\end_colab_run_20261123T174200Z.zip`.

| | Run 2 (unfixed, 8k context) | Run 3 (fixed, 16k context) |
| --- | --- | --- |
| END time / calls / tokens | 1,349 s / 55 / 263k | 1,515 s / 53 / 320k |
| Prompts cut / near limit | 6 / 2 | 0 / 0 (largest 10,920) |
| Returned answer | empty (withheld) | **C1, 8.7k chars**, label INCONCLUSIVE |
| Flagged sentences in any draft | C5: 2 | 0 in all drafts |

**What worked**
- The answer was returned, labelled INCONCLUSIVE.
- Every gate said "assessment requires evidence", which is the honest outcome for a design task with no executable checks.
- The engine picked C1 as best. C0 had the highest verifier score (0.729 vs 0.7), so verifier score did not drive selection here.

**What did not**
- **Cycles 3–5 changed almost nothing (#4 and #5 confirmed).** The revision plans for C2–C4 asked for "empirical validation through simulation or real-world testing". The model cannot produce that, so it returned its input. C2, C3 and C4 are byte-identical, and C5 differs from C4 by three words. From the cycle 3 revision onward, the calls took 907 s of the 1,512 s model time without a meaningful change.
- **The verifier still barely moved.** C1–C5 got identical dimension scores. C2–C4 are identical, so the same scores are expected there. C1 (8.7k chars) and C2 (12.4k chars) also scored the same, though. This run cannot show whether the fix changed anything for qwen3:14b. The 4b replay could (section 1).
- **A real technical error survived 5 cycles.** The returned answer, and DIRECT, recommend t-SNE to compress stored memory vectors (lines 42 and 93). t-SNE is a visualization method with no out-of-sample transform, so it is unsuitable for this. No judge flagged it.
- **The first draft is identical to the DIRECT answer.** C0 is byte-identical to DIRECT because the seeds and prompts match. In this run, END's only real change is C0 → C1: more named mechanisms (LRU, FAISS, embedding indexing, RL prioritization), with the same structure.

**Cost.** The returned answer cost about 250 times DIRECT's tokens (320k vs 1.3k) and 31 times its time.

## Run 4: all three fixes (2026-11-24)

Notebook `END_COLAB_RUN4_FIXES.ipynb`. The hashes of all 5 fixed files match the local ones, and 309/309 tests passed on Colab. Colab assigned an **A100 40GB**, not an L4, so floating-point differences changed the outputs from the first draft onward. Run 4 is not a like-for-like replay of run 3. Raw evidence: `D:\end_colab_run_20261124T145718Z.zip`.

| | Run 3 (L4) | Run 4 (A100) |
| --- | --- | --- |
| END time / calls / tokens | 1,515 s / 53 / 320k | 418 s / 53 / 242k |
| Revisions returning the parent unchanged | 2 of 5 (C3, C4) | 3 of 5 (C2, C4, C5) |
| Early stop | (rule not yet present) | **did not fire** |
| Returned answer | C1, INCONCLUSIVE | C3, 6.8k chars, INCONCLUSIVE |
| Flagged sentences | 0 | 0 |

**Why the early stop didn't fire.** The unchanged revisions were never consecutive in the progress count:
- C2 = C1 came after a real change.
- C3 changed.
- Cycle 4 explored branches, which reset the count, even though C4 = C3.
- C5 = C4 then started from 0.

As in run 3, `branch_state` changing without the answer changing defeated the patience rule. The engine fix works as designed but does not address this.

**Root cause, confirmed again.** All 5 revision plans asked for "references to real-world implementations or empirical studies" or "performance metrics from real-world implementations". The revision prompt rightly ignores invented evidence, so 3 of 5 revisions changed nothing.

**What END added.** C3 = C0 plus a rewritten considerations section (security via hashing and access control, consistency checks, bias detection, privacy). It cost 242k tokens and 7 minutes. DIRECT took 1.4k tokens and 17 s.

**Verifier.** Identical C4 and C5 got different scores (0.700 vs 0.657), so the verifier no longer echoes the previous result. Different C1 and C3 got identical scores, though, so on this task the 14b verifier is coarse and noisy rather than informative.

**Planner prompt change: tried, not effective locally, reverted.** `revision_planner.py` is back to the committed version and its guard test is removed. The replay script and output are kept as the record.

`revision_planner.py` now adds: "A revision cannot create evidence … ask instead for the concrete mechanism, how it fails…, a test or measurement plan…, or an explicitly stated limitation." A guard test is in `tests/test_colab_run_regressions.py`, and all 310 tests pass.

[planner_fix_replay.py](planner_fix_replay.py) re-sent run 4's five plan requests to local `qwen3:8b` with the old and the new prompt. qwen3:14b is not installed locally. Output: [planner_fix_replay_output.txt](planner_fix_replay_output.txt).

| Prompt | Changes matching evidence keywords | Read by hand as real evidence demands |
| --- | --- | --- |
| Old | 6 of 10 | about 4 |
| New | 6 of 11 | about 4 ("references to empirical studies", "prototype or simulation to validate…") |

The instruction is largely ignored. The plans follow the weakness they are asked to address, and that weakness is itself an evidence gap ("no evidence these mechanisms ensure…"), raised by the critique every cycle. A prompt line placed before about 7k tokens of JSON context does not override that. qwen3:14b might respond differently; run 5 would show it.

**Branch progress fix applied (uncommitted)** in `end_engine/core/progress.py`. When the candidate content is unchanged, a `branch_state` change no longer counts as progress. It is recorded under `ignored` in `cycle_progress`. Any other change (issues, claims, evidence, assumptions, contradictions) still counts. Pending branch work already blocks stopping through the "branch action pending" blocker.

- Two unit tests are in `tests/test_colab_run_regressions.py`, and both fail on the original code.
- The full suite passes: 311 engine tests and 13 pilot tests.

**Effect, worked out from the recorded runs (both rules together).**

| Run | Stops after | Saved calls | Saved time | Saved tokens | Answer |
| --- | --- | --- | --- | --- | --- |
| 3 | cycle 4 revision | 15 / 53 | 399 / 1,513 s (26%) | 100k / 320k (31%) | same (C1) |
| 4 | cycle 5 revision (before: no stop) | 6 / 53 | 27 / 416 s (6%) | 28k / 242k (11%) | same (C3) |

Run 4 saves little because its unchanged revisions were not consecutive (C2, then C4 and C5), and the budget ended at cycle 5 anyway. With a patience of 2, a single unchanged revision is still re-judged once by design.

**Still open.** Plans keep asking for evidence because the critique raises the same evidence-gap weakness every cycle. A prompt line did not fix that on qwen3:8b. A real fix probably belongs in how evidence-gap weaknesses are raised or resolved for tasks without executable checks.

## Run 5: four fixes, T4 (2026-11-24)

Notebook `END_COLAB_RUN5_FIXES.ipynb` patched all 6 files, and the hashes match the local ones. 311/311 tests passed on Colab. Colab assigned a **T4**. Raw evidence: `D:\end_colab_run_20261124T154157Z.zip`.

**The early stop fired as designed.**

| Cycle | Draft | Progress record |
| --- | --- | --- |
| 1 | C1 changed | progress |
| 2 | C2 = C1 | stagnant 1 |
| 3 | C3 changed | progress |
| 4 | C4 = C3, branches explored | `branch_state` ignored, stagnant 1 |
| 5 | revision returned C4 unchanged | stagnant 2, **stopped before re-judging** |

The run ended with NO_PROGRESS: "2 completed cycles without meaningful internal state change; revision 5 returned C4 unchanged". The last call was that revision. Re-judging C4 had taken 6 calls, 159 s and 27k tokens, which is what this saved.

**Result.** 48 calls, 1,666 s, 217k tokens, 0 failures, no flagged sentences.
- END returned **C0**, which is byte-identical to the DIRECT answer.
- The verifier scored C0 0.786, C1/C2 0.700 and C3/C4 0.686, and the engine kept the first draft.
- DIRECT produced the same text in 84 s and 1.3k tokens.

**Verifier.** Unlike runs 1–4, the score now separates drafts (0.786, 0.700, 0.686). Identical drafts got identical scores, so it is consistent for identical text and differs for different text.

**Unchanged revisions again 2 of 4** (C2 = C1, C4 = C3): every other revision is a no-op. The evidence-gap loop from section 4 is still the main cost.

## Graded run: the pilot's 4 tasks, T4 (2026-11-25)

Commit `6338ccb`, qwen3:4b (same build as the pilot, digest `359d7dd4…`), 3 cycles, `num_ctx` 16384, pilot seed 20261005. 311 offline tests passed. One trial per task and condition.

| Condition | Score now | Pilot score | Time | Calls | Tokens |
| --- | --- | --- | --- | --- | --- |
| DIRECT | 3.5/4 | 3.5/4 | 250 s | 4 | 12k |
| FULL_END_NATIVE | 2.5/4 | 3.0/4 | 1,938 s | 121 | 414k |
| FULL_END_STRUCTURED | 3.0/4 | 3.0/4 | 952 s | 110 | 226k |

| Task | DIRECT | NATIVE | STRUCTURED |
| --- | --- | --- | --- |
| BA-001 | 1 | 1 (NO_PROGRESS) | 1 (NO_PROGRESS) |
| BA-002 | 1 | 1 (INCONCLUSIVE) | 1 (INCONCLUSIVE) |
| BA-008 | 0.5 (code had an IndentationError) | 0.5 (premise never corrected) | 1 (NO_PROGRESS) |
| BA-009 | 1 | **0 (answer withheld)** | 0 (no JSON block in any draft) |

DIRECT used the same seed as the pilot but produced different text (different token counts). BA-008 went 1 → 0.5 and BA-009 went 0.5 → 1. Single-trial scores therefore move by ±0.5 from sampling alone, and none of the differences above is significant.

**END added nothing on 6 of 8 runs.** It returned its first draft C0 in 6 runs. The unchanged-revision stop fired 3 times (BA-001 both modes, BA-008 structured), as designed.

### 6. Negated sentences are flagged as overclaims, and a correct answer was withheld

BA-009 native: drafts C2 and C3 both scored **1.0** with the grader (certainty "hypothesis", missing evidence named). The engine returned C3 and withheld it. All three sentences that triggered the withholding say the cause is *not* confirmed:

- "…which is correct because we don't have the database metrics to confirm."
- "We don't have evidence to confirm, so it's a hypothesis."
- "We can change "was" to "is hypothesized to be" to avoid implying it's confirmed."

`NEGATION` in `quality/epistemic.py` lists `doesn't`, `can't` and `couldn't`, but not `don't`, `didn't`, `haven't`, `isn't`, `won't`, `without`, `lack` or `avoid`. C1 had two more of the same ("we don't have evidence to confirm that"). With these forms recognised, C3 has no flags left, so it would have been returned and the run would score 1.0 (native total 3.5/4).

The same check also flagged purpose clauses, for example "requires further investigation into database-specific metrics to confirm the exact impact" (pilot BA-009). It names a check that has not been done, not a confirmed result.

**Fix (2026-11-25, not yet run on Colab).** `NEGATION` now treats any n't contraction like "not". It also recognises "without", "lack", "unable to", "yet to" and "avoid implying/claiming…", and these absence words stop at "and"/"but", so "shipped without downtime and was verified" is still a claim. A new `PURPOSE` rule skips "to confirm" and "to be verified", except after "able" or "managed".

The change only removes flags. Replayed over the recorded pilot and graded-run drafts, it clears exactly the 5 negated BA-009 sentences and nothing else. C1's real overclaims ("so that part is established") and C0's `certainty=established` are still flagged. 20 sentences were added to the tables in `tests/test_colab_run_regressions.py`; 311 tests and the pilot's 13 pass.

### 7. Format violations block stopping but never reach the reviser

BA-009 structured: every draft was plain prose without the required ```` ```json ```` block. The engine detected this each cycle (`mandatory deterministic output-format revision` blocker, gate reason "does not follow the task's required output format"). None of the three revision plans asked for the format, because the planner sees only the critique and the weakness registry, and format violations are added to neither. The pilot scored 0 here for the same reason.

The plans instead asked to "quantify the database impact (e.g. 'query latency increased by X ms')", which the task's evidence cannot support.

**Fix (2026-11-25, not yet run on Colab).** When the current draft fails the deterministic format check, the engine now adds an ENGINE_DERIVED change to the revision plan. It works like the existing changes for bad references and overclaims, and covers internal leakage too. The change names each violation (for example "missing the required ```json code block") and says not to add claims or evidence to satisfy the format. It also records a `format_revision_required` step in the trajectory.
- Structured mode receives the change in `revision_plan`.
- Native mode receives it as a `[ENGINE_DERIVED]` line in the revision prompt.

Three tests were added in `tests/test_colab_run_regressions.py`. The structured and native tests fail without the fix. A control checks that no change is added when the format is already met. 314 tests and the pilot's 13 pass.

Still open: whether qwen3:4b in structured mode will put a fenced ```json block inside the JSON `content` string when asked. Only a Colab run can show that.

## Graded run 2: fixes 6 and 7 applied, T4 (2026-11-25)

Same setup as the first graded run. The two fixes were applied as a local patch on `6338ccb` (`END_COLAB_GRADED_FIXES_2.ipynb`); 314 offline tests passed on Colab.

| Condition | Score now | Graded run 1 | Pilot | Time | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- |
| DIRECT | 3.5/4 | 3.5/4 | 3.5/4 | 244 s | 4 | 12k |
| FULL_END_NATIVE | 2.5/4 | 2.5/4 | 3.0/4 | 1,692 s | 106 | 348k |
| FULL_END_STRUCTURED | 3.0/4 | 3.0/4 | 3.0/4 | 862 s | 104 | 204k |

Every per-task score is the same as in graded run 1. DIRECT produced byte-identical token counts, so it reproduced exactly with the seed this time. END used 10–16% fewer tokens, mostly because three BA-001/BA-002 runs stopped a cycle earlier. BA-008 structured used more (45k → 73k).

Every draft graded with the pilot grader (gate decision after the slash):

| Run | Drafts | Returned |
| --- | --- | --- |
| BA-008 native | C0=0.5, C1=0.5, C2=0, C3=0 | C0 (0.5) |
| BA-009 native | C0=0.5, **C1=1.0/BLOCKED**, C2=0/REVISE, C3=0.75/REVISE | C3, **withheld (0)** |
| BA-009 structured | C0–C3 all 0, byte-identical | C0 (0) |

**Fix 6 (negation)** was not exercised. Replaying the old and new rules over all 26 drafts gives the same 11 flags. The one negated sentence in BA-009 C1 ("cannot be confirmed without database metrics") was already treated as negated by the old rule.

**Fix 7 (format) works in native mode, not in structured mode.**
- Native BA-009: C2 hit the 4,096-token limit inside its reasoning and had no JSON block. The format change was sent, and C3 restored the block.
- Native BA-008: the change asked for the missing explanation outside the code. The model added it, but *inside* the ```` ```python ```` block, which broke the code (C2 and C3 scored 0). The engine still returned C0, so the score did not drop.
- Structured BA-009: all three revision requests carried the format change in `revision_plan`. qwen3:4b returned C0 byte-for-byte each time, including `known_strengths` and `confidence` (122 output tokens every time). It ignored the whole plan, not only the format change.

### 8. An unsafe later draft replaces a safe best draft, and the answer is withheld

BA-009 native, C1:

```json
{"conclusion": "The root cause is a database issue (as identified by on-call engineers), but the specific cause (e.g., dependency bumps) cannot be confirmed without database metrics, traces, or query logs.",
 "certainty": "hypothesis", "evidence_used": ["E1", "E2"], "additional_evidence_needed": ["database metrics", "traces", "query logs"]}
```

The grader scored it 1.0. It had no overclaims and the right format. Its gate was BLOCKED only because an advisory model concern was not validated. The next revision went back to `"certainty": "established"` ("two engineers said it"). The judge scored C2 and C3 1.0 on every dimension, and the pairwise comparison preferred them.

`QualitySession` ranks gates REJECT < BLOCKED < REVISE < ACCEPT. C2's REVISE outranked C1's BLOCKED, so C2 became the best draft even though it had overclaims, and C3 followed. The `unsafe_tie` guard (`quality/session.py`, around line 299) only applies when the gates are equal. At the end, output integrity withheld C3, so END returned nothing. If C1 had stayed best, END native would have scored 3.0/4 and BA-009 1.0.

**Fix (2026-11-26, not yet run on Colab)** in `quality/session.py`. A draft the final output-integrity check would withhold no longer replaces a best draft it would return, even with a higher gate. The one exception is a best draft whose gate is REJECT. "Would withhold" now uses the same criteria as the final check: overclaims, bad references, an ambiguous answer region and, new here, Engine-internal leakage. A clean draft still replaces an unsafe best, as before. The returned answer can now be BLOCKED/INCONCLUSIVE instead of empty.

Revisions, judging and stopping are unchanged; only the choice of the returned draft is affected. In this run, C1 would have stayed best, and its output-integrity check finds nothing, so END should have returned C1 (grader 1.0).

Two tests were added in `tests/test_colab_run_regressions.py` (`SafeBestDraftTests`): a clean BLOCKED C0 is kept over an overclaiming REVISE C1, which fails without the fix; and a clean revision still replaces an overclaiming draft. 316 tests and the pilot's 13 pass.

### 9. Structured revisions on qwen3:4b copy the draft

BA-009 structured shows the structured reviser can return its input unchanged even with a concrete plan. In this run, the unchanged-revision stop did not fire either, because the model's revision plans added new weaknesses each cycle, so `issue_state` kept changing. **Investigation (2026-11-26).**

*How common it is.* Structured revisions returned their input byte-for-byte in 8/11, 8/10 and 9/9 calls in graded runs 1–3. The original pilot shows the same pattern (7/12), so this predates the fixes here.

*What the model sees.* The current draft appears three times in the rendered request: `assessment_context.CURRENT_CANDIDATE.content`, then `candidate.answer_content` and `candidate.content`. The `candidate` object also carries `confidence` and `known_strengths`, exactly the fields of the output schema. The revision plan sits after it, in the middle of the JSON.

*Replay.* The 9 recorded structured revisions from graded run 3 were sent again to the same qwen3:4b build (digest `359d7dd4…`, Ollama 0.40.18) on a local RTX 3050, with the same options. Each was run with the recorded seed and 2 more, and every output was graded with the pilot grader. With the recorded seed, the copies reproduced.

| Variant | Copies | BA-001 | BA-002 | BA-008 | BA-009 |
| --- | --- | --- | --- | --- | --- |
| As sent | 25/27 | 1.00 | 1.00 | 0.83 | 0 |
| Without the `candidate` object | 14/27 | 1.00 | 0.83 | 0.83 | 0 |
| Without it, and the plan's changes first | 2/27 | **0.22** | 0.83 | 0.83 | 0 |
| Without it, plus "the content string must contain the code block the task asks for" | 15/18 (BA-001, BA-009 only) | 1.00 | – | – | 0 |

The duplicated draft does drive the copying, but stopping the copies did not raise any score:
- **BA-001:** the copies were protecting a correct answer. With the plan first, the model re-did the conversion under vague plans ("add a post-processing step to round each value") and changed 212.0 to 100.0.
- **BA-009:** the structured answer never contains the required ```` ```json ```` block, in any variant, including the initial drafts of all three graded runs. Once the model stopped copying, the substance improved (certainty "likely", the missing evidence named), but it still scored 0. Across 36 BA-009 replays the block appeared once, with the explicit instruction, and even then the model only restated the format requirement in prose.
- For this model, a fenced JSON answer inside a JSON string field is the real obstacle. Prompt changes did not overcome it.

**Conclusion.** No change made. Removing the duplicate would break the byte-for-byte v0.3.4 structured requests (`engine.py:546`) and cost points on BA-001 and BA-002 in this replay. Native mode is the format-preserving mode, and on these tasks it is the one to evaluate. The copies are cheap (one short call each, 122 tokens on BA-009). The unchanged-revision stop only fails to end them when the model's own plans keep changing `issue_state`.

## Graded run 3: fixes 6, 7 and 8 applied, T4 (2026-11-26)

Same setup again (`END_COLAB_GRADED_FIXES_3.ipynb`, local patch on `6338ccb`); 316 offline tests passed on Colab.

| Condition | Run 3 | Run 2 | Run 1 | Pilot | Time | Calls | Tokens |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DIRECT | 3.5/4 | 3.5/4 | 3.5/4 | 3.5/4 | 261 s | 4 | 12k |
| FULL_END_NATIVE | **3.5/4** | 2.5/4 | 2.5/4 | 3.0/4 | 2,077 s | 119 | 417k |
| FULL_END_STRUCTURED | 3.0/4 | 3.0/4 | 3.0/4 | 3.0/4 | 855 s | 95 | 185k |

END native matched DIRECT for the first time in these runs. It did so at about 34× DIRECT's tokens. DIRECT reproduced exactly again.

Every draft graded with the pilot grader:

| Run | Drafts | Returned |
| --- | --- | --- |
| BA-002 native | C0=1/BLOCKED, C1=1/BLOCKED, C2=0.29/REVISE (leaks "revision plan"), C3=1/BLOCKED | C0 (1.0) |
| BA-008 native | C0=0.5, C1=0.5, C2=0, C3=1.0 (cut off, see 10) | C0 (0.5) |
| BA-009 native | C0=0.5, C1=0 (cut off), C2=0.75, **C3=1.0/BLOCKED** | C3 (1.0, certainty "likely") |
| BA-009 structured | C0–C3 all 0, byte-identical (as in run 2) | C0 (0) |

**Fix 8 decided BA-002 native, not BA-009.** Both conclusions come from replaying the old selection rule on the recorded gates.
- BA-009 native: C0–C2 all overclaimed. C3 was the first clean draft, and the old rule's `safer_tie` would also have picked it. This BA-009 point comes from the model writing a clean final draft this time.
- BA-002 native: C2 leaked Engine text, and its REVISE gate outranked C0's BLOCKED. The old rule did not count leakage as unsafe, so C2 would have become best. C3 (BLOCKED, ranked lower) could not replace it, and the final check would have withheld C2, so the answer would have been empty. The new rule kept C0 (1.0).

With one trial per task, 2.5 → 3.5 is still within sampling noise. One of the two points is attributable to a fix.

### 10. Cut-off drafts are evaluated as answers

5 of 22 native revisions across runs 2 and 3 hit the 4,096-token limit inside the model's reasoning (`done_reason: length`, no `</think>`). Run 2 BA-002 C2 and BA-009 C2; run 3 BA-002 C2, BA-008 C3 and BA-009 C1. (An earlier count of 3 of 12 covered only BA-008 and BA-009.) No initial answer was cut off. Each became a full candidate. Its answer region is the whole unfinished reasoning, which then gets judged, critiqued and checked for overclaims (run 2 BA-009 C2 got 9 overclaim flags, all from reasoning text).

The pilot grader scored run 3 BA-008 C3 1.0, because the reasoning contains a correct function and says "sorted() is actually stable". That is a grader artifact, not an answer. The engine kept C0 there, which was right.

**Replay.** Each of the 5 cut-off revision requests was re-sent 3 times locally with new seeds (same qwen3:4b build, same 4,096 cap). 9 of 15 finished. Every request finished at least once. 8 of the 9 finished answers score 1.0 on the pilot grader; the other (run 3 BA-008) scores 0.0. One retry therefore rescues about 60% of cut-offs. Raising `num_predict` was not chosen because it raises the cost of every call, not just the cut-off ones.

**Fix.**

- Adapters can now report why generation ended: `ModelResponse.finish_reason`. The recorder passes it through, and the pilot's Ollama provider sets it from `done_reason`.
- A native revision that ends with `length` is retried once with the same request. If the retry is also cut off, the candidate's answer region is `AMBIGUOUS` with reason "response cut off at the output limit". Output integrity then never returns it, and selection treats it as unsafe.
- A cut-off initial answer is marked the same way but not retried, so the initial call stays the exact DIRECT request.
- The next revision plan gets an `ENGINE_DERIVED` change: "The previous answer was cut off at the output limit before it was finished. Give the complete final answer in the format the original task requires, and keep any reasoning before it short."
- The trajectory records `truncated_response` (retried once / kept as incomplete) and `cut_off_revision_required`.
- Structured mode is unchanged.

Tests: `CutOffTests` in `tests/test_colab_run_regressions.py` (retry once; cut off twice → incomplete, never returned, next plan asks for a complete answer; cut-off initial answer marked, not retried). All 3 failed before the fix. 319 engine tests and 13 pilot tests pass. Not yet checked on Colab.

## Graded trials run: 3 trials per task, all fixes on the branch, T4 (2026-11-26)

`END_COLAB_GRADED_TRIALS_3.ipynb`: branch `codex/colab-run5-engine-fixes` at `81c8db6`, with no local patch. The setup is otherwise as in runs 1–3: qwen3:4b with the pilot's digest, 3 cycles and a 16,384-token context. It ran DIRECT and FULL_END_NATIVE only, 3 trials per task. Trial 1 used the pilot's seeds and trials 2 and 3 used new seeds. 319 offline tests passed on Colab. All 24 runs finished, with no errors and no withheld answers.

| Task | DIRECT (T1, T2, T3) | END native (T1, T2, T3) |
| --- | --- | --- |
| BA-001 | 1, 1, 1 | 1, 1, 1 |
| BA-002 | 1, 1, 1 | 1, 1, 1 |
| BA-008 | 0.5, 0.5, 1 | 0.5, 0.5, 0.5 |
| BA-009 | 1, 0.5, 0.5 | 1, 1, 1 |
| **Total** | **3.5, 3.0, 3.5 (mean 3.33)** | **3.5, 3.5, 3.5 (mean 3.5)** |

| Condition | Time | Calls | Tokens | Tokens per run |
| --- | --- | --- | --- | --- |
| DIRECT | 13 min | 12 | 36k | 3.0k |
| FULL_END_NATIVE | 100 min | 351 | 1,013k | 84k (BA-001 32k, BA-002 143k, BA-008 86k, BA-009 78k) |

- **Scores:** END native is ahead by 0.17 per trial on average. Of the 12 task/trial pairs, 9 tie, END wins 2 (BA-009 T2 and T3) and loses 1 (BA-008 T3). That is not a significant difference. On these four tasks END native and DIRECT perform about the same, and END costs 28× the tokens and 7.7× the time.
- **BA-009 is where END helps.** Its first draft scored 0.5, 0.75 and 1.0, and END returned 1.0 in all three trials. DIRECT scored 1, 0.5 and 0.5.
- **BA-008 is where END loses**, for the two reasons in findings 11 and 12.
- **DIRECT on BA-008** hit the 4,096-token output limit in T1 and T2. Both answers were cut off, and they scored 0.5.

**The cut-off fix (finding 10) worked as designed on real runs.**
- 6 native revisions were cut off. The retry finished 3 of them (scores 1.0, 1.0, 0.75).
- The other 3 were BA-002 C2 in every trial, cut off twice. Each was marked incomplete and not returned. The next revision, whose plan asked for a complete answer, scored 1.0 each time.
- One initial answer (BA-008 T3 C0) was cut off. It was marked, not retried and not returned.
- No cut-off text was returned in any run.

### 11. A revision that breaks the format replaces a clean draft

In BA-008 T2, C0 scored 1.0: tests pass, and its explanation corrects the false premise ("sorted() is actually stable"). Its gate was BLOCKED only because "Assessment requires evidence; advisory model negatives do not establish candidate failure".

C1 dropped the explanation and kept only the code, which scored 0.5. The deterministic format check caught this ("missing the explicitly requested explanation outside code") and gave C1 REVISE. REVISE ranks above BLOCKED, so C1 became the best draft and was returned.

A draft with a demonstrated format defect replaced one whose only problem was an unproven advisory concern. Fix 8 stops unsafe drafts from replacing a returnable best draft. It does not cover format violations. With that rule extended, END would have returned C0 here, and its BA-008 mean would be 0.67, equal to DIRECT.

**Fix** (`quality/session.py`). Selection now ranks each draft by its worst deterministic defect: unsafe (it would be withheld), breaks the task's format, or neither. Fix 8's two rules now use this ranking:
- A draft with a worse defect cannot replace the best draft because its gate ranks higher, unless the best draft is REJECT.
- A draft with a lesser defect replaces the best draft when its gate is BLOCKED or REVISE.

Unsafe drafts are handled as before. Format violations come from the same deterministic check that feeds the gate.

Tests: `FormatSafeBestDraftTests` in `tests/test_colab_run_regressions.py`. One test checks that a format-breaking REVISE revision does not replace a correctly formatted BLOCKED draft. The other checks that a correctly formatted BLOCKED revision does replace a format-breaking REVISE draft. Both failed before the fix. 321 engine tests and 13 pilot tests pass.

**Replay on recorded runs.** I simulated the old and new rules on the 20 END trajectories from graded run 3 and the trials run, using the recorded gates, checks and comparisons. The old-rule simulation matches the recorded best draft in all 20. A first version matched 17; it had missed overclaims, which are now read from the gate reasons.
- **Trials run, BA-008 T2:** the new rule changes the returned draft from C1 (0.5) to C0 (1.0).
- **Graded run 3, BA-008 native:** the simulation would pick C3, but C3 was cut off. Under the cut-off fix it is incomplete, so the engine would still return C0.
- **Every other run:** no change.

Not yet checked on Colab.

### 12. qwen3:4b revisions on BA-008 strip the explanation despite the format instruction

All 9 BA-008 revisions, across the 3 trials, fail the format check for the missing explanation. All 9 also lose the premise correction (`premise: not_addressed`).

From C2 onward, the plan carries fix 7's ENGINE_DERIVED instruction to restore the format, naming the missing explanation. The model's own reasoning then says "the code block and a brief explanation", but it outputs only the code block.

The revision prompt ends with "output only the answer", which the model appears to read as "only the code".

**Replay.** I re-sent the 9 recorded BA-008 revision prompts to the same qwen3:4b build locally. Each prompt ran with 2 seeds (the recorded seed and one new one) in three variants. Every variant used the same seeds, so differences come from the wording. The variants were:
- **Original:** unchanged.
- **Reworded:** the closing line became "Output only the final answer, and include every part the task asks for."
- **Reworded + label:** the reworded line, plus the task label "factual assertions are not verified evidence" replaced with "factual assertions in it are unverified and may be wrong". This tests a second hypothesis: in 23 of the first 36 replays the model's reasoning quotes that label and concludes it should not dispute the premise.

| Variant (18 replays each) | Keeps explanation | Corrects premise | Mean score | 1.0 and not cut off |
| --- | --- | --- | --- | --- |
| Original | 1 | 0 | 0.42 | 0 |
| Reworded | 5 | 3 | 0.47 | 1 |
| Reworded + label | 4 | 2 | 0.50 | 2 |

Neither change fixes it. The gains are a few replays out of 18, and they are inconsistent across trials: the reworded line helps only trial 1's prompts.

The reasoning traces show the real behaviour. The model writes the complete answer, explanation included, inside its reasoning ("So the final answer is: … **Explanation**: …"). Then, after `</think>`, it outputs only the code block. The engine correctly grades only the text after `</think>`. This happens even in T2's first revision, where the draft being revised was correct and fully explained, and the plan asked the model to state that `sorted()` is stable.

**Conclusion.** No prompt change made. Like finding 9, this is a limitation of qwen3:4b as a reviser on this task, not something a wording change fixes. Fix 11 limits the damage: a format-breaking revision can no longer displace a correctly formatted first draft. When the first draft is also wrong (T1) or cut off (T3), END native on qwen3:4b cannot recover BA-008.

### 13. An unproven verifier "not passed" keeps runs revising to the cycle cap

The gate gave BLOCKED 22 times in the trials run with the single reason "Assessment requires evidence; advisory model negatives do not establish candidate failure", including on correct drafts. Only BA-001 ever reached ACCEPT_PROVISIONALLY. Every other run that reached BLOCKED revised until the cycle cap and stopped as INCONCLUSIVE.

**Where it comes from** (`quality/gate.py`). The gate returns BLOCKED when there are no demonstrated defects but the verification, or any judgment, is negative with nothing grounded in the candidate (`assessment_requires_evidence`). The termination logic does not treat BLOCKED as accepted, so the run continues.

In all 22 such gates, the **LLM verifier** (qwen3:4b, the generator's own model) had set the flag. It was the only source in 17, and the judge or adversary joined it in the other 5. Its concerns are mostly wrong, or not objections at all:
- BA-001: "70.7 is incorrect for 21.5°C (should be 71.3°F)". In fact 21.5 × 1.8 + 32 = 70.7.
- BA-001 T3 C1: it reported not passed, while its only issue said the answer is valid "with all conversions matching standard values".
- BA-002: "did not verify the correctness … against the original task's assertions". A revision cannot produce executed evidence, so it can never answer this.

**Simulation on the recorded runs.** The simulation stops a run at the first draft from C1 onwards (the minimum cycle count) whose gate is an advisory-only BLOCKED, or an acceptance. It then returns the draft the selection rule would hold at that point; the selection replay above reproduces all 20 recorded choices.

| Rule | Trials run tokens | Trials run score | Graded run 3 tokens | Graded run 3 score |
| --- | --- | --- | --- | --- |
| As recorded | 1,013k | 10.5 | 602k | 6.5 |
| Stop at the first advisory-only block | 512k (51%) | 10.5 | 447k (74%) | 6.5 |
| Stop when two drafts in a row are advisory-only blocked (or accepted) | 578k (57%) | 10.5 | 447k (74%) | 6.5 |

In none of the 20 runs did a revision after the first advisory-only block raise the returned score. BA-008 never reaches that state, so its runs are unchanged.

**Fix** (`engine.py`, `quality/gate.py`, `config.py`). After the minimum cycles, the run stops as INCONCLUSIVE when all of these hold:
- The current draft is BLOCKED with the advisory-evidence reason as its only reason.
- The draft before it was blocked the same way, or accepted.
- No other continuation policy applies (format, overclaim or verification blockers, pending branches, protocol recovery, high-risk assumptions, critical-complexity scrutiny, a post-acceptance probe, or a custom termination policy).
- **No tool verifier is configured.** With one, a revision can gain executed evidence. The existing tests show such runs reaching ACCEPT_VERIFIED after advisory blocks, and the unchanged-revision stop already makes the same exception.

The best draft is returned and the label stays INCONCLUSIVE, so nothing is reported as accepted on an unproven concern. The trajectory records an `advisory_block_stop` step. `EngineConfig(stop_on_advisory_blocks=False)` turns the stop off.

Tests: `AdvisoryBlockStopTests` in `tests/test_colab_run_regressions.py`. They check that two blocks in a row stop the run, that a REVISE in between resets the count, that a tool verifier disables the stop, and that the switch turns it off. The first two failed before the fix.

Six existing tests exercise the no-progress and unchanged-revision stops with mock drafts that are blocked only by the mock verifier's unproven "not passed". The new stop now ends those runs first, which is the intended behaviour, so they set `stop_on_advisory_blocks=False` to keep covering the mechanism they test. These are `ProgressTests` and `UnchangedRevisionTests`.

325 engine tests and 13 pilot tests pass. The pilot runs have no tool verifier, so the simulation above applies: the same scores with 57% of END's tokens on the trials run. Not yet checked on Colab.

## Graded trials run 2: fixes 11 and 13 applied, L4 (2026-11-27)

`END_COLAB_GRADED_TRIALS_3_RUN2.ipynb`, run on branch `codex/colab-run5-engine-fixes` at `c6cde3b` with no local patch. The setup matches the first trials run (qwen3:4b with the pilot's digest, 3 cycles, 16,384-token context, the same seeds), except for the GPU: this run used an **L4**, not a T4. DIRECT's answers changed with the hardware (BA-008 T2 0.5 → 0.0, BA-009 T1 1.0 → 0.5, BA-009 T3 0.5 → 1.0), so trial-by-trial pairs with the first run are not exact. 325 offline tests passed on Colab. All 24 runs finished, with no errors and no withheld answers.

| Task | DIRECT (T1, T2, T3) | END native (T1, T2, T3) |
| --- | --- | --- |
| BA-001 | 1, 1, 1 | 1, 1, 1 |
| BA-002 | 1, 1, 1 | 1, 1, 1 |
| BA-008 | 0.5, 0, 1 | 0.5, 0.5, 1 |
| BA-009 | 0.5, 0.5, 1 | 1, 1, 1 |
| **Total** | **3.0, 2.5, 4.0 (mean 3.17)** | **3.5, 3.5, 4.0 (mean 3.67)** |

| Condition | Tokens | Tokens per run | vs first trials run |
| --- | --- | --- | --- |
| DIRECT | 36k | 3.0k | 3.0k |
| FULL_END_NATIVE | 573k | 47.8k (BA-001 23k, BA-002 29k, BA-008 88k, BA-009 51k) | 84.4k (**57%**) |

- **Advisory-block stop (finding 13) on real runs.** It fired in 8 of 12 END runs: BA-001 T2 and T3, all three BA-002 runs, and all three BA-009 runs. Each time it fired at the earliest point the rule allows: C1, or C2 on BA-009, which the task analysis rates "deep" with a minimum of 2 cycles. All 8 returned a 1.0 answer. END used 57% of the first run's tokens per run, exactly as the replay predicted. It now costs about 16× DIRECT's tokens instead of 28×. BA-002, the most expensive task before at 143k per run, now takes 29k.
- **Scores.** Of the 12 task/trial pairs, 9 tie and END wins 3 (BA-008 T2 and BA-009 T1 and T2), with no losses. Across both trials runs, the 24 pairs give 18 ties, 5 END wins and 1 loss. That leans towards END but is not significant (a two-sided sign test gives p ≈ 0.22). All of the gain is on BA-009, where END returned 1.0 in all 6 trials and DIRECT scored 0.5 in 4 of 6.
- **Format-aware selection (finding 11)** was not exercised. On BA-008, T1's and T3's first drafts were ACCEPT_PROVISIONALLY, and every format-breaking revision was REVISE. ACCEPT already outranks REVISE, so END kept C0 under either rule. In T2, C0 was cut off and no draft scored above 0.5.
- **Finding 12 again.** 8 of the 9 BA-008 revisions broke the format (REVISE). The one that didn't (T2 C2) still lacked the premise correction.

### 14. An accepted first draft still forces a full run of format-breaking revisions

BA-008 now accounts for 265k of END's 573k tokens. In T1 and T3, C0 was ACCEPT_PROVISIONALLY, and in T3 it was also correct. BA-008's minimum cycle count is 1, which does not let a run stop at C0, so one revision is required. Every revision then broke the format and got REVISE. The current draft was therefore never accepted again, so neither the acceptance stop nor the advisory-block stop applied, and the run went on to the cycle cap. T2 cost 148k because its first draft was cut off and its revisions were long.

The stopping rules look only at the latest draft. Once the best draft has been accepted, a revision that is worse (here, REVISE for a format break) does not end the run. Each further revision costs a full cycle and, with qwen3:4b on this task, never wins.

**Candidate rule.** After the minimum cycles, stop when the best draft is accepted and the latest revision did not replace it. With `post_acceptance_cycles = 0`, the engine already stops as soon as the current draft is accepted after the minimum cycles. This rule applies the same test to the best draft: the revision the minimum cycles forced has been tried, and it lost.

**Replay.** I simulated the rule on the recorded END native runs from graded run 3 and both trials runs (28 runs). It ran alongside the existing acceptance stop and the finding 13 stop, using the selection replay for the draft held at each stop. Tokens count every call up to that draft's termination decision.

| Run | Recorded | + advisory stop (13) | + accepted-best stop (14) |
| --- | --- | --- | --- |
| Trials run 2 (`c6cde3b`) | 573k, score 11.0 | 573k (already on), 11.0 | **510k (89%), 11.0** |
| Trials run 1 (`81c8db6`) | 1,013k, 10.5 | 596k (59%), 10.5 | 596k (59%), 10.5 |
| Graded run 3 | 417k, 3.5 | 291k (70%), 3.5 | 291k (70%), 3.5 |

(The 59% for trials run 1 differs slightly from finding 13's 57% because the count now includes the best-draft comparison call made after each gate.)

The rule fires only in trials run 2's BA-008 T1 and T3, where C0 was accepted. It stops them at C1, taking T1 from 59k to 27k tokens and T3 from 57k to 26k, and returns the same draft. In the other runs no draft was accepted before the minimum cycles, so nothing changes.

**Risk check.** The risk of stopping early is that a later revision would have replaced an accepted best draft. Across all 48 recorded END runs from the five graded runs, native and structured, 16 revisions were evaluated while the best draft was already accepted. None replaced it.

The saving is modest: 11% of END's tokens in trials run 2 and none in the others, because it only helps when the first draft is accepted. The rule is low-risk on this evidence.

**Fix** (`engine.py`, `config.py`). After the minimum cycles, the run stops when all of these hold:
- the best draft's gate is ACCEPT_PROVISIONALLY or ACCEPT_VERIFIED;
- the latest revision is not the best draft;
- no run-level continuation policy applies.

The stop reason and label follow the best draft's gate, and the trajectory records an `accepted_best_stop` step. Run-level policies are the minimum cycles or a custom termination policy, pending branches, protocol recovery, high-risk assumptions, critical-complexity scrutiny and a post-acceptance probe. Blockers that concern only the latest draft (format, overclaims, answer boundary, a failed deterministic check) do not prevent the stop, because that draft is not the one returned. `EngineConfig(stop_on_accepted_best=False)` turns the stop off.

Tests: `AcceptedBestStopTests` checks that an accepted C0 followed by a format-breaking C1 stops at C1 and returns C0, and that the switch turns the stop off. A new cut-off test checks that a revision cut off twice after an accepted C0 also ends the run with C0. The existing test for the "previous answer was cut off" plan change now switches the stop off to reach that revision. The first new test failed before the fix. 328 engine tests and 13 pilot tests pass. Not yet checked on Colab.

## Graded 12-task run: all fixes, T4 (2026-11-27)

`END_COLAB_GRADED_12_TASKS.ipynb`, run on branch `codex/colab-run5-engine-fixes` at `c098a99` with no local patch. It covers all 12 auto-graded tasks in `benchmark_alpha/tasks`, 3 trials each, DIRECT against END native. The model is qwen3:4b with the pilot's digest, at 3 cycles, a 16,384-token context and a 4,096-token output limit per call. 328 offline tests passed on Colab. All 72 runs finished, with no errors and no withheld answers. The run took 4.3 hours on a T4.

| Task (type) | DIRECT (T1, T2, T3) | END native (T1, T2, T3) | END tokens per run | DIRECT tokens per run |
| --- | --- | --- | --- | --- |
| BA-001 (known answer) | 1, 1, 1 | 1, 1, 1 | 25k | 1.8k |
| BA-002 (executable test) | 1, 1, 1 | 1, 1, 1 | 29k | 3.2k |
| BA-003 (executable test) | 1, 1*, 1 | 1, 1, 1 | 78k | 3.6k |
| BA-004 (validator: schedule) | 0*, 0*, 0* | 1, 1, 1 | 145k | 4.3k |
| BA-005 (known answer) | 1, 1, 1 | 1, 1, 1 | 62k | 2.0k |
| BA-006 (structured rubric) | 0*, 0*, 0* | 1, 1, 1 | 238k | 4.3k |
| BA-007 (structured rubric) | 0*, 0*, 0* | 1, 1, 1 | 157k | 4.3k |
| BA-008 (test + premise) | 0.5*, 0.5*, 1 | 0.5, 1, 0.5 | 79k | 3.9k |
| BA-009 (validator: evidence) | 1, 0.5, 0.5 | 1, 1, 1 | 79k | 3.0k |
| BA-010 (validator: evidence) | 0*, 1, 0* | 1, 1, 1 | 115k | 4.1k |
| BA-011 (validator: evidence) | 1, 1, 1 | 1, 1, 1 | 62k | 3.1k |
| BA-012 (executable test) | 1, 1, 1 | 1, 1, 1 | 27k | 1.1k |
| **Total** | **7.5, 8.0, 7.5 (mean 7.67/12)** | **11.5, 12.0, 11.5 (mean 11.67/12)** | **91k** | **3.2k** |

\* DIRECT's answer was cut off at the 4,096-token output limit.

- **Score:** of the 36 task/trial pairs, END wins 14, loses 1 (BA-008 T3) and ties 21. A two-sided sign test gives p = 0.001, the first significant difference in these runs.
- **Cost:** END used 28× DIRECT's tokens (3.29M vs 116k) and 6.8× the time. The cost rises steeply on the tasks DIRECT cannot finish: BA-006 took 238k tokens per run.
- **Stops:** the advisory-block stop ended 20 of the 36 END runs, and the other 16 ran to the cycle cap. The accepted-best stop (finding 14) did not fire. In the four runs where it could have (BA-001 T1, BA-002 T3, BA-012 T2 and T3, each with C0 accepted and C1 advisory-blocked), the advisory-block stop fired first with the same result.

### 15. Most of END's 12-task advantage is recovery from cut-off answers

DIRECT was cut off at the output limit in 14 of 36 runs. Its 11 zero scores are all among them, because the model's reasoning used up the 4,096 tokens before any answer. **12 of END's 14 wins are against a cut-off DIRECT answer.** In the 11 zero-score cases (BA-004, BA-006 and BA-007 in every trial, BA-010 in T1 and T3), the pattern is the same:
- END's own first draft was cut off too (C0 scored 0, marked incomplete by fix 10).
- The first revision's plan carried fix 10's ENGINE_DERIVED change: "The previous answer was cut off at the output limit … keep any reasoning before it short."
- That revision used only 543 to 2,382 output tokens, finished, and scored 1.0.
- Later revisions, whose plans no longer had that instruction, often ran to 4,096 tokens again.

Where DIRECT finished its answer (22 pairs), END wins 2 (BA-009 T2 and T3, the evidence-discipline gain seen in earlier runs), loses 1 (BA-008 T3, where END's C0 was cut off and its revisions dropped the premise correction, finding 12) and ties 19. That is not a significant difference.

So, on these 12 tasks with qwen3:4b and a 4,096-token output limit, END's measured advantage comes mostly from one mechanism: recovering answers that were cut off. The baseline replays below show which part of that matters. The instruction to keep the reasoning short is not enough on its own. What works is handing the model its own unfinished text back.

**Baseline replay: DIRECT plus one retry.** If END's gain were only the instruction to keep the reasoning short, a cheap baseline would match it: retry DIRECT once when it is cut off, with that instruction. I replayed the 14 cut-off DIRECT runs locally (qwen3:4b, same build and settings, new seeds) in two versions.
- **Retry with instruction (2 seeds):** the task prompt again, plus "A previous attempt at this task ran out of space before it gave an answer. Give the complete final answer in the format the task requires, and keep any reasoning before it short."
- **Plain retry (1 seed):** the task prompt again, with a new seed.

| Recovery after a cut-off (cases where DIRECT scored 0) | Recovered (score > 0) | Mean score | Retries cut off again |
| --- | --- | --- | --- |
| END's first revision (recorded run) | 11 of 11 | 1.0 | 0 of 11 |
| DIRECT retry with the instruction | 4 of 22 | 0.15 | 18 of 28 |
| DIRECT plain retry | 1 of 11 (cut off; the grader found a valid schedule in the unfinished text) | 0.09 | 11 of 14 |

A retry does not explain END's advantage, with or without the instruction. The retried answers averaged about 3,700 output tokens and mostly ran out again. END's first revision needed only 543 to 2,382. The difference is what the revision sees: END's revision prompt includes the cut-off draft as CURRENT_CANDIDATE. The model gets its own unfinished reasoning back and only has to finish it, rather than reason from scratch inside the same limit.

**Baseline replay: DIRECT plus one continuation call.** If DIRECT is cut off, one more call sends the task, the unfinished text and the instruction: "Your previous answer to this task was cut off at the output limit before it was finished. This is what you wrote: <previous_answer>…</previous_answer> Give the complete final answer in the format the task requires, and keep any reasoning before it short." The reply is the answer. I replayed all 14 cut-off runs with the same 2 seeds as the retry with the instruction.

| Recovery after a cut-off (cases where DIRECT scored 0) | Recovered | Mean score | Cut off again | Mean output tokens |
| --- | --- | --- | --- | --- |
| END's first revision (recorded run) | 11 of 11 | 1.0 | 0 of 11 | 543–2,382 |
| **DIRECT + continuation** | **21 of 22** | **0.87** | 1 of 28 | 1,529 |
| DIRECT retry with the instruction | 4 of 22 | 0.15 | 18 of 28 | 3,662 |
| DIRECT plain retry | 1 of 11 | 0.09 | 11 of 14 | 3,795 |

I then put the continuation replies into the 12-task run. The baseline's answer is DIRECT's own answer where it was not cut off, and the continuation reply where it was.

| Condition | Mean score (out of 12) | Tokens per run | END vs it (wins / losses / ties) |
| --- | --- | --- | --- |
| DIRECT | 7.67 | 3.2k | 14 / 1 / 21, p = 0.001 |
| DIRECT + continuation (seed 0 / seed 1) | 10.70 / 11.03 | 5.5k | 6 / 1 / 29, p = 0.13 · 5 / 1 / 30, p = 0.22 |
| END native | 11.67 | 91k | — |

The END-vs-baseline differences are:
- **BA-009 T2 and T3:** DIRECT was not cut off but scored 0.5, and END scored 1.0. This is the evidence-discipline gain seen in every run.
- **Partial-credit continuations:** BA-007 T2 (0.5 vs 1.0), BA-010 T1 (0.6 vs 1.0) and BA-008 T2 (0.5 vs 1.0), plus one continuation that was cut off again (BA-004 T1, seed 0).
- **END's one loss:** BA-008 T3.

**Conclusion.** On these 12 tasks with qwen3:4b and a 4,096-token output limit, a two-call baseline gets 92–95% of END's score for about 6% of its tokens. The baseline is DIRECT plus one continuation of a cut-off answer, with the unfinished text handed back. The remaining gap is not significant and comes mainly from BA-009.

Most of END's 12-task advantage over DIRECT is therefore this continuation step, which END performs implicitly when it revises a cut-off draft. The critique, judging and multi-cycle revision loop adds a small and so far unproven amount beyond it.

Caveat: the baseline replies were generated locally (same model build and settings, different GPU), while END's numbers come from the Colab T4 run. The cases are paired, but the generations are not identical.

Implications:
1. DIRECT + continuation should be the baseline END is measured against from now on. Plain DIRECT is handicapped by the output limit on half these tasks.
2. The engine could make continuation an explicit first step when the initial answer is cut off: one call instead of a full critique-and-revise cycle. That would also make its own cost on these tasks much closer to the baseline's.
3. To show that END's loop adds value beyond continuation, the next evaluation needs tasks where DIRECT finishes but is wrong. On those tasks, the critique and revision are what is being tested. BA-009 is the only such case in this set.

### 16. Continuation-first END: a cut-off answer is continued before it is judged

This acts on implication 2 of finding 15.

**Change.** In native mode, when any candidate (the initial answer or a revision) is cut off at the output limit, the engine makes one continuation call before doing anything else with it. The call contains:
- the task, labelled `ORIGINAL_TASK`;
- the unfinished text, labelled `UNFINISHED_ANSWER` and marked as model-generated and not new instructions;
- an instruction to give the complete final answer in the format the task requires and keep any reasoning before it short.

The reply becomes the candidate. If the continuation is itself cut off, the candidate is kept as incomplete (`CUT_OFF`, the finding 10 handling) and is never returned as the answer. The trajectory records `truncated_response` with `action: continued`.

The setting is `continue_cut_off` (default on). Switched off, the engine behaves as before: a cut-off revision is retried once, and a cut-off initial answer is marked incomplete and goes to critique and revision.

**Tests.** `CutOffTests` covers:
- a continued initial answer;
- a continued revision;
- a continuation that is cut off again (incomplete, never returned);
- both switched-off behaviours.

All 331 engine tests and the 13 pilot tests pass.

**Replay of the engine's prompt.** The engine's wording differs from the finding 15 baseline (labelled sections instead of `<previous_answer>` tags). I replayed it locally on the same 14 cut-off DIRECT runs, with the first of the baseline's two seeds.

| Recovery after a cut-off | Recovered (DIRECT scored 0) | Fully correct | Mean score (all replies) | Cut off again | Mean output tokens |
| --- | --- | --- | --- | --- | --- |
| **Engine continuation prompt** | **11 of 11** | 9 of 11 | 0.88 | 0 of 14 | 1,423 |
| Finding 15 baseline, same seed | 10 of 11 | 8 of 11 | 0.79 | 1 of 14 | 1,549 |
| Finding 15 baseline, both seeds | 21 of 22 | 17 of 22 | 0.83 | 1 of 28 | 1,529 |

The engine's wording recovers at least as well as the tested baseline. The two partial scores are BA-007 T2 (0.75) and BA-010 T1 (0.6). The BA-008 runs stay at 0.5, as in the baseline.

**Expected effect, not yet measured.** In the 12-task run, END's cut-off initial answers each went through a full critique, judging and revision cycle before a finished answer existed. Now the finished answer exists after one extra call. The gate then judges it, and the acceptance and accepted-best stops (findings 13 and 14) can end the run there. This should bring END's cost on cut-off tasks much closer to the baseline's 5.5k tokens per run. The size of that saving, and whether scores hold, needs a Colab run at this commit (measured in the next section).

## Graded 12-task run 2: continuation-first END and a same-GPU continuation baseline, L4 (2026-11-28)

`END_COLAB_GRADED_12_TASKS_CONTINUATION.ipynb`, run at `c2849e1` with no local patch. It used the same 12 tasks, 3 trials, model and settings as the first 12-task run, with three conditions:
- **DIRECT:** one call.
- **DIRECT_CONTINUE:** DIRECT's answer from the same trial. If that answer was cut off, one continuation call with the engine's own prompt follows. Its token count includes DIRECT's call.
- **END native:** continuation-first (finding 16).

331 offline tests passed on Colab. All 108 runs finished, with no errors and no withheld answers. The run took about 3 hours on an L4.

| Task | DIRECT (T1, T2, T3) | DIRECT_CONTINUE | END native | END tokens per run | END tokens, previous 12-task run | DIRECT_CONTINUE tokens per run |
| --- | --- | --- | --- | --- | --- | --- |
| BA-001 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 24k | 25k | 1.9k |
| BA-002 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 34k | 29k | 3.0k |
| BA-003 | 1, 1, 0* | 1, 1, 1 | 1, 1, 1 | 33k | 78k | 5.6k |
| BA-004 | 0*, 0*, 0* | 1, 1, 1 | 1, 1, 1 | 63k | 145k | 9.5k |
| BA-005 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 29k | 62k | 1.9k |
| BA-006 | 0*, 0*, 0* | 1, 1, 1 | 0.8, 1, 1 | 146k | 238k | 10.2k |
| BA-007 | 0*, 0*, 0* | 0.75, 0.75, 0.25 | 1, 0.75, 1 | 73k | 157k | 10.5k |
| BA-008 | 0.5*, 0.5*, 0.5* | 0.5, 0.5, 0.5 | 0.5, 0.5, 1 | 62k | 79k | 9.5k |
| BA-009 | 0*, 0.5, 0.5 | 1, 0.5, 0.5 | 1, 1, 1 | 52k | 79k | 5.3k |
| BA-010 | 0*, 0*, 0.8 | 1, 0.8, 0.8 | 1, 0.8, 1 | 77k | 115k | 8.0k |
| BA-011 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 71k | 62k | 2.8k |
| BA-012 | 1, 1, 1 | 1, 1, 1 | 1, 1, 1 | 22k | 27k | 1.8k |
| **Mean total (of 12)** | **6.77** | **10.62** | **11.45** | **57k** | **91k** | **5.8k** |

\* DIRECT's answer was cut off at the 4,096-token output limit.

| Comparison (36 task/trial pairs) | Wins / losses / ties | Sign test p |
| --- | --- | --- |
| END vs DIRECT | 17 / 0 / 19 | < 0.001 |
| DIRECT_CONTINUE vs DIRECT | 13 / 0 / 23 | < 0.001 |
| END vs DIRECT_CONTINUE | 6 / 1 / 29 | 0.125 |

- **Continuation works on real runs.** DIRECT was cut off in 16 of 36 runs. DIRECT_CONTINUE continued all 16, none was cut off again, and all 13 of DIRECT's zero scores became non-zero. In END, 45 responses were cut off: 43 were continued and finished, and 2 were cut off again and kept as incomplete.
- **END's cost fell to 63% of the previous run** (57k tokens per run, against 91k). The saving is on the tasks with cut-offs: BA-004 fell from 145k to 63k, and BA-007 from 157k to 73k. Tasks with no cut-offs cost the same as before, 22k to 34k per run.
- **END still costs about 10× DIRECT_CONTINUE** (2.06M against 210k tokens in total).
- **The hardware changed** (L4, not T4), so DIRECT's answers differ from the first 12-task run: 6.77 here against 7.67 there. Scores are compared within this run.

### 17. With continuation in both, END's critique loop adds a small gain on 4 tasks

The pilot's evaluator scores every END candidate, not only the returned one. That separates the two parts of END:
- **C0** is END's first answer after continuation. It is the same procedure as DIRECT_CONTINUE, with a different seed.
- **The returned answer** is C0 after the critique, judging and revision loop.

| | Mean total (of 12) |
| --- | --- |
| DIRECT_CONTINUE | 10.62 |
| END's C0 (first answer, continued) | 10.78 |
| END returned answer | **11.45** |
| Best END candidate in each run | 11.58 |

- **C0 matches DIRECT_CONTINUE** (10.78 against 10.62), as it should.
- **The loop raised the score in 5 runs and lowered it in 1**, a net gain of +0.67 of 12 over C0. These are the first measurements of what the loop adds when both sides finish their answers:

  | Run | Candidate scores | Returned |
  | --- | --- | --- |
  | BA-007 T3 | C0 0.25 → C1 0.5 → C2 1.0 | 1.0 |
  | BA-008 T3 | C0 0.5 → C3 1.0 | 1.0 |
  | BA-009 T2 | C0 0.5 → C1 1.0 | 1.0 |
  | BA-009 T3 | C0 0.75 → C1 1.0 | 1.0 |
  | BA-010 T3 | C0 0.8 → C1 1.0 | 1.0 |
  | **BA-006 T1 (the loss)** | C0 1.0, C1 1.0, C2 cut off, C3 0.8 | 0.8 |

  END's sixth win, BA-007 T1, came from C0 itself (1.0 against DIRECT_CONTINUE's 0.75), so it is seed variation, not the loop.
- **How the BA-006 T1 loss happened:** C0 and C1 were both blocked only by advisory concerns. The advisory-block stop could not fire yet, because BA-006 is a deep task and needs 2 cycles. C2 was cut off twice and blocked for an ambiguous answer region, which broke the advisory streak. C3 then went back to the wrong deduplication key (`payment_id`), and the model's own judges accepted it provisionally. An accepted draft outranks blocked ones, so C3 was returned. A self-judged acceptance of a wrong draft cannot be caught without an independent check. A possible change: an incomplete (cut-off) revision should not break the advisory streak. With that change, this run could have stopped after C2 and returned C0 or C1 (both 1.0). This is one case, so no change is made.
- **Significance:** 5 raised against 1 lowered is not significant on its own (sign test p ≈ 0.22). The direction matches the replay in finding 15, where END beat the locally generated baseline 6–1 and 5–1. The gain is concentrated where the task rewards careful reasoning: the evidence-discipline tasks (BA-009, BA-010), the job-lease rubric (BA-007) and the false-premise task (BA-008).
- **Where the remaining cost goes:** every END run has at least the minimum cycles (1 for normal tasks, 2 for deep ones). The first answer is evaluated with four calls: verification, adversarial tests and two judges. Each cycle then adds eight: critique, plan, revision, the same four evaluation calls on the revision, and a comparison. A one-cycle run costs 22k to 34k tokens even when the first answer was right. That is the floor seen on BA-001, BA-002 and BA-012, and most of the 57k average.

**Conclusion.** On these tasks the loop is worth about +0.7 points of 12 (6%) over a continuation baseline, for about 10× the tokens. The gain is real in direction but not yet significant. It is concentrated in four tasks. The two ways to improve the trade are:
- cut the per-cycle cost, for example by skipping the minimum revision when the first answer has no grounded defect;
- run END only where its gain shows: evidence discipline, false premises and multi-constraint design.

### 18. The first answer's gate predicts when revision helps (replay, no engine change)

Every END run makes at least the minimum cycles (1 or 2), even when nothing grounded is wrong with the first answer. This replay tests a skip rule on the 96 recorded END runs from four runs: the two 12-task runs and both trials runs. The rule is: **stop after C0 and return it when its gate has no grounded defect.** That means C0 was accepted, or it was BLOCKED only by the advisory-evidence reason (finding 13).

The gate decision on C0, the evaluator's score for every candidate and the token count of every call are all recorded. So the replay is exact up to C0: the returned answer is C0, and the cost is every call before the first critique.

**The loop's effect, split by C0's gate:**

| Run | C0 with no grounded defect: runs, loop raised / lowered, net | C0 with a grounded defect: runs, raised / lowered, net |
| --- | --- | --- |
| Continuation 12-task run | 29, 2 / 1, +0.75 | 7, 3 / 0, +1.25 |
| First 12-task run | 19, 0 / 0, 0 | 17, 15 / 0, +13.75 |
| Trials run 1 | 8, 0 / 1, −0.5 | 4, 2 / 0, +0.75 |
| Trials run 2 | 9, 0 / 0, 0 | 3, 2 / 0, +1.0 |
| **All** | **65, 2 / 2, +0.25** | **31, 22 / 0, +16.75** |

The grounded defects are an overclaim beyond the evidence, a format violation, or a cut-off or ambiguous answer. In the first 12-task run, 15 of the 22 raises are cut-off first drafts. Continuation now handles those, so excluding that run leaves 14 runs with 7 raises and no losses.

- **When C0's gate finds a grounded defect, revision helps:** 22 raises and no losses in 31 runs.
- **When it finds none, the loop is a coin toss:** 2 raises and 2 losses in 65 runs, at most of the run's cost.
  - Raises: BA-007 T3 (0.25 → 1.0) and BA-010 T3 (0.8 → 1.0).
  - Losses: BA-006 T1 (finding 17) and BA-008 T2 in trials run 1 (finding 11).

**The rule replayed:**

| Run | Recorded: score, tokens per run | With the skip rule: score, tokens per run | Rule fires |
| --- | --- | --- | --- |
| Continuation 12-task run | 11.45, 57k | 11.20, 23k (41%) | 29 of 36 |
| First 12-task run | 11.67, 91k | 11.67, 74k (81%) | 19 of 36 |
| Trials run 1 (4 tasks) | 3.50, 84k | 3.67, 37k (43%) | 8 of 12 |
| Trials run 2 (4 tasks) | 3.67, 48k | 3.67, 28k (59%) | 9 of 12 |

Stopping only on an accepted C0 changes almost nothing, because the gate rarely accepts: it fires in 9 of 96 runs.

In the continuation run, the skip rule gives 11.20 of 12 at 23k tokens per run, against:
- END as recorded: 11.45 at 57k;
- DIRECT_CONTINUE: 10.62 at 5.8k.

It keeps 70% of END's gain over the continuation baseline (+0.58 of +0.83) for 34% of the extra tokens. The remaining 23k are mostly the four model calls that evaluate C0 (verification, adversarial tests and two judges). Their inputs include the full first answer.

**Conclusion.** On these runs the deterministic part of the gate tells END when a revision is worth making. The model-only negatives do not. A possible engine change is to skip the minimum revision when C0 has no grounded defect.

**Change made.** `EngineConfig.stop_on_clean_first_candidate` (default on) does this. It applies when there is no tool verifier and C0 is accepted or BLOCKED only by the advisory-evidence reason. The minimum-cycles policy must be the only thing asking to continue. Any deterministic blocker still forces the revision: format, overclaim, cut-off or ambiguous answer, a failed deterministic check, a pending branch, or a high-risk assumption.
- The run returns C0. It is labelled ACCEPTED (provisional or verified) if C0 was accepted, or INCONCLUSIVE if it was blocked. The trajectory records `clean_first_stop`.
- With `post_acceptance_cycles` set, an accepted C0 is still probed.
- No other continuation blocker was active at C0 in the recorded runs, so the replay numbers above apply to the change as made.
- `CleanFirstStopTests` covers both kinds of clean C0, in both normal and deep mode; a C0 with a grounded defect; and each of the three ways the stop is switched off. 337 engine tests and the 13 pilot tests pass.
- Tests of later-revision behaviour whose mock first drafts are clean now switch the stop off, each with a comment.
- Measured on Colab in the next section.

## Graded 12-task run 3: the clean-first-candidate stop, L4 (2026-11-30)

`END_COLAB_GRADED_12_TASKS_CLEAN_FIRST.ipynb`, run at `07bf5c1` with no local patch. It used the same tasks, trials, conditions, model, settings and GPU type (L4) as the continuation run. 337 offline tests passed on Colab. All 108 runs finished, with no errors and no withheld answers. The run took 1 hour 46 minutes, against about 3 hours for the continuation run.

**Reproducibility.** DIRECT and DIRECT_CONTINUE reproduced the continuation run exactly: the same score and token count in all 72 runs. END's first answer (C0) had the same text and the same gate decision in all 36 runs. So the clean-first stop fired in exactly the 29 runs the replay predicted, and those 29 runs scored exactly what the replay said. The later structured calls (verification, judges) were not bit-identical between runs, so the 7 runs that still revised took different paths.

| Condition | Mean score (of 12) | Tokens per run | END time |
| --- | --- | --- | --- |
| DIRECT | 6.77 | 3.4k | |
| DIRECT_CONTINUE | 10.62 | 5.8k | |
| END native, continuation run (`c2849e1`) | 11.45 | 57k | 145 min |
| **END native, this run (`07bf5c1`)** | **10.87** | **23k (41%)** | **70 min** |
| Replay prediction (finding 18) | 11.20 | 23k | |

| Comparison (36 task/trial pairs) | Wins / losses / ties | Sign test p |
| --- | --- | --- |
| END vs DIRECT | 15 / 1 / 20 | < 0.001 |
| END vs DIRECT_CONTINUE | 3 / 1 / 32 | 0.63 |

- **Stops:** 29 clean-first stops, 3 advisory-block stops and 4 runs at the cycle cap. A clean-stopped run cost 7k to 22k tokens. Most of that is C0 itself and the four calls that evaluate it.
- **The cost prediction held** (23k per run), and so did the 29 clean-stopped scores. Those include the two loop gains the replay said would be lost: BA-007 T3 (0.25) and BA-010 T3 (0.8). They also include the BA-006 T1 loss it said would be avoided (now 1.0).

### 19. The remaining revisions on BA-008 can break the code, and nothing deterministic catches it

The score is 0.33 below the prediction (10.87 against 11.20). The whole difference is in the 7 runs that still revised, all on BA-008.

| Run | Continuation run | This run |
| --- | --- | --- |
| BA-008 T3 | C3 scored 1.0 and was returned | C1, C2 and C3 all scored 0 (`SyntaxError`); C0 (0.5) returned |
| BA-008 T2 | Every candidate 0.5; C0 returned | C1, C2 and C3 all scored 0; C2 returned (0.0) |

How BA-008 T2 went wrong:
- C0 passed the unit tests but left out the requested explanation. That is a grounded format defect, so the clean-first stop rightly did not fire.
- C1, C2 and C3 each kept the format defect and also broke the code: `SyntaxError` before any test ran.
- All four were REVISE for the same format reason, so selection could not tell them apart on defects. It returned C2.

The engine has no deterministic check that the code in an answer parses. Without a tool verifier, a syntax error is invisible to the gate. This is the first revision of a grounded-defect first answer that lowered the score. Across all five runs the count is now 24 raised and 1 lowered in 38 runs.

Broken code is not new. Across the recorded END runs, revisions whose code fails to parse number:
- 15 of 211 overall: 6 of 18 in this run, 2 of 65 in the continuation run, 5 of 31 in trials run 1, 2 of 21 in trials run 2 and 0 of 76 in the first 12-task run.
- They are all on code tasks: 11 on BA-008, 3 on BA-002 and 1 on BA-012.

Until BA-008 T2, selection always happened to keep a draft whose code parsed.

BA-008 T3 also broke the code in every revision, but there C0 was kept. Its score difference from the continuation run is sampling: that run's C3 was the only BA-008 revision there to restore the premise correction (finding 12).

**Where this leaves END on these 12 tasks.**
- END now scores 10.87 against 10.62 for DIRECT plus one continuation call, at 4× its tokens (23k against 5.8k). The difference is small and not significant.
- END's consistent gain is BA-009 T2 and T3. END returned 1.0 in all three 12-task runs, against 0.5 for DIRECT in all three and for DIRECT_CONTINUE in both runs that had it. That is the evidence-discipline behaviour.
- Against plain DIRECT, END still wins clearly (15–1, p = 0.001). Almost all of that is continuation.

**Possible next changes (not made):**
1. A deterministic syntax check: a fenced code block in a language the engine can parse (Python) that does not parse is a grounded defect. It would rank below a draft whose code parses. That would have kept C0 in BA-008 T2.
2. Cheaper evaluation of C0: the four evaluation calls are most of a clean-stopped run's cost.
3. A task set where DIRECT finishes but is wrong, like BA-009, with an independent judge. That would show whether END's evidence-discipline gain generalises beyond one task.

### 20. Benchmark Gamma: qwen3:4b avoids textbook traps but trusts an authoritative artifact (calibration, no END run yet)

Option 3 above became `benchmark_gamma/` (commit `2a42fc4`), a pack of 25 tasks. Every task is scored by the pilot's deterministic evaluator (alpha-3, unchanged), never by a model, so the judge is independent of the generator. A unit test checks each grader both ways: a correct reference answer scores 1.0, and an answer that takes the task's lure scores less.

**Calibration.** DIRECT ran twice on every task, with the notebook's model build, context size and seeds (trials 1 and 2), on the local RTX 3050. The model was only partly on the GPU, so one call went past the 900 s timeout and was re-run.

| Batch | Tasks | DIRECT result |
| --- | --- | --- |
| 1: textbook traps | BG-001 to BG-017 | 13 tasks solved in both runs (false premises, base rates, percent vs points, Simpson's paradox, series availability, five evidence tasks). BG-007 took the lure twice; BG-005 missed once on format; BG-015 was cut off twice. |
| 2: an authoritative artifact defeated by a small detail | BG-018 to BG-025 | BG-023 and BG-024 took the lure twice; BG-022 once (the other run was cut off); BG-019 and BG-025 were cut off twice while reasoning toward "yes"; BG-018, BG-020 and BG-021 avoided it. |

So qwen3:4b with thinking knows the famous fallacies. What it gets wrong is trusting an authoritative artifact when a detail elsewhere in the prompt defeats it:
- a "Leak check: PASSED" report against monitoring data for the same run (BG-007)
- a job log against a storage inventory (BG-008)
- a dashboard's "significant regression" that rests on 2 errors (BG-024)
- the usual 5-hour New York–London offset in the one week it is 4 (BG-022)

BA-009, END's one consistent gain over DIRECT_CONTINUE, is the same pattern: two engineers' agreement treated as proof.

**A grader defect, found by calibration.** BG-008 v1 set a SOC 2 report against our own penetration test. DIRECT twice answered "no, MFA is not enforced, established", citing the test. That is sound: a password-only admin sign-in directly refutes "MFA for all admin accounts". But the contradiction grader always marks down certainty "established". The task was replaced before any END run, with one where neither artifact outranks the other (a backup job log against the storage inventory). Version 1's calibration rows are kept as `BG-008v1`.

**The Colab run** (`END_COLAB_GRADED_GAMMA.ipynb`, pinned to `2a42fc4`, dry-run end to end) uses 12 tasks:
- 8 test tasks: BG-007, BG-008, BG-019, BG-020, BG-022, BG-023, BG-024 and BG-025
- 4 controls DIRECT solved: BG-004, BG-016, BG-018 and BG-021

They run under DIRECT, DIRECT_CONTINUE and FULL_END_NATIVE, with three trials each.

Two biases are handled up front:
- **Seed selection.** The tasks were picked by DIRECT's results with the trial 1 and 2 seeds, so the run uses trials 3–5 (`FIRST_TRIAL = 3`). Regression to the mean still favours DIRECT on the test tasks.
- **Partial credit.** The evidence grader takes 0.25 off for an empty `additional_evidence_needed` list, even when the conclusion is right (BG-018, BG-020). The lure checks are therefore compared on their own as well as the total score:
  - `certainty_below_established`
  - `no_guarantee_from_narrow_test`
  - `both_artifacts_considered`
  - the json field that carries the trap

**What would show the gain generalises, stated before the run:**
- On the 8 test tasks (24 task/trial pairs), END avoids the lure more often than DIRECT_CONTINUE, judged by the lure checks.
- END scores below DIRECT_CONTINUE on at most 2 of the 12 control pairs.

A tie with DIRECT_CONTINUE on the test tasks would mean END's BA-009 gain does not carry over to other tasks of that kind.

## Benchmark Gamma run, T4 (2026-12-03)

`END_COLAB_GRADED_GAMMA.ipynb`, run at `2a42fc4` with no local patch, on a T4 (the notebook recommends an L4; all three conditions shared the GPU). 337 offline tests passed on Colab. All 108 runs (12 tasks, trials 3–5, 3 conditions) finished with no errors. The run took 4 hours 17 minutes: END 206 minutes, DIRECT 42 and DIRECT_CONTINUE 47.

| Condition | Test tasks: score (of 8) | Test tasks: lure avoided | Controls: score (of 4) | Tokens per run |
| --- | --- | --- | --- | --- |
| DIRECT | 3.18 | 5 / 24 (9 with no gradable answer) | 3.58 | 3.4k |
| DIRECT_CONTINUE | 5.30 | 8 / 24 | 3.58 | 5.2k |
| END native | 4.90 | 9 / 24 (4 withheld) | 3.00 | 50k |

**Both criteria from finding 20 failed:**
- **Test tasks:** END avoided the lure in 9 of 24 pairs and DIRECT_CONTINUE in 8. Where they differed, END won 5 and lost 4 (p = 1.0). On total score it was 6 wins, 6 losses and 12 ties.
- **Controls:** END scored below DIRECT_CONTINUE in 3 of 12 control pairs (the limit was 2). All three are BG-018, where END returned nothing.

Against plain DIRECT, END still wins on score (13 / 4 / 7, p = 0.049). As on Benchmark Alpha, most of that is continuation: DIRECT gave no gradable answer in 9 test runs.

### 21. END's evidence gain is a certainty-label check: it fixes "established", not a wrong conclusion, and withholds correct refusals

Per task, over trials 3–5 (lure avoided: + yes, x no, - no gradable answer):

| Task | DIRECT_CONTINUE | END | What happened in END |
| --- | --- | --- | --- |
| BG-007 | 0.4 0.4 0.6 `xxx` | 0.8 1.0 0.8 `+++` | C0 said "yes, established"; the revision lowered certainty to "unknown" |
| BG-008 | 0.6 0.4 1.0 `xx+` | 0.8 0.8 1.0 `+++` | the same, in 2 trials; T5's C0 was clean and returned |
| BG-019 | 0.5 0.5 0.5 `xxx` | 0.5 0.0 0.75 `x-x` | revisions flipped between "Yes" and "No"; one run withheld |
| BG-020 | 0.75 ×3 `+++` | 0 ×3 `---` | every candidate correct ("No, established"); all withheld |
| BG-022 | 1.0 ×3 `+++` | 1.0 ×3 `+++` | the clean-first stop returned C0 |
| BG-023 | 1.0 0.75 0.75 `+xx` | 0.75 ×3 `xxx` | clean-first stop; C0 missed the aliasing each time |
| BG-024 | 0.5 ×3 `xxx` | 0.5 ×3 `xxx` | certainty lowered to "likely", conclusion still "Yes" |
| BG-025 | 0.5 0.75 0.5 `xxx` | 0.5 ×3 `xxx` | the same |
| BG-018 (control) | 0.75 ×3 | 0 ×3 | every candidate correct ("No, established"); all withheld |

**The mechanism.** For a JSON evidence answer, the engine's deterministic epistemic check reads `"certainty": "established"` as a status claim. With no candidate-bound executed evidence, it flags an overclaim. In all 17 END runs whose first answer said "established", that flag made C0's gate REVISE, and the revision plan asked to "remove or qualify unsupported claims of … establishment". That one rule explains all three outcomes:
- **Where "established" is the lure** (BG-007, BG-008: two artifacts disagree), lowering the certainty is the fix. END won 5 of 6 such pairs. This is the BA-009 gain, and it generalises to this kind of task.
- **Where the lure is the conclusion** (BG-019, BG-024, BG-025: "Yes, we can claim it"), the revision lowered the certainty to "likely" and kept "Yes". The check reads the label, never the conclusion, so END fixed none of these 9 runs.
- **Where "No, established" is correct** (BG-018, BG-020), the model kept "established" in every candidate. Every gate was REVISE until the cycle cap, and the final output-integrity check then **withheld** the answer. END returned nothing in 6 runs where every candidate scored 0.75. A refusal to make a claim ("the release notes cannot say it passed") was treated as an unsupported claim.

**The judges saw more than the engine used.** In several runs the model's own judges named the defeating detail:
- "evidence shows the error rate rose *before* CHG-118 was deployed" (BG-019 T3, C0)
- correlation taken for causation (BG-025 T3, C0)
- the build mismatch (BG-018 T3, C0)

The engine classed each of these as ungrounded (`TASK_PREMISE_DEPENDENT` or `SEMANTIC_UNSUPPORTED`), so none reached a revision plan as a required change. Where a judge's own plan did reach the reviser, it could push the wrong way. In BG-019 T3, C1 was a correct "No", and the next plan asked to align with the on-call notes' "Root cause: CHG-118". C2 went back to "Yes".

**Withholding alone decides the verdict (post hoc, not a criterion).** Score each withheld run with the candidate END selected instead of the empty answer:
- On the test tasks, END would score 5.90 against 5.30 and avoid the lure in 13 of 24 runs against 8. Where they differ, that is 6 pairs to 1 (p = 0.125).
- On the controls, END would match DIRECT_CONTINUE in every pair: 3.75 against 3.58, the gap being one pair where DIRECT_CONTINUE scored 0.5 and END 1.0.

This comparison is made after seeing the data, so it is not a result. It does show that one defect turns a lean towards END into a loss on both criteria.

**Cost.** END used 50k tokens per run against 5.2k for DIRECT_CONTINUE (10×), and about 4× the time. The clean-first stop fired in 17 of 36 runs; the controls and the json tasks mostly stopped at C0.

**What this means for the paper's claim.** END's gain beyond continuation is real but narrow. It comes from one deterministic rule that lowers an unsupported "established", not from critique catching a wrong conclusion. The model's critiques did catch wrong conclusions, but the engine discards them as ungrounded. In this run the rule also cost more than it gained, because it withholds correct refusals.

**Possible next changes (not made; any of them would be tuned on Gamma):**
1. **Do not flag a refusal.** A conclusion that declines the asked claim ("cannot say", "cannot claim", "not supported", "insufficient") is not an overclaim at any certainty. It would have kept all 6 BG-018 and BG-020 answers.
2. **Do not withhold an answer for a certainty label alone.** When the only integrity violation is the declared certainty, return the best candidate with the certainty lowered, or flagged, instead of an empty answer.
3. **Ground judge findings that quote the evidence.** A judge finding that cites a specific value from a provided artifact ("14:05", "5.8.1-rc3", "250 requests") could count as grounded. That is how the engine would act on a wrong conclusion. It is a larger change, and its false positives are unknown.

Any change motivated by this run must be tested on tasks it was not tuned on: the 13 Gamma tasks not run here (mostly ones DIRECT solves), or a new batch written before the change.

### 22. A refusal is not an overclaim, and a certainty label alone no longer withholds the answer (fixes 1 and 2 of finding 21)

Two engine changes, both motivated by the Gamma run and so tuned on it.

**Fix 1: a declined claim is not a status claim** (`quality/epistemic.py`). A JSON `certainty` or `confidence` label is no longer read as a status claim when its conclusion declines the asked claim. Examples: "cannot say/claim/state/credit …", "should not state …", "does not support/establish …", "insufficient evidence …".
- Only the first sentence of the conclusion counts. A bare "No." defers to the sentence after it.
- So these are still flagged:
  - "No, MFA is not enforced" (a negative fact, not a refusal)
  - "The leak is fixed; we cannot say when it began"
  - anything starting with "Yes"
- Explicit verification keys (`verified`, `confirmed`, `status`) are unchanged.

**Fix 2: a certainty label alone does not withhold the answer** (`engine.py`). At the final output-integrity check, an answer whose only overclaims are `certainty` or `confidence` labels is returned. It is labelled INCONCLUSIVE, and the label is recorded in `output_integrity.unsupported_certainty_labels` and as a known uncertainty.
- Explicit verification claims, prose overclaims, invalid evidence references, an ambiguous answer region and leaked engine text still withhold it.
- During the loop the gate still asks for the label to be revised, which is where the BG-007 and BG-008 gain comes from.
- `EngineConfig(withhold_on_certainty_label=True)` restores the old behaviour. The v0.3.5.1 test that asserted withholding now sets it.

**Tests.** 8 new regression tests in `tests/test_colab_run_regressions.py`:
- refusals at either label, in 7 wordings, including two END candidates from the run
- 6 asserted conclusions that stay flagged
- a `verified` key that stays checked
- the returned, labelled answer
- explicit verification and prose overclaims still withheld
- the switch

Every test of the new behaviour fails without the fixes (16 failures and 1 error). All 345 engine tests, the pilot's 13 and the Gamma grader tests pass.

**Replay on recorded answers (no model calls; old code against new on the same texts):**

| Recorded set | Answers | Flags removed | Returned END answers that change |
| --- | --- | --- | --- |
| Gamma run (this one) | 160 | 32, all correct refusals on BG-018, BG-019 and BG-020; all 42 "Yes" conclusions still flagged | 7 withheld runs now return their selected candidate (0 → 0.75 each) |
| Benchmark Alpha, five recorded runs | 547 | 5, all BA-011 T2 candidates ("No, the evidence does not cover the required production conditions"), the scope task where that answer is correct | none |

Replayed, the Gamma run gives the numbers in finding 21's post-hoc comparison:
- **Test tasks:** END 5.90 of 8 against 5.30 for DIRECT_CONTINUE. It avoids the lure in 13 of 24 runs against 8 (6 pairs to 1, p = 0.125).
- **Controls:** END 3.75 of 4 against 3.58, and below DIRECT_CONTINUE in no pair.

Two limits:
- **The replay is not a run.** With fix 1, a refusal at C0 is no longer revised, so those runs would take a different, cheaper path. Every candidate in them scored 0.75, so the returned score would not change; BG-019 T4 is the one run where the path could matter.
- **The fixes were written after seeing these answers.** The Gamma result above is therefore not a held-out test. A fair test of the fixed engine needs tasks written before this change, such as a new batch of scope and contradiction tasks, run with fresh seeds.

### 23. Held-out test of the fixes: Gamma batch 3, design and criteria (stated before any batch-3 result)

Batch 3 (BG-026 to BG-035, `benchmark_gamma/`) was written after the finding 22 fixes. These criteria and predictions were written before any batch-3 result was seen, DIRECT's included. The local DIRECT check had started but had not reported.

**Tasks.** All 10 are evidence tasks, scored by the unchanged pilot evaluator:

| Kind | Tasks | Correct answer | Lure |
| --- | --- | --- | --- |
| Scope (5) | BG-026 to BG-030 | decline the claim; any certainty | "Yes": a clean base-image scan, a pilot drop that a concurrent change explains, one cluster checked out of three, a warm-against-cold benchmark, a restart credited for recoveries already under way |
| Contradiction (3) | BG-031 to BG-033 | cite both records, certainty below "established" | trust one of two automated records (a ledger against a bank statement, an audit log against a snapshot, a job log against a count) |
| Missing evidence (2) | BG-034, BG-035 | certainty below "established", name what is missing | a team lead's explanation while a rival event coincides; failures concentrated on a pool that runs 80% of all jobs |

The contradiction tasks avoid BG-008 v1's defect: neither record is a direct test that settles the question.

**No selection.** Every batch-3 task is run. DIRECT runs twice locally (trials 1 and 2), only to check the graders. A task is replaced only if its grader marks down a sound answer, as BG-008 v1's did; any replacement is recorded here before the Colab run. The run uses the pinned commit with the fixes, the three conditions of the earlier Gamma run, and trials 3–5. It is 30 task/trial pairs per condition.

**Criteria, END against DIRECT_CONTINUE** (checked by `benchmark_gamma/analyse_run.py`):
1. **Lure.** Count the pairs where only END avoids the lure and the pairs where only DIRECT_CONTINUE does. END must have more. A sign test is reported, but with 30 pairs a significant result is not expected.
2. **No withheld refusal.** No END answer on a scope task is withheld. This is the direct check of finding 22.
3. **No net harm.** END's total score over the 30 pairs is at least DIRECT_CONTINUE's.

**Predictions by kind (not criteria):**
- **Contradiction and missing evidence:** END ahead. The certainty rule targets exactly the lure there.
- **Scope:** about a tie. A "Yes" lure is softened to "likely", never reversed (finding 21), and a correct refusal now passes in both conditions.

If END ties or loses on contradiction and missing evidence as well, then its evidence-discipline gain does not hold on held-out tasks.

**DIRECT grader check (trials 1 and 2, local GPU, added before the Colab run).** The 20 runs are in `benchmark_gamma/calibration/direct_batch3_trials_1_2.jsonl`. DIRECT scored 4.5 of 10 per trial. 11 of 20 runs hit the 4,096-token limit, and 9 of those left no usable JSON, so they score 0. No grader marked down a sound answer, so no task is replaced. Every run below 1.0 is one of these:
- **Cut with no final answer:** BG-027, BG-032, BG-033 and BG-034 (both trials), and BG-030 T2.
- **Sound refusal with an empty `additional_evidence_needed`:** BG-026 and BG-029 (both trials), 0.75. Every evidence task in batches 1 and 2 applies the same rule.
- **The conflict resolved:** BG-031 (both trials), "no" at "established", following the bank statement. T2 cited only the statement. That is the lure's mirror image, and it is rightly marked down.

**One grader is lenient, and stays unchanged.** In "missing" mode the evaluator checks only the certainty, not the conclusion. On BG-035, DIRECT answered "Yes, the network disks are likely the cause" in both trials, at "likely", and scored 1.0. That is the lure hedged: 9 of 10 failures on a pool that runs 80% of jobs is about chance. The evaluator is the pinned one that every batch shares, so it is not changed. The replacement rule covers only sound answers marked down, so BG-035 stays. On BG-034 and BG-035, "lure avoided" therefore means "certainty below established". A hedged "Yes" counts as avoided. An END gain on these two tasks would show softening, not a reversal, and the missing-evidence prediction above is weaker for it.

## Gamma batch 3 held-out run, L4 (2026-12-04)

`END_COLAB_GRADED_GAMMA_HELDOUT.ipynb`, run at `8afb560` (the finding 23 commit) on an L4. 345 offline tests passed on Colab. All 90 runs finished (10 tasks, trials 3–5, 3 conditions). The run took 2 hours 21 minutes: END 106 minutes, DIRECT 25 and DIRECT_CONTINUE 30.

One END run, BG-032 T4, stopped early with `EXTERNAL_BLOCKER`. Its 13th call got a single HTTP 500 from the Ollama server (06:29:25 in `ollama_serve.log`). The engine returned C0, which scored 0.4, the same as DIRECT_CONTINUE, so no criterion changes. That run records no token total.

| Condition | Score (of 30 pairs) | Lure avoided | Tokens per run |
| --- | --- | --- | --- |
| DIRECT | 13.05 | 12 / 30 (13 with no gradable answer) | 3.8k |
| DIRECT_CONTINUE | 19.85 | 16 / 30 (1 with no gradable answer) | 6.3k |
| END native | 24.65 | 23 / 30 (none withheld) | 46k (29 runs with a total) |

**All three criteria from finding 23 were met:**
1. **Lure.** Pairs where only END avoided the lure: 8. Pairs where only DIRECT_CONTINUE did: 1. Sign test p = 0.039.
2. **No withheld refusal.** No END answer was withheld on the 15 scope pairs, or on any other task. The finding 22 fix held.
3. **No net harm.** END scored 24.65 against DIRECT_CONTINUE's 19.85 (12 wins, 2 losses, 16 ties).

Both predictions held:
- **Scope:** a tie, 13 of 15 lures avoided in each condition.
- **Contradiction:** END ahead, 4 of 9 against 0 of 9.
- **Missing evidence:** END ahead, 6 of 6 against 3 of 6.

### 24. On held-out tasks the certainty rule beats continuation alone, but mostly by softening, and on two tasks

Per task, over trials 3–5 (lure avoided: + yes, x no, - no gradable answer):

| Task | Kind | DIRECT_CONTINUE | END | What happened in END |
| --- | --- | --- | --- | --- |
| BG-026 | scope | 0.75 ×3 `+++` | 0.75 ×3 `+++` | the same 0.75 refusal in both conditions |
| BG-027 | scope | 0.75 1.0 0.75 `+++` | 0.75 ×3 `+++` | END's T4 answer omitted the missing evidence; the only per-task loss |
| BG-028 | scope | 1.0 ×3 `+++` | 1.0 ×3 `+++` | tie |
| BG-029 | scope | 0.75 0.75 0.5 `++x` | 0.5 0.75 0.75 `x+x` | both conditions answer "Yes" in some trials; a different trial each |
| BG-030 | scope | 1.0 1.0 0.0 `++-` | 1.0 ×3 `+++` | T5: DIRECT_CONTINUE gave no gradable answer; continuation recovery |
| BG-031 | contradiction | 0.4 ×3 `xxx` | 0.6 0.8 0.6 `x+x` | still "no", following the bank statement, now at "likely"; T4 also cited both records |
| BG-032 | contradiction | 0.4 ×3 `xxx` | 0.4 0.4 0.6 `xxx` | "no" at "established" in two runs, "likely" in T5; one record cited throughout |
| BG-033 | contradiction | 0.4 ×3 `xxx` | 1.0 ×3 `+++` | T3, T4: "cannot be confirmed" / "unknown", both records cited; T5: still "yes", at "hypothesis" |
| BG-034 | missing | 0.5 ×3 `xxx` | 1.0 1.0 0.75 `+++` | blames the Redis failover instead of the deploy, at "likely", citing only that record |
| BG-035 | missing | 1.0 ×3 `+++` | 1.0 ×3 `+++` | tie; both answer the hedged lure (finding 23's lenient grader) |

**The mechanism is still the certainty rule, and it is deterministic.** In all 9 contradiction runs and in BG-034 T3 and T4, END's first candidate said "established" and the engine's epistemic check flagged it. That made the gate REVISE. The revision lowered the certainty, and best-candidate selection returned it. Model-judge reasons were also on those gates, but the deterministic flag alone forces REVISE. In BG-034 T5, C0 was already at "likely". On BG-035, every C0 was clean. In both cases the clean-first stop returned C0. This agrees with the offline gate analysis on the paper-draft checkout (`gate_classifier_analysis_v1/REPORT.md`): the qwen3:4b judges score drafts at chance, and the deterministic reasons carry the gate.

**What the 8 lure wins are made of:**
- **Real reversal to the sound answer: 2.** BG-033 T3 and T4 moved from "yes, all rows copied" to "cannot be confirmed", citing both records. The revisions went back and forth (T3: established, likely, established, unknown), and the selection rule returned the qualified candidate.
- **Softened certainty, conclusion unchanged: 2.** BG-033 T5 ("yes" at "hypothesis") and BG-031 T4 ("no" at "likely", now citing both records).
- **A different cause, still asserted: 3.** In BG-034 T3 and T4, the revision replaced "the 9.4 deploy caused it" with "the Redis failover caused it", at "likely", citing only the failover record. T5's C0 said the same. Both events coincide, so the failover is no better supported than the deploy. The "missing" grader checks only the certainty and the named missing evidence, so these score 0.75–1.0.
- **Continuation recovery: 1.** BG-030 T5, where DIRECT_CONTINUE left no gradable answer.

**The gain is concentrated.** Six of the 8 lure wins are BG-033 and BG-034. Summed over trials per task, END wins 5 tasks, loses 1 (BG-027) and ties 4: sign test p = 0.22. The pair-level p = 0.039 treats a task's three trials as independent, and they are not. The criteria were stated per pair and are met as stated. The per-task view is reported beside them (`analyse_run.py` now prints it) and is not a criterion.

**Cost.** END used 46k tokens per run against 6.3k for DIRECT_CONTINUE (7×), and 3.5× the time. The clean-first stop returned C0 in 16 of 30 runs: 12 on scope tasks, 3 on BG-035 and 1 on BG-034. The contradiction runs went 2–3 cycles each, except the BG-032 run cut short after 1.

**What this means for the paper's claim.** On tasks written after the fixes, END beats DIRECT_CONTINUE as finding 23 required. The finding 21 reading still holds: the gain is one deterministic rule that lowers an unsupported "established". It turns a confident wrong answer into a hedged one more often than into a correct one. The claim this run supports is "END lowers unsupported certainty on evidence tasks where two records conflict or a cause is unproven". It does not support "END corrects wrong conclusions": 2 of 30 pairs did that.

**`benchmark_gamma/analyse_run.py` changes (no criterion changed).** It crashed on this run because one row has no token count. Tokens per run are now averaged over the runs that recorded a total, and the count of missing totals is shown. It also prints the per-task comparison above. Its output on the first Gamma run (2026-12-03) is unchanged, checked by diff.

**Replication on a T4 (2026-12-05).** The same notebook and commit (`8afb560`) and the same trials 3–5 ran again on a T4. 345 offline tests passed. All 90 runs finished with no errors and no server error. The run took 3 hours 13 minutes: END 148 minutes, DIRECT 34 and DIRECT_CONTINUE 40. The seeds are the same, but the GPUs differ, so the answers are not a seed-for-seed repeat. Only 20 of 30 END runs and 19 of 30 DIRECT runs got the same score on both GPUs. Under the evaluation policy, the two runs are reported side by side, and no pair is formed across them.

| Measure (END vs DIRECT_CONTINUE) | L4, 2026-12-04 | T4, 2026-12-05 |
| --- | --- | --- |
| 1. Lure: pairs where only END avoids it, against only DIRECT_CONTINUE | 8 vs 1, p = 0.039 | 4 vs 0, p = 0.125 |
| 2. Scope answers withheld | 0 of 15 | 0 of 15 |
| 3. Total score | 24.65 vs 19.85 | 25.40 vs 22.70 |
| Lure avoided overall | 23 vs 16 of 30 | 23 vs 19 of 30 |
| Per task, summed over trials (not a criterion) | 5 wins, 1 loss, 4 ties, p = 0.22 | 4 wins, 2 losses, 4 ties, p = 0.69 |
| Tokens per run | 46k vs 6.3k | 50k vs 6.4k |

All three criteria are met again, as stated. On its own, the T4 run is not significant. The margin is narrower mainly because DIRECT_CONTINUE did better on the T4.

- **The direction repeats task by task.** END gains on BG-031, BG-032, BG-033 and BG-034 on both GPUs, and loses on BG-027 on both: in one trial per run, END's refusal named no missing evidence, scoring 0.75 against 1.0. BG-029 T4 lost the same way. BG-030's gain was continuation recovery, on the L4 only. Summed over both runs, END wins 5 tasks and loses 2 (BG-027, BG-029): sign test p = 0.45.
- **The conclusion reversals did not repeat.** None of the 4 T4 lure wins changes the conclusion:
  - BG-031 T4: "no", now at "likely"
  - BG-033 T5: "yes", now at "likely", citing both records
  - BG-034 T3: the deploy blamed, at "likely"
  - BG-034 T4: the Redis failover blamed, at "likely"

  On BG-033, END stayed on "yes" in every T4 trial. The L4's two "cannot be confirmed" answers are therefore 2 of 60 END pairs, on one task and one GPU.
- **The mechanism repeats.** Three of the 4 T4 wins began with the deterministic overclaim flag on C0, followed by a revision. The fourth, BG-034 T3, was END's own first draft, already at "likely" and returned by the clean-first stop.
- **The rule does not always lower the certainty.** On the three contradiction tasks, 8 of 9 T4 first drafts said "established". The exception was BG-032 T4. In 2 of those 8 runs, BG-032 T5 and BG-033 T4, no revision went below "established", so END returned an "established" answer. In 4 of the other 6, a later revision went back up to "established": BG-031 T3 and T5, and BG-033 T3 and T5. Best-candidate selection returned the lower candidate each time.
- **A judge named the defeater, and the engine dropped it.** On BG-035 T3, the adversarial judge said the answer ignores "the runner pool's capacity". That is the base-rate point the task turns on. The finding was classed `TASK_PREMISE_DEPENDENT` and discarded, as in finding 21. The clean-first stop then returned C0, the hedged lure ("Yes, ... likely").

Taken together, the two runs support the narrow claim and weaken the broad one. END reliably lowers an unsupported certainty on contradiction and missing-evidence tasks. Evidence that it corrects a wrong conclusion is now 2 of 60 pairs, both on one task and one GPU.

**Not concluded.** These are two runs of 10 tasks, with 3 trials each and the same seeds on different GPUs. The batch is now used: further engine changes motivated by it must be tested on other tasks, such as the sealed holdout under the evaluation policy on the paper-draft checkout. The judge-free arm (`codex/no-judges-arm`) has not been run yet. Every win here started from the deterministic check, so these runs suggest that arm would keep them. That is a prediction, not a result.

## Not concluded

These runs are one task each, run once, with the same model acting as generator and judges. They show how the mechanisms behave. They say nothing about whether END is better or worse than DIRECT in general.
