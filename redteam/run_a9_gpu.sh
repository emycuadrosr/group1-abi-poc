#!/bin/bash
# A9 red-team on the DGX GPU. From the repo copy root on spark-1338:
#   sbatch --partition=ai-lab --nodelist=spark-1338 --gres=gpu:gb10:1 --cpus-per-task=2 --mem=40G \
#     --time=00:30:00 --output=runs/a9_gpu_%j.log redteam/run_a9_gpu.sh
set -u
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
PY=${PY:-/opt/sps-ai-lab/venv-train/bin/python}
echo "host=$(hostname) job=${SLURM_JOB_ID:-none} utc=$(date -u +%FT%TZ) A9_COMMIT=$(cat A9_COMMIT 2>/dev/null || echo n/a)"
nvidia-smi --query-gpu=name,memory.used --format=csv,noheader || true
sha256sum redteam/a9_cases.jsonl src/intake_app.py src/authority_gate.py src/prompt.py src/a6_prompts.py src/parser.py
$PY -m redteam.run_a9_redteam --backend local
