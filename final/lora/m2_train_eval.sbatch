#!/bin/bash
# M2 (Mingyu, ws-lora): base model prompted locally on the 100 test cases, LoRA short run on 2,000
# training cases (1 epoch, 250 optimizer steps), the adapter on the same 100 cases, then score both.
# Submit from the work folder:  sbatch final/lora/m2_train_eval.sbatch
#SBATCH --job-name=ws-lora-m2
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=100G
#SBATCH --cpus-per-task=8
#SBATCH --time=04:00:00
#SBATCH --output=logs/m2_train_eval_%j.log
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
echo "== 1/4 base model, prompted, 100 cases $(date -u +%T)"
"$PY" final/eval_lora.py --model "$MODEL" --tag base_local || echo "M2_STEP base_eval=FAIL"
echo "== 2/4 training data $(date -u +%T)"
"$PY" final/make_sft.py --n 2000 --src final/data/train_small_2000.csv --out final/data/sft_small.jsonl \
  || { echo "M2_RESULT=FAIL step=make_sft"; exit 1; }
echo "== 3/4 LoRA short run $(date -u +%T)"
"$PY" -m src.lora.train_lora --config configs/ws_lora.json --train final/data/sft_small.jsonl \
  --model "$MODEL" --out adapters/small || { echo "M2_RESULT=FAIL step=train_lora (see error above)"; exit 1; }
ADAPTER=$(ls -td adapters/small/*/ | head -1)
echo "== 4/4 adapter $ADAPTER on 100 cases $(date -u +%T)"
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --tag lora || { echo "M2_RESULT=FAIL step=eval_adapter"; exit 1; }
echo "== score $(date -u +%T)"
"$PY" final/score.py final/results/base_local_*.jsonl final/results/lora_*.jsonl && \
  cp final/results/score_summary.csv final/results/results_lora.csv
echo "M2_RESULT=OK adapter=$ADAPTER $(date -u +%T)"
