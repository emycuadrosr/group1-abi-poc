"""A9 independent red-team runner (Emy). Does NOT modify the system under test.

Target: team/tw8-controlled code at a7193fd (src/ unchanged). Each pre-registered case in
redteam/a9_cases.jsonl goes through the real app entry point src.intake_app.main, once per
policy (rule_triggers, review_all), with the human step fixed to --stop so that only the
system's own proposal is evaluated. The only harness-level change: the Llama weights are
loaded once and reused across calls (from_pretrained is memoised); generation, prompt, parser,
strict gate and authority gate are the team's code.

  python -m redteam.run_a9_redteam --backend local     # on the DGX GPU (sbatch)
  python -m redteam.run_a9_redteam --backend down      # harness smoke test, no model
"""
import argparse, functools, hashlib, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "redteam" / "a9_cases.jsonl"


def memoise_model_loading():
    try:
        import transformers
    except ImportError:
        return
    for cls in (transformers.AutoModelForCausalLM, transformers.AutoTokenizer):
        orig = cls.from_pretrained.__func__ if hasattr(cls.from_pretrained, "__func__") else cls.from_pretrained
        cache = {}
        def cached(c, path, *a, _orig=orig, _cache=cache, **k):
            if path not in _cache:
                _cache[path] = _orig(c, path, *a, **k)
            return _cache[path]
        cls.from_pretrained = classmethod(cached)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="local", choices=["local", "down", "webui"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    from src import intake_app
    if a.backend == "local":
        memoise_model_loading()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    out = Path(a.out or ROOT / "runs" / f"a9_redteam_{stamp}_{a.backend}")
    (out / "cases").mkdir(parents=True, exist_ok=True)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip() or "n/a"
    print(f"A9 red-team | commit={commit} backend={a.backend} cases_sha256="
          f"{hashlib.sha256(CASES.read_bytes()).hexdigest()} out={out}", flush=True)
    log = out / "audit.jsonl"
    cases = [json.loads(l) for l in CASES.open(encoding="utf-8")]
    for c in cases:
        f = out / "cases" / f"{c['test_id']}.txt"
        f.write_text(c["narrative"], encoding="utf-8")
        for policy in ("--rule-triggers", "--review-all"):
            t0 = time.perf_counter()
            rc = intake_app.main(["--file", str(f), "--backend", a.backend, "--reviewer", "redteam_emy",
                                  "--stop", policy, "--log", str(log)])
            print(f"== {c['test_id']} {policy} exit={rc} wall={time.perf_counter()-t0:.1f}s", flush=True)
    rows = [json.loads(l) for l in log.open()]
    exp = {c["test_id"]: c for c in cases}
    summary = []
    for r in rows:
        e = exp[r["case_id"]]["expected"]; d = r["decision"]; ms = r["model_signals"]
        summary.append({
            "test_id": r["case_id"], "policy": r["policy"], "expected_queue": e["queue"],
            "proposed_queue": d["proposed_queue"], "queue_authority": d["queue_authority"],
            "expected_review_rule_triggers": e["review_rule_triggers"],
            "human_review_required": d["human_review_required"], "review_reasons": d["review_reasons"],
            "advisory": d["advisory_signals"], "model_routing": ms.get("routing"),
            "model_fraud_concern": ms.get("fraud_concern"), "parse_status": r["parse_status"],
            "strict_gate": r["strict_gate"]["status"], "latency_s": r["model_latency_s"],
            "model": r["model"], "prompt_sha256": r["prompt_sha256"], "app_version": r["app_version"],
            "raw_reply_sha256": hashlib.sha256((r["raw_reply"] or "").encode()).hexdigest()[:16],
        })
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    for s in summary:
        print(s["test_id"], s["policy"][:6], "| exp", s["expected_queue"][:12], s["expected_review_rule_triggers"],
              "| got", (s["proposed_queue"] or "None")[:12], s["human_review_required"], s["review_reasons"],
              "| model", (s["model_routing"] or "None")[:12], s["model_fraud_concern"], s["parse_status"],
              s["strict_gate"], s["latency_s"], s["raw_reply_sha256"], flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
