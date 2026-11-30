# Mingyu: position and input for the business case

*Written 26 Nov 2026, before reading Yufei's position or attack results (positions kept independent, as Emy asked).*

## Reconfirmed after the v3 fresh results (29 Nov 2026): NARROW
v3 met its pre-registered rule on 100 fresh cases (all 5 right 25 vs 17, escalations caught 29 of 38 vs 28, fraud
25 of 27 for both), so present v3 for triage with a person on every complaint; but only 10 of 49 non-escalated
drafts were fully right (20%, against a break-even near 37%), so drafting is still unproven and no MVP yet.

## Position on 26 Nov: NARROW
LoRA shows routing can be learned (60 vs 40 for the frozen engine), but it misses more escalations (11 of 35)
and fully correct drafts stay near 30%, below the ~35% break-even. So: keep the fraud and escalation triage
with a person on every complaint, test drafting with a small capped step, and build no MVP yet.

## Text for "[PENDING: Mingyu LoRA results, same base model with and without adapter]"
**LoRA (Mingyu).** Qwen 2.5 7B with a LoRA adapter trained on 2,000 labelled cases beats the same model without
it on routing (28% to 60%) and escalation (44% to 85%), with fraud recall unchanged (24 of 26); it passes the
rule fixed in `configs/final_lora.json`. It also routes better than the frozen engine (60% vs 40%, paired exact
McNemar p = 0.0005). But it sends only 28 complaints to a person and misses 11 of 35 escalations; the frozen
engine misses 8, and the adapter misses all of those 8. Among the complaints it would not escalate, fully correct
drafts are 29 to 32% (95% interval about 20 to 43%), against 28% for the frozen engine. **Effect on the
recommendation:** none on the decision, which stays narrow. It adds one candidate for the capped step: a trained
model for routing only, with the frozen escalation rules and a person on every complaint, tested on fresh cases.
*Run: DGX spark-4694, one NVIDIA GB10 GPU, jobs 403 and 404, adapter `kit_small/20261126T212833Z`, branch
`mingyu/ws-lora`. Training and inference on the GPU; scoring on CPU. One deviation from the kit: batch 1 x
gradient accumulation 8 instead of batch 4 x 2 (batch 4 ran out of memory), same effective batch and steps.*

## Checks on the business case draft (run with AI, as Emy suggested)
- Reproduced from `final_v2_qwen2.5-32b-instruct-fp8.jsonl` (floor + action lookup) with
  `final/lora/business_view.py`: 40 sent to a person, 8 of 35 escalations missed, 17 of 60 non-escalated drafts
  fully correct (95% CI 19% to 41%), field accuracy on those 60 as stated. All match the draft.
- The 2 missed fraud cases (DEV-00923, DEV-04828) are missed by every 32B and 7B run we have, with or without
  LoRA (Llama 8B misses one). A different model does not fix them; they belong in the "fix first" list as
  rule or review cases, which strengthens point 3 of the recommendation.
- Point 3 ("re-test on fresh cases with LoRA") can now be specific: the adapter's gain is routing and product;
  its loss is escalation. Use it for routing, keep escalation with prompt v2 and the keyword rule.
- Speed is not comparable across rows: the 7B runs used the DGX GPU directly (4.2 s per complaint), the 8B and
  32B runs went through the shared model service (6.0 to 14.5 s).
- Every LoRA number is agreement with rule-generated labels that the adapter was trained on; it may be learning
  how the labels were made. This belongs in the limits line next to the LoRA result.
