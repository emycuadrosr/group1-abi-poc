"""Pass replies captured from the DGX chat interface through the IO contract.
Usage: python3 parse_chat_run.py evidence/dgx_chat_run_20260929.json
"""
import json, sys
from contract.io_contract import build_model_input, parse_model_output, NARRATIVE_FIELD

run = json.load(open(sys.argv[1]))
print("model:", run["model"], "|", run["endpoint"])
for c in run["cases"]:
    build_model_input({NARRATIVE_FIELD: c["narrative"]})
    r = parse_model_output(c["raw_reply"])
    print(json.dumps({"case": c["id"], "valid": r.valid, "routing": r.routing_recommendation,
                      "human_review": r.human_review_required, "errors": r.errors}))
