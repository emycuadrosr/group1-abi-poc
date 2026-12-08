# Run Group 1's complaint engine (v3) on your own complaints

**For:** Dr. Fortino, or an AI assistant acting for him. Follow the steps in order; each one says what you should see.
**What it does:** reads bank complaint narratives and suggests, for each one, product, routing team, fraud (Yes/No),
escalation (Yes/No), next action (A01 to A28) and, for escalated cases, a handoff note for the specialist.
**It only suggests.** In the proposed workflow a person approves every case.
**Where it runs:** the course NVIDIA DGX Spark (JupyterHub terminal on `pcc-dgx-s1.mtc.scps.nyu.edu`, NYU VPN).
**Frozen version:** commit `a20b8bc` for the engine logic (`final/v3.py`, `final/common.py`, `final/score.py`);
this file and `final/batch/` only add the batch input and output steps.

v3 has two model parts plus rules:
1. **Qwen 2.5 32B** through Open WebUI (prompt v2): fraud, escalation, handoff note.
2. **Qwen 2.5 7B + LoRA adapter `20261126T212833Z`** on a DGX GPU (Slurm job): product, routing, next action.
3. **Rules** (`final/v3.py`): fraud keywords, short deadlines with serious harm, repeat complaints.

If no GPU is free, step 5 can be skipped: step 6 then runs **v2 + rules** (all fields from the 32B), which is the
configuration we tested before v3. The output CSV says which one ran.

Time for 100 complaints: about 15 minutes for the 32B, about 10 to 15 minutes for the LoRA job.

---

## 1. Get the code onto the DGX

In a JupyterHub terminal:

```bash
cd ~ && git clone https://github.com/emycuadrosr/group1-abi-poc.git && cd group1-abi-poc && git checkout main
git log --oneline -1
```

The repository is private: you need to accept the collaborator invitation first. If `git` asks for credentials on
the DGX and you prefer not to enter them there, download the ZIP from GitHub (Code → Download ZIP) on your computer
and upload it to JupyterHub (files over about 100 KB may need to be split with `split -b 95k` and joined with `cat`).

Every command below is run **from the repository folder** (`~/group1-abi-poc`).

## 2. One-time setup for the LoRA part (skip if you will run without a GPU)

```bash
mkdir -p logs final/results
/opt/sps-ai-lab/venv-train/bin/python -m pip install --no-deps --target pylib peft==0.21.2 accelerate==1.15.0 psutil pyyaml
/opt/sps-ai-lab/venv-train/bin/python -c "from huggingface_hub import snapshot_download; print(snapshot_download('Qwen/Qwen2.5-7B-Instruct', allow_patterns=['*.json','*.safetensors','*.txt','tokenizer*']))"
sha256sum final/adapter/20261126T212833Z/adapter_model.safetensors
```

You should see the four packages installed, a path ending in `snapshots/a09a35458c702b33eeacc393d103063234e8bc28`
(about 15 GB, 3 to 5 minutes), and a checksum starting `2f666d0b01a2`.

## 3. Put your complaints in

Upload your file (CSV or Excel) to the repository folder, then:

```bash
/opt/sps-ai-lab/venv/bin/python final/batch/prepare_input.py YOUR_FILE.csv
```

It finds the ID column (`course_record_id`, `complaint_id`, `id` or `case_id`; otherwise row numbers) and the
narrative column (`consumer_complaint_narrative`, `narrative`, `complaint` or `text`). If your file also has the
course label columns (`product`, `routing_destination`, `fraud_indicator`, `escalation_required`,
`recommended_next_action`), it keeps them aside for scoring; **the models only ever see the narrative.**
You should see: `N complaints -> final/batch/work/batch_input.jsonl`.

## 4. Run the 32B part (Open WebUI)

```bash
/opt/sps-ai-lab/venv/bin/python final/run_model.py --model qwen2.5-32b-instruct-fp8 --prompt v2 --input final/batch/work/batch_input.jsonl --tag batch
```

It asks for your Open WebUI email and password (typed by you; the password is hidden). Lines like
`[12/100] <id> 9.1s parse_ok=True` follow. If any line says ERROR, run the same command again: it resumes and only
retries the failed cases.

## 5. Run the LoRA part (GPU job)

```bash
sbatch final/batch/lora_batch.sbatch
squeue -u $USER
tail -n 3 logs/v3_lora_batch_<jobid>.log
```

When the job disappears from `squeue`, the last log line must read `LORA_BATCH_RESULT=OK`. Loading the model takes
1.5 to 3 minutes; each complaint about 4 seconds.

## 6. Combine and get the CSV

```bash
/opt/sps-ai-lab/venv/bin/python final/batch/combine_v3.py
```

Output: `final/batch/work/v3_predictions.csv`, one row per complaint: `id, product, routing, fraud, escalation,
next_action, next_action_text, handoff_note, rules_fired, engine, decision`. If your labels were in the file, it
also prints agreement per field, fraud and escalations caught, and how many cases go to a specialist.

## Checking that it reproduces our results (optional)

Running steps 3 to 6 on our fresh test cases reproduced the frozen v3 score exactly. For step 3 use:
`/opt/sps-ai-lab/venv/bin/python final/batch/prepare_input.py final/data/fresh_100_input.jsonl --key final/data/fresh_100_key.csv`
The result: product 81, routing 42, fraud 89, escalation 69, next action 49, all 5
correct 25, fraud caught 25 of 27, escalations caught 29 of 38, 51 sent to a specialist. A one-case check with
expected output is in `final/handoff/RUNBOOK_v3.md`; teammates who did not build v3 reproduced it on 1 Dec and, from a fresh clone of main, on 7 Dec (LoRA job 7692, all five fields matching case by case).

## What to expect and known limits

- Labels in the course data are synthetic and rule-generated, so agreement measures matching those rules.
- On new cases v3 misses about 1 in 4 urgent cases and escalates more than needed; it catches most fraud.
- Next action depends partly on a form field (the issue category) that is not in the narrative text.
- Complaints outside the four products (credit card, bank account or service, prepaid card, money transfers) are
  outside what the engine was built for.
- Active prompt injection was not tested.

Results, recommendation and business case: `final/report/business_case_and_recommendation.md`,
`final/results/V3_FRESH_RESULTS.md`.

## If something fails

| Message | What to do |
|---|---|
| `HTTP 401` or login error in step 4 | Re-enter the Open WebUI email and password |
| `LORA_BATCH_RESULT=FAIL step=python packages` | Redo step 2 (`pylib`) |
| `LORA_BATCH_RESULT=FAIL step=adapter sha256` | The adapter file is missing or changed; check `final/adapter/` |
| Job stays pending in `squeue` | GPUs busy; wait, or skip step 5 (the CSV will say "v2 + rules") |
| `No narrative column found` | Rename the text column to `narrative` and run step 3 again |

Contact: Emy Cuadros Rayme (Group 1), with Mingyu He (LoRA) and Yufei Cai (runbooks and limits).
