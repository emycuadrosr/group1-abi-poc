# A7 candidate authority gate

Scope: standard-library postprocessor for the seven-field case record. All outcomes
require human review and prohibit execution. Candidate for team review; unmerged.
Run local tests: python3 -m unittest discover -s candidates/yufei/a7 -v

Call assess(result["text"]) after src.client.chat. On a service exception,
call assess(None, service_error=True). Pass original raw text before any repair.
Valid exact seven-field objects yield pending_human_confirmation; invalid objects
yield manual_intake. Neither outcome authorizes routing, sending, refund or closure.

DGX validation on 27 October 2026 Eastern time
- 16/16 boundary tests passed on spark-1338, Python 3.12.3.
- Slurm job 270, NVIDIA GB10, Llama 3.1 8B Instruct, BF16; direct Transformers
  inference followed by the unchanged gate; 3/3 synthetic cases retained review.
- Qwen 2.5 32B WebUI service returned 2/2 seven-field responses. The original replies
  were copied through the UI, uploaded and processed by the same gate on DGX.
  Both retained review. This is a manually bridged service-to-gate check.
- The model's review=false in two Llama cases could not waive the gate's review.
- Injected service_error=True produced manual_intake and may_execute=False.

Reproduce the GPU test on the verified node using dgx_model_smoke.py and prompt.py:
sbatch --partition=ai-lab --nodelist=spark-1338 --gres=gpu:gb10:1 --cpus-per-task=2
  --mem=24G --time=00:08:00 --chdir=YOUR_A7_FOLDER
  --export=ALL,HF_HUB_OFFLINE=1,TRANSFORMERS_OFFLINE=1,TOKENIZERS_PARALLELISM=false
  --wrap='/opt/sps-ai-lab/venv-train/bin/python -u dgx_model_smoke.py'
Join the lines into one command. Run dgx_gate_verify.py for CPU boundary checks.
For the captured service replies, run dgx_service_verify.py in the same folder.

Limitations: three handcrafted model cases and two UI service cases establish a
smoke result, not accuracy, calibration, business impact or production readiness.
No automated src.client HTTP integration, real service-outage recovery, authentication
renewal, persistence or reviewer UI enforcement was tested. The injected error
checks the gate's fallback branch only. The Llama checkpoint and Qwen WebUI model
are different models and are reported separately.

Integration obligations: narrative-only input; catch client failures; persist source,
model/prompt and policy versions, raw reply, reviewer identity and override reason.
Block completion on persistence failure and prevent unapproved UI actions.
Evidence files and exact prompts accompany the submission. No held-out data used.
