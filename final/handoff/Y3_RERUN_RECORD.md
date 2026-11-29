# Y3 independent rerun record (Yufei's runbook, followed by Emy)

Status: **Done. Reproduced exactly.**

- Teammate and date: Emy Cuadros Rayme, 29 Nov 2026, 23:22 UTC (runbook author: Yufei Cai)
- DGX host and frozen commit: spark-1338, Python 3.12.3. Files identical to `3ceb68c` by sha256 (first 12):
  common.py 3eafb9dd3208, run_model.py d735bbe11a28, score.py bb9480d21995, catalog.json 70ee389e9852,
  action_lookup.json 09a074264cab, data/test_sample_100_input_part1.jsonl e8e5cf67b4a0
- Case and result file: DEV-07183, `~/abi8000/y3_rerun/final/results/handoff_20261129T232227Z_qwen2.5-32b-instruct-fp8.jsonl` (on the DGX)
- Console log: `~/abi8000/y3_rerun/console.log` (on the DGX)
- Inference and parsing: OK, 8.7 s, parse_ok=True, case/model/prompt check passed (full-complaint-v2, utc 20261129T232318Z)
- Output (floor + action lookup): Bank account or service / Deposit Account Servicing / fraud No / escalation No / A03
- Match against the frozen v2 run (26 Nov, `final/results/final_v2_qwen2.5-32b-instruct-fp8.jsonl`): **identical on all 5 fields**
- Match against the course reference (Credit card / Card Billing Disputes / No / No / A24): fraud and escalation match;
  product, routing and action do not, as in the frozen run
- Missing or unclear instructions:
  1. Step 1 uses `git fetch` and `git worktree` on the DGX. Git there asks for GitHub credentials, which should not be typed
     in that terminal. Used a copy of the DGX kit folder (`~/abi8000/finalkit/final` copied to `~/abi8000/y3_rerun`) and
     checked it by sha256 against `3ceb68c` instead.
  2. The runbook gives the course label answer (A24) but not the frozen run's answer (A03), so a correct reproduction
     can look like a failure. Add the expected frozen output.
