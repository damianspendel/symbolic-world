#!/usr/bin/env python3
"""Build the sample for tab R of the reading app: the nine findings of audit xv-unstamped-103.

  python3 tools/review/draw_audit_rulings.py           # writes the sample if it is not built yet
  python3 tools/review/draw_audit_rulings.py --check   # rebuilds in memory and compares with the file

The Gemini cross-vendor audit of 2026-11-26 (xv-unstamped-103)
read the 103 references that carried no crossvendor_checked stamp: 94 passed and
were stamped, 9 were held for Damian's ruling. Tab R shows those nine, one at a
time, for Uphold or Overrule. It is outside the registration note: none of
readings A to D and none of their measures.

The audit record is local and gitignored:
pipeline/work/xv-unstamped-103/xv-unstamped-103_crossvendor.json. The sample takes
from it, for each finding, the reference's locator only (edge index and reference
index in seed.json, subject, relation, object, volume, paragraph), checks it
against seed.json, and adds the RDF claim id (tools/query/export_rdf.claim_ids),
the pipeline's claim type and confidence, the kind of finding, and the auditor's
objection restated in plain words below (OBJECTIONS). It also runs the graph's
own letter-token quote test (tests/test_graph.py, words() and quote_matches) on
each quote and records the result.

The sample holds no quote, no paragraph text and none of the auditor's own
wording: the server reads the quote and the paragraph from seed.json and
data/paragraphs.jsonl when it starts, or from the installed copy's bundle.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "query"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from export_rdf import claim_ids  # noqa: E402  (the RDF's own claim ids)
from test_graph import quote_matches, words  # noqa: E402  (the graph's own quote test)

AUDIT = "xv-unstamped-103"
AUDIT_COMMIT = "51563a46"
AUDIT_FILE = os.path.join("pipeline", "work", AUDIT, f"{AUDIT}_crossvendor.json")
SEED = os.path.join(ROOT, "seed.json")
CORPUS = os.path.join(ROOT, "data", "paragraphs.jsonl")
OUT = os.path.join(ROOT, "pipeline", "review", "v3_audit_rulings_sample.json")

KINDS = {"quote-punctuation": "Quote punctuation", "relation-or-referent": "Relation or referent",
         "claim-type": "Claim type"}
PUNCTUATION_PRECEDENT = ("The quote passes the graph's letter-token quote test (tests/test_graph.py), which "
                         "ignores quote marks and footnote digits. In the xv-trilogy-july audit Damian overruled "
                         "findings of this kind with an audit note.")

# (subject, relation, object, volume, paragraph) -> (kind, the auditor's objection in plain words).
# Restated from the audit's reasons without quoting them or the paragraph.
OBJECTIONS = {
    ("the-self", "is", "wholeness", "9i", 278): (
        "quote-punctuation",
        "An ellipsis stands where the paragraph has a quotation mark before one word."),
    ("great-mother", "presides-over", "rebirth", "5", 577): (
        "relation-or-referent",
        "The paragraph only relates the place of rebirth to the mother figure. It does not say she presides "
        "over it."),
    ("trickster", "forerunner-of", "christ", "9i", 472): (
        "relation-or-referent",
        "The paragraph names a saviour figure in general. Naming Christ in particular claims more than the "
        "text does."),
    ("christ", "undergoes", "rebirth", "9i", 93): (
        "quote-punctuation",
        "The quote drops the quotation marks around one word."),
    ("coniunctio", "amplified-by", "sol", "16", 451): (
        "quote-punctuation",
        "The quote drops quotation marks and a footnote number without an ellipsis."),
    ("coniunctio", "amplified-by", "luna", "16", 451): (
        "quote-punctuation",
        "The quote drops quotation marks and a footnote number without an ellipsis: the same objection as "
        "on the sol reference, on the same paragraph."),
    ("the-hero", "delivered-from", "great-mother", "5", 553): (
        "relation-or-referent",
        "The paragraph has the son freeing himself by his own act, while the relation has something else "
        "freeing him."),
    ("the-hero", "undergoes", "the-sacrifice", "5", 461): (
        "relation-or-referent",
        "The paragraph describes the sacrifice as left undone, the hero being unprepared for it. That "
        "contradicts the claim."),
    ("sophia-wisdom", "is", "psychopomp", "11", 613): (
        "claim-type",
        "The quoted words are Jung's own summary and his own term, not the source's words. On that reading "
        "the claim type would be jung-asserts. The xv-trilogy-july corrections of this kind went to "
        "jung-reports-parallel with the source kept, so check which of the two fits."),
}

CHANGES = {"drop-reference": "Drop the reference", "correct-claim-type": "Correct the claim type",
           "correct-relation-or-object": "Correct the relation or object", "correct-quote": "Correct the quote"}


def quote_test(quote: str, paragraph_text: str) -> str:
    """'pass' when the quote passes tests/test_graph.py's quote checks, else the failure."""
    frags = [words(f) for f in re.split(r"\.\.\.|…", quote) if words(f)]
    if not frags:
        return "empty quote"
    return quote_matches(frags, words(paragraph_text)) or "pass"


def build(audit_raw: bytes, seed_raw: bytes, corpus_path: str = CORPUS) -> dict:
    audit = json.loads(audit_raw)
    seed = json.loads(seed_raw)
    held = [v for v in audit["results"] if v["verdict"] != "PASS"]
    keys = {(v["subject"], v["relation"], v["object"], str(v["volume"]), int(v["paragraph"])) for v in held}
    if keys != set(OBJECTIONS) or len(held) != len(OBJECTIONS):
        sys.exit(f"the audit holds {len(held)} findings that do not match the nine this script restates")
    need = {(str(v["volume"]), int(v["paragraph"])) for v in held}
    paragraphs = {}
    with open(corpus_path, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            k = (str(p["volume"]), int(p["paragraph"]))
            if k in need:
                paragraphs[k] = p["text"]
    items = []
    for n, v in enumerate(sorted(held, key=lambda x: x["n"]), start=1):
        e = seed["edges"][v["edge"]]
        r = e["references"][v["ref"]]
        loc = (e["subject"], e["relation"], e["object"], str(r["volume"]), int(r["paragraph"]))
        if loc != (v["subject"], v["relation"], v["object"], str(v["volume"]), int(v["paragraph"])):
            sys.exit(f"audit item {v['n']}: seed.json edge {v['edge']} reference {v['ref']} is another claim now")
        if (r.get("claim_type"), r.get("confidence")) != (v["claim_type"], v["confidence"]):
            sys.exit(f"audit item {v['n']}: the labels in seed.json differ from the ones the audit read")
        kind, objection = OBJECTIONS[loc]
        it = {"item": n, "audit_n": v["n"], "edge_index": v["edge"], "ref_index": v["ref"],
              "claim_id": claim_ids(e)[v["ref"]][1],
              "subject": loc[0], "relation": loc[1], "object": loc[2], "volume": loc[3], "paragraph": loc[4],
              "claim_type": r.get("claim_type"), "confidence": r.get("confidence"),
              "finding_kind": kind, "finding_label": KINDS[kind], "objection": objection,
              "quote_test": quote_test(r.get("quote", ""), paragraphs[loc[3], loc[4]])}
        if kind == "quote-punctuation":
            if it["quote_test"] != "pass":
                sys.exit(f"audit item {v['n']}: the quote fails the graph's quote test ({it['quote_test']})")
            it["precedent"] = PUNCTUATION_PRECEDENT
        items.append(it)
    return {
        "_about": "Tab R of tools/review/server.py: Damian's ruling on the nine findings of the Gemini audit "
                  f"{AUDIT} (2026-11-26). A ruling, outside the registration "
                  "note for the v3.0.0 readings: no question, sample or measure of readings A to D depends on "
                  "it. Built by tools/review/draw_audit_rulings.py. No quote and no paragraph text: the server "
                  "reads both from seed.json and data/paragraphs.jsonl, or from the installed copy's bundle.",
        "check": "audit_rulings",
        "registered": False,
        "audit": AUDIT,
        "audit_commit": AUDIT_COMMIT,
        "audit_date": audit["date"],
        "auditor_model": audit["model"],
        "audit_summary": audit["summary"],
        "audit_file": AUDIT_FILE,
        "audit_sha256": hashlib.sha256(audit_raw).hexdigest(),
        "seed_sha256": hashlib.sha256(seed_raw).hexdigest(),
        "quote_test": "tests/test_graph.py: words() and quote_matches(), as the graph's integrity test runs them",
        "question": "Uphold the finding, and say what changes, or overrule it, with a reason for the audit note.",
        "changes": CHANGES,
        "applies_nothing": "The rulings are applied to seed.json in a later step, on Damian's go.",
        "n": len(items),
        "items": items,
    }


def read_inputs():
    with open(os.path.join(ROOT, AUDIT_FILE), "rb") as f:
        audit_raw = f.read()
    with open(SEED, "rb") as f:
        seed_raw = f.read()
    return audit_raw, seed_raw


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with the file on disk")
    args = ap.parse_args(argv)
    sample = build(*read_inputs())
    if args.check:
        on_disk = json.load(open(OUT, encoding="utf-8"))
        if on_disk != sample:
            sys.exit(f"{os.path.relpath(OUT, ROOT)} differs from a fresh build")
        print(f"{os.path.relpath(OUT, ROOT)}: reproduces ({sample['n']} items)")
        return
    if os.path.exists(OUT):
        sys.exit(f"{os.path.relpath(OUT, ROOT)} exists; it is built once. Use --check to compare.")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sample, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {sample['n']} items")


if __name__ == "__main__":
    main()
