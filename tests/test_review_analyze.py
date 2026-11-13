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
STAGES = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_stages_sample.json")))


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


def stage_records(support_for, prefer_side="proposal"):
    """Synthetic reading-C records. support_for(item, side) answers for the
    proposal or the correction; prefer_side names the side the reader prefers."""
    out = {}
    for it in STAGES["items"]:
        rec = {"item": it["item"], "voice": "jung-asserts", "seconds": 90}
        if it.get("ab_order"):
            a, b = ("proposal", "correction") if it["ab_order"] == "proposal-A" else ("correction", "proposal")
            rec.update({"ab_order": it["ab_order"], "support_A": support_for(it, a), "support_B": support_for(it, b),
                        "prefer": "A" if prefer_side == a else "B" if prefer_side == b else prefer_side})
        else:
            rec["support"] = support_for(it, "proposal")
        out[it["item"]] = rec
    return out


class Stages(unittest.TestCase):
    def groups(self):
        c = {}
        for it in STAGES["items"]:
            c[it["group"]] = c.get(it["group"], 0) + 1
        return c

    def test_sample_design(self):
        self.assertEqual(STAGES["n"], 110)
        self.assertEqual(self.groups(), {"gate-rejected": 20, "audit-dropped": 20, "kept-despite-finding": 20,
                                         "control": 20, "corrected-node-relation": 15,
                                         "corrected-voice-confidence": 15})
        self.assertEqual(sum(s["drawn"] for s in STAGES["strata"]), 110)
        sides = [it["ab_order"] for it in STAGES["items"] if it["group"] == "corrected-node-relation"]
        self.assertEqual(sorted(set(sides)), ["correction-A", "proposal-A"])
        self.assertFalse(any("ab_order" in it for it in STAGES["items"] if it["group"] != "corrected-node-relation"))
        for it in STAGES["items"]:
            self.assertFalse({"subject", "relation", "object", "quote"} & set(it), it["item"])

    def test_reader_who_agrees_with_the_pipeline(self):
        removed = {"gate-rejected", "audit-dropped"}
        recs = stage_records(lambda it, side: "not-supported" if it["group"] in removed else
                             "partly" if it["group"] == "kept-despite-finding" or side == "proposal" and
                             it["group"].startswith("corrected") else "supported", prefer_side="correction")
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]
        self.assertEqual(r["removed_not_supported"]["k"], 40)
        self.assertEqual(r["removed_not_supported"]["n"], 40)
        self.assertEqual(r["controls_not_supported"]["k"], 0)
        self.assertEqual(r["controls_not_supported"]["n"], 20)
        self.assertEqual(r["kept_despite_finding_partly_or_not"]["pct"], 100.0)
        self.assertEqual(r["corrections_preferred"], {"k": 15, "n": 15, "pct": 100.0, "ci95": analyze.wilson(15, 15)})
        self.assertEqual(r["by_group"]["corrected-node-relation"]["correction_answers"], {"supported": 15})
        self.assertEqual(r["reading_time"]["total_hours"], round(110 * 90 / 3600, 2))

    def test_sides_are_unblinded_by_ab_order(self):
        # the reader always presses A: the share preferring the correction equals
        # the number of pairs that showed the correction as A
        recs = stage_records(lambda it, side: "supported", prefer_side="proposal")
        for rec in recs.values():
            if "prefer" in rec:
                rec["prefer"] = "A"
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]
        n_corr_a = sum(it.get("ab_order") == "correction-A" for it in STAGES["items"])
        self.assertEqual(r["corrections_preferred"]["k"], n_corr_a)
        self.assertEqual(r["removed_not_supported"]["k"], 0)
        lo, hi = r["removed_not_supported"]["ci95"]
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 10.0)

    def test_half_the_removed_claims(self):
        recs = stage_records(lambda it, side: "not-supported" if it["item"] % 2 else "supported")
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]
        want = sum(it["item"] % 2 for it in STAGES["items"] if it["group"] in ("gate-rejected", "audit-dropped"))
        self.assertEqual(r["removed_not_supported"]["k"], want)
        self.assertEqual(r["removed_not_supported"]["ci95"], analyze.wilson(want, 40))


if __name__ == "__main__":
    unittest.main()
