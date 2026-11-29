#!/bin/bash
# M2b resume (Mingyu, ws-lora). Job 403 ran the kit config (batch 4 x grad_accum 2) and was killed for memory at
# optimizer step 107 of 500 (smoke peak was already 87.6 GB at 2,069 tokens; the full set reaches ~2,200 tokens).
# Deviation, recorded in configs/final_lora_b1.json: batch 1 x grad_accum 8. Same effective batch (8), same 500
# optimizer steps, same seed, lr, epochs, LoRA settings, data and prompt; only the micro-batch changes (M2 peaked at
# 34.5 GB this way). The base-model results from job 403 (kit_base_*, 100/100 cases) are kept and not rerun.
# Submit from the work folder:  sbatch final/lora/m2b_resume.sbatch
#SBATCH --job-name=ws-lora-m2b2
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=110G
#SBATCH --cpus-per-task=8
#SBATCH --time=04:00:00
#SBATCH --output=logs/m2b_resume_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
set -o pipefail
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
echo "== job $SLURM_JOB_ID on $(hostname) $(date -u +%FT%TZ) python=$PY model=$MODEL"
"$PY" -c "import json; c=json.load(open('configs/final_lora.json')); c['train']['batch_size']=1; c['train']['grad_accum']=8; c['deviation']='batch 1 x grad_accum 8 (same effective batch 8, same 500 steps): kit batch 4 was killed for memory at step 107 in job 403'; json.dump(c, open('configs/final_lora_b1.json','w'), indent=2)"
CFG=configs/final_lora_b1.json
sha256sum configs/final_lora.json "$CFG" final/data/test_sample_100_input.jsonl
N=$(wc -l < final/results/kit_base_Qwen2.5-7B-Instruct.jsonl 2>/dev/null || echo 0)
echo "== base results from job 403: $N lines"
if [ "$N" -lt 100 ]; then
  "$PY" final/eval_lora.py --model "$MODEL" --input final/data/test_sample_100_input.jsonl --tag kit_base --max-new-tokens 200 || echo "M2B_STEP base_eval=FAIL"
fi
echo "== training data (2,000 cases, no-note prompt) $(date -u +%T)"
"$PY" final/make_sft.py --n 2000 --src final/data/train_small_2000.csv --out final/data/sft_small_kit.jsonl || { echo "M2B_RESULT=FAIL step=make_sft"; exit 1; }
echo "== LoRA run with $CFG $(date -u +%T)"
"$PY" -m src.lora.train_lora --config "$CFG" --train final/data/sft_small_kit.jsonl --model "$MODEL" --out adapters/kit_small \
  || { echo "M2B_RESULT=FAIL step=train_lora (see error above)"; exit 1; }
ADAPTER=$(ls -td adapters/kit_small/*/ | head -1)
echo "== SAME base model WITH adapter $ADAPTER, 100 cases $(date -u +%T)"
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input final/data/test_sample_100_input.jsonl --tag kit_lora --max-new-tokens 200 \
  || { echo "M2B_RESULT=FAIL step=eval_adapter"; exit 1; }
echo "== score $(date -u +%T)"
"$PY" final/score.py final/results/kit_base_*.jsonl final/results/kit_lora_*.jsonl && cp final/results/score_summary.csv final/results/results_lora_kit.csv
echo "M2B_RESULT=OK config=$CFG adapter=$ADAPTER $(date -u +%T)"
