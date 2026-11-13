#!/usr/bin/env python3
"""The planted-error figures reproduce from their records.

tools/findings/planted_errors.py recomputes Study B, E1b and the family-gate
calibration from tracked records only (docs/experiments/study_b/,
tools/findings/planted_errors_records.json, pipeline/family_calibration/records/).
This test reruns it and requires the JSON in
tools/findings/expected_planted_errors.json, and requires every published
figure to match its recomputed count.
"""
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "findings"))
import planted_errors  # noqa: E402

EXPECTED = os.path.join(ROOT, "tools", "findings", "expected_planted_errors.json")


class PlantedErrorsReproduce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = json.loads(json.dumps(planted_errors.run()))
        with open(EXPECTED) as f:
            cls.expected = json.load(f)

    def test_each_study_matches_expected(self):
        for name, value in self.expected["studies"].items():
            with self.subTest(study=name):
                self.assertEqual(self.got["studies"][name], value)

    def test_published_rows_match_expected(self):
        self.assertEqual(self.got["published"], self.expected["published"])

    def test_every_published_figure_reproduces(self):
        bad = [f"{r['study']}.{r['figure']}: published {r['published']}, "
               f"recomputed {r['recomputed']}"
               for r in self.got["published"]
               if not (r["match"] and r.get("ci_match", True))]
        self.assertEqual(bad, [])

    def test_item_level_cross_checks(self):
        s = self.got["studies"]
        self.assertTrue(s["study_b"]["missed_items_match_RESULT_json"])
        self.assertTrue(s["e1b"]["missed_items_match_calib2_score"])
        self.assertTrue(all(r["matches_stored_record"] for r in s["family_gate"]["runs"]))

    def test_records_carry_no_text(self):
        with open(planted_errors.RECORDS) as f:
            rec = json.load(f)
        allowed = {"n", "batch", "class", "planted", "verdict"}
        for it in rec["e1b"]["items"]:
            self.assertLessEqual(set(it), allowed)
        for it in rec.get("family_binding_raw", {}).get("items", []):
            self.assertLessEqual(set(it), {"id", "planted", "class", "verdict",
                                           "family_named_correctly"})


if __name__ == "__main__":
    unittest.main()
