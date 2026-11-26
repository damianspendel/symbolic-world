#!/usr/bin/env python3
"""The reading app for the v3.0.0 readings: one server, one port, four readings.

  python3 tools/review/server.py                      # from the repo checkout
  python3 tools/review/server.py --first 50           # a second reader: the first 50 items of reading A
  python3 <copy>/server.py --data-dir <copy>          # a local installed copy

then open http://127.0.0.1:8792. The page has a tab for each reading:

  A  published references    pipeline/review/v3_reference_sample.json
  B  recall                  pipeline/review/v3_recall_sample.json
  C  stage decisions and Study B controls   pipeline/review/v3_stages_sample.json
  D  re-read: the first 25 items of A, saved under <reader>-reread

and, each when its sample file is present, two tabs that are no reading:

  W  Wikidata links          pipeline/review/v3_wikidata_check_sample.json
  R  Audit findings          pipeline/review/v3_audit_rulings_sample.json

W is a spot check of 38 links from graph nodes to Wikidata, outside the
registration note. It asks one question, Right or Wrong, with a note required on
Wrong, and writes v3_wikidata_<reader>.json beside the other records. It shows
labels, Q-ids and Wikidata descriptions only, no corpus text.

R is Damian's ruling on the nine findings of the Gemini audit xv-unstamped-103
(2026-11-26), outside the registration note too. Each item shows the claim, the
stored quote, the paragraph with the quote marked, the pipeline's claim type and
confidence, and the auditor's objection, in one sentence that starts from the
claim and in fuller plain words. It asks from Damian's side: is the claim right
as it stands? Three buttons answer, and the record keeps the ruling format it had:
Keep the claim is ruling overrule, with a reason for the audit note (filled in
from the sample where it holds a default, optional where it holds none); Drop the
claim is ruling uphold, change drop-reference; Fix the claim is ruling uphold,
with the correction (claim type, relation or object, or quote) and its detail,
filled in from the fix the sample suggests. Above the buttons the page says what
each choice would do to the graph. It writes v3_audit_rulings_<reader>.json and
applies nothing to seed.json. The sample holds locators only; the quote and the paragraph come from
seed.json and data/paragraphs.jsonl at start-up, or from the installed copy's
bundle.

The reader name is chosen in the page, default `author`. Records go to
v3_<mode>_<reader>.json (mode refs, recall or stages; reading D writes
v3_refs_<reader>-reread.json) in pipeline/review/, or in the data dir for the
installed copy. They hold answers, ids, sentence numbers, notes, seconds and a
`device` field set by the server, and no paragraph text. The protocol is
docs/READING_PROTOCOL_v3.md, the registration note fixes the questions of A to D.

Text. The server binds 127.0.0.1 only. From the repo it reads paragraph text from
data/paragraphs.jsonl, reading C's proposals from the local pipeline/work
records and the Study B controls from pipeline/work/study_b/items.json, all at
start-up and into memory, and tab R's quotes from seed.json. The installed copy
reads the same from one file, reading_text.json, which `--export-bundle` writes
with only what the samples need. /api/state returns ids and progress, never text. /api/item/<reading>/<n>
returns one item's text when the reader opens it.

Routes. GET / (the page), GET /api/state, GET /api/item/<tab>/<n>, POST
/api/save. Everything else is 404, and nothing else is served from disk. Every
response carries Cache-Control: no-store and X-Robots-Tag: noindex, nofollow.

Blinding. The browser never receives the pipeline's voice label, its confidence,
the sample stratum, or in reading C the group, the batch, the ids, the gate
flags or which of A and B is the proposal. A record sent back for a resumed item
carries the reader's answers only.

Successor to tools/review_server.py (the July 2026 gold-set tool, experiment
E10), which stays as it was so that record keeps its instrument.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SAMPLES = {"refs": "v3_reference_sample.json", "recall": "v3_recall_sample.json",
           "stages": "v3_stages_sample.json"}
BUNDLE = "reading_text.json"
# reading -> (mode, title, record-name suffix, fixed scope)
READINGS = {
    "A": ("refs", "A. Published references", "", None),
    "B": ("recall", "B. Recall", "", None),
    "C": ("stages", "C. Stage decisions and study controls", "", None),
    "D": ("refs", "D. Re-read", "-reread", 25),
}
# Checks that are no reading of the registration note: a tab each, served only when
# the sample file is in the data dir. tab -> (mode, title, record-name suffix, fixed scope)
CHECK_SAMPLES = {"wikidata": "v3_wikidata_check_sample.json", "audit_rulings": "v3_audit_rulings_sample.json"}
CHECKS = {
    "W": ("wikidata", "W. Wikidata links (a separate check, not a registered reading)", "", None),
    "R": ("audit_rulings", "R. Audit findings (a ruling, not a registered reading)", "", None),
}
VERDICT = ("right", "wrong")
RULING = ("uphold", "overrule")
AUDIT_CHANGES = ("drop-reference", "correct-claim-type", "correct-relation-or-object", "correct-quote")
# tab R shows the labels: here the reader judges the record itself, the labels included
AUDIT_SHOWN = ("item", "claim_id", "subject", "relation", "object", "volume", "paragraph", "claim_type",
               "confidence", "finding_kind", "finding_label", "objection", "quote_test", "precedent",
               "edge_references", "objection_line", "keep_default", "fix")
AUDIT_IDS = ("item", "audit_n", "edge_index", "ref_index", "claim_id", "subject", "relation", "object", "volume",
             "paragraph", "finding_kind")
WIKIDATA_SHOWN = ("item", "key", "label", "qid", "wikidata_label", "wikidata_description", "wikidata_url",
                  "concept_url")
# "source" is hidden too: the pipeline names a source mostly on claims it labels reports or quotes,
# so showing it would give away the voice label (registration note, part 2).
HIDDEN = {"pipeline_claim_type", "pipeline_confidence", "stratum", "weight", "in_july_sample", "source"}
SPLITTER = "v1"  # sentence numbering; recorded with every recall record
SENTENCE_END = re.compile(r'(?<=[.!?])["”’)]?\s+(?=["“‘(]?[A-Z0-9])')
READER = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")

SUPPORT = ("supported", "partly", "not-supported")
VOICE = ("jung-asserts", "jung-reports-parallel", "jung-quotes-source")
HEDGE = ("yes", "no")
FAULT = ("analogy-made-identity", "neighbouring-node", "subject-widened", "unrelated-node",
         "direction-reversed", "relation-otherwise-wrong", "other")
PREFER = ("A", "B", "both", "neither")
HEDGE_ASKED = {"supported", "partly"}
FAULT_ASKED = {"partly", "not-supported"}
CF_HEADERS = ("Cf-Connecting-Ip", "Cf-Ray", "Cf-Ipcountry", "Cf-Visitor", "Cf-Access-Jwt-Assertion")
MOBILE_UA = re.compile(r"Mobi|Android|iPhone|iPad|iPod", re.I)


def sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_END.split(text.strip()) if s]


def pkey(volume, paragraph) -> str:
    return f"{volume}|{int(paragraph)}"


# ---------- reading the local records (repo checkout only) ----------

def resolve_proposals(items, root=ROOT):
    """Stage item id -> the proposal as the miner wrote it (triple, quote, source),
    its claim type and confidence, and, where the gate corrected it, the corrected
    triple and labels. Read from pipeline/work; every item id is checked against
    the record it names."""
    sys.path.insert(0, os.path.join(root, "tools", "findings"))
    from extract_stage_items import flat_refs, item_id  # the table's own id rule
    cache, out, bad = {}, {}, []

    def load(path):
        if path not in cache:
            cache[path] = json.load(open(os.path.join(root, path), encoding="utf-8"))
        return cache[path]

    for it in items:
        flat = flat_refs(load(it["proposal_record"]))
        i = it["proposal_index"]
        if i >= len(flat):
            bad.append(it["id"])
            continue
        e, r = flat[i]
        vol = str(r.get("volume") or it["volume"])
        prop = (e["subject"], e["relation"], e["object"], vol, int(r["paragraph"]))
        rep = sum(1 for e2, r2 in flat[:i + 1]
                  if (e2["subject"], e2["relation"], e2["object"], str(r2.get("volume") or it["volume"]),
                      int(r2["paragraph"])) == prop)
        if item_id(it["batch"], *prop, rep) != it["id"]:
            bad.append(it["id"])
            continue
        label = {"claim_type": r.get("claim_type"), "confidence": r.get("confidence")}
        res = {"proposal": {"subject": prop[0], "relation": prop[1], "object": prop[2]},
               "quote": r.get("quote", ""), "source": r.get("source_author") or r.get("source"),
               "label_proposed": label}
        if it["group"].startswith("corrected-"):
            base = it["batch"][:-len("-pass2")] if it["batch"].endswith("-pass2") else it["batch"]
            gate = load(f"pipeline/work/{base}_gate.json")
            g = next((v for v in gate["verdicts"] if (v["subject"], v["relation"], v["object"], int(v["paragraph"]))
                      == (prop[0], prop[1], prop[2], prop[4]) and v["verdict"] == "CORRECTED"), None)
            if g is None:
                bad.append(it["id"])
                continue
            c = g.get("corrections") or {}
            if it.get("ab_order"):
                res["correction"] = {k: c.get(k, res["proposal"][k]) for k in ("subject", "relation", "object")}
            res["label_corrected"] = {k: c.get(k, label[k]) for k in ("claim_type", "confidence")}
        out[it["id"]] = res
    if bad:
        raise SystemExit(f"stages: items {bad} do not match their local records; is pipeline/work the one "
                         "the sample was drawn from?")
    return out


def resolve_studyb(items, root=ROOT):
    """Study B control id -> the claim as Study B presented it, from the local
    pipeline/work/study_b/items.json, checked against the sample's locator."""
    doc = json.load(open(os.path.join(root, "pipeline", "work", "study_b", "items.json"), encoding="utf-8"))
    by_n = {int(i["n"]): i for i in doc["items"]}
    out, bad = {}, []
    for it in items:
        s = by_n.get(int(it["studyb_n"]))
        if s is None or (str(s["volume"]), int(s["paragraph"])) != (str(it["volume"]), int(it["paragraph"])):
            bad.append(it["id"])
            continue
        out[it["id"]] = {"proposal": {k: s[k] for k in ("subject", "relation", "object")},
                         "quote": s["quote"], "source": s.get("source")}
    if bad:
        raise SystemExit(f"stages: Study B controls {bad} do not match pipeline/work/study_b/items.json")
    return out


def audit_seed(root=ROOT):
    """The graph tab R's sample was drawn from (its seed_sha256): the working
    seed.json while it is unchanged, otherwise seed.json at the sample's audit
    commit. Once the rulings were applied (2026-11-26) the working seed no longer
    holds five of the nine references as they were ruled on. Refuses when neither
    copy has the recorded hash."""
    sample = json.load(open(os.path.join(root, "pipeline", "review", CHECK_SAMPLES["audit_rulings"]), encoding="utf-8"))
    raw = open(os.path.join(root, "seed.json"), "rb").read()
    if hashlib.sha256(raw).hexdigest() != sample["seed_sha256"]:
        raw = subprocess.run(["git", "show", f"{sample['audit_commit']}:seed.json"], cwd=root,
                             capture_output=True).stdout
        if hashlib.sha256(raw).hexdigest() != sample["seed_sha256"]:
            raise SystemExit(f"audit rulings: no seed.json with the sample's hash (working copy or {sample['audit_commit']})")
    return json.loads(raw)


def resolve_audit_quotes(items, root=ROOT):
    """Tab R item -> the quote stored for the reference it names, in the graph the
    sample was drawn from (audit_seed). The reference is found at its edge and
    reference index, or by its claim id; refuses when neither holds."""
    sys.path.insert(0, os.path.join(root, "tools", "query"))
    from export_rdf import claim_ids  # the RDF's own claim ids
    seed = audit_seed(root)
    edges = seed["edges"]

    def ref_at(e, ri, it):
        refs = e.get("references") or []
        if ri >= len(refs):
            return None
        r = refs[ri]
        same = ((e["subject"], e["relation"], e["object"], str(r["volume"]), int(r["paragraph"]))
                == (it["subject"], it["relation"], it["object"], str(it["volume"]), int(it["paragraph"])))
        return r if same and claim_ids(e)[ri][1] == it["claim_id"] else None

    out, bad = {}, []
    for it in items:
        ei = it["edge_index"]
        r = ref_at(edges[ei], it["ref_index"], it) if ei < len(edges) else None
        if r is None:
            r = next((ref for e in edges if (e["subject"], e["relation"], e["object"])
                      == (it["subject"], it["relation"], it["object"])
                      for ref, cid in claim_ids(e) if cid == it["claim_id"]), None)
        if r is None:
            bad.append(it["item"])
            continue
        out[str(it["item"])] = {"quote": r.get("quote", "")}
    if bad:
        raise SystemExit(f"audit rulings: items {bad} name no reference in seed.json")
    return out


def build_bundle(samples, root=ROOT):
    """Everything the readings and tab R show that is not in the sample files: the
    paragraph text of every sampled item, reading C's claims and tab R's quotes.
    Nothing else."""
    need = set()
    for mode in ("refs", "recall", "stages", "audit_rulings"):
        for it in samples.get(mode, {}).get("items", []):
            need.add(pkey(it["volume"], it["paragraph"]))
    paragraphs = {}
    for line in open(os.path.join(root, "data", "paragraphs.jsonl"), encoding="utf-8"):
        p = json.loads(line)
        k = pkey(p["volume"], p["paragraph"])
        if k in need:
            paragraphs[k] = {"text": p["text"], "page": p.get("page")}
    missing = sorted(need - set(paragraphs))
    if missing:
        raise SystemExit(f"paragraphs not in the corpus: {missing}")
    st = samples["stages"]["items"]
    claims = resolve_proposals([it for it in st if not it["id"].startswith("studyb-")], root)
    claims.update(resolve_studyb([it for it in st if it["id"].startswith("studyb-")], root))
    keep = ("proposal", "correction", "quote")  # labels and the named source stay out: the browser never needs them
    out = {"made_by": "tools/review/server.py --export-bundle", "local_only": True,
           "paragraphs": paragraphs,
           "stage_claims": {i: {k: v for k, v in c.items() if k in keep} for i, c in claims.items()}}
    if "audit_rulings" in samples:
        out["audit_quotes"] = resolve_audit_quotes(samples["audit_rulings"]["items"], root)
    return out


# ---------- reading time ----------

LEGACY_TIMING = ("saved before the 2026-11-13 timing fix: the time of visits before the last one "
                 "may be missing, and the first visit is unknown")


def add_visit_time(rec, prev):
    """The server adds up reading time from the record already on disk, so a second
    visit to an item adds to its time instead of replacing it (addendum 2026-11-13).
    seconds is the total over all visits, seconds_last_visit the visit just saved,
    seconds_first the first saved visit, visits their count, first_saved the time of
    the first save. A record saved before this fix keeps its seconds as part of the
    total but is marked, because its earlier visits may already be lost."""
    visit = rec.get("seconds")
    visit = int(visit) if isinstance(visit, (int, float)) and visit >= 0 else 0
    rec["seconds_last_visit"] = visit
    if prev is None:
        rec.update({"seconds": visit, "seconds_first": visit, "visits": 1, "first_saved": rec["saved"]})
        return
    earlier = prev.get("seconds") if isinstance(prev.get("seconds"), (int, float)) else 0
    if "visits" in prev and "timing_incomplete" not in prev:
        rec.update({"seconds": earlier + visit, "seconds_first": prev.get("seconds_first"),
                    "visits": prev["visits"] + 1, "first_saved": prev.get("first_saved")})
    else:
        rec.update({"seconds": earlier + visit, "seconds_first": None, "visits": None,
                    "first_saved": prev.get("first_saved") or prev.get("saved"),
                    "timing_incomplete": LEGACY_TIMING})


# ---------- what the browser may see ----------

def public_item(mode, item, bundle):
    if mode == "wikidata":  # no corpus text; the part (thin accept or sampled) stays out of view
        return {**{k: item[k] for k in WIKIDATA_SHOWN if k in item}, "node_kind": item["kind"]}
    p = bundle["paragraphs"].get(pkey(item["volume"], item["paragraph"]), {"text": "(paragraph not found)"})
    if mode == "audit_rulings":  # a ruling on the record itself: labels and the objection are on screen
        q = (bundle.get("audit_quotes") or {}).get(str(item["item"]), {"quote": "(quote not in the bundle)"})
        return {**{k: item[k] for k in AUDIT_SHOWN if k in item}, "page": p.get("page"),
                "paragraph_text": p["text"], "quote": q["quote"],
                "claims": [{"label": None, **{k: item[k] for k in ("subject", "relation", "object")}}]}
    if mode == "stages":
        c = bundle["stage_claims"][item["id"]]
        out = {"item": item["item"], "volume": item["volume"], "paragraph": item["paragraph"],
               "page": p.get("page"), "paragraph_text": p["text"], "quote": c["quote"]}
        if item.get("ab_order"):
            a, b = ((c["proposal"], c["correction"]) if item["ab_order"] == "proposal-A"
                    else (c["correction"], c["proposal"]))
            out["claims"] = [{"label": "A", **a}, {"label": "B", **b}]
        else:
            out["claims"] = [{"label": None, **c["proposal"]}]
        return out
    out = {k: v for k, v in item.items() if k not in HIDDEN}
    out["page"] = p.get("page")
    if mode == "refs":
        out["paragraph_text"] = p["text"]
        out["claims"] = [{"label": None, **{k: item[k] for k in ("subject", "relation", "object")}}]
    else:
        out["sentences"] = sentences(p["text"])
        out["graph_claims"] = [{k: v for k, v in c.items() if k not in HIDDEN} for c in item["graph_claims"]]
    return out


ANSWER_KEYS = {
    "single": ("support", "voice", "hedge", "fault", "notes", "seconds"),
    "ab": ("support_A", "support_B", "voice", "prefer", "notes", "seconds"),
    "recall": ("no_relation", "blind_list", "listed", "graph_judgements", "graph_claim_ids",
               "revealed_at_seconds", "notes", "seconds"),
    "wikidata": ("verdict", "notes", "seconds"),
    "audit": ("ruling", "change", "detail", "reason", "seconds"),
}


def kind_of(mode, item):
    if mode in ("recall", "wikidata"):
        return mode
    if mode == "audit_rulings":
        return "audit"
    return "ab" if item.get("ab_order") else "single"


def answers_only(rec, kind):
    return {k: rec[k] for k in ANSWER_KEYS[kind] if k in rec}


def check_answers(rec, kind, item=None):
    """None if the record answers every question its item asks, else the reason."""
    notes = str(rec.get("notes") or "").strip()
    if kind == "single":
        s = rec.get("support")
        if s not in SUPPORT:
            return "question 1 is unanswered"
        if rec.get("voice") not in VOICE:
            return "question 2 is unanswered"
        if s in HEDGE_ASKED and rec.get("hedge") not in HEDGE:
            return "question 3 is unanswered"
        if s not in HEDGE_ASKED and "hedge" in rec:
            return "question 3 is not asked after Not supported"
        if s in FAULT_ASKED and rec.get("fault") not in FAULT:
            return "question 4 is unanswered"
        if s not in FAULT_ASKED and "fault" in rec:
            return "question 4 is not asked after Supported"
        if rec.get("fault") == "other" and not notes:
            return "Other needs a note"
    elif kind == "wikidata":
        if rec.get("verdict") not in VERDICT:
            return "Right or Wrong is unanswered"
        if rec["verdict"] == "wrong" and not notes:
            return "Wrong needs a note"
    elif kind == "audit":
        # Keep the claim = overrule, Drop the claim = uphold + drop-reference, Fix the claim = uphold + a correction
        r = rec.get("ruling")
        if r not in RULING:
            return "Keep, Drop or Fix is unanswered"
        if r == "uphold":
            if rec.get("change") not in AUDIT_CHANGES:
                return "Drop or Fix needs what changes"
            if rec["change"] != "drop-reference" and not str(rec.get("detail") or "").strip():
                return "a fix needs the corrected value or detail"
        elif not str(rec.get("reason") or "").strip() and (item is None or item.get("keep_default", True)):
            # the reason is optional only on an item whose sample holds no default reason for Keep
            return "Keep needs a reason for the audit note"
    elif kind == "ab":
        if rec.get("support_A") not in SUPPORT or rec.get("support_B") not in SUPPORT:
            return "question 1 is unanswered for A or B"
        if rec.get("voice") not in VOICE:
            return "question 2 is unanswered"
        if rec.get("prefer") not in PREFER:
            return "the preference is unanswered"
    else:
        rows = rec.get("listed")
        if not isinstance(rows, list) or not isinstance(rec.get("graph_judgements"), dict):
            return "the recall record is incomplete"
        if any(not isinstance(r, dict) or not r.get("match") for r in rows):
            return "a row is unmatched"
    return None


def device_of(headers) -> str:
    """mobile or desktop from the user agent, and tunnel when a proxy's forwarding
    headers are on the request, else local. Nothing else about the request is kept."""
    kind = "mobile" if MOBILE_UA.search(headers.get("User-Agent") or "") else "desktop"
    route = "tunnel" if any(headers.get(h) for h in CF_HEADERS) else "local"
    return f"{kind}-{route}"


# ---------- the app ----------

class App:
    def __init__(self, samples, bundle, records_dir, first=None):
        self.samples, self.bundle, self.records_dir = samples, bundle, records_dir
        self.items = {m: {it["item"]: it for it in s["items"]} for m, s in samples.items()}
        # the four readings, then each check whose sample is present
        self.readings = {**READINGS, **{t: v for t, v in CHECKS.items() if v[0] in samples}}
        n_a = samples["refs"]["n"]
        self.first = first
        self.scope = {}
        for r, (mode, _, _, fixed) in READINGS.items():
            n = samples[mode]["n"]
            if r == "A" and first:
                n = min(first, n)
            if fixed:
                n = min(fixed, n_a)
            self.scope[r] = n
        for t, (mode, _, _, _) in self.readings.items():
            if t not in READINGS:
                self.scope[t] = samples[mode]["n"]

    def record_path(self, reading, reader):
        mode, _, suffix, _ = self.readings[reading]
        return os.path.join(self.records_dir, f"v3_{mode}_{reader}{suffix}.json")

    def read_records(self, reading, reader):
        p = self.record_path(reading, reader)
        return {r["item"]: r for r in json.load(open(p))} if os.path.exists(p) else {}

    def in_scope(self, reading, n):
        return (reading in self.scope and isinstance(n, int) and not isinstance(n, bool)
                and 1 <= n <= self.scope[reading])

    def state(self, reading, reader):
        mode = self.readings[reading][0]
        done = self.read_records(reading, reader)
        ids = [i for i in sorted(self.items[mode]) if self.in_scope(reading, i)]
        readings = {}
        for r, (m, title, suffix, _) in self.readings.items():
            d = self.read_records(r, reader)
            readings[r] = {"title": title, "n": self.scope[r],
                           "saved": sum(1 for i in d if self.in_scope(r, i)),
                           "records": f"v3_{m}_{reader}{suffix}.json"}
            if r not in READINGS:
                readings[r]["check"] = True
        s = self.samples[mode]
        return {"reading": reading, "mode": mode, "reader": reader,
                "release": s.get("graph_release") or s.get("stage_items_release") or s.get("audit"),
                "readings": readings,
                "items": [{"item": i, "saved": i in done} for i in ids]}

    def item(self, reading, reader, n):
        mode = self.readings[reading][0]
        src = self.items[mode][n]
        prev = self.read_records(reading, reader).get(n)
        out = public_item(mode, src, self.bundle)
        out["kind"] = kind_of(mode, src)
        out["record"] = ({**answers_only(prev, out["kind"]), "saved": prev.get("saved")} if prev else None)
        return out

    def save(self, body, device):  # noqa: C901 (one place that decides what a record holds)
        reading, reader, n = body.get("reading"), body.get("reader"), body.get("item")
        if reading not in self.readings or not valid_reader(reader):
            return 400, {"ok": False, "error": "unknown reading or reader"}
        if not self.in_scope(reading, n):
            return 400, {"ok": False, "error": "unknown item"}
        mode, _, suffix, _ = self.readings[reading]
        src = self.items[mode][n]
        kind = kind_of(mode, src)
        rec = answers_only(body, kind)
        if kind == "single" and rec.get("support") not in HEDGE_ASKED:
            rec.pop("hedge", None)
        if kind == "single" and rec.get("support") not in FAULT_ASKED:
            rec.pop("fault", None)
        for k in ("notes", "detail", "reason"):
            if isinstance(rec.get(k), str):
                rec[k] = rec[k].strip()
        if kind == "audit":  # keep only the fields the ruling asks for
            for k in (("change", "detail") if rec.get("ruling") == "overrule" else ("reason",)):
                rec.pop(k, None)
            if rec.get("ruling") == "overrule":
                rec["reason"] = rec.get("reason") if isinstance(rec.get("reason"), str) else ""
        why = check_answers(rec, kind, src)
        if why:
            return 400, {"ok": False, "error": why}
        s = self.samples[mode]
        if mode == "wikidata":
            # Ids come from the sample file, never from the browser; the tab is a check, not a reading.
            rec.update({k: src[k] for k in ("item", "part", "kind", "key", "qid")})
            rec.update({"annotator": reader + suffix, "check": "wikidata", "device": device,
                        "saved": datetime.datetime.now().isoformat(timespec="seconds"),
                        "source_sha256": s["source_sha256"], "seed": s["seed"]})
            return self._write(reading, reader, rec)
        if mode == "audit_rulings":
            # Ids come from the sample file, never from the browser; the tab is a ruling, not a reading.
            rec.update({k: src[k] for k in AUDIT_IDS})
            rec.update({"annotator": reader + suffix, "check": "audit-rulings", "device": device,
                        "saved": datetime.datetime.now().isoformat(timespec="seconds"),
                        "audit": s["audit"], "audit_commit": s["audit_commit"], "audit_sha256": s["audit_sha256"]})
            return self._write(reading, reader, rec)
        # Ids come from the sample file, never from the browser.
        rec.update({"item": src["item"], "volume": src["volume"], "paragraph": src["paragraph"],
                    "annotator": reader + suffix, "reading": reading, "device": device,
                    "saved": datetime.datetime.now().isoformat(timespec="seconds")})
        if self.scope[reading] < s["n"]:
            rec["scope_first"] = self.scope[reading]
        if mode == "stages":
            # which side was the proposal is recorded here, never shown
            rec.update({"id": src["id"], "stage_items_sha256": s["stage_items_sha256"]})
            if src.get("batch"):
                rec["batch"] = src["batch"]
            if src.get("ab_order"):
                rec["ab_order"] = src["ab_order"]
        else:
            rec.update({"graph_release": s["graph_release"], "seed_sha256": s["seed_sha256"]})
        if mode == "refs":
            rec.update({k: src[k] for k in ("claim_id", "edge_index", "ref_index", "subject", "relation", "object")})
        elif mode == "recall":
            rec["sentence_splitter"] = SPLITTER
        return self._write(reading, reader, rec)

    def _write(self, reading, reader, rec):
        path = self.record_path(reading, reader)
        done = self.read_records(reading, reader)
        add_visit_time(rec, done.get(rec["item"]))
        done[rec["item"]] = rec
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump([done[k] for k in sorted(done)], f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, path)
        return 200, {"ok": True, "count": sum(1 for i in done if self.in_scope(reading, i))}


def valid_reader(name):
    # "sample" would collide with the sample files; -reread is added by reading D itself
    return (isinstance(name, str) and bool(READER.fullmatch(name)) and not name.endswith("-reread")
            and name != "sample")


ITEM_PATH = re.compile(r"/api/item/([A-DWR])/([1-9][0-9]{0,3})")


def make_handler(app: App, default_reader="author"):
    page = PAGE.replace("__READER__", default_reader).encode()

    class H(BaseHTTPRequestHandler):
        server_version = "sw-reading"
        sys_version = ""

        def log_message(self, *a):
            pass

        def end_headers(self):
            # on every response, error responses included
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Robots-Tag", "noindex, nofollow")
            super().end_headers()

        def _send(self, body: bytes, ctype: str, code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", code)

        def _404(self):
            self._send(b"not found", "text/plain; charset=utf-8", 404)

        def _query(self):
            q = parse_qs(urlsplit(self.path).query)
            return (q.get("reading") or [""])[0], (q.get("reader") or [""])[0]

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/":
                return self._send(page, "text/html; charset=utf-8")
            if path == "/api/state":
                reading, reader = self._query()
                if reading not in app.readings or not valid_reader(reader):
                    return self._json({"ok": False, "error": "unknown reading or reader"}, 400)
                return self._json(app.state(reading, reader))
            m = ITEM_PATH.fullmatch(path)
            if m:
                reading, n = m.group(1), int(m.group(2))
                _, reader = self._query()
                if not valid_reader(reader) or not app.in_scope(reading, n):
                    return self._404()
                return self._json(app.item(reading, reader, n))
            return self._404()

        def do_POST(self):
            if urlsplit(self.path).path != "/api/save":
                return self._404()
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if not 0 < length <= 200_000:
                    raise ValueError
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._json({"ok": False, "error": "bad request"}, 400)
            code, out = app.save(body, device_of(self.headers))
            self._json(out, code)

        def do_HEAD(self):
            self._404()

        do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD

    return H


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>v3 reading</title>
<style>
:root{--bg:#0e1116;--fg:#c9d0d6;--hi:#e8e2d0;--dim:#7a828b;--line:#2a323c;--box:#161c24;--gold:#d9b25f;--ok:#7fc9a0}
*{box-sizing:border-box}
body{font-family:Georgia,serif;max-width:900px;margin:0 auto;padding:.6rem 1rem 5.5rem;background:var(--bg);color:var(--fg);line-height:1.55}
header{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.3rem 0 .5rem}
.tabs{display:flex;gap:.3rem;flex-wrap:wrap}
.tabs button{min-width:3rem}
.tabs button.on{border-color:var(--gold);color:var(--gold)}
.prog{color:var(--dim);font-family:monospace;font-size:.78rem}
.edge{font-size:1.2rem;color:#f0ead8;margin:.7rem 0 .2rem;overflow-wrap:anywhere} .rel{color:var(--gold);font-style:italic}
.meta{font-family:monospace;font-size:.75rem;color:#a9863f;margin-bottom:.5rem;overflow-wrap:anywhere}
blockquote{border-left:3px solid var(--gold);padding:.4rem .8rem;margin:.6rem 0;color:var(--hi);font-style:italic;background:rgba(217,178,95,.06)}
.para{background:var(--box);border:1px solid var(--line);border-radius:8px;padding:1rem;font-size:.95rem;max-height:46vh;overflow-y:auto}
.para mark{background:#4a3d1e;color:#f0e6c8} .sn{font:.65rem monospace;color:var(--dim);vertical-align:super;margin-right:.15rem}
.q{margin-top:1rem;color:var(--hi);font-weight:bold} .hint{font-weight:normal;color:var(--dim);font-size:.8rem}
details{color:var(--dim);font-size:.8rem;margin:.1rem 0 .2rem} details li{margin:.15rem 0}
.btns{margin:.4rem 0 .8rem;display:flex;flex-wrap:wrap;gap:.35rem}
button,select,input,textarea{font:inherit;font-size:.9rem;border-radius:8px;border:1px solid var(--line);background:var(--box);color:var(--fg)}
button{padding:.45rem .8rem;cursor:pointer} button:hover{border-color:var(--gold)}
button.sel{border-color:var(--ok);color:var(--ok);background:#18261f}
input,select{padding:.35rem .45rem}
.key{color:var(--dim);font-size:.72rem;font-family:monospace}
textarea{width:100%;padding:.5rem}
#save{background:#20342a;border-color:#5f9c78;color:#c9e8d4;font-weight:bold}
.rowcard{display:flex;gap:.35rem;align-items:center;margin:.3rem 0;flex-wrap:wrap}
.rowcard input.w{width:9.5rem} .rowcard input.n{width:3.6rem}
.gc{background:#141a21;border:1px solid var(--line);border-radius:7px;padding:.5rem .7rem;margin:.4rem 0}
.gc .t{color:#f0ead8} .gc i{color:#b9b2a0}
nav{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap}
.bar{position:fixed;left:0;right:0;bottom:0;background:rgba(14,17,22,.97);border-top:1px solid var(--line);padding:.5rem 1rem;display:flex;gap:.5rem;justify-content:center}
.bar button{min-height:48px;min-width:7rem;font-size:1rem}
.err{color:#d98f5f;font-size:.85rem;min-height:1.2em}
#reader{width:9rem}
.tabs .sep{color:var(--dim);font-family:monospace;font-size:.72rem;align-self:center;margin-left:.3rem}
.check{color:var(--dim);font-size:.8rem;border:1px dashed var(--line);border-radius:7px;padding:.35rem .6rem;margin:.5rem 0}
.wd a,.meta a{color:var(--gold)} .wd .desc{color:var(--hi);margin:.2rem 0 .4rem}
.btns.big{display:grid;grid-template-columns:1fr 1fr}
.btns.big button{min-height:64px;font-size:1.15rem}
.obj{background:#1b1712;border:1px solid #4a3d1e;border-radius:8px;padding:.6rem .8rem;color:var(--hi);margin:.4rem 0}
.obj .prec{color:var(--ok);font-size:.85rem;margin-top:.4rem}
.obj .more{color:var(--dim);font-size:.85rem;margin-top:.35rem}
.btns.three{display:grid;grid-template-columns:repeat(3,1fr)}
.btns.three button{min-height:64px;font-size:1.15rem;font-weight:bold}
.eff{margin:.3rem 0 .2rem;padding-left:1.1rem;font-size:.92rem} .eff li{margin:.2rem 0} .eff b{color:var(--hi)}
.eff li.on{color:var(--ok)} .eff li.on b{color:var(--ok)}
.fine{color:var(--dim);font-size:.75rem;margin:.2rem 0}
.opts{display:flex;flex-wrap:wrap;gap:.35rem;margin:.3rem 0}
@media (max-width:640px){
  body{padding:.5rem .7rem 6rem}
  .para{max-height:none;font-size:1rem}
  .btns.grid3{display:grid;grid-template-columns:repeat(3,1fr)} .btns.grid2{display:grid;grid-template-columns:repeat(2,1fr)}
  .btns.grid4{display:grid;grid-template-columns:repeat(2,1fr)}
  .btns.stack{display:grid;grid-template-columns:1fr}
  .btns.three{grid-template-columns:1fr} .btns.three button{min-height:60px;font-size:1.15rem}
  .opts button{min-height:48px;flex:1}
  .btns button{min-height:52px;font-size:1rem;padding:.4rem .3rem}
  .btns.stack button{text-align:left;padding:.5rem .8rem}
  .key{display:none}
  .rowcard{display:grid;grid-template-columns:1fr;gap:.4rem;background:#141a21;border:1px solid var(--line);border-radius:8px;padding:.6rem}
  .rowcard input.w,.rowcard input.n,.rowcard select{width:100%;min-height:46px;font-size:16px}
  .rowcard button{min-height:44px}
  #addrow{width:100%;min-height:56px;font-size:1.05rem}
  input,select,textarea{font-size:16px}
  .bar button{flex:1}
}
</style></head><body>
<header>
  <label class="prog">reader <input id="reader" autocomplete="off" autocapitalize="none" spellcheck="false"></label>
  <div class="tabs" id="tabs"></div>
  <span class="prog" id="prog"></span>
</header>
<nav id="nav"></nav>
<div id="app">loading…</div>
<div class="bar"><button id="back" onclick="go(-1)">‹ Back</button><button id="save">Save and next</button></div>
<script>
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let reader=localStorage.getItem('sw-reader')||'__READER__', reading=localStorage.getItem('sw-reading')||'A';
let S=null, list=[], idx=0, IT=null, ans={}, t0=0, QS=[];
const NOTE_PH='No text copied from the paragraph: this record is committed to the repository.';

/* ---------- the questions, worded as in the registration note, part 2 ---------- */
const Q1={key:'support',text:'1. Does the paragraph support this claim as stated?',cls:'grid3',options:[
  ['supported','Supported','1','the paragraph says this, of these two things, with this relation.'],
  ['partly','Partly','2','the paragraph says something close, and a node or the relation needs a correction for the claim to hold. A hedge is no reason for Partly. Question 3 takes it.'],
  ['not-supported','Not supported','3','the paragraph does not say this, even if Jung says it elsewhere.']]};
const Q2={key:'voice',text:'2. Whose claim is it?',cls:'grid3',options:[
  ['jung-asserts','Jung asserts','q','he states it in his own voice somewhere in the paragraph.'],
  ['jung-reports-parallel','Jung reports','w','he gives what a tradition, a text or other people hold, and does not state it himself.'],
  ['jung-quotes-source','Jung quotes','e','he quotes or closely paraphrases a source the paragraph names.']],
  foot:'When asserts and reports are both defensible, the answer is reports.'};
const Q3={key:'hedge',text:'3. Does the paragraph hedge this claim?',cls:'grid2',options:[
  ['yes','Yes','y','the words that state it carry doubt or a condition, such as perhaps, seems, appears, presumably, probably, might, or an if-clause.'],
  ['no','No','n','the paragraph states it flatly.']],
  foot:'A limit of scope, such as "in some texts", is not a hedge. Judge the statement of this claim and not the tone of the paragraph.'};
const Q4={key:'fault',text:'4. What is the main fault?',cls:'stack',options:[
  ['analogy-made-identity','Analogy made identity','','the paragraph compares or likens, and the claim equates'],
  ['neighbouring-node','Neighbouring node','','the subject or object is a thing close to the one the paragraph names'],
  ['subject-widened','Subject widened','','the paragraph speaks of something narrower than the claim\'s subject'],
  ['unrelated-node','Unrelated node','','the subject or object has no footing in the paragraph'],
  ['direction-reversed','Direction reversed','','the relation runs the other way in the paragraph'],
  ['relation-otherwise-wrong','Relation otherwise wrong','','the relation is stronger than, or different from, the one stated, and is not a case of the first row'],
  ['other','Other','','none of these, with a note']],foot:'One answer. Other needs a note.'};
const SUP_AB=(key,label,keys)=>({key,text:`1${label==='A'?'a':'b'}. Does the paragraph support claim ${label} as stated?`,cls:'grid3',
  options:Q1.options.map((o,i)=>[o[0],o[1],keys[i],o[3]])});
const QPREF={key:'prefer',text:'Which does the paragraph support better?',cls:'grid4',options:[
  ['A','A','a',''],['B','B','s',''],['both','Both equally','d',''],['neither','Neither','f','']]};

function questions(){
  if(IT.kind==='ab') return [SUP_AB('support_A','A','123'),SUP_AB('support_B','B','456'),Q2,QPREF];
  const qs=[Q1,Q2];
  if(ans.support==='supported'||ans.support==='partly') qs.push(Q3);
  if(ans.support==='partly'||ans.support==='not-supported') qs.push(Q4);
  return qs;
}

/* ---------- state ---------- */
async function api(url,opt){const r=await fetch(url,opt); const d=await r.json(); if(!r.ok) throw new Error(d.error||r.status); return d;}
function tabs(){
  document.getElementById('tabs').innerHTML=Object.entries(S.readings).map(([k,v])=>
    `${v.check?`<span class="sep">${k==='R'?'ruling':'check'}</span>`:''}<button class="${k===reading?'on':''}" title="${esc(v.title)}" onclick="setReading('${k}')">${k} <span class="key">${v.saved}/${v.n}</span></button>`).join('');
}
async function load(keepIdx){
  try{ S=await api(`/api/state?reading=${reading}&reader=${encodeURIComponent(reader)}`); }
  catch(e){
    if(reading==='W'||reading==='R'){ reading='A'; localStorage.setItem('sw-reading','A'); return load(false); }  // no check served here
    document.getElementById('app').innerHTML=`<p class="err">${esc(e.message)}</p>`; return; }
  list=S.items; tabs();
  if(!keepIdx){ idx=list.findIndex(x=>!x.saved); if(idx<0) idx=0; }
  await open_();
}
function setReading(r){ reading=r; localStorage.setItem('sw-reading',r); load(false); }
function setReader(v){
  v=v.trim().toLowerCase();
  if(!/^[a-z0-9][a-z0-9-]{0,39}$/.test(v)||v.endsWith('-reread')){alert('Reader: lowercase letters, digits and hyphens. Reading D adds -reread itself.');return;}
  reader=v; localStorage.setItem('sw-reader',v); load(false);
}
function nav(){
  const n=list.filter(x=>x.saved).length, v=S.readings[reading];
  document.getElementById('prog').textContent=`${v.title} · ${n}/${list.length} saved · ${S.release}`;
  document.getElementById('nav').innerHTML=
    `<span class="key">item</span><select onchange="idx=+this.value;open_()">${list.map((x,i)=>
       `<option value="${i}" ${i===idx?'selected':''}>${x.item}${x.saved?' ✓':''}</option>`).join('')}</select>
     <button onclick="go(1)">next unsaved ›</button>`;
}
function go(d){
  if(!list.length) return;
  if(d<0){ idx=(idx-1+list.length)%list.length; }
  else { for(let k=1;k<=list.length;k++){const j=(idx+k)%list.length; if(!list[j].saved){idx=j;break;}} }
  open_();
}
let opening=0;
async function open_(){
  if(!list.length){document.getElementById('app').innerHTML='<p>No items.</p>';return;}
  const mine=++opening, at=idx;
  IT=null; document.getElementById('app').innerHTML='loading…';
  const got=await api(`/api/item/${reading}/${list[at].item}?reader=${encodeURIComponent(reader)}`);
  if(mine!==opening) return;  // a later click opened another item: drop this answer
  IT=got; idx=at; t0=Date.now(); nav(); (IT.kind==='recall'?renderRecall:IT.kind==='wikidata'?renderWikidata:IT.kind==='audit'?renderAudit:renderClaim)(); window.scrollTo(0,0);
}
async function post(rec){
  rec.seconds=Math.round((Date.now()-t0)/1000);
  Object.assign(rec,{reading,reader,item:IT.item});
  let d; try{ d=await api('/api/save',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(rec)}); }
  catch(e){ alert('Not saved: '+e.message); return; }
  list[idx].saved=true; S.readings[reading].saved=d.count; tabs(); go(1);
}

/* ---------- single claims and A/B pairs ---------- */
function hl(text,quote){
  let t=esc(text);
  for(const frag of String(quote||'').split('...')){const f=frag.trim(); if(f.length<8) continue;
    const i=t.toLowerCase().indexOf(esc(f).toLowerCase().slice(0,60));
    if(i>=0) t=t.slice(0,i)+'<mark>'+t.slice(i,i+esc(f).length)+'</mark>'+t.slice(i+esc(f).length);}
  return t;
}
function claimLine(c){return `<div class="edge">${c.label?`<span class="key" style="display:inline">${c.label}</span> `:''}${esc(c.subject)} <span class="rel">${esc(c.relation)}</span> ${esc(c.object)}</div>`;}
function qBlock(q){
  return `<div class="q">${esc(q.text)} <span class="key">${q.options.map(o=>o[2]).filter(Boolean).join(' ')}</span></div>
   ${q.options.some(o=>o[3])||q.foot?`<details><summary>what the answers mean</summary><ul>${q.options.filter(o=>o[3]).map(o=>`<li><b>${esc(o[1])}</b>: ${esc(o[3])}</li>`).join('')}</ul>${q.foot?esc(q.foot):''}</details>`:''}
   <div class="btns ${q.cls}">${q.options.map(([v,l,k])=>`<button data-g="${q.key}" data-v="${v}" class="${ans[q.key]===v?'sel':''}" onclick="pick('${q.key}','${v}')">${k?`<span class="key">${k}</span> `:''}${esc(l)}</button>`).join('')}</div>`;
}
function drawQs(){ QS=questions(); document.getElementById('qs').innerHTML=QS.map(qBlock).join(''); }
function pick(key,v){
  ans[key]=v;
  if(key==='support'){ if(!(v==='supported'||v==='partly')) delete ans.hedge; if(!(v==='partly'||v==='not-supported')) delete ans.fault; }
  drawQs();
}
function renderClaim(){
  const it=IT, prev=it.record||{};
  ans={}; ['support','voice','hedge','fault','support_A','support_B','prefer'].forEach(k=>{if(prev[k]) ans[k]=prev[k];});
  document.getElementById('app').innerHTML=`
  ${it.claims.map(claimLine).join('')}
  <div class="meta">item ${it.item} · CW ${esc(it.volume)} §${it.paragraph}${it.page?` · Bollingen p.${it.page}`:''}${prev.saved?` · saved ${esc(prev.saved)}`:''}</div>
  <blockquote>${esc(it.quote)} <button id="cpq" style="font-size:.7rem;padding:.1rem .45rem">copy opening (c)</button></blockquote>
  <div class="para" id="para">${hl(it.paragraph_text,it.quote)}</div>
  <div id="qs"></div>
  <div class="q">Notes</div><textarea id="notes" rows="2" placeholder="${NOTE_PH}">${esc(prev.notes||'')}</textarea>`;
  drawQs();
  document.getElementById('cpq').onclick=()=>{navigator.clipboard&&navigator.clipboard.writeText(String(it.quote).split('...')[0].trim().split(/\s+/).slice(0,8).join(' '));
    document.getElementById('cpq').textContent='copied';};
  document.getElementById('save').onclick=saveClaim;
}
function saveClaim(){
  QS=questions();
  const miss=QS.find(q=>!ans[q.key]); if(miss){alert('Answer every question: '+miss.text);return;}
  const notes=document.getElementById('notes').value.trim();
  if(ans.fault==='other'&&!notes){alert('Other needs a note.');return;}
  const rec={notes}; QS.forEach(q=>rec[q.key]=ans[q.key]);
  post(rec);
}

/* ---------- recall ---------- */
let rows=[], revealed=false, gans={}, revealAt=null, blindSnapshot=null, noRelation=false, recNotes='';
const VOICES=[['jung-asserts','asserts'],['jung-reports-parallel','reports'],['jung-quotes-source','quotes']];
function renderRecall(){
  const prev=IT.record;
  rows=prev?JSON.parse(JSON.stringify(prev.listed)):[]; revealed=!!prev; gans=prev?{...prev.graph_judgements}:{};
  revealAt=prev?prev.revealed_at_seconds:null; blindSnapshot=prev?prev.blind_list:null; noRelation=prev?!!prev.no_relation:false; recNotes=prev?(prev.notes||''):'';
  if(!rows.length && !prev) rows=[blankRow()];
  document.getElementById('save').onclick=()=>{ if(revealed) saveRecall(); else alert('Finish step 1 first: "Done listing".'); };
  drawRecall();
}
function blankRow(){return {subject:'',relation:'',object:'',voice:'',sentence:''};}
function drawRecall(){
  const it=IT, prev=it.record, gc=it.graph_claims;
  const opts=r=>[['', '- match -'],...gc.map((g,i)=>[`G${i+1}`,`in the graph as G${i+1}`]),['missing','missing from the graph'],['withdrawn','withdrawn: not a relation after all']]
     .map(([v,l])=>`<option value="${v}" ${r.match===v?'selected':''}>${l}</option>`).join('');
  const dis=revealed?'disabled':'';
  document.getElementById('app').innerHTML=`
  <div class="meta">item ${it.item} · CW ${esc(it.volume)} §${it.paragraph}${it.page?` · Bollingen p.${it.page}`:''}${prev&&prev.saved?` · saved ${esc(prev.saved)}`:''}</div>
  <div class="para" id="para">${it.sentences.map((s,i)=>`<span class="sn">${i+1}</span>${esc(s)} `).join('')}</div>
  <div class="q">Step 1. List every relation between two things that this paragraph states. <span class="hint">Blind: the graph's claims stay hidden until you press the button. One row each; the sentence number is the small figure in the text.</span></div>
  <div id="rows">${rows.map((r,i)=>`<div class="rowcard">
     <input class="w" placeholder="subject" value="${esc(r.subject)}" ${dis} oninput="rows[${i}].subject=this.value">
     <input class="w" placeholder="relation" value="${esc(r.relation)}" ${dis} oninput="rows[${i}].relation=this.value">
     <input class="w" placeholder="object" value="${esc(r.object)}" ${dis} oninput="rows[${i}].object=this.value">
     <select ${dis} onchange="rows[${i}].voice=this.value"><option value="">voice</option>${VOICES.map(([v,l])=>`<option value="${v}" ${r.voice===v?'selected':''}>${l}</option>`).join('')}</select>
     <input class="n" placeholder="sentence" inputmode="numeric" value="${esc(r.sentence)}" ${dis} oninput="rows[${i}].sentence=this.value">
     ${revealed?`<select onchange="rows[${i}].match=this.value">${opts(r)}</select>`:`<button onclick="rows.splice(${i},1);drawRecall()">remove</button>`}
   </div>`).join('')}</div>
  ${revealed?'':`<div class="btns"><button id="addrow" onclick="rows.push(blankRow());drawRecall()">+ add a relation</button></div>
    <label class="hint"><input type="checkbox" ${noRelation?'checked':''} onchange="noRelation=this.checked"> this paragraph states no relation between two things</label>
    <div class="btns stack"><button onclick="reveal()">Done listing: show the graph's claims</button></div>`}
  ${revealed?`<div class="q">Step 2. The graph's claims on this paragraph at ${esc(S.release)} <span class="hint">Match each of your rows above, then judge each claim below.</span></div>
   ${gc.length?gc.map((g,i)=>`<div class="gc"><span class="key" style="display:inline">G${i+1}</span> <span class="t">${esc(g.subject)} <span class="rel">${esc(g.relation)}</span> ${esc(g.object)}</span><br><i>${esc(g.quote)}</i>
     <div class="btns grid3">${['supported','partly','not-supported'].map(v=>`<button class="${gans['G'+(i+1)]===v?'sel':''}" onclick="gans['G${i+1}']='${v}';drawRecall()">${v.replace('-',' ')}</button>`).join('')}</div></div>`).join('')
     :'<p class="hint">The graph has no claim on this paragraph.</p>'}
   <div class="q">Notes</div><textarea id="notes" rows="2" placeholder="${NOTE_PH}" oninput="recNotes=this.value">${esc(recNotes)}</textarea>`:''}`;
}
function cleanRows(){return rows.filter(r=>r.subject.trim()||r.relation.trim()||r.object.trim());}
function reveal(){
  const rs=cleanRows();
  if(!rs.length && !noRelation){alert('List at least one relation, or tick "states no relation".');return;}
  const bad=rs.find(r=>!r.subject.trim()||!r.relation.trim()||!r.object.trim()||!r.voice||!String(r.sentence).trim());
  if(bad){alert('Each row needs subject, relation, object, voice and sentence number.');return;}
  rows=rs; blindSnapshot=JSON.parse(JSON.stringify(rs)); revealAt=Math.round((Date.now()-t0)/1000); revealed=true; drawRecall();
}
function saveRecall(){
  if(rows.some(r=>!r.match)){alert('Match every row: a graph claim, missing, or withdrawn.');return;}
  if(IT.graph_claims.some((g,i)=>!gans['G'+(i+1)])){alert('Judge every graph claim.');return;}
  post({no_relation:noRelation,blind_list:blindSnapshot,listed:rows,graph_judgements:gans,
        graph_claim_ids:IT.graph_claims.map(g=>g.claim_id),revealed_at_seconds:revealAt,notes:recNotes.trim()});
}

/* ---------- tab W: the Wikidata spot check (no reading of the registration note) ---------- */
let wd=null;
function renderWikidata(){
  const it=IT, prev=it.record||{};
  wd=prev.verdict||null;
  const node=it.concept_url?`<a href="${esc(it.concept_url)}" target="_blank" rel="noopener">concept page ↗</a>`:'no concept page';
  document.getElementById('app').innerHTML=`
  <div class="check">A separate check of the graph's links to Wikidata. It is not part of the registered readings A to D.</div>
  <div class="q">Graph node</div>
  <div class="edge">${esc(it.label)}</div>
  <div class="meta">item ${it.item} · ${esc(it.node_kind)} · ${esc(it.key)} · ${node}${prev.saved?` · saved ${esc(prev.saved)}`:''}</div>
  <div class="q">Wikidata item</div>
  <div class="gc wd"><span class="t">${esc(it.wikidata_label||'(no English label)')}</span> <span class="key" style="display:inline">${esc(it.qid)}</span>
    <div class="desc">${esc(it.wikidata_description||'(no description)')}</div>
    <a href="${esc(it.wikidata_url)}" target="_blank" rel="noopener">Open ${esc(it.qid)} on Wikidata ↗</a></div>
  <div class="q">Is the link right? <span class="hint">Right when the Wikidata item names the same thing as the graph node. A note is required for Wrong.</span> <span class="key">r x</span></div>
  <div class="btns big" id="wdbtns"></div>
  <div class="q">Notes</div><textarea id="notes" rows="2" placeholder="Why it is wrong, or the right Q-id if you know it.">${esc(prev.notes||'')}</textarea>`;
  drawWd();
  document.getElementById('save').onclick=saveWikidata;
}
function drawWd(){
  document.getElementById('wdbtns').innerHTML=[['right','Right','r'],['wrong','Wrong','x']].map(([v,l,k])=>
    `<button class="${wd===v?'sel':''}" onclick="pickWd('${v}')"><span class="key">${k}</span> ${l}</button>`).join('');
}
function pickWd(v){ wd=v; drawWd(); }
function saveWikidata(){
  if(!wd){alert('Answer Right or Wrong.');return;}
  const notes=document.getElementById('notes').value.trim();
  if(wd==='wrong'&&!notes){alert('Wrong needs a note.');document.getElementById('notes').focus();return;}
  post({verdict:wd,notes});
}

/* ---------- tab R: is the claim right as it stands? (no reading of the registration note) ---------- */
/* Keep the claim = ruling overrule (with a reason for the audit note); Drop the claim = ruling uphold,
   change drop-reference; Fix the claim = ruling uphold, with the correction and its detail. */
let au={};
const AU_KINDS=[['correct-claim-type','Claim type'],['correct-relation-or-object','Relation or object'],['correct-quote','Quote']];
const AU_CHOICES=[['keep','Keep the claim','k'],['drop','Drop the claim','d'],['fix','Fix the claim','f']];
const NO_FIX='The auditor suggests no specific fix.';
function renderAudit(){
  const it=IT, p=it.record||{};
  const choice=p.ruling==='overrule'?'keep':p.ruling==='uphold'?(p.change==='drop-reference'?'drop':'fix'):null;
  const sug=it.fix?it.fix.options[0].detail:'';
  au={choice,
      reason:choice==='keep'?(p.reason||''):(it.keep_default||''),
      note:choice==='drop'?(p.detail||''):'',
      change:choice==='fix'?p.change:(it.fix?it.fix.change:null),
      detail:choice==='fix'?(p.detail||''):sug};
  document.getElementById('app').innerHTML=`
  <div class="check">A ruling on the findings of the Gemini audit of 26 November 2026 (xv-unstamped-103). It is not part of the registered readings A to D, and nothing is applied to the graph until Damian gives the go.</div>
  ${it.claims.map(claimLine).join('')}
  <div class="meta">item ${it.item} · CW ${esc(it.volume)} §${it.paragraph}${it.page?` · Bollingen p.${it.page}`:''} · claim type ${esc(it.claim_type)} · confidence ${esc(it.confidence)} · ${esc(it.claim_id)}${p.saved?` · saved ${esc(p.saved)}`:''}</div>
  <div class="obj">${esc(it.objection_line||it.objection)}
    <div class="more">${esc(it.finding_label)}: ${esc(it.objection)}</div>${it.finding_kind==='quote-punctuation'&&it.quote_test==='pass'&&it.precedent?`<div class="prec">${esc(it.precedent)}</div>`:''}</div>
  <blockquote id="quote">${esc(it.quote)}</blockquote>
  <div class="para" id="para">${hl(it.paragraph_text,it.quote)}</div>
  <div class="q">Is the claim right as it stands? <span class="key">k d f</span></div>
  <ul class="eff" id="aueff"></ul>
  <div class="fine">Nothing is applied until you give the go.</div>
  <div class="btns three" id="aubtns"></div>
  <div class="fine">For the record: Keep overrules the auditor's finding; Drop and Fix uphold it.</div>
  <div id="aumore"></div>`;
  drawAu();
  document.getElementById('save').onclick=saveAudit;
}
function fixLine(){
  const it=IT, f=it.fix;
  if(!f) return au.detail.trim()?'The change is what you write below.':`${NO_FIX} You say what changes.`;
  const o=f.options.find(x=>x.detail===au.detail.trim());
  if(!o) return 'The change is what you write below.';
  let line=`The ${f.field} changes from ${f.from} to ${o.to}.`;
  if((f.field==='relation'||f.field==='object')&&it.edge_references>1){
    const c=it.claims[0], rel=f.field==='relation'?o.to:c.relation, obj=f.field==='object'?o.to:c.object, k=it.edge_references-1;
    line+=` The reference moves to the claim ${c.subject} ${rel} ${obj}; ${k>1?`the other ${k} references stay`:'the other reference stays'} here.`;
  }
  return line;
}
function dropLine(){
  const k=IT.edge_references-1;
  return 'The reference is removed from the claim.'+(k>1?` The claim keeps its other ${k} references.`:k===1?' The claim keeps its other reference.':' It is the claim\'s only reference, so the claim would be left with none.');
}
function drawAuEffects(){
  const rows=[['keep','Keep','Nothing changes in the graph; the reference gets the audit note.'],['drop','Drop',dropLine()],['fix','Fix',fixLine()]];
  document.getElementById('aueff').innerHTML=rows.map(([v,l,t])=>`<li class="${au.choice===v?'on':''}"><b>${l}:</b> ${esc(t)}</li>`).join('');
}
function drawAu(){
  const it=IT;
  document.getElementById('aubtns').innerHTML=AU_CHOICES.map(([v,l,k])=>
    `<button class="${au.choice===v?'sel':''}" onclick="pickAu('${v}')"><span class="key">${k}</span> ${l}</button>`).join('');
  drawAuEffects();
  const m=document.getElementById('aumore');
  if(au.choice==='keep') m.innerHTML=`
    <div class="q">Reason for the audit note <span class="hint">${it.keep_default?'filled in; change it if you like':'optional'}</span></div>
    <textarea id="aureason" rows="3" placeholder="Why the claim stands. No text copied from the paragraph: this record is committed." oninput="au.reason=this.value">${esc(au.reason)}</textarea>`;
  else if(au.choice==='drop') m.innerHTML=`
    <div class="q">Note <span class="hint">optional</span></div>
    <textarea id="aunote" rows="2" placeholder="No text copied from the paragraph: this record is committed." oninput="au.note=this.value">${esc(au.note)}</textarea>`;
  else if(au.choice==='fix'){
    const f=it.fix;
    m.innerHTML=`
    <div class="q">The fix <span class="hint">${f?'the auditor\'s suggestion, ready to accept':''}</span></div>
    ${f?`<div class="opts">${f.options.map((o,i)=>`<button class="${au.detail.trim()===o.detail?'sel':''}" data-d="${i}" onclick="pickFix(${i})">${esc(o.to)}</button>`).join('')}</div>
         ${f.note?`<div class="fine">${esc(f.note)}</div>`:''}`:`<div class="obj">${NO_FIX}</div>`}
    <div class="q">What the fix corrects</div>
    <div class="btns grid3">${AU_KINDS.map(([v,l])=>`<button class="${au.change===v?'sel':''}" onclick="au.change='${v}';drawAu()">${esc(l)}</button>`).join('')}</div>
    <div class="q">Corrected value or detail <span class="hint">${f?'type only if you want something else':'required'}</span></div>
    <textarea id="audetail" rows="2" placeholder="The new claim type, relation or object, or what to change in the quote. Say which words to add or cut rather than copying paragraph text: this record is committed." oninput="au.detail=this.value;fixTyped()">${esc(au.detail)}</textarea>`;
  } else m.innerHTML='';
}
function pickAu(v){ au.choice=v; drawAu(); }
function pickFix(i){ const f=IT.fix; au.detail=f.options[i].detail; au.change=f.change; drawAu(); }
function fixTyped(){
  drawAuEffects();
  document.querySelectorAll('.opts button').forEach(b=>b.classList.toggle('sel',IT.fix.options[+b.dataset.d].detail===au.detail.trim()));
}
function saveAudit(){
  if(!au.choice){alert('Keep, Drop or Fix the claim.');return;}
  if(au.choice==='keep'){
    const r=au.reason.trim();
    if(!r&&IT.keep_default){alert('Keep needs a reason for the audit note.');document.getElementById('aureason').focus();return;}
    post({ruling:'overrule',reason:r});
  } else if(au.choice==='drop'){
    post({ruling:'uphold',change:'drop-reference',detail:au.note.trim()});
  } else {
    if(!au.change){alert('Say what the fix corrects.');return;}
    if(!au.detail.trim()){alert('A fix needs the corrected value or detail.');document.getElementById('audetail').focus();return;}
    post({ruling:'uphold',change:au.change,detail:au.detail.trim()});
  }
}

/* ---------- keys, desktop ---------- */
document.addEventListener('keydown',e=>{
  if(['TEXTAREA','INPUT','SELECT'].includes(e.target.tagName)||!IT) return;
  if(e.key==='b'){go(-1);return;}
  if(IT.kind==='recall') return;
  if(IT.kind==='wikidata'){
    if(e.key==='r') pickWd('right'); else if(e.key==='x') pickWd('wrong');
    else if(e.key==='Enter'){e.preventDefault(); saveWikidata();}
    return;
  }
  if(IT.kind==='audit'){
    if(e.key==='k') pickAu('keep'); else if(e.key==='d') pickAu('drop'); else if(e.key==='f') pickAu('fix');
    else if(e.key==='Enter'){e.preventDefault(); saveAudit();}
    return;
  }
  for(const q of questions()) for(const [v,,k] of q.options) if(k&&e.key===k){pick(q.key,v);return;}
  if(e.key==='Enter'){e.preventDefault(); saveClaim();}
  if(e.key==='c'){const b=document.getElementById('cpq'); if(b) b.click();}
});
const R=document.getElementById('reader'); R.value=reader;
R.addEventListener('change',()=>setReader(R.value));
load(false);
</script></body></html>"""


class ReusableServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def load_samples(d):
    out = {m: json.load(open(os.path.join(d, f))) for m, f in SAMPLES.items()}
    for m, f in CHECK_SAMPLES.items():  # a check's tab appears only when its sample is there
        if os.path.exists(os.path.join(d, f)):
            out[m] = json.load(open(os.path.join(d, f), encoding="utf-8"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-dir", help="run from an installed copy: samples, reading_text.json and records "
                                       "all live in this folder")
    ap.add_argument("--reader", default="author", help="the reader name the page starts with")
    ap.add_argument("--first", type=int, help="reading A shows only its first N items in reading order")
    ap.add_argument("--port", type=int, default=8792)
    ap.add_argument("--export-bundle", metavar="PATH",
                    help="write the paragraph text and claims the samples need to PATH and exit (repo only)")
    args = ap.parse_args(argv)
    if not valid_reader(args.reader):
        raise SystemExit("reader: lowercase letters, digits and hyphens, not ending in -reread")
    if args.data_dir:
        d = os.path.abspath(os.path.expanduser(args.data_dir))
        samples = load_samples(d)
        bundle = json.load(open(os.path.join(d, BUNDLE), encoding="utf-8"))
        records_dir = d
    else:
        records_dir = os.path.join(ROOT, "pipeline", "review")
        samples = load_samples(records_dir)
        bundle = build_bundle(samples)
    if args.export_bundle:
        if args.data_dir:
            raise SystemExit("--export-bundle reads the repo's local records; run it without --data-dir")
        tmp = args.export_bundle + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(bundle, f, ensure_ascii=False)
        os.chmod(tmp, 0o600)
        os.replace(tmp, args.export_bundle)
        print(f"wrote {args.export_bundle}: {len(bundle['paragraphs'])} paragraphs, "
              f"{len(bundle['stage_claims'])} reading C claims, {len(bundle.get('audit_quotes', {}))} tab R quotes")
        return
    app = App(samples, bundle, records_dir, first=args.first)
    try:
        srv = ReusableServer(("127.0.0.1", args.port), make_handler(app, args.reader))
    except OSError:
        raise SystemExit(f"Port {args.port} is busy. Pass --port, or free it: lsof -ti :{args.port} | xargs kill")
    checks = "".join(f", check {t} {app.scope[t]}" for t in app.readings if t not in READINGS)
    print(f"readings A {app.scope['A']}, B {app.scope['B']}, C {app.scope['C']}, D {app.scope['D']} items{checks} "
          f"-> http://127.0.0.1:{args.port}  (records: {records_dir}; local only)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
