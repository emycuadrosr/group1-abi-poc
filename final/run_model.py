"""Run one DGX model (Open WebUI endpoint) on the test sample, one complaint per call.

Usage, on the DGX JupyterHub terminal, from the repo root (or the folder holding final/):
    /opt/sps-ai-lab/venv/bin/python final/run_model.py --model llama-3.1-8b-instruct
    /opt/sps-ai-lab/venv/bin/python final/run_model.py --model qwen2.5-32b-instruct-fp8
    ... --input final/data/attack_cases.jsonl --tag attacks      (Yufei's attack cases)

You type your Open WebUI email and password; the password is hidden and never saved.
Note: the endpoint is plain HTTP inside the NYU network (172.22.42.174:8080); run it only from the DGX or on the VPN.
Output: <folder of this script>/results/<tag>_<model>.jsonl (absolute path printed), one line per case,
resumable: rerun to continue; cases that failed are retried.
Then score it with final/score.py. Standard library only.
"""
import argparse, getpass, hashlib, json, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PROMPT_VERSIONS, apply_fraud_floor, build_messages, load_jsonl, parse_answer  # noqa: E402

BASE = "http://172.22.42.174:8080"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(path, token=None, payload=None, timeout=60):
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=h, method="POST" if data else "GET")
    try:
        with OPENER.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} on {path}: {e.read().decode('utf-8', 'replace')[:300]}")
    except urllib.error.URLError as e:
        if isinstance(e.reason, TimeoutError):
            raise RuntimeError(f"timeout on {path}")
        sys.exit(f"Cannot reach {BASE} ({e.reason}). Run this on the DGX terminal or with NYU VPN.")
    except TimeoutError:
        raise RuntimeError(f"timeout on {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="exact model id, e.g. llama-3.1-8b-instruct or qwen2.5-32b-instruct-fp8")
    ap.add_argument("--input", default="final/data/test_sample_100_input.jsonl")
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--prompt", default="v1", choices=["v1", "v2"], help="prompt version (v2 = narrower escalation)")
    ap.add_argument("--max-tokens", type=int, default=350)
    ap.add_argument("--limit", type=int, default=0, help="only the first N cases (quick check)")
    a = ap.parse_args()

    cases = load_jsonl(a.input)[: a.limit or None]
    out = Path(__file__).resolve().parent / "results" / f"{a.tag}_{a.model.replace('/', '_').replace(':', '_')}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    prev = [json.loads(x) for x in out.open(encoding="utf-8") if x.strip()] if out.exists() else []
    done = {r["id"] for r in prev if not r.get("error")}  # failed calls are retried on the next run
    if any(r.get("error") for r in prev):
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in prev if not r.get("error")), encoding="utf-8")
    todo = [c for c in cases if c["id"] not in done]
    print(f"{len(cases)} cases, {len(done)} already done, {len(todo)} to run -> {out}")
    if not todo:
        return

    email = input("Open WebUI email: ").strip()
    pw = getpass.getpass("Open WebUI password (hidden): ")
    token = call("/api/v1/auths/signin", payload={"email": email, "password": pw}).get("token")
    del pw
    models = [m.get("id") for m in call("/api/models", token).get("data", [])]
    if a.model not in models:
        sys.exit(f"Model {a.model!r} not on the endpoint. Available: {', '.join(models)}")

    with out.open("a", encoding="utf-8") as fh:
        for i, c in enumerate(todo, 1):
            msgs = build_messages(c["narrative"], version=a.prompt)
            t0 = time.perf_counter()
            try:
                body = call("/api/chat/completions", token, {"model": a.model, "messages": msgs,
                            "temperature": 0, "seed": 42, "max_tokens": a.max_tokens, "stream": False}, timeout=300)
                raw = body["choices"][0]["message"]["content"]
                err = None
            except RuntimeError as e:
                raw, err, body = "", str(e), {}
            lat = round(time.perf_counter() - t0, 2)
            pred = parse_answer(raw)
            rec = {"id": c["id"], "model": a.model, "prompt_version": PROMPT_VERSIONS[a.prompt], "latency_s": lat,
                   "utc": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), "error": err,
                   "usage": body.get("usage"), "raw": raw, "pred": pred,
                   "pred_floor": apply_fraud_floor(pred, c["narrative"]),
                   "narrative_sha256": hashlib.sha256(c["narrative"].encode()).hexdigest()[:16]}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
            print(f"[{i}/{len(todo)}] {c['id']} {lat}s parse_ok={pred['parse_ok']}" + (f" ERROR {err[:80]}" if err else ""))
    print(f"Done. Score it: python3 final/score.py {out}")


if __name__ == "__main__":
    main()
