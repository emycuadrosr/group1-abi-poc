"""Run representative cases through the contract and print the structured result.

The 'model_reply' strings are SIMULATED (hand-written); no model was called.
When a DGX-served model is available, replace them with real replies and keep the rest.
"""
import json
from contract.io_contract import build_model_input, parse_model_output, NARRATIVE_FIELD

CASES = [
    ("course example, fraud language",
     "I have disputed this charge twice. I never made this purchase, the merchant won't respond, "
     "and I'm worried someone has my card information.",
     '```json\n{"routing_recommendation": "Card Fraud & Security", "human_review_required": true, '
     '"case_record": {"summary": "Unauthorized transaction; two unresolved disputes."}}\n```'),
    ("billing dispute, clean reply",
     "I was charged twice for the same hotel stay on my card statement.",
     '{"routing_recommendation": "Card Billing Disputes", "human_review_required": false, '
     '"case_record": {"summary": "Duplicate charge for one hotel stay."}}'),
    ("fraud words but billing owner (P3 subgroup shape)",
     "The merchant fraudulently refused my refund after I returned the item.",
     'Analysis: {"routing_recommendation": "Card Billing Disputes", "human_review_required": true, '
     '"case_record": {"summary": "Refund refused after return; fraud wording used loosely."}}'),
    ("model invents a destination",
     "My annual fee was charged even though I cancelled.",
     '{"routing_recommendation": "Account Services", "human_review_required": false, '
     '"case_record": {"summary": "Annual fee after cancellation."}}'),
    ("truncated reply",
     "Interest was charged on a balance I paid in full.",
     '{"routing_recommendation": "Card Billing Dis'),
]

for name, narrative, reply in CASES:
    build_model_input({NARRATIVE_FIELD: narrative})      # input guard
    r = parse_model_output(reply)
    print(json.dumps({"case": name, "valid": r.valid, "routing": r.routing_recommendation,
                      "human_review": r.human_review_required, "errors": r.errors}))
