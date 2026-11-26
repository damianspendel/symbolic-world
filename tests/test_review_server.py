#!/usr/bin/env python3
"""tools/review/server.py, run as the installed copy would run it.

Starts the server on a free port with a temporary data dir holding the three
committed sample files and a synthetic reading_text.json (no corpus text), and
checks the routes, the headers, that /api/state carries no text, the device
field, the answer rules of the note's part 2, and save and resume.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SERVER = os.path.join(ROOT, "tools", "review", "server.py")
REVIEW = os.path.join(ROOT, "pipeline", "review")
SAMPLES = ("v3_reference_sample.json", "v3_recall_sample.json", "v3_stages_sample.json")
MARK = "SYNTHETIC-PARAGRAPH"
QMARK = "SYNTHETIC-QUOTE"
READER = "smoke-test"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def make_data_dir(d):
    samples = {}
    for name in SAMPLES:
        shutil.copy(os.path.join(REVIEW, name), d)
        samples[name] = json.load(open(os.path.join(d, name)))
    paragraphs, claims = {}, {}
    for s in samples.values():
        for it in s["items"]:
            k = f"{it['volume']}|{int(it['paragraph'])}"
            paragraphs[k] = {"text": f"{MARK} {k}. Second sentence here.", "page": 1}
    for it in samples["v3_stages_sample.json"]["items"]:
        c = {"proposal": {"subject": "subj-p", "relation": "rel-p", "object": "obj-p"},
             "quote": f"{QMARK} {it['item']}", "source": None}
        if it.get("ab_order"):
            c["correction"] = {"subject": "subj-c", "relation": "rel-c", "object": "obj-c"}
        claims[it["id"]] = c
    with open(os.path.join(d, "reading_text.json"), "w") as f:
        json.dump({"paragraphs": paragraphs, "stage_claims": claims}, f)
    return samples


class Server:
    def __init__(self, data_dir, *extra):
        self.port = free_port()
        self.proc = subprocess.Popen([sys.executable, SERVER, "--data-dir", data_dir, "--port", str(self.port), *extra],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                return
            except OSError:
                time.sleep(0.05)
        self.stop()
        raise RuntimeError(self.proc.stderr.read().decode())

    def stop(self):
        self.proc.terminate()
        self.proc.wait(timeout=5)
        for f in (self.proc.stdout, self.proc.stderr):
            f.close()

    def req(self, path, method="GET", body=None, headers=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
                                   headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            out = (e.code, dict(e.headers), e.read())
            e.close()
            return out


class ReadingServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.samples = make_data_dir(cls.tmp)
        cls.srv = Server(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()
        shutil.rmtree(cls.tmp)

    def get_json(self, path):
        code, _, body = self.srv.req(path)
        self.assertEqual(code, 200, body)
        return json.loads(body)

    def save(self, body, headers=None):
        code, _, out = self.srv.req("/api/save", "POST", {"reader": READER, **body}, headers)
        return code, json.loads(out)

    def records(self, name):
        p = os.path.join(self.tmp, name)
        return {r["item"]: r for r in json.load(open(p))} if os.path.exists(p) else {}

    # ---- routes and headers ----

    def test_headers_on_every_response(self):
        for path, method in (("/", "GET"), (f"/api/state?reading=A&reader={READER}", "GET"),
                             (f"/api/item/A/1?reader={READER}", "GET"), ("/nothing", "GET"),
                             ("/", "HEAD"), ("/api/save", "POST")):
            code, h, _ = self.srv.req(path, method, {} if method == "POST" else None)
            self.assertEqual(h.get("Cache-Control"), "no-store", (path, method, code))
            self.assertEqual(h.get("X-Robots-Tag"), "noindex, nofollow", (path, method, code))

    def test_page_has_robots_meta(self):
        code, h, body = self.srv.req("/")
        self.assertEqual(code, 200)
        self.assertIn(b'<meta name="robots" content="noindex, nofollow">', body)
        self.assertIn(b'name="viewport"', body)
        self.assertNotIn(MARK.encode(), body)

    def test_unknown_paths_404(self):
        for path in ("/favicon.ico", "/index.html", "/server.py", "/reading_text.json", "/v3_reference_sample.json",
                     "/api/item/A/0", "/api/item/A/101", "/api/item/E/1", "/api/item/B/41", "/api/item/C/186",
                     "/api/item/D/26", "/api/item/A/1/", "/api/items", "/api/save", "/../server.py", "/%2e%2e/server.py",
                     "/api/state/", "/api"):
            code, _, _ = self.srv.req(path)
            self.assertEqual(code, 404, path)
        for method in ("HEAD", "PUT", "DELETE", "OPTIONS"):
            self.assertEqual(self.srv.req("/", method)[0], 404, method)
        self.assertEqual(self.srv.req(f"/api/state?reading=A&reader={READER}", "POST", {})[0], 404)

    def test_state_carries_no_text(self):
        for reading in "ABCD":
            code, _, body = self.srv.req(f"/api/state?reading={reading}&reader={READER}")
            self.assertEqual(code, 200)
            text = body.decode()
            for bad in (MARK, QMARK, "subj-p", "paragraph_text", "quote", "subject", "graph_claims", "group",
                        "gates_flagged", "pipeline_", "ab_order", "weight", "stratum", "studyb"):
                self.assertNotIn(bad, text, (reading, bad))
            st = json.loads(body)
            self.assertEqual(set(st["items"][0]), {"item", "saved"})
        self.assertEqual(len(self.get_json(f"/api/state?reading=A&reader={READER}")["items"]), 100)
        self.assertEqual(len(self.get_json(f"/api/state?reading=B&reader={READER}")["items"]), 40)
        self.assertEqual(len(self.get_json(f"/api/state?reading=C&reader={READER}")["items"]), 185)
        self.assertEqual(len(self.get_json(f"/api/state?reading=D&reader={READER}")["items"]), 25)

    def test_bad_reader_is_refused(self):
        for r in ("Author", "a%20b", "x-reread", "", "..%2Fx", "a" * 41):
            self.assertEqual(self.srv.req(f"/api/state?reading=A&reader={r}")[0], 400, r)
        self.assertEqual(self.save({"reader": "x-reread", "reading": "A", "item": 1, "support": "supported",
                                    "voice": "jung-asserts", "hedge": "no"})[0], 400)

    def test_item_is_one_item_and_blind(self):
        for reading, n in (("A", 3), ("C", 1), ("D", 2)):
            it = self.get_json(f"/api/item/{reading}/{n}?reader={READER}")
            self.assertIn(MARK, it["paragraph_text"])
            for k in ("pipeline_claim_type", "pipeline_confidence", "stratum", "weight", "group", "id", "batch",
                      "ab_order", "gates_flagged", "label_proposed", "label_corrected", "studyb_n", "source"):
                self.assertNotIn(k, it, (reading, k))
        stages = self.samples["v3_stages_sample.json"]["items"]
        ab = next(x for x in stages if x.get("ab_order"))
        it = self.get_json(f"/api/item/C/{ab['item']}?reader={READER}")
        self.assertEqual(it["kind"], "ab")
        self.assertEqual([c["label"] for c in it["claims"]], ["A", "B"])
        sb = next(x for x in stages if x["group"] == "studyb-control")
        it = self.get_json(f"/api/item/C/{sb['item']}?reader={READER}")
        self.assertEqual(it["kind"], "single")
        self.assertEqual(set(it), {"item", "volume", "paragraph", "page", "paragraph_text", "quote",
                                   "claims", "kind", "record"})
        rec = self.get_json(f"/api/item/B/1?reader={READER}")
        self.assertEqual(rec["kind"], "recall")
        self.assertTrue(rec["sentences"][0].startswith(MARK))

    # ---- saving ----

    def test_device_field(self):
        cases = [({"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148",
                   "Cf-Connecting-Ip": "192.0.2.1", "Cf-Ray": "abc-ZRH"}, "mobile-tunnel"),
                 ({"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_0)"}, "desktop-local"),
                 ({"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 15_0)", "Cf-Ray": "abc"}, "desktop-tunnel"),
                 ({"User-Agent": "Mozilla/5.0 (Linux; Android 15) Mobile"}, "mobile-local")]
        for n, (headers, want) in enumerate(cases, start=60):
            code, out = self.save({"reading": "A", "item": n, "support": "supported", "voice": "jung-asserts",
                                   "hedge": "no", "device": "forged"}, headers)
            self.assertEqual(code, 200, out)
            rec = self.records(f"v3_refs_{READER}.json")[n]
            self.assertEqual(rec["device"], want)
            self.assertFalse({"ip", "Cf-Connecting-Ip", "user_agent"} & set(rec))
            self.assertNotIn("192.0.2.1", json.dumps(rec))

    def test_answer_rules(self):
        base = {"reading": "A", "item": 40, "voice": "jung-reports-parallel"}
        self.assertEqual(self.save({**base, "support": "supported"})[0], 400)  # no hedge
        self.assertEqual(self.save({**base, "support": "partly", "hedge": "no"})[0], 400)  # no fault
        self.assertEqual(self.save({**base, "support": "not-supported", "fault": "other"})[0], 400)  # Other, no note
        self.assertEqual(self.save({**base, "support": "partly", "hedge": "maybe", "fault": "other", "notes": "x"})[0], 400)
        code, _ = self.save({**base, "support": "not-supported", "fault": "other", "notes": "why", "hedge": "yes"})
        self.assertEqual(code, 200)
        rec = self.records(f"v3_refs_{READER}.json")[40]
        self.assertNotIn("hedge", rec)  # not asked after Not supported
        code, _ = self.save({**base, "support": "supported", "hedge": "yes", "fault": "other"})
        self.assertEqual(code, 200)
        self.assertNotIn("fault", self.records(f"v3_refs_{READER}.json")[40])
        self.assertEqual(self.save({"reading": "A", "item": 101, "support": "supported", "voice": "jung-asserts",
                                    "hedge": "no"})[0], 400)
        self.assertEqual(self.save({"reading": "D", "item": 26, "support": "supported", "voice": "jung-asserts",
                                    "hedge": "no"})[0], 400)
        self.assertEqual(self.save({"reading": "A", "item": True, "support": "supported", "voice": "jung-asserts",
                                    "hedge": "no"})[0], 400)

    def test_time_adds_up_across_visits(self):
        base = {"reading": "A", "support": "supported", "voice": "jung-asserts", "hedge": "no"}
        self.assertEqual(self.save({**base, "item": 5, "seconds": 65})[0], 200)
        first = self.records(f"v3_refs_{READER}.json")[5]
        self.assertEqual((first["seconds"], first["seconds_first"], first["visits"]), (65, 65, 1))
        self.save({**base, "item": 5, "seconds": 4, "notes": "back again"})
        r = self.records(f"v3_refs_{READER}.json")[5]
        self.assertEqual((r["seconds"], r["seconds_first"], r["seconds_last_visit"], r["visits"]), (69, 65, 4, 2))
        self.assertEqual(r["first_saved"], first["first_saved"])
        # the browser cannot set the totals
        self.save({**base, "item": 5, "seconds": 1, "visits": 99, "seconds_first": 0})
        r = self.records(f"v3_refs_{READER}.json")[5]
        self.assertEqual((r["seconds"], r["seconds_first"], r["visits"]), (70, 65, 3))

    def test_record_saved_before_the_timing_fix_is_marked(self):
        path = os.path.join(self.tmp, f"v3_refs_{READER}.json")
        recs = json.load(open(path)) if os.path.exists(path) else []
        recs = [x for x in recs if x["item"] != 6] + [{"item": 6, "support": "supported", "voice": "jung-asserts",
                                                       "hedge": "no", "seconds": 4, "saved": "2026-11-13T18:01:00"}]
        json.dump(recs, open(path, "w"))
        self.save({"reading": "A", "item": 6, "support": "supported", "voice": "jung-asserts", "hedge": "no",
                   "seconds": 10})
        r = self.records(f"v3_refs_{READER}.json")[6]
        self.assertEqual((r["seconds"], r["seconds_first"], r["visits"], r["first_saved"]),
                         (14, None, None, "2026-11-13T18:01:00"))
        self.assertIn("timing fix", r["timing_incomplete"])
        self.save({"reading": "A", "item": 6, "support": "supported", "voice": "jung-asserts", "hedge": "no",
                   "seconds": 3})
        r = self.records(f"v3_refs_{READER}.json")[6]
        self.assertEqual((r["seconds"], r["visits"]), (17, None))
        self.assertIn("timing_incomplete", r)

    def test_save_and_resume(self):
        code, out = self.save({"reading": "A", "item": 1, "support": "partly", "voice": "jung-asserts",
                               "hedge": "yes", "fault": "neighbouring-node", "notes": "first", "seconds": 30,
                               "subject": "forged", "pipeline_claim_type": "forged"})
        self.assertEqual(code, 200, out)
        st = self.get_json(f"/api/state?reading=A&reader={READER}")
        self.assertTrue(next(x for x in st["items"] if x["item"] == 1)["saved"])
        it = self.get_json(f"/api/item/A/1?reader={READER}")
        self.assertEqual(it["record"]["fault"], "neighbouring-node")
        self.assertEqual(set(it["record"]), {"support", "voice", "hedge", "fault", "notes", "seconds", "saved"})
        # change the answer: one record per item, the new one
        self.save({"reading": "A", "item": 1, "support": "supported", "voice": "jung-reports-parallel",
                   "hedge": "no", "notes": "changed"})
        recs = json.load(open(os.path.join(self.tmp, f"v3_refs_{READER}.json")))
        ones = [r for r in recs if r["item"] == 1]
        self.assertEqual(len(ones), 1)
        r = ones[0]
        self.assertEqual((r["support"], r["voice"], r["hedge"], r["notes"]), ("supported", "jung-reports-parallel",
                                                                              "no", "changed"))
        self.assertNotIn("fault", r)
        sample = next(x for x in self.samples["v3_reference_sample.json"]["items"] if x["item"] == 1)
        self.assertEqual(r["subject"], sample["subject"])  # ids from the sample, never from the browser
        self.assertNotIn("pipeline_claim_type", r)
        self.assertEqual(r["annotator"], READER)
        self.assertNotIn(MARK, json.dumps(recs))
        # a fresh server on the same data dir resumes from the file
        other = Server(self.tmp)
        try:
            code, _, body = other.req(f"/api/item/A/1?reader={READER}")
            self.assertEqual(json.loads(body)["record"]["notes"], "changed")
        finally:
            other.stop()

    def test_reading_c_records(self):
        stages = self.samples["v3_stages_sample.json"]["items"]
        ab = next(x for x in stages if x.get("ab_order"))
        code, out = self.save({"reading": "C", "item": ab["item"], "support_A": "supported", "support_B": "partly",
                               "voice": "jung-asserts", "prefer": "A", "hedge": "yes", "fault": "other"})
        self.assertEqual(code, 200, out)
        rec = self.records(f"v3_stages_{READER}.json")[ab["item"]]
        self.assertEqual(rec["ab_order"], ab["ab_order"])
        self.assertFalse({"hedge", "fault"} & set(rec))  # questions 3 and 4 do not apply to A/B items
        it = self.get_json(f"/api/item/C/{ab['item']}?reader={READER}")
        self.assertNotIn("ab_order", it["record"])
        sb = next(x for x in stages if x["group"] == "studyb-control")
        code, out = self.save({"reading": "C", "item": sb["item"], "support": "partly", "voice": "jung-asserts",
                               "hedge": "no", "fault": "subject-widened"})
        self.assertEqual(code, 200, out)
        rec = self.records(f"v3_stages_{READER}.json")[sb["item"]]
        self.assertEqual(rec["id"], sb["id"])
        self.assertFalse({"gates_flagged", "group", "studyb_stratum"} & set(rec))
        self.assertNotIn(QMARK, json.dumps(rec))

    def test_reading_d_writes_the_reread_file(self):
        code, out = self.save({"reading": "D", "item": 5, "support": "supported", "voice": "jung-asserts",
                               "hedge": "no"})
        self.assertEqual(code, 200, out)
        rec = self.records(f"v3_refs_{READER}-reread.json")[5]
        self.assertEqual((rec["annotator"], rec["scope_first"]), (f"{READER}-reread", 25))
        self.assertIsNone(self.get_json(f"/api/item/A/5?reader={READER}")["record"])  # D never shows A's answers
        self.assertIsNone(self.get_json(f"/api/item/D/6?reader={READER}")["record"])

    def test_recall_save(self):
        it = next(x for x in self.samples["v3_recall_sample.json"]["items"] if x["item"] == 2)
        rows = [{"subject": "a", "relation": "b", "object": "c", "voice": "jung-asserts", "sentence": "1",
                 "match": "missing"}]
        code, out = self.save({"reading": "B", "item": 2, "no_relation": False, "blind_list": rows, "listed": rows,
                               "graph_judgements": {f"G{i + 1}": "supported" for i in range(len(it["graph_claims"]))},
                               "graph_claim_ids": [], "revealed_at_seconds": 3, "notes": ""})
        self.assertEqual(code, 200, out)
        self.assertEqual(self.records(f"v3_recall_{READER}.json")[2]["sentence_splitter"], "v1")


class FirstN(unittest.TestCase):
    def test_first_50(self):
        tmp = tempfile.mkdtemp()
        try:
            make_data_dir(tmp)
            srv = Server(tmp, "--first", "50")
            try:
                code, _, body = srv.req(f"/api/state?reading=A&reader={READER}")
                st = json.loads(body)
                self.assertEqual([x["item"] for x in st["items"]], list(range(1, 51)))
                self.assertEqual(st["readings"]["A"]["n"], 50)
                self.assertEqual(st["readings"]["C"]["n"], 185)
                self.assertEqual(srv.req(f"/api/item/A/51?reader={READER}")[0], 404)
                self.assertEqual(srv.req(f"/api/item/A/50?reader={READER}")[0], 200)
                code, _, out = srv.req("/api/save", "POST", {"reader": READER, "reading": "A", "item": 50,
                                                             "support": "supported", "voice": "jung-asserts",
                                                             "hedge": "no"})
                self.assertEqual(code, 200, out)
                rec = json.load(open(os.path.join(tmp, f"v3_refs_{READER}.json")))[0]
                self.assertEqual(rec["scope_first"], 50)
            finally:
                srv.stop()
        finally:
            shutil.rmtree(tmp)


# ---- tab W: the Wikidata spot check, a separate check outside the registered readings ----

WIKIDATA = "v3_wikidata_check_sample.json"


class WikidataCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        make_data_dir(cls.tmp)
        shutil.copy(os.path.join(REVIEW, WIKIDATA), cls.tmp)
        cls.sample = json.load(open(os.path.join(cls.tmp, WIKIDATA)))
        cls.srv = Server(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()
        shutil.rmtree(cls.tmp)

    def get_json(self, path):
        code, _, body = self.srv.req(path)
        self.assertEqual(code, 200, body)
        return json.loads(body)

    def save(self, body, headers=None, srv=None):
        code, _, out = (srv or self.srv).req("/api/save", "POST", {"reader": READER, "reading": "W", **body},
                                             headers)
        return code, json.loads(out)

    def records(self):
        p = os.path.join(self.tmp, f"v3_wikidata_{READER}.json")
        return {r["item"]: r for r in json.load(open(p))} if os.path.exists(p) else {}

    def test_serves_38_items_one_at_a_time(self):
        code, h, body = self.srv.req(f"/api/state?reading=W&reader={READER}")
        self.assertEqual(code, 200)
        self.assertEqual((h["Cache-Control"], h["X-Robots-Tag"]), ("no-store", "noindex, nofollow"))
        st = json.loads(body)
        self.assertEqual([x["item"] for x in st["items"]], list(range(1, 39)))
        self.assertEqual(set(st["items"][0]), {"item", "saved"})
        self.assertTrue(st["readings"]["W"]["check"])
        self.assertIn("not a registered reading", st["readings"]["W"]["title"])
        self.assertEqual(st["readings"]["W"]["records"], f"v3_wikidata_{READER}.json")
        for bad in ("Q302", "qid", "wikidata_label", "christ", "part", "concept"):
            self.assertNotIn(bad, body.decode(), bad)  # the list is ids and progress only
        by_n = {it["item"]: it for it in self.sample["items"]}
        for n in range(1, 39):
            it = self.get_json(f"/api/item/W/{n}?reader={READER}")
            src = by_n[n]
            want = {"item", "key", "label", "qid", "wikidata_label", "wikidata_description", "wikidata_url",
                    "node_kind", "kind", "record"} | ({"concept_url"} if src["kind"] == "figure" else set())
            self.assertEqual(set(it), want, n)
            self.assertEqual((it["key"], it["qid"], it["node_kind"], it["kind"]),
                             (src["key"], src["qid"], src["kind"], "wikidata"))
            self.assertEqual(it["wikidata_url"], f"https://www.wikidata.org/wiki/{src['qid']}")
            self.assertNotIn("part", it)
        for path in ("/api/item/W/0", "/api/item/W/39", "/api/item/W/1/", "/api/item/X/1", "/" + WIKIDATA,
                     "/api/item/w/1"):
            code, h, _ = self.srv.req(f"{path}?reader={READER}")
            self.assertEqual(code, 404, path)
            self.assertEqual((h["Cache-Control"], h["X-Robots-Tag"]), ("no-store", "noindex, nofollow"))

    def test_page_has_tab_w_controls(self):
        _, _, body = self.srv.req("/")
        for want in (b'target="_blank" rel="noopener"', b"Right", b"Wrong", b"Wrong needs a note",
                     b"not part of the registered readings"):
            self.assertIn(want, body)

    def test_wrong_needs_a_note(self):
        self.assertEqual(self.save({"item": 3, "verdict": "wrong"})[0], 400)
        self.assertEqual(self.save({"item": 3, "verdict": "wrong", "notes": "   "})[0], 400)
        self.assertEqual(self.save({"item": 3, "verdict": "maybe", "notes": "x"})[0], 400)
        self.assertEqual(self.save({"item": 3})[0], 400)
        self.assertEqual(self.save({"item": 39, "verdict": "right"})[0], 400)
        self.assertNotIn(3, self.records())
        code, out = self.save({"item": 3, "verdict": "wrong", "notes": " the god, not the time-deity "})
        self.assertEqual(code, 200, out)
        self.assertEqual(self.records()[3]["notes"], "the god, not the time-deity")

    def test_save_and_resume(self):
        code, out = self.save({"item": 1, "verdict": "right", "seconds": 20, "key": "forged", "qid": "Q1",
                               "part": "z", "visits": 9},
                              {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148",
                               "Cf-Ray": "abc"})
        self.assertEqual(code, 200, out)
        r = self.records()[1]
        src = self.sample["items"][0]
        self.assertEqual((r["key"], r["qid"], r["part"], r["kind"]), (src["key"], src["qid"], src["part"], src["kind"]))
        self.assertEqual((r["device"], r["annotator"], r["check"]), ("mobile-tunnel", READER, "wikidata"))
        self.assertEqual((r["seconds"], r["seconds_first"], r["visits"]), (20, 20, 1))
        self.assertEqual((r["source_sha256"], r["seed"]), (self.sample["source_sha256"], self.sample["seed"]))
        self.assertNotIn("reading", r)
        # a second visit adds its time, as in readings A to D
        self.save({"item": 1, "verdict": "wrong", "notes": "changed my mind", "seconds": 5})
        r = self.records()[1]
        self.assertEqual((r["verdict"], r["seconds"], r["seconds_last_visit"], r["visits"]), ("wrong", 25, 5, 2))
        st = self.get_json(f"/api/state?reading=W&reader={READER}")
        self.assertTrue(st["items"][0]["saved"])
        other = Server(self.tmp)
        try:
            code, _, body = other.req(f"/api/item/W/1?reader={READER}")
            rec = json.loads(body)["record"]
            self.assertEqual(set(rec), {"verdict", "notes", "seconds", "saved"})
            self.assertEqual((rec["verdict"], rec["notes"]), ("wrong", "changed my mind"))
        finally:
            other.stop()

    def test_readings_a_to_d_untouched(self):
        self.save({"item": 2, "verdict": "right"})
        for reading, n in (("A", 100), ("B", 40), ("C", 185), ("D", 25)):
            st = self.get_json(f"/api/state?reading={reading}&reader={READER}")
            self.assertEqual(len(st["items"]), n)
            self.assertFalse(any(x["saved"] for x in st["items"]))
            self.assertEqual(st["readings"][reading]["n"], n)
            self.assertNotIn("check", st["readings"][reading])
        self.assertEqual(list(st["readings"]), ["A", "B", "C", "D", "W"])
        # a W answer is no answer for A, and an A answer is no answer for W
        self.assertEqual(self.save({"item": 2, "reading": "A", "verdict": "right"})[0], 400)
        self.assertEqual(self.save({"item": 2, "support": "supported", "voice": "jung-asserts", "hedge": "no"})[0],
                         400)
        made = sorted(f for f in os.listdir(self.tmp) if f.startswith("v3_") and not f.endswith("_sample.json"))
        self.assertEqual(made, [f"v3_wikidata_{READER}.json"])

    def test_no_tab_w_without_its_sample(self):
        tmp = tempfile.mkdtemp()
        try:
            make_data_dir(tmp)
            srv = Server(tmp)
            try:
                code, _, body = srv.req(f"/api/state?reading=A&reader={READER}")
                self.assertEqual(list(json.loads(body)["readings"]), ["A", "B", "C", "D"])
                self.assertEqual(srv.req(f"/api/state?reading=W&reader={READER}")[0], 400)
                self.assertEqual(srv.req(f"/api/item/W/1?reader={READER}")[0], 404)
                self.assertEqual(self.save({"item": 1, "verdict": "right"}, srv=srv)[0], 400)
            finally:
                srv.stop()
        finally:
            shutil.rmtree(tmp)



# ---- tab R: the rulings on the nine audit findings, outside the registered readings ----

AUDIT = "v3_audit_rulings_sample.json"
SEED = os.path.join(ROOT, "seed.json")
CORPUS = os.path.join(ROOT, "data", "paragraphs.jsonl")
AUDIT_RAW = os.path.join(ROOT, "pipeline", "work", "xv-unstamped-103", "xv-unstamped-103_crossvendor.json")


def add_audit(d):
    """Copy tab R's sample in and give the synthetic bundle its paragraphs and quotes."""
    shutil.copy(os.path.join(REVIEW, AUDIT), d)
    sample = json.load(open(os.path.join(d, AUDIT)))
    path = os.path.join(d, "reading_text.json")
    bundle = json.load(open(path))
    for it in sample["items"]:
        k = f"{it['volume']}|{int(it['paragraph'])}"
        bundle["paragraphs"].setdefault(k, {"text": f"{MARK} {k}. Second sentence here.", "page": 1})
    bundle["audit_quotes"] = {str(it["item"]): {"quote": f"{QMARK} {it['item']}"} for it in sample["items"]}
    json.dump(bundle, open(path, "w"))
    return sample


class AuditRulings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        make_data_dir(cls.tmp)
        cls.sample = add_audit(cls.tmp)
        cls.srv = Server(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        cls.srv.stop()
        shutil.rmtree(cls.tmp)

    def get_json(self, path):
        code, _, body = self.srv.req(path)
        self.assertEqual(code, 200, body)
        return json.loads(body)

    def save(self, body, headers=None, srv=None):
        code, _, out = (srv or self.srv).req("/api/save", "POST", {"reader": READER, "reading": "R", **body},
                                             headers)
        return code, json.loads(out)

    def records(self):
        p = os.path.join(self.tmp, f"v3_audit_rulings_{READER}.json")
        return {r["item"]: r for r in json.load(open(p))} if os.path.exists(p) else {}

    def test_sample_holds_nine_findings(self):
        s = self.sample
        self.assertEqual((s["n"], len(s["items"]), s["audit"], s["audit_commit"]), (9, 9, "xv-unstamped-103",
                                                                                    "51563a46"))
        self.assertFalse(s["registered"])
        kinds = [it["finding_kind"] for it in s["items"]]
        self.assertEqual((kinds.count("quote-punctuation"), kinds.count("relation-or-referent"),
                          kinds.count("claim-type")), (4, 4, 1))
        for it in s["items"]:
            self.assertEqual(it["quote_test"], "pass", it["item"])
            self.assertEqual("precedent" in it, it["finding_kind"] == "quote-punctuation", it["item"])
            self.assertTrue(it["claim_id"].endswith(f"-{it['volume']}-{it['paragraph']}"))

    def seed(self):
        """The graph the sample was drawn from: the rulings, applied on 2026-11-26,
        changed or dropped five of the nine references in the working seed."""
        sys.path.insert(0, os.path.join(ROOT, "tools", "review"))
        import server
        return server.audit_seed(ROOT)

    def test_sample_matches_seed(self):
        sys.path.insert(0, os.path.join(ROOT, "tools", "query"))
        from export_rdf import claim_ids
        seed = self.seed()
        for it in self.sample["items"]:
            e = seed["edges"][it["edge_index"]]
            ref, cid = claim_ids(e)[it["ref_index"]]
            self.assertEqual((e["subject"], e["relation"], e["object"], str(ref["volume"]), int(ref["paragraph"])),
                             (it["subject"], it["relation"], it["object"], it["volume"], it["paragraph"]))
            self.assertEqual((cid, ref["claim_type"], ref["confidence"]),
                             (it["claim_id"], it["claim_type"], it["confidence"]))

    def test_no_corpus_text_in_the_sample_file(self):
        raw = open(os.path.join(REVIEW, AUDIT), encoding="utf-8").read()
        for bad in ('"quote"', '"text"', '"paragraph_text"', '"reason"'):
            self.assertNotIn(bad, raw)
        seed = self.seed()
        tok = lambda x: re.findall(r"[a-z]+", x.lower())  # noqa: E731
        grams = lambda t: {tuple(t[i:i + 5]) for i in range(len(t) - 4)}  # noqa: E731
        def strings(x):  # every string the sample holds for an item, the suggested fixes included
            if isinstance(x, str):
                yield x
            elif isinstance(x, dict):
                for v in x.values():
                    yield from strings(v)
            elif isinstance(x, list):
                for v in x:
                    yield from strings(v)
        texts = [t for it in self.sample["items"] for k in ("objection", "precedent", "objection_line",
                                                             "keep_default", "fix") for t in strings(it.get(k))]
        texts += [t for k in ("choices", "no_fix", "question") for t in strings(self.sample[k])]
        self.assertGreater(len(texts), 40)
        mine = set().union(*(grams(tok(t)) for t in texts))
        sources = [seed["edges"][it["edge_index"]]["references"][it["ref_index"]]["quote"]
                   for it in self.sample["items"]]
        if os.path.exists(CORPUS):
            need = {(it["volume"], it["paragraph"]) for it in self.sample["items"]}
            for line in open(CORPUS, encoding="utf-8"):
                p = json.loads(line)
                if (str(p["volume"]), int(p["paragraph"])) in need:
                    sources.append(p["text"])
            self.assertGreaterEqual(len(sources), 9 + 8)  # eight paragraphs: two references share CW 16 §451
        if os.path.exists(AUDIT_RAW):
            sources += [v["reason"] for v in json.load(open(AUDIT_RAW))["results"] if v.get("reason")]
        for src in sources:
            self.assertFalse(mine & grams(tok(src)), mine & grams(tok(src)))

    @unittest.skipUnless(os.path.exists(CORPUS), "the corpus is local only")
    def test_punctuation_quotes_pass_the_graph_quote_test(self):
        sys.path.insert(0, os.path.join(ROOT, "tests"))
        from test_graph import quote_matches, words
        seed = self.seed()
        need = {(it["volume"], it["paragraph"]) for it in self.sample["items"]}
        corpus = {}
        for line in open(CORPUS, encoding="utf-8"):
            p = json.loads(line)
            if (str(p["volume"]), int(p["paragraph"])) in need:
                corpus[str(p["volume"]), int(p["paragraph"])] = words(p["text"])
        for it in self.sample["items"]:
            q = seed["edges"][it["edge_index"]]["references"][it["ref_index"]]["quote"]
            frags = [words(f) for f in re.split(r"\.\.\.|…", q) if words(f)]
            self.assertIsNone(quote_matches(frags, corpus[it["volume"], it["paragraph"]]), it["item"])

    def test_bundle_quotes_come_from_seed(self):
        sys.path.insert(0, os.path.join(ROOT, "tools", "review"))
        import server
        out = server.resolve_audit_quotes(self.sample["items"])
        self.assertEqual(sorted(out, key=int), [str(i) for i in range(1, 10)])
        moved = [{**it, "edge_index": it["edge_index"] + 1} for it in self.sample["items"]]
        self.assertEqual(server.resolve_audit_quotes(moved), out)  # found by claim id when the index moves
        with self.assertRaises(SystemExit):
            server.resolve_audit_quotes([{**self.sample["items"][0], "claim_id": "0000-9i-278"}])

    def test_serves_nine_items_one_at_a_time(self):
        code, h, body = self.srv.req(f"/api/state?reading=R&reader={READER}")
        self.assertEqual(code, 200)
        self.assertEqual((h["Cache-Control"], h["X-Robots-Tag"]), ("no-store", "noindex, nofollow"))
        st = json.loads(body)
        self.assertEqual([x["item"] for x in st["items"]], list(range(1, 10)))
        self.assertEqual(set(st["items"][0]), {"item", "saved"})
        self.assertTrue(st["readings"]["R"]["check"])
        self.assertIn("not a registered reading", st["readings"]["R"]["title"])
        self.assertEqual(st["readings"]["R"]["records"], f"v3_audit_rulings_{READER}.json")
        for bad in (MARK, QMARK, "objection", "claim_type", "the-self", "coniunctio"):
            self.assertNotIn(bad, body.decode(), bad)
        for it in self.sample["items"]:
            got = self.get_json(f"/api/item/R/{it['item']}?reader={READER}")
            self.assertEqual(got["kind"], "audit")
            self.assertEqual(got["quote"], f"{QMARK} {it['item']}")
            self.assertIn(MARK, got["paragraph_text"])
            self.assertEqual((got["claim_type"], got["confidence"], got["objection"], got["finding_kind"]),
                             (it["claim_type"], it["confidence"], it["objection"], it["finding_kind"]))
            self.assertEqual(got["claims"], [{"label": None, "subject": it["subject"], "relation": it["relation"],
                                              "object": it["object"]}])
            self.assertEqual("precedent" in got, it["finding_kind"] == "quote-punctuation")
            for k in ("audit_n", "edge_index", "ref_index"):
                self.assertNotIn(k, got)
        for path in ("/api/item/R/0", "/api/item/R/10", "/api/item/r/1", "/" + AUDIT):
            self.assertEqual(self.srv.req(f"{path}?reader={READER}")[0], 404, path)

    def test_page_has_tab_r_controls(self):
        _, _, body = self.srv.req("/")
        for want in (b"Is the claim right as it stands?", b"Keep the claim", b"Drop the claim", b"Fix the claim",
                     b"Nothing changes in the graph; the reference gets the audit note.",
                     b"The reference is removed from the claim.", b"The ${f.field} changes from ${f.from} to ${o.to}.",
                     b"Nothing is applied until you give the go.", b"The auditor suggests no specific fix.",
                     b"Keep needs a reason for the audit note", b"not part of the registered readings A to D"):
            self.assertIn(want, body)
        # the auditor's point of view stays off the screen: no Uphold or Overrule button or heading
        for gone in (b"Uphold", b"Overrule", b"Your ruling", b"The auditor's objection"):
            self.assertNotIn(gone, body)

    def test_three_buttons_map_to_the_record_values(self):
        _, _, body = self.srv.req("/")
        page = body.decode()
        # what each button posts: Keep = overrule with a reason, Drop = uphold + drop-reference,
        # Fix = uphold + the correction and its detail
        self.assertIn("['keep','Keep the claim','k'],['drop','Drop the claim','d'],['fix','Fix the claim','f']", page)
        self.assertIn("if(au.choice==='keep'){", page)
        self.assertIn("post({ruling:'overrule',reason:r});", page)
        self.assertIn("post({ruling:'uphold',change:'drop-reference',detail:au.note.trim()});", page)
        self.assertIn("post({ruling:'uphold',change:au.change,detail:au.detail.trim()});", page)
        # and a saved record opens on the button it came from
        self.assertIn("p.ruling==='overrule'?'keep':p.ruling==='uphold'?(p.change==='drop-reference'?'drop':'fix')",
                      page)
        items = {it["item"]: it for it in self.sample["items"]}
        # Keep on item 6 with its default reason
        code, out = self.save({"item": 6, "ruling": "overrule", "reason": items[6]["keep_default"]})
        self.assertEqual(code, 200, out)
        # Drop on item 8
        code, out = self.save({"item": 8, "ruling": "uphold", "change": "drop-reference", "detail": ""})
        self.assertEqual(code, 200, out)
        # Fix on item 9, the suggestion accepted as it stands
        fix = items[9]["fix"]
        code, out = self.save({"item": 9, "ruling": "uphold", "change": fix["change"],
                               "detail": fix["options"][0]["detail"]})
        self.assertEqual(code, 200, out)
        recs = self.records()
        self.assertEqual((recs[6]["ruling"], recs[6]["reason"]), ("overrule", items[6]["keep_default"]))
        self.assertFalse({"change", "detail"} & set(recs[6]))
        self.assertEqual((recs[8]["ruling"], recs[8]["change"], recs[8]["detail"]), ("uphold", "drop-reference", ""))
        self.assertNotIn("reason", recs[8])
        self.assertEqual((recs[9]["ruling"], recs[9]["change"], recs[9]["detail"]),
                         ("uphold", "correct-claim-type", "claim type: jung-quotes-source → jung-asserts"))
        for n in (6, 8, 9):
            got = self.get_json(f"/api/item/R/{n}?reader={READER}")["record"]
            self.assertEqual({k: v for k, v in got.items() if k not in ("seconds", "saved")},
                             {k: recs[n][k] for k in ("ruling", "change", "detail", "reason") if k in recs[n]})

    def test_defaults_and_suggested_fixes(self):
        s = self.sample
        self.assertEqual(s["question"], "Is the claim right as it stands?")
        self.assertEqual(s["no_fix"], "The auditor suggests no specific fix.")
        self.assertEqual({k: v["record"]["ruling"] for k, v in s["choices"].items()},
                         {"keep": "overrule", "drop": "uphold", "fix": "uphold"})
        self.assertEqual(s["choices"]["drop"]["record"]["change"], "drop-reference")
        punct = ("Punctuation only: the quote passes the graph's letter-token test, as ruled in the "
                 "xv-trilogy-july audit.")
        items = {it["item"]: it for it in s["items"]}
        for n, it in items.items():
            self.assertTrue(it["objection_line"].startswith("The auditor says "), n)
            self.assertIsInstance(it["keep_default"], str)
            self.assertGreaterEqual(it["edge_references"], 1)
            if it["finding_kind"] == "quote-punctuation":
                self.assertEqual(it["keep_default"], punct, n)
                self.assertEqual(it["fix"]["change"], "correct-quote", n)
            f = it["fix"]
            if f is not None:
                self.assertIn(f["change"], ("correct-claim-type", "correct-relation-or-object", "correct-quote"))
                self.assertTrue(f["options"])
                for o in f["options"]:
                    self.assertEqual(o["detail"], f"{f['field']}: {f['from']} → {o['to']}")
        self.assertEqual([n for n, it in items.items() if not it["keep_default"]], [3, 8])
        self.assertEqual([n for n, it in items.items() if it["fix"] is None], [8])
        self.assertEqual((items[9]["fix"]["field"], items[9]["fix"]["from"],
                          [o["to"] for o in items[9]["fix"]["options"]]),
                         ("claim type", "jung-quotes-source", ["jung-asserts", "jung-reports-parallel"]))
        self.assertEqual((items[2]["fix"]["field"], items[2]["fix"]["from"]), ("relation", "presides-over"))
        self.assertEqual((items[3]["fix"]["field"], items[3]["fix"]["from"]), ("object", "christ"))
        self.assertEqual((items[7]["fix"]["field"], items[7]["fix"]["from"]), ("relation", "delivered-from"))
        seed = json.load(open(SEED, encoding="utf-8"))
        nodes = {nd["id"] for nd in seed["nodes"]}
        self.assertTrue({o["to"] for o in items[3]["fix"]["options"]} <= nodes)
        # the server hands the defaults and the fix to the page
        for n, it in items.items():
            got = self.get_json(f"/api/item/R/{n}?reader={READER}")
            for k in ("objection_line", "keep_default", "fix", "edge_references"):
                self.assertEqual(got[k], it[k], (n, k))

    def test_keep_reason_optional_only_without_a_default(self):
        # item 8 holds no default reason: Keep may go without one; item 2 holds one: Keep needs a reason
        code, out = self.save({"item": 8, "ruling": "overrule", "reason": "  "})
        self.assertEqual(code, 200, out)
        self.assertEqual(self.records()[8]["reason"], "")
        code, out = self.save({"item": 2, "ruling": "overrule", "reason": ""})
        self.assertEqual((code, out["error"]), (400, "Keep needs a reason for the audit note"))
        code, out = self.save({"item": 2, "ruling": "overrule"})
        self.assertEqual(code, 400, out)

    def test_records_saved_before_the_redesign_still_parse(self):
        tmp = tempfile.mkdtemp()
        try:
            make_data_dir(tmp)
            sample = add_audit(tmp)
            src = {it["item"]: it for it in sample["items"]}
            old = []
            for n, answers in ((1, {"ruling": "overrule", "reason": "the letter tokens match"}),
                               (2, {"ruling": "uphold", "change": "correct-relation-or-object",
                                    "detail": "relation: relates-to"}),
                               (4, {"ruling": "uphold", "change": "drop-reference", "detail": ""})):
                rec = {**answers, "seconds": 12, **{k: src[n][k] for k in ("item", "audit_n", "edge_index",
                                                                         "ref_index", "claim_id", "subject",
                                                                         "relation", "object", "volume",
                                                                         "paragraph", "finding_kind")},
                       "annotator": READER, "check": "audit-rulings", "device": "mobile-tunnel",
                       "saved": "2026-11-26T16:20:00", "audit": "xv-unstamped-103", "audit_commit": "51563a46",
                       "audit_sha256": sample["audit_sha256"], "seconds_last_visit": 12, "seconds_first": 12,
                       "visits": 1, "first_saved": "2026-11-26T16:20:00"}
                old.append(rec)
            path = os.path.join(tmp, f"v3_audit_rulings_{READER}.json")
            json.dump(old, open(path, "w"), indent=1)
            srv = Server(tmp)
            try:
                code, _, body = srv.req(f"/api/state?reading=R&reader={READER}")
                st = json.loads(body)
                self.assertEqual([x["item"] for x in st["items"] if x["saved"]], [1, 2, 4])
                for rec in old:
                    _, _, body = srv.req(f"/api/item/R/{rec['item']}?reader={READER}")
                    got = json.loads(body)["record"]
                    self.assertEqual({k: v for k, v in got.items() if k != "saved"},
                                     {k: rec[k] for k in ("ruling", "change", "detail", "reason", "seconds")
                                      if k in rec})
                # a second visit in the new page adds to the old record
                code, out = self.save({"item": 1, "ruling": "overrule", "reason": "the letter tokens match",
                                       "seconds": 3}, srv=srv)
                self.assertEqual(code, 200, out)
                r = {x["item"]: x for x in json.load(open(path))}[1]
                self.assertEqual((r["seconds"], r["visits"], r["first_saved"]), (15, 2, "2026-11-26T16:20:00"))
                self.assertEqual(r["audit_commit"], "51563a46")
            finally:
                srv.stop()
        finally:
            shutil.rmtree(tmp)

    def test_required_fields(self):
        for body in ({"item": 3}, {"item": 3, "ruling": "maybe"}, {"item": 3, "ruling": "uphold"},
                     {"item": 3, "ruling": "uphold", "change": "rewrite"},
                     {"item": 3, "ruling": "uphold", "change": "correct-relation-or-object"},
                     {"item": 3, "ruling": "uphold", "change": "correct-quote", "detail": "   "},
                     {"item": 7, "ruling": "overrule"}, {"item": 7, "ruling": "overrule", "reason": " "},
                     {"item": 7, "ruling": "overrule", "change": "drop-reference", "detail": "x"},
                     {"item": 10, "ruling": "overrule", "reason": "x"}):
            self.assertEqual(self.save(body)[0], 400, body)
        self.assertFalse({3, 7} & set(self.records()))
        code, out = self.save({"item": 3, "ruling": "uphold", "change": "drop-reference"})
        self.assertEqual(code, 200, out)  # a dropped reference needs no detail
        code, out = self.save({"item": 4, "ruling": "uphold", "change": "correct-claim-type",
                               "detail": " jung-reports-parallel ", "reason": "stray"})
        self.assertEqual(code, 200, out)
        r = self.records()[4]
        self.assertEqual((r["change"], r["detail"]), ("correct-claim-type", "jung-reports-parallel"))
        self.assertNotIn("reason", r)
        code, out = self.save({"item": 5, "ruling": "overrule", "reason": " letter tokens match ",
                               "change": "drop-reference", "detail": "stray"})
        self.assertEqual(code, 200, out)
        r = self.records()[5]
        self.assertEqual(r["reason"], "letter tokens match")
        self.assertFalse({"change", "detail"} & set(r))

    def test_save_and_resume(self):
        src = self.sample["items"][0]
        code, out = self.save({"item": 1, "ruling": "uphold", "change": "correct-quote", "detail": "drop the ellipsis",
                               "seconds": 40, "subject": "forged", "claim_id": "forged", "visits": 9},
                              {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148",
                               "Cf-Ray": "abc"})
        self.assertEqual(code, 200, out)
        r = self.records()[1]
        for k in ("audit_n", "edge_index", "ref_index", "claim_id", "subject", "relation", "object", "volume",
                  "paragraph", "finding_kind"):
            self.assertEqual(r[k], src[k], k)  # ids from the sample, never from the browser
        self.assertEqual((r["device"], r["annotator"], r["check"], r["audit"], r["audit_commit"]),
                         ("mobile-tunnel", READER, "audit-rulings", "xv-unstamped-103", "51563a46"))
        self.assertEqual((r["seconds"], r["seconds_first"], r["visits"]), (40, 40, 1))
        self.assertIn("saved", r)
        self.assertNotIn("reading", r)
        self.assertNotIn(QMARK, json.dumps(r))
        self.assertNotIn(MARK, json.dumps(r))
        # a second visit changes the ruling and adds its time
        self.save({"item": 1, "ruling": "overrule", "reason": "the letter tokens match", "seconds": 5})
        r = self.records()[1]
        self.assertEqual((r["ruling"], r["reason"], r["seconds"], r["visits"]), ("overrule",
                                                                                  "the letter tokens match", 45, 2))
        self.assertFalse({"change", "detail"} & set(r))
        self.assertTrue(self.get_json(f"/api/state?reading=R&reader={READER}")["items"][0]["saved"])
        other = Server(self.tmp)
        try:
            code, _, body = other.req(f"/api/item/R/1?reader={READER}")
            rec = json.loads(body)["record"]
            self.assertEqual(set(rec), {"ruling", "reason", "seconds", "saved"})
            self.assertEqual(rec["reason"], "the letter tokens match")
        finally:
            other.stop()

    def test_readings_a_to_d_untouched(self):
        self.save({"item": 2, "ruling": "overrule", "reason": "x"})
        for reading, n in (("A", 100), ("B", 40), ("C", 185), ("D", 25)):
            st = self.get_json(f"/api/state?reading={reading}&reader={READER}")
            self.assertEqual(len(st["items"]), n)
            self.assertFalse(any(x["saved"] for x in st["items"]))
            self.assertEqual(st["readings"][reading]["n"], n)
            self.assertNotIn("check", st["readings"][reading])
        self.assertEqual(list(st["readings"]), ["A", "B", "C", "D", "R"])
        # an R answer is no answer for A, and an A answer is no answer for R
        self.assertEqual(self.save({"item": 2, "reading": "A", "ruling": "overrule", "reason": "x"})[0], 400)
        self.assertEqual(self.save({"item": 2, "support": "supported", "voice": "jung-asserts", "hedge": "no"})[0],
                         400)
        made = sorted(f for f in os.listdir(self.tmp) if f.startswith("v3_") and not f.endswith("_sample.json"))
        self.assertEqual(made, [f"v3_audit_rulings_{READER}.json"])
        # the item of reading A shows what it showed before tab R existed
        it = self.get_json(f"/api/item/A/3?reader={READER}")
        self.assertFalse({"objection", "claim_type", "confidence", "finding_kind"} & set(it))

    def test_no_tab_r_without_its_sample(self):
        tmp = tempfile.mkdtemp()
        try:
            make_data_dir(tmp)
            srv = Server(tmp)
            try:
                self.assertEqual(srv.req(f"/api/state?reading=R&reader={READER}")[0], 400)
                self.assertEqual(srv.req(f"/api/item/R/1?reader={READER}")[0], 404)
                self.assertEqual(self.save({"item": 1, "ruling": "overrule", "reason": "x"}, srv=srv)[0], 400)
            finally:
                srv.stop()
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
