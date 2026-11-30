"""Check a v3 rerun of one case against the frozen fresh run (RUNBOOK_v3.md, step 5).

Usage, from the folder that holds final/:
    python final/handoff/v3_one_case/check_v3_case.py --lora final/results/runbook_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl \
        --qwen final/results/runbook_qwen2.5-32b-instruct-fp8.jsonl
Without --qwen the frozen 32B answer stored in expected_DEV-06938.json is used, so the LoRA part can be checked alone.
Prints each part's answer next to the frozen one and the combined v3 answer (final/v3.py rules and combine, unchanged).
Exit code 0 = v3 answer identical to the frozen run on all 5 fields; 1 = any difference (the details say where).
"""
import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "final"))
from v3 import combine, rules  # noqa: E402

HERE = Path(__file__).resolve().parent
FIELDS = ("product", "routing", "fraud", "escalation", "next_action")


def one_row(path, case_id):
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r.get("id") == case_id]
    if len(rows) != 1:
        sys.exit(f"{path}: expected exactly one row for {case_id}, found {len(rows)}")
    return rows[0]


def compare(label, got, want, fields=FIELDS):
    diffs = [f for f in fields if got.get(f) != want.get(f)]
    for f in fields:
        mark = "same" if f not in diffs else "DIFFERENT"
        print(f"  {label:5s} {f:12s} rerun: {str(got.get(f)):28s} frozen: {str(want.get(f)):28s} {mark}")
    return diffs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lora", required=True)
    ap.add_argument("--qwen")
    ap.add_argument("--expected", default=str(HERE / "expected_DEV-06938.json"))
    ap.add_argument("--case", default=str(HERE / "case_DEV-06938_input.jsonl"))
    a = ap.parse_args()
    exp = json.loads(Path(a.expected).read_text(encoding="utf-8"))
    cid = exp["case_id"]
    case = one_row(a.case, cid)
    if hashlib.sha256(case["narrative"].encode("utf-8")).hexdigest() != exp["narrative_sha256"]:
        sys.exit("The case text is not the frozen one (sha256 differs). Use the file from the handoff folder.")
    problems = []
    lr = one_row(a.lora, cid)
    print(f"LoRA row: model {lr['model']}, prompt {lr['prompt_version']}, parse_ok {lr['pred']['parse_ok']}, {lr['latency_s']} s")
    if not lr["model"].endswith("+20261126T212833Z") or lr["prompt_version"] != "full-complaint-v1" or not lr["pred"]["parse_ok"]:
        problems.append("LoRA row: adapter, prompt or parsing does not match the frozen run")
    problems += [f"LoRA {f}" for f in compare("LoRA", lr["pred"], exp["lora_pred"])]
    if a.qwen:
        qr = one_row(a.qwen, cid)
        print(f"32B row: model {qr['model']}, prompt {qr['prompt_version']}, parse_ok {qr['pred']['parse_ok']}, {qr['latency_s']} s")
        if qr["model"] != "qwen2.5-32b-instruct-fp8" or qr["prompt_version"] != "full-complaint-v2" or not qr["pred"]["parse_ok"]:
            problems.append("32B row: model, prompt or parsing does not match the frozen run")
        q = qr["pred"]
    else:
        print("32B row: not given, using the frozen 32B answer from the expected file (checks the LoRA part only)")
        q = dict(exp["qwen_pred"])
    problems += [f"32B {f}" for f in compare("32B", q, exp["qwen_pred"])]
    v3 = rules(combine(q, lr["pred"]), case["narrative"], q["fraud"])
    print("v3 answer (LoRA: product, routing, action; 32B: fraud, escalation, note; then the rules):")
    problems += [f"v3 {f}" for f in compare("v3", v3, exp["v3_answer"])]
    print(f"  rules fired: rerun {v3['rules_fired']} frozen {exp['v3_answer']['rules_fired']}")
    same_note = v3["handoff_note"].strip() == exp["v3_answer"]["handoff_note"].strip()
    print(f"  handoff note: {'identical' if same_note else 'present but worded differently' if v3['handoff_note'].strip() else 'MISSING'}")
    print(f"  note text: {v3['handoff_note']}")
    if not v3["handoff_note"].strip():
        problems.append("v3 handoff note missing")
    v3_diffs = [p for p in problems if p.startswith("v3 ")]
    print("\nRESULT:", "REPRODUCED - v3 answer identical to the frozen fresh run on all 5 fields" if not v3_diffs
          else "DIFFERENT - " + ", ".join(v3_diffs))
    if problems and not v3_diffs:
        print("Notes:", "; ".join(problems))
    sys.exit(1 if v3_diffs else 0)


if __name__ == "__main__":
    main()
