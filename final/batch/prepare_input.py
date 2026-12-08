"""Turn the instructor's complaint file (CSV or Excel) into the engine's input format.

Usage (from the repo folder):  python3 final/batch/prepare_input.py <file.csv|file.xlsx|file.jsonl> [--key key.csv] [--out final/batch/work]
--key: a separate answer key (id, product, routing, fraud, escalation, next_action), copied as batch_key.csv for scoring.
Writes <out>/batch_input.jsonl (id + narrative only, what the models see) and, if the file has label
columns, <out>/batch_key.csv (product, routing, fraud, escalation, next_action) for scoring.
ID column: the first of course_record_id, complaint_id, id, case_id, ID; otherwise row numbers.
Narrative column: the first of consumer_complaint_narrative, narrative, complaint, text, Complaint.
"""
import argparse, csv, json, os, sys

ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("--out", default="final/batch/work"); ap.add_argument("--key")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
if a.src.lower().endswith((".xlsx", ".xls")):
    import openpyxl
    ws = openpyxl.load_workbook(a.src, read_only=True, data_only=True).active
    it = ws.iter_rows(values_only=True); head = [str(h or "").strip() for h in next(it)]
    rows = [{head[i]: ("" if v is None else str(v)) for i, v in enumerate(r) if i < len(head)} for r in it]
elif a.src.lower().endswith(".jsonl"):
    rows = [{k: ("" if v is None else str(v)) for k, v in json.loads(l).items()} for l in open(a.src, encoding="utf-8") if l.strip()]
    head = list(rows[0].keys()) if rows else []
else:
    rows = list(csv.DictReader(open(a.src, encoding="utf-8-sig", newline="")))
    head = list(rows[0].keys()) if rows else []
pick = lambda names: next((h for n in names for h in head if h.strip().lower() == n.lower()), None)
idc = pick(["course_record_id", "complaint_id", "id", "case_id"])
txc = pick(["consumer_complaint_narrative", "narrative", "complaint", "text", "complaint_text"])
if not txc:
    sys.exit(f"No narrative column found. Columns: {head}")
cat = json.load(open(os.path.join(os.path.dirname(__file__), "..", "catalog.json")))
code = {v: k for k, v in cat["next_actions"].items()}
lab = {"product": pick(["product"]), "routing": pick(["routing_destination", "routing"]), "fraud": pick(["fraud_indicator", "fraud"]),
       "escalation": pick(["escalation_required", "escalation"]), "next_action": pick(["recommended_next_action", "next_action"])}
n = 0
with open(os.path.join(a.out, "batch_input.jsonl"), "w", encoding="utf-8") as f:
    for k, r in enumerate(rows, 1):
        t = (r.get(txc) or "").strip()
        if not t:
            continue
        f.write(json.dumps({"id": (r.get(idc) or "").strip() if idc else f"ROW-{k:04d}", "narrative": t}, ensure_ascii=False) + "\n"); n += 1
if a.key:
    import shutil; shutil.copyfile(a.key, os.path.join(a.out, "batch_key.csv"))
    print(f"answer key copied from {a.key}: wrote batch_key.csv for scoring")
elif all(lab.values()):
    with open(os.path.join(a.out, "batch_key.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["id", "product", "routing", "fraud", "escalation", "next_action"])
        for k, r in enumerate(rows, 1):
            if not (r.get(txc) or "").strip():
                continue
            act = r[lab["next_action"]].strip()
            w.writerow([(r.get(idc) or "").strip() if idc else f"ROW-{k:04d}", r[lab["product"]].strip(), r[lab["routing"]].strip(),
                        r[lab["fraud"]].strip(), r[lab["escalation"]].strip(), code.get(act, act)])
    print("labels found: wrote batch_key.csv for scoring")
else:
    print("no label columns: predictions only")
print(f"{n} complaints -> {a.out}/batch_input.jsonl (id column: {idc or 'row numbers'}, narrative column: {txc})")
