# v2 vs v3 on 100 fresh cases (pre-registered test)

Freeze: `a20b8bc` (`final/V3_FREEZE.md`). Frozen files (`v3.py`, `common.py`, `score.py`, fresh input and key) are
unchanged at scoring time. Runs, once each, on the DGX:
- Qwen 2.5 32B, prompt v2, Open WebUI, Emy, 28 Nov: 100/100, no errors, median 9.0 s (`f0b2ce4`).
- LoRA adapter `20261126T212833Z` on Qwen 2.5 7B, GPU spark-4694, job 406, Mingyu, 29 Nov: 100/100, no errors,
  input hashes match, adapter sha256 `2f666d0b…` (`973234c`).

Scored by `final/v3.py` → `final/results/v3_score_fresh.csv`.

| Fresh 100 (27 fraud, 38 escalation by label) | Rules only (no model) | v2 frozen | v2 + rules | LoRA alone | **v3** |
|---|---|---|---|---|---|
| Fraud caught | 22/27 | 25/27 | 25/27 | 23/27 | **25/27** |
| Fraud flagged on non-fraud cases | 0 | | | | 9 |
| Escalations caught | 23/38 | 28/38 | 29/38 | 23/38 | **29/38** |
| Escalated to a specialist | 28 | 47 | 51 | 25 | 51 |
| Escalated with a note | (none) | 44/47 | 51/51 | 0/25 | **51/51** (44 model notes + 7 rule notes) |
| Routing | n/a | 28% | 28% | 42% | **42%** |
| All 5 correct | n/a | 17 | 17 | 30 | **25** |
| Drafts fully correct, not escalated | n/a | 12/53 (23%) | 12/49 | 15/75 | 10/49 (20%) |

"Rules only" = the fraud keyword rule plus the deadline and repeat-complaint rules, no model. It cannot route or
draft. "Escalated to a specialist" means sent to the escalation path; a person still approves every case.

**Pre-registered rule:** v3 replaces v2 if it catches at least as many fraud and escalation cases and gets more
cases all-5 correct. Fraud 25 = 25, escalations 29 ≥ 28, all-5 25 > 17. **Met: v3 is the presented configuration.**

Paired, exact test, v3 vs v2 on the same 100: routing better (21 cases vs 7, p = 0.01); all-5 better (13 vs 5,
p = 0.10, which could be chance). These p-values were not part of the pre-registered rule and are not corrected for
looking at several fields.

**What the model adds over rules alone (fraud).** On the fresh 100, 5 labeled fraud cases contain no fraud keyword;
the keyword rule catches none of them and v3 catches 3. That is the model's measured margin: 3 more fraud catches,
at the cost of 9 non-fraud cases flagged as fraud. Those 9 are not adjudicated; in the November held-out test, 6
similar keyword-free cases the model added were judged fraud by a blind Qwen 32B review (AI, not human). Caution:
the course fraud labels are themselves rule-generated, which flatters a keyword rule.

**The adapter also dropped on new cases.** LoRA alone went from routing 60% and all-5 43% on the first test (where it
was also adopted) to 42% and 30% here. The fresh numbers are the ones to use.

**By product (v3, fresh 100; small groups, read as signals):**

| Product | Cases | Routing right | All 5 right | Fraud caught | Escalations caught | Escalated without need |
|---|---|---|---|---|---|---|
| Credit card | 46 | 16 (35%) | 9 | 8/9 | 9/14 | 11 |
| Bank account or service | 40 | 20 (50%) | 12 | 10/10 | 13/15 | 7 |
| Prepaid card | 8 | 4 | 3 | 3/4 | 3/4 | 4 |
| Money transfers | 6 | 2 | 1 | 4/4 | 4/5 | 0 |

Credit card, the largest group, routes worst and gets the most unneeded escalations. LoRA part median 4.2 s per case.

What the gain is and is not:
- v3 routes better, keeps fraud detection, catches one more escalation and writes a note on every escalation.
- The all-5 gain sits mostly in escalated cases (15 of 51), which a person handles anyway. On the cases that would
  get a draft, v3 is not better (20% vs 23%): its next action is weaker there (18/49 vs 22/53 for v2).
- So v3 improves the triage, not the business case for drafting.
- v3 sends 51 of 100 to a person while labels call for 38: the rules and the 32B lean toward escalating.

v2 on all 200 cases (first test + fresh, both run frozen): fraud 49/53, escalations 55/73, routing 34%, all-5 23.5%,
drafts fully correct 29/113 (26%). The first sample was a favorable draw.

Limits: synthetic, rule-generated labels; 100 cases per sample; no human timing test; active prompt injection untested.

## Frontier model comparison (Claude, in a chat, 2 Dec)

Same 100 fresh complaints, same prompt v2 and catalog, narratives only (no labels), 4 batches of 25 in one new chat
outside the project; answers saved verbatim in `final/frontier/answers/`; scored by `final/frontier/score_frontier.py`
→ `final/results/frontier_score_fresh.csv`. A chat is not as controlled as an API call (no temperature setting,
batched context), so read this as an indicative comparison.

| Fresh 100 | v2 (32B, floor + lookup) | Claude chat, same post-processing | v3 |
|---|---|---|---|
| Product | 80 | **87** | 81 |
| Routing | 28 | 34 | **42** |
| Fraud caught / false flags | 25/27 · 9 | 23/27 · 6 | 25/27 · 9 |
| Escalations caught / sent to a specialist | 28/38 · 47 | 29/38 · 47 | 29/38 · 51 |
| Next action | 52 | 50 | 49 |
| All 5 correct | 17 | 19 | **25** |
| Drafts fully correct, not escalated | 12/53 | 9/53 | 10/49 |

Reading: a frontier model does about as well as our 32B (a little better on product and with fewer fraud flags, a
little worse on catching fraud), and our small LoRA model still routes better. No model gets near the 37% drafting
break-even. This supports the ceiling finding: the labels depend on form fields that are not in the complaint text,
so a stronger model does not fix drafting. Cost at our measured tokens: about $0.003 (Sonnet-class) to $0.007
(Opus-class) per complaint, against $0.54 on the DGX in the instructor's frame; either way, cents next to $9.00 of
staff time. Sending complaint text to an outside API needs the bank's approval.
