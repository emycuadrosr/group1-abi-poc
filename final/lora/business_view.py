"""LoRA vs the same base model in the terms of the business case (final/business_case draft), with fraud floor.

Usage (any Python 3, repo root):
    python final/lora/business_view.py final/results/kit_base_*.jsonl final/results/kit_lora_*.jsonl [more files]
For each file: cases sent to a person (escalated), escalations missed, fraud missed, and on the cases NOT escalated:
how many drafts have all 5 fields right (with a Wilson 95% interval) and per-field accuracy. Then, for each pair
(first file vs each other file): paired differences on routing and escalation with an exact McNemar test.
Labels are synthetic course labels; n = 100.
"""
import csv, glob, math, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from common import FIELDS, load_jsonl  # noqa: E402
from score import KEY, with_lookup  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n)


key = {r["id"]: r for r in csv.DictReader(open(KEY, encoding="utf-8"))}
LOOKUP = "--lookup" in sys.argv  # floor + action lookup (the frozen engine's variant) instead of floor only
paths = [p for pat in sys.argv[1:] if pat != "--lookup" for p in sorted(glob.glob(pat))]
data = {}
for p in paths:
    rows = {r["id"]: (with_lookup(r["pred_floor"]) if LOOKUP else r["pred_floor"]) for r in load_jsonl(p) if r["id"] in key}
    data[Path(p).name] = rows
    esc = [i for i, q in rows.items() if q.get("escalation") == "Yes"]
    lab_esc = [i for i in rows if key[i]["escalation"] == "Yes"]
    missed_esc = sum(rows[i].get("escalation") != "Yes" for i in lab_esc)
    lab_fr = [i for i in rows if key[i]["fraud"] == "Yes"]
    missed_fr = sum(rows[i].get("fraud") != "Yes" for i in lab_fr)
    rest = [i for i in rows if i not in esc]
    full = sum(all((rows[i].get(f) or "") == key[i][f] for f in FIELDS) for i in rest)
    lo, hi = wilson(full, len(rest))
    acc = {f: round(100 * sum((rows[i].get(f) or "") == key[i][f] for i in rest) / max(1, len(rest))) for f in FIELDS}
    print(f"\n{Path(p).name} ({'floor + action lookup' if LOOKUP else 'with fraud floor'})")
    print(f"  sent to a person (escalated): {len(esc)}/{len(rows)}; escalations missed {missed_esc}/{len(lab_esc)}; fraud missed {missed_fr}/{len(lab_fr)}")
    print(f"  not escalated: {len(rest)}; all 5 right {full}/{len(rest)} = {100 * full / max(1, len(rest)):.0f}% (95% CI {100 * lo:.0f}% to {100 * hi:.0f}%)")
    print("  field accuracy on those: " + ", ".join(f"{f} {v}%" for f, v in acc.items()))
names = list(data)
for other in names[1:]:
    a, b = data[names[0]], data[other]
    ids = sorted(set(a) & set(b))
    print(f"\npaired: {other} vs {names[0]} on {len(ids)} cases ({'floor + action lookup' if LOOKUP else 'with fraud floor'})")
    for f in ("routing", "escalation", "fraud", "next_action", "product"):
        ra = [(a[i].get(f) or "") == key[i][f] for i in ids]
        rb = [(b[i].get(f) or "") == key[i][f] for i in ids]
        gain = sum(y and not x for x, y in zip(ra, rb))
        loss = sum(x and not y for x, y in zip(ra, rb))
        print(f"  {f:12s} {sum(rb) - sum(ra):+d} points (right only with {other[:12]}: {gain}, only with {names[0][:12]}: {loss}; McNemar exact p = {mcnemar_exact(gain, loss):.4f})")
