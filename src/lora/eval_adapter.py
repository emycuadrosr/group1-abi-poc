"""Assignment 6 candidate: load a trained adapter and compare base vs adapted (Emy).

Validates two things on DGX Spark:
  * Loading - the adapter attaches to the base model (non-zero LoRA B weights are counted),
    and base outputs come from the SAME loaded weights with the adapter disabled.
  * Behaviour - routing on the 67 held-aside development cases: the 27 P3 cases (scored
    against the course label AND the team's adjudicated label) and 40 controls (B and C).

The frozen decision rule in configs/a6_lora.json is applied and printed. Output logs hold
ids, strata, labels and the model's JSON answer only; no complaint text.

Usage (repo root):
  python -m src.lora.eval_adapter --adapter adapters/<run_id>
"""
import argparse
import json
import re
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from src.lora.train_lora import load_jsonl, load_model, prompt_text

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "a6_lora.json"
BILLING, FRAUD = "Card Billing Disputes", "Card Fraud & Security"
P3 = "A_fraudtext_billing_owner"


def parse_route(text: str):
    """Return (route or None, review or None, status)."""
    m = re.search(r"\{.*?\}", text, flags=re.S)
    if not m:
        return None, None, "failed"
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None, None, "failed"
    route = str(obj.get("recommended_routing", ""))
    low = route.lower()
    if "fraud" in low or "security" in low:
        route = FRAUD
    elif "billing" in low or "dispute" in low:
        route = BILLING
    else:
        return None, obj.get("human_review_required"), "invalid"
    review = obj.get("human_review_required")
    return route, review if isinstance(review, bool) else None, "ok"


def generate(model, tok, messages, max_new_tokens, torch, device):
    text = prompt_text(tok, messages)
    enc = tok(text, return_tensors="pt", add_special_tokens=False).to(device)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                             pad_token_id=tok.pad_token_id)
    return tok.decode(out[0, enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()


def summarise(rows: list, arm: str) -> dict:
    s = {}
    for stratum in sorted({r["stratum"] for r in rows}):
        sub = [r for r in rows if r["stratum"] == stratum]
        d = {"n": len(sub),
             "parsed": sum(r[f"{arm}_status"] == "ok" for r in sub),
             "routed_fraud": sum(r[f"{arm}_route"] == FRAUD for r in sub),
             "agree_course": sum(r[f"{arm}_route"] == r["course_route"] for r in sub)}
        if stratum == P3:
            adj = [r for r in sub if r.get("route_status") == "agreed"]
            d["agree_adjudicated"] = sum(r[f"{arm}_route"] == r["adjudicated_route"] for r in adj)
            d["n_adjudicated"] = len(adj)
            bill = [r for r in adj if r["adjudicated_route"] == BILLING]
            d["adjudicated_billing_routed_fraud"] = sum(r[f"{arm}_route"] == FRAUD for r in bill)
            d["n_adjudicated_billing"] = len(bill)
        s[stratum] = d
    return s


def decide(rows: list, base: dict, adapted: dict) -> dict:
    n = len(rows)
    parsed = sum(r["adapted_status"] == "ok" for r in rows)
    ctrl = [k for k in adapted if k != P3]
    ctrl_n = sum(adapted[k]["n"] for k in ctrl)
    a_ctrl = sum(adapted[k]["agree_course"] for k in ctrl) / ctrl_n
    b_ctrl = sum(base[k]["agree_course"] for k in ctrl) / ctrl_n
    p3 = adapted.get(P3, {})
    imit = p3.get("adjudicated_billing_routed_fraud")
    return {
        "R0_parse": {"adapted_parsed": f"{parsed}/{n}", "pass": parsed >= 0.95 * n},
        "R1_adapter_effect": {"control_agreement_base": round(100 * b_ctrl, 1),
                              "control_agreement_adapted": round(100 * a_ctrl, 1),
                              "pass": (a_ctrl - b_ctrl) >= 0.10},
        "R2_keyword_imitation": {
            "adjudicated_billing_routed_fraud": f"{imit}/{p3.get('n_adjudicated_billing')}",
            "verdict": ("learned the keyword rule" if imit is not None and imit >= 15 else
                        "did not learn the keyword rule" if imit is not None and imit <= 5 else
                        "inconclusive")},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--adapter", required=True, help="adapters/<run_id> written by train_lora")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--eval", default=str(REPO_ROOT / "data" / "sft" / "eval.jsonl"))
    ap.add_argument("--model", help="override base_model; must match the one used in training")
    ap.add_argument("--limit", type=int, default=0, help="first N cases only (smoke test)")
    args = ap.parse_args(argv)

    import torch
    from peft import PeftModel

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    model_id = args.model or cfg["base_model"]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tok, base = load_model(model_id, torch, device)
    model = PeftModel.from_pretrained(base, args.adapter).to(device)
    model.eval()
    lora_b = [p for n, p in model.named_parameters() if "lora_B" in n]
    loaded = {"lora_B_tensors": len(lora_b),
              "lora_B_nonzero": sum(int(p.abs().sum().item() > 0) for p in lora_b)}
    print("adapter loaded:", loaded, flush=True)
    if not lora_b or loaded["lora_B_nonzero"] == 0:
        raise SystemExit("Adapter did not load (no non-zero LoRA B weights). Stop and diagnose.")

    records = load_jsonl(args.eval)
    if args.limit:
        records = records[:args.limit]
    rows, t0 = [], time.time()
    mx = cfg["generate"]["max_new_tokens"]
    for i, r in enumerate(records, 1):
        with model.disable_adapter():
            b_txt = generate(model, tok, r["messages"], mx, torch, device)
        a_txt = generate(model, tok, r["messages"], mx, torch, device)
        b_route, b_rev, b_st = parse_route(b_txt)
        a_route, a_rev, a_st = parse_route(a_txt)
        rows.append({"id": r["id"], "stratum": r["stratum"], "course_route": r["course_route"],
                     "adjudicated_route": r.get("adjudicated_route", ""),
                     "route_status": r.get("route_status", ""),
                     "review_ref_intake": r["review_ref_intake"],
                     "base_route": b_route, "base_review": b_rev, "base_status": b_st,
                     "adapted_route": a_route, "adapted_review": a_rev, "adapted_status": a_st,
                     "base_raw": b_txt[:200], "adapted_raw": a_txt[:200]})
        print(f"{i}/{len(records)} {r['id']} {r['stratum'][:1]} base={b_route} adapted={a_route}", flush=True)

    base_s, adapted_s = summarise(rows, "base"), summarise(rows, "adapted")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    summary = {"run_id": run_id, "adapter": str(args.adapter), "base_model": model_id,
               "device": device, "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
               "adapter_loading_check": loaded, "n_cases": len(rows),
               "eval_seconds": round(time.time() - t0, 1),
               "base": base_s, "adapted": adapted_s,
               "decision": decide(rows, base_s, adapted_s) if not args.limit else "smoke test: not applied",
               "caveat": cfg["decision_rule"]["scope"]}
    runs = REPO_ROOT / "runs"
    with open(runs / f"{run_id}_a6_eval.jsonl", "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")
    (runs / f"{run_id}_a6_eval_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
