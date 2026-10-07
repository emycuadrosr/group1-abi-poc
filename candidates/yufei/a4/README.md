# Candidate baseline complaint probe

This bounded candidate contribution is a strict structured-output validator with an optional Chat Completions case runner. The validator checks a seven-field JSON result; the runner can send five **synthetic** complaints to a compatible model endpoint and save raw responses, latency, parsed fields, and validation errors in JSON Lines. It does not decide routing or perform a banking action.

On 7 October 2026, five cases were sent through the course DGX Spark Open WebUI with displayed model ID `llama-3.1-8b-instruct`. The copied responses and chat links are in `evidence/dgx_webui_results.jsonl` within the team candidate folder. All five responses passed this script's JSON validator when checked locally; three of five issue labels matched the case author's provisional expectations. The two additional cases cover credit-card billing disputes, and both received the provisional `billing` label. One recommended an unsupported three-business-day response deadline, so a valid format and plausible category did not guarantee a fully grounded recommendation. The model was exercised through the browser UI; the validator was exercised on its captured outputs. The UI did not expose generation defaults, model revision, or quantization.

Run with Python 3.10 or later; no third-party packages are needed:

```bash
python3 baseline_probe.py \
  --base-url http://127.0.0.1:8000/v1 \
  --model EXACT_SERVED_MODEL_ID \
  --output evidence/dgx_baseline.jsonl
```

If authentication is required, set an environment variable and pass `--api-key-env VARIABLE_NAME`. Record the exact model ID, serving software/version, model revision or digest, quantization, endpoint URL, temperature, max tokens, and candidate commit separately. The script records the request settings in each row but cannot discover the server's model revision or quantization. Never put real customer data or credentials in the cases file or committed evidence.

`valid=true` means only that the response has the required JSON shape and allowed labels. It does **not** mean the classification, urgency, summary, or recommendation is factually correct. A team reviewer must compare each output with the complaint and decide whether the candidate is useful. Nonzero exit status means at least one case failed the request or validation.

To reproduce the controlled local checks:

```bash
python3 -m unittest discover -s tests -v
```

If the team later wants to test the optional HTTP case runner on DGX, check out the candidate commit there and run it against an authorized compatible endpoint. If the course environment uses a different API, adapt only the `call_model` transport while retaining case IDs, raw-output capture, and strict validation. This additional run is not necessary to verify the environment-independent validator used for this assignment.

Team-fit limit: the original probe was designed before the team's current credit-card billing-dispute intake scope was visible. Two of the original cases concern other banking tasks, and the five `issue` values are not the team's two routing destinations. The two later card-dispute cases improve scope coverage but are too few for an accuracy estimate. The reusable candidate is the strict JSON validation and evidence-capture pattern. The team should adapt the schema, human-review rules, and cases to its approved routing contract before adopting it; these DGX results are diagnostic examples, not a benchmark of the current PoC.
