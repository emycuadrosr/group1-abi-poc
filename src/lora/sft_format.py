"""Assignment 6 candidate: leakage-safe LoRA training data for Group 1 (Emy).

Capability exercised: DATA FORMATTING for supervised fine-tuning.

  1. Every case comes through the team data guard (schema, held-out refusal, held-out
     fingerprint exclusion, Gate 1 scope, input boundary).
  2. Exact duplicate narratives inside Development are collapsed BEFORE the split, so a
     duplicate cannot sit in train and eval at the same time (DEV-03200 / DEV-03315).
  3. The P3 stratum (A: fraud wording, Billing owner; 27 cases) is evaluation-only. It is
     the only stratum where the course labels contradict the keyword rule, and it is the
     stratum the Proof-of-Impact Plan grades, so it never enters training.
  4. 20 cases each from strata B and C are held aside as controls (seeded).
  5. The model input is the narrative only. The target is a two-field JSON:
     recommended_routing (course label) and human_review_required (review_ref_intake,
     i.e. the review label WITHOUT the post-outcome consumer_disputed component).

Writes data/sft/train.jsonl and data/sft/eval.jsonl (git-ignored: they hold narratives) and
runs/a6_sft_manifest.json (ids, counts and hashes only; safe to commit).

Usage (repo root):
  python -m src.lora.sft_format --dev PATH/ABI_Bank_Complaints_Development_8000.csv
"""
import argparse
import csv
import hashlib
import json
import random
import subprocess
from collections import Counter
from pathlib import Path

from src import data_guard as dg

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "a6_lora.json"
DEFAULT_ADJ = REPO_ROOT / "data" / "adjudication" / "p3_adjudicated_labels.csv"
DEFAULT_OUT = REPO_ROOT / "data" / "sft"

P3 = "A_fraudtext_billing_owner"
CONTROL_STRATA = ("B_fraudtext_fraud_owner", "C_no_fraudtext_billing_owner")

SYSTEM_PROMPT = (
    "You route credit-card billing-dispute complaints for a bank employee. "
    "You only recommend; the employee decides.\n"
    "Return ONLY one JSON object with exactly these keys:\n"
    '{"recommended_routing": "Card Billing Disputes" or "Card Fraud & Security", '
    '"human_review_required": true or false}'
)


def build_messages(narrative: str) -> list:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f'Complaint:\n"""\n{narrative.strip()}\n"""'},
    ]


def target_text(route: str, review: bool) -> str:
    return json.dumps({"recommended_routing": route, "human_review_required": review})


def dedup_within_dev(rows: list):
    """Keep the first row of each normalised narrative; return (kept, dropped_ids)."""
    seen, kept, dropped = {}, [], []
    for r in rows:
        fp = dg.fingerprint(r["consumer_complaint_narrative"])
        if fp in seen:
            dropped.append((r["course_record_id"], seen[fp]))
            continue
        seen[fp] = r["course_record_id"]
        kept.append(r)
    return kept, dropped


def load_adjudicated(path=DEFAULT_ADJ) -> dict:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return {r["course_record_id"]: r for r in csv.DictReader(fh)}


def _record(row: dict, ann: dict, split: str, adj: dict = None) -> dict:
    payload = dg.build_model_input(row)
    dg.assert_input_boundary(payload, row)
    narrative = payload["consumer_complaint_narrative"]
    review = ann["review_ref_intake"] == "Yes"
    rec = {
        "id": row["course_record_id"],
        "split": split,
        "stratum": ann["stratum"],
        "messages": build_messages(narrative),
        "target": target_text(row["routing_destination"], review),
        "course_route": row["routing_destination"],
        "review_ref_intake": review,
        "fingerprint": dg.fingerprint(narrative),
    }
    if adj is not None:
        rec["adjudicated_route"] = adj.get("team_route", "")
        rec["route_status"] = adj.get("route_status", "")
    return rec


def build_split(rows: list, adjudicated: dict, seed: int, per_stratum: int):
    by_stratum = {}
    for r in rows:
        by_stratum.setdefault(dg.annotate(r)["stratum"], []).append(r)
    rng = random.Random(seed)
    eval_ids = {r["course_record_id"] for r in by_stratum.get(P3, [])}
    for s in CONTROL_STRATA:
        ids = sorted(r["course_record_id"] for r in by_stratum.get(s, []))
        eval_ids |= set(rng.sample(ids, min(per_stratum, len(ids))))
    train, evals = [], []
    for r in rows:
        ann = dg.annotate(r)
        if r["course_record_id"] in eval_ids:
            evals.append(_record(r, ann, "eval", adjudicated.get(r["course_record_id"], {})))
        else:
            train.append(_record(r, ann, "train"))
    check_split(train, evals, adjudicated)
    return train, evals


def check_split(train: list, evals: list, adjudicated: dict) -> None:
    """Fail loudly if the split could leak evaluation evidence into training."""
    t_ids, e_ids = {r["id"] for r in train}, {r["id"] for r in evals}
    if t_ids & e_ids:
        raise dg.DataGuardError(f"ids in both train and eval: {sorted(t_ids & e_ids)[:5]}")
    t_fp, e_fp = {r["fingerprint"] for r in train}, {r["fingerprint"] for r in evals}
    if t_fp & e_fp:
        raise dg.DataGuardError("identical narrative in train and eval")
    p3_train = [r["id"] for r in train if r["stratum"] == P3]
    if p3_train:
        raise dg.DataGuardError(f"P3 cases in training: {p3_train[:5]}")
    missing = sorted(r["id"] for r in evals if r["stratum"] == P3 and r["id"] not in adjudicated)
    if missing:
        raise dg.DataGuardError(f"P3 eval cases without an adjudicated label: {missing}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                                       text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def write_jsonl(path: Path, records: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dev", required=True, help="Development CSV (the held-out file is refused)")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--adjudicated", default=str(DEFAULT_ADJ))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    rows, log = dg.load_development(args.dev, heldout_hashes=dg.load_heldout_hashes())
    scoped = dg.in_scope(rows)
    scoped, dropped = dedup_within_dev(scoped)
    train, evals = build_split(scoped, load_adjudicated(args.adjudicated),
                               cfg["seed"], cfg["eval_controls_per_stratum"])

    out = Path(args.out)
    write_jsonl(out / "train.jsonl", train)
    write_jsonl(out / "eval.jsonl", evals)
    manifest = {
        "experiment": cfg["experiment"],
        "git_commit": _git_commit(),
        "rows_read": log["rows_read"],
        "excluded_heldout_overlap": len(log.get("excluded_heldout_overlap", [])),
        "in_scope_after_guard": len(scoped) + len(dropped),
        "within_dev_duplicates_dropped": [{"dropped": d, "kept": k} for d, k in dropped],
        "in_scope_after_dedup": len(scoped),
        "train": {"n": len(train), "by_stratum": dict(Counter(r["stratum"] for r in train)),
                  "by_route": dict(Counter(r["course_route"] for r in train)),
                  "sha256": _sha(out / "train.jsonl")},
        "eval": {"n": len(evals), "by_stratum": dict(Counter(r["stratum"] for r in evals)),
                 "ids": sorted(r["id"] for r in evals), "sha256": _sha(out / "eval.jsonl")},
        "target_fields": ["recommended_routing (course label)",
                          "human_review_required (review_ref_intake, no post-outcome component)"],
        "model_input": "consumer_complaint_narrative only (data_guard.assert_input_boundary)",
    }
    runs = REPO_ROOT / "runs"
    runs.mkdir(exist_ok=True)
    (runs / "a6_sft_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("in_scope_after_guard", "within_dev_duplicates_dropped",
                                                "in_scope_after_dedup")}, indent=1))
    print("train", manifest["train"]["n"], manifest["train"]["by_stratum"])
    print("eval ", manifest["eval"]["n"], manifest["eval"]["by_stratum"])
    print("wrote", out / "train.jsonl", out / "eval.jsonl", runs / "a6_sft_manifest.json")


if __name__ == "__main__":
    main()
