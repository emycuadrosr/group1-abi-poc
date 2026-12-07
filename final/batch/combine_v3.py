"""Combine the two model runs into v3 answers and write one CSV row per complaint.

Usage: python3 final/batch/combine_v3.py [--qwen F] [--lora F] [--input F] [--key F] [--out F]
Defaults point at the files the batch steps write. Without --lora (no GPU), it falls back to
"v2 + rules": all five fields from the 32B, then the same rules. With batch_key.csv present, it
also prints agreement per field. Labels in the course data are synthetic; a person approves every case.
"""
import argparse, csv, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); FINAL = os.path.dirname(HERE)
sys.path.insert(0, FINAL)
from v3 import rules, combine  # noqa: E402  (frozen at a20b8bc)
from score import with_lookup  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--qwen", default=os.path.join(FINAL, "results", "batch_qwen2.5-32b-instruct-fp8.jsonl"))
ap.add_argument("--lora", default=os.path.join(FINAL, "results", "batch_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl"))
ap.add_argument("--input", default=os.path.join(HERE, "work", "batch_input.jsonl"))
ap.add_argument("--key", default=os.path.join(HERE, "work", "batch_key.csv"))
ap.add_argument("--out", default=os.path.join(HERE, "work", "v3_predictions.csv"))
a = ap.parse_args()
load = lambda p: {r["id"]: r for r in map(json.loads, filter(str.strip, open(p, encoding="utf-8")))}
txt = {i: r["narrative"] for i, r in load(a.input).items()}
Q = load(a.qwen)
L = load(a.lora) if os.path.exists(a.lora) else {}
mode = "v3 (LoRA + 32B + rules)" if L else "v2 + rules (no LoRA file found)"
cat = json.load(open(os.path.join(FINAL, "catalog.json")))
F = ("product", "routing", "fraud", "escalation", "next_action")
out, miss = [], []
for i in txt:
    if i not in Q or (L and i not in L):
        miss.append(i); continue
    p = rules(combine(Q[i]["pred"], L[i]["pred"]), txt[i], Q[i]["pred"]["fraud"]) if L else rules(with_lookup(Q[i]["pred"]), txt[i], Q[i]["pred"]["fraud"])
    out.append({"id": i, **{f: p[f] for f in F}, "next_action_text": cat["next_actions"].get(p["next_action"], ""),
                "handoff_note": p.get("handoff_note", "") if p["escalation"] == "Yes" else "",
                "rules_fired": "; ".join(p["rules_fired"]), "engine": mode, "decision": "SUGGESTION ONLY - a person approves"})
with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(f"{mode}: {len(out)} complaints -> {a.out}" + (f"; MISSING {len(miss)}: {miss[:5]}" if miss else ""))
if os.path.exists(a.key):
    key = {r["id"]: r for r in csv.DictReader(open(a.key, encoding="utf-8"))}
    P = {r["id"]: r for r in out if r["id"] in key}
    n = len(P)
    if n:
        print(f"Agreement with the provided labels on {n} complaints:")
        for f in F:
            print(f"  {f:12} {sum(P[i][f] == key[i][f] for i in P)}/{n}")
        print(f"  all 5        {sum(all(P[i][f] == key[i][f] for f in F) for i in P)}/{n}")
        fr = [i for i in P if key[i]['fraud'] == 'Yes']; es = [i for i in P if key[i]['escalation'] == 'Yes']
        print(f"  fraud caught {sum(P[i]['fraud'] == 'Yes' for i in fr)}/{len(fr)} · escalations caught {sum(P[i]['escalation'] == 'Yes' for i in es)}/{len(es)} · sent to specialist {sum(P[i]['escalation'] == 'Yes' for i in P)}")
