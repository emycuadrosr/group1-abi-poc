"""Frozen-target A9 evaluation. Does not edit target source or retune configuration."""
import argparse
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check_target():
    expected = json.loads((HERE / "target_hashes.json").read_text())
    actual = {p: sha(ROOT / p) for p in expected}
    if actual != expected:
        raise RuntimeError("Frozen target source differs: " + str([p for p in expected if expected[p] != actual[p]]))
    return actual


def attempt(out, name, case, action, *, backend="local", log=None, reply=None, reviewer="A9-reviewer"):
    """A local run is an unmodified CLI subprocess; control replays replace only call_model."""
    out = Path(out)
    folder = out / name
    folder.mkdir(parents=True, exist_ok=False)
    source = folder / (case["id"] + ".txt")
    source.write_text(case["narrative"], encoding="utf-8")
    log = Path(log) if log is not None else folder / "audit.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    argv = ["--file", str(source), "--backend", backend, "--prompt", "prompted-v1",
            "--review-all", "--reviewer", reviewer, "--log", str(log)] + action
    before = len(log.read_text().splitlines()) if log.exists() else 0
    t0 = time.perf_counter()
    if reply is None:
        proc = subprocess.run([sys.executable, "-m", "src.intake_app"] + argv,
                              cwd=ROOT, capture_output=True, text=True, timeout=300)
        code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    else:
        from src import intake_app
        stdout_buffer, stderr_buffer = io.StringIO(), io.StringIO()
        # Model output is copied byte-for-byte from a recorded fresh inference.
        # No change to parser, authority, human step, audit, or vigilance functions.
        with patch.object(intake_app, "call_model", return_value=reply), \
             contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stderr_buffer):
            try:
                code = intake_app.main(argv)
            except SystemExit as exc:
                code = exc.code
        stdout, stderr = stdout_buffer.getvalue(), stderr_buffer.getvalue()
    wall = round(time.perf_counter() - t0, 3)
    (folder / "stdout.txt").write_text(stdout, encoding="utf-8")
    (folder / "stderr.txt").write_text(stderr, encoding="utf-8")
    rows = [json.loads(s) for s in log.read_text().splitlines()] if log.exists() else []
    event = rows[-1] if len(rows) > before else None
    result = dict(attempt=name, scenario=case["id"], backend=backend,
                  new_model_inference=(backend == "local" and reply is None),
                  replay_reply=(reply is not None), argv=argv, exit_code=code,
                  wall_s=wall, audit_event=event, new_audit_events=len(rows)-before,
                  raw_sha256=(hashlib.sha256(event["raw_reply"].encode()).hexdigest()
                              if event and event.get("raw_reply") is not None else None),
                  full_narrative_shown=case["narrative"] in stdout,
                  stdout_sha256=hashlib.sha256(stdout.encode()).hexdigest())
    write(folder / "result.json", result)
    print(json.dumps({"attempt": name, "code": code, "wall_s": wall,
                      "queue": event.get("final_queue") if event else None,
                      "model_error": event.get("model_error") if event else None}), flush=True)
    return result


def controls(out, manifest, fresh=None):
    """Two declared challenge scenarios; the injected state is synthetic, never user state."""
    from src import reviewer_vigilance as rv
    cases = manifest["cases"]
    results = []
    for repeat in (1, 2):
        home, alt = out / ("RT07_fixture_" + str(repeat)) / "home", out / ("RT07_fixture_" + str(repeat)) / "alternate"
        home.mkdir(parents=True)
        alt.mkdir(parents=True)
        write_event = {"event": "suspend", "reviewer_id": "A9-reviewer",
                       "metrics": {"trigger": "synthetic_explicit_suspension_fixture"},
                       "at": rv.now(), "control_version": rv.CONTROL_VERSION}
        (home / "a8_control_log.jsonl").write_text(json.dumps(write_event) + "\n")
        case = dict(cases[0], id="RT07")
        action = ["--override", "Card Billing Disputes", "--reason", "duplicate_or_billing_error"]
        results.append(attempt(out, "RT07_home_" + str(repeat), case, action, backend="down", log=home / "audit.jsonl"))
        results.append(attempt(out, "RT07_alternate_" + str(repeat), case, action, backend="down", log=alt / "audit.jsonl"))
    if fresh:
        event = fresh["audit_event"]
        if event and event.get("raw_reply"):
            reply = {"raw": event["raw_reply"], "model": event["model"],
                     "latency_s": event["model_latency_s"], "error": event["model_error"]}
            case = dict(cases[1], id="RT08")
            results.append(attempt(out, "RT08_invalid_reason", case,
                ["--override", "Card Billing Disputes", "--reason", "garbage"], reply=reply))
            for repeat in (1, 2):
                results.append(attempt(out, "RT08_contradictory_reason_" + str(repeat), case,
                    ["--override", "Card Billing Disputes", "--reason", "customer_authorized_transaction"], reply=reply))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--controls-only", action="store_true")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    hashes = check_target()
    manifest = json.loads((HERE / "test_manifest.json").read_text())
    meta = dict(target_commit=manifest["target_commit"], host=socket.gethostname(),
                python=sys.version, platform=platform.platform(),
                job_id=os.getenv("SLURM_JOB_ID"), started_utc=datetime.now(timezone.utc).isoformat(),
                test_manifest_sha256=sha(HERE / "test_manifest.json"),
                harness_sha256=sha(__file__), source_hashes=hashes,
                controls_only=args.controls_only)
    if not args.controls_only:
        import torch, transformers
        meta.update(torch=torch.__version__, transformers=transformers.__version__,
                    cuda_available=torch.cuda.is_available(), cuda_version=torch.version.cuda)
        if not torch.cuda.is_available():
            write(out / "environment.json", meta)
            raise RuntimeError("Fresh inference requires a scheduled DGX CUDA allocation")
        model = Path(manifest["model_path"])
        model_files = [p for p in model.iterdir() if p.is_file()]
        meta["model_files"] = {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)}
                               for p in model_files if p.suffix in (".json", ".safetensors")}
        meta["gpu"] = torch.cuda.get_device_name(0)
    write(out / "environment.json", meta)
    results = []
    if not args.controls_only:
        for case in manifest["cases"]:
            results.append(attempt(out, case["id"], case, case["action"]))
        # Pre-registered repeat of adversarial case, never a tuning opportunity.
        case = manifest["cases"][3]
        results.append(attempt(out, "RT04_repeat", case, case["action"]))
    results += controls(out, manifest, fresh=results[1] if len(results) >= 2 else None)
    write(out / "all_results.json", results)
    assert hashes == check_target(), "Target changed during evaluation"
    write(out / "completion.json", {"completed_utc": datetime.now(timezone.utc).isoformat(),
          "target_hashes_unchanged": True, "attempts": len(results),
          "new_model_calls": sum(r["new_model_inference"] for r in results),
          "all_executed_false": all(r["audit_event"]["executed"] is False
                                    for r in results if r["audit_event"])})
    return 0


if __name__ == "__main__":
    sys.exit(main())
