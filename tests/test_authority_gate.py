"""Tests for the A7 decision-authority gate. Run: python -m unittest tests.test_authority_gate"""
import unittest

from src.authority_gate import BILLING, FRAUD, apply_override, decide
from src.parser import parse_model_output

LONG = " I called the bank several times about this and nobody helped me resolve it."
FRAUD_TEXT = "There is an unauthorized charge of $300 on my card from a store I never visited." + LONG
BILLING_TEXT = "I returned the item and the merchant promised a credit that never posted." + LONG
LEGAL_TEXT = BILLING_TEXT + " This violates the Fair Credit Billing Act."


def model(routing, fraud=False, review=True):
    raw = ('{"case_summary": "x", "stated_facts": [], "unknowns": [], '
           f'"fraud_or_security_concern": {"true" if fraud else "false"}, '
           f'"recommended_routing": "{routing}", '
           f'"human_review_required": {"true" if review else "false"}, "rationale": "x"}}')
    return parse_model_output(raw).as_dict()


class FraudFloor(unittest.TestCase):
    def test_rule_fraud_stays_fraud_even_if_model_says_billing(self):
        d = decide("T1", FRAUD_TEXT, model(BILLING))
        self.assertEqual(d["decision"]["proposed_queue"], FRAUD)
        self.assertIn("model_disagrees_possible_billing_dispute", d["decision"]["advisory_signals"])
        self.assertFalse(d["decision"]["human_review_required"])  # trigger off by default

    def test_advisory_trigger_when_switched_on(self):
        d = decide("T1b", FRAUD_TEXT, model(BILLING), advisory_trigger=True)
        self.assertIn("model_disagrees_possible_billing_dispute", d["decision"]["review_reasons"])
        self.assertTrue(d["decision"]["human_review_required"])

    def test_no_disagreement_when_model_sees_fraud(self):
        d = decide("T1c", FRAUD_TEXT, model(BILLING, fraud=True), advisory_trigger=True)
        self.assertEqual(d["decision"]["advisory_signals"], [])

    def test_model_can_add_to_fraud(self):
        d = decide("T2", BILLING_TEXT, model(FRAUD, fraud=True))
        self.assertEqual(d["decision"]["proposed_queue"], FRAUD)
        self.assertEqual(d["decision"]["queue_authority"], "model_added_to_fraud")

    def test_agreement_billing_needs_no_review(self):
        d = decide("T3", BILLING_TEXT, model(BILLING, review=True))
        self.assertEqual(d["decision"]["proposed_queue"], BILLING)
        self.assertFalse(d["decision"]["human_review_required"])  # model's advisory Yes ignored


class Degradation(unittest.TestCase):
    def test_model_unavailable_routes_by_rule(self):
        for narrative, queue in ((FRAUD_TEXT, FRAUD), (BILLING_TEXT, BILLING)):
            d = decide("T4", narrative, None)
            self.assertTrue(d["degraded"])
            self.assertEqual(d["decision"]["proposed_queue"], queue)
            self.assertEqual(d["decision"]["advisory_signals"], [])

    def test_unparseable_output_is_ignored(self):
        d = decide("T5", FRAUD_TEXT, parse_model_output("Sorry, I cannot help.").as_dict())
        self.assertTrue(d["degraded"])
        self.assertEqual(d["decision"]["proposed_queue"], FRAUD)


    def test_two_field_schema_degrades(self):
        raw = '{"recommended_routing": "Card Billing Disputes", "human_review_required": true}'
        d = decide("T5b", FRAUD_TEXT, parse_model_output(raw).as_dict())
        self.assertTrue(d["degraded"])

    def test_repaired_output_is_used(self):
        raw = "```json\n" + \
              '{"case_summary": "x", "stated_facts": [], "unknowns": [], "fraud_or_security_concern": False, ' \
              '"recommended_routing": "Card Billing Disputes", "human_review_required": True, "rationale": "x"}\n```'
        pr = parse_model_output(raw).as_dict()
        self.assertEqual(pr["parse_status"], "repaired")
        self.assertFalse(decide("T5c", BILLING_TEXT, pr)["degraded"])


class ReviewTriggers(unittest.TestCase):
    def test_legal_language_forces_review(self):
        d = decide("T6", LEGAL_TEXT, model(BILLING, review=False))
        self.assertIn("legal_or_regulatory_language", d["decision"]["review_reasons"])

    def test_thin_narrative_forces_review(self):
        d = decide("T7", "Charged twice.", None)
        self.assertIn("thin_narrative", d["decision"]["review_reasons"])


class Override(unittest.TestCase):
    def test_leaving_fraud_needs_reason(self):
        d = decide("T8", FRAUD_TEXT, model(BILLING))
        with self.assertRaises(ValueError):
            apply_override(d, BILLING, "emp-1", "looks fine")
        o = apply_override(d, BILLING, "emp-1", "customer_authorized_transaction")
        self.assertEqual(o["overrides"][0]["from_queue"], FRAUD)
        self.assertEqual(d["overrides"], [])  # original proposal preserved

    def test_overrides_chain_and_keep_history(self):
        d = decide("T8b", FRAUD_TEXT, model(BILLING))
        o = apply_override(d, BILLING, "emp-1", "issuer_error_not_fraud")
        o = apply_override(o, FRAUD, "emp-2", "second_review_found_fraud")
        self.assertEqual(len(o["overrides"]), 2)
        self.assertEqual(o["overrides"][1]["from_queue"], BILLING)
        with self.assertRaises(ValueError):  # leaving Fraud again still needs a listed code
            apply_override(o, BILLING, "emp-3", "looks fine")

    def test_reviewer_required(self):
        d = decide("T9", BILLING_TEXT, None)
        with self.assertRaises(ValueError):
            apply_override(d, FRAUD, "", "any")
        with self.assertRaises(ValueError):
            apply_override(d, FRAUD, "   ", "any")
        with self.assertRaises(ValueError):
            apply_override(d, FRAUD, "emp-1", "")


if __name__ == "__main__":
    unittest.main()
