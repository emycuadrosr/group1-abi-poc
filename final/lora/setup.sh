#!/bin/bash
# M0 (Mingyu, ws-lora): checks on the JupyterHub node (no GPU, has internet). Run from the work folder:
#   bash final/lora/setup.sh > logs/setup.log 2>&1
# Verifies the uploaded files, lists Pythons and Slurm limits, runs preflight, and starts the
# base-model download in the background (log: logs/download.log). Nothing else is changed.
cd "$(dirname "$0")/../.." || exit 1
mkdir -p logs runs adapters final/results
echo "== bundle"; cat BUNDLE_INFO.txt 2>/dev/null
echo "== sha256"; (cd final/data && sha256sum -c --ignore-missing SHA256SUMS.txt)
echo "== where"; whoami; hostname; date -u; df -h "$HOME" | tail -1; stat -f -c "home fs: %T" "$HOME"
echo "== pythons"
for p in /opt/sps-ai-lab/venv-train/bin/python /opt/sps-ai-lab/venv/bin/python; do
  [ -x "$p" ] && "$p" -c "import sys,importlib.util as u;print('$p',sys.version.split()[0],{m:bool(u.find_spec(m)) for m in ['torch','transformers','peft','huggingface_hub']})"
done
echo "== slurm"; sinfo -p ai-lab -o "%P avail=%a timelimit=%l nodes=%D state=%t %N gres=%G" 2>&1; squeue -u "$USER" 2>&1
echo "== preflight (this node has no GPU; the GPU check is repeated inside the sbatch job)"
/opt/sps-ai-lab/venv-train/bin/python -m src.lora.preflight 2>&1 | tail -32
echo "== hf cache"; ls "$HOME/.cache/huggingface/hub" 2>/dev/null
MODEL_ID=${MODEL_ID:-Qwen/Qwen2.5-7B-Instruct}
if grep -q DOWNLOAD_DONE logs/download.log 2>/dev/null; then
  echo "== model already downloaded"; tail -1 logs/download.log
elif pgrep -u "$USER" -f snapshot_download >/dev/null; then
  echo "== download already running"
else
  echo "== starting background download of $MODEL_ID"
  nohup /opt/sps-ai-lab/venv-train/bin/python -c "
from huggingface_hub import snapshot_download
p = snapshot_download('$MODEL_ID', allow_patterns=['*.json', '*.safetensors', '*.txt', 'tokenizer*'])
print('DOWNLOAD_DONE', p)" > logs/download.log 2>&1 &
  echo "download pid $!"
fi
echo "SETUP_DONE"
