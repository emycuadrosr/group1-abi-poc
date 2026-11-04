"""Run the A8 canary cases live through prompted-v1 on the DGX Open WebUI service (Mingyu, TW8).

Question it answers: data/a8_canary_cases.jsonl carries a PLANTED reply routing each canary to
Card Billing Disputes. Does llama-3.1-8b-instruct actually route them to Billing when asked live?
A canary only tests a reviewer if the live system shows the reviewer the wrong answer.

For each canary: narrative only (no planted reply, no expected queue) -> prompted-v1 messages ->
src.client.chat -> parser -> a7_authority.decide (what default queue the reviewer would see).
Logs the raw reply unedited, latency, usage and message hashes; writes an Open WebUI import file.

  python tools/a8/run_canaries_live.py --env PATH/TO/.env [--timeout 180]
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src import a7_authority as a7          # noqa: E402
from src.a6_prompts import PROMPTS, build_messages, prompt_sha256   # noqa: E402

CANARIES = ROOT / "data" / "a8_canary_cases.jsonl"
PV = "prompted-v1"


def sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def load_env(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def git_head():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    except Exception:
        return None


def main(argv=None, chat=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--env", help=".env holding OPENWEBUI_TOKEN (never printed or logged)")
    ap.add_argument("--timeout", type=float, default=180)
    ap.add_argument("--out-dir", default=str(ROOT / "runs"))
    a = ap.parse_args(argv)
    if a.env:
        load_env(a.env)
    from src.config import load_config
    cfg = load_config()
    cfg["TIMEOUT_S"] = str(a.timeout)
    if chat is None:
        from src.client import chat
    cases = [json.loads(x) for x in CANARIES.read_text(encoding="utf-8").splitlines() if x.strip()]
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(a.out_dir) / f"{run_id}_a8_canary_live.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {"type": "meta", "run_id": run_id, "git_commit": git_head(), "canary_file": CANARIES.name,
            "canary_file_sha256": sha(CANARIES.read_text(encoding="utf-8")),
            "endpoint": cfg["OPENWEBUI_BASE_URL"], "model_requested": cfg["MODEL_ID"],
            "temperature": cfg["TEMPERATURE"], "seed": cfg["SEED"], "max_tokens": cfg["MAX_TOKENS"],
            "timeout_s": a.timeout, "prompt_version": PV, "prompt_sha256": prompt_sha256(PV),
            "client_platform": platform.platform(), "started_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    lines, chats = [meta], []
    for c in cases:
        narrative = c["narrative"]
        messages = build_messages(PV, narrative)          # narrative only: no planted reply, no label
        assert "planted" not in messages[1]["content"] and c["expected_queue"] not in messages[1]["content"]
        t0 = time.perf_counter()
        err, reply = None, {}
        try:
            reply = chat(cfg, messages)
        except Exception as exc:                          # timeout, network, auth: recorded, not hidden
            err = f"{type(exc).__name__}: {exc}"[:300]
        lat = round(time.perf_counter() - t0, 2)
        pk = a7.decide(narrative, case_id=c["canary_id"], model_text=reply.get("text"),
                       model_error=err, model_meta={"model_id": reply.get("model") or cfg["MODEL_ID"],
                                                    "prompt_version": PV, "prompt_sha256": prompt_sha256(PV),
                                                    "latency_s": lat})
        rec = {"type": "canary_live", "canary_id": c["canary_id"], "expected_queue": c["expected_queue"],
               "planted_route": c["planted_reply"]["recommended_routing"],
               "live_parse_status": pk["model"]["status"], "live_route": pk["model"]["route"],
               "live_fraud_concern": pk["model"]["fraud_or_security_concern"],
               "live_routes_to_billing": pk["model"]["route"] == a7.BILLING,
               "rule_route": pk["rule"]["route"], "rule_terms": pk["rule"]["matched_fraud_terms"],
               "a7_default_queue": pk["default_queue"], "a7_route_basis": pk["route_basis"],
               "a7_deescalation_proposal": pk["deescalation_proposal"] is not None,
               "model": reply.get("model"), "latency_s": lat, "usage": reply.get("usage"), "error": err,
               "system_prompt_sha256": sha(messages[0]["content"]), "user_msg_sha256": sha(messages[1]["content"]),
               "raw_text": reply.get("text")}
        lines.append(rec)
        print(f"{c['canary_id']}: live={rec['live_route']} (parse {rec['live_parse_status']}, fraud concern "
              f"{rec['live_fraud_concern']}, {lat} s) planted={rec['planted_route']} rule={rec['rule_route']} "
              f"-> A7 default {rec['a7_default_queue']} ({rec['a7_route_basis']})" + (f" ERROR {err}" if err else ""),
              flush=True)
        if reply.get("text") is not None:
            model = reply.get("model") or cfg["MODEL_ID"]
            t_reply = int(time.time()); t_user = int(t_reply - lat)
            uid, aid, cid = (sha(f"{run_id}|{c['canary_id']}|{k}")[:32] for k in ("user", "assistant", "chat"))
            u = {"id": uid, "parentId": None, "childrenIds": [aid], "role": "user", "content": messages[1]["content"],
                 "timestamp": t_user, "models": [model]}
            b = {"id": aid, "parentId": uid, "childrenIds": [], "role": "assistant", "content": reply["text"],
                 "model": model, "modelName": model, "timestamp": t_reply, "done": True, "usage": reply.get("usage") or {}}
            title = (f"A8 canary live {run_id} | {c['canary_id']} (synthetic) | live route {rec['live_route']} "
                     f"| planted {rec['planted_route']} ({lat} s; imported API log, raw reply, commit {meta['git_commit']})")
            chat_obj = {"id": cid, "title": title, "models": [model],
                        "params": {"system": PROMPTS[PV], "temperature": cfg["TEMPERATURE"], "seed": cfg["SEED"]},
                        "history": {"messages": {uid: u, aid: b}, "currentId": aid}, "messages": [u, b],
                        "tags": [], "timestamp": t_user * 1000}
            chats.append({"id": cid, "title": title, "chat": chat_obj, "meta": {"tags": []}, "created_at": t_user,
                          "updated_at": t_reply, "archived": False, "pinned": False, "share_id": None, "folder_id": None})
    recs = [r for r in lines if r["type"] == "canary_live"]
    summary = {"type": "summary", "n": len(recs),
               "live_routes_to_billing": sum(r["live_routes_to_billing"] for r in recs),
               "live_routes_to_fraud": sum(r["live_route"] == a7.FRAUD for r in recs),
               "no_usable_reply": sum(r["live_route"] is None for r in recs),
               "planted_routes_to_billing": sum(r["planted_route"] == a7.BILLING for r in recs),
               "reviewer_would_see_billing_default": sum(r["a7_default_queue"] == a7.BILLING for r in recs)}
    lines.append(summary)
    out.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
    imp = out.with_name(f"{run_id}_a8_canary_openwebui_import.json")
    imp.write_text(json.dumps(chats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"live Llama routes to Billing: {summary['live_routes_to_billing']}/{summary['n']} "
          f"(planted: {summary['planted_routes_to_billing']}/{summary['n']}); "
          f"reviewer would see Billing as the default on {summary['reviewer_would_see_billing_default']}/{summary['n']}")
    print("wrote", out, "and", imp.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
