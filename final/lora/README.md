# LoRA trial (Mingyu, branch `mingyu/ws-lora`)

Question: does a LoRA adapter beat prompting on the contract fields without lowering fraud recall?
Labels are synthetic course labels: results are agreement with them, not bank accuracy.

## Headline (M2b, the run that follows the corrected kit, 26 Nov 2026)
Team rule (`configs/final_lora.json`, frozen 26 Nov): adopt only if the adapter beats the SAME base model without
adapter on routing and escalation and does not lower fraud recall (with fraud floor). **Result: adopt** (all three
checks pass, `final/results/lora_team_rule.json`).

| With fraud floor, 100 test cases | Routing | Escalation | Fraud recall | Escalations missed | All 5 | Sent to a person |
|---|---|---|---|---|---|---|
| Qwen 2.5 7B, no adapter | 28 | 44 | 24/26 | 1/35 | 11 | 89 |
| Qwen 2.5 7B + adapter `kit_small/20261126T212833Z` | **60** | **85** | 24/26 | 11/35 | **43** | 28 |

Paired, same 100 cases: routing +32 (36 cases fixed, 4 broken), escalation +41 (51 fixed, 10 broken), both exact
McNemar p < 0.0001 (`final/lora/business_view.py`). The cost: the adapter escalates 28 cases where the labels
escalate 35, and misses 11 of them. Against the team's frozen engine (Qwen 32B, prompt v2, floor, action lookup;
Emy's `final_v2_*.jsonl`): routing 60 vs 40 (+20, p = 0.0005), escalation 85 vs 79 (+6, not significant),
escalations missed 11 vs 8 (the adapter misses all 8 that v2 misses, plus DEV-00923, DEV-04763, DEV-07233),
fraud missed 2 vs 2 (the same two cases, DEV-00923 and DEV-04828).

What ran where: training and both evaluations on the DGX, spark-4694, one NVIDIA GB10 GPU, local Hugging Face
`Qwen/Qwen2.5-7B-Instruct` (snapshot a09a3545) with transformers 5.17.0, peft 0.21.2, torch 2.13.0+cu130.
Scoring on Mingyu's laptop CPU with `final/score.py` (the DGX job printed the same numbers, `results_lora.csv`).
Jobs: 403 (smoke and base evaluation; its batch-4 training was killed for memory at step 107 of 500) and 404
(training with batch 1 x grad_accum 8, adapter evaluation). Deviation from the kit: micro-batch 1 instead of 4,
recorded in `configs/final_lora_b1.json`; same effective batch (8), steps (500), seed, learning rate, epochs,
LoRA settings, data and prompt. Training: 2,000 cases, 2 epochs, loss 0.51 to 0.05, 66.6 min, peak 34.1 GB,
adapter safetensors sha256 prefix 2f666d0b01a2c411 (weights not committed).

## What runs where
| Step | File | Where |
|---|---|---|
| M0 checks, model download | `final/lora/setup.sh` | JupyterHub terminal (spark-1338, no GPU, internet) |
| M1 smoke test | `final/lora/m1_smoke.sbatch` | `sbatch`, spark-4694, 1 GB10 |
| M2 short run and scoring (old kit, superseded) | `final/lora/m2_train_eval.sbatch` | `sbatch`, spark-4694, 1 GB10 |
| M2b, corrected kit (job 403) | `final/lora/m2b_kit.sbatch` | `sbatch`, spark-4694, 1 GB10 |
| M2b resume after the memory kill (job 404) | `final/lora/m2b_resume.sbatch` | `sbatch`, spark-4694, 1 GB10 |

Work folder on the DGX: `~/ws-lora`. Base model: `Qwen/Qwen2.5-7B-Instruct` (Hugging Face snapshot
`a09a35458c702b33eeacc393d103063234e8bc28`), LoRA r=8, alpha 16, attention projections only, max_len 2560.

## Fixes to the team kit
1. `final/make_sft.py` must write `"split": "train"`, or `src/lora/train_lora.py` stops with "train file contains
   non-train records". Found in M1 (25 Nov); the corrected kit (080642c) now does this, and this branch uses it.
2. `final/eval_lora.py` loads the model with `dtype=` and falls back to `torch_dtype=` (same as `train_lora.py`).
   Only in this branch; behaviour is otherwise the kit's.

Environment note: spark-4694 has no `venv-train`, and `/opt/sps-ai-lab/venv` there lacks `peft` and `accelerate`
(probe job 395). `peft 0.21.2`, `accelerate 1.15.0`, `psutil`, `pyyaml` were installed with `--no-deps` into
`~/ws-lora/pylib` and put on `PYTHONPATH` by the sbatch files. Nothing system-wide was changed.

## M1 result (25 Nov 2026): it trains
DGX job 396, spark-4694, torch 2.13.0+cu130, transformers 5.17.0, peft 0.21.2. 200 cases from
`train_smoke_200.csv`, 10 optimizer steps (8 cases each): loss 0.682 to 0.088 in 89 s, peak GPU memory 33.5 GB,
0 complaints truncated (longest sequence 2,111 tokens). The adapter (`adapters/smoke/20261125T233450Z`, not
committed: weights) loads, and its answers on 3 test cases all parse as JSON. A 10-step run says nothing about
accuracy; it only shows the pipeline works end to end.

Evidence: `runs/ws_lora/m1_smoke_job396.log`, `runs/20261125T233450Z_a6_train.json` (the `a6` in the name comes
from `train_lora.py`), `runs/20261125T233450Z_a6_train_steps.jsonl`, `runs/ws_lora/m0_setup.log`,
`runs/ws_lora/probe_spark4694_job395.log`, `final/results/smoke3_*.jsonl`.

## M2 result with the old kit (25-26 Nov 2026; superseded by M2b, kept as a second run)
Differences from M2b: prompt asked for the handoff note, my own config `configs/ws_lora.json` (1 epoch, seed
20261125), comparator rule in that config. Its scores are in `final/results/results_lora_m2_v1note.csv`.
Two independent runs, same direction: the adapter beats the same base model by a wide margin and misses more
escalations.
DGX job 397, spark-4694. Training: 2,000 cases from `train_small_2000.csv`, 1 epoch = 250 steps, loss 0.667 to
0.065, 2,091 s (35 min), peak 34.5 GB, 0 complaints truncated. Adapter `adapters/small/20261125T235804Z`
(safetensors sha256 prefix affb5aa34b9b93dd; weights not committed). Leak check (`final/lora/leak_check.py`): no
test complaint is in either training file (exact text, normalised text, id or case_id).

Same 100 test cases, same prompt (`full-complaint-v1`), greedy decoding, model as is:

| | parse | product | routing | fraud | escalation | next action | all 5 | fraud recall | escalation recall | escalated with note | median s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen 2.5 7B, prompted | 100 | 82 | 29 | 85 | 48 | 21 | 8 | 16/26 | 33/35 | 83/83 | 6.9 |
| Qwen 2.5 7B + LoRA | 100 | 88 | 48 | 91 | 82 | 49 | 34 | 23/26 | 23/35 | 0/29 | 4.2 |

With the fraud floor: prompted all 5 = 11, fraud recall 24/26; LoRA all 5 = 35, fraud recall 24/26.

What it shows:
- Against the same base model, the adapter is better on all five fields and raises fraud recall (16 to 23 of 26).
  (Superseded: my own rule R1 in `configs/ws_lora.json` is now applied to the M2b adapter against the best prompting
  result, Qwen 32B v1, model as is: it passes on all five fields and fraud recall 21/26 vs 19/26,
  `final/results/lora_decision.json`.)
- Escalation is a trade-off, not a clean win. The prompted model escalates 83 of 100 cases (catches 33 of 35, 50
  false alarms); the adapter escalates 29 (catches 23 of 35, misses 12). Accuracy goes up, recall goes down.
  Missed escalations are the more dangerous error, so this must be reported next to the headline.
- The adapter writes no handoff notes (0 of 29), as expected: the training targets have empty notes.
- Routing (48) and next action (49) are still wrong about half the time. The adapter learned the course labels'
  patterns; whether that transfers to real bank routing cannot be shown with synthetic labels.

Files: `final/results/results_lora_m2_v1note.csv` (score.py output from the DGX), `final/results/base_local_*.jsonl`,
`final/results/lora_*.jsonl`, `final/results/lora_decision.json`, `runs/20261125T235804Z_a6_train*.json*`,
`runs/ws_lora/m2_train_eval_job397.log`. Error breakdown: `python final/lora/errors.py <results files>`.
