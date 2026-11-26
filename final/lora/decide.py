"""Apply the pre-registered LoRA decision rule (configs/ws_lora.json) to scored results files.

Usage (any Python 3, from the repo root):
    python final/lora/decide.py --lora final/results/lora_*.jsonl \
        --prompting final/results/base_local_*.jsonl [final/results/baseline_*.jsonl ...]
Uses final/score.py's scoring (model as is). Prints the per-field table, R0 and R1, and writes
final/results/lora_decision.json. Labels are synthetic course labels, not bank decisions.
"""
import argparse, csv, glob, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from common import FIELDS, load_jsonl  # noqa: E402
from score import KEY, score  # noqa: E402


def frac(s):
    a, b = s.split("/")
    return int(a) / int(b) if int(b) else 0.0


def load(path, key):
    rows = [r for r in load_jsonl(path) if r["id"] in key]
    return rows, score(rows, key, "pred"), score(rows, key, "pred_floor")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lora", required=True)
    ap.add_argument("--prompting", nargs="+", required=True)
    a = ap.parse_args()
    key = {r["id"]: r for r in csv.DictReader(open(KEY, encoding="utf-8"))}
    lora_path = sorted(glob.glob(a.lora))[-1]
    _, L, Lf = load(lora_path, key)
    prompts = {}
    for pat in a.prompting:
        for p in sorted(glob.glob(pat)):
            rows, s, sf = load(p, key)
            if rows:
                prompts[Path(p).name] = (s, sf)
    cols = ["parse_ok", *FIELDS, "all_5_correct", "fraud_recall", "fraud_precision", "escalation_recall", "escalated_with_note", "median_latency_s"]
    print(f"{'file':55s} " + " ".join(f"{c[:12]:>12s}" for c in cols))
    for name, (s, _) in {**prompts, Path(lora_path).name: (L, Lf)}.items():
        print(f"{name[:55]:55s} " + " ".join(f"{str(s[c]):>12s}" for c in cols))
    # R0: parse
    r0 = L["parse_ok"] >= 95
    # R1: best prompting result = highest all_5_correct, ties broken by fraud recall
    best_name, (B, _) = max(prompts.items(), key=lambda kv: (kv[1][0]["all_5_correct"], frac(kv[1][0]["fraud_recall"])))
    per_field = {f: {"lora": L[f], "best_prompting": B[f], "diff": L[f] - B[f]} for f in FIELDS}
    not_worse = all(v["diff"] >= 0 for v in per_field.values())
    better_one = any(v["diff"] > 0 for v in per_field.values())
    fraud_ok = frac(L["fraud_recall"]) >= frac(B["fraud_recall"])
    r1 = r0 and not_worse and better_one and fraud_ok
    # also against every prompting file, for the report
    vs_each = {}
    for name, (s, _) in prompts.items():
        d = {f: L[f] - s[f] for f in FIELDS}
        vs_each[name] = {"field_diffs": d, "fraud_recall_lora": L["fraud_recall"], "fraud_recall_prompting": s["fraud_recall"],
                         "beats_on_rule": all(x >= 0 for x in d.values()) and any(x > 0 for x in d.values()) and frac(L["fraud_recall"]) >= frac(s["fraud_recall"])}
    out = {"lora_file": Path(lora_path).name, "best_prompting_file": best_name, "R0_parse_ok": L["parse_ok"], "R0_pass": r0,
           "per_field_vs_best": per_field, "fraud_recall": {"lora": L["fraud_recall"], "best_prompting": B["fraud_recall"]},
           "R1_adopt_lora": r1, "vs_each_prompting_file": vs_each,
           "note": "Model as is. Synthetic course labels on 100 cases; one case = 1 point."}
    print("\nR0 parse >= 95/100:", r0, f"({L['parse_ok']}/100)")
    print("best prompting result:", best_name)
    for f, v in per_field.items():
        print(f"  {f:12s} lora {v['lora']:3d}  prompting {v['best_prompting']:3d}  diff {v['diff']:+d}")
    print("  fraud recall lora", L["fraud_recall"], "vs", B["fraud_recall"])
    print("R1 adopt LoRA:", r1)
    Path("final/results").mkdir(parents=True, exist_ok=True)
    Path("final/results/lora_decision.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print("wrote final/results/lora_decision.json")


if __name__ == "__main__":
    main()
