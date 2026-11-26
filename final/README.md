# Group 1 final kit (branch `team/final-kit`)

Shared pieces so the three workstreams run in parallel. Work plan with codes and owners:
Google Doc "Group 1 · Final Project Work Plan (Nov 25 to Dec 2)".

## What is here

| Code | File | What it is |
|---|---|---|
| K1 | `catalog.json`, `common.py` | The output contract: 4 products, 26 routing teams, 28 next actions (A01 = fraud action), the prompt, the parser, the fraud floor |
| K2 | `data/test_sample_100_input.jsonl` (+ `_part1`, `_part2` under 100 KB for JupyterHub), `data/test_sample_100_key.csv` | 100 Test_1000 cases, proportional by product, the 7 cases from dev_sample_81 removed. Disclosed: the sample still holds DEV-06688 (seen in TW6/A6 prompted evaluation), case 1430457 (A5 guard smoke runs) and 7 cases from the old A6 0.5B LoRA training pool; this does not bias the untrained 8B/32B baselines |
| K2 | `data/train_balanced_clean.csv`, `data/train_smoke_200.csv`, `data/train_small_2000.csv` (+ `data/upload/*.partNN`) | Balanced_8000 minus the 34 held-out cases and 2 rows whose narrative duplicates a Test_1000 narrative (7,964 rows) and two smaller cuts for LoRA |
| K3 | `run_model.py` | Runs a DGX model (Open WebUI) on any case file, one case per call, resumable |
| K4 | `score.py` | Same table for every results file: accuracy per field, all 5 correct, fraud and escalation recall |
| K5 | `PROMPTS.md` | One copy-paste prompt per person |
| | `make_sft.py`, `eval_lora.py` | LoRA training data in the `src/lora/train_lora.py` format, and evaluation of a local model or adapter |
| | `data/attack_cases_template.jsonl` | Format for Yufei's attack cases |
| | `data/dev_slice_61_input.jsonl`, `data/dev_slice_61_key.csv` | 61 Test_1000 cases outside the sample, for tuning prompt v2 (never tune on the 100) |
| | `action_lookup.json` | Most common next action per (routing, fraud, escalation) in the TRAINING data; scored as "floor + action lookup" |

## Output contract (every model returns this JSON)

```json
{"product": "...", "routing": "...", "fraud": "Yes|No", "escalation": "Yes|No",
 "next_action": "A01..A28", "handoff_note": "only if escalation is Yes, max 60 words"}
```

The fraud floor (same seven terms as the frozen PoC) can add fraud, never remove it: a keyword hit forces fraud = Yes, escalation = Yes and action A01. `score.py` reports the model as is and with the floor.

## Getting files onto the DGX

JupyterHub refuses uploads over about 100 KB. Small files upload directly. For the big CSVs, upload the parts in `data/upload/` and join them on the DGX:

```
cat train_small_2000.csv.part* > train_small_2000.csv && sha256sum train_small_2000.csv
```

Compare with `data/SHA256SUMS.txt`. If the DGX can reach GitHub, `git pull` on the clone in `~/abi8000/group1-abi-poc` is simpler.

## Honesty rules for every number

- Labels are synthetic course labels. Test_1000 labels come from deterministic rules; Balanced_8000 labels were assigned by models. Results show agreement with those labels, not bank accuracy.
- Report the model as is and with the fraud floor. Never hide a failure.
- Name the commit, branch and model id with every result.
