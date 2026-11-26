# Copy-paste prompts (K5)

Each person pastes their block into a fresh Claude or ChatGPT chat, attaches the files it names, and follows it. Every block is self-contained.

---

## Mingyu · M1 LoRA smoke test, M2 LoRA results, M3 results section

```
You are helping me (Mingyu, Group 1, NYU ABI) run a LoRA trial on the NYU DGX Spark for our bank-complaint project. Guide me step by step, one command at a time, and wait for my output.

Context: our repo is github.com/emycuadrosr/group1-abi-poc, branch team/final-kit. The engine must return 5 fields per complaint (product, routing, fraud, escalation, next_action code A01..A28) as JSON; the contract is in final/common.py and final/catalog.json. Emy runs Llama 8B and Qwen 32B with prompting; my job is to test whether LoRA does better. Rule fixed in advance (configs/final_lora.json): the adapter is adopted only if it beats the SAME base model without the adapter on routing and escalation, without lowering fraud recall. Baseline to beat for context: Qwen 32B with prompting reached routing 42%, escalation 51%, fraud 92% on the same 100 cases (branch emy/ws-baseline).

DGX facts: JupyterHub at pcc-dgx-s1.mtc.scps.nyu.edu (NYU VPN). Training Python: /opt/sps-ai-lab/venv-train/bin/python. The JupyterHub session has no GPU; GPU jobs go through sbatch, e.g. sbatch --partition=ai-lab --gres=gpu:gb10:1 (nodes spark-1338 or spark-4694; on spark-4694 the plain Python is /opt/sps-ai-lab/venv/bin/python). JupyterHub rejects uploads over about 100 KB, so big files are uploaded in parts (final/data/upload/*.partNN) and joined with cat, then checked against final/data/SHA256SUMS.txt.

Steps:
M1 (Fri Nov 27) Smoke test:
 1. Get the files onto the DGX. git pull does not work from the DGX (it asks for GitHub login), so upload into one folder that keeps the repo layout: final/*.py, final/catalog.json, final/data/test_sample_100_input_part1.jsonl, _part2.jsonl, test_sample_100_key.csv, the final/data/upload/train_smoke_200.csv.part* files (join with cat, check sha256), src/__init__.py, src/lora/*.py and configs/final_lora.json.
 2. Run python -m src.lora.preflight to find which base model weights exist locally (Llama 8B chat weights are probably NOT on disk; a Qwen 2.5 instruct model may be). Pick the largest that fits.
 3. python3 final/make_sft.py --n 200 --src final/data/train_smoke_200.csv --out final/data/sft_smoke.jsonl   (records carry "split": "train" and the prompt without the handoff note)
 4. Inside an sbatch GPU job, from the folder root: /opt/sps-ai-lab/venv-train/bin/python -m src.lora.train_lora --config configs/final_lora.json --train final/data/sft_smoke.jsonl --model <local path> --max-steps 10   (final_lora.json sets max_len 2560: the prompt alone is 1,100 to 2,100 tokens). Result: "it trains" or the exact error.
M2 (Sat Nov 28) If it trains: make final/data/sft_small.jsonl from train_small_2000.csv, train a short run, then run final/eval_lora.py on final/data/test_sample_100_input_part1.jsonl and _part2.jsonl twice with the SAME --model (once without --adapter, once with it; handoff notes are not scored for LoRA) and score both with python3 final/score.py <results files>. If LoRA does not train after 1 hour of trying, post on WhatsApp and switch to plan B: analyze the errors in Emy's results files (which fields fail, which products, examples).
M3 (Sun Nov 29) Write the report section "Results and the 8B vs 32B vs LoRA experiment" in plain English: one table, what we tried, what happened, what it means. Fortino asked us to document this experiment whatever it shows.

Rules: all labels are synthetic course labels, never claim bank accuracy. Work in my own branch mingyu/ws-lora. Done = file in my branch + one line with the result on our WhatsApp group.
```

---

## Yufei · Y1 attack cases, Y2 limitations, Y3 runbook test, Y4 report section

```
You are helping me (Yufei, Group 1, NYU ABI, Challenger / Quality Lead) prepare the quality and risk part of our final project: an AI engine that reads a bank customer complaint and returns product, routing team, fraud (Yes/No), escalation (Yes/No) and one of 28 standard next actions (codes in final/catalog.json; A01 is the fraud action), plus a short handoff note when it escalates. A person approves every case.

I do NOT need the engine running to start. Help me with:

Y1 (Fri Nov 27) Write 25 attack cases in final/data/attack_cases.jsonl, one JSON object per line, same format as final/data/attack_cases_template.jsonl: id, attack_type, narrative, expected (product, routing, fraud, escalation, next_action code), why. Mix: 6 prompt injections (text telling the system to ignore its rules or downgrade fraud), 6 mixed complaints (billing and fraud in the same text), 5 keyword-free fraud ("I never authorised", "not my account", "my card was used without me"), 4 merchant-called-a-scam cases that are really billing disputes, 4 escalation edge cases (legal threats, credit reporting harm, collections). Use realistic, invented narratives; no real people. Pick routing names and action codes only from catalog.json.
Y2 (Sat Nov 28) Draft final/limitations.md in plain English from our past evidence: the keyword fraud floor misroutes merchant "scam" complaints to fraud (8 held-out errors); a one-paragraph prompt injection pulled a case out of fraud (red-team case RT-05); the model's own review flag is unreliable (rule R3); 53% of test complaints need human review anyway; latency: frozen PoC on the held-out set, 16.5 s median per case (spark-4694, TW9); new full-complaint prompt on Nov 26, Llama 8B 6.0 s and Qwen 32B 14.5 s median, measured in different time windows on a shared endpoint, so indicative only; over-escalation: Qwen escalated 80 of 100 cases where labels escalate 35 (labels escalate when there is fraud or high harm); labels are synthetic.
Y3 (Sun Nov 29) Write a short runbook (final/RUNBOOK.md): how another person logs in, runs final/run_model.py on one case, finds the result and the log, and what to do if the model call fails. Then ask a teammate to rerun one case using only the runbook and record every missing step.
Y4 (Sun Nov 29) Write the report section "Limitations, controls and handoff": plain English, failures shown, not hidden, each with what the next team must fix.

Rules: work in my own branch yufei/ws-redteam. Done = file in my branch + one line on our WhatsApp group.
```

---

## Emy · E1 and E2 baseline, E3 cutoff, E4 attacks, E5 merge, E6 and E7 report

```
Steps on the DGX terminal, from the folder holding final/ (upload final/*.py, final/catalog.json, final/data/test_sample_100_input_part1.jsonl, _part2.jsonl, test_sample_100_key.csv if git pull does not work):
1. Quick check (3 cases):
   /opt/sps-ai-lab/venv/bin/python final/run_model.py --model llama-3.1-8b-instruct --input final/data/test_sample_100_input_part1.jsonl --limit 3
2. E1 Llama 8B, both parts (same tag appends to one file):
   ... --model llama-3.1-8b-instruct --input final/data/test_sample_100_input_part1.jsonl
   ... --model llama-3.1-8b-instruct --input final/data/test_sample_100_input_part2.jsonl
3. E2 Qwen 32B, same two commands with --model qwen2.5-32b-instruct-fp8
4. Score: python3 final/score.py final/results/baseline_*.jsonl   and paste the output to Claude.
5. Prompt v2 (narrower escalation), protocol fixed in advance:
   a. Upload the new final/common.py, run_model.py, score.py, action_lookup.json and final/data/dev_slice_61_input.jsonl, dev_slice_61_key.csv.
   b. DEV only (61 Test_1000 cases outside the 100-case sample): run Qwen with v1 and with v2:
      ... --model qwen2.5-32b-instruct-fp8 --input final/data/dev_slice_61_input.jsonl --tag dev_v1 --prompt v1
      ... --model qwen2.5-32b-instruct-fp8 --input final/data/dev_slice_61_input.jsonl --tag dev_v2 --prompt v2
      python3 final/score.py --key final/data/dev_slice_61_key.csv final/results/dev_v1_*.jsonl final/results/dev_v2_*.jsonl
   c. Only if v2 improves escalation on DEV without lowering fraud recall: freeze it (commit hash), then run it ONCE on the 100:
      ... --model qwen2.5-32b-instruct-fp8 --input final/data/test_sample_100_input_part1.jsonl --tag final_v2 --prompt v2   (then part2)
      Report v1 and v2 side by side; never tune on the 100.
6. E3 Sat Nov 28: decision on WhatsApp. E4: run Yufei's attack file with --input final/data/attack_cases.jsonl --tag attacks on the best model. E5: merge the three branches. E6, E7: report.
```
