#!/usr/bin/env python3
"""The quoted-share gate (BACKLOG item 17, tools/findings/quote_share_report.py).

The live check fails when seed.json takes any volume over the per-volume cap,
or the aggregate over Damian's threshold once he sets one. The remaining tests
pin the gate's behaviour on synthetic caps and graphs, so a breach is shown to
fail without editing the repo's constants. The corpus comparison runs only
where data/paragraphs.jsonl exists and skips with the reason elsewhere.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "findings"))
import corpus_token_counts as ctc  # noqa: E402
import quote_share_report as qsr  # noqa: E402


def graph(*refs):
    return {"edges": [{"references": [{"volume": v, "quote": q} for v, q in refs]}]}


class LiveGraph(unittest.TestCase):
    def setUp(self):
        self.report = qsr.compute(qsr.load_seed(), qsr.load_counts())

    def test_seed_within_caps(self):
        self.assertEqual(qsr.evaluate(self.report), [])

    def test_counts_cover_every_cited_volume(self):
        missing = [r["volume"] for r in self.report["volumes"] if r["corpus"] is None]
        self.assertEqual(missing, [])

    def test_lowered_cap_fails_the_highest_volume(self):
        hi = max(self.report["volumes"], key=lambda r: r["pct"])
        fails = qsr.evaluate(self.report, cap_pct=hi["pct"] - 0.01)
        self.assertTrue(any(f.startswith(f"CW {hi['volume']}:") for f in fails), fails)

    def test_aggregate_threshold_fails_when_set_below(self):
        agg = self.report["aggregate"]["pct"]
        self.assertEqual(qsr.evaluate(self.report, aggregate_cap_pct=None), [])
        fails = qsr.evaluate(self.report, aggregate_cap_pct=agg - 0.01)
        self.assertEqual(len(fails), 1)
        self.assertTrue(fails[0].startswith("aggregate:"), fails)

    def test_markdown_table_has_a_row_per_volume_and_the_aggregate(self):
        lines = qsr.render_markdown(self.report).splitlines()
        self.assertEqual(len(lines), 2 + len(self.report["volumes"]) + 1)
        self.assertTrue(lines[-1].startswith("| All "))


class Synthetic(unittest.TestCase):
    COUNTS = {"1": 100, "2": 1000}

    def test_shares_and_aggregate(self):
        r = qsr.compute(graph(("1", "one two three"), ("2", "Man's four-five ... six 7")), self.COUNTS)
        by = {x["volume"]: x for x in r["volumes"]}
        self.assertEqual(by["1"]["quoted"], 3)
        self.assertEqual(by["2"]["quoted"], 5)  # letter tokens: man s four five six
        self.assertAlmostEqual(r["aggregate"]["pct"], 100.0 * 8 / 1100)

    def test_over_cap_volume_fails(self):
        r = qsr.compute(graph(("1", " ".join(["w"] * 10))), self.COUNTS)
        # the per-volume cap alone: the aggregate cap is set aside here
        self.assertEqual(qsr.evaluate(r, cap_pct=10.0, aggregate_cap_pct=None), [])
        fails = qsr.evaluate(r, cap_pct=9.0, aggregate_cap_pct=None)
        self.assertEqual(len(fails), 1)
        self.assertIn("CW 1", fails[0])

    def test_uncounted_volume_fails(self):
        r = qsr.compute(graph(("3", "a b c")), self.COUNTS)
        fails = qsr.evaluate(r)
        self.assertTrue(fails and "missing from corpus_token_counts.json" in fails[0])

    def test_aggregate_cap_constant_is_damians(self):
        # Damian set it on 26 Nov 2026: 9.0, the per-volume cap's figure
        self.assertEqual(qsr.AGGREGATE_CAP_PCT, 9.0)
        r = qsr.compute(graph(("1", " ".join(["w"] * 10))), self.COUNTS)
        # 10% in aggregate passes a 50% per-volume cap and breaches the default 9.0
        self.assertEqual(qsr.evaluate(r, cap_pct=50.0), ["aggregate: 10.00% exceeds the aggregate cap of 9.0%"])


NODE = shutil.which("node")


@unittest.skipUnless(NODE, "node is not on PATH")
class ReleaseTokens(unittest.TestCase):
    """docs/RELEASES.md binds {{quote_share_aggregate}}, {{quote_share_highest}}
    and {{quote_share_table}} through web/quote-share.mjs. Each must render the
    report's live figures, and every 3- or 4-digit figure it prints must be on
    the list the build hands the copy contract."""

    @classmethod
    def setUpClass(cls):
        module = os.path.join(ROOT, "web", "quote-share.mjs")
        script = (f"import {{ readQuoteShare, quoteShareTokens }} from {json.dumps(module)};"
                  f"const r = readQuoteShare({json.dumps(ROOT + os.sep)});"
                  "console.log(JSON.stringify(r && quoteShareTokens(r)))")
        out = subprocess.run([NODE, "--input-type=module", "-e", script],
                             capture_output=True, text=True, cwd=ROOT)
        assert out.returncode == 0, out.stderr
        cls.built = json.loads(out.stdout)
        assert cls.built, "web/quote-share.mjs read no report"
        cls.report = qsr.compute(qsr.load_seed(), qsr.load_counts())

    def test_aggregate_token(self):
        self.assertEqual(self.built["tokens"]["quote_share_aggregate"],
                         f"{self.report['aggregate']['pct']:.2f}%")

    def test_highest_token(self):
        hi = max(self.report["volumes"], key=lambda r: r["pct"])
        self.assertEqual(self.built["tokens"]["quote_share_highest"],
                         f"CW {hi['volume']} at {hi['pct']:.2f}%")

    def test_table_token(self):
        lines = self.built["tokens"]["quote_share_table"].split("\n")
        # the shape renderMarkdown in web/build-atlas.mjs reads as a table
        self.assertTrue(lines[0].startswith("|"))
        self.assertRegex(lines[1], r"^\|[\s:|-]+\|?\s*$")
        self.assertEqual(lines[2:-1], [f"| CW {r['volume']} | {r['quoted']} | {r['corpus']} | {r['pct']:.2f}% |"
                                       for r in self.report["volumes"]])
        a = self.report["aggregate"]
        self.assertEqual(lines[-1], f"| All {a['volumes']} volumes | {a['quoted']} | {a['corpus']} | {a['pct']:.2f}% |")

    def test_every_printed_figure_is_on_the_copy_allowlist(self):
        allowed = set(self.built["numbers"])
        for name, text in self.built["tokens"].items():
            for m in re.findall(r"\b\d{3,4}\b", text):
                self.assertIn(int(m), allowed, f"{name}: {m}")

    def test_build_binds_the_tokens_into_the_release_entries(self):
        with open(os.path.join(ROOT, "web", "build-atlas.mjs"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("...(quoteShare ? quoteShare.tokens : {})", js)
        self.assertIn("derived(...quoteShare.numbers)", js)


class CorpusCounts(unittest.TestCase):
    def test_tracked_counts_match_the_local_corpus(self):
        if not os.path.exists(ctc.CORPUS):
            self.skipTest("data/paragraphs.jsonl is local-only and absent here")
        self.assertEqual(ctc.load()["volumes"], ctc.compute()["volumes"])


if __name__ == "__main__":
    unittest.main()
