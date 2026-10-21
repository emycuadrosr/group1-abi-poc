# A6 LoRA checkpoint learning and experiment record

Yufei Cai's candidate contribution for Group 1's credit-card billing-dispute intake PoC.
The contribution is a small LoRA train/save/reload verifier and an accompanying frozen
Development diagnostic comparison. It remains on `yufei/a6-adaptation-evaluation` for
team inspection. No merge into `main` or prototype integration is authorized by this run.

## Decision

Retain the checkpoint-verification utility for team consideration. Do not integrate
this experimental adapter. Saving/reloading worked, but format compliance concealed
serious routing and human-review failures. A three-way comparison on the team's actual
model and a larger, adjudicated internal Development split is still required.

## Experiment and actual DGX result

- Course JupyterHub -> JupyterLab -> Slurm -> DGX Spark host `spark-1338`, NVIDIA GB10.
- Approved local `qwen2.5-0.5b-instruct` checkpoint; model-file hashes in environment.json.
- Tested code commit: `d4de72b2f9fb17fe496d587996b127eccca87527`.
- Job 201 failed before training on a tokenizer return-type assumption. Job 202 completed
  24 optimizer updates and the checkpoint verification. The Slurm accounting service
  is disabled; preserve the submission records and raw process log instead of claiming
  an unavailable accounting report proves completion.
- PyTorch 2.13.0+cu130, Transformers 5.19.0, PEFT 0.21.2, Python 3.12.3.
- LoRA: r=8, alpha=16, dropout=0, q_proj/v_proj, bias=none, CAUSAL_LM, BF16, eager attention.
- AdamW lr=0.0002, weight_decay=0; batch=1, accumulation=1; 24 updates; seed=42;
  max_length=512 with refusal of truncation; greedy generation max_new_tokens=96.
- 540,672 / 494,573,440 parameters trainable (0.1093%). All 48 LoRA B matrices are
  nonzero after training. Checkpoint tensors match exactly after reload; all eight
  greedy outputs are identical before and after reload.

| Diagnostic metric | Minimal prompt | Structured prompt | LoRA plus structured prompt |
|---|---:|---:|---:|
| Complete valid two-field JSON | 0/8 | 0/8 | 8/8 |
| Accepted routing reference matches | 0/8 | 0/8 | 6/8 |
| Review-Yes references flagged, among valid predictions | not available | not available | 0/6 |

Both unadapted comparison arms omitted `human_review_required`, so their results are
invalid rather than evidence that every routing interpretation was wrong. No repair
or invented missing value is used. The adapted model emitted false for that flag in
all eight cases and routed two of three Fraud-reference cases to Billing. Even after
excluding the two review labels driven only by a post-outcome variable, review recall
is 0/4 on the remaining intake-proxy positive cases. DEV-02283's Billing reference
also conflicts with its stolen-card narrative and needs adjudication. Reference
agreement is not official bank correctness.

The predeclared comparative performance criterion is not established: without valid
review predictions in the prompt-only arms, a review-regression comparison cannot be
estimated. Independently, the adapted model's 0/4 intake-proxy review recall supports
withholding this adapter. The checkpoint-verification result remains a separate pass.

The mean per-example teacher-forced diagnostic target loss fell from 0.5048 to 0.0720.
That loss and successful reload do not establish usable routing or review behavior.
The recorded optimizer loop lasted 2.36 seconds; it excludes model loading, hashing,
generation, and verification, and is not an end-to-end cost estimate.

## Data boundary

`prepare_lora_smoke.py` reuses the team's existing `src/data_guard.py` and held-out
narrative fingerprints, preserving their authorship. It reads only the 8,000-row
Development CSV. The guard excludes seven cross-split narrative overlaps, leaving
651 of the 653 source-scoped credit-card billing-dispute cases. The held-out CSV is
never opened. Source `product` and `issue` are retrospective sampling filters, not
model inputs or a validated intake scope detector.

Training uses 24 distinct Clear examples: eight each from Billing/review No,
Billing/review Yes, and Fraud/review Yes, excluding post-outcome-only review positives.
The eight separate diagnostic cases consist of three previously inspected A5 anchors
and five deterministic hash-selected strata. They share no normalized narratives
with training. They are a deliberately small diagnostic set, not a new benchmark.

Only narrative text enters model prompts. Route/review targets appear only in the
assistant completion during training and in external scoring references. System/user
tokens are masked with -100; all 24 examples retain 17-18 supervised response tokens.
No reference summary, target field, evaluator metadata, or post-outcome field is
included in the user input. This exercise covers the two-field routing/review subset,
not the team's full seven-field structured case record.

## Failure and correction

The first GPU attempt stopped at the prefix-mask assertion. A direct tokenizer probe
showed that installed Transformers 5.19.0 returns BatchEncoding by default (len=2
named fields), whereas the script expected a list of token IDs. Explicit
`return_dict=False` returned lists of 247 prompt and 265 complete tokens in the probe,
with an exact prefix match. The corrected job retained the same cases, hyperparameters,
mask assertion, and decision rule. The full failed log and diagnosis are preserved.

The initial 25-80-word training sampling cap also left only six examples in two
training strata. Before the GPU experiment was frozen, the cap was expanded to 120
words and the token ceiling to 512. No example was silently truncated. A preliminary
WebUI attempt also exposed the 4096-token served context budget; its error and frozen
configuration remain in `evidence/` but are not mixed into the Qwen three-arm results.

## Reproduce

From the repository root with Python 3.10+ for preparation:

```bash
python3 candidates/yufei/a6/prepare_lora_smoke.py \
  --development /protected/path/ABI_Bank_Complaints_Development_8000.csv \
  --out /tmp/a6-frozen-data
python3 candidates/yufei/a6/lora_checkpoint_smoke.py \
  --data /tmp/a6-frozen-data/lora_data.json \
  --config /tmp/a6-frozen-data/lora_config.json \
  --out /tmp/a6-check --verify-data-only
```

On course DGX, submit the same standalone script through the scheduler with one GB10,
two CPUs, 12 GB memory, a 15-minute limit, and `/opt/sps-ai-lab/venv-train/bin/python`.
The exact submitted command and file manifest are in
`dgx_evidence/evidence/lora_submission_v2.json`. Set the data/config/output paths to
owned candidate directories. The script uses only the approved local model; it does
not download packages or models, merge adapter weights, or change the shared model.

The complete evidence package in the individual submission includes the trained
adapter (2,175,168 bytes) with SHA-256
`9ba0ce8d96ebb406d1a3a42f2025b1a696c56b38d25c52d22b04dc581fa974e8`.
The candidate Git branch stores its configuration, hash, logs, outputs and verification,
while keeping the weight file in the submission package rather than Git.

## Verification and sources

`dgx_evidence/lora_run_v2/independent_verification.json` recomputes strict JSON validity,
reference counts, adapter hash and exact before/after reload output equality locally.
The mask audit, trainable-parameter audit and nonzero adapter-weight audit complement
the raw DGX log. The earlier five scorer boundary checks passed locally; they are not
claimed as DGX-side execution.

- Course Assignment 6, general individual instructions, data dictionary, and SPS-AI-LAB guide.
- Existing team data guard and narrative fingerprint list.
- Hugging Face tokenizer API (verified 20 October 2026):
  https://huggingface.co/docs/transformers/main_classes/tokenizer
- Hugging Face PEFT Quicktour:
  https://huggingface.co/docs/peft/quicktour
- Hugging Face PEFT checkpoint format:
  https://huggingface.co/docs/peft/developer_guides/checkpoint

The transferable lesson is to make version-sensitive tokenizer contracts explicit and
verify both adapter persistence and task behavior. Architecture-specific module names,
chat templates and target definitions must be checked again for another model. These
Qwen 0.5B observations do not measure the team's Llama 8B or Qwen 32B performance.
