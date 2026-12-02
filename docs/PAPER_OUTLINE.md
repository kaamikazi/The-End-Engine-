# Paper outline: END Engine

Working title: **When does self-revision help? A negative-result study of a model-agnostic deliberation engine**

Target: arXiv preprint (cs.CL or cs.AI) or short workshop paper. About 6-8 pages. Evidence comes from the reports already in this repo; every claim below is limited to what they support.

## 1. Introduction
- Motivation: iterative self-critique/revision is widely assumed to improve LLM answers; evidence is mixed.
- Contribution (be modest):
  1. An open, dependency-free engine that separates model opinion from grounded evidence.
  2. A diagnostic pilot and read-only audit showing no measured gain from revision in that setting.
  3. A mechanism hypothesis: revision adds opinions, not evidence.
  4. A corrective release (v0.3.5.2) with offline validation, clearly not shown to improve reasoning.

## 2. System: the END Engine
- Loop: task analysis, candidate generation (structured vs native), critique, verification, revision, quality gate, rollback, termination (`end_engine/engine.py`, `config.py`).
- Experience ledger and trajectories (`trajectories/`).
- Assessment policy: producer/source/grounding/scope labelling; advisory vs grounded findings; candidate-bound checker support and answer-span hashing (v0.3.5.2).
- Optional decision-model routing (Jev), disabled by default (`docs/JEV_EXPERIMENT.md`). Say it's out of scope for the results.

## 3. Pilot and audit design
- Source: `v035_core_regression_pilot/REPORT.md`, `REVISION_VALUE_AUDIT_v0352.md`.
- 4 tasks (BA-001, 002, 008, 009), 1 trial, 8 FULL_END runs (native and structured), capped at 3 cycles.
- Model: qwen3:4b via Ollama; same model generates and judges; external evaluator scores only its encoded checks.
- Threats stated up front: Ollama 0.35.1 -> 0.40.0 drift at an unknown time; same-model judging; frozen rubric gaps; raw-region ambiguity.

## 4. Results
- 0/8 improved, 7 neutral, 1 regression (BA-008 native, 1.0 -> 0.5).
- Cost: 13-34 calls and about 43k-114k tokens per task vs. a single-pass C0.
- No executed external evidence acquired in any run.
- Qualitative cases: verifier falsely disputing a correct array (BA-001 structured); a useful status downgrade that introduced a false citation (BA-009 native).
- Table: copy the per-run table from the audit.

## 5. Analysis: why revision didn't help
- Chain: more model opinions -> more issues/plans/judgments -> similar or worse answers.
- Failure categories from the audit: issue-identification failure, termination/cost failure. Operator-selection failure is *unisolated*; don't assert it.
- Design implication: gate revisions on evidence acquisition and protect C0 with rollback.

## 6. Corrective release (v0.3.5.2)
- What changed (README summary), and what was validated: offline tests only (`tests/test_v0352_regressions`).
- Explicit non-claims: no live inference or benchmark was run on this release.

## 7. Limitations
- n=4, one trial, one small model, same-model judging, environment drift, bounded English/JSON checks (not arbitrary entailment), caller-supplied checkers are a trust boundary.

## 8. Related work (to research and fill in)
- Self-Refine, Reflexion, CRITIC, "LLMs cannot self-correct reasoning yet" (Huang et al.), LLM-as-judge bias literature. Verify citations before including; I haven't checked them.

## 9. Conclusion and future work
- Reconsider revision architecture before more inference; replicate with multiple trials, a non-judge evaluator, and a frozen server version.

## Before you submit
- Decide whether to rerun with controls; reviewers will push on n=4.
- arXiv first-time authors may need an endorsement.
- Release v0.3.5.2 on GitHub and archive via Zenodo so the paper can cite the DOI.
