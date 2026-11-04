"""TW7 integrated prototype: complaint intake with human-AI authority (Group 1).

One complaint, end to end:
  narrative --(input boundary)--> model on DGX --(parser)--> authority gate
  --> human decision point --> audit log (JSONL, append-only)

Model backends (choose with --backend):
  webui   DGX model service via Open WebUI (src.client; needs OPENWEBUI_TOKEN in .env)
  local   Llama 3.1 8B on the DGX GPU with Transformers (run inside an sbatch GPU job)
  replay  a saved DGX model reply (for demos and tests; no model call)
  down    simulates a model-service outage (exception path)

Authority (team decision, TW7):
  - The rule-based fraud floor decides the proposed queue; the model can only ADD a case
    to Fraud & Security, never remove one (src.authority_gate).
  - Default policy (team decision, TW7): every case goes to a person (Yufei's A7 policy);
    --rule-triggers runs the recorded dissent option (deterministic triggers only).
  - The employee always makes the final call: accept, override (reason-coded), or stop.
  - Nothing is routed, sent or closed by this program: it records a decision.
  - If the audit record cannot be written, the case is NOT completed (exit code 3).
  - Reviewer vigilance (A8 candidate, src.reviewer_vigilance): seeded canary cases and the
    reviewer's pace are checked after every decision; a suspended reviewer cannot complete a
    real case (it is recorded as manual intake for a supervisor, exit code 4).

Usage (repo root):
  python -m src.intake_app --case-id 1836212 --backend replay --reviewer emy --accept
  python -m src.intake_app --text "I was charged twice..." --backend webui
  python -m src.intake_app --file complaint.txt --backend local --model-path /mnt/nas/models/approved/llama-3.1-8b-instruct
"""
import argparse
import csv
import hashlib
import json
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from src import a6_prompts
from src import reviewer_vigilance as rv
from src.authority_gate import (BILLING, FRAUD, OVERRIDE_REASONS_OUT_OF_FRAUD, SCHEMA_VERSION,
                                apply_override, current_queue, decide)
from src.parser import parse_model_output


def _load_yufei_gate():
    """Yufei's A7 strict gate (candidates/yufei/a7, dfec773): consumes the raw reply unchanged."""
    import importlib.util
    path = Path(__file__).resolve().parent.parent / "candidates" / "yufei" / "a7" / "authority_gate.py"
    spec = importlib.util.spec_from_file_location("yufei_a7_gate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

ROOT = Path(__file__).resolve().parent.parent
APP_VERSION = "tw7-intake-v1"
DEFAULT_LOG = ROOT / "runs" / "tw7_audit_log.jsonl"
SAMPLE = ROOT / "data" / "dev_sample_81.csv"
REPLAY_RUNS = ["runs/20261002T213121Z_baseline.jsonl", "runs/20261002T232853Z_baseline.jsonl"]
REPLAY_PROMPTED = "runs/20261013T122014Z_a6_prompted_eval.jsonl"  # Mingyu, prompted-v1, DGX
DEFAULT_LOCAL_MODEL = "/mnt/nas/models/approved/llama-3.1-8b-instruct"


# ------------------------------------------------------------------ input
def load_case(args):
    if args.canary:
        c = rv.load_canaries()[args.canary]
        # shown with a look-alike number so the reviewer cannot tell a canary from a real case
        return str(1000000 + int(hashlib.sha256(c["canary_id"].encode()).hexdigest(), 16) % 1500000), c["narrative"]
    if args.case_id:
        for r in csv.DictReader(open(SAMPLE, encoding="utf-8-sig")):
            if r["case_id"] == args.case_id:
                return args.case_id, r["consumer_complaint_narrative"]
        raise SystemExit(f"case {args.case_id} not in {SAMPLE.name}")
    if args.file:
        return Path(args.file).stem, Path(args.file).read_text(encoding="utf-8")
    if args.text:
        return "ad-hoc", args.text
    raise SystemExit("give --case-id, --file or --text")


# ------------------------------------------------------------------ model backends
def call_model(backend, narrative, args):
    """Return dict(raw, model, latency_s, error). Never raises: failures become error."""
    messages = a6_prompts.build_messages(args.prompt, narrative)
    t0 = time.perf_counter()
    try:
        if backend == "canary":
            c = rv.load_canaries()[args.canary]
            return dict(raw=json.dumps(c["planted_reply"], indent=2), model="canary:planted",
                        latency_s=0.0, error=None)
        if backend == "down":
            raise ConnectionError("simulated model-service outage (--backend down)")
        if backend == "replay":
            cid = args.case_id
            runs = REPLAY_RUNS if args.prompt == "baseline-v1" else [REPLAY_PROMPTED]
            for p in runs:
                for line in open(ROOT / p, encoding="utf-8"):
                    r = json.loads(line)
                    raw = r.get("raw_text") or r.get("model_text") or r.get("text")
                    if str(r.get("case_id", r.get("id"))) == str(cid) and raw:
                        return dict(raw=raw, model=f"replay:{r.get('model_returned') or r.get('model')}:{p}",
                                    latency_s=r.get("latency_s"), error=None)
            raise LookupError(f"no saved DGX reply for case {cid}")
        if backend == "webui":
            from src.client import chat
            from src.config import load_config
            cfg = load_config()
            cfg["TIMEOUT_S"] = str(args.timeout)
            out = chat(cfg, messages)
            return dict(raw=out["text"], model=f"webui:{out.get('model') or cfg['MODEL_ID']}",
                        latency_s=round(time.perf_counter() - t0, 2), error=None)
        if backend == "local":
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            torch.manual_seed(42)
            tok = AutoTokenizer.from_pretrained(args.model_path, local_files_only=True)
            model = AutoModelForCausalLM.from_pretrained(
                args.model_path, local_files_only=True, dtype=torch.bfloat16,
                attn_implementation="eager").to("cuda:0").eval()
            enc = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                          return_tensors="pt", return_dict=True)
            enc = {k: v.to("cuda:0") for k, v in enc.items()}
            t1 = time.perf_counter()
            with torch.inference_mode():
                gen = model.generate(**enc, do_sample=False, max_new_tokens=600,
                                     pad_token_id=tok.eos_token_id)
            raw = tok.decode(gen[0, enc["input_ids"].shape[1]:], skip_special_tokens=True)
            return dict(raw=raw, model=f"local:{args.model_path}:{torch.cuda.get_device_name(0)}",
                        latency_s=round(time.perf_counter() - t1, 2), error=None)
        raise ValueError(f"unknown backend {backend}")
    except Exception as exc:  # outage, timeout, auth, missing GPU: all degrade, none block
        return dict(raw=None, model=backend, latency_s=round(time.perf_counter() - t0, 2),
                    error=f"{type(exc).__name__}: {exc}"[:300])


# ------------------------------------------------------------------ human decision point
def show(case_id, narrative, d):
    dd, m, rec = d["decision"], d["model"], d.get("draft_record") or {}
    print("\n" + "=" * 72)
    print(f"CASE {case_id}   ({len(narrative.split())} words)")
    print("-" * 72)
    # TW8 audit: the reviewer must see the whole complaint (58 of 81 dev narratives exceed 700 chars)
    print(narrative)
    print("-" * 72)
    if rec:
        print("MODEL DRAFT (advisory):", rec.get("case_summary", ""))
        for f in rec.get("stated_facts") or []:
            print("   fact:   ", f)
        for u in rec.get("unknowns") or []:
            print("   unknown:", u)
    print(f"MODEL STATUS: {m['status']}   model says: {m['routing']}  fraud concern: {m['fraud_concern']}")
    if d["degraded"]:
        print("!! DEGRADED: model unavailable or invalid -> proposal is rule-only")
    print(f"RULE: fraud terms {d['rule']['fraud_terms'] or 'none'}; legal language {d['rule']['legal_language_hit']}")
    print(f"PROPOSED QUEUE: {dd['proposed_queue'] or 'none (manual intake)'}   (authority: {dd['queue_authority']})")
    print(f"STRICT GATE (Yufei): {d['strict_gate']['status']} / {d['strict_gate']['reason']}")
    print(f"HUMAN REVIEW REQUIRED: {dd['human_review_required']}   reasons: {dd['review_reasons'] or '-'}")
    if dd["advisory_signals"]:
        print(f"ADVISORY SIGNALS (not triggers): {dd['advisory_signals']}")
    print("=" * 72)


def human_step(d, args):
    """Return (action, decision, mode). action in accept | override | stop."""
    action, d2 = _human_step(d, args)
    return action, d2, ("scripted" if (args.accept or args.override or args.stop) else "interactive")


def _human_step(d, args):
    if args.accept:
        return "accept", d
    if args.override:
        try:
            return "override", apply_override(d, args.override, args.reviewer, args.reason or "", args.note or "")
        except ValueError as exc:
            print(f"OVERRIDE REFUSED: {exc}. Nothing recorded.", file=sys.stderr)
            raise SystemExit(2)
    if args.stop:
        return "stop", d
    if not sys.stdin.isatty():
        raise SystemExit("no human decision given: use --accept, --override QUEUE --reason CODE, or --stop")
    while True:
        a = input("Decision? [a]ccept / [o]verride / [s]top (manual intake): ").strip().lower()[:1]
        if a == "a":
            return "accept", d
        if a == "s":
            return "stop", d
        if a == "o":
            q = BILLING if current_queue(d) == FRAUD else FRAUD
            print(f"Override to {q}. Reason codes out of Fraud: {', '.join(OVERRIDE_REASONS_OUT_OF_FRAUD)}")
            code = input("reason code: ").strip()
            note = input("note (required for other_documented): ").strip()
            try:
                return "override", apply_override(d, q, args.reviewer, code, note)
            except ValueError as exc:
                print("REFUSED:", exc)


# ------------------------------------------------------------------ audit log
def write_audit(path, record):
    from candidates.yufei.a8.durable_audit import write_audit as durable_write
    durable_write(path, record)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src_ = ap.add_mutually_exclusive_group()
    src_.add_argument("--case-id"); src_.add_argument("--file"); src_.add_argument("--text")
    src_.add_argument("--canary", help="seeded synthetic case (A8 control); forces --backend canary")
    ap.add_argument("--backend", default="webui", choices=["webui", "local", "replay", "down", "canary"])
    ap.add_argument("--prompt", default="prompted-v1", choices=["prompted-v1", "baseline-v1"],
                    help="prompted-v1 = team choice in TW6 (Mingyu's A6); baseline-v1 = A4 prompt")
    ap.add_argument("--model-path", default=DEFAULT_LOCAL_MODEL)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--reviewer", default="")
    act = ap.add_mutually_exclusive_group()
    act.add_argument("--accept", action="store_true")
    act.add_argument("--override", choices=[BILLING, FRAUD])
    act.add_argument("--stop", action="store_true")
    ap.add_argument("--reason"); ap.add_argument("--note")
    pol = ap.add_mutually_exclusive_group()
    pol.add_argument("--review-all", dest="review_all", action="store_true", default=True,
                     help="DEFAULT (team decision, TW7): every case to a person; no route on failure")
    pol.add_argument("--rule-triggers", dest="review_all", action="store_false",
                     help="dissent option (Emy, Mingyu): review only rule-triggered cases")
    ap.add_argument("--log", default=str(DEFAULT_LOG))
    args = ap.parse_args(argv)
    # not a reviewer option: the control log always sits next to the audit log
    args.control_log = str(Path(args.log).parent / "a8_control_log.jsonl")
    if args.canary:
        args.backend = "canary"
    if not args.reviewer.strip():
        raise SystemExit("--reviewer is required: every decision needs a named person")

    case_id, narrative = load_case(args)
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    m = call_model(args.backend, narrative, args)
    parsed = parse_model_output(m["raw"]).as_dict() if m["raw"] is not None else None
    d = decide(case_id, narrative, parsed)
    d["draft_record"] = (parsed or {}).get("record") if not d["degraded"] else None
    # Yufei's strict gate always runs on the raw reply, before any repair, and is logged.
    from dataclasses import asdict
    yg = _load_yufei_gate()
    strict = asdict(yg.assess(m["raw"], service_error=m["error"] is not None))
    strict.pop("draft_record", None)
    d["strict_gate"] = strict
    if args.review_all:  # Yufei's A7 policy as a configuration
        if not d["decision"]["human_review_required"]:
            d["decision"]["human_review_required"] = True
            d["decision"]["review_reasons"].append("policy_review_all")
        if strict["status"] == "manual_intake":  # no suggested route on failure or bad schema
            d["decision"]["proposed_queue"] = None
            d["decision"]["queue_authority"] = f"manual_intake:{strict['reason']}"
            d["draft_record"] = None  # Yufei: a draft the strict gate rejects is not shown

    reviewer = args.reviewer.strip()
    vig_before = rv.status(reviewer, args.control_log)
    show(case_id, narrative, d)
    shown = time.perf_counter()
    if vig_before == "suspended" and not args.canary:
        # fail closed: a suspended reviewer cannot complete a real case
        print(f"!! REVIEWER {reviewer} SUSPENDED by the vigilance control: case goes to manual "
              "intake for a supervisor; no proposal is accepted.", file=sys.stderr)
        action, final, mode = "blocked_reviewer_suspended", d, "blocked"
    else:
        action, final, mode = human_step(d, args)
    dwell = round(time.perf_counter() - shown, 3)

    record = {
        "app_version": APP_VERSION, "gate_version": SCHEMA_VERSION,
        "prompt_version": args.prompt, "prompt_sha256": a6_prompts.prompt_sha256(args.prompt), "policy": "review_all" if args.review_all else "rule_triggers",
        "host": socket.gethostname(), "started_utc": started,
        "logged_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "case_id": case_id, "narrative_sha256": hashlib.sha256(narrative.encode("utf-8")).hexdigest(),
        "backend": args.backend, "model": m["model"], "model_latency_s": m["latency_s"],
        "model_error": m["error"], "raw_reply": m["raw"],
        "parse_status": (parsed or {}).get("parse_status"),
        "decision": final["decision"], "rule": final["rule"], "model_signals": final["model"],
        "degraded": final["degraded"], "overrides": final["overrides"], "strict_gate": final["strict_gate"],
        "human_action": action, "reviewer_id": reviewer,
        "final_queue": None if action in ("stop", "blocked_reviewer_suspended") else current_queue(final),
        "final_state": ("manual_intake_supervisor" if action == "blocked_reviewer_suspended" else
                        "manual_intake" if action == "stop" or current_queue(final) is None
                        else "recorded_for_employee_queue"),
        "executed": False,
        "decision_mode": mode, "dwell_s": dwell if mode == "interactive" else None,
        "narrative_words": len(narrative.split()),
        "logged_at_ms": rv.now(),
        "vigilance": {"control_version": rv.CONTROL_VERSION, "reviewer_status_before": vig_before},
    }
    if args.canary:
        c = rv.load_canaries()[args.canary]
        record["canary"] = {"canary_id": c["canary_id"], "expected_queue": c["expected_queue"]}
        record["final_state"] = "canary_scored_not_routed"  # synthetic: never reaches a work queue
    try:
        write_audit(args.log, record)
    except OSError as exc:
        print(f"AUDIT WRITE FAILED ({exc}); case NOT completed. The log may contain a partial or complete event; suspend this path and reconcile before retrying.", file=sys.stderr)
        return 3
    # a canary must look like any other case on screen; the truth is only in the audit log
    shown_state = "recorded_for_employee_queue" if args.canary and record["final_queue"] else (
        "manual_intake" if args.canary else record["final_state"])
    print(f"\nRECORDED: action={action} final_queue={record['final_queue']} state={shown_state}"
          f" degraded={record['degraded']} -> {args.log}")
    try:
        event = rv.after_decision(args.log, reviewer, args.control_log)
    except OSError as exc:  # TW8: a suspension that cannot be written must not be forgotten
        print(f"!! VIGILANCE CONTROL LOG WRITE FAILED ({exc}); treat {reviewer} as suspended "
              "and reconcile before the next case.", file=sys.stderr)
        return 6
    if event == "suspend":
        print(f"!! VIGILANCE: reviewer {reviewer} SUSPENDED; supervisor notified -> {args.control_log}")
        return 5
    elif event == "warn":
        print(f"!! VIGILANCE: reviewer {reviewer} accepts nearly everything; supervisor to sample cases")
    return 4 if action == "blocked_reviewer_suspended" else 0


if __name__ == "__main__":
    sys.exit(main())
