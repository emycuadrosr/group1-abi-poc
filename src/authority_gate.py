"""Decision-authority gate for Group 1's complaint-intake PoC (Assignment 7 candidate, Emy).

The one component that decides what the model is ALLOWED to change. It sits between the
model service (via src.client + src.parser) and the employee's work queue. It is
deterministic, standard library only, and runs with or without the model.

Authority rules (the architecture judgment, written as code)
  R1  Fraud floor (non-compensatory). If the keyword rule OR a valid model output says
      fraud/security, the proposed queue is Card Fraud & Security. The model can ADD a case
      to Fraud; it can never remove one.
  R2  Disagreement escalates, it does not reroute. Rule says Fraud, valid model output says
      Billing AND the model reports no fraud concern: the case stays in Fraud and the signal is
      recorded as a possible billing dispute (the P3 failure pattern). It becomes a review
      trigger only when ADVISORY_DISAGREEMENT_TRIGGER is switched on, which the A7 memo makes
      conditional on a pre-registered test. Only a person, with a reason, moves a case out.
  R3  Review triggers are deterministic. The model's own human_review_required is recorded
      as advisory and never used (Llama 8B baseline said Yes on 81/81 cases).
  R4  Graceful degradation. If the model is unavailable, times out, or returns output the
      parser cannot validate, the case is routed by the rule alone and marked degraded.
      An outage never blocks intake and never forces every case to review.
  R5  Human override. The employee's decision is final. Every override needs a reviewer and a
      reason code; moving a case OUT of Fraud & Security needs one of the listed codes. Overrides
      are appended to a history, never overwritten.

Not implemented here (proposed in the A7 memo): asynchronous model annotation, the persistent
audit log, and the degraded-rate alert.

Usage
  from src.authority_gate import decide, apply_override
  decision = decide(case_id, narrative, parse_result_dict_or_None)
"""
import re
from datetime import datetime, timezone

from src.data_guard import DESTINATIONS, FRAUD_RX, LEGAL_RX

SCHEMA_VERSION = "authority-gate-v1"
BILLING, FRAUD = DESTINATIONS            # ("Card Billing Disputes", "Card Fraud & Security")
THIN_NARRATIVE_WORDS = 20
# Off until the model's disagreement flag passes the pre-registered test in the A7 memo
# (fires at least twice as often on adjudicated billing cases as on adjudicated fraud cases).
ADVISORY_DISAGREEMENT_TRIGGER = False                # 15 in-scope dev cases are this short
VALID_MODEL = ("ok", "repaired")         # parser statuses the gate will listen to
OVERRIDE_REASONS_OUT_OF_FRAUD = (
    "customer_authorized_transaction",   # e.g. merchant dispute described with fraud words
    "issuer_error_not_fraud",
    "duplicate_or_billing_error",
    "other_documented",
)


def rule_signals(narrative: str) -> dict:
    text = (narrative or "").lower()
    return {
        "fraud_keyword_hit": bool(FRAUD_RX.search(text)),
        "fraud_terms": sorted(set(m.group(0) for m in FRAUD_RX.finditer(text))),
        "legal_language_hit": bool(LEGAL_RX.search(text)),
        "word_count": len(text.split()),
    }


def model_signals(parse_result) -> dict:
    """Normalise a parser.ParseResult.as_dict() (or None when the call failed)."""
    if not parse_result:
        return {"status": "unavailable", "routing": None, "fraud_concern": None,
                "review_advisory": None}
    rec = parse_result.get("record") or {}
    status = parse_result.get("parse_status", "failed")
    usable = status in VALID_MODEL and rec.get("recommended_routing") in DESTINATIONS
    return {
        "status": status if usable or status not in VALID_MODEL else "invalid",
        "routing": rec.get("recommended_routing") if usable else None,
        "fraud_concern": rec.get("fraud_or_security_concern") if usable else None,
        "review_advisory": rec.get("human_review_required") if usable else None,
    }


def decide(case_id: str, narrative: str, parse_result=None,
           advisory_trigger: bool = None) -> dict:
    if advisory_trigger is None:
        advisory_trigger = ADVISORY_DISAGREEMENT_TRIGGER
    rule = rule_signals(narrative)
    model = model_signals(parse_result)
    degraded = model["status"] not in VALID_MODEL
    model_says_fraud = (not degraded) and (model["routing"] == FRAUD or model["fraud_concern"] is True)

    reasons, advisory = [], []
    if rule["fraud_keyword_hit"]:
        queue, authority = FRAUD, "rule_fraud_floor"
    elif model_says_fraud:
        queue, authority = FRAUD, "model_added_to_fraud"
        reasons.append("model_flagged_fraud_without_keyword")
    else:
        queue, authority = BILLING, "rule_default"

    if (rule["fraud_keyword_hit"] and not degraded and model["routing"] == BILLING
            and model["fraud_concern"] is not True):
        advisory.append("model_disagrees_possible_billing_dispute")
        if advisory_trigger:
            reasons.append("model_disagrees_possible_billing_dispute")
    if rule["legal_language_hit"]:
        reasons.append("legal_or_regulatory_language")
    if rule["word_count"] <= THIN_NARRATIVE_WORDS:
        reasons.append("thin_narrative")

    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "rule": rule,
        "model": dict(model, role="advisory"),
        "decision": {
            "proposed_queue": queue,
            "queue_authority": authority,
            "human_review_required": bool(reasons),
            "review_reasons": reasons,
            "advisory_signals": advisory,
            "final_authority": "employee",
        },
        "degraded": degraded,
        "overrides": [],
    }


def current_queue(decision: dict) -> str:
    hist = decision.get("overrides") or []
    return hist[-1]["to_queue"] if hist else decision["decision"]["proposed_queue"]


def apply_override(decision: dict, new_queue: str, reviewer_id: str, reason_code: str,
                   note: str = "") -> dict:
    """Record the employee's decision. Leaving Fraud & Security needs a listed reason code."""
    if new_queue not in DESTINATIONS:
        raise ValueError(f"unknown queue {new_queue!r}")
    if not (reviewer_id or "").strip():
        raise ValueError("reviewer_id is required")
    if not (reason_code or "").strip():
        raise ValueError("reason_code is required")
    from_queue = current_queue(decision)
    # A case the fraud floor protects counts as in Fraud even when no queue was proposed
    # (e.g. manual intake after a model failure): the exit rule cannot be bypassed.
    protected = from_queue == FRAUD or (from_queue is None and decision["rule"]["fraud_keyword_hit"])
    if protected and new_queue == BILLING and reason_code not in OVERRIDE_REASONS_OUT_OF_FRAUD:
        raise ValueError(f"moving a case out of Fraud & Security needs one of "
                         f"{OVERRIDE_REASONS_OUT_OF_FRAUD}")
    if reason_code == "other_documented" and not note.strip():
        raise ValueError("other_documented requires a note")
    out = dict(decision)
    out["overrides"] = list(decision.get("overrides") or []) + [{
        "from_queue": from_queue, "to_queue": new_queue, "reviewer_id": reviewer_id.strip(),
        "reason_code": reason_code, "note": note,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }]
    return out
