"""Cost per complaint for the frozen config vs people only.

Measured inputs come from final/results/final_v2_qwen2.5-32b-instruct-fp8.jsonl
(frozen commit 3ceb68c, Qwen 32B + prompt v2 + fraud floor + action lookup).
Everything else is an assumption and is labeled as such.

Usage: python final/business_case.py   (writes final/results/business_case.csv)
"""
import csv, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from score import with_lookup  # noqa: E402

FIELDS = ("product", "routing", "fraud", "escalation", "next_action")

# ---------- measured ----------
key = {r["id"]: r for r in csv.DictReader(open(os.path.join(HERE, "data/test_sample_100_key.csv")))}
recs = {}
for line in open(os.path.join(HERE, "results/final_v2_qwen2.5-32b-instruct-fp8.jsonl")):
    r = json.loads(line)
    recs[r["id"]] = r
pred = {i: with_lookup(recs[i]["pred_floor"]) for i in key}
n = len(key)
esc = [i for i in key if pred[i]["escalation"] == "Yes"]
non = [i for i in key if pred[i]["escalation"] == "No"]
ok = lambda i: all(pred[i][f] == key[i][f] for f in FIELDS)
esc_share = len(esc) / n
p_ok = sum(ok(i) for i in non) / len(non)
missed_esc = sum(key[i]["escalation"] == "Yes" for i in non)
label_esc = sum(key[i]["escalation"] == "Yes" for i in key)
fraud_lab = [i for i in key if key[i]["fraud"] == "Yes"]
fraud_hit = sum(pred[i]["fraud"] == "Yes" for i in fraud_lab)
usage = [recs[i]["usage"] for i in key if recs[i].get("usage")]
tin = sorted(u["prompt_tokens"] for u in usage)[len(usage) // 2]
tout = sorted(u["completion_tokens"] for u in usage)[len(usage) // 2]


def wilson(k, m, z=1.96):
    p = k / m
    d = 1 + z * z / m
    c = (p + z * z / (2 * m)) / d
    h = z * math.sqrt(p * (1 - p) / m + z * z / (4 * m * m)) / d
    return c - h, c + h


lo, hi = wilson(sum(ok(i) for i in non), len(non))

# ---------- assumptions (instructor frame, illustrative) ----------
RATE = 45.0 / 60          # $ per staff minute ($45/hr loaded)
MANUAL = 12.0             # min per complaint, people only (Fortino frame)
VERIFY = 3.0              # min to check a draft (Fortino frame)
REWORK = {"full redo (12 min)": 12.0, "partial fix (4 min)": 4.0}
COMPUTE = {
    "DGX (instructor frame $0.54)": 0.54,
    # frontier API at measured median tokens, illustrative $2 / $10 per million in / out.
    # Assumes the API model is at least as accurate as Qwen 32B: NOT tested.
    "frontier API (measured tokens)": tin * 2 / 1e6 + tout * 10 / 1e6,
}


def minutes(p, rework, esc_share=esc_share):
    return esc_share * MANUAL + (1 - esc_share) * (VERIFY + (1 - p) * rework)


def breakeven(rework, compute):
    # solve RATE*minutes(p) + compute = RATE*MANUAL for p
    budget = MANUAL - compute / RATE
    need = (budget - esc_share * MANUAL) / (1 - esc_share) - VERIFY
    return 1 - need / rework


rows = []
base = RATE * MANUAL
for rname, rw in REWORK.items():
    for cname, c in COMPUTE.items():
        cost = RATE * minutes(p_ok, rw) + c
        rows.append({
            "rework": rname, "compute": cname,
            "cost_per_complaint": round(cost, 2),
            "people_only": round(base, 2),
            "saving_per_complaint": round(base - cost, 2),
            "saving_per_year_240k": round((base - cost) * 240000),
            "breakeven_draft_accuracy": "pays at any accuracy" if breakeven(rw, c) <= 0 else round(breakeven(rw, c), 3),
        })

out = os.path.join(HERE, "results/business_case_v2_first100.csv")
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

print(f"escalated share {esc_share:.0%} ({len(esc)}/{n}); label escalations {label_esc}, missed {missed_esc}")
print(f"fraud caught {fraud_hit}/{len(fraud_lab)}")
print(f"drafts fully correct (non-escalated) {p_ok:.1%} [{lo:.1%}, {hi:.1%}]")
print(f"median tokens {tin} in / {tout} out; API cost/complaint ${COMPUTE['frontier API (measured tokens)']:.4f}")
for r in rows:
    print(r)


# ---------- v3 on the fresh 100 (presented configuration, pre-registered test) ----------
from v3 import rules as _rules, combine as _combine
fk = {r["id"]: r for r in csv.DictReader(open(os.path.join(HERE, "data/fresh_100_key.csv")))}
ftxt = {json.loads(l)["id"]: json.loads(l)["narrative"] for l in open(os.path.join(HERE, "data/fresh_100_input.jsonl"))}
fq = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(HERE, "results/fresh_qwen2.5-32b-instruct-fp8.jsonl"))}
fl = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(HERE, "results/fresh_lora_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl"))}
V3 = {i: _rules(_combine(fq[i]["pred"], fl[i]["pred"]), ftxt[i], fq[i]["pred"]["fraud"]) for i in fk}
v3_non = [i for i in fk if V3[i]["escalation"] == "No"]
v3_es = 1 - len(v3_non) / len(fk)
v3_p = sum(all(V3[i][f] == fk[i][f] for f in FIELDS) for i in v3_non) / len(v3_non)
v3_rows = []
for rname, rw in REWORK.items():
    for cname, c in COMPUTE.items():
        cost = RATE * minutes(v3_p, rw, v3_es) + c
        budget = MANUAL - c / RATE
        be = 1 - ((budget - v3_es * MANUAL) / (1 - v3_es) - VERIFY) / rw
        v3_rows.append({"config": "v3 fresh 100", "rework": rname, "compute": cname, "cost_per_complaint": round(cost, 2),
                        "saving_per_complaint": round(base - cost, 2),
                        "breakeven_draft_accuracy": "pays at any accuracy" if be <= 0 else round(be, 3)})
with open(os.path.join(HERE, "results/business_case_v3_fresh.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(v3_rows[0])); w.writeheader(); w.writerows(v3_rows)
print(f"\nv3 fresh: escalated share {v3_es:.0%}, drafts fully correct {v3_p:.1%} ({len(v3_non)} not escalated)")
for r in v3_rows:
    print(r)
