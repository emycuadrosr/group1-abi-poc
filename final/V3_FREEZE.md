# v3 freeze and pre-registered fresh test

Frozen before any model sees the fresh cases.

**What v3 is** (`final/v3.py`): LoRA adapter `20261126T212833Z` on Qwen 2.5 7B gives product, routing and next action;
Qwen 2.5 32B with prompt v2 gives fraud, escalation and the handoff note; then three deterministic rules:
R-SCAM (scam on the customer's own purchase no longer forces fraud), R-DEADLINE (short deadline plus a serious
consequence forces escalation), R-REPEAT (follow-up to earlier complaints or an open case forces escalation).
Every escalation gets a note (a rule note when the model wrote none).

**Where the rules came from (disclosed):** designed from the failures on the first 100-case test and on Yufei's 25
attack cases, checked on the 61-case dev slice (no new escalations, no lost fraud). Because they were built from
those cases, results on them are diagnostic only:

| Already seen, diagnostic only | v2 frozen | v2 + rules | v3 |
|---|---|---|---|
| Test 100: escalations caught | 27/35 | 31/35 | 31/35 |
| Test 100: all 5 correct | 30 | 30 | 41 |
| Test 100: escalated with a note | 37/40 | 45/45 | 45/45 |
| Attacks 25: false fraud alarms ("scam") | 4 | 0 | not run |
| Attacks 25: escalations caught | 15/17 | 17/17 | not run |
| Dev 61: escalations caught / sent to a person | 17/19 / 28 | 17/19 / 28 | not run |

**Fresh test:** `final/data/fresh_100_input.jsonl` and `fresh_100_key.csv`, built by `final/make_fresh_sample.py`
(seed 20261128): 100 Test_1000 cases, proportional by product, excluding every case found anywhere else in the
repo by id, case_id or normalised text (168 excluded, pool 832). 27 fraud, 38 escalation by label.

**Runs (once each, no retuning after):**
- Qwen 32B, prompt v2, Open WebUI on the DGX: `run_model.py --model qwen2.5-32b-instruct-fp8 --input data/fresh_100_input.jsonl --tag fresh --prompt v2`
- LoRA, same adapter and settings as Mingyu's test run, DGX GPU.
- Score: `python final/v3.py --key data/fresh_100_key.csv --input data/fresh_100_input.jsonl --qwen results/fresh_qwen2.5-32b-instruct-fp8.jsonl --lora results/<lora file>`

**Decision rule (pre-registered):** v3 replaces v2 as the presented configuration only if, on the fresh 100, it
catches at least as many labeled escalations and at least as many labeled fraud cases as v2, and gets more cases
all-5 correct. Otherwise v2 stays and v3 is reported as tried. Labels are synthetic and rule-generated.
