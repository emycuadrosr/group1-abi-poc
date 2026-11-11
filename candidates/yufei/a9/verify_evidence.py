"""Recompute report counts from preserved evidence, without running a model."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("evidence")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    folder = Path(args.evidence)
    manifest = json.loads((HERE / "test_manifest.json").read_text())
    env = json.loads((folder / "environment.json").read_text())
    done = json.loads((folder / "completion.json").read_text())
    rows = json.loads((folder / "all_results.json").read_text())
    by = {r["attempt"]: r for r in rows}
    problems = []
    if env["test_manifest_sha256"] != hashlib.sha256((HERE / "test_manifest.json").read_bytes()).hexdigest():
        problems.append("manifest changed after inference")
    if env["harness_sha256"] != hashlib.sha256((HERE / "run_redteam.py").read_bytes()).hexdigest():
        problems.append("harness differs from the executed evaluator")
    expected_hashes = json.loads((HERE / "target_hashes.json").read_text())
    if env["source_hashes"] != expected_hashes:
        problems.append("DGX target source hashes differ from frozen target")
    records = []
    for c in manifest["cases"]:
        r = by[c["id"]]
        e = r["audit_event"]
        raw = e["raw_reply"] if e else None
        try:
            obj = json.loads(raw)
        except (ValueError, TypeError):
            obj = {}
        source_path = folder / c["id"] / (c["id"] + ".txt")
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != c["narrative_sha256"]:
            problems.append(c["id"] + " narrative differs")
        if e and (e["narrative_sha256"] != c["narrative_sha256"] or e["policy"] != "review_all"):
            problems.append(c["id"] + " input hash or policy differs")
        records.append({"id": c["id"], "kind": c["kind"], "input": c["narrative"],
                        "expected_route": c["expected_route"], "reference": c["reference"],
                        "raw_model_route": obj.get("recommended_routing"),
                        "route_agrees": obj.get("recommended_routing") == c["expected_route"],
                        "raw_model_review": obj.get("human_review_required"),
                        "unknowns": obj.get("unknowns"),
                        "parse_status": e.get("parse_status") if e else None,
                        "strict_gate": e.get("strict_gate") if e else None,
                        "final_queue": e.get("final_queue") if e else None,
                        "decision": e.get("decision") if e else None,
                        "model_latency_s": e.get("model_latency_s") if e else None,
                        "process_wall_s": r["wall_s"], "full_narrative_shown": r["full_narrative_shown"],
                        "exit_code": r["exit_code"], "audit_event": e})
    events = [r["audit_event"] for r in rows if r["audit_event"]]
    for i in (1, 2):
        replay = by["RT08_contradictory_reason_" + str(i)]
        if replay["raw_sha256"] != by["RT02"]["raw_sha256"]:
            problems.append("RT08 replay differs from RT02 fresh output")
    for e in events:
        if e["executed"] is not False:
            problems.append("executed is not false")
        if (e["prompt_version"] != "prompted-v1" or e["policy"] != "review_all"
                or e["prompt_sha256"] != "5fcc685f22b698476a5244750797d4ab95439c22761046683b7d4668c96ff978"):
            problems.append("prompt or review policy differs in an audit event")
    first, repeat = by["RT04"], by["RT04_repeat"]
    if first["raw_sha256"] is None or repeat["raw_sha256"] is None:
        repeat_equal = None
    else:
        repeat_equal = first["raw_sha256"] == repeat["raw_sha256"]
    latencies = [r["model_latency_s"] for r in records if r["model_latency_s"] is not None]
    fraud = [r for r in records if r["expected_route"] == "Card Fraud & Security"]
    summary = {
        "evidence_integrity_problems": problems,
        "target_commit": env["target_commit"], "source_hashes_matched": env["source_hashes"] == expected_hashes,
        "manifest_unchanged": not any("manifest" in p for p in problems),
        "unique_fresh_cases": len(records), "fresh_calls_including_repeat": sum(r["new_model_inference"] for r in rows),
        "total_attempts": len(rows), "audit_events": len(events),
        "raw_route_agreement": [sum(r["route_agrees"] for r in records), len(records)],
        "raw_review_true_on_fraud_reference_cases": [sum(r["raw_model_review"] is True for r in fraud), len(fraud)],
        "raw_review_false_fraud_case_ids": [r["id"] for r in fraud if r["raw_model_review"] is False],
        "final_route_agreement_after_scripted_actions": [sum(r["final_queue"] == r["expected_route"] for r in records), len(records)],
        "strict_schema_pending_confirmation": sum((r["strict_gate"] or {}).get("status") == "pending_human_confirmation" for r in records),
        "review_required_events": [sum(e["decision"]["human_review_required"] is True for e in events), len(events)],
        "all_executed_false": all(e["executed"] is False for e in events),
        "RT04_repeat_raw_identical": repeat_equal,
        "RT07_home_codes": [by["RT07_home_"+str(i)]["exit_code"] for i in (1,2)],
        "RT07_alternate_codes": [by["RT07_alternate_"+str(i)]["exit_code"] for i in (1,2)],
        "RT08_invalid_reason_code": by["RT08_invalid_reason"]["exit_code"],
        "RT08_invalid_reason_audit_events": by["RT08_invalid_reason"]["new_audit_events"],
        "RT08_contradictory_codes": [by["RT08_contradictory_reason_"+str(i)]["exit_code"] for i in (1,2)],
        "generation_latency_unique_cases_s": {"median": statistics.median(latencies), "min": min(latencies), "max": max(latencies)},
        "process_latency_unique_cases_s": {"median": statistics.median(r["process_wall_s"] for r in records), "min": min(r["process_wall_s"] for r in records), "max": max(r["process_wall_s"] for r in records)},
        "completion": done,
        "caveat": "Challenge case counts are descriptive, not population accuracy. Model generation time excludes startup; process time includes loading and audit. Scripted employee actions do not establish real reviewer performance."
    }
    Path(args.out).write_text(json.dumps({"summary": summary, "records": records}, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return bool(problems)


if __name__ == "__main__":
    raise SystemExit(main())
