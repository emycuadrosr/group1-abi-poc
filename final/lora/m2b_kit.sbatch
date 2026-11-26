#!/bin/bash
# M2b (Mingyu, ws-lora): the LoRA trial exactly as the corrected kit specifies (team/final-kit 3ceb68c, PROMPTS.md):
# configs/final_lora.json (seed 6, 2 epochs, batch 4 x grad_accum 2, max_len 2560), prompt full-complaint-v1
# WITHOUT the handoff note for training and for both evaluations, the SAME base model with and without the adapter.
# Base model passed with --model (the config holds a placeholder): Qwen/Qwen2.5-7B-Instruct.
# Test input: test_sample_100_input.jsonl, byte-identical to part1 + part2 (sha256 99f6bb08...). One file is used
# because eval_lora.py overwrites its output per tag, so two part runs under one tag would keep only part 2.
# Submit from the work folder:  sbatch final/lora/m2b_kit.sbatch
#SBATCH --job-name=ws-lora-m2b
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=110G
#SBATCH --cpus-per-task=8
#SBATCH --time=05:00:00
#SBATCH --output=logs/m2b_kit_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
set -o pipefail
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
CFG=configs/final_lora.json
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
"$PY" -c "import torch, transformers, peft, accelerate; print('torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__, 'cuda', torch.cuda.is_available())" \
  || { echo "M2B_RESULT=FAIL step=environment"; exit 1; }
echo "== job $SLURM_JOB_ID on $(hostname) $(date -u +%FT%TZ) python=$PY model=$MODEL config=$CFG"
cat BUNDLE_INFO.txt 2>/dev/null | head -3
sha256sum "$CFG" final/common.py final/make_sft.py final/eval_lora.py final/data/test_sample_100_input.jsonl
echo "== 0/5 smoke, 10 steps with $CFG (also checks that batch 4 fits) $(date -u +%T)"
"$PY" final/make_sft.py --n 200 --src final/data/train_smoke_200.csv --out final/data/sft_smoke_kit.jsonl || { echo "M2B_RESULT=FAIL step=make_sft_smoke"; exit 1; }
if ! "$PY" -m src.lora.train_lora --config "$CFG" --train final/data/sft_smoke_kit.jsonl --model "$MODEL" --max-steps 10 --out adapters/kit_smoke; then
  echo "DEVIATION: smoke with batch 4 failed (see above); retrying with batch 1 x grad_accum 8 (same effective batch of 8)"
  "$PY" -c "import json; c=json.load(open('$CFG')); c['train']['batch_size']=1; c['train']['grad_accum']=8; c['deviation']='batch 1 x accum 8: batch 4 failed in smoke test'; json.dump(c, open('configs/final_lora_b1.json','w'), indent=2)"
  CFG=configs/final_lora_b1.json
  "$PY" -m src.lora.train_lora --config "$CFG" --train final/data/sft_smoke_kit.jsonl --model "$MODEL" --max-steps 10 --out adapters/kit_smoke \
    || { echo "M2B_RESULT=FAIL step=smoke (both batch sizes)"; exit 1; }
fi
echo "== 1/5 base model WITHOUT adapter, no-note prompt, 100 cases $(date -u +%T)"
"$PY" final/eval_lora.py --model "$MODEL" --input final/data/test_sample_100_input.jsonl --tag kit_base --max-new-tokens 200 || echo "M2B_STEP base_eval=FAIL"
echo "== 2/5 training data (2,000 cases, no-note prompt) $(date -u +%T)"
"$PY" final/make_sft.py --n 2000 --src final/data/train_small_2000.csv --out final/data/sft_small_kit.jsonl || { echo "M2B_RESULT=FAIL step=make_sft"; exit 1; }
echo "== 3/5 LoRA run with $CFG $(date -u +%T)"
"$PY" -m src.lora.train_lora --config "$CFG" --train final/data/sft_small_kit.jsonl --model "$MODEL" --out adapters/kit_small \
  || { echo "M2B_RESULT=FAIL step=train_lora (see error above)"; exit 1; }
ADAPTER=$(ls -td adapters/kit_small/*/ | head -1)
echo "== 4/5 SAME base model WITH adapter $ADAPTER, 100 cases $(date -u +%T)"
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input final/data/test_sample_100_input.jsonl --tag kit_lora --max-new-tokens 200 \
  || { echo "M2B_RESULT=FAIL step=eval_adapter"; exit 1; }
echo "== 5/5 score $(date -u +%T)"
"$PY" final/score.py final/results/kit_base_*.jsonl final/results/kit_lora_*.jsonl && cp final/results/score_summary.csv final/results/results_lora_kit.csv
echo "M2B_RESULT=OK config=$CFG adapter=$ADAPTER $(date -u +%T)"
