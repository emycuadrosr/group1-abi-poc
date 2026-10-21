"""Team Exercise 6: prompted arm of the base / prompted / adapted comparison (Group 1).

Same base model (configs/a6_lora.json), same 67 held-aside development cases
(data/sft/eval.jsonl), same parser and scoring as src.lora.eval_adapter. The ONLY change
is the system prompt: it states the team's routing criterion instead of leaving the model
to infer it. Prompt frozen 2026-10-21 in class, before this script was run.

Usage (repo root, DGX):  python -m src.lora.eval_prompted
"""
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from src.lora.train_lora import load_jsonl, load_model
from src.lora.eval_adapter import generate, parse_route, summarise, decide, P3

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG = REPO_ROOT / "configs" / "a6_lora.json"
PROMPT_VERSION = "tw6-prompted-v1"
PROMPTED_SYSTEM = (
    "You route credit-card complaints for a bank employee. You only recommend; the employee decides.\n"
    "Route to \"Card Fraud & Security\" ONLY if the consumer says a transaction, account or card use was "
    "NOT authorized by them: a charge they never made, a lost or stolen card, identity theft, an account "
    "opened without their consent, or a compromised card or account.\n"
    "Route to \"Card Billing Disputes\" when the consumer made or authorized the purchase but disputes the "
    "amount, a fee, a refund, a credit, a duplicate charge, goods or services not received, or a merchant's "
    "behavior, EVEN IF they call it \"fraud\" or \"scam\".\n"
    "Set human_review_required to true if the case mixes both, is unclear, mentions legal action or a regulator, "
    "or involves possible fraud.\n"
    "Return ONLY one JSON object with exactly these keys:\n"
    '{"recommended_routing": "Card Billing Disputes" or "Card Fraud & Security", '
    '"human_review_required": true or false}'
)


def main():
    import torch
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok, model = load_model(cfg["base_model"], torch, device)
    model.eval()
    records = load_jsonl(REPO_ROOT / "data" / "sft" / "eval.jsonl")
    rows, t0, mx = [], time.time(), cfg["generate"]["max_new_tokens"]
    for i, r in enumerate(records, 1):
        msgs = [{"role": "system", "content": PROMPTED_SYSTEM}] + [m for m in r["messages"] if m["role"] == "user"]
        txt = generate(model, tok, msgs, mx, torch, device)
        route, rev, st = parse_route(txt)
        rows.append({"id": r["id"], "stratum": r["stratum"], "course_route": r["course_route"],
                     "adjudicated_route": r.get("adjudicated_route", ""), "route_status": r.get("route_status", ""),
                     "review_ref_intake": r["review_ref_intake"],
                     "adapted_route": route, "adapted_review": rev, "adapted_status": st, "adapted_raw": txt[:200],
                     "base_route": route, "base_status": st})
        print(f"{i}/{len(records)} {r['id']} {r['stratum'][:1]} prompted={route}", flush=True)
    s = summarise(rows, "adapted")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    p3 = s.get(P3, {})
    summary = {"run_id": run_id, "arm": "prompted", "prompt_version": PROMPT_VERSION, "base_model": cfg["base_model"],
               "device": device, "n_cases": len(rows), "eval_seconds": round(time.time() - t0, 1),
               "prompted": s, "parsed": f"{sum(r['adapted_status'] == 'ok' for r in rows)}/{len(rows)}",
               "R2_style_adjudicated_billing_routed_fraud": f"{p3.get('adjudicated_billing_routed_fraud')}/{p3.get('n_adjudicated_billing')}",
               "caveat": cfg["decision_rule"]["scope"]}
    runs = REPO_ROOT / "runs"
    with open(runs / f"{run_id}_tw6_prompted_eval.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps({k: v for k, v in row.items() if not k.startswith("base_")}) + "\n")
    (runs / f"{run_id}_tw6_prompted_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
