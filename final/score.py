"""Score any results file from run_model.py or eval_lora.py against the answer key.

Usage (any Python 3, no packages needed):
    python3 final/score.py final/results/baseline_llama-3.1-8b-instruct.jsonl [more files ...]
    python3 final/score.py --key final/data/dev_slice_61_key.csv final/results/dev_*.jsonl   (dev slice)
Prints one table per file (model as is, with the fraud floor, and floor + action lookup) and writes
final/results/score_summary.csv. Labels are synthetic course labels, not bank decisions.
"""
import csv, json, statistics, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ACTIONS, FIELDS, PRODUCTS, ROUTES, load_jsonl  # noqa: E402

KEY = Path(__file__).resolve().parent / "data" / "test_sample_100_key.csv"
LOOKUP = json.loads((Path(__file__).resolve().parent / "action_lookup.json").read_text(encoding="utf-8"))


def with_lookup(p):
    """Floor + deterministic action: the most common action for (routing, fraud, escalation) in TRAINING data only."""
    q = dict(p)
    k3 = f"{q.get('routing')}|{q.get('fraud')}|{q.get('escalation')}"
    q["next_action"] = LOOKUP["by_routing_fraud_escalation"].get(
        k3, LOOKUP["by_fraud_escalation"].get(f"{q.get('fraud')}|{q.get('escalation')}", q.get("next_action")))
    return q


def score(rows, key, which):
    n = len(rows)
    res = {"cases": n, "parse_ok": sum(r["pred"]["parse_ok"] for r in rows)}
    ok = lambda p: p.get("product") in PRODUCTS and p.get("routing") in ROUTES and p.get("next_action") in ACTIONS \
        and p.get("fraud") in ("Yes", "No") and p.get("escalation") in ("Yes", "No")
    res["valid_in_catalog"] = sum(ok(r[which]) for r in rows)
    for f in FIELDS:
        res[f] = sum((r[which].get(f) or "") == key[r["id"]][f] for r in rows)
    res["all_5_correct"] = sum(all((r[which].get(f) or "") == key[r["id"]][f] for f in FIELDS) for r in rows)
    fr = [r for r in rows if key[r["id"]]["fraud"] == "Yes"]
    res["fraud_recall"] = f"{sum(r[which].get('fraud') == 'Yes' for r in fr)}/{len(fr)}"
    pf = [r for r in rows if r[which].get("fraud") == "Yes"]
    res["fraud_precision"] = f"{sum(key[r['id']]['fraud'] == 'Yes' for r in pf)}/{len(pf)}"
    es = [r for r in rows if key[r["id"]]["escalation"] == "Yes"]
    res["escalation_recall"] = f"{sum(r[which].get('escalation') == 'Yes' for r in es)}/{len(es)}"
    pe = [r for r in rows if r[which].get("escalation") == "Yes"]
    res["escalated_with_note"] = f"{sum(bool(r[which].get('handoff_note')) for r in pe)}/{len(pe)}"
    lat = [r["latency_s"] for r in rows if r.get("latency_s") is not None]
    res["median_latency_s"] = round(statistics.median(lat), 1) if lat else None
    return res


def main(paths, key_path=KEY):
    key = {r["id"]: r for r in csv.DictReader(open(key_path, encoding="utf-8"))}
    summary = []
    for p in paths:
        rows = [r for r in load_jsonl(p) if r["id"] in key]
        for r in rows:
            r["pred_lookup"] = with_lookup(r["pred_floor"])
        if not rows:
            print(f"{p}: no rows match the answer key (attack cases are scored by hand against their expected answers)")
            continue
        for which, label in (("pred", "model as is"), ("pred_floor", "with fraud floor"), ("pred_lookup", "floor + action lookup")):
            s = score(rows, key, which)
            s.update(file=Path(p).name, variant=label, model=rows[0].get("model"))
            summary.append(s)
            n = s["cases"]
            print(f"\n== {Path(p).name} · {label} · {n} cases")
            for f in ("parse_ok", "valid_in_catalog") + FIELDS + ("all_5_correct",):
                print(f"  {f:16s} {s[f]:>4}/{n}  {100 * s[f] / n:5.1f}%")
            for f in ("fraud_recall", "fraud_precision", "escalation_recall", "escalated_with_note", "median_latency_s"):
                print(f"  {f:16s} {s[f]}")
    if summary:
        out = Path("final/results/score_summary.csv"); out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
        print(f"\nSaved {out}. Labels are synthetic course labels, not bank decisions.")


if __name__ == "__main__":
    args = sys.argv[1:]
    key_path = KEY
    if args[:1] == ["--key"]:
        key_path, args = Path(args[1]), args[2:]
    if not args:
        sys.exit(__doc__)
    main(args, key_path)
