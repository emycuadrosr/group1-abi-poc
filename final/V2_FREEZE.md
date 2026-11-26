# Prompt v2 freeze and pre-registered test (26 Nov 2026)

Written and committed BEFORE prompt v2 is run on the 100-case test sample.

## Dev evidence (61 Test_1000 cases outside the sample, Qwen 2.5 32B, DGX, 26 Nov)

| With fraud floor | v1 | v2 |
|---|---|---|
| Escalation | 30/61 (49.2%) | 48/61 (78.7%) |
| Escalation recall | 19/19 | 17/19 |
| Cases escalated (labels: 19) | 50 | 28 |
| Fraud | 53/61 (86.9%) | 55/61 (90.2%) |
| Fraud recall / precision | 15/16 · 15/22 | 15/16 · 15/20 |
| Routing | 23/61 | 22/61 |
| All 5 correct (floor) | 8/61 | 16/61 |
| All 5 correct (floor + action lookup) | 9/61 | 20/61 |
| Median latency | 14.8 s | 8.8 s |

Pre-set rule from PROMPTS.md: adopt v2 only if it improves escalation on dev without lowering fraud recall. Met: escalation +18 cases, fraud recall unchanged (15/16). Cost: 2 of 19 label escalations missed (non-fraud, high harm). Known gap: 5 of 28 escalated cases are escalated by the fraud floor and carry no handoff note.

## Frozen configuration for the final test

- Model qwen2.5-32b-instruct-fp8; prompt full-complaint-v2 (system prompt sha256 prefix in the commit message); temperature 0, seed 42.
- Fraud floor on; next action from action_lookup.json (built from training data only).
- Code: this commit on team/final-kit. No change to prompt, floor or lookup after this commit.

## Pre-registered test

- Run once on final/data/test_sample_100_input_part1/2.jsonl with --tag final_v2 --prompt v2.
- Report against the v1 baseline (emy/ws-baseline) with paired 95% intervals, for every field and all-5, whatever the result.
- Expectation from dev, not a target: escalation clearly up, fraud recall not down, routing unchanged.
- Labels are synthetic course labels; the 100 cases are never used to tune anything.
