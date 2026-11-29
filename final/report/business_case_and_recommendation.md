# Business case and recommendation

Group 1 · ABI Fall 2026 · presented configuration **v3**, frozen at commit `a20b8bc` (branch `team/final`, also `main`).
Numbers recomputed by `final/business_case.py` and `final/v3.py`. Detail: `final/results/V3_FRESH_RESULTS.md`.

## What we built and how we tested it

The engine reads a whole bank complaint and suggests five things: product, which team it goes to (routing), whether it is fraud, whether to escalate it, and the next action. When it escalates, it writes a note for the person who picks it up. A person approves every case.

v3 combines three parts on the course DGX: a small model trained with LoRA (Qwen 2.5 7B) for product, routing and action; a larger model (Qwen 2.5 32B) for fraud, escalation and the note; and simple rules (fraud keywords, short deadlines with serious consequences, repeat complaints).

We tested in two rounds. v2 (32B alone) was frozen and tested on 100 complaints. We then built v3, froze it, wrote down the rule for choosing between v2 and v3, and ran both once on **100 fresh complaints nobody had looked at**. v3 met the rule, so v3 is what we present.

## What we measured (fresh 100 cases)

| Measure | v2 | **v3** | What it means |
|---|---|---|---|
| Fraud caught | 25 of 27 | **25 of 27** | Same; 2 fraud cases still slip through |
| Escalations caught | 28 of 38 | **29 of 38** | 9 urgent cases still missed |
| Complaints sent to a person | 47 | 51 | Labels say 38; the engine leans toward caution |
| Escalations with a handoff note | 44 of 47 | **51 of 51** | Every escalation now explains itself |
| Routing correct | 28% | **42%** | Clear gain (p = 0.01) |
| All 5 fields correct | 17% | **25%** | Gain, not statistically certain (p = 0.10) |
| Drafts fully correct, cases not escalated | 23% | 20% | Drafting did not improve |
| Time per complaint (32B part) | 9.0 s | 9.0 s | Compute is not the bottleneck |

Two more findings:
- **The first test was a lucky draw.** On all 200 complaints, v2 gets routing right 34% of the time and all 5 fields 23.5%, lower than the 40% and 30% from the first 100.
- **Attack cases (25, written by our team):** no fraud was missed, including 5 written without any fraud keyword. The rules fixed the false fraud alarms on "the store is a scam" and the two missed deadline cases, but those cases helped design the rules, so the fresh test is the real check.

Limits stated every time: labels are synthetic and rule-generated, so scores measure agreement with those rules, not real bank performance. 100 cases per test gives wide margins. **We ran no human timing test**; all handling times below are assumptions. Active prompt injection was not tested.

## Cost per complaint

People only: 12 minutes at $45 an hour = **$9.00** (instructor frame, illustrative).

With v3: every escalated complaint (51%) still gets the full 12 minutes. Every other complaint gets a 3-minute check, plus rework when the draft is wrong (80% of them). The open question is how long rework takes.

| If fixing a wrong draft takes... | Run on DGX ($0.54 compute) | Run on a frontier API (about $0.003) |
|---|---|---|
| A full redo, 12 min | $9.74 (loses $0.74) | $9.21 (loses $0.21) |
| A partial fix, 4 min | $7.40 (saves $1.60) | $6.87 (saves $2.13) |

Break-even with a full redo: at least **37%** of drafts fully correct on DGX (25% on the API). We measured 20%. With a quick fix, it pays at any accuracy we saw. The API column assumes a frontier model does at least as well as ours; we did not test that.

**Plain reading:** the money depends on how long a person takes to fix a draft, and on how many cases are escalated. Compute is cents; staff minutes are dollars.

## Recommendation: NARROW

All three team members reached this independently.

1. **Continue: fraud flagging and escalation triage, with a person on every complaint.** We justify this by **risk, not cost**: triage saves little staff time, but it catches fraud (25 of 27, plus all 14 in the attack set) and urgent complaints, and every escalation now comes with a note. It adds a check; it replaces none.
2. **Not proven: drafting the full complaint record.** Even v3 gets only 1 in 5 drafts fully right. Whether drafting saves money depends on one number nobody has measured: how long a person takes to fix a wrong draft.
3. **Fund a small, capped step to get that number,** not an MVP build:
   - Measure real fix time on a small set of drafts, with bank staff.
   - Fix the misses first: 2 fraud cases and 9 escalations on the fresh test. Missing fraud is non-negotiable.
   - Reduce over-escalation (51 sent vs 38 needed), which is also a cost.
   - Test active prompt injection.
4. **What would change the decision:**
   - Advance drafting if fully correct drafts reach about 37% or more, fixes are measured as quick, and no fraud is missed.
   - Keep triage only if fixes turn out to be a full redo.
   - Pause if triage cannot reach zero missed fraud even with the rules and human review.

**Alternatives we considered.** *Advance* rests on an assumed fix time, not a measured one. *Pause* would throw away the triage gains and would not produce the missing number. *Pivot* does not apply: the problem stayed the same; what changed is which part of the solution showed value. **Possible dissent:** pause, because 2 of 27 fraud cases are missed. Our answer: in the next step a person reviews every complaint, so the engine only adds a check.

**Bottom line:** the patent was an opportunity, not proof. Our evidence supports continuing triage for risk reasons and spending a little to find out whether drafting pays.

## Evidence on GitHub

- Presented configuration and test plan: `final/V3_FREEZE.md`; results: `final/results/V3_FRESH_RESULTS.md`
- v2 first test: `final/results/FINAL_V2_RESULTS.md`; LoRA: `final/lora/M3_results_section.md`
- Attack cases: `final/results/ATTACK_RESULTS.md`; limitations: `final/report_limitations.md`
