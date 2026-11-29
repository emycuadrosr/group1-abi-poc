#!/bin/bash
# Runs on the DGX login node over SSH (Mingyu, fresh 100). Submits final/lora/fresh_lora.sbatch, waits for it,
# and writes a tar.gz of the results file and the job log to stdout. Progress goes to stderr.
cd ~/ws-lora || exit 1
cat FRESH_INFO.txt >&2
jid=$(sbatch --parsable final/lora/fresh_lora.sbatch) || { echo "sbatch failed" >&2; exit 1; }
echo "submitted job $jid on $(hostname); waiting, about 10 minutes..." >&2
while squeue -h -j "$jid" 2>/dev/null | grep -q .; do
  sleep 20
  last=$(tr '\r' '\n' < "logs/fresh_lora_$jid.log" 2>/dev/null | grep -E '^\[[0-9]+\]' | tail -n 1)
  echo "  $(date +%T) job $jid ${last:-starting}" >&2
done
tail -n 2 "logs/fresh_lora_$jid.log" >&2
tar czf - "final/results/fresh_lora_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl" "logs/fresh_lora_$jid.log"
