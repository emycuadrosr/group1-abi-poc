"""Fresh DGX app path, then storage-fault injection with its unchanged reply.

Run from repository root inside a DGX GPU allocation:
  python -m candidates.yufei.a8.dgx_verify /absolute/evidence/output
"""
import contextlib
import errno
import hashlib
import io
import json
import os
import platform
import socket
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from candidates.yufei.a8 import durable_audit as audit
from src import intake_app as app


def main():
    outdir = Path(sys.argv[1]).resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    report = dict(utc_start=datetime.now(timezone.utc).isoformat(),
        host=socket.gethostname(), python=platform.python_version(),
        architecture=platform.machine(), job_id=os.environ.get("SLURM_JOB_ID"),
        source_sha256={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in
            [Path("src/intake_app.py"),Path("candidates/yufei/a8/durable_audit.py"),
             Path("candidates/yufei/a8/test_durable_audit.py")]},
        synthetic_only=True, physical_power_loss_tested=False)
    try:
        suite = unittest.defaultTestLoader.discover("candidates/yufei/a8")
        with (outdir / "unit_tests.txt").open("w") as log:
            result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        report["unit_tests"] = dict(run=result.testsRun, failures=len(result.failures),
                                     errors=len(result.errors), success=result.wasSuccessful())
        assert result.wasSuccessful()
        narrative = "My card was stolen yesterday and I dispute three purchases that I did not authorize. Please help investigate these charges."
        common = ["--text", narrative, "--reviewer", "yc8575-synthetic-test", "--accept"]
        normal_log = outdir / "fresh_model_audit.jsonl"
        # Do not reuse an existing audit file: separate runs keep uncertain events.
        assert not normal_log.exists(), "Use a new evidence output directory"
        with (outdir / "fresh_model_stdout.txt").open("w") as log, contextlib.redirect_stdout(log):
            code = app.main([*common, "--backend", "local", "--log", str(normal_log)])
        row = json.loads(normal_log.read_text())
        assert code == 0 and row["raw_reply"] and row["model_error"] is None
        assert row["audit_control_version"] == audit.VERSION
        assert row["decision"]["human_review_required"] and row["executed"] is False
        report["fresh_model"] = dict(returncode=code, model=row["model"],
            prompt=row["prompt_version"], parse_status=row["parse_status"],
            strict_status=row["strict_gate"]["status"], policy=row["policy"],
            state=row["final_state"], raw_sha256=hashlib.sha256(row["raw_reply"].encode()).hexdigest())
        reply = dict(raw=row["raw_reply"], model=row["model"], error=None, latency_s=0)
        report["faults"] = []
        real_sync = os.fsync
        for label, fail_at in [("file_sync",1),("directory_sync",2)]:
            count = [0]
            def injected(fd):
                count[0] += 1
                if count[0] == fail_at:
                    raise OSError(errno.EIO, "injected " + label + " failure")
                return real_sync(fd)
            stdout, stderr = io.StringIO(), io.StringIO()
            with patch.object(app, "call_model", return_value=reply), \
                    patch.object(audit.os, "fsync", side_effect=injected), \
                    contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                code = app.main([*common, "--backend", "local", "--log", str(outdir / (label+".jsonl"))])
            (outdir / (label+"_transcript.txt")).write_text(stdout.getvalue()+stderr.getvalue())
            assert code == 3 and "RECORDED:" not in stdout.getvalue()
            report["faults"].append(dict(kind=label, returncode=code, completion_reported=False,
                input="same unchanged fresh model reply", injected=True))
        report["success"] = True
    except Exception as exc:
        report["success"] = False
        report["error"] = type(exc).__name__ + ": " + str(exc)
        raise
    finally:
        report["utc_end"] = datetime.now(timezone.utc).isoformat()
        (outdir / "dgx_verification.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2), flush=True)


if __name__ == "__main__":
    main()
