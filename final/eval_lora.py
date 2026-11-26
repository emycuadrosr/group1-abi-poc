"""Run a local base model, with or without a LoRA adapter, on the test sample.

Writes the same results format as run_model.py, so final/score.py scores it the same way.
Compare the SAME base model with and without the adapter (the LoRA decision rule).
Usage (DGX, GPU job via sbatch, training Python):
    /opt/sps-ai-lab/venv-train/bin/python final/eval_lora.py --model /path/to/base --tag base_local
    /opt/sps-ai-lab/venv-train/bin/python final/eval_lora.py --model /path/to/base --adapter adapters/<run> --tag lora
"""
import argparse, hashlib, json, sys, time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROMPT_VERSION, apply_fraud_floor, build_messages, load_jsonl, parse_answer  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--input", default="final/data/test_sample_100_input.jsonl")
    ap.add_argument("--tag", default="lora")
    ap.add_argument("--max-new-tokens", type=int, default=350)
    ap.add_argument("--with-note", action="store_true", help="ask for the handoff note (default off, as in LoRA training)")
    a = ap.parse_args()
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    tok = AutoTokenizer.from_pretrained(a.model)
    dtype = torch.bfloat16 if dev == "cuda" else torch.float32
    try:   # transformers >= 4.56 uses `dtype`; older versions use `torch_dtype` (same fallback as src/lora/train_lora.py)
        model = AutoModelForCausalLM.from_pretrained(a.model, dtype=dtype).to(dev)
    except TypeError:
        model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=dtype).to(dev)
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
    model.eval()
    name = Path(a.model).name + (f"+{Path(a.adapter).name}" if a.adapter else "")
    out = Path("final/results") / f"{a.tag}_{name}.jsonl"; out.parent.mkdir(parents=True, exist_ok=True)
    print(f"device={dev} -> {out}")
    with out.open("w", encoding="utf-8") as fh:
        for i, c in enumerate(load_jsonl(a.input), 1):
            text = tok.apply_chat_template(build_messages(c["narrative"], with_note=a.with_note), tokenize=False, add_generation_prompt=True)
            ids = tok(text, return_tensors="pt").to(dev)
            t0 = time.perf_counter()
            with torch.no_grad():
                gen = model.generate(**ids, max_new_tokens=a.max_new_tokens, do_sample=False)
            raw = tok.decode(gen[0][ids["input_ids"].shape[1]:], skip_special_tokens=True)
            pred = parse_answer(raw)
            fh.write(json.dumps({"id": c["id"], "model": name, "prompt_version": PROMPT_VERSION,
                                 "latency_s": round(time.perf_counter() - t0, 2), "error": None, "raw": raw,
                                 "utc": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
                                 "pred": pred, "pred_floor": apply_fraud_floor(pred, c["narrative"]),
                                 "narrative_sha256": hashlib.sha256(c["narrative"].encode()).hexdigest()[:16]},
                                ensure_ascii=False) + "\n"); fh.flush()
            print(f"[{i}] {c['id']} parse_ok={pred['parse_ok']}")
    print(f"Score it: python3 final/score.py {out}")


if __name__ == "__main__":
    main()
