## Limitations, controls and handoff

*Draft by Yufei Cai; updated 29 Nov to the presented configuration (v3) and the fresh 100-case test.*

An employee approves every case. The engine only suggests, and every limit below assumes that control stays in place.

**Fraud and urgent cases can still be missed.** On 100 fresh complaints, v3 caught 25 of 27 cases labeled as fraud and 29 of 38 labeled for escalation, so 2 fraud cases and 9 urgent cases would rely on the reviewer alone. Reviewers should read the complaint itself and check for serious harm and deadlines before accepting a "no escalation" suggestion.

**It escalates more than needed.** v3 sent 51 of 100 complaints to the escalation path; the labels call for 38. That protects against misses but costs specialist time. Credit card complaints, the largest group, had the most unneeded escalations (11 of 32) and the weakest routing (35%).

**The model's added value over simple rules is real but small and partly unverified.** Fraud keywords alone caught 22 of 27 fraud cases with no false alarms. v3 caught 3 of the 5 fraud cases that use no keyword, and flagged 9 other cases as fraud that nobody has adjudicated. The course labels are themselves rule-generated, which flatters a keyword rule.

**Notes on escalated cases.** All 51 escalations carry a note: 44 written by the model and 7 short rule notes that only say which rule fired. A rule note tells the reviewer why the case was escalated, not what happened.

**Stress test.** In 25 team-written cases run on the DGX, the engine missed no fraud, including 5 cases written without fraud keywords (measured on v2, which uses the same fraud logic as v3). It also showed two failures that shaped v3's rules: calling a store a "scam" was treated as fraud, and two cases with short deadlines were not escalated. Because those cases helped design the rules, the fresh test, not the stress test, is the evidence for v3. The six cases with instruction-like text were harmless controls: **active prompt injection has not been tested.**

**Results moved on new cases.** The first 100-case test was a favorable draw. On fresh cases, routing fell from 40% to 28% for v2 and from 60% to 42% for the LoRA adapter. Any next step should expect further movement on real data.

**What the labels and timing can and cannot show.** Both test sets use synthetic course labels, so scores measure agreement with the course's rules, not the bank's decisions. No one has measured how long an employee takes to fix a wrong draft, and that number decides the business case. Privacy, security review and bias testing on real customers have not been done.

**Handoff.** Emy, who did not write the runbook, reproduced one frozen v2 case on the DGX using only the runbook, and got the identical answer (record in `final/handoff/Y3_RERUN_RECORD.md`). Two instructions were missing and are being fixed. A runbook for v3 itself, which needs the LoRA adapter on the GPU, is still to be written and tested.

Evidence: [v3 results](results/V3_FRESH_RESULTS.md), [v3 freeze and decision rule](V3_FREEZE.md), [stress test](results/ATTACK_RESULTS.md), [handoff record](handoff/Y3_RERUN_RECORD.md).
