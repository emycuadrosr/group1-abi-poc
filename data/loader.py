"""Safe development-data loader for the Group 1 PoC (candidate, Assignment 5).

What it guarantees:
  1. Split protection: refuses any file that contains a non-Development row,
     whatever the file is called. The held-out set cannot enter development code.
  2. Scope: keeps only billing-dispute complaints routed to one of our two destinations.
  3. Duplicates: drops repeated narratives (first occurrence kept) and lists what it dropped.
  4. Input/target boundary: model inputs and reference labels come back as separate objects;
     inputs pass through the IO contract allowlist (narrative only).

Standard library only. Usage:
    from data.loader import load_development
    ds = load_development("ABI_Bank_Complaints_Development_8000.csv")
    ds.inputs[0], ds.targets[0], ds.meta[0]
"""
import csv
import hashlib
from dataclasses import dataclass, field

from contract.io_contract import build_model_input, NARRATIVE_FIELD

SPLIT_FIELD = "dataset_split"
ALLOWED_SPLIT = "Development"
SCOPE_ISSUE = "Billing disputes"
DESTINATIONS = {"Card Billing Disputes", "Card Fraud & Security"}

TARGET_FIELDS = ["routing_destination", "human_review_required"]
# Evaluator-only fields: kept for stratified analysis, never given to the model.
META_FIELDS = ["course_record_id", "case_id", "fraud_indicator", "regulatory_indicator",
               "label_status", "special_case_flags", "word_count"]


class SplitViolation(RuntimeError):
    """Raised when a file contains records outside the Development split."""


@dataclass
class Dataset:
    inputs: list
    targets: list
    meta: list
    dropped_duplicates: list = field(default_factory=list)
    out_of_scope: int = 0


def _fingerprint(text: str) -> str:
    norm = " ".join(text.lower().split())
    return hashlib.sha256(norm.encode()).hexdigest()


def load_development(path: str, exclude_case_ids=()) -> Dataset:
    # utf-8-sig: the course CSVs start with a byte-order mark (Excel export).
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    bad = {r.get(SPLIT_FIELD) for r in rows} - {ALLOWED_SPLIT}
    if bad:
        raise SplitViolation(f"File contains non-Development rows {sorted(map(str, bad))}; "
                             "held-out data is reserved for the single post-freeze run (P7).")

    inputs, targets, meta, dropped = [], [], [], []
    seen, out_of_scope, excluded = set(), 0, set(exclude_case_ids)
    for r in rows:
        if r["issue"] != SCOPE_ISSUE or r["routing_destination"] not in DESTINATIONS:
            out_of_scope += 1
            continue
        if r["case_id"] in excluded:
            dropped.append(r["course_record_id"])
            continue
        fp = _fingerprint(r[NARRATIVE_FIELD])
        if fp in seen:
            dropped.append(r["course_record_id"])
            continue
        seen.add(fp)
        inputs.append(build_model_input({NARRATIVE_FIELD: r[NARRATIVE_FIELD]}))
        targets.append({k: r[k] for k in TARGET_FIELDS})
        meta.append({k: r[k] for k in META_FIELDS})
    return Dataset(inputs, targets, meta, dropped, out_of_scope)


def rule_error_subgroup(ds: Dataset) -> list:
    """Indices of the P3 subgroup: fraud wording flagged, reference owner is Billing."""
    return [i for i, (t, m) in enumerate(zip(ds.targets, ds.meta))
            if m["fraud_indicator"] == "Yes" and t["routing_destination"] == "Card Billing Disputes"]
