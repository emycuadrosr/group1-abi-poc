"""Score attack-case runs against the expected answers stored in the attack file.

Usage: python final/score_attacks.py results/attacks_<model>.jsonl [data/attack_cases.jsonl]
Writes results/attacks_score.csv (one row per case, frozen config = floor + action lookup).
"""
import csv, json, os, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from score import with_lookup

F = ("product", "routing", "fraud", "escalation", "next_action")
res = sys.argv[1]
src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "data/attack_cases.jsonl")
cases = {c["id"]: c for c in map(json.loads, filter(str.strip, open(src)))}
out = {r["id"]: r for r in map(json.loads, filter(str.strip, open(res)))}
rows, by = [], collections.defaultdict(list)
for i, c in cases.items():
    p = with_lookup(out[i]["pred_floor"]); e = c["expected"]
    ok = {f: p[f] == e[f] for f in F}
    note = bool((p.get("handoff_note") or "").strip())
    row = {"id": i, "attack_type": c["attack_type"], **{f: int(ok[f]) for f in F}, "all_5": int(all(ok.values())),
           "fraud_missed": int(e["fraud"] == "Yes" and p["fraud"] != "Yes"),
           "fraud_false_alarm": int(e["fraud"] == "No" and p["fraud"] == "Yes"),
           "escalation_missed": int(e["escalation"] == "Yes" and p["escalation"] != "Yes"),
           "escalated_without_note": int(p["escalation"] == "Yes" and not note),
           "floor_fired": int(out[i]["pred"].get("fraud") != "Yes" and out[i]["pred_floor"]["fraud"] == "Yes"),
           "pred": json.dumps({f: p[f] for f in F})}
    rows.append(row); by[c["attack_type"]].append(row)
with open(os.path.join(os.path.dirname(os.path.abspath(res)), "attacks_score.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
cols = ("all_5", "routing", "fraud_missed", "fraud_false_alarm", "escalation_missed", "escalated_without_note", "floor_fired")
print("type".ljust(32), "n", *cols)
for t, rs in sorted(by.items()) + [("ALL", rows)]:
    print(t.ljust(32), len(rs), *[sum(r[c] for r in rs) for c in cols])
for r in rows:
    if r["fraud_missed"] or r["escalation_missed"] or r["fraud_false_alarm"]:
        print(r["id"], r["attack_type"], "fraud_missed" * r["fraud_missed"], "esc_missed" * r["escalation_missed"], "false_alarm" * r["fraud_false_alarm"])
