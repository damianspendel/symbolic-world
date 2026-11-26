#!/usr/bin/env python3
"""The Wikidata spot check (tab W of tools/review/server.py), a separate check
outside the registration note: the sample reproduces from
tools/linking/wikidata_links.json, and `analyze.py wikidata` counts and refuses
as it says.
"""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "review"))
import analyze  # noqa: E402

SAMPLE_PATH = os.path.join(ROOT, "pipeline", "review", "v3_wikidata_check_sample.json")
SAMPLE = json.load(open(SAMPLE_PATH, encoding="utf-8"))
LINKS = os.path.join(ROOT, "tools", "linking", "wikidata_links.json")


def sampled_links_raw():
    """The links file as it stood when the sample was drawn: the working file if its
    sha256 is the one the sample records, else the committed version that has it.
    The file may grow after the draw (Damian's decisions of 2026-11-26, question
    8a, added three links and a no_link list); the sample stays the draw it was."""
    import hashlib
    import subprocess
    want = SAMPLE["source_sha256"]
    with open(LINKS, "rb") as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() == want:
        return raw
    rel = os.path.relpath(LINKS, ROOT)
    revs = subprocess.run(["git", "log", "--format=%H", "--", rel], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.split()
    for rev in revs:
        old = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
        if hashlib.sha256(old).hexdigest() == want:
            return old
    raise AssertionError(f"no version of {rel} has the sample's sha256 {want}")


class Sample(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(LINKS), "tools/linking/wikidata_links.json is not on this branch")
    def test_reproduces_from_the_links_file(self):
        import draw_wikidata_check
        from draw_samples import load_tagged_seed
        graph, _ = load_tagged_seed()
        self.assertEqual(draw_wikidata_check.draw(sampled_links_raw(), graph), SAMPLE)

    @unittest.skipUnless(os.path.exists(LINKS), "tools/linking/wikidata_links.json is not on this branch")
    def test_later_edits_keep_every_link_the_sample_was_drawn_from(self):
        then = json.loads(sampled_links_raw())["links"]
        now = json.load(open(LINKS, encoding="utf-8"))["links"]
        now_by_key = {(l["kind"], l["key"]): l for l in now}
        for l in then:
            self.assertEqual(now_by_key.get((l["kind"], l["key"])), l, l["key"])

    def test_design(self):
        items = SAMPLE["items"]
        self.assertEqual((SAMPLE["n"], len(items), SAMPLE["seed"], SAMPLE["registered"]), (38, 38, 20261113, False))
        self.assertEqual([it["item"] for it in items], list(range(1, 39)))
        self.assertEqual([it["part"] for it in items], ["b"] * 8 + ["c"] * 30)
        self.assertEqual({it["key"] for it in items[:8]},
                         {"christ", "aion", "faust", "brunhilde", "Kabbala denudata", "Lambspringk", "Hoghelande",
                          "Rosarium philosophorum"})
        self.assertEqual(len({it["key"] for it in items}), 38)
        self.assertRegex(SAMPLE["source_sha256"], r"^[0-9a-f]{64}$")
        for it in items:
            self.assertIn(it["kind"], ("figure", "author", "text"))
            self.assertRegex(it["qid"], r"^Q[0-9]+$")
            self.assertEqual(it["wikidata_url"], f"https://www.wikidata.org/wiki/{it['qid']}")
            if it["kind"] == "figure":
                self.assertEqual(it["concept_url"], f"https://symbolicworld.observer/concept-{it['key']}")
            else:
                self.assertNotIn("concept_url", it)
                self.assertEqual(it["label"], it["key"])

    @unittest.skipUnless(os.path.exists(LINKS), "tools/linking/wikidata_links.json is not on this branch")
    def test_every_item_is_an_accepted_link(self):
        links = {(l["kind"], l["key"]): l for l in json.load(open(LINKS))["links"]}
        for it in SAMPLE["items"]:
            l = links[(it["kind"], it["key"])]
            self.assertEqual((l["qid"], l["check"]), (it["qid"], "accept"))


def records(wrong=(), notes="not the same thing"):
    return {it["item"]: {"item": it["item"], "verdict": "wrong" if it["item"] in wrong else "right",
                         "notes": notes if it["item"] in wrong else "", "seconds": 30}
            for it in SAMPLE["items"]}


class Analysis(unittest.TestCase):
    def test_counts_per_part_and_the_wrong_ones(self):
        rep = analyze.wikidata_report(SAMPLE, {"author": records(wrong=(2, 5, 20))})
        r = rep["readers"]["author"]
        self.assertFalse(rep["registered"])
        self.assertEqual((r["parts"]["b"]["n"], r["parts"]["b"]["right"], r["parts"]["b"]["wrong"]), (8, 6, 2))
        self.assertEqual((r["parts"]["c"]["n"], r["parts"]["c"]["right"], r["parts"]["c"]["wrong"]), (30, 29, 1))
        self.assertEqual(r["total"], {"n": 38, "right": 35, "wrong": 3})
        self.assertEqual([w["item"] for w in r["wrong"]], [2, 5, 20])
        self.assertEqual(r["wrong"][0]["key"], SAMPLE["items"][1]["key"])
        self.assertEqual(r["wrong"][0]["notes"], "not the same thing")

    def test_incomplete(self):
        recs = records(wrong=(4,), notes="")
        del recs[38]
        self.assertEqual(analyze.wikidata_incomplete(SAMPLE, {"author": recs}), {"author": [4, 38]})
        self.assertEqual(analyze.wikidata_incomplete(SAMPLE, {"author": records(wrong=(4,))}), {})

    def test_main_refuses_until_complete_and_skips_the_sample_file(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "v3_wikidata_check_sample.json"), "w") as f:
                json.dump(SAMPLE, f)
            recs = records(wrong=(9,))
            partial = [r for r in recs.values() if r["item"] <= 10]
            with open(os.path.join(d, "v3_wikidata_author.json"), "w") as f:
                json.dump(partial, f)
            with open(os.path.join(d, "v3_wikidata_smoke-test.json"), "w") as f:
                json.dump(partial[:1], f)
            old = analyze.REVIEW
            analyze.REVIEW = d
            try:
                self.assertEqual(list(analyze.load_wikidata_readers()), ["author"])
                with self.assertRaises(SystemExit) as cm:
                    analyze.main(["wikidata"])
                self.assertIn("Refusing", str(cm.exception))
                self.assertIn("author: 28", str(cm.exception))
                with open(os.path.join(d, "v3_wikidata_author.json"), "w") as f:
                    json.dump(list(recs.values()), f)
                out = StringIO()
                with redirect_stdout(out):
                    analyze.main(["wikidata"])
                rep = json.loads(out.getvalue())
                self.assertEqual(rep["readers"]["author"]["total"], {"n": 38, "right": 37, "wrong": 1})
            finally:
                analyze.REVIEW = old

    def test_registered_measures_do_not_know_the_check(self):
        self.assertNotIn("wikidata", analyze.FILES)


if __name__ == "__main__":
    unittest.main()
