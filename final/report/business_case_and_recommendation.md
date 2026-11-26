# Business case and recommendation (draft for team decision)

Group 1 · ABI Fall 2026 · frozen configuration at commit `3ceb68c` (branch `team/final-kit`)
Numbers recomputed by `final/business_case.py` → `final/results/business_case.csv`.

## What we measured

We ran the frozen engine (Qwen 2.5 32B on the course DGX, prompt v2, a keyword fraud rule, and an action lookup table) once on 100 held-out complaints it had never seen.

| Measure | Result | What it means |
|---|---|---|
| Fraud caught | 24 of 26 | The fraud rule works, but 2 fraud cases still slipped through |
| Escalation agreement | 79% (+28 points vs the plain model) | Clear gain over the starting point |
| Complaints sent to a person | 40 of 100 | Labels say 35 should go; the engine sends more to be safe |
| Escalations missed | 8 of 35 | Too many for a bank to accept without a human check |
| Complaints not escalated whose draft was fully correct (all 5 fields) | 17 of 60, 28% (95% CI 19% to 41%) | Most drafts still need a fix |
| Field accuracy on those 60 | product 80%, fraud 98%, escalation 87%, next action 45%, routing 40% | Routing and next action are the weak spots |
| Speed and size | 8.8 s per complaint, about 1,341 tokens in and 56 out | Compute is not the bottleneck |

Limits stated every time: the labels are synthetic and rule-generated, so these scores measure agreement with those rules, not real bank performance. 100 cases gives wide confidence intervals. All handling times below are assumptions; **we ran no human timing test**.

## Cost per complaint

People only: 12 minutes at $45 an hour = **$9.00** (instructor frame, illustrative).

With the engine: every escalated complaint still gets the full 12 minutes. Every other complaint gets a 3-minute check, plus rework when the draft is wrong. The open question is how long rework takes.

| If fixing a wrong draft takes... | Run on DGX ($0.54 compute) | Run on a frontier API (about $0.003) |
|---|---|---|
| A full redo, 12 min | $9.36 (loses $0.36) | $8.82 (saves $0.18) |
| A partial fix, 4 min | $6.78 (saves $2.22) | $6.24 (saves $2.76) |

Break-even: with full redo, the engine pays only if at least **35%** of drafts are fully correct on DGX (25% on the API). We measured 28%, so we are right at the edge and inside the uncertainty. With a partial fix, it pays at any accuracy we saw. The API column assumes a frontier model is at least as accurate as Qwen 32B; we did not test that.

**Plain reading:** the money depends far more on how long a person takes to fix a draft than on the model or the hardware. Compute is cents; staff minutes are dollars.

## Recommendation (proposed, the team decides)

**Narrow: continue the triage, test the drafting cheaply, do not build an MVP yet.**

1. **Continue: fraud flagging and escalation triage.** We justify this by **risk, not cost**. Triage alone saves very little staff time (deciding the route takes seconds; the TW10 estimate was about 10 seconds). Its value is catching fraud and urgent complaints that could otherwise wait in the queue. It improved clearly over the plain model (escalation +28 points, fraud 24 of 26), and it adds a check on top of the human review; it does not replace one.
2. **Not proven: full drafting of the complaint record.** Only 28% of drafts were fully right (routing 40%, next action 45%). Whether drafting saves money depends on one number we have not measured: how long a person takes to fix a wrong draft. A full redo loses money on the DGX; a quick fix would save about $2 per complaint.
3. **Fund a small, capped step to get that number:**
   - A person still reviews every complaint. The engine flags and suggests; it never decides.
   - Measure real fix time on a small set of drafts.
   - Fix the 2 missed fraud cases and the 8 missed escalations first. Missing fraud is non-negotiable: no saving makes up for it.
   - Re-test on fresh cases with LoRA (Mingyu) and on attack cases (Yufei).
4. **What would change the decision:**
   - Advance drafting if fully correct drafts reach about 35% or more, fixes are measured as quick, and no fraud is missed.
   - Drop drafting and keep triage only if fixes turn out to be a full redo.
   - Pause everything if triage cannot reach zero missed fraud even with the rule and human review.

**Alternatives we considered.** *Advance* rests on an assumed fix time, not a measured one. *Pause* would throw away the triage gains and would not produce the missing number. *Pivot* does not apply: the problem stayed the same; what changed is which part of the solution showed value. **Possible dissent:** pause, because a system that misses 2 of 26 fraud cases should not continue. Our answer: in the next step a person reviews every complaint, so the engine only adds a check.

**Bottom line:** the patent was an opportunity, not proof. Our evidence supports continuing triage for risk reasons and spending a little to find out whether drafting pays.

## Pending inputs that can change this section

- [PENDING: Yufei attack-case results on the frozen config]
- [PENDING: Mingyu LoRA results, same base model with and without adapter]
- [CONFIRM: team agrees on "narrow" before Dec 2]
