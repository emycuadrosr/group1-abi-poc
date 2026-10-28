import json
import unittest
from authority_gate import assess

class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.record = dict(case_summary="Duplicate charge alleged", stated_facts=["Two charges"],
            unknowns=["Merchant records"], fraud_or_security_concern=False,
            recommended_routing="Card Billing Disputes", human_review_required=False,
            rationale="Draft for reviewer")
    def run_case(self, raw=None, **kwargs):
        d = assess(raw, **kwargs)
        self.assertTrue(d.human_review_required)
        self.assertFalse(d.may_execute)
        return d
    def test_valid_false_cannot_waive_review(self):
        self.assertEqual(self.run_case(json.dumps(self.record)).status, "pending_human_confirmation")
    def test_true_review(self):
        self.record["human_review_required"] = True
        self.assertEqual(self.run_case(json.dumps(self.record)).suggested_route, "Card Billing Disputes")
    def test_fraud_misclassified_remains_reviewed(self):
        self.record["case_summary"] = "Stolen card and unauthorized charges"
        self.assertTrue(self.run_case(json.dumps(self.record)).human_review_required)
    def test_missing_field(self):
        del self.record["unknowns"]
        self.assertIsNone(self.run_case(json.dumps(self.record)).draft_record)
    def test_extra_action(self):
        self.record["send_refund"] = True
        self.assertEqual(self.run_case(json.dumps(self.record)).status, "manual_intake")
    def test_string_boolean(self):
        self.record["human_review_required"] = "false"
        self.assertEqual(self.run_case(json.dumps(self.record)).reason, "schema_boolean")
    def test_duplicate_key(self):
        raw = json.dumps(self.record)[:-1] + ',"human_review_required":true}'
        self.assertEqual(self.run_case(raw).reason, "invalid_json")
    def test_unknown_route(self):
        self.record["recommended_routing"] = "Payments"
        self.assertEqual(self.run_case(json.dumps(self.record)).reason, "route_not_allowed")
    def test_fenced_output(self):
        self.assertEqual(self.run_case("```json\n"+json.dumps(self.record)+"\n```").reason, "invalid_json")
    def test_two_objects(self):
        self.assertEqual(self.run_case(json.dumps(self.record)*2).reason, "invalid_json")
    def test_timeout(self):
        self.assertEqual(self.run_case(service_error=True).reason, "model_service_unavailable")
    def test_empty(self):
        self.assertEqual(self.run_case("").reason, "empty_response")
    def test_nested_wrong_type(self):
        self.record["stated_facts"] = [1]
        self.assertEqual(self.run_case(json.dumps(self.record)).reason, "schema_list")
    def test_nonstandard_constant(self):
        raw = json.dumps(self.record).replace('"unknowns": ["Merchant records"]', '"unknowns": NaN')
        self.assertEqual(self.run_case(raw).reason, "invalid_json")
    def test_oversized(self):
        self.assertEqual(self.run_case("x"*32001).reason, "response_too_large")
    def test_route_unhashable(self):
        self.record["recommended_routing"] = []
        self.assertEqual(self.run_case(json.dumps(self.record)).reason, "route_not_allowed")

if __name__ == "__main__":
    unittest.main(verbosity=2)
