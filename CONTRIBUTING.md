# Contributing to END Engine

Thanks for your interest. END Engine is a research codebase: every change is judged by
whether it keeps the Engine's claims honest, not only by whether it adds behavior.

## Set up

Python 3.11 or newer. The core has no runtime dependencies.

```sh
git clone https://github.com/kaamikazi/The-End-Engine-.git
cd The-End-Engine-
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
python -B -m unittest discover -s tests -t .
```

The suite is offline and deterministic. It finishes in well under a minute and must pass
on Python 3.11, 3.12 and 3.13; GitHub Actions runs it on every pull request.

## What lives where

| Path | Contents |
| --- | --- |
| `end_engine/` | The package. `engine.py` is the main loop; `core/`, `cognition/`, `quality/`, `decisions/`, `models/`, `operators/`, `verification/` and `experience/` hold its parts. |
| `tests/` | Unit and regression tests. Fixtures in `tests/fixtures/` are recorded trajectories. |
| `docs/` | Design notes and experiment plans. |
| `IMPLEMENTATION_REPORT_*.md`, `validation_*/`, `benchmark_*/`, `*_pilot/`, `experimental_task_pack_*/`, `checkpoint_*/`, `colab_*/` | Frozen research records. |

Research records are kept byte-for-byte (`.gitattributes` disables line-ending
conversion) because hashes of them are cited elsewhere. Do not edit, reformat or
re-run anything in those folders as part of an unrelated change. New results go in a
new folder with its own README.

## Making a change

- Keep the core dependency-free. An optional integration goes behind an extra in
  `pyproject.toml`, imported lazily (see `end_engine/decisions/jev.py`).
- Add a test for every bug fix and behavior change. Name regression tests after the
  failure they pin down; see `tests/test_v0352_regressions.py` for the style.
- Tests must stay offline. Use `MockProvider(scripted=...)`, a fake transport, or a
  loopback server (see `tests/test_openai_compat.py`). Never call a hosted model in a test.
- Do not let model output gain authority it has not earned. A model's verdict,
  confidence, citation or quotation is not evidence; only checks the Engine executed
  are. If a change touches grounding, gating or output integrity, explain in the pull
  request why it cannot turn an unverified claim into a verified one.
- Keep each file's existing line endings.
- Do not claim improved reasoning from offline fixtures. Mock scores are fixtures.

## Writing a model adapter

Subclass `end_engine.models.ModelProvider` and implement `generate`,
`generate_structured` and `metadata`. The rules the Engine relies on:

1. Send `request.context` to the model; it carries the task, the candidate and the weaknesses.
2. Return the raw structured output (a JSON string or object). Do not retry or repair it
   yourself; the Engine records and repairs protocol failures.
3. Raise on transport failures. Set a finite network timeout.
4. Report `finish_reason="length"` when the output cap cut the response.
5. Keep credentials out of `metadata()` and out of exception messages; both are written
   to the trajectory ledger.

`end_engine/models/openai_compat.py` follows all five and is a good starting point.

## Pull requests

Describe what changes for a user of the Engine, list the tests you added, and say
whether any research record or documented claim is affected. Small, focused pull
requests are reviewed fastest.
