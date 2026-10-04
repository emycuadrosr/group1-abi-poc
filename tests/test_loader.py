"""Tests for data/loader.py on invented fixture rows (no course data in the repo)."""
import unittest
from data.loader import load_development, rule_error_subgroup, SplitViolation
from contract.io_contract import NARRATIVE_FIELD

DEV = "tests/fixtures/dev_fixture.csv"
MIXED = "tests/fixtures/mixed_fixture.csv"


class Loader(unittest.TestCase):
    def setUp(self):
        self.ds = load_development(DEV)

    def test_heldout_rows_refused_whatever_the_filename(self):
        with self.assertRaises(SplitViolation):
            load_development(MIXED)

    def test_scope_keeps_billing_disputes_only(self):
        self.assertEqual(self.ds.out_of_scope, 1)          # the late-fee row

    def test_duplicate_narrative_dropped_after_normalization(self):
        self.assertEqual(self.ds.dropped_duplicates, ["FIX-004"])
        self.assertEqual(len(self.ds.inputs), 3)

    def test_inputs_are_narrative_only(self):
        for x in self.ds.inputs:
            self.assertEqual(set(x), {NARRATIVE_FIELD})

    def test_targets_and_meta_never_in_inputs(self):
        for x, t, m in zip(self.ds.inputs, self.ds.targets, self.ds.meta):
            self.assertNotIn("routing_destination", x)
            self.assertIn("routing_destination", t)
            self.assertIn("fraud_indicator", m)

    def test_exclude_list_for_cross_file_duplicates(self):
        ds = load_development(DEV, exclude_case_ids={"9002"})
        self.assertIn("FIX-002", ds.dropped_duplicates)

    def test_rule_error_subgroup(self):
        idx = rule_error_subgroup(self.ds)
        self.assertEqual([self.ds.meta[i]["course_record_id"] for i in idx], ["FIX-003"])


class ExcelExport(unittest.TestCase):
    def test_bom_header_is_read(self):
        # The course CSVs begin with a UTF-8 BOM; without utf-8-sig the first column breaks.
        import os, tempfile
        with open(DEV, "rb") as f:
            data = f.read()
        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as t:
            t.write(b"\xef\xbb\xbf" + data)
        try:
            ds = load_development(t.name)
            self.assertEqual(ds.meta[0]["course_record_id"], "FIX-001")
        finally:
            os.remove(t.name)


if __name__ == "__main__":
    unittest.main()
