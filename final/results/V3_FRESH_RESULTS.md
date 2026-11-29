# v2 vs v3 on 100 fresh cases (pre-registered test)

Freeze: `a20b8bc` (`final/V3_FREEZE.md`). Frozen files (`v3.py`, `common.py`, `score.py`, fresh input and key) are
unchanged at scoring time. Runs, once each, on the DGX:
- Qwen 2.5 32B, prompt v2, Open WebUI, Emy, 28 Nov: 100/100, no errors, median 9.0 s (`f0b2ce4`).
- LoRA adapter `20261126T212833Z` on Qwen 2.5 7B, GPU spark-4694, job 406, Mingyu, 29 Nov: 100/100, no errors,
  input hashes match, adapter sha256 `2f666d0b…` (`973234c`).

Scored by `final/v3.py` → `final/results/v3_score_fresh.csv`.

| Fresh 100 (27 fraud, 38 escalation by label) | v2 frozen | v2 + rules | LoRA alone | **v3** |
|---|---|---|---|---|
| Fraud caught | 25/27 | 25/27 | 23/27 | **25/27** |
| Escalations caught | 28/38 | 29/38 | 23/38 | **29/38** |
| Sent to a person | 47 | 51 | 25 | 51 |
| Escalated with a note | 44/47 | 51/51 | 0/25 | **51/51** |
| Routing | 28% | 28% | 42% | **42%** |
| All 5 correct | 17 | 17 | 30 | **25** |
| Drafts fully correct, not escalated | 12/53 (23%) | 12/49 | 15/75 | 10/49 (20%) |

**Pre-registered rule:** v3 replaces v2 if it catches at least as many fraud and escalation cases and gets more
cases all-5 correct. Fraud 25 = 25, escalations 29 ≥ 28, all-5 25 > 17. **Met: v3 is the presented configuration.**

Paired, exact test, v3 vs v2 on the same 100: routing better (21 cases vs 7, p = 0.01); all-5 better but not
significant (13 vs 5, p = 0.10).

What the gain is and is not:
- v3 routes better, keeps fraud detection, catches one more escalation and writes a note on every escalation.
- The all-5 gain sits mostly in escalated cases (15 of 51), which a person handles anyway. On the cases that would
  get a draft, v3 is not better (20% vs 23%): its next action is weaker there (18/49 vs 22/53 for v2).
- So v3 improves the triage, not the business case for drafting.
- v3 sends 51 of 100 to a person while labels call for 38: the rules and the 32B lean toward escalating.

v2 on all 200 cases (first test + fresh, both run frozen): fraud 49/53, escalations 55/73, routing 34%, all-5 23.5%,
drafts fully correct 29/113 (26%). The first sample was a favorable draw.

Limits: synthetic, rule-generated labels; 100 cases per sample; no human timing test; active prompt injection untested.
