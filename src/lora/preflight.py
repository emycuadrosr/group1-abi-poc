"""Assignment 6 preflight: can this machine train a LoRA adapter? (Emy)

Run FIRST in a JupyterHub terminal on DGX Spark. Checks Python, torch + CUDA, GPU,
transformers / peft versions, disk, Hugging Face reachability and local model copies.
Writes runs/<ts>_a6_preflight.json. Nothing is downloaded or installed.

Usage (repo root):  python -m src.lora.preflight
"""
import importlib
import json
import os
import platform
import shutil
import socket
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def version(mod):
    try:
        return importlib.import_module(mod).__version__
    except Exception as e:
        return f"MISSING ({type(e).__name__})"


def reachable(host, port=443, timeout=4):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def local_models():
    hits = []
    roots = [Path.home() / ".cache" / "huggingface" / "hub", Path("/models"), Path("/opt/models"),
             Path("/data/models"), Path("/shared"), Path.home() / "models"]
    if os.environ.get("HF_HOME"):
        roots.insert(0, Path(os.environ["HF_HOME"]) / "hub")
    for root in roots:
        if root.is_dir():
            for p in sorted(root.iterdir())[:200]:
                n = p.name.lower()
                if any(k in n for k in ("llama", "qwen", "mistral", "phi", "gemma")):
                    hits.append(str(p))
    return hits


def main():
    info = {"ts": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            "host": platform.node(), "machine": platform.machine(),
            "python": platform.python_version(),
            "torch": version("torch"), "transformers": version("transformers"),
            "peft": version("peft"), "accelerate": version("accelerate")}
    try:
        import torch
        info["cuda_available"] = torch.cuda.is_available()
        if torch.cuda.is_available():
            info["gpu"] = torch.cuda.get_device_name(0)
            free, total = torch.cuda.mem_get_info()
            info["gpu_mem_free_gb"], info["gpu_mem_total_gb"] = round(free / 1e9, 1), round(total / 1e9, 1)
            info["bf16_supported"] = torch.cuda.is_bf16_supported()
    except Exception as e:
        info["cuda_available"] = f"torch import failed: {e}"
    du = shutil.disk_usage(Path.home())
    info["home_disk_free_gb"] = round(du.free / 1e9, 1)
    info["huggingface_reachable"] = reachable("huggingface.co")
    info["pypi_reachable"] = reachable("pypi.org")
    info["hf_token_set"] = bool(os.environ.get("HF_TOKEN") or (Path.home() / ".cache/huggingface/token").exists())
    info["local_model_dirs"] = local_models()

    ok_torch = isinstance(info.get("cuda_available"), bool) and info["cuda_available"]
    ok_libs = not any(str(info[k]).startswith("MISSING") for k in ("transformers", "peft"))
    ok_model = info["huggingface_reachable"] or bool(info["local_model_dirs"])
    info["verdict"] = {"gpu_torch": ok_torch, "transformers_peft": ok_libs, "model_source": ok_model,
                       "ready": ok_torch and ok_libs and ok_model}
    out = REPO_ROOT / "runs" / f"{info['ts']}_a6_preflight.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(info, indent=2))
    print("wrote", out.relative_to(REPO_ROOT))


if __name__ == "__main__":
    main()
