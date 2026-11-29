"""Build a fresh 100-case confirmation sample from Test_1000 (v3 check).

Excludes every case that appears anywhere else in the repo (old test sample, dev slice, dev_sample_81,
A6 audit, A8 canaries, adjudication files, training files) by course_record_id, case_id or normalised
narrative. Proportional by product, seed fixed. Same input/key format as the first test sample.

Usage: python final/make_fresh_sample.py PATH/TO/ABI_Bank_Complaints_Test_1000.csv
"""
import csv, hashlib, json, random, re, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "final" / "data"
norm = lambda s: hashlib.sha256(re.sub(r"\W+", " ", (s or "").lower()).strip().encode()).hexdigest()

seen_ids, seen_text = set(), set()
for p in list((ROOT / "data").rglob("*.csv")) + list((ROOT / "data").rglob("*.jsonl")) + list(OUT.glob("*.csv")) + list(OUT.glob("*.jsonl")):
    if "fresh_100" in p.name:
        continue
    rows = list(csv.DictReader(open(p, encoding="utf-8-sig"))) if p.suffix == ".csv" else [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    for r in rows:
        for k in ("id", "course_record_id", "case_id", "complaint_id"):
            if r.get(k):
                seen_ids.add(str(r[k]))
        for k in ("narrative", "consumer_complaint_narrative"):
            if r.get(k):
                seen_text.add(norm(r[k]))

CODE = {v: k for k, v in json.load(open(ROOT / "final" / "catalog.json"))["next_actions"].items()}
test = list(csv.DictReader(open(sys.argv[1], encoding="utf-8-sig")))
pool = [r for r in test if r["course_record_id"] not in seen_ids and r["case_id"] not in seen_ids
        and norm(r["consumer_complaint_narrative"]) not in seen_text]
by = defaultdict(list)
for r in pool:
    by[r["product"]].append(r)
rng = random.Random(20261128)
n_total = 100
quota = {p: round(n_total * len(v) / len(pool)) for p, v in by.items()}
while sum(quota.values()) != n_total:  # fix rounding
    p = max(by, key=lambda x: len(by[x]) / len(pool) * n_total - quota[x]) if sum(quota.values()) < n_total else max(quota, key=quota.get)
    quota[p] += 1 if sum(quota.values()) < n_total else -1
sample = []
for p in sorted(by):
    sample += rng.sample(sorted(by[p], key=lambda r: r["course_record_id"]), quota[p])
sample.sort(key=lambda r: r["course_record_id"])

with open(OUT / "fresh_100_input.jsonl", "w", encoding="utf-8") as f:
    for r in sample:
        f.write(json.dumps({"id": r["course_record_id"], "narrative": r["consumer_complaint_narrative"]}) + "\n")
with open(OUT / "fresh_100_key.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["id", "case_id", "product", "routing", "fraud", "escalation", "next_action", "human_review", "label_status"])
    for r in sample:
        w.writerow([r["course_record_id"], r["case_id"], r["product"], r["routing_destination"], r["fraud_indicator"],
                    r["escalation_required"], CODE[r["recommended_next_action"]], r["human_review_required"], r["label_status"]])
print(f"pool {len(pool)} of {len(test)} (excluded {len(test) - len(pool)}); quota {quota}")
