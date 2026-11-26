#!/usr/bin/env python3
"""tools/review/analyze.py on synthetic reading records (v3.0.0 readings A to D).

The real records do not exist until Damian reads, so these tests build records
with known answers over the committed samples and check every figure the
analysis reports against a hand count.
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

REFS = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_reference_sample.json")))
RECALL = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_recall_sample.json")))
STAGES = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_stages_sample.json")))
BOOT = 300


def full(rec, hedge="no", fault="relation-otherwise-wrong"):
    """Add the questions a single-claim record must answer after its support answer."""
    if rec["support"] in ("supported", "partly"):
        rec.setdefault("hedge", hedge)
    if rec["support"] in ("partly", "not-supported"):
        rec.setdefault("fault", fault)
    return rec


def ref_records(support_for, voice_for, hedge_for=lambda it: "no", fault_for=lambda it: "relation-otherwise-wrong",
                items=None):
    out = {}
    for it in items or REFS["items"]:
        rec = {"item": it["item"], "support": support_for(it), "voice": voice_for(it), "seconds": 120}
        out[it["item"]] = full(rec, hedge_for(it), fault_for(it))
    return out


class References(unittest.TestCase):
    def report(self, readers, boot=BOOT):
        return analyze.refs_report(REFS, readers, boot=boot)

    def test_reader_who_agrees_with_everything(self):
        recs = ref_records(lambda it: "supported", lambda it: it["pipeline_claim_type"])
        r = self.report({"a": recs})["readers"]["a"]
        self.assertEqual(r["supported_unweighted_beside_it"]["pct"], 100.0)
        self.assertEqual(r["supported_weighted_headline"]["pct"], 100.0)
        self.assertEqual(r["supported_weighted_headline"]["ci95"], [100.0, 100.0])
        self.assertEqual(r["voice_agreement"]["k"], 100)
        self.assertEqual(r["voice_agreement"]["kappa_reader_vs_pipeline"], 1.0)
        conf = r["voice_confusion_pipeline_rows_reader_columns"]
        self.assertEqual(sum(conf[v][v] for v in analyze.VOICES), 100)
        self.assertEqual(r["reading_time"]["total_hours"], round(100 * 120 / 3600, 2))

    def test_headline_is_first_and_weighted(self):
        r = self.report({"a": ref_records(lambda it: "supported", lambda it: "jung-asserts")})["readers"]["a"]
        keys = [k for k in r if k.startswith("supported_")]
        self.assertEqual(keys[:2], ["supported_weighted_headline", "supported_unweighted_beside_it"])
        self.assertIn("bootstrap within pipeline voice class", r["supported_weighted_headline"]["interval"])

    def test_counts_by_volume_and_voice_add_up(self):
        # every reported parallel is judged partly, everything else supported
        recs = ref_records(lambda it: "partly" if it["pipeline_claim_type"] == "jung-reports-parallel" else "supported",
                           lambda it: "jung-asserts")
        r = self.report({"a": recs})["readers"]["a"]
        n_reports = sum(it["pipeline_claim_type"] == "jung-reports-parallel" for it in REFS["items"])
        self.assertEqual(r["supported_unweighted_beside_it"]["k"], 100 - n_reports)
        self.assertEqual(r["supported_or_partly"]["k"], 100)
        self.assertEqual(r["supported_by_pipeline_voice"]["jung-reports-parallel"]["k"], 0)
        self.assertEqual(sum(v["n"] for v in r["supported_by_volume"].values()), 100)
        n_asserts = sum(it["pipeline_claim_type"] == "jung-asserts" for it in REFS["items"])
        self.assertEqual(r["voice_agreement"]["k"], n_asserts)
        self.assertEqual(r["voice_confusion_pipeline_rows_reader_columns"]["jung-quotes-source"]["jung-asserts"],
                         100 - n_asserts - n_reports)

    def test_voice_agreement_by_class_has_wilson(self):
        recs = ref_records(lambda it: "supported", lambda it: "jung-asserts")
        by = self.report({"a": recs})["readers"]["a"]["voice_agreement_by_pipeline_voice"]
        n_asserts = sum(it["pipeline_claim_type"] == "jung-asserts" for it in REFS["items"])
        self.assertEqual(by["jung-asserts"], {"k": n_asserts, "n": n_asserts, "pct": 100.0,
                                              "ci95": analyze.wilson(n_asserts, n_asserts)})
        n_rep = sum(it["pipeline_claim_type"] == "jung-reports-parallel" for it in REFS["items"])
        self.assertEqual(by["jung-reports-parallel"]["ci95"], analyze.wilson(0, n_rep))

    def test_weights_are_used_and_bootstrap_brackets_the_point(self):
        top = max(it["weight"] for it in REFS["items"])
        recs = ref_records(lambda it: "not-supported" if it["weight"] == top else "supported", lambda it: "jung-asserts")
        r = self.report({"a": recs})["readers"]["a"]
        w, u = r["supported_weighted_headline"], r["supported_unweighted_beside_it"]
        self.assertLess(w["pct"], u["pct"])
        lo, hi = w["ci95"]
        self.assertLessEqual(lo, w["pct"])
        self.assertGreaterEqual(hi, w["pct"])
        self.assertLess(lo, hi)
        # fixed seed: the same records give the same interval
        self.assertEqual(self.report({"a": recs})["readers"]["a"]["supported_weighted_headline"]["ci95"], w["ci95"])

    def test_bootstrap_stays_inside_voice_class(self):
        # a sample of two voice classes, equal weights inside each: asserts all
        # Supported, reports all Not supported. Resampling inside each class keeps
        # every draw at the point estimate; resampling across classes would not.
        items = [{"item": i, "volume": "14", "weight": 1.0 if i <= 10 else 3.0,
                  "pipeline_claim_type": "jung-asserts" if i <= 10 else "jung-reports-parallel",
                  "pipeline_confidence": "high"} for i in range(1, 21)]
        sample = {"graph_release": "v2.4.0", "n": 20, "items": items}
        recs = {it["item"]: full({"item": it["item"], "support": "supported" if it["item"] <= 10 else "not-supported",
                                  "voice": "jung-asserts"}) for it in items}
        w = analyze.refs_report(sample, {"a": recs}, boot=BOOT)["readers"]["a"]["supported_weighted_headline"]
        self.assertEqual(w["pct"], 25.0)
        self.assertEqual(w["ci95"], [25.0, 25.0])

    def test_commitment_agreement(self):
        def hedge(it):
            return "yes" if analyze.confidence_class(it["pipeline_confidence"]) in ("medium", "low") else "no"
        recs = ref_records(lambda it: "supported", lambda it: "jung-asserts", hedge_for=hedge)
        c = self.report({"a": recs})["readers"]["a"]["commitment_agreement"]
        self.assertEqual((c["k"], c["n"]), (100, 100))
        self.assertEqual(c["ci95"], analyze.wilson(100, 100))
        # "high -> medium" counts as medium: a yes matches it
        lowered = [it for it in REFS["items"] if it["pipeline_confidence"] == "high -> medium"]
        self.assertEqual(len(lowered), 1)
        self.assertTrue(analyze.hedge_matches("yes", "high -> medium"))
        self.assertFalse(analyze.hedge_matches("no", "high -> medium"))
        self.assertEqual(c["table_pipeline_confidence_rows_hedge_columns"]["medium"]["yes"],
                         sum(analyze.confidence_class(it["pipeline_confidence"]) == "medium" for it in REFS["items"]))

    def test_commitment_counts_only_supported_or_partly(self):
        recs = ref_records(lambda it: "not-supported" if it["item"] <= 30 else "supported",
                           lambda it: "jung-asserts", hedge_for=lambda it: "no")
        c = self.report({"a": recs})["readers"]["a"]["commitment_agreement"]
        self.assertEqual(c["n"], 70)
        high = sum(analyze.confidence_class(it["pipeline_confidence"]) == "high" for it in REFS["items"] if it["item"] > 30)
        self.assertEqual(c["k"], high)

    def test_fault_kinds_beside_planted_classes(self):
        faults = list(analyze.FAULTS)
        recs = ref_records(lambda it: "partly" if it["item"] <= 14 else "supported", lambda it: "jung-asserts",
                           fault_for=lambda it: faults[(it["item"] - 1) % 7])
        rep = self.report({"a": recs})
        f = rep["readers"]["a"]["fault_kinds"]
        self.assertEqual({k: v["count"] for k, v in f.items()}, {k: 2 for k in faults})
        self.assertEqual(f["neighbouring-node"]["planted_classes"], ["near-referent-drift (Study B)"])
        self.assertEqual(f["analogy-made-identity"]["planted_classes"],
                         ["analogy-to-identity (Study B)", "identity-overreach (E1b)"])
        rates = rep["planted_class_catch_rates"]
        self.assertEqual(rates["reversal (E1b)"]["caught"], 23)
        self.assertEqual(rates["near-referent-drift (Study B)"]["caught"], 24)

    def test_two_readers_kappa_and_hedge(self):
        a = ref_records(lambda it: "supported" if it["item"] % 2 else "partly", lambda it: it["pipeline_claim_type"])
        b = ref_records(lambda it: "supported" if it["item"] % 2 else "partly", lambda it: it["pipeline_claim_type"])
        between = self.report({"a": a, "b": b})["between_readers"]["a / b"]
        self.assertEqual(between["items_read_by_both"], 100)
        self.assertEqual(between["support"]["cohens_kappa"], 1.0)
        self.assertEqual(between["hedge"]["raw_agreement_pct"], 100.0)
        self.assertEqual(between["supported_where_both_agree_on_support"]["k"], 50)
        c = ref_records(lambda it: "partly" if it["item"] % 2 else "supported", lambda it: it["pipeline_claim_type"],
                        hedge_for=lambda it: "yes" if it["item"] % 4 == 0 else "no")
        bc = self.report({"a": a, "c": c})["between_readers"]["a / c"]
        self.assertEqual(bc["support"]["cohens_kappa"], -1.0)
        self.assertEqual(bc["hedge"]["n"], 100)
        self.assertEqual(bc["hedge"]["raw_agreement_pct"], 75.0)

    def test_reread_pair_is_reading_d(self):
        first25 = [it for it in REFS["items"] if it["item"] <= 25]
        a = ref_records(lambda it: "supported", lambda it: "jung-asserts")
        d = ref_records(lambda it: "supported" if it["item"] % 5 else "partly", lambda it: "jung-asserts",
                        items=first25)
        e = self.report({"author": a, "author-reread": d})["between_readers"]["author / author-reread"]
        self.assertTrue(e["reading_D"])
        self.assertEqual(e["items_read_by_both"], 25)
        self.assertEqual(e["support"]["raw_agreement_pct"], 80.0)
        self.assertEqual(e["voice"]["raw_agreement_pct"], 100.0)
        self.assertEqual(e["hedge"]["n"], 25)


class Completeness(unittest.TestCase):
    def test_complete_reading_passes(self):
        recs = ref_records(lambda it: "supported", lambda it: "jung-asserts")
        self.assertEqual(analyze.incomplete("refs", REFS, {"a": recs}), {})

    def test_missing_items_and_missing_questions(self):
        recs = ref_records(lambda it: "partly", lambda it: "jung-asserts")
        del recs[7]
        del recs[8]["hedge"]
        del recs[9]["fault"]
        recs[10]["fault"] = "other"  # Other needs a note
        self.assertEqual(analyze.incomplete("refs", REFS, {"a": recs}), {"a": [7, 8, 9, 10]})
        recs[10]["notes"] = "a reason"
        self.assertEqual(analyze.incomplete("refs", REFS, {"a": recs}), {"a": [7, 8, 9]})

    def test_scope_first_and_reread(self):
        first50 = [it for it in REFS["items"] if it["item"] <= 50]
        recs = ref_records(lambda it: "supported", lambda it: "jung-asserts", items=first50)
        for r in recs.values():
            r["scope_first"] = 50
        self.assertEqual(analyze.incomplete("refs", REFS, {"second": recs}), {})
        first25 = [it for it in REFS["items"] if it["item"] <= 25]
        rr = ref_records(lambda it: "supported", lambda it: "jung-asserts", items=first25)
        self.assertEqual(analyze.incomplete("refs", REFS, {"author-reread": rr}), {})
        del rr[25]
        self.assertEqual(analyze.incomplete("refs", REFS, {"author-reread": rr}), {"author-reread": [25]})
        # without a scope, 50 items is a partial reading of 100
        for r in recs.values():
            del r["scope_first"]
        self.assertEqual(len(analyze.incomplete("refs", REFS, {"second": recs})["second"]), 50)

    def test_main_refuses_a_partial_reading_but_reports_time(self):
        recs = ref_records(lambda it: "supported", lambda it: "jung-asserts",
                           items=[it for it in REFS["items"] if it["item"] <= 10])
        with tempfile.TemporaryDirectory() as d:
            for name in ("v3_reference_sample.json",):
                with open(os.path.join(d, name), "w") as f:
                    json.dump(REFS, f)
            with open(os.path.join(d, "v3_refs_author.json"), "w") as f:
                json.dump(list(recs.values()), f)
            old = analyze.REVIEW
            analyze.REVIEW = d
            try:
                with self.assertRaises(SystemExit) as cm:
                    analyze.main(["refs"])
                self.assertIn("Refusing", str(cm.exception))
                out = StringIO()
                with redirect_stdout(out):
                    analyze.main(["refs", "--time-only"])
                t = json.loads(out.getvalue())["author"]
                self.assertEqual(t["items_saved"], 10)
                self.assertEqual(t["reading_time"]["total_hours"], round(10 * 120 / 3600, 2))
            finally:
                analyze.REVIEW = old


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
        self.assertEqual(r["recall_unstratified_bootstrap_check"]["ci95"], [100.0, 100.0])

    def test_one_missing_per_paragraph(self):
        r = analyze.recall_report(RECALL, {"a": self.records(1)}, boot=500)["readers"]["a"]
        claims = sum(len(it["graph_claims"]) for it in RECALL["items"])
        self.assertEqual(r["captured_unweighted"], claims)
        self.assertEqual(r["relations_unweighted"], claims + len(RECALL["items"]))
        for ci in (r["recall"]["ci95"], r["recall_unstratified_bootstrap_check"]["ci95"]):
            lo, hi = ci
            self.assertLessEqual(lo, r["recall"]["pct"])
            self.assertGreaterEqual(hi, r["recall"]["pct"])
        self.assertIn("across all volumes", r["recall_unstratified_bootstrap_check"]["method"])

    def test_unlisted_graph_claim_counts_as_captured_not_blind(self):
        it = next(i for i in RECALL["items"] if len(i["graph_claims"]) >= 1)
        rec = {it["item"]: {"item": it["item"], "listed": [{"match": "missing"}], "blind_list": [],
                            "graph_judgements": {f"G{i + 1}": "supported" for i in range(len(it["graph_claims"]))}}}
        c, t, bc, bt = analyze.paragraph_counts(rec[it["item"]])
        self.assertEqual((c, t, bc, bt), (len(it["graph_claims"]), len(it["graph_claims"]) + 1, 0, 1))

    def test_recall_completeness(self):
        recs = self.records(0)
        self.assertEqual(analyze.incomplete("recall", RECALL, {"a": recs}), {})
        recs[3]["listed"] = [{"match": ""}]
        self.assertEqual(analyze.incomplete("recall", RECALL, {"a": recs}), {"a": [3]})


SB = [it for it in STAGES["items"] if it["group"] == "studyb-control"]


def stage_records(support_for, prefer_side="proposal", voice_for=None, hedge_for=None):
    """Synthetic reading-C records. support_for(item, side) answers for the
    proposal or the correction; prefer_side names the side the reader prefers.
    By default the reader agrees with an item's labels where the sample has them."""
    out = {}
    for it in STAGES["items"]:
        voice = voice_for(it) if voice_for else it.get("pipeline_claim_type", "jung-asserts")
        rec = {"item": it["item"], "voice": voice, "seconds": 90}
        if it.get("ab_order"):
            a, b = ("proposal", "correction") if it["ab_order"] == "proposal-A" else ("correction", "proposal")
            rec.update({"ab_order": it["ab_order"], "support_A": support_for(it, a), "support_B": support_for(it, b),
                        "prefer": "A" if prefer_side == a else "B" if prefer_side == b else prefer_side})
        else:
            rec["support"] = support_for(it, "proposal")
            if hedge_for:
                h = hedge_for(it)
            else:
                conf = it.get("pipeline_confidence") or (it.get("label_corrected") or {}).get("confidence") or "high"
                h = "yes" if analyze.confidence_class(conf) in ("medium", "low") else "no"
            full(rec, h)
        out[it["item"]] = rec
    return out


class Stages(unittest.TestCase):
    def groups(self):
        c = {}
        for it in STAGES["items"]:
            c[it["group"]] = c.get(it["group"], 0) + 1
        return c

    def test_sample_design(self):
        self.assertEqual(STAGES["n"], 185)
        self.assertEqual(self.groups(), {"gate-rejected": 20, "audit-dropped": 20, "kept-despite-finding": 20,
                                         "control": 20, "corrected-node-relation": 15,
                                         "corrected-voice-confidence": 15, "studyb-control": 75})
        self.assertEqual(sum(s["drawn"] for s in STAGES["strata"]), 185)
        self.assertEqual([it["item"] for it in STAGES["items"]], list(range(1, 186)))
        sides = [it["ab_order"] for it in STAGES["items"] if it["group"] == "corrected-node-relation"]
        self.assertEqual((sides.count("proposal-A"), sides.count("correction-A")), (8, 7))
        self.assertFalse(any("ab_order" in it for it in STAGES["items"] if it["group"] != "corrected-node-relation"))
        for it in STAGES["items"]:
            self.assertFalse({"subject", "relation", "object", "quote", "paragraph_text", "reason"} & set(it), it["item"])
        for it in STAGES["items"]:
            if it["group"] == "corrected-voice-confidence":
                self.assertNotEqual(it["label_proposed"], it["label_corrected"])

    def test_studyb_draw(self):
        meta = STAGES["studyb"]
        self.assertEqual({g["key"]: g["flagged"] for g in meta["gates"]},
                         {"fable-5": 12, "fable-5-2": 23, "opus-5-5": 40, "gemini-3-1-pro": 30})
        self.assertEqual(meta["controls_by_number_of_gates_flagging"], {"0": 45, "1": 27, "2": 14, "3": 6, "4": 8})
        self.assertEqual((meta["flagged_read_all"], meta["unflagged_population"], meta["unflagged_drawn"]), (55, 45, 20))
        flagged = [it for it in SB if it["studyb_stratum"] == "flagged"]
        self.assertEqual(len(flagged), 55)
        self.assertTrue(all(it["gates_flagged"] for it in flagged))
        self.assertTrue(all(not it["gates_flagged"] for it in SB if it["studyb_stratum"] == "unflagged"))
        self.assertEqual(len({it["studyb_n"] for it in SB}), 75)

    def test_studyb_draw_reproduces_from_the_records(self):
        import random
        import draw_samples
        items, strata, meta = draw_samples.draw_studyb(random.Random(f"{draw_samples.SEED}-studyb"))
        self.assertEqual(sorted(it["studyb_n"] for it in items), sorted(it["studyb_n"] for it in SB))
        self.assertEqual(meta, STAGES["studyb"])

    def test_reader_who_agrees_with_the_pipeline(self):
        removed = {"gate-rejected", "audit-dropped"}
        recs = stage_records(lambda it, side: "not-supported" if it["group"] in removed else
                             "partly" if it["group"] == "kept-despite-finding" or side == "proposal" and
                             it["group"] == "corrected-node-relation" else "supported", prefer_side="correction")
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]
        self.assertEqual((r["removed_not_supported"]["k"], r["removed_not_supported"]["n"]), (40, 40))
        self.assertEqual(r["rejected_not_supported"], {"k": 20, "n": 20, "pct": 100.0, "ci95": analyze.wilson(20, 20)})
        self.assertEqual(r["dropped_not_supported"]["k"], 20)
        self.assertEqual((r["controls_not_supported"]["k"], r["controls_not_supported"]["n"]), (0, 20))
        self.assertEqual(r["kept_despite_finding_partly_or_not"]["pct"], 100.0)
        rw = r["reworded_corrections_counts"]
        self.assertEqual((rw["n"], rw["prefer_correction"]), (15, 15))
        self.assertNotIn("ci95", rw)
        self.assertEqual(rw["support_proposal_rows_correction_columns"]["partly"]["supported"], 15)
        labels = {s["drop_label"]: s["drawn"] for s in STAGES["strata"] if s["group"] == "audit-dropped"}
        self.assertEqual({k: v.get("not-supported", 0) for k, v in r["dropped_by_label_counts"].items()}, labels)
        self.assertEqual(r["reading_time"]["total_hours"], round(185 * 90 / 3600, 2))

    def test_relabelled_counts(self):
        relab = [it for it in STAGES["items"] if it["group"] == "corrected-voice-confidence"]

        def voice(it):
            return it["label_corrected"]["claim_type"] if "label_corrected" in it else it.get("pipeline_claim_type", "jung-asserts")
        recs = stage_records(lambda it, side: "supported", voice_for=voice)
        rl = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]["relabelled_corrections_counts"]
        # the two medium -> low corrections are counted apart, never as matches or mismatches
        self.assertEqual((rl["n"], rl["matches_label_after_correction"], rl["does_not_match"],
                          rl["apart_hedge_cannot_show_the_change"], rl["apart_no_hedge_answer"]), (15, 13, 0, 2, 0))
        self.assertNotIn("ci95", rl)
        n_conf = sum(it["label_corrected"]["confidence"] != it["label_proposed"]["confidence"] for it in relab)
        self.assertEqual(rl["confidence_changed"], {"k": n_conf, "n": n_conf, "hedge_not_asked": 0,
                                                     "same_hedge_answer_before_and_after": 2})
        # the same reader answers with the labels before correction: nothing matches
        recs2 = stage_records(lambda it, side: "supported",
                              voice_for=lambda it: it["label_proposed"]["claim_type"] if "label_proposed" in it
                              else it.get("pipeline_claim_type", "jung-asserts"),
                              hedge_for=lambda it: ("yes" if analyze.confidence_class(it["label_proposed"]["confidence"])
                                                    in ("medium", "low") else "no") if "label_proposed" in it else "no")
        rl2 = analyze.stages_report(STAGES, {"a": recs2})["readers"]["a"]["relabelled_corrections_counts"]
        # answering with the labels before correction matches nothing; the two the hedge cannot show stay apart
        self.assertEqual((rl2["matches_label_after_correction"], rl2["does_not_match"],
                          rl2["apart_hedge_cannot_show_the_change"]), (0, 13, 2))
        # a Not supported answer has no hedge: counted apart, not as a mismatch
        recs3 = stage_records(lambda it, side: "not-supported", voice_for=voice)
        rl3 = analyze.stages_report(STAGES, {"a": recs3})["readers"]["a"]["relabelled_corrections_counts"]
        self.assertEqual(rl3["apart_no_hedge_answer"], n_conf)
        self.assertEqual(rl3["matches_label_after_correction"] + rl3["does_not_match"], 15 - n_conf)
        self.assertEqual(rl2["confidence_changed"]["same_hedge_answer_before_and_after"], 2)

    def test_sides_are_unblinded_by_ab_order(self):
        recs = stage_records(lambda it, side: "supported", prefer_side="proposal")
        for rec in recs.values():
            if "prefer" in rec:
                rec["prefer"] = "A"
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]
        n_corr_a = sum(it.get("ab_order") == "correction-A" for it in STAGES["items"])
        self.assertEqual(r["reworded_corrections_counts"]["prefer_correction"], n_corr_a)
        self.assertEqual(r["removed_not_supported"]["k"], 0)
        lo, hi = r["removed_not_supported"]["ci95"]
        self.assertEqual(lo, 0.0)
        self.assertLess(hi, 10.0)

    def test_completeness_of_stage_records(self):
        recs = stage_records(lambda it, side: "partly")
        self.assertEqual(analyze.incomplete("stages", STAGES, {"a": recs}), {})
        ab = next(it["item"] for it in STAGES["items"] if it.get("ab_order"))
        del recs[ab]["prefer"]
        self.assertEqual(analyze.incomplete("stages", STAGES, {"a": recs}), {"a": [ab]})


class StudyBControls(unittest.TestCase):
    def report(self, faulty_if):
        """The reader finds a control faulty (support Partly) when faulty_if(item)."""
        recs = stage_records(lambda it, side: "partly" if it["group"] == "studyb-control" and faulty_if(it)
                             else "supported")
        return analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]["studyb_controls"]

    def test_reader_finds_exactly_the_opus_flags_faulty(self):
        r = self.report(lambda it: "opus-5-5" in it["gates_flagged"])
        g = r["per_gate"]
        self.assertEqual(g["opus-5-5"]["flagged"], 40)
        self.assertEqual(g["opus-5-5"]["flagged_and_faulty"], {"k": 40, "n": 40, "pct": 100.0,
                                                              "ci95": analyze.wilson(40, 40)})
        both = sum(1 for it in SB if "fable-5" in it["gates_flagged"] and "opus-5-5" in it["gates_flagged"])
        self.assertEqual(g["fable-5"]["flagged_and_faulty"]["k"], both)
        self.assertEqual(g["fable-5"]["flagged"], 12)
        self.assertEqual(r["unflagged_sample_faulty"]["k"], 0)
        self.assertEqual(r["unflagged_sample_faulty"]["n"], 20)
        # Opus passed every clean control and caught every faulty one
        self.assertEqual(g["opus-5-5"]["corrected_specificity_pct"]["point"], 100.0)
        self.assertEqual(g["opus-5-5"]["catch_rate_pct"]["point"], 100.0)
        # Fable 5: clean flagged controls it passed, plus the 45 unflagged, over all clean controls
        clean_flagged = [it for it in SB if it["studyb_stratum"] == "flagged" and "opus-5-5" not in it["gates_flagged"]]
        passed = sum("fable-5" not in it["gates_flagged"] for it in clean_flagged)
        self.assertEqual(g["fable-5"]["corrected_specificity_pct"]["point"],
                         round(100 * (passed + 45) / (len(clean_flagged) + 45), 1))
        self.assertEqual(g["fable-5"]["catch_rate_pct"]["point"], round(100 * both / 40, 1))
        self.assertEqual(r["faulty_by_number_of_gates_flagging"]["0"], {"k": 0, "n": 20})
        self.assertEqual(sum(v["n"] for v in r["faulty_by_number_of_gates_flagging"].values()), 75)

    def test_unflagged_faults_scale_and_range(self):
        unflagged = sorted(it["item"] for it in SB if it["studyb_stratum"] == "unflagged")
        bad = set(unflagged[:5])
        r = self.report(lambda it: it["item"] in bad or len(it["gates_flagged"]) == 4)
        self.assertEqual(r["unflagged_sample_faulty"]["k"], 5)
        self.assertEqual(r["unflagged_sample_faulty"]["ci95"], analyze.wilson(5, 20))
        est = r["unflagged_clean_estimate"]
        lo, hi = analyze.wilson_raw(15, 20)
        self.assertEqual(est["point"], 33.75)
        self.assertEqual((est["low"], est["high"]), (round(45 * lo, 2), round(45 * hi, 2)))
        self.assertEqual(r["unflagged_scale"], "45/20")
        g = r["per_gate"]["opus-5-5"]
        # faulty = the 8 flagged by all four, plus 45 - 33.75 estimated among the unflagged
        self.assertEqual(g["catch_rate_pct"]["point"], round(100 * 8 / (8 + 11.25), 1))
        a, b = g["catch_rate_pct"]["range"]
        self.assertLessEqual(a, g["catch_rate_pct"]["point"])
        self.assertGreaterEqual(b, g["catch_rate_pct"]["point"])
        s = g["corrected_specificity_pct"]
        self.assertLessEqual(s["range"][0], s["point"])
        self.assertGreaterEqual(s["range"][1], s["point"])
        self.assertEqual(r["faulty_by_number_of_gates_flagging"]["4"], {"k": 8, "n": 8})
        self.assertEqual(r["faulty_by_number_of_gates_flagging"]["0"], {"k": 5, "n": 20})

    def test_voice_and_hedge_make_a_control_faulty(self):
        it0, it1 = SB[0], SB[1]
        recs = stage_records(lambda it, side: "supported")
        recs[it0["item"]]["voice"] = next(v for v in analyze.VOICES if v != it0["pipeline_claim_type"])
        recs[it1["item"]]["hedge"] = "no" if recs[it1["item"]]["hedge"] == "yes" else "yes"
        r = analyze.stages_report(STAGES, {"a": recs})["readers"]["a"]["studyb_controls"]
        self.assertEqual(r["faulty"], 2)
        self.assertEqual(r["faulty_by_part"], {"voice": 1, "hedge": 1})



class ReadingTimeRule(unittest.TestCase):
    """Addenda 4 and 5: a time over 300 s leaves the time measure on every item of readings
    A, C and D and of tab W, whatever the save date; reading B's cut is 1,200 s; reading A
    item 33 is invalid whatever its length. Mean, median and total of the kept times, and
    the count left out by reason."""

    def test_rule(self):
        recs = {33: {"seconds": 120, "saved": "2026-11-26T08:40:34"},
                34: {"seconds": 400, "saved": "2026-11-26T09:30:00"},
                35: {"seconds": 200, "saved": "2026-11-26T09:35:00"},
                29: {"seconds": 486, "saved": "2026-11-14T15:00:00"},
                7: {"seconds": 100, "saved": "2026-11-13T19:00:00"}}
        t = analyze.reading_time(recs, "refs", "author")
        self.assertEqual(t["items_timed"], 2)  # 35 and 7: 29 is over the cut although saved before 26 Nov
        self.assertEqual(t["times_left_out"], {"count": 3, "by_reason": {"invalid (addendum 4)": 1,
                                                                          "over 300 s": 2}})
        self.assertEqual((t["mean_seconds"], t["median_seconds"], t["total_seconds"]), (150, 150, 300))
        self.assertEqual(t["cut_seconds"], 300)
        # another reader's item 33 is not the invalid one
        t = analyze.reading_time(recs, "refs", "author-reread")
        self.assertEqual(t["items_timed"], 3)  # 33, 35, 7
        self.assertEqual((t["mean_seconds"], t["median_seconds"]), (140, 120))

    def test_cut_is_300_for_c_and_w(self):
        recs = {1: {"seconds": 301}, 2: {"seconds": 300}}
        for mode in ("stages", "wikidata"):
            t = analyze.reading_time(recs, mode, "author")
            self.assertEqual((t["items_timed"], t["times_left_out"]["count"]), (1, 1), mode)

    def test_recall_cut_is_1200(self):
        recs = {1: {"seconds": 700, "saved": "2026-11-26T10:00:00"},
                2: {"seconds": 1200, "saved": "2026-11-14T10:00:00"},
                3: {"seconds": 1201, "saved": "2026-11-14T10:00:00"},
                4: {"seconds": 900}}
        t = analyze.reading_time(recs, "recall", "author")
        self.assertEqual(t["items_timed"], 3)
        self.assertEqual(t["times_left_out"], {"count": 1, "by_reason": {"over 1200 s": 1}})
        self.assertEqual((t["mean_seconds"], t["median_seconds"], t["total_seconds"]), (933.3, 900, 2800))
        self.assertEqual(t["cut_seconds"], 1200)

    def test_none_left_out_still_reports_the_count(self):
        t = analyze.reading_time({1: {"seconds": 60}, 2: {"seconds": 90}}, "refs", "author")
        self.assertEqual(t["times_left_out"], {"count": 0, "by_reason": {}})
        self.assertEqual(t["median_seconds"], 75)


class AuditRulings(unittest.TestCase):
    """analyze.py audit-rulings: lists the nine rulings once all are in, applies nothing."""

    SAMPLE = json.load(open(os.path.join(ROOT, "pipeline", "review", "v3_audit_rulings_sample.json")))

    def records(self):
        out = {}
        for it in self.SAMPLE["items"]:
            if it["finding_kind"] == "quote-punctuation":
                out[it["item"]] = {"item": it["item"], "ruling": "overrule", "reason": "letter tokens match"}
            elif it["finding_kind"] == "claim-type":
                out[it["item"]] = {"item": it["item"], "ruling": "uphold", "change": "correct-claim-type",
                                   "detail": "jung-reports-parallel"}
            else:
                out[it["item"]] = {"item": it["item"], "ruling": "uphold", "change": "drop-reference"}
        return out

    def test_complete_and_listed(self):
        recs = self.records()
        self.assertEqual(analyze.audit_incomplete(self.SAMPLE, {"author": recs}), {})
        r = analyze.audit_report(self.SAMPLE, {"author": recs})
        a = r["readers"]["author"]
        self.assertEqual((a["upheld"], a["overruled"]), (5, 4))
        self.assertEqual(a["changes"], {"drop-reference": 4, "correct-claim-type": 1})
        self.assertEqual([x["item"] for x in a["rulings"]], list(range(1, 10)))
        self.assertIn("nothing", r["applied"])
        self.assertEqual(a["by_kind"]["quote-punctuation"], {"overrule": 4})

    def test_keep_without_a_reason_only_where_the_item_has_no_default(self):
        """The server saves Keep with no reason on an item whose keep_default is empty
        (items 3 and 8); the analysis accepts exactly that, and refuses it elsewhere."""
        recs = self.records()
        empty = [it["item"] for it in self.SAMPLE["items"] if not it.get("keep_default")]
        self.assertTrue(empty)
        for i in empty:
            recs[i] = {"item": i, "ruling": "overrule", "reason": ""}
        self.assertEqual(analyze.audit_incomplete(self.SAMPLE, {"author": recs}), {})
        full = next(it["item"] for it in self.SAMPLE["items"] if it.get("keep_default"))
        recs[full] = {"item": full, "ruling": "overrule", "reason": ""}
        self.assertEqual(analyze.audit_incomplete(self.SAMPLE, {"author": recs}), {"author": [full]})

    def test_refuses_until_all_nine_have_a_full_ruling(self):
        recs = self.records()
        del recs[9]
        recs[1] = {"item": 1, "ruling": "overrule", "reason": "  "}
        recs[2] = {"item": 2, "ruling": "uphold", "change": "correct-relation-or-object"}
        self.assertEqual(analyze.audit_incomplete(self.SAMPLE, {"author": recs}), {"author": [1, 2, 9]})
        with tempfile.TemporaryDirectory() as d:
            json.dump(list(recs.values()), open(os.path.join(d, "v3_audit_rulings_author.json"), "w"))
            old = analyze.REVIEW
            try:
                analyze.REVIEW = d
                import shutil
                shutil.copy(os.path.join(ROOT, "pipeline", "review", "v3_audit_rulings_sample.json"), d)
                with self.assertRaises(SystemExit) as cm:
                    analyze.main(["audit-rulings"])
                self.assertIn("not complete", str(cm.exception))
                json.dump(list(self.records().values()), open(os.path.join(d, "v3_audit_rulings_author.json"), "w"))
                buf = StringIO()
                with redirect_stdout(buf):
                    analyze.main(["audit-rulings"])
                self.assertEqual(len(json.loads(buf.getvalue())["readers"]["author"]["rulings"]), 9)
            finally:
                analyze.REVIEW = old


if __name__ == "__main__":
    unittest.main()
