# Live demo plan for v3 (Dec 9) — proposal by Mingyu

Question from Emy: can one complaint go through v3 live, given that the LoRA part needs a Slurm GPU job?

## What the timing allows (measured 30 Nov, `RUNBOOK_v3.md` dry run)
| Step | Time | Where |
|---|---|---|
| LoRA job: queue | about 1 s when spark-4694 is free; unknown if someone holds the GPU | Slurm |
| LoRA job: load the 7B model and adapter | about 80 s | spark-4694 GPU |
| LoRA job: answer one complaint | about 5 s | spark-4694 GPU |
| 32B part through Open WebUI | 9 to 16 s per complaint (frozen fresh run) | DGX service |
| v3 rules and check | under 1 s | any terminal |

So one complaint end to end takes about 2 minutes, almost all of it loading the model. That is fine to show, but
only if the GPU is free at that minute, and we cannot control that on a shared lab machine.

## Proposal: live with a safety net, in three layers
1. **Live, started early.** At the start of our slot (or two minutes before), submit the LoRA job for the demo
   complaint (`sbatch final/handoff/v3_one_case/lora_one_case.sbatch`). While it loads, explain the complaint and
   the design. Then run the 32B part live (about 15 s) and the check (`check_v3_case.py`), which prints the v3
   answer next to the frozen one. The panel sees a real GPU job id, the log and the answer.
2. **Pre-run fallback.** The same morning, run the LoRA part once for the demo complaint and keep its output
   (`final/results/runbook_...jsonl`) and log. If the live job is still pending, say so, show `squeue`, and use
   the morning output for the LoRA fields; run the 32B part and the rules live as planned. The panel still sees
   the live model call and the live rules.
3. **Recorded backup.** A 3-minute screen recording of the whole runbook (submit, `squeue`, log, 32B call, check
   result), made a day or two before, plus one slide with the expected answer table from `RUNBOOK_v3.md`. Use it
   only if the DGX, the VPN or Open WebUI is down.

Demo complaint: **DEV-06938** (the runbook case). It shows each part's job in one example: the 32B finds fraud
without any fraud keyword, the LoRA fixes the routing that v2 got wrong, and the note comes from the 32B. A second,
quieter case for questions: DEV-03998 (Card Pricing & Fees, no escalation), where v2's routing was also wrong and
v3's answer is fully right.

## Checks before Dec 9 (owner in brackets, to agree)
- Run layer 1 once from the demo laptop under demo conditions: VPN, JupyterHub, Open WebUI login (presenter).
- On Mingyu's laptop the built-in browser now refuses the DGX page (certificate chain ends at a root this Windows
  does not trust). Test the demo laptop's browser early; SSH works, but its password prompt closes after about
  2 minutes.
- Reconfirm on the day that `/mnt/nas/students/mh8117/share/v3_adapter/20261126T212833Z` is readable from the
  presenter's account (Emy's independent rerun of the runbook tests this first).
- Optional, faster live LoRA: an interactive `srun` session that loads the model once and keeps it on the GPU for
  the slot would answer each complaint in about 5 s. It holds the shared GPU for the whole slot and adds a moving
  part, so only if the panel wants several complaints.
