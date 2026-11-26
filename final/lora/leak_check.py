"""Check that no test-sample complaint appears in the LoRA training files (exact text, normalised text, id, case_id).

Usage: python final/lora/leak_check.py   (any Python 3, repo root)
"""
import csv, hashlib, json, re
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "data"
norm = lambda s: re.sub(r"\W+", " ", s.lower()).strip()
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
test = [json.loads(ln) for ln in open(D / "test_sample_100_input.jsonl", encoding="utf-8") if ln.strip()]
key = {r["id"]: r for r in csv.DictReader(open(D / "test_sample_100_key.csv", encoding="utf-8"))}
t_exact = {h(c["narrative"]) for c in test}
t_norm = {h(norm(c["narrative"])) for c in test}
t_ids = {c["id"] for c in test}
t_case = {key[c["id"]]["case_id"] for c in test if c["id"] in key}
for name in ("train_smoke_200.csv", "train_small_2000.csv"):
    rows = list(csv.DictReader(open(D / name, encoding="utf-8")))
    e = sum(h(r["narrative"]) in t_exact for r in rows)
    n = sum(h(norm(r["narrative"])) in t_norm for r in rows)
    i = sum(r["id"] in t_ids for r in rows)
    c = sum(r["case_id"] in t_case for r in rows)
    print(f"{name}: {len(rows)} rows | same text {e} | same normalised text {n} | same id {i} | same case_id {c}")
