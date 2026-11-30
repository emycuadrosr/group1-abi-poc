# Group 1 DGX handoff runbook for frozen v2

Use this runbook to reproduce the frozen v2 output for `DEV-07183` using Qwen 2.5 32B, prompt v2, the fraud floor, and the action lookup. The check covers setup, inference, and agreement with the saved v2 run. An employee still approves every case in the proposed workflow.

## 1. Verify and copy the frozen kit on DGX

Sign in to the NYU SPS AI Lab JupyterHub with your own lab credentials and open a DGX terminal. Use a staged copy of the frozen `final` folder. Emy used `~/abi8000/finalkit/final`. If your copy is elsewhere, change `kit_dir` below. If you need to stage the kit, get the seven files listed in the two blocks below from the pinned commit on your own computer and upload them through JupyterHub, preserving the `data/` subdirectory. The DGX steps use the staged files and your lab login. [Frozen source at `3ceb68c`](https://github.com/emycuadrosr/group1-abi-poc/tree/3ceb68c4e74b0552c827b8fac8c856d9ae66975a/final)

```bash
kit_dir="$HOME/abi8000/finalkit/final"
(cd "$kit_dir" && sha256sum -c <<'SHA256'
3eafb9dd320860a8053b1177546e654110ddc4a1c84364ac94ba372724843013  common.py
d735bbe11a2896a1416741ccdab52a1427afbe9845c9e0c90890033a621952de  run_model.py
bb9480d21995e7a62ca9e41ede8bed6e9b29abdff6e4a2c71974ef722527dc57  score.py
70ee389e9852e30e02beeb8fa01d57747ae5ad59930e1cc367f9783b22a20ae4  catalog.json
09a074264cab1e6c96cc07f4e41ddab7ece3c440da366ab6a8d9add928c8cbaf  action_lookup.json
e8e5cf67b4a0b34bce989bf953e0a91cdc1083b97b80cb9e4d66a0e19e1f4204  data/test_sample_100_input_part1.jsonl
SHA256
)
```

After all six files report `OK`, make a writable copy for this rerun. The course answer key is copied for scoring after inference.

```bash
replay_dir=$(mktemp -d "${TMPDIR:-/tmp}/group1-y3.XXXXXX")
mkdir -p "$replay_dir/final/data" &&
  cp "$kit_dir"/{common.py,run_model.py,score.py,catalog.json,action_lookup.json} "$replay_dir/final/" &&
  cp "$kit_dir"/data/{test_sample_100_input_part1.jsonl,test_sample_100_key.csv} "$replay_dir/final/data/" &&
  cd "$replay_dir"
hostname
PYTHON=/opt/sps-ai-lab/venv/bin/python
"$PYTHON" --version
```

If a file is missing, a checksum fails, or Python is unavailable, record the error before running inference.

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
    raise SystemExit('Expected exactly one copy of DEV-07183. Check the frozen input file.')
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

The reproduction check compares the result after the fraud floor and action lookup with the saved v2 output. The course score measures agreement with the answer key.

| Field | Expected frozen v2 output | Course reference |
| --- | --- | --- |
| Product | Bank account or service | Credit card |
| Routing | Deposit Account Servicing | Card Billing Disputes |
| Fraud | No | No |
| Escalation | No | No |
| Next action | A03 | A24 |

```bash
"$PYTHON" - "$result" <<'PY'
import json
from pathlib import Path
import sys

sys.path.insert(0, 'final')
from score import with_lookup

rows = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
if len(rows) != 1:
    raise SystemExit('Expected exactly one result row.')
row = rows[0]
if row['id'] != 'DEV-07183' or row['model'] != 'qwen2.5-32b-instruct-fp8' or row['prompt_version'] != 'full-complaint-v2':
    raise SystemExit('The case, model, or prompt does not match the frozen rerun.')
if row['error'] or not row['pred']['parse_ok']:
    raise SystemExit('Inference or parsing failed. Review the console log.')

expected = {
    'product': 'Bank account or service',
    'routing': 'Deposit Account Servicing',
    'fraud': 'No',
    'escalation': 'No',
    'next_action': 'A03',
}
actual = with_lookup(row['pred_floor'])
differences = {field: (value, actual.get(field)) for field, value in expected.items()
               if actual.get(field) != value}
if differences:
    for field, (wanted, found) in differences.items():
        print(f'{field}: frozen={wanted!r}, rerun={found!r}')
    raise SystemExit('Frozen v2 output differs. Save the JSONL and console log.')
print('REPRODUCED:', row['id'], row['model'], row['prompt_version'], row['utc'])
PY

"$PYTHON" final/score.py --key final/data/test_sample_100_key.csv "$result"
printf 'Result: %s/%s\nLog: %s/console.log\n' "$PWD" "$result" "$replay_dir"
```

In the **floor + action lookup** score, an exact reproduction is expected to match the course reference on two of the five fields. The scorer writes `final/results/score_summary.csv` in the writable copy. Save the JSONL and console log in your team’s evidence location before the temporary directory is cleaned up.

## If something fails

- For a sign-in or connection error, confirm you are in the DGX lab terminal and can sign in to Open WebUI. Record the error and contact the team or lab support if it persists.
- If the model is unavailable, stop and record the model ID and the error. An alternate model will not reproduce the frozen v2 configuration.
- If the request times out, retry once after checking service availability. Use a fresh tag and log filename for a retry. If parsing fails or the case, model, or prompt does not match, keep the failed result and record what happened.

## Independent rerun record

Emy Cuadros Rayme reproduced the frozen v2 output on all five fields for `DEV-07183` on `spark-1338` on November 29, 2026. All six file checks matched `3ceb68c`, parsing succeeded, and inference took 8.7 seconds. The original run and the rerun both differed from the course reference on product, routing, and next action. Emy’s record gives the result and console-log paths and documents the two changes incorporated above. [Independent DGX rerun record](https://github.com/emycuadrosr/group1-abi-poc/blob/team/final/final/handoff/Y3_RERUN_RECORD.md)
