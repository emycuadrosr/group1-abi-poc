# TW9 freeze record (written 11 Nov 2026 ~15:15 ET, after job 340 was submitted, before any of its results were read)

## Frozen prototype
- Repo github.com/emycuadrosr/group1-abi-poc. System code = a7193fd (team/tw8-controlled; 113fa4f adds evidence only).
  Evaluation branch team/tw9-freeze 67299dd adds only tools/tw9 (runner) and the A9 memoisation helper; src/, candidates/, tests/ identical to a7193fd.
- Model: Llama 3.1 8B Instruct, /mnt/nas/models/approved/llama-3.1-8b-instruct, local bf16, greedy, max_new_tokens 600, no adapter.
- Prompt prompted-v1 (sha256 5fcc685f... per Mingyu and Yufei A9). Rules: authority-gate-v1 (7-term fraud floor; legal-language and thin-narrative review triggers; model review flag ignored, R3); strict gate a7-human-confirmation-v1 (Yufei); reviewer-vigilance-v2; a8-durable-audit-v1. Default policy review_all; the held-out run uses rule_triggers only to observe what the system escalates on its own (queue proposal is identical under both policies).
- Minimum repair before evaluation: none. The four A9 rules, Mingyu's C1-C8 wiring and any prompt change are a separately versioned corrective iteration, not this version.

## Evaluation boundary
- Course held-out file ABI_Bank_Complaints_Heldout_Evaluation_1500.csv (sha256 813b722f55ed4a94...), all 1,500 narratives match data/heldout_narrative_sha256.txt (frozen since TW5).
- In scope: product Credit card AND issue Billing disputes = 136 rows (103 Billing, 33 Fraud & Security). Subset file sha256 142e9ed4...; DGX job 340, spark-1338.
- Model input: narrative only. Labels are rule-generated course reference outputs (label_provenance); reported as agreement with the course reference, not bank performance.

## Pre-registered reference points (computed before job 340 results)
- Rule only (this repo's 7-term floor) on the 136: 128/136 = 94.12%. By stratum: C (no fraud text, Billing) 95/95; B (fraud text, Fraud) 33/33; A (fraud text, Billing = P3 subgroup) 0/8.
- Majority class 103/136 = 75.74%.

## Prediction from the architecture (written before results)
The course routing label is Fraud iff fraud_indicator = Yes, which tracks fraud wording. Under the frozen gate the model can ADD a case to Fraud but never remove one. Therefore on this benchmark:
- stratum A (8) stays wrong whatever the model says (floor holds Fraud; at most an advisory reaches the reviewer);
- stratum B (33) stays right;
- the model can only change stratum C, and only by adding false Fraud proposals.
So the frozen system's queue agreement is at most 128/136 and its expected value cannot show on this metric; the measurable quantities are (1) how many of the 95 C cases the model wrongly adds to Fraud, (2) advisory disagreement on the 8 A cases, (3) escalation behaviour, latency, parse and degradation rates.

## Decision rules fixed before results
- Queue agreement below 128/136 = the model adds error the rule does not make on this benchmark; report each added case.
- Fraud & Security recall must stay 33/33 (architecturally guaranteed; any miss = control failure).
- Latency against the TE3 criterion p95 <= 10 s.
- None of these results is retuned against: any change after reading them is a new version.

## Addendum, 11 Nov ~15:25 ET (still before any job-340 output was read)
Independent review found two errors in this record; both verified locally and corrected here (original text kept above):
1. "Fraud iff fraud_indicator = Yes" is wrong. The 8 stratum-A cases have fraud_indicator = Yes and are labelled Billing.
   What holds: the 7-term keyword hit matches fraud_indicator on 136/136, and every Fraud label has a keyword hit, so the
   conclusion stands: queue agreement is capped at 128/136 and the model can only add error on stratum C.
2. "Queue proposal identical under both policies" is wrong. Under review_all, if the strict gate returns manual_intake
   (timeout, invalid reply), the proposed queue is set to None (src/intake_app.py lines 253-255). Fraud & Security recall
   33/33 is architecturally guaranteed only under rule_triggers; for the team default, a review_all queue must be rebuilt
   from strict_gate.status in the log and reported.
Additional pre-registered reference, rule-only escalation vs course escalation_required on the 136: 58 positives; rule
triggers flag 29 cases and catch 21/58; 27 of the 37 misses carry a fraud keyword (the floor routes but does not trigger
review). Under review_all, escalation recall is 58/58 by construction.
What job 340 can establish: added Fraud errors on C, advisory disagreement on the 8 A cases, reply validity, degraded
rate, latency. What it cannot establish: model value on keyword-free fraud (zero such labels in the set) or the
RT-05 / RT-07 / RT-11 failure class.
