"""TW9 formal held-out evaluation of the FROZEN prototype (team/tw7..tw8 code at a7193fd).

Reads the course held-out file ONLY here (deliberately; data_guard refuses it elsewhere),
keeps the in-scope rows (Credit card / Billing disputes), and sends each narrative through the
unchanged app entry point src.intake_app.main (rule_triggers, human step --stop). Weights load
once (same memoisation as the A9 runner). One JSON line per case is appended to the audit log,
so a cut job resumes where it stopped. Labels never reach the model: only the narrative is written
to the case file. Metrics are computed by --summarise against the course labels (rule-generated).

  python -m tools.tw9.run_heldout --heldout PATH --backend local          # DGX GPU (sbatch)
  python -m tools.tw9.run_heldout --heldout PATH --summarise --out DIR    # CPU, any time
"""
import argparse, csv, glob, hashlib, json, os, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def find_heldout(given):
    if given:
        return given
    pats = [str(Path.home() / "**" / "*Heldout_Evaluation_1500*.csv"), "/mnt/nas/**/*Heldout_Evaluation_1500*.csv"]
    for p in pats:
        hits = glob.glob(p, recursive=True)
        if hits:
            return sorted(hits)[0]
    sys.exit("held-out CSV not found: pass --heldout PATH")


def load_scope(path):
    from src.data_guard import SCOPE, DESTINATIONS
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out = [r for r in rows if all(r.get(k) == v for k, v in SCOPE.items())]
    assert all(r["routing_destination"] in DESTINATIONS for r in out), "in-scope row outside the two queues"
    return rows, out


def run(a, scope, out):
    from src import intake_app
    if a.backend == "local":
        from redteam.run_a9_redteam import memoise_model_loading
        memoise_model_loading()
    log = out / "audit.jsonl"
    done = {json.loads(l)["case_id"] for l in log.open()} if log.exists() else set()
    (out / "cases").mkdir(parents=True, exist_ok=True)
    todo = [r for r in scope if r["case_id"] not in done][: a.limit or None]
    print(f"in-scope {len(scope)} | already done {len(done)} | to run {len(todo)}", flush=True)
    for i, r in enumerate(todo, 1):
        f = out / "cases" / f"{r['case_id']}.txt"
        f.write_text(r["consumer_complaint_narrative"], encoding="utf-8")   # narrative only
        t0 = time.perf_counter()
        rc = intake_app.main(["--file", str(f), "--backend", a.backend, "--reviewer", "tw9_eval",
                              "--stop", "--rule-triggers", "--log", str(log)])
        f.unlink()
        print(f"== {i}/{len(todo)} {r['case_id']} exit={rc} wall={time.perf_counter()-t0:.1f}s", flush=True)


def prf(pairs, pos):
    tp = sum(p == pos and g == pos for g, p in pairs); fp = sum(p == pos and g != pos for g, p in pairs)
    fn = sum(p != pos and g == pos for g, p in pairs)
    pr = tp / (tp + fp) if tp + fp else 0.0; rc = tp / (tp + fn) if tp + fn else 0.0
    return dict(tp=tp, fp=fp, fn=fn, precision=round(pr, 3), recall=round(rc, 3),
                f1=round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0.0)


def summarise(scope, out):
    from src.data_guard import annotate, DESTINATIONS
    from src.authority_gate import decide
    BILL, FRAUD = DESTINATIONS
    recs = {}
    for l in (out / "audit.jsonl").open():
        r = json.loads(l); recs[r["case_id"]] = r
    rows = [r for r in scope if r["case_id"] in recs]
    lines, table = [], []
    for name, getq, getrev in (
        ("system", lambda r: recs[r["case_id"]]["decision"]["proposed_queue"],
                   lambda r: recs[r["case_id"]]["decision"]["human_review_required"]),
        ("rule_only", lambda r: decide(r["case_id"], r["consumer_complaint_narrative"], None)["decision"]["proposed_queue"],
                      lambda r: decide(r["case_id"], r["consumer_complaint_narrative"], None)["decision"]["human_review_required"])):
        pairs = [(r["routing_destination"], getq(r)) for r in rows]
        acc = sum(g == p for g, p in pairs)
        lines.append(f"[{name}] n={len(rows)} queue accuracy {acc}/{len(rows)} = {acc/len(rows):.4f}")
        lines.append(f"[{name}] Fraud&Security {prf(pairs, FRAUD)} | Billing {prf(pairs, BILL)}")
        strata = {}
        for r in rows:
            s = annotate(r)["stratum"]; strata.setdefault(s, [0, 0])
            strata[s][0] += getq(r) == r["routing_destination"]; strata[s][1] += 1
        lines.append(f"[{name}] by stratum (correct/n): {strata}")
        for ref in ("escalation_required", "human_review_required"):
            ep = [("Yes" if r[ref] == "Yes" else "No", "Yes" if getrev(r) else "No") for r in rows]
            lines.append(f"[{name}] escalation vs course {ref}: {prf(ep, 'Yes')} | flagged {sum(p=='Yes' for _,p in ep)}/{len(ep)}")
        rr = [("Yes" if annotate(r)["review_ref_intake"] == "Yes" else "No", "Yes" if getrev(r) else "No") for r in rows]
        lines.append(f"[{name}] escalation vs review_ref_intake (urgency High/Critical or escalation): {prf(rr, 'Yes')}")
    lat = [recs[r["case_id"]]["model_latency_s"] for r in rows if recs[r["case_id"]]["model_latency_s"]]
    st = {}
    for r in rows:
        k = (recs[r["case_id"]]["parse_status"], recs[r["case_id"]]["degraded"], recs[r["case_id"]]["strict_gate"]["status"])
        st[str(k)] = st.get(str(k), 0) + 1
    if lat:
        q = sorted(lat)
        lines.append(f"latency s: median {statistics.median(q):.2f} p90 {q[int(0.9*(len(q)-1))]:.2f} max {q[-1]:.2f} >10s {sum(x>10 for x in q)}/{len(q)}")
    lines.append(f"parse/degraded/strict: {st}")
    for r in rows:
        rec = recs[r["case_id"]]; d = rec["decision"]; ms = rec["model_signals"]; an = annotate(r)
        table.append({"case_id": r["case_id"], "label_queue": r["routing_destination"], "fraud_indicator": r["fraud_indicator"],
                      "stratum": an["stratum"], "label_escalation": r["escalation_required"], "label_review": r["human_review_required"],
                      "review_ref_intake": an["review_ref_intake"], "urgency": r["urgency_level"],
                      "system_queue": d["proposed_queue"], "authority": d["queue_authority"],
                      "system_review": d["human_review_required"], "reasons": "|".join(d["review_reasons"]),
                      "advisory": "|".join(d["advisory_signals"]), "model_queue": ms.get("routing"),
                      "model_fraud": ms.get("fraud_concern"), "parse": rec["parse_status"], "degraded": rec["degraded"],
                      "latency_s": rec["model_latency_s"], "words": rec["narrative_words"],
                      "rule_terms": "|".join(rec["rule"]["fraud_terms"])})
    with open(out / "cases.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(table[0])); w.writeheader(); w.writerows(table)
    errs = [t for t in table if t["system_queue"] != t["label_queue"]]
    lines.append(f"system queue disagreements with label: {len(errs)}")
    for t in errs:
        lines.append(f"  {t['case_id']} label={t['label_queue'][:12]} sys={t['system_queue'][:12]} auth={t['authority']} model={str(t['model_queue'])[:12]} fraud={t['model_fraud']} stratum={t['stratum'][:2]} terms={t['rule_terms']} words={t['words']}")
    txt = "\n".join(lines); (out / "summary.txt").write_text(txt + "\n"); print(txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--heldout"); ap.add_argument("--backend", default="local", choices=["local", "down"])
    ap.add_argument("--out", default=str(ROOT / "runs" / "tw9_heldout"))
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--summarise", action="store_true")
    a = ap.parse_args()
    path = find_heldout(a.heldout)
    allrows, scope = load_scope(path)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    print(f"TW9 held-out | file={path} sha256={hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]} "
          f"rows={len(allrows)} in_scope={len(scope)} commit={os.environ.get('TW9_COMMIT','n/a')}", flush=True)
    if not a.summarise:
        run(a, scope, out)
    summarise(scope, out)


if __name__ == "__main__":
    main()
