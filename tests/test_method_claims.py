#!/usr/bin/env python3
"""The /method claims register holds against the pages and the records.

docs/METHOD_CLAIMS.json maps every sentence on /method and /evidence either to
the record or script that proves it, or to a non-factual kind. This test runs
tools/method_claims.py's check and fails when a sentence has no entry, when a
figure on the page differs from its source, when a frozen value drifts, or when
a fact no longer holds in its record.

The second class reruns the check on altered copies of the page and register,
one per over-claim found on 13 November 2026, to show the check would have
stopped each kind: the best family-gate run shown for the pooled runs, the
family check called cross-vendor, and "the auditor's verdict stands" against
139 overruled findings.
"""
import copy
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import method_claims as mc  # noqa: E402

METHOD_HTML = os.path.join(ROOT, "web", "public", "method.html")


def method_main():
    return mc.page_main(METHOD_HTML)


def check_altered(old, new, reg=None):
    html = method_main()
    assert old in html, f"the page no longer carries {old!r}; update this test"
    problems, _, _ = mc.check(reg or mc.load_register(), {"/method": html.replace(old, new, 1)})
    return problems


class RegisterHolds(unittest.TestCase):
    def test_pages_agree_with_the_register(self):
        problems, open_findings, unavailable = mc.check()
        for u in unavailable:
            print("unavailable here:", u)
        for o in open_findings:
            print("open finding:", o)
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_every_claim_names_a_source(self):
        for c in mc.load_register()["claims"]:
            with self.subTest(claim=c["id"]):
                self.assertTrue(c.get("figures") or c.get("facts") or c.get("basis"))


class CheckCatches(unittest.TestCase):
    """Each alteration must produce a problem."""

    def test_best_run_shown_for_pooled_runs(self):
        # 13 Nov over-claim 1, in the page's current shape: the PASS run's
        # 19 of 19 in place of the pooled 73 of 76
        problems = check_altered("caught 73 of 76 planted errors", "caught 19 of 19 planted errors")
        self.assertTrue(any("tests-family-pooled" in p and "calib.caught" in p for p in problems), problems)

    def test_best_run_sentence_of_v240(self):
        # 13 Nov over-claim 1, as v2.4.0 worded it
        problems = check_altered(
            "Pooled across the runs, the gate caught 73 of 76 planted errors",
            "At ruleset v0.7.2 it caught 19 of 19 planted errors and left 39 of 41 clean assignments alone. "
            "Pooled across the runs, the gate caught 73 of 76 planted errors")
        self.assertTrue(any("no register entry" in p and "19 of 19" in p for p in problems), problems)

    def test_family_check_called_cross_vendor(self):
        # 13 Nov over-claim 2: the sentence changes, so it is unmapped
        problems = check_altered("so this check is not cross-vendor", "so this check is cross-vendor")
        self.assertTrue(any("no register entry" in p and "is cross-vendor" in p for p in problems), problems)
        # and a register entry asserting it fails against the records
        reg = copy.deepcopy(mc.load_register())
        c = next(c for c in reg["claims"] if c["id"] == "tests-family-not-xv")
        c["sentence"] = c["sentence"].replace("is not cross-vendor", "is cross-vendor")
        next(f for f in c["facts"] if f["source"] == "calib.cross_vendor")["equals"] = True
        problems = check_altered("so this check is not cross-vendor", "so this check is cross-vendor", reg)
        self.assertTrue(any("calib.cross_vendor = True" in p for p in problems), problems)

    def test_auditor_verdict_stands(self):
        # 13 Nov over-claim 3, the v2.4.0 sentence put back
        old = "Every finding the auditor raises goes to adjudication."
        problems = check_altered(old, "Where gate and auditor disagree on whether the paragraph supports the "
                                      "claim, the auditor's verdict stands. " + old)
        self.assertTrue(any("no register entry" in p and "verdict stands" in p for p in problems), problems)

    def test_overruled_count_changed(self):
        problems = check_altered("overruled 139 and", "overruled 0 and")
        self.assertTrue(any("steps-audit-outcomes" in p and "ablation.overruled gives 139" in p for p in problems),
                        problems)

    def test_unmapped_sentence(self):
        old = "The pipeline drops claims that fail."
        problems = check_altered(old, old + " The gate rejected 12 claims in the first window.")
        self.assertTrue(any("no register entry (it carries 12)" in p for p in problems), problems)

    def test_frozen_value_drift(self):
        reg = copy.deepcopy(mc.load_register())
        c = next(c for c in reg["claims"] if c["id"] == "tests-canaries")
        c["figures"][0]["value"] = "eight"
        problems, _, _ = mc.check(reg)
        self.assertTrue(any("frozen value eight" in p for p in problems), problems)

    def test_number_word_changed(self):
        problems = check_altered("seeds seven deliberately", "seeds eight deliberately")
        self.assertTrue(any("tests-canaries" in p and "rule.canaries gives seven" in p for p in problems), problems)

    def test_non_factual_sentence_with_a_number(self):
        old = "Clicking the claim in the atlas shows the quote."
        reg = copy.deepcopy(mc.load_register())
        entry = next(n for n in reg["non_factual"] if n["sentence"] == old)
        entry["sentence"] = "Clicking the claim in the atlas shows the quote in 2 seconds."
        problems = check_altered(old, entry["sentence"], reg)
        self.assertTrue(any("non-factual sentence carries a number (2)" in p for p in problems), problems)

    @staticmethod
    def register_with_open_finding():
        # The register carries no open finding on steps-audit-windows since
        # Damian's 26 Nov ruling (the sentence now names what 87 counts). These
        # tests put that finding back on a copy: the figure's source moved to the
        # windows whose records hold an adjudication at all (92), with the
        # mismatch against the page's 87 tolerated.
        reg = copy.deepcopy(mc.load_register())
        c = next(c for c in reg["claims"] if c["id"] == "steps-audit-windows")
        c["figures"][0]["source"] = "ablation.windows_with_adjudication_record"
        want = mc.source_value("ablation.windows_with_adjudication_record")[1]
        c["open_finding"] = "test: the figure counts a different set of windows"
        c["open_finding_tolerates"] = [
            f"steps-audit-windows: the page shows 87, ablation.windows_with_adjudication_record gives {want}"]
        return reg, want

    def test_open_finding_excuses_its_mismatch(self):
        reg, _ = self.register_with_open_finding()
        problems, open_findings, _ = mc.check(reg)
        self.assertEqual(problems, [], problems)
        self.assertTrue(any(o.startswith("steps-audit-windows:") for o in open_findings), open_findings)

    def test_open_finding_is_strict(self):
        # once the page and the record agree, the open finding must be cleared
        reg, want = self.register_with_open_finding()
        problems = check_altered("In the 87 of 134 windows", f"In the {want} of 134 windows", reg)
        self.assertTrue(any("steps-audit-windows" in p and "no longer reproduces" in p for p in problems), problems)

    def test_open_finding_excuses_only_its_own_mismatch(self):
        # another figure in the same sentence going wrong fails, open finding or not
        reg, _ = self.register_with_open_finding()
        problems = check_altered("In the 87 of 134 windows", "In the 87 of 135 windows", reg)
        self.assertTrue(any("steps-audit-windows" in p and "135" in p for p in problems), problems)


if __name__ == "__main__":
    unittest.main()
