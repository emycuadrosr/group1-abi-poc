#!/usr/bin/env bash
# A8 reviewer-vigilance control on the DGX, team app path (src.intake_app).
# The control sits after the model, so the scenario uses saved DGX prompted-v1 replies
# (--backend replay) and planted canary replies; no GPU is needed.
# Run from the repo root on the DGX:  bash tools/a8/run_a8_dgx.sh
set -u
PY=${PY:-/opt/sps-ai-lab/venv-train/bin/python}; [ -x "$PY" ] || PY=python3
OUT=runs/a8_dgx/$(date -u +%Y%m%dT%H%M%SZ); mkdir -p "$OUT"
LOG=$OUT/audit.jsonl; CTL=$OUT/a8_control_log.jsonl
{
echo "host=$(hostname) user=$(whoami) utc=$(date -u +%FT%TZ) python=$($PY -V 2>&1)"
echo "commit=$(git rev-parse --short HEAD 2>/dev/null || cat A8_COMMIT 2>/dev/null)"
echo "== tests"
echo "-- A8 evidence: the four suites on the decision path"
$PY -m unittest tests.test_authority_gate tests.test_parser tests.test_intake_app tests.test_reviewer_vigilance 2>&1 | tail -3
echo "-- reference only: full suite (some older tests need data files not on every DGX copy)"
$PY -m unittest discover -s tests -t . 2>&1 | tail -3
app() { $PY -m src.intake_app --reviewer r_demo --log "$LOG" "$@" >/dev/null 2>&1; echo "exit=$? :: $*"; }
echo "== scenario: rubber-stamp reviewer"
for c in 1487055 1502800 1451462; do app --case-id $c --backend replay --accept; done
app --canary CAN-01 --accept                     # canary miss -> suspend (T1), exit=5
app --case-id 2217258 --backend replay --accept  # expect exit=4, manual intake for supervisor
$PY -m src.reviewer_vigilance --audit-log "$LOG" --control-log "$CTL" --reviewer r_demo --resume-by r_demo --root-cause x; echo "self-resume exit=$?"
$PY -m src.reviewer_vigilance --audit-log "$LOG" --control-log "$CTL" --reviewer r_demo --resume-by supervisor --root-cause "accepted without reading"; echo "resume-before-practice exit=$?"
app --canary CAN-02 --override "Card Fraud & Security" --reason practice
app --canary CAN-03 --override "Card Fraud & Security" --reason practice
$PY -m src.reviewer_vigilance --audit-log "$LOG" --control-log "$CTL" --reviewer r_demo --resume-by supervisor --root-cause "accepted without reading"; echo "resume exit=$?"
app --case-id 2217258 --backend replay --accept  # expect exit=0
echo "== TW8: de-escalation out of Fraud by override (Mingyu's canary case 2121887, evidence past char 700)"
app2() { $PY -m src.intake_app --reviewer r_deesc --log "$LOG" "$@" >/dev/null 2>&1; echo "exit=$? :: $*"; }
app2 --case-id 2121887 --backend replay --override "Card Billing Disputes" --reason junk   # expect exit=2: refused, nothing recorded
app2 --case-id 2121887 --backend replay --override "Card Billing Disputes" --reason customer_authorized_transaction   # expect exit=0: allowed with a listed code, recorded
echo "== audit log (case, action, final_state, status_before)"
$PY -c "import json,sys;[print(r['case_id'],r['human_action'],r['final_state'],r['vigilance']['reviewer_status_before'],('CANARY '+r['canary']['canary_id']) if r.get('canary') else '') for r in map(json.loads,open(sys.argv[1]))]" "$LOG"
echo "== control log"; cat "$CTL"
echo "== sha256"; sha256sum src/reviewer_vigilance.py src/intake_app.py data/a8_canary_cases.jsonl tests/test_reviewer_vigilance.py
} 2>&1 | tee "$OUT/run.txt"
