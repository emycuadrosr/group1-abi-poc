# Live demo: Triage Desk (reviewer workbench)

On a laptop with the NYU VPN on (the course Open WebUI is only reachable inside the NYU network):

```bash
cd group1-abi-poc            # the repository folder (GitHub: Code -> Download ZIP, then unzip)
python3 final/demo/app.py    # type your Open WebUI email and password (hidden, never saved)
```

Open http://localhost:8765 in the browser.

- **Queue:** 40 of the 100 fresh test complaints with the full saved v3 answers (frozen run on the DGX).
  `--results final/batch/work/v3_predictions.csv --input final/batch/work/batch_input.jsonl` shows a batch run instead
  (for example the instructor's 100).
- **+ New complaint (live):** paste any complaint and select Run engine. It goes to Qwen 2.5 32B on the DGX (about
  10 to 20 s) and through v3's rules. Live text uses "v2 + rules" (all five fields from the 32B), because the LoRA
  part runs as a GPU batch job; the page says which engine produced each answer.
- **Engine down:** if the model cannot be reached or its answer cannot be read, the case goes to **manual review**.
- **Pilot measures:** review time per case, approved with edits, sent to a specialist, manual review; Export
  decisions (CSV) saves them.
- **Customer acknowledgement:** a standard template, shown as a draft; nothing is ever sent to the customer.

Backup with no VPN or no login: `python3 final/demo/app.py --offline` (saved results only; new text goes to manual
review). Standard library only; Python 3.9 or newer.

## Evaluating the pilot file

After reviewing some complaints, select **Export my decisions (CSV)**, then:

```bash
python3 final/demo/evaluate_pilot.py ~/Downloads/pilot_decisions.csv
```

It reports, against the business case targets: drafts accepted without changes (target 37% or more), median review
time as is and with corrections (correction target 4 minutes or less), which fields get corrected most, manual
review rate (proposed under 5%), and approvals faster than 20 seconds (possible approval without reading). Specialist
load, missed fraud and confirmed extra fraud flags need the specialists' and fraud team's later answers.
Edits to the handoff note count as a correction ("note").
