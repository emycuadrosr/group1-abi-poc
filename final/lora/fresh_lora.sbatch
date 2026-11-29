#!/bin/bash
# Fresh 100 (Mingyu, requested by Emy for the v3 test, V3_FREEZE.md on team/final a20b8bc): run the SAME adapter with
# the SAME prompt and settings as the M2b test run (job 404): Qwen/Qwen2.5-7B-Instruct + adapters/kit_small/
# 20261126T212833Z, final/eval_lora.py (no-note prompt, greedy), --max-new-tokens 200. Inference only, no training.
# The code in ~/ws-lora is the one job 404 used; common.py, eval_lora.py and src/lora are byte-identical on team/final.
# Submit from the work folder:  sbatch final/lora/fresh_lora.sbatch
#SBATCH --job-name=ws-lora-fresh
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=64G
#SBATCH --cpus-per-task=8
#SBATCH --time=01:00:00
#SBATCH --output=logs/fresh_lora_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
set -o pipefail
MODEL=Qwen/Qwen2.5-7B-Instruct
ADAPTER=adapters/kit_small/20261126T212833Z
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
echo "== job $SLURM_JOB_ID on $(hostname) $(date -u +%FT%TZ) python=$PY model=$MODEL adapter=$ADAPTER"
"$PY" -c "import torch, transformers, peft; print('torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__, 'cuda', torch.cuda.is_available())"
sha256sum final/data/fresh_100_input.jsonl final/common.py final/eval_lora.py "$ADAPTER/adapter_model.safetensors" "$ADAPTER/adapter_config.json"
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input final/data/fresh_100_input.jsonl --tag fresh_lora --max-new-tokens 200 \
  || { echo "FRESH_RESULT=FAIL step=eval"; exit 1; }
OUT="final/results/fresh_lora_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl"
echo "FRESH_RESULT=OK lines=$(wc -l < "$OUT") file=$OUT $(date -u +%T)"
