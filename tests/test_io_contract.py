"""Controlled tests for contract/io_contract.py.

Model outputs below are HAND-WRITTEN to imitate common LLM reply shapes.
They are not outputs of any real model run; no model was called.
Run: python3 -m unittest discover -s tests -v
"""
import unittest
from contract.io_contract import (
    build_model_input, parse_model_output, LeakageError, NARRATIVE_FIELD,
)

# Narrative from the instructor's "What You Are Building" briefing (course example).
FORTINO_EXAMPLE = ("I have disputed this charge twice. I never made this purchase, the merchant "
                   "won't respond, and I'm worried someone has my card information.")

GOOD = ('{"routing_recommendation": "Card Fraud & Security", "human_review_required": true, '
        '"case_record": {"summary": "Unauthorized card transaction; two prior disputes unresolved.", '
        '"key_facts": ["disputed twice", "merchant unresponsive"]}}')


class InputGuard(unittest.TestCase):
    def test_narrative_only_passes(self):
        out = build_model_input({NARRATIVE_FIELD: "  " + FORTINO_EXAMPLE + " "})
        self.assertEqual(out, {NARRATIVE_FIELD: FORTINO_EXAMPLE})

    def test_label_and_post_decision_fields_rejected(self):
        # Fields named in the course data dictionary / Pre-Learn 5 discussion.
        for leak in ["routing_destination", "human_review_required", "recommended_next_action",
                     "company_response_to_consumer", "urgency_level", "label_provenance"]:
            with self.subTest(leak=leak):
                with self.assertRaises(LeakageError):
                    build_model_input({NARRATIVE_FIELD: FORTINO_EXAMPLE, leak: "x"})

    def test_empty_narrative_rejected(self):
        with self.assertRaises(ValueError):
            build_model_input({NARRATIVE_FIELD: "   "})


class OutputParser(unittest.TestCase):
    def assertFailSafe(self, raw):
        r = parse_model_output(raw)
        self.assertFalse(r.valid, r)
        self.assertIsNone(r.routing_recommendation)
        self.assertTrue(r.human_review_required)
        return r

    # --- shapes that must be accepted ---
    def test_bare_json(self):
        r = parse_model_output(GOOD)
        self.assertTrue(r.valid, r.errors)
        self.assertEqual(r.routing_recommendation, "Card Fraud & Security")

    def test_fenced_json(self):          # the v1 failure
        self.assertTrue(parse_model_output("```json\n" + GOOD + "\n```").valid)

    def test_prose_wrapped_json(self):   # the v1 failure
        self.assertTrue(parse_model_output("Here is my analysis:\n" + GOOD + "\nLet me know.").valid)

    def test_label_variant_normalized(self):
        raw = GOOD.replace("Card Fraud & Security", "card  fraud and security")
        self.assertEqual(parse_model_output(raw).routing_recommendation, "Card Fraud & Security")

    def test_model_may_say_no_review(self):
        raw = GOOD.replace('"Card Fraud & Security", "human_review_required": true',
                           '"Card Billing Disputes", "human_review_required": false')
        r = parse_model_output(raw)
        self.assertTrue(r.valid)
        self.assertFalse(r.human_review_required)   # downstream rules may still force review

    # --- shapes that must fail safe: no routing, human review forced ---
    def test_empty(self):             self.assertFailSafe("")
    def test_no_json(self):           self.assertFailSafe("This looks like a billing dispute.")
    def test_truncated_json(self):    self.assertFailSafe(GOOD[:60])
    def test_third_destination(self): self.assertFailSafe(GOOD.replace("Card Fraud & Security", "Collections"))
    def test_missing_case_record(self):
        self.assertFailSafe('{"routing_recommendation": "Card Billing Disputes", "human_review_required": false}')
    def test_string_boolean(self):    self.assertFailSafe(GOOD.replace("true", '"false"'))
    def test_empty_summary(self):
        self.assertFailSafe(GOOD.replace("Unauthorized card transaction; two prior disputes unresolved.", " "))
    def test_duplicate_key(self):
        # json.loads alone would silently keep the last value (Python docs).
        self.assertFailSafe(GOOD.replace('"human_review_required": true',
                                         '"routing_recommendation": "Card Billing Disputes", "human_review_required": true'))
    def test_two_objects(self):       self.assertFailSafe(GOOD + "\n" + GOOD)
    def test_top_level_list(self):    self.assertFailSafe("[" + GOOD + "]")


if __name__ == "__main__":
    unittest.main()
