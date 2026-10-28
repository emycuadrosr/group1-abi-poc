"""A7 candidate. Pure local postprocessor; no network calls or routing side effects."""
import json
from dataclasses import dataclass
from typing import Optional

VERSION = "a7-human-confirmation-v1"
ROUTES = {"Card Billing Disputes", "Card Fraud & Security"}
FIELDS = {"case_summary", "stated_facts", "unknowns", "fraud_or_security_concern",
          "recommended_routing", "human_review_required", "rationale"}

@dataclass(frozen=True)
class Decision:
    status: str
    suggested_route: Optional[str]
    draft_record: Optional[dict]
    human_review_required: bool = True
    may_execute: bool = False
    reason: str = ""
    policy_version: str = VERSION


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _constant(value):
    raise ValueError("non_json_constant")


def assess(raw: Optional[str], *, service_error: bool = False) -> Decision:
    """Input is src.client.chat(...)["text"]. Caller catches service exceptions.

    All outcomes require a human. The caller must persist source, raw reply,
    this decision and later reviewer action; this function persists nothing.
    No field here authorizes routing, sending, refunding or case closure.
    """
    def manual(reason):
        return Decision("manual_intake", None, None, reason=reason)
    if service_error:
        return manual("model_service_unavailable")
    if not isinstance(raw, str) or not raw.strip():
        return manual("empty_response")
    if len(raw) > 32000:
        return manual("response_too_large")
    try:
        obj = json.loads(raw, object_pairs_hook=_unique, parse_constant=_constant)
    except (ValueError, RecursionError):
        return manual("invalid_json")
    if not isinstance(obj, dict) or set(obj) != FIELDS:
        return manual("schema_keys")
    for k in ("case_summary", "rationale"):
        if not isinstance(obj[k], str) or not obj[k].strip():
            return manual("schema_text")
    for k in ("stated_facts", "unknowns"):
        if not isinstance(obj[k], list) or any(not isinstance(v, str) or not v.strip() for v in obj[k]):
            return manual("schema_list")
    for k in ("fraud_or_security_concern", "human_review_required"):
        if type(obj[k]) is not bool:
            return manual("schema_boolean")
    route = obj["recommended_routing"]
    if not isinstance(route, str) or route not in ROUTES:
        return manual("route_not_allowed")
    # Review is a policy decision, independent of either model boolean.
    return Decision("pending_human_confirmation", route, obj,
                    reason="all_cases_require_human_confirmation")
