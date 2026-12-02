# Profile text for ORCID / Google Scholar

Copy-paste drafts. Items in [BRACKETS] are yours to fill in; I don't know them.

## ORCID

**Name:** Imran Ahmed

**Biography (ORCID "Biography" field, ~600 characters):**

> I am an independent researcher [affiliation / location] working on how language-model systems revise their own answers. My main project is the END Engine, an open-source, model-agnostic deliberation core that wraps a model in a loop of candidate generation, critique, verification and revision, with an experience ledger and independent integrity checks on its output. My work emphasizes negative and null results: measuring whether extra revision cycles actually improve answers, and what evidence a verifier can honestly claim.

**Keywords (ORCID "Keywords" field):**
language models; self-revision; deliberation; verification; epistemic integrity; evaluation; reproducibility

**Websites & social links:**
- END Engine repository: https://github.com/kaamikazi/The-End-Engine-
- [Zenodo DOI link, once minted]

**Works (add after Zenodo release):** add the Zenodo DOI as a *software* work, then the paper/preprint once posted.

## Google Scholar

**Name:** Imran Ahmed
**Affiliation:** [Independent researcher, or your institution]
**Areas of interest (comma-separated, max ~5):** Language models, Self-revision, Verification, Evaluation, Reproducibility
**Email for verification:** [institutional email if you have one; optional]
**Homepage:** https://github.com/kaamikazi/The-End-Engine-

Scholar only lists work it has indexed, so the profile will be empty until the preprint is public. You can add articles manually once it is.

## Abstract (reusable: Zenodo description, arXiv/SSRN, repository blurb)

> We describe the END Engine, a model-agnostic recursive deliberation core and experience ledger. The Engine drives a language model through candidate generation, critique, verification and revision under explicit budgets, termination and rollback rules, and separates model opinions from grounded evidence: unsupported findings remain advisory, and a revision cannot create verified support merely by adding a citation string. In a small diagnostic pilot (four tasks, one trial per condition, one 4B-parameter local model that also acted as judge), none of eight full-Engine runs improved its externally scored answer over the single-pass baseline; seven were unchanged and one regressed, while costing roughly 13-34 model calls per task. A read-only audit attributes this to additional model opinions producing more issues and plans rather than new evidence. We report the corrective v0.3.5.2 release, which targets assessment integrity and revision provenance, validated offline only, and we argue that revision loops should be justified by evidence acquisition rather than by additional cycles. The small sample, same-model judging and an unrecorded server version change limit any general conclusion.

## Short one-liner (GitHub "About", Scholar interests blurb)

> END Engine: an open-source deliberation core for language models, with an honest look at when self-revision does and doesn't help.
