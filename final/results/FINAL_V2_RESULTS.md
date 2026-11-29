# Final test: prompt v2 vs v1 (pre-registered in V2_FREEZE.md, commit 3ceb68c)

- Run once, 26 Nov 2026, DGX spark-1338, qwen2.5-32b-instruct-fp8, prompt full-complaint-v2 (system prompt sha256 29954ac28b09fb37), temperature 0, seed 42. 100/100 parsed, 0 errors.
- Frozen configuration scored: fraud floor + next action from action_lookup.json (training data only).
- Compared with the v1 baseline run on the same 100 cases (baseline_qwen2.5-32b-instruct-fp8.jsonl). Paired 95% intervals; "+a / -b" counts cases v2 got right that v1 missed, and the reverse.

| Field | v1 | v2 | v2 minus v1, 95% CI | +a / -b |
|---|---|---|---|---|
| Escalation | 51% | 79% | **+28 [+17, +39]** | +34 / -6 |
| Fraud | 92% | 92% | 0 | 0 / 0 |
| Fraud recall | 24/26 | 24/26 | | |
| Routing | 42% | 40% | -2 [-6, +2] | +1 / -3 |
| Product | 84% | 80% | -4 [-8, 0] | +0 / -4 |
| Next action | 54% | 54% | 0 [-5, +5] | +3 / -3 |
| All 5 correct | 23% | 30% | +7 [-1, +15] | +11 / -4 |
| Cases escalated (labels: 35) | 80 | 40 | | |
| Median latency | 14.5 s | 8.8 s | | |

## Reading

- Pre-registered expectation met: escalation clearly up (the only difference outside the noise), fraud recall not down, routing unchanged.
- v2 escalates 40 cases instead of 80. The labels escalate 35; human_review_required is Yes for 53.
- Product lost 4 cases and gained none although only the escalation instruction changed; the interval touches zero. Treat as possible run-to-run variation; not significant at n = 100.
- All-5 rises 23% to 30%, but the interval includes zero.

## Cost: escalations missed by v2 (8 of 35; v1 missed 2)

- 6 non-fraud cases that v1 escalated and v2 did not: DEV-03012, DEV-07740, DEV-01901, DEV-05457, DEV-03274, DEV-05560 (labels: high harm without fraud).
- 1 fraud case missed by both versions and by the keyword floor: DEV-04828.
- 1 non-fraud case missed by both: DEV-03536.
- On the dev slice v2 missed 2 of 19. These cases are the input for the limitations section and for any further work.

Labels are synthetic course labels (Test_1000: deterministic rules), not bank decisions. Dev results: score_summary_dev_v1_vs_v2.csv; test: score_summary_test_v1_vs_v2.csv.
