import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from baseline_probe import run, validate_output


GOOD = {
    "summary": "Customer disputes a card charge after two prior attempts.",
    "issue": "fraud",
    "urgency": "high",
    "possible_fraud": True,
    "human_review": True,
    "recommended_queue": "Card fraud review",
    "next_action": "Ask an employee to inspect the dispute and applicable procedure.",
}


class ValidationChecks(unittest.TestCase):
    def test_accepts_complete_structured_response(self):
        self.assertEqual(validate_output(json.dumps(GOOD)), GOOD)

    def test_rejects_markdown_wrapped_json(self):
        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            validate_output("```json\n" + json.dumps(GOOD) + "\n```")

    def test_rejects_string_instead_of_boolean(self):
        candidate = dict(GOOD, possible_fraud="true")
        with self.assertRaisesRegex(ValueError, "possible_fraud must be bool"):
            validate_output(json.dumps(candidate))

    def test_rejects_unapproved_issue_label(self):
        candidate = dict(GOOD, issue="credit_card")
        with self.assertRaisesRegex(ValueError, "issue must be one of"):
            validate_output(json.dumps(candidate))

    def test_end_to_end_mock_captures_raw_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                content = ("```json\n" + json.dumps(GOOD) + "\n```") if "bad" in self.path else json.dumps(GOOD)
                response = {"choices": [{"message": {"content": content}}]}
                data = json.dumps(response).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as directory:
                cases = Path(directory) / "cases.json"
                output = Path(directory) / "results.jsonl"
                cases.write_text(json.dumps([{"id": "mock-1", "complaint": "Synthetic complaint"}]))
                args = SimpleNamespace(cases=str(cases), output=str(output),
                    base_url=f"http://127.0.0.1:{server.server_port}/v1",
                    model="mock-model", temperature=0.0, max_tokens=256,
                    timeout=5.0, api_key_env="")
                self.assertEqual(run(args), 0)
                row = json.loads(output.read_text().splitlines()[0])
                self.assertTrue(row["valid"])
                self.assertEqual(row["parsed"]["issue"], "fraud")
                args.base_url += "/bad"
                self.assertEqual(run(args), 1)
                row = json.loads(output.read_text().splitlines()[0])
                self.assertFalse(row["valid"])
                self.assertIn("```json", row["raw_output"])
                self.assertIn("invalid JSON", row["error"])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
