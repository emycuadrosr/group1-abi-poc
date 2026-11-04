"""A8 candidate: acknowledge a synthetic PoC audit event only after fsync.

POSIX, one host, cooperating writers, pre-existing log directory. This is not
an immutable bank audit service or a guarantee against storage/controller loss.
Never retry automatically after an error: a partial or complete line may exist.
"""
import fcntl
import json
import os
from pathlib import Path

VERSION = "a8-durable-audit-v1"


class AuditBlocked(OSError):
    """Completion must stop; the owner must reconcile the log before retrying."""


def write_audit(path, record):
    if (not isinstance(record, dict)
            or not isinstance(record.get("reviewer_id"), str)
            or not record["reviewer_id"].strip()
            or not record.get("case_id")
            # TW8 integration: Emy's A8 vigilance control records a blocked case (suspended reviewer)
            or record.get("human_action") not in {"accept", "override", "stop", "blocked_reviewer_suspended"}
            or record.get("executed") is not False):
        raise AuditBlocked("missing decision context or prohibited execution")
    event = dict(record, audit_control_version=VERSION)
    try:
        payload = (json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise AuditBlocked("audit event is not valid JSON") from exc
    path = Path(path)
    # Directory provisioning is an operating obligation, not a silent fallback.
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            size = os.lseek(fd, 0, os.SEEK_END)
            if size:
                os.lseek(fd, -1, os.SEEK_END)
                if os.read(fd, 1) != b"\n":
                    raise AuditBlocked("incomplete prior event; reconcile before resuming")
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise AuditBlocked("audit write made no progress")
                view = view[written:]
            os.fsync(fd)
            os.fsync(directory)  # Also request persistence of a newly created name.
        finally:
            os.close(fd)  # Releases the cooperative lock, including on errors.
    finally:
        os.close(directory)
