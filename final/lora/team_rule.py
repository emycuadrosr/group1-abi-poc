"""Apply the team's LoRA rule from configs/final_lora.json (frozen 26 Nov 2026).

Rule: adopt the adapter only if, on test_sample_100, it beats the SAME base model without adapter on routing and
escalation and does not lower fraud recall (with fraud floor). Same prompt (full-complaint-v1 without note).
Usage: python final/lora/team_rule.py --base final/results/kit_base_*.jsonl --lora final/results/kit_lora_*.jsonl
Writes final/results/lora_team_rule.json. Also lists the escalation and fraud cases each model misses.
"""
import argparse, csv, glob, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from common import load_jsonl  # noqa: E402
from score import KEY, score  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True)
ap.add_argument("--lora", required=True)
ap.add_argument("--also", nargs="*", default=[], help="other results files whose misses to compare (e.g. final_v2_*.jsonl)")
a = ap.parse_args()
key = {r["id"]: r for r in csv.DictReader(open(KEY, encoding="utf-8"))}
pick = lambda pat: sorted(glob.glob(pat))[-1]
files = {"base": pick(a.base), "lora": pick(a.lora), **{Path(p).stem: p for pat in a.also for p in sorted(glob.glob(pat))}}
rows = {k: [r for r in load_jsonl(p) if r["id"] in key] for k, p in files.items()}
B, L = score(rows["base"], key, "pred_floor"), score(rows["lora"], key, "pred_floor")
fr = lambda s: int(s.split("/")[0])
checks = {"routing_beats_base": L["routing"] > B["routing"], "escalation_beats_base": L["escalation"] > B["escalation"],
          "fraud_recall_not_lower": fr(L["fraud_recall"]) >= fr(B["fraud_recall"])}
misses = {}
for k, rs in rows.items():
    misses[k] = {"escalation_missed": sorted(r["id"] for r in rs if key[r["id"]]["escalation"] == "Yes" and r["pred_floor"].get("escalation") != "Yes"),
                 "fraud_missed": sorted(r["id"] for r in rs if key[r["id"]]["fraud"] == "Yes" and r["pred_floor"].get("fraud") != "Yes")}
out = {"rule": "configs/final_lora.json decision_rule (with fraud floor)", "base_file": Path(files["base"]).name, "lora_file": Path(files["lora"]).name,
       "base": {f: B[f] for f in ("routing", "escalation", "fraud_recall", "escalation_recall", "all_5_correct")},
       "lora": {f: L[f] for f in ("routing", "escalation", "fraud_recall", "escalation_recall", "all_5_correct")},
       "checks": checks, "adopt": all(checks.values()), "misses": misses,
       "note": "Synthetic course labels, 100 cases; one case = 1 point."}
print(json.dumps({k: out[k] for k in ("base", "lora", "checks", "adopt")}, indent=2))
for k, m in misses.items():
    print(f"{k}: escalation missed {len(m['escalation_missed'])} {m['escalation_missed']}; fraud missed {m['fraud_missed']}")
Path("final/results/lora_team_rule.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
print("wrote final/results/lora_team_rule.json")
