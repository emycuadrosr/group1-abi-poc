# Baseline: full-complaint engine with prompting only (E1, E2)

- Run: DGX Spark, JupyterHub spark-1338, Open WebUI endpoint, 26 Nov 2026, by Emy.
- Code: branch team/final-kit, commit 8adbf7d (final/run_model.py, final/common.py, prompt full-complaint-v1, temperature 0, seed 42, one case per call).
- Data: final/data/test_sample_100_input_part1/2.jsonl (sha256 e8e5cf67..., 17343cc2...), key sha256 9c959c4d...
- 100/100 answers parsed for both models. No context errors on Qwen (4,096-token window).

| Field | Trivial baseline | Llama 3.1 8B + floor | Qwen 2.5 32B + floor |
|---|---|---|---|
| Product (4) | 46% (always Credit card) | 86% | 84% |
| Routing (23 teams in sample) | 32% (right product + its most common team) | 21% | 42% |
| Fraud | 74% (always No) | 76% | 92% |
| Fraud recall | | 25/26 | 24/26 |
| Fraud precision | | 25/48 | 24/30 |
| Escalation | 65% (always No) | 57% | 51% |
| Next action (28 codes) | 26% (always A01) | 43% | 46% |
| All 5 correct | | 4% | 20% |
| Median latency | | 6.0 s | 14.5 s |

Model-as-is rows are in score_summary.csv. With Qwen the fraud floor raises fraud recall from 19/26 to 24/26.

Reading: Qwen 32B doubles routing and cuts false fraud alarms; both models over-escalate (Qwen escalates 80 cases, labels say 35), worse than always answering No.
Labels are synthetic course labels (Test_1000: deterministic rules), not bank decisions.
Raw per-case results: baseline_llama-3.1-8b-instruct.jsonl and baseline_qwen2.5-32b-instruct-fp8.jsonl (100 distinct cases each, 0 errors). Scores recomputed from them outside the DGX match score_summary.csv exactly.
