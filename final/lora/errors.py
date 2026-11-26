"""Where do the base model and the adapter go wrong? Per-product accuracy and the commonest misses.

Usage: python final/lora/errors.py <results.jsonl> [more ...]   (model as is; any Python 3)
"""
import collections, csv, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from common import FIELDS, load_jsonl  # noqa: E402
from score import KEY  # noqa: E402

key = {r["id"]: r for r in csv.DictReader(open(KEY, encoding="utf-8"))}
for path in sys.argv[1:]:
    rows = [r for r in load_jsonl(path) if r["id"] in key]
    print(f"\n=== {Path(path).name} ({len(rows)} cases, model as is)")
    by_prod = collections.defaultdict(list)
    for r in rows:
        by_prod[key[r["id"]]["product"]].append(r)
    print(f"{'true product':45s} n  " + " ".join(f"{f[:8]:>8s}" for f in FIELDS))
    for prod, rs in sorted(by_prod.items(), key=lambda kv: -len(kv[1])):
        acc = [sum((r["pred"].get(f) or "") == key[r["id"]][f] for r in rs) for f in FIELDS]
        print(f"{prod[:45]:45s} {len(rs):2d} " + " ".join(f"{a:>5d}/{len(rs):<2d}" for a in acc))
    for f in ("routing", "next_action", "escalation", "fraud"):
        miss = collections.Counter((key[r["id"]][f], r["pred"].get(f) or "") for r in rows if (r["pred"].get(f) or "") != key[r["id"]][f])
        print(f"  top {f} misses (label -> answer): " + "; ".join(f"{a} -> {b} x{n}" for (a, b), n in miss.most_common(5)))
    esc = [r for r in rows if r["pred"].get("escalation") == "Yes"]
    print(f"  escalated {len(esc)}/{len(rows)}; label escalation=Yes {sum(key[r['id']]['escalation'] == 'Yes' for r in rows)}")
