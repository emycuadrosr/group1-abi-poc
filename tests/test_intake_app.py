"""TW7 intake app: end-to-end paths without a model call. Run: python -m unittest tests.test_intake_app"""
import json, tempfile, unittest
from pathlib import Path
from src.intake_app import main

class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.log = Path(tempfile.mkdtemp()) / "audit.jsonl"
    def rows(self):
        return [json.loads(l) for l in open(self.log)]
    def test_normal_replay_accept_is_logged(self):
        self.assertEqual(main(["--case-id", "1836212", "--backend", "replay", "--reviewer", "t", "--accept", "--log", str(self.log)]), 0)
        r = self.rows()[0]
        self.assertEqual(r["final_queue"], "Card Fraud & Security"); self.assertFalse(r["degraded"]); self.assertFalse(r["executed"])
        self.assertTrue(r["raw_reply"]); self.assertEqual(r["reviewer_id"], "t")
    def test_outage_degrades_and_still_records(self):
        main(["--case-id", "1836212", "--backend", "down", "--reviewer", "t", "--stop", "--log", str(self.log)])
        r = self.rows()[0]
        self.assertTrue(r["degraded"]); self.assertIn("simulated", r["model_error"]); self.assertEqual(r["final_state"], "manual_intake")
    def test_override_out_of_fraud_needs_code(self):
        with self.assertRaises(SystemExit):
            main(["--case-id", "1836212", "--backend", "replay", "--reviewer", "t", "--override", "Card Billing Disputes", "--reason", "x", "--log", str(self.log)])
        self.assertFalse(self.log.exists())
    def test_audit_failure_blocks_completion(self):
        self.assertEqual(main(["--case-id", "1836212", "--backend", "replay", "--reviewer", "t", "--accept", "--log", "/proc/none/a.jsonl"]), 3)
    def test_review_all_outage_gives_no_route(self):
        main(["--case-id", "1836212", "--backend", "down", "--reviewer", "t", "--accept", "--log", str(self.log)])
        r = self.rows()[0]
        self.assertIsNone(r["final_queue"]); self.assertEqual(r["final_state"], "manual_intake")
        self.assertEqual(r["strict_gate"]["reason"], "model_service_unavailable"); self.assertTrue(r["decision"]["human_review_required"])
    def test_strict_gate_logged_on_normal_path(self):
        main(["--case-id", "1487055", "--backend", "replay", "--reviewer", "t", "--accept", "--log", str(self.log)])
        r = self.rows()[0]
        self.assertIn(r["strict_gate"]["status"], ("pending_human_confirmation", "manual_intake"))
        self.assertFalse(r["strict_gate"]["may_execute"])
    def test_default_policy_is_review_all(self):
        main(["--case-id", "1487055", "--backend", "replay", "--reviewer", "t", "--accept", "--log", str(self.log)])
        r = self.rows()[0]
        self.assertEqual(r["policy"], "review_all"); self.assertTrue(r["decision"]["human_review_required"])
    def test_floor_cannot_be_bypassed_after_failure(self):
        # model down + review-all -> no proposed queue; leaving Fraud still needs a listed code
        with self.assertRaises(SystemExit):
            main(["--case-id", "1487055", "--backend", "down", "--reviewer", "t", "--override", "Card Billing Disputes", "--reason", "junk", "--log", str(self.log)])
        self.assertFalse(self.log.exists())
        self.assertEqual(main(["--case-id", "1487055", "--backend", "down", "--reviewer", "t", "--override", "Card Billing Disputes", "--reason", "customer_authorized_transaction", "--log", str(self.log)]), 0)
    def test_rule_triggers_option_still_available(self):
        main(["--case-id", "1487055", "--backend", "replay", "--reviewer", "t", "--accept", "--rule-triggers", "--log", str(self.log)])
        self.assertEqual(self.rows()[0]["policy"], "rule_triggers")
    def test_reviewer_required(self):
        with self.assertRaises(SystemExit):
            main(["--case-id", "1836212", "--backend", "replay", "--accept", "--log", str(self.log)])

if __name__ == "__main__":
    unittest.main()
