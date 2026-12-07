#!/bin/bash
# v3, LoRA part, for a whole batch: Qwen 2.5 7B + adapter 20261126T212833Z on one DGX GPU.
# Same model, adapter, prompt and settings as the frozen fresh run (DGX job 406).
# Submit from the repo folder:  sbatch final/batch/lora_batch.sbatch
#SBATCH --job-name=v3-lora-batch
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --mem=64G
#SBATCH --cpus-per-task=8
#SBATCH --time=01:30:00
#SBATCH --output=logs/v3_lora_batch_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
INPUT=${INPUT:-final/batch/work/batch_input.jsonl}
ADAPTER=${ADAPTER:-final/adapter/20261126T212833Z}
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
WANT=2f666d0b01a2c411612b5c22ada82fc5be5253299886c7b7336b1d2db786f44d
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
echo "== job $SLURM_JOB_ID on $(hostname), started $(date -u +%FT%TZ)"
"$PY" -c "import torch, transformers, peft; print('cuda', torch.cuda.is_available())" || { echo "LORA_BATCH_RESULT=FAIL step=python packages (INSTRUCTOR_RUN_V3.md step 2)"; exit 1; }
GOT=$(sha256sum "$ADAPTER/adapter_model.safetensors" | cut -d' ' -f1)
[ "$GOT" = "$WANT" ] || { echo "LORA_BATCH_RESULT=FAIL step=adapter sha256 $GOT, expected $WANT"; exit 1; }
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input "$INPUT" --tag batch --max-new-tokens 200 \
  || { echo "LORA_BATCH_RESULT=FAIL step=eval_lora"; exit 1; }
echo "LORA_BATCH_RESULT=OK file=final/results/batch_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl finished $(date -u +%FT%TZ)"
