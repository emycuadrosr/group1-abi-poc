"""Score a frontier model's answers (pasted from a chat) on the fresh 100, next to v2 and v3.

Usage: python final/frontier/score_frontier.py <answers file or folder> [--name "Claude Opus 5.5 (chat)"]
Reads every line that holds a JSON object with an "id" from the file(s). Writes final/results/frontier_score_fresh.csv.
"""
import argparse, csv, glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FINAL = os.path.dirname(HERE)
sys.path.insert(0, FINAL)
from common import apply_fraud_floor  # noqa: E402
from score import with_lookup  # noqa: E402
from v3 import rules, combine  # noqa: E402

F = ("product", "routing", "fraud", "escalation", "next_action")
cat = json.load(open(os.path.join(FINAL, "catalog.json")))

ap = argparse.ArgumentParser()
ap.add_argument("answers"); ap.add_argument("--name", default="frontier (chat)")
a = ap.parse_args()
paths = sorted(glob.glob(os.path.join(a.answers, "*"))) if os.path.isdir(a.answers) else [a.answers]

key = {r["id"]: r for r in csv.DictReader(open(os.path.join(FINAL, "data/fresh_100_key.csv")))}
txt = {json.loads(l)["id"]: json.loads(l)["narrative"] for l in open(os.path.join(FINAL, "data/fresh_100_input.jsonl"))}
Q = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(FINAL, "results/fresh_qwen2.5-32b-instruct-fp8.jsonl"))}
L = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(FINAL, "results/fresh_lora_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl"))}

ans, bad = {}, 0
for p in paths:
    for line in open(p, encoding="utf-8"):
        m = re.search(r"\{.*\}", line)
        if not m:
            continue
        try:
            r = json.loads(m.group(0))
        except json.JSONDecodeError:
            bad += 1; continue
        if r.get("id") in key:
            ans[r["id"]] = r
missing = [i for i in key if i not in ans]
valid = lambda r: r.get("product") in cat["products"] and r.get("routing") in cat["routing_destinations"] and r.get("next_action") in cat["next_actions"] \
    and r.get("fraud") in ("Yes", "No") and r.get("escalation") in ("Yes", "No")
print(f"answers {len(ans)}/100, missing {len(missing)} {missing[:5]}, unparsable lines {bad}, valid {sum(valid(r) for r in ans.values())}")
EMPTY = {"product": "", "routing": "", "fraud": "No", "escalation": "No", "next_action": "", "handoff_note": ""}
FA = {i: {**EMPTY, **{k: ans[i].get(k, "") for k in list(F) + ["handoff_note"]}} if i in ans else dict(EMPTY) for i in key}

variants = {
    "v2 frozen (32B + floor + lookup)": {i: with_lookup(Q[i]["pred_floor"]) for i in key},
    "v3 presented (LoRA + 32B + rules)": {i: rules(combine(Q[i]["pred"], L[i]["pred"]), txt[i], Q[i]["pred"]["fraud"]) for i in key},
    f"{a.name}, as is": FA,
    f"{a.name} + fraud floor": {i: apply_fraud_floor(FA[i], txt[i]) for i in key},
    f"{a.name} + floor + lookup (same post-processing as v2)": {i: with_lookup(apply_fraud_floor(FA[i], txt[i])) for i in key},
    f"{a.name} + v3 rules": {i: rules(FA[i], txt[i], FA[i]["fraud"]) for i in key},
}
rows = []
for name, P in variants.items():
    ok = lambda i: all(P[i][f] == key[i][f] for f in F)
    esc = [i for i in key if P[i]["escalation"] == "Yes"]; non = [i for i in key if i not in esc]
    rows.append({"variant": name, **{f: sum(P[i][f] == key[i][f] for i in key) for f in F}, "all_5": sum(ok(i) for i in key),
                 "fraud_caught": f"{sum(P[i]['fraud']=='Yes' for i in key if key[i]['fraud']=='Yes')}/27",
                 "fraud_false_flags": sum(P[i]["fraud"] == "Yes" for i in key if key[i]["fraud"] == "No"),
                 "escalations_caught": f"{sum(P[i]['escalation']=='Yes' for i in key if key[i]['escalation']=='Yes')}/38",
                 "sent_to_specialist": len(esc), "drafts_ok_not_escalated": f"{sum(ok(i) for i in non)}/{len(non)}",
                 "notes": f"{sum(bool((P[i].get('handoff_note') or '').strip()) for i in esc)}/{len(esc)}"})
for r in rows:
    print(r)
with open(os.path.join(FINAL, "results/frontier_score_fresh.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# cost per complaint at measured token counts (median of the 32B run: prompt + completion)
u = [Q[i]["usage"] for i in key if Q[i].get("usage")]
tin = sorted(x["prompt_tokens"] for x in u)[len(u) // 2]; tout = sorted(x["completion_tokens"] for x in u)[len(u) // 2]
for label, pi, po in (("Sonnet-class $2/$10 per M", 2, 10), ("Opus-class $4/$20 per M", 4, 20)):
    print(f"API cost per complaint, {label}: ${tin*pi/1e6 + tout*po/1e6:.4f} (tokens {tin} in / {tout} out, Qwen tokenizer; approximate)")
