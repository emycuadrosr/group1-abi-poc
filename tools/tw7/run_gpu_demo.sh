#!/bin/bash
# TW7 end-to-end on the DGX GPU: Llama 3.1 8B (Transformers, bf16) -> parser -> authority gate
# -> recorded human decision -> audit log. Submit from the repo root on spark-1338:
#   sbatch --partition=ai-lab --nodelist=spark-1338 --gres=gpu:gb10:1 --cpus-per-task=2 --mem=40G \
#     --time=00:15:00 --output=runs/tw7_gpu_%j.log tools/tw7/run_gpu_demo.sh
# GPU flags follow Yufei's verified A7 job 270 (27 Oct 2026).
# spark-1338 GPU may be held by a shard job; spark-4694 has the GPU but no venv-train:
#   add --nodelist=spark-4694 --export=ALL,PY=/opt/sps-ai-lab/venv/bin/python (torch 2.13, transformers 5.17)
set -u
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
PY=${PY:-/opt/sps-ai-lab/venv-train/bin/python}
echo "host=$(hostname) job=${SLURM_JOB_ID:-none} commit=$(git rev-parse --short HEAD 2>/dev/null || echo n/a) utc=$(date -u +%FT%TZ)"
nvidia-smi --query-gpu=name --format=csv,noheader || true
# 1) normal complaint, billing-type case with fraud words (P3 pattern); reviewer accepts
$PY -m src.intake_app --case-id 1487055 --backend local --reviewer "${REVIEWER:-emy}" --accept
# 2) same complaint, reviewer overrides out of Fraud with a reason code
$PY -m src.intake_app --case-id 1487055 --backend local --reviewer "${REVIEWER:-emy}" \
    --override "Card Billing Disputes" --reason customer_authorized_transaction
# 3) exception path: model service down -> rule-only, degraded, still recorded
$PY -m src.intake_app --case-id 1487055 --backend down --reviewer "${REVIEWER:-emy}" --stop --rule-triggers
# 4) same outage under Yufei's policy (--review-all): no suggested route, manual intake
$PY -m src.intake_app --case-id 1487055 --backend down --reviewer "${REVIEWER:-emy}" --accept
echo "audit log: runs/tw7_audit_log.jsonl"
$PY -c "import json;[print(r['case_id'],r['backend'],r['policy'],r['human_action'],r['final_queue'],r['final_state'],'degraded=',r['degraded'],r['strict_gate']['status'],r['model_latency_s']) for r in map(json.loads,open('runs/tw7_audit_log.jsonl'))]"
