# Runbook: rerun one fresh complaint through v3 (LoRA + Qwen 32B + rules)

Author: Mingyu He. For: a teammate who did not build v3. Goal: run case **DEV-06938** from the frozen fresh test
end to end and get the same v3 answer. v3 is frozen in `final/V3_FREEZE.md` (commit a20b8bc). The files used here
are byte-identical to that commit and to the fresh run (checked by sha256 below).

What you need: NYU VPN, your own JupyterHub login on the DGX, your own Open WebUI login. Time: about 15 minutes the
first time (most of it is a one-time 15 GB model download), then about 3 minutes per rerun.

What each part does for this case:

| Part | Model | Gives | Runs where |
|---|---|---|---|
| LoRA | Qwen 2.5 7B + adapter `20261126T212833Z` | product, routing, next action | Slurm GPU job on spark-4694 |
| 32B | qwen2.5-32b-instruct-fp8, prompt v2 | fraud, escalation, handoff note | Open WebUI, from the DGX terminal |
| Combine | `final/v3.py` rules | the final answer | DGX terminal, no GPU |

## 1. Copy the files and check them (no git on the DGX)

Do not use `git fetch` or `git clone` on the DGX: it asks for GitHub credentials. Make a new folder and put these
12 files in it, keeping the folder layout. Copy them from your DGX kit folder if you have it, or upload them from a
checkout of `team/final` with the JupyterHub upload button (each file is under 100 KB).

```
final/common.py  final/catalog.json  final/score.py  final/action_lookup.json  final/run_model.py
final/eval_lora.py  final/v3.py
final/handoff/v3_one_case/case_DEV-06938_input.jsonl  case_DEV-06938_key.csv  expected_DEV-06938.json
final/handoff/v3_one_case/check_v3_case.py  lora_one_case.sbatch  SHA256SUMS.txt
```

Then, in a JupyterHub terminal:

```bash
cd ~/v3_rerun                 # the folder that holds final/
mkdir -p logs final/results
sha256sum -c final/handoff/v3_one_case/SHA256SUMS.txt
```

Every line must say `OK`. If one fails, stop: you have a different version of that file. (Files edited on Windows
can fail only because of line endings; copy them again from the repository.)

## 2. One-time setup

Run these in a **JupyterHub terminal**: it runs on spark-1338, which has `venv-train` and internet. (If you use
plain SSH to `pcc-dgx-s1` instead, you land on spark-4694, which has no `venv-train`; put
`srun -p ai-lab -w spark-1338 -c 2 --mem=4G -t 15` in front of each command. The author's first dry run missed
this, and the GPU job then stopped with "No module named 'peft'".)

**a. Two Python packages for the GPU node.** spark-4694 has no `venv-train`, and its `venv` lacks `peft` and
`accelerate`. Install the same versions into the folder (this changes nothing system-wide):

```bash
/opt/sps-ai-lab/venv-train/bin/python -m pip install --no-deps --target pylib \
    peft==0.21.2 accelerate==1.15.0 psutil pyyaml
```

**b. The base model, pinned to the snapshot used in every run** (about 15 GB, 3 to 5 minutes, into your own cache):

```bash
/opt/sps-ai-lab/venv-train/bin/python -c "from huggingface_hub import snapshot_download; \
print(snapshot_download('Qwen/Qwen2.5-7B-Instruct', allow_patterns=['*.json','*.safetensors','*.txt','tokenizer*']))"
```

The path it prints must end in `snapshots/a09a35458c702b33eeacc393d103063234e8bc28`. If it ends in anything else,
stop and tell the team: the model has changed upstream.

**c. The adapter** is shared read-only on the DGX (you do not copy it):

```
/mnt/nas/students/mh8117/share/v3_adapter/20261126T212833Z/adapter_model.safetensors
sha256 2f666d0b01a2c411612b5c22ada82fc5be5253299886c7b7336b1d2db786f44d
```

The job checks this sha256 itself and stops if it differs.

The folder must be readable by the `students` group, because classmates are in that group and Linux checks the
group bits for them, not the "others" bits. The owner set this up on 30 Nov with `chmod g+x /mnt/nas/students/mh8117`
(traverse only, no listing) and `chmod -R g+rX /mnt/nas/students/mh8117/share`. To check from your account:
`namei -l /mnt/nas/students/mh8117/share/v3_adapter/20261126T212833Z/adapter_model.safetensors` should show
`drwx--x--x` on `mh8117`, `drwxr-xr-x` on every folder after it and `-rw-r--r--` on the file. If you see
`Permission denied`, ask Mingyu to rerun those two commands.

## 3. LoRA part (GPU job)

```bash
sbatch final/handoff/v3_one_case/lora_one_case.sbatch
squeue -u $USER            # wait until the job is gone
tail -n 5 logs/v3_lora_case_<jobid>.log
```

The last line must be `LORA_CASE_RESULT=OK`. Output: `final/results/runbook_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl`
(one row). The job asks for spark-4694 because the frozen run used that node and its software (transformers 5.17);
if the node is busy the job waits in the queue. It does not need the 32B part to run first.

## 4. 32B part (Open WebUI)

```bash
/opt/sps-ai-lab/venv/bin/python -u final/run_model.py --model qwen2.5-32b-instruct-fp8 --prompt v2 \
    --input final/handoff/v3_one_case/case_DEV-06938_input.jsonl --tag runbook --limit 1
```

Type your Open WebUI email and password when asked (the password stays hidden). Output:
`final/results/runbook_qwen2.5-32b-instruct-fp8.jsonl` (one row, `parse_ok=True`).

## 5. Combine and check

```bash
P=/opt/sps-ai-lab/venv/bin/python
$P final/handoff/v3_one_case/check_v3_case.py \
    --lora "final/results/runbook_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl" \
    --qwen final/results/runbook_qwen2.5-32b-instruct-fp8.jsonl
$P final/v3.py --key final/handoff/v3_one_case/case_DEV-06938_key.csv \
    --input final/handoff/v3_one_case/case_DEV-06938_input.jsonl \
    --qwen final/results/runbook_qwen2.5-32b-instruct-fp8.jsonl \
    --lora "final/results/runbook_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl" --out final/results/runbook_v3_score.csv
```

The first command prints each part next to the frozen answer and ends with `RESULT: REPRODUCED` (exit code 0) or
`RESULT: DIFFERENT - <fields>`. The second is the unchanged scorer on this one case; its `v3: LoRA + 32B + rules`
row should show 1 for every field and `all_5` 1.

## 6. Expected output (from the frozen fresh run, not the course label)

| | Product | Routing | Fraud | Escalation | Next action |
|---|---|---|---|---|---|
| LoRA part | Prepaid card | **Prepaid Fraud & Security** | Yes | Yes | **A01** |
| 32B part | Prepaid card | Prepaid Funding Operations | **Yes** | **Yes** | A01 |
| **v3 answer** | **Prepaid card** | **Prepaid Fraud & Security** | **Yes** | **Yes** | **A01** |

Bold marks the part v3 takes each field from. Rules fired: none (the complaint has no fraud keyword; the 32B found
the fraud itself). Handoff note, from the 32B: *"Customer reports unauthorized transfer to an inactive prepaid card
they never ordered. Must check if the card was issued to a different address and confirm the customer's identity.
Escalate due to potential fraud and immediate need to secure funds."* Here the course label is the same as the
v3 answer, but v3 is checked against the frozen run, not against the label.

What counts as reproduced: the five v3 fields identical. The LoRA part is greedy decoding on the same GPU type and
software, so it should match exactly. The 32B part runs through a shared service at temperature 0, which is not
guaranteed to be deterministic: a differently worded handoff note is not a failure; a different fraud or escalation
answer is a real difference, so record it with the files.

## If something fails
- `sha256sum -c` fails: wrong file version; copy it again from `team/final`.
- `LORA_CASE_RESULT=FAIL step=python packages`: step 2a was skipped or ran in another folder.
- `step=adapter sha256`: the shared adapter changed or cannot be read; tell Mingyu.
- Model not found offline (`HF_HUB_OFFLINE`): step 2b not done, or done under another account.
- Job stays pending: spark-4694 is busy; wait, or remove the `--nodelist` line (another node may give a slightly
  different LoRA answer; note it).
- Open WebUI sign-in or timeout: see Yufei's runbook (`RUNBOOK_from_yufei.md`); retry once with a new `--tag`.

## Author dry run (Mingyu, 30 Nov 2026 00:52 UTC)
Followed this runbook in a new folder (`~/v3_runbook_dryrun`) filled only from the 12 files above; evidence in
`final/handoff/v3_one_case/dryrun_author/`.
- Step 1: all 12 files `OK`. Step 2a: done on spark-1338 through `srun` (first attempt on spark-4694 failed: no
  `venv-train`, which is why step 2 now says where to run it). Step 2b: snapshot `a09a3545...` present.
- Step 3: job 412 on spark-4694 started 1 s after submit; adapter sha256 check OK; model load plus one case took
  88 s (the case itself 5.1 s); 95 s from submit to output. LoRA fields identical to the frozen run.
- Step 4 (30 Nov 01:23 UTC): run with the author's own Open WebUI login from his laptop over NYU VPN, against the
  same endpoint (`run_model.py` supports this; on the DGX the command is the same), in a folder exported from
  `team/final` and checked with the same SHA256SUMS. 32B answer identical to the frozen run on all 5 fields, same
  handoff note word for word, 15.5 s.
- Step 5 with both live parts: `RESULT: REPRODUCED` (`check_v3_case_full.txt`); `v3.py` on the one case: v3 all 5
  = 1, v2 routing = 0 (`v3_py_full.txt`). So the whole chain reproduced: LoRA on the DGX GPU, 32B through Open
  WebUI, rules in `v3.py`.
- Gap found by Emy's rerun (30 Nov): she got `Permission denied` at the adapter. The home folder allowed traverse
  for "others" (`drwx-----x`) but not for the `students` group she is in, and Linux uses the group bits for group
  members. Fixed the same day with `chmod g+x` on the home and `chmod -R g+rX` on `share/`; `namei -l` now shows
  `drwx--x--x` on the home and readable folders and file after it (adapter sha256 unchanged, 2f666d0b...).
  Step 2c now says the folder must be readable by the `students` group.

## Independent rerun record
Status: **Done. Reproduced on all 5 fields.**
- Teammate and date: Emy Cuadros Rayme (did not build v3), 30 Nov to 1 Dec 2026; LoRA job finished 2026-12-01 22:06 UTC.
- DGX host, job id, sha256 check: JupyterHub terminal on spark-1338; LoRA Slurm job 435 on the GPU. Files came from a
  tarball of the 12 files (no git on the DGX); `sha256sum -c` 12 of 12 OK. Shared adapter sha256 `2f666d0b01a2…` matches.
- LoRA part (fields, latency): Prepaid card / Prepaid Fraud & Security / Yes / Yes / A01, identical to the frozen run;
  case 7.4 s, load plus inference 178 s (author: 88 s).
- 32B part (fields, latency): Prepaid card / Prepaid Funding Operations / Yes / Yes / A01, identical to the frozen run;
  15.9 s. Handoff note present, same facts, worded differently in two phrases ("verify the transfer details" and
  "inability to access funds"); the shared service is not deterministic for free text.
- check_v3_case.py result: `RESULT: REPRODUCED - v3 answer identical to the frozen fresh run on all 5 fields`; rules fired: none, as frozen.
- Missing or unclear instructions:
  1. Step 2c (fixed in `50c3bb7`): the shared adapter was not readable from another student account. Teammates are
     in the same `students` group, so Linux applied the group bits (`---`), not the "others" bits. Found with
     `namei -l`; fixed by the author with `chmod g+x` on the home folder and `chmod -R g+rX` on `share/`.
  2. Load time on the GPU can be about twice the author's figure; plan the demo slot accordingly.
