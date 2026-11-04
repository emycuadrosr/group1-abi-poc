# A8 candidate audit completion boundary

Owner and author: Yufei Cai. Proposed for Team Exercise 8; not merged into the
team integration branch or main. Base: `team/tw7-integrated` at
`e50cff321ebdb4b01fb8c8c794caabb4ae5531ca`.

Selected failure: a complaint decision is reported recorded after a buffered
write, but an interrupted or failed persistence step leaves no reliable record
for reconstructing the human decision and recovering affected complaints.
TW7 already blocks ordinary write errors; A8 adds explicit persistence checks.
The PoC has no real routing, customer messaging, refund or closure side effects.
Customer harm is a prospective integration consequence, not an observed event.

`src/intake_app.py` delegates its audit writer to `durable_audit.py`. After a
cooperating-writer lock, the control completes short writes, requests file and
directory fsync, and only then lets the app report completion. An incomplete
prior line, missing decision context, prohibited executed=true or storage error
blocks completion. The log directory must already exist. Failure messages admit
that an event may already exist, so an operator must reconcile before retrying.

## Reproduce

Run from the repository root, Python 3.9+ on POSIX (macOS/Linux):

```bash
python -m unittest discover -s candidates/yufei/a8 -v
python -m unittest discover -s tests -t .
python -m unittest discover -s candidates/yufei/a7 -v
```

The negative-control test uses the exact old flush-only behavior. A mocked fsync
error is never checked by that writer (return 0 / RECORDED), while the new writer
checks it and the app returns 3 without RECORDED. This is fault injection, not a
physical power-loss experiment and not evidence that old logs were actually lost.

DGX GPU check (approved Llama 3.1 8B, prompted-v1, existing team local backend):

```bash
python -m candidates.yufei.a8.dgx_verify /absolute/new/evidence/directory
```

This runs one fresh local-model app path. File/directory sync error checks then
reuse that fresh reply unchanged and inject a storage error; they do not claim
to cause a real disk failure or model outage. `dgx_verification.json` records
host, job, source hashes and each result. Test reviewer ID is a synthetic test
label, not authenticated approval by a bank employee.

## Suspension and recovery proposal

One persistence error or incomplete line is enough to stop this processing path.
No silent fallback file and no automatic retry. The operator preserves the
suspect log, holds the case for manual intake, and notifies the integration
owner. Proposed workshop allocation: Yufei maintains this control; Emy approves
workflow integration and pauses/resumes the shared path. Both assignments need
explicit workshop acceptance. A second team member checks the fix and evidence.
Reconcile case IDs against the source intake list since the last verified event;
confirm uncertain decisions with the reviewer, prevent duplicate processing,
then rerun normal and failure paths on DGX before signed resumption.

## Limits and production obligations

File/directory fsync is an OS request, not proof of NAS/controller durability.
The writer assumes a trusted directory, a single host and cooperating processes.
It detects a non-newline tail, not all valid-looking corruption or deliberate
tampering. No immutable storage, real identity/entitlements, durable global
suspension latch, automated alert, transaction/outbox, idempotent dispatch,
backup recovery, privacy redaction or retention policy is implemented here.
No concurrent multi-host, crash/power-cut or actual customer-impact test is claimed.
Real-data use remains blocked pending privacy and operational approval.

## Verification sources

Course Module 8, slides 7-8 and 14-15: owner/trigger/action/record, decision rights,
suspension and production boundaries. NIST AI RMF Playbook MANAGE 2.4 and 4.1:
assigned stopping responsibilities and post-deployment response/recovery.
Python 3.12 `os.fsync` and Linux fsync(2): persistence request and directory entry
sync. These sources support the design; they do not certify this implementation.

- https://airc.nist.gov/airmf-resources/playbook/manage/
- https://docs.python.org/3.12/library/os.html#os.fsync
- https://man7.org/linux/man-pages/man2/fsync.2.html

AI assisted threat-model critique, code, fault cases, evidence organization and
drafting. Consequential claims are bounded by source inspection and reproducible
tests, with fault injection and real inference labeled separately.
