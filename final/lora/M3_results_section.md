# Results and the 8B vs 32B vs LoRA experiment

> **Update, 29 Nov (fresh test).** These numbers are from the first 100-case test, the same cases the adapter was
> adopted on. On 100 fresh cases the adapter alone scored routing 42% (not 60%) and all 5 fields 30% (not 43%), and
> the presented configuration (v3) uses it only for product, routing and action. The break-even is now about 37%.
> On fresh cases the adapter alone also caught fewer escalations (23 of 38) and fraud cases (23 of 27) than the
> 32B, which is why v3 takes those fields from the 32B. See `final/results/V3_FRESH_RESULTS.md`.


*Mingyu, 26 Nov 2026. Branch `mingyu/ws-lora`. Prompting runs by Emy (branch `emy/ws-baseline`), LoRA runs by
Mingyu (DGX jobs 403 and 404). Every number is agreement with synthetic course labels on the same 100 test
complaints; one complaint is one percentage point.*

## What we tried
Management asked whether a small model trained on our own cases could beat prompting a larger one. Every
option answered the same 100 complaints and was checked on the same five answers: product, routing team,
fraud yes/no, escalation yes/no and next action.

- **Prompting.** Llama 3.1 8B and Qwen 2.5 32B on the lab's model service, with our first prompt (v1). Then
  the team's frozen engine: Qwen 32B with a narrower escalation instruction (prompt v2) and a lookup table for
  the next action.
- **LoRA.** We trained a small add-on (an "adapter", 0.07% of the model's weights) for Qwen 2.5 7B on 2,000
  labelled training complaints, none of which are in the test set. Training ran on one DGX Spark GPU for 67
  minutes. We compared the same 7B model with and without the adapter, as the team's rule requires.

The rule was written down before the result: keep the adapter only if it beats the same model without it on
routing and escalation and catches at least as many fraud cases. Every row below uses the keyword fraud rule.

## What happened

| Approach | Routing | Escalation | Fraud | Product | Next action | All 5 right | Fraud caught | Escalations missed | Sent to a person |
|---|---|---|---|---|---|---|---|---|---|
| Llama 3.1 8B, prompt v1 | 21 | 57 | 76 | 86 | 43 | 4 | 25/26 | 2/35 | 74 |
| Qwen 2.5 32B, prompt v1 | 42 | 51 | 92 | 84 | 46 | 20 | 24/26 | 2/35 | 80 |
| Qwen 2.5 32B, frozen engine (v2 + lookup) | 40 | 79 | 92 | 80 | 54 | 30 | 24/26 | 8/35 | 40 |
| Qwen 2.5 7B, no adapter | 28 | 44 | 93 | 83 | 32 | 11 | 24/26 | 1/35 | 89 |
| **Qwen 2.5 7B + LoRA** | **60** | **85** | **94** | **92** | **57** | **43** | 24/26 | **11/35** | 28 |

**The adapter passed the rule.** Against the same model it fixed 36 routing answers and broke 4, fixed 51
escalation answers and broke 10, and caught the same 24 of 26 fraud cases. It also beat the frozen engine on
routing (60 vs 40, a gap well outside the noise of 100 cases) and on fully correct answers (43 vs 30).

**Its weakness is the one that matters most for a bank: missed escalations.** The adapter sent only 28
complaints to a specialist where the labels send 35, and missed 11 of them. These include all 8 that the frozen
engine misses, plus three more. Both systems miss the same two fraud cases.

## What it means
- On these labels, training teaches a small model our routing far better than instructions teach a large one.
  Prompting the 7B model alone got routing right 28 times in 100; trained, 60.
- It does not change the business case. Among the complaints it would not escalate, fully correct drafts are
  29 to 32% (95% interval about 20 to 43%), against 28% for the frozen engine and a break-even near 35%. Routing
  improves, but next action and escalation still keep most drafts from being right.
- It is not safe on its own. It misses more escalations than the frozen engine, so a person must still review
  every complaint, and the escalation decision should not come from the adapter.
- Caution: the labels come from rules, and the adapter is trained on the same rules. It is partly learning
  how the course labels were generated, which prompting cannot do. One run, 100 cases, no handoff notes. One
  change from the kit: training used one complaint at a time instead of four, because four ran out of memory.
- For the next team: test a trained model for routing with the frozen escalation rules and a person on top,
  on fresh cases; add escalation examples to training; write reference handoff notes so it can learn to write
  them.
