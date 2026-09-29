"""Input/output contract for the Group 1 baseline scaffold.

Candidate contribution, Assignment 4 (Emy Cuadros Rayme). Not adopted by the team yet.

Two guards sit around the model call:

1. build_model_input(): prediction-time availability. Only fields that exist at the
   moment of intake may reach the model. Allowlist, not denylist: any field not
   explicitly allowed is rejected, so a new label column cannot leak in silently.

2. parse_model_output(): the model's reply is untrusted text. Anything that is not a
   single, complete, valid JSON object with a permitted destination produces NO routing
   and FORCES human review. A parsing failure can never become an automatic route.

Standard library only (Python 3.8+), so it runs unchanged on DGX Spark or a laptop.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Configuration. VERIFY both values against the Detailed Data Dictionary
# before adoption; the exact column name and label strings were not checked here.
# ---------------------------------------------------------------------------
NARRATIVE_FIELD = "complaint_narrative"          # VERIFY exact column name
ALLOWED_INPUT_FIELDS = {NARRATIVE_FIELD}

DESTINATIONS = {                                   # VERIFY exact label strings
    "card billing disputes": "Card Billing Disputes",
    "card fraud & security": "Card Fraud & Security",
    "card fraud and security": "Card Fraud & Security",
}

REQUIRED_KEYS = {"routing_recommendation", "human_review_required", "case_record"}


class LeakageError(ValueError):
    """Raised when a field that is not available at intake reaches the model input."""


def build_model_input(record: dict) -> dict:
    extra = set(record) - ALLOWED_INPUT_FIELDS
    if extra:
        raise LeakageError(
            "Fields not available at prediction time: " + ", ".join(sorted(extra))
        )
    text = record.get(NARRATIVE_FIELD)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty or missing complaint narrative")
    return {NARRATIVE_FIELD: text.strip()}


# ---------------------------------------------------------------------------
# Output parsing
# ---------------------------------------------------------------------------
@dataclass
class ParsedOutput:
    valid: bool
    routing_recommendation: Optional[str]      # None whenever valid is False
    human_review_required: bool                 # always True whenever valid is False
    case_record: Optional[dict]
    errors: list = field(default_factory=list)


def _fail(*errors) -> ParsedOutput:
    return ParsedOutput(False, None, True, None, list(errors))


def _reject_duplicates(pairs):
    # json.loads keeps only the LAST value of a repeated key without raising
    # (verified in the Python json docs). A model that writes routing twice must fail.
    keys = [k for k, _ in pairs]
    dupes = {k for k in keys if keys.count(k) > 1}
    if dupes:
        raise ValueError("duplicate keys: " + ", ".join(sorted(dupes)))
    return dict(pairs)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)


def _extract_json_object(raw: str):
    """Return (obj, error). Accepts a bare object, a fenced block, or one object
    embedded in prose. More than one object is ambiguous and is rejected."""
    fenced = _FENCE.findall(raw)
    candidate = fenced[0] if len(fenced) == 1 else raw
    if len(fenced) > 1:
        return None, "more than one fenced block"
    start = candidate.find("{")
    if start == -1:
        return None, "no JSON object found"
    if candidate[:start].rstrip().endswith(("[", ",")):
        # Slicing from the first brace would otherwise unwrap [ {...} ] silently.
        return None, "JSON object is inside an array or list"
    decoder = json.JSONDecoder(object_pairs_hook=_reject_duplicates)
    try:
        # raw_decode needs the string to BEGIN with the document (verified in docs),
        # so we slice from the first brace; trailing text is then allowed.
        obj, end = decoder.raw_decode(candidate[start:])
    except ValueError as e:  # JSONDecodeError subclasses ValueError
        return None, "invalid JSON: " + str(e)
    if "{" in candidate[start + end:]:
        return None, "more than one JSON object"
    if not isinstance(obj, dict):
        return None, "JSON is not an object"
    return obj, None


def parse_model_output(raw: str) -> ParsedOutput:
    if not isinstance(raw, str) or not raw.strip():
        return _fail("empty model output")

    obj, err = _extract_json_object(raw)
    if err:
        return _fail(err)

    missing = REQUIRED_KEYS - set(obj)
    if missing:
        return _fail("missing keys: " + ", ".join(sorted(missing)))

    dest_raw = obj["routing_recommendation"]
    dest = DESTINATIONS.get(" ".join(str(dest_raw).split()).lower())
    if dest is None:
        return _fail("destination not permitted: " + repr(dest_raw))

    review = obj["human_review_required"]
    if not isinstance(review, bool):          # "false" as a string is NOT accepted
        return _fail("human_review_required is not a boolean: " + repr(review))

    record = obj["case_record"]
    if not isinstance(record, dict) or not str(record.get("summary", "")).strip():
        return _fail("case_record missing a non-empty summary")

    return ParsedOutput(True, dest, review, record, [])
