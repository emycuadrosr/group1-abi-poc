import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_development import check_boundary, profile_development


COLUMNS = ["course_record_id", "case_id", "dataset_split", "product", "issue",
           "sub_product", "sub_issue", "consumer_complaint_narrative", "word_count",
           "label_status", "routing_destination", "human_review_required",
           "fraud_indicator"]


def write_fixture(path, split="Development"):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        for record_id in ("DEV-A", "DEV-B"):
            writer.writerow({"course_record_id": record_id, "case_id": record_id,
                "dataset_split": split, "product": "Credit card", "issue": "Billing disputes",
                "sub_product": "", "sub_issue": "", "consumer_complaint_narrative": "Same fee complaint",
                "word_count": "3", "label_status": "Clear",
                "routing_destination": "Card Billing Disputes",
                "human_review_required": "No", "fraud_indicator": "No"})


class BoundaryChecks(unittest.TestCase):
    def test_rejects_target_as_input(self):
        with self.assertRaisesRegex(ValueError, "target leakage"):
            check_boundary(["consumer_complaint_narrative", "routing_destination"],
                           "routing_destination")

    def test_rejects_post_outcome_as_input(self):
        with self.assertRaisesRegex(ValueError, "not approved as intake input"):
            check_boundary(["consumer_complaint_narrative", "company_response_to_consumer"],
                           "routing_destination")

    def test_rejects_non_development_row(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tiny.csv"
            write_fixture(path, "Heldout")
            with self.assertRaisesRegex(ValueError, "non-Development row"):
                profile_development(path, "Credit card", ["consumer_complaint_narrative"],
                                    "routing_destination")

    def test_reports_duplicate_narrative_group(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tiny.csv"
            write_fixture(path)
            result = profile_development(path, "Credit card", ["consumer_complaint_narrative"],
                                         "routing_destination")
            self.assertEqual(result["exact_duplicate_narrative_groups"], [["DEV-A", "DEV-B"]])
            self.assertEqual(result["route_review_counts"][0]["count"], 2)


if __name__ == "__main__":
    unittest.main()
