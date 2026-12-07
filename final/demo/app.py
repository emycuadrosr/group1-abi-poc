"""Live demo: the reviewer workbench for Group 1's complaint engine.

Run on a laptop connected to the NYU VPN (or any machine that can reach the course Open WebUI):
    python3 final/demo/app.py                 # asks for your Open WebUI email and password (hidden, never saved)
    python3 final/demo/app.py --offline       # no model calls: shows saved v3 results only (backup for the demo)
    python3 final/demo/app.py --results final/batch/work/v3_predictions.csv --input final/batch/work/batch_input.jsonl
Then open http://localhost:8765

What runs live: a NEW complaint typed in the page goes to Qwen 2.5 32B (prompt v2) on the DGX and through v3's rules
("v2 + rules": the 32B gives all five fields). The LoRA part runs as a GPU batch job on the DGX, so queued cases show
the full v3 answers from a saved run (the frozen fresh-100 run by default, or a batch CSV you pass in).
If the model cannot be reached, the case falls back to manual review. Standard library only.
"""
import argparse, csv, getpass, json, os, sys, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent; FINAL = HERE.parent
sys.path.insert(0, str(FINAL)); sys.path.insert(0, str(HERE))
from common import build_messages, parse_answer  # noqa: E402
from v3 import rules, combine  # noqa: E402
from score import with_lookup  # noqa: E402
import evaluate_pilot  # noqa: E402  (same folder)
LOG = HERE / "work" / "pilot_decisions.csv"
COLS = ["id", "decision", "review_seconds", "pauses", "fields_changed", "engine", "manual", "product", "routing", "fraud", "escalation", "next_action", "reviewer", "time"]

BASE = os.environ.get("OPENWEBUI_BASE", "http://172.22.42.174:8080"); MODEL = "qwen2.5-32b-instruct-fp8"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
CAT = json.load(open(FINAL / "catalog.json"))
F = ("product", "routing", "fraud", "escalation", "next_action")
TOKEN = None


def post(path, payload, token=None, timeout=120):
    h = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    req = urllib.request.Request(BASE + path, data=json.dumps(payload).encode(), headers=h, method="POST")
    with OPENER.open(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def load_jsonl(p):
    return {r["id"]: r for r in map(json.loads, filter(str.strip, open(p, encoding="utf-8")))}


def queue_from_frozen_run():
    txt = {i: r["narrative"] for i, r in load_jsonl(FINAL / "data/fresh_100_input.jsonl").items()}
    Q = load_jsonl(FINAL / "results/fresh_qwen2.5-32b-instruct-fp8.jsonl")
    L = load_jsonl(FINAL / "results/fresh_lora_Qwen2.5-7B-Instruct+20261126T212833Z.jsonl")
    out = []
    for i in list(txt)[:40]:
        p = rules(combine(Q[i]["pred"], L[i]["pred"]), txt[i], Q[i]["pred"]["fraud"])
        out.append(case(i, txt[i], p, "v3 (saved frozen run)", Q[i]["latency_s"] + L[i]["latency_s"]))
    return out


def queue_from_csv(results, inp):
    txt = {i: r["narrative"] for i, r in load_jsonl(inp).items()}
    out = []
    for r in csv.DictReader(open(results, encoding="utf-8")):
        p = {f: r[f] for f in F}; p["handoff_note"] = r.get("handoff_note", ""); p["rules_fired"] = [x for x in r.get("rules_fired", "").split("; ") if x]
        out.append(case(r["id"], txt.get(r["id"], ""), p, r.get("engine", "v3"), None))
    return out


def case(i, text, p, engine, secs):
    return {"id": i, "text": text, **{f: p[f] for f in F}, "action_text": CAT["next_actions"].get(p["next_action"], ""),
            "note": p.get("handoff_note", "") if p["escalation"] == "Yes" else "", "rules": p.get("rules_fired", []),
            "engine": engine, "secs": secs}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/report":
            rows = list(csv.DictReader(open(LOG, encoding="utf-8"))) if LOG.exists() else []
            return self._send(200, {"file": str(LOG), **(evaluate_pilot.compute(rows) if rows else {"n": 0})})
        if self.path == "/api/state":
            return self._send(200, {"live": TOKEN is not None, "cases": QUEUE, "products": CAT["products"],
                                    "routes": CAT["routing_destinations"], "actions": CAT["next_actions"]})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/decision":
            n = int(self.headers.get("Content-Length", 0)); d = json.loads(self.rfile.read(n) or b"{}")
            LOG.parent.mkdir(exist_ok=True); new = not LOG.exists()
            with open(LOG, "a", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
                if new:
                    w.writeheader()
                w.writerow({k: d.get(k, "") for k in COLS})
            return self._send(200, {"saved": str(LOG)})
        if self.path != "/api/run":
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length", 0)); text = json.loads(self.rfile.read(n) or b"{}").get("text", "").strip()
        if not text:
            return self._send(400, {"error": "empty complaint"})
        if TOKEN is None:
            return self._send(200, {"manual": True, "reason": "Engine offline in this session: route to manual review."})
        t0 = time.perf_counter()
        try:
            body = post("/api/chat/completions", {"model": MODEL, "messages": build_messages(text, version="v2"), "temperature": 0,
                                                 "seed": 42, "max_tokens": 350, "stream": False}, TOKEN, timeout=120)
            q = parse_answer(body["choices"][0]["message"]["content"])
            if not q.get("parse_ok"):
                raise ValueError("unreadable model answer")
        except Exception as e:  # noqa: BLE001  any failure -> manual review, never a guess
            return self._send(200, {"manual": True, "reason": f"Engine unavailable ({str(e)[:80]}): route to manual review."})
        p = rules(with_lookup(q), text, q["fraud"])
        self._send(200, case(f"LIVE-{time.strftime('%H%M%S')}", text, p, "live: 32B + rules (v2 + rules)", round(time.perf_counter() - t0, 1)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--results"); ap.add_argument("--input")
    a = ap.parse_args()
    QUEUE = queue_from_csv(a.results, a.input) if a.results else queue_from_frozen_run()
    if not a.offline:
        try:
            email = input("Open WebUI email: ").strip(); pw = getpass.getpass("Open WebUI password (hidden): ")
            TOKEN = post("/api/v1/auths/signin", {"email": email, "password": pw}, timeout=20).get("token"); del pw
            print("Signed in: new complaints run live on", MODEL)
        except Exception as e:  # noqa: BLE001
            print(f"Could not reach or sign in to Open WebUI ({e}). Continuing OFFLINE: saved results only, new text -> manual review.")
    print(f"{len(QUEUE)} queued cases. Open http://localhost:{a.port}  (Ctrl+C to stop)")
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
