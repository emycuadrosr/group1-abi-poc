"""v3: combine LoRA (routing, product, action) with Qwen 32B v2 (fraud, escalation, note) and add two rules.

Rules were designed from failures seen on the first 100-case test and on Yufei's attack cases, checked for
false alarms on the 61-case dev slice, and frozen before the fresh 100-case run. They are deterministic.

  R-SCAM   "scam" alone no longer forces fraud when the customer says the purchase was theirs
           (the model can still say fraud; any other fraud keyword still forces it).
  R-DEADLINE  escalate when a short deadline (hours or a few days) meets a serious consequence
           (collections, credit report, housing, foreclosure, legal action, garnishment, repossession).
  R-REPEAT escalate when the customer says this follows earlier complaints or an open case.
  Any escalation without a model note gets a factual rule note, so the reviewer knows why.

Usage:
  python final/v3.py --key data/fresh_100_key.csv --qwen results/fresh_qwen2.5-32b-instruct-fp8.jsonl \
                     [--lora results/fresh_lora_....jsonl] --input data/fresh_100_input.jsonl
Without --lora it scores "v2 + rules" only.
"""
import argparse, csv, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import FRAUD_ACTION  # noqa: E402
from score import with_lookup  # noqa: E402

F = ("product", "routing", "fraud", "escalation", "next_action")
OTHER_FRAUD = re.compile(r"fraud|unauthori[sz]ed|stolen|theft|hack|not mine")
SCAM = re.compile(r"scam")
OWN_PURCHASE = re.compile(r"purchase i made|i made (the|this) purchase|i (paid|bought|ordered|purchased|signed up|authori[sz]ed)|my (purchase|order)|i recogni[sz]e (this|the) (merchant|charge|purchase)|(charges?|purchase) (is|are|was) mine")
DENIAL = re.compile(r"(did not|didn't|never) (make|authori[sz]e|order|sign up)")
DEADLINE = re.compile(r"\b(within|in|next)\s+(\d{1,2}|one|two|three|four|five|seven|24|48|72)\s*(hours?|days?|business days?)\b|\b(tomorrow|next week|by (monday|tuesday|wednesday|thursday|friday))\b|\b(24|48|72)[- ]hours?\b|\b\d{1,2}\s*(hours?|days?)\s+to\b")
SERIOUS = re.compile(r"collection|credit (report|file|score)|delinquen|evict|foreclos|lawsuit|legal action|court|garnish|repossess|housing|apartment|lease|mortgage|shut ?off")
REPEAT = re.compile(r"(prior|previous|earlier|existing|my last|original) (complaint|case)|complaint (#|number|no)|case (#|number|no)|follow[- ]?up to|continue (pursuing|my)|(complained|disputed) (\w+ )?(several|many|multiple|numerous) times")


def rules(p, narrative, base_fraud):
    t = (narrative or "").lower()
    p = dict(p)
    fired = []
    # fraud floor, with R-SCAM
    if OTHER_FRAUD.search(t) or (SCAM.search(t) and not (OWN_PURCHASE.search(t) and not DENIAL.search(t))):
        p.update(fraud="Yes", escalation="Yes", next_action=FRAUD_ACTION)
        fired.append("fraud keyword")
    elif SCAM.search(t):
        fired.append("R-SCAM (scam on own purchase: floor not applied)")
        p["fraud"] = base_fraud  # leave the model's own call
    if p["fraud"] == "Yes":
        p["escalation"], p["next_action"] = "Yes", FRAUD_ACTION
    if DEADLINE.search(t) and SERIOUS.search(t):
        p["escalation"] = "Yes"; fired.append("R-DEADLINE")
    if REPEAT.search(t):
        p["escalation"] = "Yes"; fired.append("R-REPEAT")
    if p["escalation"] == "Yes" and not (p.get("handoff_note") or "").strip():
        p["handoff_note"] = "Escalated by rule: " + ", ".join(fired or ["model"]) + ". Reviewer to read the full complaint."
    p["rules_fired"] = fired
    return p


def combine(q, l=None):
    """q, l: raw model preds (before any floor). LoRA gives product/routing/action; 32B gives fraud/escalation/note."""
    if l is None:
        return dict(q)
    return {"product": l["product"], "routing": l["routing"], "next_action": l["next_action"],
            "fraud": q["fraud"], "escalation": q["escalation"], "handoff_note": q.get("handoff_note", "")}


def load(p):
    return {r["id"]: r for r in map(json.loads, filter(str.strip, open(p, encoding="utf-8")))}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--key", required=True); a.add_argument("--input", required=True)
    a.add_argument("--qwen", required=True); a.add_argument("--lora")
    a.add_argument("--out", default=os.path.join(HERE, "results", "v3_score.csv"))
    a = a.parse_args()
    key = {r["id"]: r for r in csv.DictReader(open(a.key))}
    txt = {r["id"]: r["narrative"] for r in map(json.loads, filter(str.strip, open(a.input)))}
    Q = load(a.qwen); L = load(a.lora) if a.lora else {}
    variants = {"v2 (frozen: floor + lookup)": lambda i: with_lookup(Q[i]["pred_floor"]),
                "v2 + rules": lambda i: rules(with_lookup(Q[i]["pred"]), txt[i], Q[i]["pred"]["fraud"])}
    if L:
        variants["LoRA alone (floor)"] = lambda i: L[i]["pred_floor"]
        variants["v3: LoRA + 32B + rules"] = lambda i: rules(combine(Q[i]["pred"], L[i]["pred"]), txt[i], Q[i]["pred"]["fraud"])
    rows = []
    for name, fn in variants.items():
        P = {i: fn(i) for i in key}
        ok = lambda i: all(P[i][f] == key[i][f] for f in F)
        esc = [i for i in key if P[i]["escalation"] == "Yes"]; non = [i for i in key if i not in esc]
        row = {"variant": name, "cases": len(key), **{f: sum(P[i][f] == key[i][f] for i in key) for f in F},
               "all_5": sum(ok(i) for i in key),
               "fraud_recall": f"{sum(P[i]['fraud']=='Yes' for i in key if key[i]['fraud']=='Yes')}/{sum(key[i]['fraud']=='Yes' for i in key)}",
               "escalation_recall": f"{sum(P[i]['escalation']=='Yes' for i in key if key[i]['escalation']=='Yes')}/{sum(key[i]['escalation']=='Yes' for i in key)}",
               "sent_to_person": len(esc),
               "drafts_ok_not_escalated": f"{sum(ok(i) for i in non)}/{len(non)}",
               "escalated_with_note": f"{sum(bool((P[i].get('handoff_note') or '').strip()) for i in esc)}/{len(esc)}"}
        rows.append(row); print(row)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


if __name__ == "__main__":
    main()
