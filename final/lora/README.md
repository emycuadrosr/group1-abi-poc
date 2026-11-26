# LoRA trial (Mingyu, branch `mingyu/ws-lora`)

Question: does a short LoRA run beat prompting on the five contract fields without lowering fraud recall?
The rule was fixed before any test output was read, in `configs/ws_lora.json` (`decision_rule`).
Labels are synthetic course labels: results are agreement with them, not bank accuracy.

## What runs where
| Step | File | Where |
|---|---|---|
| M0 checks, model download | `final/lora/setup.sh` | JupyterHub terminal (spark-1338, no GPU, internet) |
| M1 smoke test | `final/lora/m1_smoke.sbatch` | `sbatch`, spark-4694, 1 GB10 |
| M2 short run and scoring | `final/lora/m2_train_eval.sbatch` | `sbatch`, spark-4694, 1 GB10 |

Work folder on the DGX: `~/ws-lora`. Base model: `Qwen/Qwen2.5-7B-Instruct` (Hugging Face snapshot
`a09a35458c702b33eeacc393d103063234e8bc28`), LoRA r=8, alpha 16, attention projections only, max_len 2560.

## Two fixes to the team kit (only in this branch)
1. `final/make_sft.py` now writes `"split": "train"`. Without it `src/lora/train_lora.py` stops with
   "train file contains non-train records".
2. `final/eval_lora.py` loads the model with `dtype=` and falls back to `torch_dtype=` (same as `train_lora.py`).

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

## M2 result (25-26 Nov 2026): the adapter beats the same model prompted, with one safety cost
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
  Under R1 it passes against this comparator (`final/results/lora_decision.json`).
- R1 is not final: it compares with the best prompting result, and Emy's Llama 8B and Qwen 32B runs (E1, E2) on the
  same 100 cases are not in yet. Rerun `final/lora/decide.py` with their files added.
- Escalation is a trade-off, not a clean win. The prompted model escalates 83 of 100 cases (catches 33 of 35, 50
  false alarms); the adapter escalates 29 (catches 23 of 35, misses 12). Accuracy goes up, recall goes down.
  Missed escalations are the more dangerous error, so this must be reported next to the headline.
- The adapter writes no handoff notes (0 of 29), as expected: the training targets have empty notes.
- Routing (48) and next action (49) are still wrong about half the time. The adapter learned the course labels'
  patterns; whether that transfers to real bank routing cannot be shown with synthetic labels.

Files: `final/results/results_lora.csv` (score.py output from the DGX), `final/results/base_local_*.jsonl`,
`final/results/lora_*.jsonl`, `final/results/lora_decision.json`, `runs/20261125T235804Z_a6_train*.json*`,
`runs/ws_lora/m2_train_eval_job397.log`. Error breakdown: `python final/lora/errors.py <results files>`.
