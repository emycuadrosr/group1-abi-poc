# A6 evaluation candidate for the bank complaint LoRA decision

Yufei Cai's candidate contribution is a frozen diagnostic evaluation configuration and
a strict scorer for the team's credit-card billing-dispute intake task. It builds on
the existing team data guard and `baseline-v1` prompt; those components are not claimed
as new individual work. The candidate remains on `yufei/a6-adaptation-evaluation` for
team review. Nothing is merged into `main`.

## Capability and experiment boundary

The capability exercised is controlled, leakage-aware model evaluation before deciding
whether changing weights is justified. The two exercised arms use the same displayed
`llama-3.1-8b-instruct` model through the course DGX Spark Open WebUI. They differ only
in system-prompt intake guidance. Each fresh chat receives the same eight Development
complaints in the same order, as one diagnostic batch. This design does not establish
independent per-case latency or out-of-sample accuracy.

The user confirmed that only the chat interface had been provided. The visible model
selector offered Llama 3.1 8B and Qwen 2.5 32B, without an identified team adapter.
The planned adapted comparison therefore remains incomplete. This work does not claim
to train or load a LoRA/QLoRA adapter, verify the served model's adaptation status, or
execute this Python script on DGX. The DGX contribution is the exercised evaluation
prompt/configuration; script tests and scoring are local.

## Frozen configuration and input boundary

The pre-run configuration, prompts, selected IDs, reference labels, and hashes are in
`evidence/experiment_config.json`. The source CSV is never committed or modified.
Selection uses three previously inspected A5 diagnostic anchors and one reproducibly
hash-selected 25-120-word case from each of five routing/status/review strata.
Only complaint narratives are predictive inputs; case IDs are administrative keys.
No target labels, synthetic summaries, post-outcome columns, or evaluator metadata
are sent to the model. The existing team fingerprint list excludes overlap with the
held-out set; this candidate never opens the held-out CSV.

The revised UI requests temperature 0, seed 42 and max_tokens 2048, with other parameters left
at server defaults. The backend's effective settings, model revision and quantization
are not exposed. There are no training hyperparameters or adapter paths to report.

## Reproduce

From the repository root, using Python 3.10+ and the standard library:

```bash
python3 -m unittest discover -s candidates/yufei/a6 -p 'test_*.py' -v
python3 candidates/yufei/a6/adaptation_eval.py prepare \
  --development /protected/path/ABI_Bank_Complaints_Development_8000.csv \
  --out /tmp/a6-reproduction
```

In two fresh course WebUI chats, select the same served model, request the frozen
parameters, and use `baseline_system.txt` or `prompted_system.txt` as the system prompt.
Use the contents of `inputs.json` as the user message. Preserve the full unedited chat
exports, then extract assistant text without repairing its formatting.

```bash
python3 candidates/yufei/a6/adaptation_eval.py score \
  --folder candidates/yufei/a6/evidence --arm baseline \
  --raw candidates/yufei/a6/evidence/baseline_raw.txt
python3 candidates/yufei/a6/adaptation_eval.py score \
  --folder candidates/yufei/a6/evidence --arm prompted \
  --raw candidates/yufei/a6/evidence/prompted_raw.txt
```

The scorer requires exactly the frozen case IDs and seven output fields per case.
It rejects duplicate keys, wrong Boolean types, unknown routes, and word-limit
violations. Invalid outputs cannot supply a route and force human review. Reference
agreement is not banking correctness: two sampled review-Yes labels have a
post-outcome-only component, and DEV-02283's stolen-card narrative has a Billing
reference that needs team adjudication. Do not train an adapter to imitate those
references uncritically.

## Sources and verification

- Course Assignment 6 and individual-assignment general instructions.
- Course Development data dictionary and student dataset briefing.
- Existing team `src/data_guard.py`, `src/prompt.py`, and narrative fingerprints.
- Hugging Face PEFT Quicktour, verified 20 October 2026:
  https://huggingface.co/docs/peft/quicktour
- Hugging Face PEFT checkpoint format, verified 20 October 2026:
  https://huggingface.co/docs/peft/developer_guides/checkpoint

The PEFT documentation describes actual trainable adapter parameters and checkpoint
configuration/weights. A changed chat prompt or selecting another base model is not
evidence of loading such an adapter. Obtain an identified adapter and the compatible
base-model revision before completing the adapted arm under the same evaluation plan.
