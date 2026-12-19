"""Loop 0 baseline: END's current decisions, as a variant module. Copy it to autoresearch/variants/<name>.py to start
a variant; bench.py fills any function a variant leaves out from here.

prefer(state) -> bool
    Should the new draft replace the current best? Mirrors end_engine/quality/session.py's best-candidate rule.
    state keys: "best", "cand" (draft dicts from drafts.jsonl), "comparison" (the recorded pairwise comparison that
    session.py would use, or None), "record" (the whole trajectory record).
flag(draft, record) -> bool
    Should this draft be held back as wrong? Baseline: any deterministic defect (format violation, ambiguous answer
    region, overclaim, reference violation, internal leakage). Model-judge signals are at chance (finding 21's
    gate-classifier analysis), so the baseline ignores them."""

RANK = {"REJECT": 0, "BLOCKED": 1, "REVISE": 2, "ACCEPT_PROVISIONALLY": 3, "ACCEPT_VERIFIED": 4}


def defect_level(draft):
    d = draft["defects"]
    if d["overclaim"] or d["reference_violation"] or d["leakage"] or d["ambiguous_region"]:
        return 2
    return 1 if d["format_violation"] else 0


def decide(state):
    """Return (rule name, switch) exactly as session.py decides; prefer() returns only the switch."""
    best, cand, bc = state["best"], state["cand"], state["comparison"]
    gate, prior_gate = cand["gate"], best["gate"]
    dp, dc = defect_level(best), defect_level(cand)
    safer, unsafe = dp > dc, dp < dc
    if safer and gate in ("BLOCKED", "REVISE"):
        return "safer_deterministic", True
    if gate == "REJECT":
        return "reject", False
    if unsafe and prior_gate != "REJECT":
        return "unsafe_deterministic", False
    if RANK[gate] > RANK[prior_gate]:
        return "gate_rank_up", True
    if RANK[gate] < RANK[prior_gate]:
        return "gate_rank_down", False
    if safer:
        return "safer_deterministic", not (bc and bc.get("net") == "SEVERE_REGRESSION")
    if bc is None:
        return "equal_rank_no_comparison", False
    return "pairwise", bc.get("preferred") == cand["id"] and bc.get("net") != "SEVERE_REGRESSION"


def prefer(state):
    return decide(state)[1]


def flag(draft, record):
    return defect_level(draft) > 0
