"""Controlled checks for consequential scoring and data-boundary failures."""
import json
import tempfile
import unittest
from pathlib import Path
from adaptation_eval import prepare, strict_load, validate


def prediction():
    return {'case_summary': 'A customer disputes a charge.', 'stated_facts': ['Charge disputed'],
            'unknowns': [], 'fraud_or_security_concern': False,
            'recommended_routing': 'Card Billing Disputes', 'human_review_required': True,
            'rationale': 'Employee review is recommended.'}


class GuardTests(unittest.TestCase):
    def test_duplicate_route_rejected(self):
        with self.assertRaises(ValueError):
            strict_load('{"recommended_routing":"Card Billing Disputes",'
                        '"recommended_routing":"Card Fraud & Security"}')

    def test_string_false_rejected(self):
        obj = prediction()
        obj['human_review_required'] = 'false'
        self.assertIn('human_review_required: boolean required', validate(obj))

    def test_unknown_route_rejected(self):
        obj = prediction()
        obj['recommended_routing'] = 'Legal Department'
        self.assertIn('routing destination not permitted', validate(obj))

    def test_schema_and_length(self):
        obj = prediction()
        self.assertEqual(validate(obj), [])
        obj['case_summary'] = 'word ' * 61
        self.assertIn('case_summary: word limit exceeded', validate(obj))

    def test_heldout_refused_before_open(self):
        with tempfile.TemporaryDirectory() as folder:
            # No such input exists: a ValueError, rather than FileNotFoundError, proves
            # the filename boundary runs before an attempted file open.
            with self.assertRaisesRegex(ValueError, 'before file access'):
                prepare('/does/not/exist/ABI_Heldout_Evaluation_1500.csv', folder)


if __name__ == '__main__':
    unittest.main()
