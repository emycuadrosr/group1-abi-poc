"""Pilot measures from Triage Desk's exported decisions (pilot_decisions.csv).

Usage: python3 final/demo/evaluate_pilot.py pilot_decisions.csv [more.csv ...]
Computes what the export alone can show (measures 1, 2, 3, 7 and 8 of the pilot plan) and checks them against the
targets in final/report/business_case_and_recommendation.md. Measures 4, 5 and 6 (specialist confirmation of
urgency, missed fraud, extra fraud flags confirmed) need the specialists' and fraud team's later answers, joined
by case id; they are listed as pending. Reference: the employee's final decision, not the course labels.
"""
import csv, statistics, sys
from collections import Counter

FAST = 20          # seconds: an approval faster than this may be approval without reading (rubber-stamping)
FIX_TARGET = 240   # seconds: 4-minute fix, the business case's assumption
CHECK = 180        # seconds: 3-minute check, the instructor's frame

def compute(rows):
    """Pilot measures as a dict (used by the CLI below and by the Triage Desk pilot report)."""
    yes = lambda v: str(v).strip().lower() in ("true", "1", "yes")
    secs = lambda rs: [float(r["review_seconds"]) for r in rs]
    med = lambda xs: statistics.median(xs) if xs else None
    n = len(rows)
    manual = [r for r in rows if yes(r.get("manual"))]
    eng = [r for r in rows if not yes(r.get("manual"))]
    drafts = [r for r in eng if r["escalation"] == "No"]
    clean = [r for r in drafts if not r["fields_changed"].strip()]
    corr = [r for r in drafts if r["fields_changed"].strip()]
    edited = [r for r in eng if r["fields_changed"].strip()]
    fast = [r for r in eng if r["decision"].startswith("Approved") and float(r["review_seconds"]) < FAST]
    esc = [r for r in rows if r["escalation"] == "Yes" or r["decision"] == "Sent to specialist"]
    m_clean, m_corr = med(secs(clean)), med(secs(corr))
    return {"n": n, "engine": len(eng), "manual": len(manual),
            "drafts": len(drafts), "drafts_clean": len(clean), "drafts_clean_rate": len(clean) / len(drafts) if drafts else None,
            "median_as_is_s": m_clean, "median_corrected_s": m_corr, "median_all_s": med(secs(eng)),
            "fields": Counter(f for r in edited for f in r["fields_changed"].split()).most_common(),
            "edited": len(edited), "manual_rate": len(manual) / n if n else None,
            "fast": len(fast), "escalated": len(esc),
            "targets": {"drafts_clean_rate": .37, "median_corrected_s": FIX_TARGET, "manual_rate": .05}}


if __name__ == "__main__":
    rows = [r for p in sys.argv[1:] for r in csv.DictReader(open(p, encoding="utf-8"))]
    if not rows:
        sys.exit("Usage: python3 final/demo/evaluate_pilot.py pilot_decisions.csv")
    yes = lambda v: str(v).strip().lower() in ("true", "1", "yes")
    n = len(rows)
    manual = [r for r in rows if yes(r.get("manual"))]
    eng = [r for r in rows if not yes(r.get("manual"))]
    drafts = [r for r in eng if r["escalation"] == "No"]
    clean = [r for r in drafts if not r["fields_changed"].strip()]
    edited = [r for r in eng if r["fields_changed"].strip()]
    secs = lambda rs: [float(r["review_seconds"]) for r in rs]
    med = lambda xs: statistics.median(xs) if xs else None
    fmt = lambda s: "n/a" if s is None else f"{s:.0f} s ({s/60:.1f} min)"
    fields = Counter(f for r in edited for f in r["fields_changed"].split())
    fast = [r for r in eng if r["decision"].startswith("Approved") and float(r["review_seconds"]) < FAST]
    esc = [r for r in rows if r["escalation"] == "Yes" or r["decision"] == "Sent to specialist"]


    def check(ok):
        return "meets target" if ok else "misses target"


    p1 = len(clean) / len(drafts) if drafts else None
    m_clean, m_edit = med(secs(clean)), med(secs([r for r in drafts if r["fields_changed"].strip()]))
    print(f"Pilot measures from {n} reviewed complaints ({len(eng)} with an engine suggestion, {len(manual)} manual review)\n")
    print("1. Drafts accepted without changes (not escalated): " + ("n/a" if p1 is None else f"{len(clean)}/{len(drafts)} = {p1:.0%}  target 37% or more: {check(p1 >= .37)}"))
    print(f"2. Median review time: accepted as is {fmt(m_clean)}; with corrections {fmt(m_edit)}; all {fmt(med(secs(eng)))}")
    if m_edit is not None:
        print(f"   Correction time target 4 min or less: {check(m_edit <= FIX_TARGET)}. Check-time frame 3 min: {check((m_clean or 0) <= CHECK)}.")
    print("3. Fields corrected most: " + (", ".join(f"{f} {c}" for f, c in fields.most_common()) if fields else "none"))
    print(f"   Share of suggestions with at least one correction: {len(edited)}/{len(eng)}" + (f" = {len(edited)/len(eng):.0%}" if eng else ""))
    print(f"7. Manual review (engine unavailable): {len(manual)}/{n} = {len(manual)/n:.0%}  proposed target under 5%: {check(len(manual)/n < .05)}")
    print(f"8. Approvals faster than {FAST} s (possible approval without reading): {len(fast)}/{len(eng)}" + (f" = {len(fast)/len(eng):.0%}" if eng else ""))
    print(f"   Sent to a specialist: {len(esc)}/{n} = {len(esc)/n:.0%} (measure 4 needs the specialists to confirm which were truly urgent)")
    print("\nPending, from later answers joined by case id: 4 specialist load against confirmed urgency (target 1.5x or less),")
    print("5 fraud missed (target zero), 6 model-only fraud flags confirmed by the fraud team (more than half).")
    print("Baseline still needed: the same staff's time on complaints handled without the engine (shadow mode).")
