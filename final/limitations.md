# Limitations of the frozen complaint engine

This draft covers the Qwen 2.5 32B configuration that the team froze at `3ceb68c`: prompt v2, the keyword fraud rule, and the action lookup table. Emy ran it once on a 100-case sample from the course test file. The results below measure agreement with course reference labels. Every case still requires employee approval in the proposed workflow.

## Fraud and escalation

- **Fraud can still be missed.** The engine flagged 24 of 26 cases labeled as fraud. Case `DEV-04828` is the clearest example for the final review: both prompt versions and the keyword rule missed it. A reviewer must consider the complaint itself even when the engine gives no fraud flag.
- **Fewer escalations also meant more misses.** V2 sent 40 of 100 cases for escalation, down from 80 under v1. The reference labels called for 35 escalations. Agreement rose from 51% to 79%, but missed escalations rose from 2 to 8 of those 35. Six of the additional misses involved non-fraud cases labeled as high harm. Review missed high-harm cases separately from unnecessary escalations when evaluating changes.
- **The keyword rule can also send the wrong case to fraud.** Earlier held-out testing identified eight routing errors in which a customer called a merchant a “scam.” That wording can also appear in an ordinary dispute over an authorized purchase. Keep these cases separate from the new 100-case benchmark and review the underlying transaction facts before changing the rule.
- **An escalation flag does not guarantee a complete handoff.** Emy reported that three of the 40 v2 escalations were added by the keyword rule and lacked a handoff note. The receiving reviewer still needs enough information to act. A useful follow-up is to check that the application records a review task and supplies a factual summary or clearly states why a note is missing.
- **The model’s review flag cannot replace the reviewer.** Earlier control tests found incorrect model review flags even when the routing recommendation was correct. The application should enforce employee approval independently of the model’s flag and record the employee’s decision.
- **The earlier prompt-injection finding remains open.** The earlier RT-05 red-team case showed that the prototype could miss an escalation when a complaint contained instruction-like text. Results on the new Y1 cases are pending. Benign instruction-like controls can provide limited input-isolation evidence. A pass on those controls cannot establish resistance to active prompt injection.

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
