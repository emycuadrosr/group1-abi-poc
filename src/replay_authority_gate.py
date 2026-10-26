"""Replay the A7 authority gate over saved Llama 8B outputs from the DGX model service.

Offline: no model call. Uses runs/20261002T213121Z + 20261002T232853Z (llama-3.1-8b-instruct,
baseline-v1, Open WebUI on DGX) and the narratives in data/dev_sample_81.csv.
Labels are rule-generated course labels: results are agreement with them, not bank performance.
Run: python -m src.replay_authority_gate
"""
import csv, json
from collections import Counter
from pathlib import Path
from src.authority_gate import FRAUD, decide
from src.parser import parse_model_output

ROOT = Path(__file__).resolve().parent.parent
RUNS = ["runs/20261002T213121Z_baseline.jsonl", "runs/20261002T232853Z_baseline.jsonl"]

def main():
    text = {r["case_id"]: r for r in csv.DictReader(open(ROOT / "data/dev_sample_81.csv", encoding="utf-8-sig"))}
    outs = {}
    for p in RUNS:
        for line in open(ROOT / p, encoding="utf-8"):
            r = json.loads(line)
            if r.get("raw_text") and r["case_id"] in text:
                outs[r["case_id"]] = r["raw_text"]
    rows, rows_on, loose = [], [], Counter()
    for cid, row in text.items():
        pr = parse_model_output(outs[cid]).as_dict() if cid in outs else None
        d = decide(cid, row["consumer_complaint_narrative"], pr, advisory_trigger=False)
        rows.append((row["sample_group"], row["routing_destination"], d))
        rows_on.append(decide(cid, row["consumer_complaint_narrative"], pr, advisory_trigger=True))
        # loose definition used in commit 499e9b4: rule Fraud and model routing Billing,
        # ignoring the model's own fraud_concern
        loose[row["sample_group"]] += (d["rule"]["fraud_keyword_hit"] and d["model"]["routing"] == "Card Billing Disputes")
    n = len(rows)
    by = Counter()
    for g, ref, d in rows:
        dd = d["decision"]
        by[(g, "n")] += 1
        by[(g, "queue_fraud")] += dd["proposed_queue"] == FRAUD
        by[(g, "agree_course")] += dd["proposed_queue"] == ref
        by[(g, "review")] += dd["human_review_required"]
        by[(g, "advisory_flag")] += "model_disagrees_possible_billing_dispute" in dd["advisory_signals"]
        by[(g, "degraded")] += d["degraded"]
    print(f"cases {n}; with model output {sum(1 for c in text if c in outs)}")
    for g in sorted({g for g, _, _ in rows}):
        print(g, {k: by[(g, k)] for k in ("n", "queue_fraud", "agree_course", "review", "advisory_flag", "degraded")})
    fr = [d for g, ref, d in rows if ref == FRAUD]
    print("course-Fraud cases kept in Fraud:", sum(d["decision"]["proposed_queue"] == FRAUD for d in fr), "/", len(fr))
    print("loose disagreement (commit 499e9b4 definition):", dict(sorted(loose.items())))
    print("review total, advisory trigger OFF (default):", sum(d["decision"]["human_review_required"] for _, _, d in rows), "/", n)
    print("review total, advisory trigger ON:", sum(d["decision"]["human_review_required"] for d in rows_on), "/", n)
    print("degraded:", sum(d["degraded"] for _, _, d in rows), "/", n)
    print("review reasons:", dict(Counter(r for _, _, d in rows for r in d["decision"]["review_reasons"])))
    print("queue authority:", dict(Counter(d["decision"]["queue_authority"] for _, _, d in rows)))

def schema_check(path="runs/20261021T194601Z_tw6_prompted_eval.jsonl"):
    """TW6 prompted outputs use a two-field schema: show what the gate does with them."""
    st = Counter()
    for line in open(ROOT / path, encoding="utf-8"):
        r = json.loads(line)
        st[parse_model_output(r.get("adapted_raw", "")).status] += 1
    print(f"schema check {path}: parser status {dict(st)} -> all would be degraded unless the "
          "seven-field contract is used")


if __name__ == "__main__":
    schema_check()
    main()
