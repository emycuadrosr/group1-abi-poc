import unittest
from contract.io_contract import parse_model_output
FENCED = '```json\n{"routing_recommendation": "Card Billing Disputes", "human_review_required": false}\n```'
PROSE = 'Here is my analysis:\n{"routing_recommendation": "Card Billing Disputes", "human_review_required": false}'
class Probe(unittest.TestCase):
    def test_fenced(self): parse_model_output(FENCED)
    def test_prose(self): parse_model_output(PROSE)
