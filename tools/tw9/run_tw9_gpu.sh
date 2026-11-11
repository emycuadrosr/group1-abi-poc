#!/bin/bash
# TW9 frozen held-out run on the DGX GPU. From ~/abi8000/tw7 on spark-1338:
#   sbatch --partition=ai-lab --nodelist=spark-1338 --gres=gpu:gb10:1 --cpus-per-task=2 --mem=40G \
#     --time=01:00:00 --output=runs/tw9_gpu_%j.log tools/tw9/run_tw9_gpu.sh [HELDOUT_CSV]
set -u
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
export TW9_COMMIT=$(cat TW9_COMMIT 2>/dev/null || echo n/a)
PY=${PY:-/opt/sps-ai-lab/venv-train/bin/python}
echo "host=$(hostname) job=${SLURM_JOB_ID:-none} utc=$(date -u +%FT%TZ) TW9_COMMIT=$TW9_COMMIT"
nvidia-smi --query-gpu=name --format=csv,noheader || true
sha256sum src/intake_app.py src/authority_gate.py src/data_guard.py src/prompt.py src/a6_prompts.py src/parser.py candidates/yufei/a7/*.py
$PY -m tools.tw9.run_heldout ${1:+--heldout "$1"} --backend local --out runs/tw9_heldout
