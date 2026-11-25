"""Build LoRA training data (src/lora/train_lora.py format) from the clean Balanced set.

Usage:
    python3 final/make_sft.py --n 200  --out final/data/sft_smoke.jsonl     (smoke test)
    python3 final/make_sft.py --n 2000 --out final/data/sft_small.jsonl     (small batch)
Each record: {"id", "messages": [system, user], "target": <answer JSON as text>}.
The same prompt as run_model.py, so the adapter learns the exact task the baseline is tested on.
Train cases exclude the 136 held-out cases and every Test_1000 case.
"""
import argparse, csv, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import build_messages  # noqa: E402

SRC = Path(__file__).resolve().parent / "data" / "train_balanced_clean.csv"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261125)
    ap.add_argument("--out", default="final/data/sft_smoke.jsonl")
    ap.add_argument("--src", default=str(SRC), help="training CSV (train_balanced_clean.csv or a smaller cut)")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.src, encoding="utf-8")))
    random.Random(a.seed).shuffle(rows)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows[: a.n]:
            target = {"product": r["product"], "routing": r["routing"], "fraud": r["fraud"],
                      "escalation": r["escalation"], "next_action": r["next_action"],
                      "handoff_note": ""}  # no reference notes exist in the data: the adapter learns the 5 fields
            # "split": "train" is required by src/lora/train_lora.py, which refuses any record without it
            fh.write(json.dumps({"id": r["id"], "split": "train", "messages": build_messages(r["narrative"]),
                                 "target": json.dumps(target, ensure_ascii=False)}, ensure_ascii=False) + "\n")
    print(f"wrote {min(a.n, len(rows))} records to {a.out}")


if __name__ == "__main__":
    main()
