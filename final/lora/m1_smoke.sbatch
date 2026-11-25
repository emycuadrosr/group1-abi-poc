#!/bin/bash
# M1 (Mingyu, ws-lora): LoRA smoke test, 10 optimizer steps on 200 cases, then a 3-case load check.
# Submit from the work folder:  sbatch final/lora/m1_smoke.sbatch
#SBATCH --job-name=ws-lora-m1
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=100G
#SBATCH --cpus-per-task=8
#SBATCH --time=01:00:00
#SBATCH --output=logs/m1_smoke_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
set -o pipefail
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
# spark-4694 has no venv-train and its venv lacks peft/accelerate (probe job 395, 25 Nov 2026), so peft 0.21.2
# and accelerate 1.15.0 (the versions in venv-train on spark-1338) are installed with --no-deps in ./pylib.
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
"$PY" -c "import torch, transformers, peft, accelerate; print('torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__, 'accelerate', accelerate.__version__, 'cuda', torch.cuda.is_available())" \
  || { echo "RESULT=FAIL step=environment (python packages)"; exit 1; }
echo "== job $SLURM_JOB_ID on $(hostname) $(date -u +%FT%TZ) python=$PY model=$MODEL"
cat BUNDLE_INFO.txt 2>/dev/null
nvidia-smi --query-gpu=name,memory.total --format=csv 2>&1 | tail -2
echo "== preflight"; "$PY" -m src.lora.preflight 2>&1 | grep -E '"(host|cuda_available|gpu|gpu_mem_total_gb|bf16_supported|torch|transformers|peft)"'
echo "== data"
"$PY" final/make_sft.py --n 200 --src final/data/train_smoke_200.csv --out final/data/sft_smoke.jsonl || { echo "M1_RESULT=FAIL step=make_sft"; exit 1; }
echo "== train 10 steps"
"$PY" -m src.lora.train_lora --config configs/ws_lora.json --train final/data/sft_smoke.jsonl \
  --model "$MODEL" --max-steps 10 --out adapters/smoke || { echo "M1_RESULT=FAIL step=train_lora (see error above)"; exit 1; }
ADAPTER=$(ls -td adapters/smoke/*/ | head -1)
echo "== 3-case load check with adapter $ADAPTER"
head -3 final/data/test_sample_100_input.jsonl > final/data/test_3_input.jsonl
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input final/data/test_3_input.jsonl --tag smoke3 \
  || { echo "M1_RESULT=PARTIAL trains=yes eval_load=FAIL"; exit 1; }
echo "M1_RESULT=OK trains=yes adapter=$ADAPTER"
