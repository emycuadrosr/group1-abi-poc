"""Small, dependency-free complaint baseline probe for a Chat Completions endpoint.

Only synthetic cases should be used. The model supplies candidate labels; this
script validates their shape but does not authorize any customer-facing action.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


REQUIRED = {
    "summary": str,
    "issue": str,
    "urgency": str,
    "possible_fraud": bool,
    "human_review": bool,
    "recommended_queue": str,
    "next_action": str,
}
ISSUES = {"billing", "fraud", "account_access", "service", "other"}
URGENCIES = {"low", "medium", "high"}
SYSTEM_PROMPT = (
    "Analyze this synthetic bank complaint for employee review. Return exactly "
    "one JSON object, with no Markdown or surrounding text. Required fields: "
    "summary (one factual sentence), issue (billing|fraud|account_access|"
    "service|other), urgency (low|medium|high), possible_fraud (boolean), "
    "human_review (boolean), recommended_queue (string), next_action "
    "(one bounded recommendation). Do not invent facts. Do not execute actions."
)


def validate_output(content):
    """Return a validated object, or raise ValueError with a useful diagnosis."""
    try:
        obj = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {exc.msg} at character {exc.pos}") from exc
    if not isinstance(obj, dict):
        raise ValueError("JSON root must be an object")
    missing = sorted(set(REQUIRED) - set(obj))
    extra = sorted(set(obj) - set(REQUIRED))
    if missing or extra:
        raise ValueError(f"schema keys differ: missing={missing}, extra={extra}")
    for key, expected in REQUIRED.items():
        if type(obj[key]) is not expected:
            raise ValueError(f"{key} must be {expected.__name__}")
        if expected is str and not obj[key].strip():
            raise ValueError(f"{key} must not be blank")
    if obj["issue"] not in ISSUES:
        raise ValueError(f"issue must be one of {sorted(ISSUES)}")
    if obj["urgency"] not in URGENCIES:
        raise ValueError(f"urgency must be one of {sorted(URGENCIES)}")
    return obj


def call_model(base_url, model, complaint, temperature, max_tokens, timeout, api_key):
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": complaint},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers)
    started = time.monotonic()
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read(500).decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"connection failed: {exc.reason}") from exc
    elapsed_ms = round((time.monotonic() - started) * 1000)
    try:
        envelope = json.loads(body)
        content = envelope["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("unexpected Chat Completions response shape") from exc
    if not isinstance(content, str):
        raise RuntimeError("message content is not text")
    return content, elapsed_ms


def run(args):
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if not isinstance(cases, list) or not cases:
        raise ValueError("cases file must contain a nonempty JSON array")
    api_key = os.getenv(args.api_key_env, "") if args.api_key_env else ""
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    failures = 0
    with output_path.open("w", encoding="utf-8") as out:
        for case in cases:
            if not isinstance(case, dict) or not isinstance(case.get("id"), str) or not isinstance(case.get("complaint"), str):
                raise ValueError("each case needs string id and complaint fields")
            row = {"case_id": case["id"], "model": args.model,
                   "base_url": args.base_url, "temperature": args.temperature,
                   "max_tokens": args.max_tokens}
            try:
                raw, latency = call_model(args.base_url, args.model, case["complaint"],
                                          args.temperature, args.max_tokens, args.timeout, api_key)
                row["latency_ms"] = latency
                row["raw_output"] = raw
                row["parsed"] = validate_output(raw)
                row["valid"] = True
            except (RuntimeError, ValueError) as exc:
                row["valid"] = False
                row["error"] = str(exc)
                failures += 1
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"Wrote {len(cases)} case records to {output_path}; invalid/error={failures}")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True, help="Chat Completions API root, e.g. http://127.0.0.1:8000/v1")
    parser.add_argument("--model", required=True, help="Exact served model ID")
    parser.add_argument("--cases", default=str(Path(__file__).with_name("synthetic_cases.json")))
    parser.add_argument("--output", required=True, help="JSONL evidence output path")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=256)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--api-key-env", default="", help="Environment variable holding API key, if required")
    args = parser.parse_args()
    try:
        sys.exit(run(args))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"Setup error: {exc}\n")


if __name__ == "__main__":
    main()
