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

## M2
Job 397: base model prompted locally on the 100 test cases, LoRA on `train_small_2000.csv` (1 epoch, 250 steps),
the adapter on the same 100 cases, then `final/score.py` on both. Result: `final/results/results_lora.csv`.
