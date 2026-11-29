# Baseline: full-complaint engine with prompting only (E1, E2)

- Run: DGX Spark, JupyterHub spark-1338, Open WebUI endpoint, 26 Nov 2026, by Emy.
- Code: branch team/final-kit, commit 8adbf7d (final/run_model.py, final/common.py, prompt full-complaint-v1, temperature 0, seed 42, one case per call). Later kit fixes (080642c) leave this prompt byte-identical.
- Data: final/data/test_sample_100_input_part1/2.jsonl (sha256 e8e5cf67..., 17343cc2...), key sha256 9c959c4d...
- 100/100 answers parsed for both models; 99/100 (Llama) and 100/100 (Qwen) inside the catalog. No context errors on Qwen (prompts 1,131 to 2,085 tokens, answers at most 118).
- Raw per-case results: baseline_llama-3.1-8b-instruct.jsonl and baseline_qwen2.5-32b-instruct-fp8.jsonl (100 distinct cases each, 0 errors). Scores recomputed outside the DGX, and again by an independent auditor with a separate scorer, match score_summary.csv exactly.

## Results (with fraud floor; model-as-is rows in score_summary.csv)

| Field | Trivial baseline | Llama 3.1 8B | Qwen 2.5 32B | Qwen minus Llama, paired 95% CI |
|---|---|---|---|---|
| Product (4) | 46% (always Credit card) | 86% | 84% | −2 [−8, +4], no difference |
| Routing (23 teams in sample) | 24% (right product + most common team for it in the other 900 Test cases) | 21% | 42% | **+21 [+11, +31]** (McNemar 25 vs 4) |
| Fraud | 74% (always No) | 76% | 92% | **+16 [+8, +24]** |
| Fraud recall / precision | | 25/26 · 25/48 | 24/26 · 24/30 | |
| Escalation | 65% (always No) | 57% | 51% | −6 [−14, +2], no difference |
| Next action (28 codes) | 26% (always A01) | 43% | 46% | +3 [−7, +13], no difference |
| All 5 correct | | 4% | 20% | **+16 [+8, +24]** |

## What this shows

1. **Qwen 32B is better where it matters:** +21 points on routing, +16 on fraud and +16 on all five fields, all outside the noise of a 100-case sample. On product, escalation and next action the two models cannot be told apart. Llama 8B's routing is at or below a trivial baseline.
2. **Escalation is a definition mismatch, not only a model weakness.** In the labels, 26 of the 35 escalations are fraud, and non-fraud cases escalate only when harm is high (9 of 74). Our prompt also asked to escalate legal or regulatory claims, collections and repeated contact, so Llama escalated 49 and Qwen 55 of the 74 non-fraud cases. `potential_regulatory` appears in 216 non-escalated Test cases. Prompt v2 fixes the definition.
3. **The fraud floor scores well partly by construction.** In Test_1000 every keyword hit is labelled fraud, and fraud always implies escalation and action A01 (324/324), because the labels come from rules. Here the floor never hurt a field (+10 field hits for Qwen, +4 for Llama). On the held-out set it misrouted merchant "scam" complaints (8 errors); that limitation stands.
4. **Latency is indicative only:** median 6.0 s (Llama) and 14.5 s (Qwen), measured in different time windows on a shared endpoint; Llama's file includes two cold starts of about 150 s.

## Limits

- Labels are synthetic course labels (Test_1000: deterministic rules), not bank decisions.
- n = 100; intervals above are paired, approximate.
- Sample disclosures: the 7 dev_sample_81 cases were removed, but the sample still holds DEV-06688 (TW6/A6 prompted evaluation), case 1430457 (A5 guard smoke runs) and 7 cases from the old A6 0.5B LoRA training pool. This does not bias the untrained 8B/32B models.
- Temperature 0 through Open WebUI is not guaranteed deterministic; a 20-case rerun would measure run-to-run variation.
