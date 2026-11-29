# Group 1 DGX handoff runbook

Use this runbook to reproduce one ordinary credit-card billing case with the frozen v2 complaint engine. A teammate other than the author should do the rerun using only this document. This check covers setup, inference, and finding the result. The reference answer is a course label, and an employee still approves every case in the proposed workflow.

## 1. Open the lab terminal and pin the version

Sign in to the NYU SPS AI Lab JupyterHub with your own lab credentials, open the DGX environment, and start a terminal. In that terminal, enter the root of your authorized `group1-abi-poc` checkout. If you do not have a checkout, clone the [team repository](https://github.com/emycuadrosr/group1-abi-poc) using your normal GitHub access first. Enter credentials only at the official sign-in prompt.

Run the following in the checkout. The separate worktree leaves your current branch available and keeps this rerun’s outputs together.

```bash
git fetch origin team/final
git rev-parse --verify '3ceb68c^{commit}'
replay_dir=$(mktemp -d "${TMPDIR:-/tmp}/group1-y3.XXXXXX")
git worktree add --detach "$replay_dir/repo" 3ceb68c
cd "$replay_dir/repo"
git rev-parse --short HEAD
hostname
PYTHON=/opt/sps-ai-lab/venv/bin/python
"$PYTHON" --version
```

Confirm that the commit shown is `3ceb68c`. If the fetch, checkout, or Python check fails, stop and record the error for the team. The version and model are specified in the [v2 freeze record](https://github.com/emycuadrosr/group1-abi-poc/blob/team/final-kit/final/V2_FREEZE.md).

## 2. Run one case

Keep using the same terminal. The first command copies only `DEV-07183` into a temporary input file. Its reference answer stays out of the model input.

```bash
"$PYTHON" - "$replay_dir/case.jsonl" <<'PY'
import json
from pathlib import Path
import sys

source = Path('final/data/test_sample_100_input_part1.jsonl')
cases = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
matches = [case for case in cases if case['id'] == 'DEV-07183']
if len(matches) != 1:
    raise SystemExit('Expected exactly one copy of DEV-07183. Check the frozen commit.')
case = matches[0]
Path(sys.argv[1]).write_text(json.dumps({'id': case['id'], 'narrative': case['narrative']}) + '\n')
PY

model=qwen2.5-32b-instruct-fp8
tag="handoff_$(date -u +%Y%m%dT%H%M%SZ)"
result="final/results/${tag}_${model}.jsonl"
(set -o pipefail; "$PYTHON" -u final/run_model.py \
  --model "$model" --prompt v2 --input "$replay_dir/case.jsonl" \
  --tag "$tag" --limit 1 2>&1 | tee "$replay_dir/console.log")
```

Enter your Open WebUI email and password when the runner prompts for them. The password prompt hides what you type. The terminal should show one case to run, then `DEV-07183` with `parse_ok=True`. The path printed by the runner is the saved JSONL result. The separate console log is `$replay_dir/console.log`.

## 3. Check the result and save the evidence

```bash
"$PYTHON" - "$result" <<'PY'
import json
from pathlib import Path
import sys

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
if len(rows) != 1:
    raise SystemExit('Expected exactly one result row.')
row = rows[0]
if row['id'] != 'DEV-07183' or row['model'] != 'qwen2.5-32b-instruct-fp8' or row['prompt_version'] != 'full-complaint-v2':
    raise SystemExit('The case, model, or prompt does not match the frozen rerun.')
if row['error'] or not row['pred']['parse_ok']:
    raise SystemExit('Inference or parsing failed. Review the console log.')
print('Verified run:', row['id'], row['model'], row['prompt_version'], row['utc'])
PY

"$PYTHON" final/score.py --key final/data/test_sample_100_key.csv "$result"
printf 'Result: %s/%s\nLog: %s/console.log\n' "$PWD" "$result" "$replay_dir"
```

In the scorer, use the **floor + action lookup** row for the frozen configuration. This case’s course reference is Credit card, Card Billing Disputes, fraud `No`, escalation `No`, and action `A24`. If the model returns a different answer, record the mismatch even if the run and handoff worked. The scorer writes `final/results/score_summary.csv` in the isolated checkout. Save the relevant log and result in your team’s approved evidence location before the temporary directory is cleaned up.

## If something fails

- For a sign-in or connection error, confirm you are in the DGX lab terminal and can sign in to Open WebUI. Record the error and contact the team or lab support if it persists.
- If the model is unavailable, stop and record the model ID and the error. An alternate model will not reproduce the frozen v2 configuration.
- If the request times out, retry once after checking service availability. Use a fresh tag and log filename for a retry. If parsing fails or the case, model, or prompt does not match, keep the failed result and record what happened.

## Independent rerun record

Status: **Awaiting independent DGX rerun**.

- Teammate and date:
- DGX host and frozen commit:
- Case ID and result file or evidence link:
- Console log or evidence link:
- Inference and parsing result:
- Match against the course reference:
- Missing or unclear instructions:
