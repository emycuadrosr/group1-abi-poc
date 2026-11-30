#!/bin/bash
# v3 runbook, LoRA part: one complaint through Qwen 2.5 7B + adapter 20261126T212833Z on a DGX GPU.
# Same model, adapter, prompt (full-complaint-v1, no note) and settings (greedy, max 200 new tokens) as the frozen
# fresh run (DGX job 406). Submit from the folder that holds final/:  sbatch final/handoff/v3_one_case/lora_one_case.sbatch
#SBATCH --job-name=v3-lora-case
#SBATCH --partition=ai-lab
#SBATCH --gres=gpu:gb10:1
#SBATCH --nodelist=spark-4694
#SBATCH --mem=64G
#SBATCH --cpus-per-task=8
#SBATCH --time=00:30:00
#SBATCH --output=logs/v3_lora_case_%j.log
cd "$SLURM_SUBMIT_DIR" || exit 1
CASE=${CASE:-final/handoff/v3_one_case/case_DEV-06938_input.jsonl}
ADAPTER=${ADAPTER:-/mnt/nas/students/mh8117/share/v3_adapter/20261126T212833Z}
MODEL=Qwen/Qwen2.5-7B-Instruct
WANT=2f666d0b01a2c411612b5c22ada82fc5be5253299886c7b7336b1d2db786f44d
# spark-4694 has no venv-train and its venv lacks peft/accelerate: they come from ./pylib (runbook step 2)
export PYTHONPATH="$SLURM_SUBMIT_DIR/pylib${PYTHONPATH:+:$PYTHONPATH}"
PY=/opt/sps-ai-lab/venv-train/bin/python
[ -x "$PY" ] || PY=/opt/sps-ai-lab/venv/bin/python
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
echo "== job $SLURM_JOB_ID on $(hostname), started $(date -u +%FT%TZ), python $PY"
"$PY" -c "import torch, transformers, peft; print('torch', torch.__version__, 'transformers', transformers.__version__, 'peft', peft.__version__, 'cuda', torch.cuda.is_available())" \
  || { echo "LORA_CASE_RESULT=FAIL step=python packages (see runbook step 2)"; exit 1; }
GOT=$(sha256sum "$ADAPTER/adapter_model.safetensors" | cut -d' ' -f1)
[ "$GOT" = "$WANT" ] || { echo "LORA_CASE_RESULT=FAIL step=adapter sha256 $GOT, expected $WANT"; exit 1; }
echo "adapter $ADAPTER sha256 OK ($WANT)"
sha256sum "$CASE" final/common.py final/eval_lora.py
T0=$(date +%s)
"$PY" final/eval_lora.py --model "$MODEL" --adapter "$ADAPTER" --input "$CASE" --tag runbook --max-new-tokens 200 \
  || { echo "LORA_CASE_RESULT=FAIL step=eval_lora"; exit 1; }
echo "load + inference took $(( $(date +%s) - T0 )) s"
echo "LORA_CASE_RESULT=OK file=final/results/runbook_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl finished $(date -u +%FT%TZ)"
