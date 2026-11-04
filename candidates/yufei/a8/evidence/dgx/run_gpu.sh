#!/bin/bash
set -eu
cd /mnt/nas/students/yc8575/assignment8/candidate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
/opt/sps-ai-lab/venv/bin/python -m candidates.yufei.a8.dgx_verify /mnt/nas/students/yc8575/assignment8/evidence_job_${SLURM_JOB_ID}
