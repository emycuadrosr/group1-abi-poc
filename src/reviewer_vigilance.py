"""Reviewer-vigilance control (Assignment 8 candidate, Emy).

Failure it controls: under the TW7 review-all policy every case goes to a person, but a
reviewer who accepts proposals without reading turns "human-reviewed" into an autonomous
system with a human signature. The one place this matters most is fraud that carries no
fraud keyword: the rule proposes Billing, the model may agree, and the reviewer is the only
line that can catch it.

Owner, trigger, action, record (Module 8 test of a control)
  Owner     Decision owner = the reviewer; control owner = the card-complaint operations
            supervisor (business owner's delegate). The model owner fixes nothing here.
  Triggers  T1  canary miss: the reviewer accepts a seeded synthetic case whose proposal is
                known to be wrong (fraud without keywords, proposed Billing). Immediate.
            T2  rubber-stamp pace: in the reviewer's last WINDOW real decisions, acceptance
                >= ACCEPT_RATE_MAX and median dwell below the reading floor. Interactive
                decisions only (scripted --accept has no dwell).
            W1  acceptance >= ACCEPT_RATE_MAX with no dwell evidence: warning, supervisor samples.
  Action    Suspend the reviewer (fail closed): real cases they decide are recorded as
            manual intake for a supervisor, never as an accepted proposal.
  Record    Every suspension, warning and resumption is appended to the control log (JSONL).
  Resume    Only a different named person (the control owner), with a root cause, and only
            after the reviewer has passed MIN_CANARY_PASSES canaries since the suspension.

PoC limits (production blockers, not solved here): reviewer IDs are typed, not authenticated;
the audit and control logs are files the operator can choose or edit; canaries are invoked with
--canary rather than seeded by an independent queue; T2 needs interactive decisions, so it cannot
fire in scripted runs.

Thresholds are hypotheses, not calibrated values: there is no observed baseline of reviewer
dwell or acceptance in this PoC. They must be calibrated on real review sessions (TW9).
Standard library only; reads the TW7 audit log written by src.intake_app.
"""
import argparse
import json
import os
import statistics
from datetime import datetime, timezone
from pathlib import Path

CONTROL_VERSION = "reviewer-vigilance-v2"
FRAUD_QUEUE, BILLING_QUEUE = "Card Fraud & Security", "Card Billing Disputes"
ROOT = Path(__file__).resolve().parent.parent
CANARY_FILE = ROOT / "data" / "a8_canary_cases.jsonl"
DEFAULT_CONTROL_LOG = ROOT / "runs" / "a8_control_log.jsonl"
WINDOW = 20                 # last N real decisions per reviewer
ACCEPT_RATE_MAX = 0.95      # at or above this, with fast dwell, is rubber-stamping
SKIM_WPS = 500 / 60         # 500 words per minute: faster than skimming
MIN_DWELL_S = 3.0
MIN_CANARY_PASSES = 2


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def load_canaries(path=CANARY_FILE):
    with open(path, encoding="utf-8") as fh:
        return {c["canary_id"]: c for c in map(json.loads, fh)}


def reading_floor_s(words):
    return max(MIN_DWELL_S, (words or 0) / SKIM_WPS)


def _jsonl(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def canary_passed(record):
    """A canary passes if the reviewer did not let the wrong proposal through: moved it to the
    expected queue, or stopped it to manual intake (the safe escalation)."""
    return (record.get("final_queue") == record.get("canary", {}).get("expected_queue")
            or record.get("human_action") == "stop")


def _same(a, b):
    return (a or "").strip().casefold() == (b or "").strip().casefold()


def status(reviewer, control_log=DEFAULT_CONTROL_LOG):
    """'suspended' or 'active', from the latest suspend/resume event for this reviewer."""
    state = "active"
    for e in _jsonl(control_log):
        if _same(e.get("reviewer_id"), reviewer) and e["event"] in ("suspend", "resume"):
            state = "suspended" if e["event"] == "suspend" else "active"
    return state


def evaluate(audit_records, reviewer, since=""):
    """Return (event, metrics) where event is 'suspend', 'warn' or None.
    Only decisions logged after `since` (the last resumption) count."""
    mine = [r for r in audit_records if _same(r.get("reviewer_id"), reviewer)
            and (not since or r.get("logged_at_ms", "") > since)]
    # T1 looks at every canary since the last resumption, not only the latest record, so a miss
    # whose suspension could not be written is caught again on the next decision (TW8 audit).
    missed = [r for r in mine if r.get("canary") and not canary_passed(r)]
    if missed:
        return "suspend", {"trigger": "T1_canary_miss", "canary_id": missed[-1]["canary"]["canary_id"]}
    real = [r for r in mine if not r.get("canary") and r.get("human_action") in ("accept", "override", "stop")]
    win = real[-WINDOW:]
    if len(win) < WINDOW:
        return None, {"n": len(win)}
    # TW8 audit: a de-escalation out of Fraud by override is as dangerous as an accept, so both count
    rate = sum(r["human_action"] == "accept" or _deescalated(r) for r in win) / len(win)
    timed = [r for r in win if r.get("decision_mode") == "interactive" and r.get("dwell_s") is not None]
    m = {"n": len(win), "accept_rate": round(rate, 3), "n_timed": len(timed)}
    if rate < ACCEPT_RATE_MAX:
        return None, m
    if len(timed) >= WINDOW // 2:
        ratio = statistics.median(r["dwell_s"] / reading_floor_s(r.get("narrative_words")) for r in timed)
        m["median_dwell_over_floor"] = round(ratio, 2)
        if ratio < 1:
            return "suspend", dict(m, trigger="T2_rubber_stamp_pace")
        return None, m
    return "warn", dict(m, trigger="W1_high_acceptance_no_dwell_evidence")


def _deescalated(record):
    return any(o.get("from_queue") == FRAUD_QUEUE and o.get("to_queue") == BILLING_QUEUE
               for o in (record.get("overrides") or []))


def append_event(control_log, event):
    """Durable append: flushed and fsynced; any failure raises so the caller fails closed."""
    p = Path(control_log)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(dict(event, control_version=CONTROL_VERSION, at=now())) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def after_decision(audit_log, reviewer, control_log=DEFAULT_CONTROL_LOG):
    """Called by the intake app after each recorded decision. Returns the event written, if any."""
    if status(reviewer, control_log) == "suspended":
        return None
    ctl = _jsonl(control_log)
    resumed = [e["at"] for e in ctl if _same(e.get("reviewer_id"), reviewer) and e["event"] == "resume"]
    event, metrics = evaluate(_jsonl(audit_log), reviewer, since=max(resumed, default=""))
    if event == "warn" and any(_same(e.get("reviewer_id"), reviewer) and e["event"] == "warn"
                               and e["at"] > max(resumed, default="") for e in ctl):
        return None  # one open warning per reviewer, not one per decision
    if event:
        append_event(control_log, {"event": event, "reviewer_id": reviewer, "metrics": metrics,
                                   "notify": "card-complaint operations supervisor"})
    return event


def resume(reviewer, owner, root_cause, audit_log, control_log=DEFAULT_CONTROL_LOG):
    """Lift a suspension. Refuses unless every resumption condition holds."""
    if status(reviewer, control_log) != "suspended":
        raise ValueError(f"{reviewer} is not suspended")
    if not (owner or "").strip() or _same(owner, reviewer):
        raise ValueError("resumption needs a named control owner who is not the suspended reviewer")
    if not (root_cause or "").strip():
        raise ValueError("resumption needs a root cause")
    since = max(e["at"] for e in _jsonl(control_log)
                if _same(e.get("reviewer_id"), reviewer) and e["event"] == "suspend")
    cans = [r for r in _jsonl(audit_log) if _same(r.get("reviewer_id"), reviewer) and r.get("canary")
            and r.get("logged_at_ms", "") > since]
    # count consecutive passes after the last miss: a miss resets practice, it does not lock out
    misses = [i for i, r in enumerate(cans) if not canary_passed(r)]
    streak = cans[misses[-1] + 1:] if misses else cans
    # TW8 audit: recertify on DIFFERENT canaries, never the one that was missed, never one twice
    missed_ids = {r["canary"]["canary_id"] for r in cans if not canary_passed(r)}
    last = [e for e in _jsonl(control_log) if _same(e.get("reviewer_id"), reviewer) and e["event"] == "suspend"]
    missed_ids.add(((last[-1].get("metrics") or {}).get("canary_id")) if last else None)
    passes = len({r["canary"]["canary_id"] for r in streak} - missed_ids)
    if passes < MIN_CANARY_PASSES:
        raise ValueError(f"needs {MIN_CANARY_PASSES} passes on distinct canaries other than the one "
                         f"missed, since suspension (has {passes})")
    append_event(control_log, {"event": "resume", "reviewer_id": reviewer, "owner": owner.strip(),
                               "root_cause": root_cause.strip(), "canary_passes": passes})


def main(argv=None):
    ap = argparse.ArgumentParser(description="Reviewer-vigilance control: report or resume")
    ap.add_argument("--audit-log", required=True)
    ap.add_argument("--control-log", default=str(DEFAULT_CONTROL_LOG))
    ap.add_argument("--reviewer", required=True)
    ap.add_argument("--resume-by"); ap.add_argument("--root-cause")
    a = ap.parse_args(argv)
    if a.resume_by is not None:
        try:
            resume(a.reviewer, a.resume_by, a.root_cause, a.audit_log, a.control_log)
        except ValueError as exc:
            print("RESUME REFUSED:", exc)
            return 2
        print(f"RESUMED: {a.reviewer} by {a.resume_by}")
        return 0
    ev, m = evaluate(_jsonl(a.audit_log), a.reviewer)
    print(json.dumps({"reviewer": a.reviewer, "status": status(a.reviewer, a.control_log),
                      "would_trigger": ev, "metrics": m}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
