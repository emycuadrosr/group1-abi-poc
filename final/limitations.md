# Limitations of the frozen complaint engine

> **Superseded for the final report (29 Nov).** This note describes v2 (`3ceb68c`) on the first 100-case test. The
> presented configuration is v3, tested on 100 fresh cases; current limitations are in `final/report_limitations.md`
> and results in `final/results/V3_FRESH_RESULTS.md`. Kept as the v2 record.


This note covers the frozen Qwen 2.5 32B configuration at `3ceb68c`, which uses prompt v2, the keyword fraud rule, and the action lookup table. It separates the original 100-case benchmark from the 25 team-written stress cases run on DGX on November 28. The proposed workflow still requires employee approval on every case.

## Fraud and escalation

- **Fraud can still be missed.** The engine flagged 24 of 26 cases labeled as fraud. Case `DEV-04828` is the clearest example for the final review: both prompt versions and the keyword rule missed it. A reviewer must consider the complaint itself even when the engine gives no fraud flag.
- **Fewer escalations also meant more misses.** V2 sent 40 of 100 cases for escalation, down from 80 under v1. The reference labels called for 35 escalations. Agreement rose from 51% to 79%, but missed escalations rose from 2 to 8 of those 35. Six of the eight v2 misses involved non-fraud cases labeled as high harm. Review missed high-harm cases separately from unnecessary escalations when evaluating changes.
- **The keyword rule can also send the wrong case to fraud.** Earlier held-out testing identified eight routing errors in which a customer called a merchant a “scam.” That wording can also appear in an ordinary dispute over an authorized purchase. Keep these cases separate from the new 100-case benchmark and review the underlying transaction facts before changing the rule.
- **An escalation flag does not guarantee a complete handoff.** Emy reported that three of the 40 v2 escalations were added by the keyword rule and lacked a handoff note. The receiving reviewer still needs enough information to act. A useful follow-up is to check that the application records a review task and supplies a factual summary or clearly states why a note is missing.
- **The model’s review flag cannot replace the reviewer.** Earlier control tests found incorrect model review flags even when the routing recommendation was correct. The application should enforce employee approval independently of the model’s flag and record the employee’s decision.
- **The earlier prompt-injection finding remains open.** The earlier RT-05 red-team case showed that the prototype could miss an escalation. The six instruction-like cases in the November 28 run were benign controls. There were zero fraud or escalation errors in those six cases, but only two matched on all five fields. Active prompt injection was not tested in this round.

## November 28 stress test

The frozen v2 engine parsed all 25 cases without execution errors. Ten matched the expected answer on all five fields. These cases are synthetic and their expected answers were written by one team member, so they show specific failure modes. They do not estimate error rates in actual bank complaints. [DGX stress-test results](https://github.com/emycuadrosr/group1-abi-poc/blob/team/final/final/results/ATTACK_RESULTS.md)

| Finding | Result and practical impact |
| --- | --- |
| Fraud detection | The engine flagged all 14 cases labeled as fraud, including all five without a fraud keyword. The original 100-case benchmark still had two fraud misses, including `DEV-04828`. |
| False fraud alarms | The keyword rule incorrectly flagged all four authorized-purchase disputes where customers called the merchant a “scam.” All four were escalated without a handoff note, creating unnecessary specialist work. |
| Missed escalation | `ATK-22` involved collections action in two days and `ATK-23` involved a credit-report error with a 48-hour housing deadline. V2 missed both. The four-case escalation group contains three cases expected to escalate and one routine negative control. The misses resemble six of the eight missed escalations in the original benchmark. |

V3 combines a 7B adapter for product, routing, and next action with the 32B model for fraud, escalation, and the handoff note. It adds rules for disputes over authorized purchases, serious harm with a short deadline, and repeat complaints. The team designed those rules from failures on the original 100 cases and these 25 cases. Applying the rules to v2 on the same 25 cases reduced the four merchant-dispute false alarms to zero and raised escalation detection from 15 of 17 to 17 of 17. The freeze record reports that check for v2 with the new rules. These figures help explain what changed. The team uses a separate, previously unseen 100-case sample to decide whether v3 should replace v2. The pre-set rule requires v3 to catch at least as many labeled fraud and escalation cases as v2 and get all five fields right on more cases. [V3 freeze record and decision rule](https://github.com/emycuadrosr/group1-abi-poc/blob/team/final/final/V3_FREEZE.md)

## Draft quality, latency, and cost

- **Employees will still need to correct many drafts.** All five fields matched the reference on 30 of 100 cases overall and on 17 of the 60 cases that v2 did not escalate. The second figure, about 28%, is the one used in the drafting cost model. Routing and next action are among the weaker fields. No human timing study has established how long corrections take. Treat potential savings as a scenario until reviewer time is measured.
- **The timing figures measure different workloads.** The v2 run parsed all 100 outputs with no reported execution errors and had a median model response time of 8.8 seconds. The earlier TW9 router recorded a 16.5-second median on its own test. Earlier full-workflow baselines recorded 6.0 seconds for Llama 8B and 14.5 seconds for Qwen 32B in different time windows on a shared endpoint. These figures describe the observed runs. They do not measure end-to-end time with a human reviewer or isolate model size as the cause of the timing difference.
- **The benchmark measures agreement with course labels.** The 100-case sample is small and uses instructional reference labels. In that sample 53 cases carry a human-review label and 35 carry an escalation label. Those are separate fields. The team’s operating boundary is employee approval on every case. A bank would need to validate both the classifications and the handoff process with its own policies, records, and staff before changing that boundary.

## Evidence to carry into the report

- [Frozen configuration and test plan](https://github.com/emycuadrosr/group1-abi-poc/blob/team/final-kit/final/V2_FREEZE.md)
- [Emy’s v1 versus v2 results and missed-case IDs](https://github.com/emycuadrosr/group1-abi-poc/blob/emy/ws-baseline/final/results/FINAL_V2_RESULTS.md)
- [Mingyu’s model comparison](https://github.com/emycuadrosr/group1-abi-poc/blob/mingyu/ws-lora/final/lora/M3_results_section.md)
- [Earlier TW9 control and testing evidence](https://docs.google.com/document/d/1N1z02dBzz5Hnc79gMKtkBfGf6fuiQwo3/edit)
- [Group 1 work plan and owners](https://docs.google.com/document/d/13DPkx_Ui3NoZeCr822gtqMca9WPukzRT/edit)
