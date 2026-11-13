#!/usr/bin/env python3
"""tools/review/analyze.py on synthetic reading records (v3.0.0 items C and D).

The real records do not exist until Damian reads, so these tests build records
with known answers over the committed samples and check every figure the
analysis reports against a hand count.
"""
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "review"))
import analyze  # noqa: E402

REFS = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_reference_sample.json")))
RECALL = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_recall_sample.json")))


def ref_records(support_for, voice_for):
    return {it["item"]: {"item": it["item"], "support": support_for(it), "voice": voice_for(it), "seconds": 120}
            for it in REFS["items"]}


class References(unittest.TestCase):
    def test_reader_who_agrees_with_everything(self):
        recs = ref_records(lambda it: "supported", lambda it: it["pipeline_claim_type"])
        r = analyze.refs_report(REFS, {"a": recs})["readers"]["a"]
        self.assertEqual(r["supported"]["pct"], 100.0)
        self.assertEqual(r["supported"]["weighted_pct"], 100.0)
        self.assertEqual(r["voice_agreement"]["k"], 100)
        self.assertEqual(r["voice_agreement"]["kappa_reader_vs_pipeline"], 1.0)
        conf = r["voice_confusion_pipeline_rows_reader_columns"]
        self.assertEqual(sum(conf[v][v] for v in analyze.VOICES), 100)
        self.assertEqual(r["reading_time"]["total_hours"], round(100 * 120 / 3600, 2))

    def test_counts_by_volume_and_voice_add_up(self):
        # every reported parallel is judged partly, everything else supported
        recs = ref_records(lambda it: "partly" if it["pipeline_claim_type"] == "jung-reports-parallel" else "supported",
                           lambda it: "jung-asserts")
        r = analyze.refs_report(REFS, {"a": recs})["readers"]["a"]
        n_reports = sum(it["pipeline_claim_type"] == "jung-reports-parallel" for it in REFS["items"])
        self.assertEqual(r["supported"]["k"], 100 - n_reports)
        self.assertEqual(r["supported_or_partly"]["k"], 100)
        self.assertEqual(r["supported_by_pipeline_voice"]["jung-reports-parallel"]["k"], 0)
        self.assertEqual(sum(v["n"] for v in r["supported_by_volume"].values()), 100)
        # the reader calls everything Jung's own: agreement equals the asserts count
        n_asserts = sum(it["pipeline_claim_type"] == "jung-asserts" for it in REFS["items"])
        self.assertEqual(r["voice_agreement"]["k"], n_asserts)
        self.assertEqual(r["voice_confusion_pipeline_rows_reader_columns"]["jung-quotes-source"]["jung-asserts"],
                         100 - n_asserts - n_reports)

    def test_two_readers_kappa(self):
        a = ref_records(lambda it: "supported" if it["item"] % 2 else "partly", lambda it: it["pipeline_claim_type"])
        b = ref_records(lambda it: "supported" if it["item"] % 2 else "partly", lambda it: it["pipeline_claim_type"])
        between = analyze.refs_report(REFS, {"a": a, "b": b})["between_readers"]["a / b"]
        self.assertEqual(between["items_read_by_both"], 100)
        self.assertEqual(between["support"]["cohens_kappa"], 1.0)
        c = ref_records(lambda it: "partly" if it["item"] % 2 else "supported", lambda it: it["pipeline_claim_type"])
        self.assertEqual(analyze.refs_report(REFS, {"a": a, "c": c})["between_readers"]["a / c"]["support"]["cohens_kappa"], -1.0)

    def test_weights_are_used(self):
        # only the heaviest-weighted cell is unsupported: the weighted rate falls below the plain one
        top = max(it["weight"] for it in REFS["items"])
        recs = ref_records(lambda it: "not-supported" if it["weight"] == top else "supported", lambda it: "jung-asserts")
        r = analyze.refs_report(REFS, {"a": recs})["readers"]["a"]["supported"]
        self.assertLess(r["weighted_pct"], r["pct"])


class Recall(unittest.TestCase):
    def records(self, missing_per_paragraph):
        out = {}
        for it in RECALL["items"]:
            g = len(it["graph_claims"])
            rows = [{"match": f"G{i + 1}"} for i in range(g)] + [{"match": "missing"}] * missing_per_paragraph
            out[it["item"]] = {"item": it["item"], "listed": rows, "blind_list": rows, "no_relation": False,
                               "graph_judgements": {f"G{i + 1}": "supported" for i in range(g)}}
        return out

    def test_nothing_missing_is_full_recall(self):
        r = analyze.recall_report(RECALL, {"a": self.records(0)}, boot=200)["readers"]["a"]
        self.assertEqual(r["recall"]["pct"], 100.0)
        self.assertEqual(r["recall"]["ci95"], [100.0, 100.0])

    def test_one_missing_per_paragraph(self):
        r = analyze.recall_report(RECALL, {"a": self.records(1)}, boot=500)["readers"]["a"]
        claims = sum(len(it["graph_claims"]) for it in RECALL["items"])
        self.assertEqual(r["captured_unweighted"], claims)
        self.assertEqual(r["relations_unweighted"], claims + len(RECALL["items"]))
        lo, hi = r["recall"]["ci95"]
        self.assertLessEqual(lo, r["recall"]["pct"])
        self.assertGreaterEqual(hi, r["recall"]["pct"])

    def test_unlisted_graph_claim_counts_as_captured_not_blind(self):
        it = next(i for i in RECALL["items"] if len(i["graph_claims"]) >= 1)
        rec = {it["item"]: {"item": it["item"], "listed": [{"match": "missing"}], "blind_list": [],
                            "graph_judgements": {f"G{i + 1}": "supported" for i in range(len(it["graph_claims"]))}}}
        c, t, bc, bt = analyze.paragraph_counts(rec[it["item"]])
        self.assertEqual((c, t, bc, bt), (len(it["graph_claims"]), len(it["graph_claims"]) + 1, 0, 1))


if __name__ == "__main__":
    unittest.main()
