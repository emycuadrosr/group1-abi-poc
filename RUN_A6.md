# Assignment 6 candidate: LoRA data formatting (Emy)

Branch `emy/a6-lora-data-format`, built on `team/tw5-data-pipeline` (370eafc).
Capability exercised: **data formatting for LoRA supervised fine-tuning**, validated by a
small controlled train / load / compare run on DGX Spark.

| File | Role |
|---|---|
| `configs/a6_lora.json` | Frozen config: base model, split seed, LoRA and training settings, decision rule. Frozen 2026-10-14, before any DGX run. |
| `src/lora/preflight.py` | Checks GPU, torch, transformers, peft, disk and model source. Run first. |
| `src/lora/sft_format.py` | Guard -> scope -> within-dev dedup -> split (P3 eval-only, 20+20 seeded controls) -> chat-format JSONL. Narrative-only input; target = routing + intake review (no post-outcome field). |
| `src/lora/train_lora.py` | LoRA training with the prompt masked out of the loss (answer tokens only); refuses a misplaced mask. Logs every step. |
| `src/lora/eval_adapter.py` | Loads the adapter, checks it attached, compares base vs adapted on 67 held-aside dev cases, applies the frozen decision rule. |
| `tests/test_lora_format.py` | 9 offline tests: P3 never in training, reproducible split, narrative-only input, intake review target, adjudication required, dedup, leak refusal, output parsing, loss mask. |

## Run on DGX Spark (JupyterHub terminal, repo root)
```bash
python -m src.lora.preflight                                   # 1. environment
python -m unittest discover -s tests                           # 2. offline tests
python -m src.lora.sft_format --dev ~/ABI_Bank_Complaints_Development_8000.csv   # 3. data
python -m src.lora.train_lora --max-steps 3                    # 4. smoke test
python -m src.lora.train_lora                                  # 5. full run (2 epochs)
python -m src.lora.eval_adapter --adapter adapters/<run_id>    # 6. load + compare
```
`data/sft/` and `adapters/` are git-ignored (narratives, weights). Commit `runs/a6_*` and
`runs/*_a6_*.json*`: ids, labels, model answers, metrics and hashes only.

## Data discipline
Development file only; the held-out file is refused by the guard. The 27 P3 cases are
evaluation-only and are scored against the course label and the team's adjudicated label
(`data/adjudication/p3_adjudicated_labels.csv`; the 2 disputed cases are reported apart).
Labels are rule-generated: agreement with them is not bank performance.
