# A7 candidate authority gate

Scope: pure standard-library postprocessor for the seven-field src/prompt.py and
src/parser.py record. Team review required; no shared branch integration.

Run: `python3 -m unittest discover -s candidates/yufei/a7 -v`

Call `assess(result["text"])` after `src.client.chat`. On transport/service failure,
call `assess(None, service_error=True)`. The candidate does not call a model.
The existing parser repairs output and the older contract uses three top-level
keys. Do not translate repaired output into a clean seven-field record or treat
that older contract as compatible. Pass the original raw text to this gate.

Every result has human_review_required=True and may_execute=False. Valid seven-field
objects yield pending_human_confirmation and a suggested route; malformed/legacy
records yield manual_intake, no suggestion and a reason. Model booleans remain in
the untrusted draft for audit only. The UI must label these as draft suggestions.

Proposed integration obligations: validate narrative-only intake separately;
catch call failures; persist case ID, original narrative, raw reply, model/prompt
version, gate reason/policy version and reviewer identity, timestamp and change
reason. Restrict final approval to the reviewer workflow. On persistence failure,
block completion and preserve the case for retry/manual intake. No customer send,
refund, closure or queue-execution interface is implemented here.

Evidence: local boundary tests and offline replay only. No A7 live DGX service,
GPU execution, authentication, persistence or UI enforcement was tested. Historical
DGX examples use a legacy three-key schema and are intentionally rejected. This
is evidence of a contract mismatch, not a model accuracy measurement.
