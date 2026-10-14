"""Assignment 6 candidate: train a LoRA adapter on the formatted SFT data (Emy).

Loss is computed on the ANSWER tokens only: the prompt (system + complaint) is masked
with -100, so the adapter learns what to answer, not to reproduce complaints. The script
checks that the tokenised prompt is an exact prefix of the tokenised prompt+answer; if the
chat template breaks that, the mask would be misplaced and the run stops.

Usage (repo root, on DGX Spark):
  python -m src.lora.train_lora                        # frozen config, full run
  python -m src.lora.train_lora --max-steps 3          # smoke test
  python -m src.lora.train_lora --model /path/to/local/model
"""
import argparse
import hashlib
import json
import math
import platform
import random
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "a6_lora.json"


def load_jsonl(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(ln) for ln in fh if ln.strip()]


def load_model(model_id, torch, device):
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_id)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    dtype = torch.bfloat16 if device == "cuda" else torch.float32
    try:   # transformers >= 4.56 uses `dtype`; older versions use `torch_dtype`
        model = AutoModelForCausalLM.from_pretrained(model_id, dtype=dtype)
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=dtype)
    return tok, model.to(device)


def prompt_text(tok, messages):
    return tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def encode_example(tok, rec, max_len):
    """Return (input_ids, labels, truncated) with the prompt masked out of the loss."""
    msgs = [dict(m) for m in rec["messages"]]
    answer = rec["target"] + (tok.eos_token or "")
    ans_ids = tok(answer, add_special_tokens=False)["input_ids"]
    truncated = False
    while True:
        p_ids = tok(prompt_text(tok, msgs), add_special_tokens=False)["input_ids"]
        if len(p_ids) + len(ans_ids) <= max_len:
            break
        # shorten the complaint, never the instruction or the answer
        user = msgs[-1]["content"]
        words = user.split(" ")
        cut = max(1, int(len(words) * 0.85))
        if cut >= len(words) - 1:
            raise ValueError(f"{rec['id']}: cannot fit within max_len={max_len}")
        msgs[-1]["content"] = " ".join(words[:cut]) + ' [truncated]\n"""'
        truncated = True
    full_ids = tok(prompt_text(tok, msgs) + answer, add_special_tokens=False)["input_ids"]
    if full_ids[:len(p_ids)] != p_ids:
        raise ValueError(f"{rec['id']}: prompt is not a token prefix of prompt+answer; "
                         "the loss mask would be misplaced")
    labels = [-100] * len(p_ids) + full_ids[len(p_ids):]
    return full_ids, labels, truncated


def batches(examples, batch_size, pad_id, rng, torch):
    order = list(range(len(examples)))
    rng.shuffle(order)
    for i in range(0, len(order), batch_size):
        chunk = [examples[j] for j in order[i:i + batch_size]]
        width = max(len(ids) for ids, _ in chunk)
        ids = [x + [pad_id] * (width - len(x)) for x, _ in chunk]
        lab = [y + [-100] * (width - len(y)) for _, y in chunk]
        att = [[1] * len(x) + [0] * (width - len(x)) for x, _ in chunk]
        yield torch.tensor(ids), torch.tensor(lab), torch.tensor(att)


def sha_dir(path: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16]
            for p in sorted(path.iterdir()) if p.is_file()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--train", default=str(REPO_ROOT / "data" / "sft" / "train.jsonl"))
    ap.add_argument("--model", help="override base_model (local path or hub id); recorded in the run log")
    ap.add_argument("--max-steps", type=int, default=0, help="stop after N optimizer steps (smoke test)")
    ap.add_argument("--out", default=str(REPO_ROOT / "adapters"))
    args = ap.parse_args(argv)

    import torch
    import transformers
    import peft
    from peft import LoraConfig, get_peft_model
    from transformers import get_linear_schedule_with_warmup

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    cfg_hash = hashlib.sha256(Path(args.config).read_bytes()).hexdigest()[:12]
    model_id = args.model or cfg["base_model"]
    seed = cfg["seed"]
    random.seed(seed)
    torch.manual_seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    tok, model = load_model(model_id, torch, device)
    lc = cfg["lora"]
    model = get_peft_model(model, LoraConfig(
        r=lc["r"], lora_alpha=lc["alpha"], lora_dropout=lc["dropout"],
        target_modules=lc["target_modules"], task_type="CAUSAL_LM"))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())

    records = load_jsonl(args.train)
    if any(r.get("split") != "train" for r in records):
        raise SystemExit("train file contains non-train records; regenerate with src.lora.sft_format")
    encoded, n_trunc = [], 0
    for r in records:
        ids, lab, tr = encode_example(tok, r, cfg["max_len"])
        encoded.append((ids, lab))
        n_trunc += tr
    answer_tokens = [sum(1 for t in lab if t != -100) for _, lab in encoded]

    t = cfg["train"]
    steps_per_epoch = math.ceil(len(encoded) / (t["batch_size"] * t["grad_accum"]))
    total_steps = steps_per_epoch * t["epochs"]
    if args.max_steps:
        total_steps = min(total_steps, args.max_steps)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=t["lr"])
    sched = get_linear_schedule_with_warmup(opt, t["warmup_steps"], total_steps)

    runs = REPO_ROOT / "runs"
    runs.mkdir(exist_ok=True)
    log_path = runs / f"{run_id}_a6_train_steps.jsonl"
    rng = random.Random(seed)
    model.train()
    step, micro, t0 = 0, 0, time.time()
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    losses = []
    with open(log_path, "w", encoding="utf-8") as logf:
        for epoch in range(t["epochs"]):
            for ids, lab, att in batches(encoded, t["batch_size"], tok.pad_token_id, rng, torch):
                out = model(input_ids=ids.to(device), attention_mask=att.to(device), labels=lab.to(device))
                (out.loss / t["grad_accum"]).backward()
                losses.append(out.loss.item())
                micro += 1
                if micro % t["grad_accum"]:
                    continue
                torch.nn.utils.clip_grad_norm_(model.parameters(), t["max_grad_norm"])
                opt.step(); sched.step(); opt.zero_grad()
                step += 1
                rec = {"step": step, "epoch": epoch + 1,
                       "loss": round(sum(losses[-t["grad_accum"]:]) / t["grad_accum"], 4),
                       "lr": sched.get_last_lr()[0], "elapsed_s": round(time.time() - t0, 1)}
                logf.write(json.dumps(rec) + "\n")
                print(rec, flush=True)
                if step >= total_steps:
                    break
            if step >= total_steps:
                break

    adapter_dir = Path(args.out) / run_id
    model.save_pretrained(adapter_dir)
    meta = {
        "run_id": run_id, "experiment": cfg["experiment"], "config_sha256_12": cfg_hash,
        "base_model": model_id, "device": device,
        "gpu": torch.cuda.get_device_name(0) if device == "cuda" else None,
        "peak_gpu_mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if device == "cuda" else None,
        "versions": {"python": platform.python_version(), "torch": torch.__version__,
                     "transformers": transformers.__version__, "peft": peft.__version__},
        "host": platform.node(), "machine": platform.machine(),
        "n_train": len(encoded), "truncated_examples": n_trunc,
        "answer_tokens_mean": round(sum(answer_tokens) / len(answer_tokens), 1),
        "seq_len_max": max(len(i) for i, _ in encoded),
        "trainable_params": trainable, "total_params": total,
        "trainable_pct": round(100 * trainable / total, 3),
        "optimizer_steps": step, "planned_steps": total_steps, "smoke_test": bool(args.max_steps),
        "first_step_loss": None, "last_step_loss": None,
        "train_seconds": round(time.time() - t0, 1),
        "adapter_dir": str(adapter_dir.relative_to(REPO_ROOT)) if adapter_dir.is_relative_to(REPO_ROOT) else str(adapter_dir),
        "adapter_files_sha256_16": sha_dir(adapter_dir),
        "step_log": str(log_path.relative_to(REPO_ROOT)),
    }
    steps = load_jsonl(log_path)
    if steps:
        meta["first_step_loss"], meta["last_step_loss"] = steps[0]["loss"], steps[-1]["loss"]
    (runs / f"{run_id}_a6_train.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
