#!/usr/bin/env python3
"""Build the sample for tab R of the reading app: the nine findings of audit xv-unstamped-103.

  python3 tools/review/draw_audit_rulings.py           # writes the sample if it is not built yet
  python3 tools/review/draw_audit_rulings.py --check   # rebuilds in memory and compares with the file

The Gemini cross-vendor audit of 2026-11-26 (xv-unstamped-103)
read the 103 references that carried no crossvendor_checked stamp: 94 passed and
were stamped, 9 were held for Damian's ruling. Tab R shows those nine, one at a
time, and asks from the claim's side: is the claim right as it stands? Keep the
claim (recorded as ruling overrule, with a reason for the audit note), Drop it
(uphold, drop-reference) or Fix it (uphold, with the correction). It is outside
the registration note: none of readings A to D and none of their measures.

The audit record is local and gitignored:
pipeline/work/xv-unstamped-103/xv-unstamped-103_crossvendor.json. The sample takes
from it, for each finding, the reference's locator only (edge index and reference
index in seed.json, subject, relation, object, volume, paragraph), checks it
against seed.json, and adds the RDF claim id (tools/query/export_rdf.claim_ids),
the pipeline's claim type and confidence, the kind of finding, and the auditor's
objection restated in plain words below (OBJECTIONS). For the three buttons it
adds the objection in one sentence that starts from the claim (OBJECTION_LINES),
the default reason for Keep (KEEP_DEFAULTS, empty where no honest default could be
written) and the fix the auditor's reason implies (FIXES, None where it implies
none), named in node ids, relations, claim types and punctuation only, and the
number of references on the claim, so the page can say what Drop leaves. It runs
the graph's own letter-token quote test (tests/test_graph.py, words() and
quote_matches) on each quote and records the result.

The sample was rebuilt once, on 2026-11-26, when tab R moved from Uphold or
Overrule to Keep, Drop or Fix, after Damian found the uphold and overrule choice
unclear. The rebuild added fields and
reworded the punctuation precedent; the locators, labels and objections did not
change, so a ruling saved before the rebuild still names the same reference.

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
import subprocess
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
                         "ignores quote marks and footnote digits. In the xv-trilogy-july audit Damian kept the "
                         "claims on findings of this kind, with an audit note.")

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

# The objection in one sentence, starting from the claim. Plain words, no quote or paragraph text.
OBJECTION_LINES = {
    ("the-self", "is", "wholeness", "9i", 278):
        "The auditor says the quote for 'the self is wholeness' is not verbatim: an ellipsis stands in for a "
        "quotation mark.",
    ("great-mother", "presides-over", "rebirth", "5", 577):
        "The auditor says the paragraph does not support 'presides over': it only relates the place of rebirth "
        "to the mother figure.",
    ("trickster", "forerunner-of", "christ", "9i", 472):
        "The auditor says the paragraph makes the trickster a forerunner of a saviour in general, not of Christ.",
    ("christ", "undergoes", "rebirth", "9i", 93):
        "The auditor says the quote for 'Christ undergoes rebirth' is not verbatim: it leaves out the quotation "
        "marks around one word.",
    ("coniunctio", "amplified-by", "sol", "16", 451):
        "The auditor says the quote for 'coniunctio amplified by sol' is not verbatim: it leaves out quotation "
        "marks and a footnote number without an ellipsis.",
    ("coniunctio", "amplified-by", "luna", "16", 451):
        "The auditor says the quote for 'coniunctio amplified by luna' is not verbatim: it leaves out quotation "
        "marks and a footnote number without an ellipsis.",
    ("the-hero", "delivered-from", "great-mother", "5", 553):
        "The auditor says the paragraph does not support 'delivered from': there the son frees himself.",
    ("the-hero", "undergoes", "the-sacrifice", "5", 461):
        "The auditor says the paragraph contradicts 'undergoes the sacrifice': there the sacrifice has not "
        "happened yet.",
    ("sophia-wisdom", "is", "psychopomp", "11", 613):
        "The auditor says the claim type jung-quotes-source is wrong here: the words are Jung's own summary, "
        "not the source's.",
}

# The reason "Keep the claim" fills in, editable. Empty where no honest one-line default could be
# written; there the reason is optional.
KEEP_PUNCTUATION = ("Punctuation only: the quote passes the graph's letter-token test, as ruled in the "
                    "xv-trilogy-july audit.")
KEEP_DEFAULTS = {
    ("the-self", "is", "wholeness", "9i", 278): KEEP_PUNCTUATION,
    ("great-mother", "presides-over", "rebirth", "5", 577):
        "The paragraph goes on to make the mother of death the keeper of the underworld's gate, and the "
        "claim's medium confidence already marks the step up to presides-over.",
    ("trickster", "forerunner-of", "christ", "9i", 472): "",  # the paragraph names only a saviour
    ("christ", "undergoes", "rebirth", "9i", 93): KEEP_PUNCTUATION,
    ("coniunctio", "amplified-by", "sol", "16", 451): KEEP_PUNCTUATION,
    ("coniunctio", "amplified-by", "luna", "16", 451): KEEP_PUNCTUATION,
    ("the-hero", "delivered-from", "great-mother", "5", 553):
        "The paragraph also calls his struggle a deliverance from the night of the Mothers, so delivered-from "
        "holds even though he frees himself.",
    ("the-hero", "undergoes", "the-sacrifice", "5", 461): "",  # the paragraph says it has not happened yet
    ("sophia-wisdom", "is", "psychopomp", "11", 613):
        "The sentence closes a run of quotations from the Wisdom of Solomon and carries its own footnote "
        "number, so it is a close paraphrase of that named source, which jung-quotes-source covers.",
}

# The fix the auditor's reason implies: the field, its value now, and the value(s) offered, the first
# being the suggestion. None where the reason implies no specific fix. Quote fixes are named in
# punctuation terms, never by the quote's words.
FIXES = {
    ("the-self", "is", "wholeness", "9i", 278): {
        "change": "correct-quote", "field": "quote punctuation",
        "from": "an ellipsis in place of the quotation mark before the last word",
        "to": ["quotation marks around the last word, no ellipsis"]},
    ("great-mother", "presides-over", "rebirth", "5", 577): {
        "change": "correct-relation-or-object", "field": "relation", "from": "presides-over",
        "to": ["relates-to", "associated-with"]},
    ("trickster", "forerunner-of", "christ", "9i", 472): {
        "change": "correct-relation-or-object", "field": "object", "from": "christ",
        "to": ["god-man", "messiah"],
        "note": "The graph has no node for the saviour; god-man and messiah are the nearest nodes it has."},
    ("christ", "undergoes", "rebirth", "9i", 93): {
        "change": "correct-quote", "field": "quote punctuation",
        "from": "an ellipsis in place of the quotation mark before the last word",
        "to": ["quotation marks around the last word, no second ellipsis"]},
    ("coniunctio", "amplified-by", "sol", "16", 451): {
        "change": "correct-quote", "field": "quote punctuation",
        "from": "no quotation marks and no ellipsis for the dropped footnote number",
        "to": ["quotation marks around the spoken words and an ellipsis for the footnote number"]},
    ("coniunctio", "amplified-by", "luna", "16", 451): {
        "change": "correct-quote", "field": "quote punctuation",
        "from": "no quotation marks and no ellipsis for the dropped footnote number",
        "to": ["quotation marks around the spoken words and an ellipsis for the footnote number"]},
    ("the-hero", "delivered-from", "great-mother", "5", 553): {
        "change": "correct-relation-or-object", "field": "relation", "from": "delivered-from",
        "to": ["separates-from", "escapes"]},
    ("the-hero", "undergoes", "the-sacrifice", "5", 461): None,
    ("sophia-wisdom", "is", "psychopomp", "11", 613): {
        "change": "correct-claim-type", "field": "claim type", "from": "jung-quotes-source",
        "to": ["jung-asserts", "jung-reports-parallel"],
        "note": "The xv-trilogy-july corrections of this kind went to jung-reports-parallel with the source kept."},
}
VOICES = ("jung-asserts", "jung-reports-parallel", "jung-quotes-source")
NO_FIX = "The auditor suggests no specific fix."
CHOICES = {
    "keep": {"label": "Keep the claim", "record": {"ruling": "overrule"},
             "effect": "Nothing changes in the graph; the reference gets the audit note."},
    "drop": {"label": "Drop the claim", "record": {"ruling": "uphold", "change": "drop-reference"},
             "effect": "The reference is removed from the claim."},
    "fix": {"label": "Fix the claim", "record": {"ruling": "uphold", "change": "the fix's correct-* change"},
            "effect": "<field> changes from <X> to <Y>."},
}


def fix_entry(fix, loc, current, node_ids):
    """The sample's form of a fix: each offered value with the detail the record takes."""
    if fix is None:
        return None
    field = fix["field"]
    if fix["from"] != current.get(field, fix["from"]):
        sys.exit(f"{loc}: the fix starts from {fix['from']}, the reference has {current[field]}")
    for v in fix["to"]:
        if field == "object" and v not in node_ids:
            sys.exit(f"{loc}: {v} is no node in seed.json")
        if field == "claim type" and v not in VOICES:
            sys.exit(f"{loc}: {v} is no claim type")
        if field == "relation" and not re.fullmatch(r"[a-z]+(-[a-z]+){0,2}", v):
            sys.exit(f"{loc}: {v} breaks the form rule")
    out = {"change": fix["change"], "field": field, "from": fix["from"],
           "options": [{"to": v, "detail": f"{field}: {fix['from']} → {v}"} for v in fix["to"]]}
    if fix.get("note"):
        out["note"] = fix["note"]
    return out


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
    if not (keys == set(OBJECTIONS) == set(OBJECTION_LINES) == set(KEEP_DEFAULTS) == set(FIXES)) \
            or len(held) != len(OBJECTIONS):
        sys.exit(f"the audit holds {len(held)} findings that do not match the nine this script restates")
    need = {(str(v["volume"]), int(v["paragraph"])) for v in held}
    paragraphs = {}
    with open(corpus_path, encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            k = (str(p["volume"]), int(p["paragraph"]))
            if k in need:
                paragraphs[k] = p["text"]
    node_ids = {nd["id"] for nd in seed["nodes"]}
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
              "quote_test": quote_test(r.get("quote", ""), paragraphs[loc[3], loc[4]]),
              "edge_references": len(e["references"]),
              "objection_line": OBJECTION_LINES[loc], "keep_default": KEEP_DEFAULTS[loc],
              "fix": fix_entry(FIXES[loc], loc, {"relation": loc[1], "object": loc[2],
                                                  "claim type": r.get("claim_type")}, node_ids)}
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
                  "reads both from seed.json and data/paragraphs.jsonl, or from the installed copy's bundle. Per item it also "
                  "holds the objection in one sentence, the default reason for Keep and the fix the auditor's "
                  "reason implies, named in node ids, relations, claim types and punctuation only.",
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
        "question": "Is the claim right as it stands?",
        "choices": CHOICES,
        "no_fix": NO_FIX,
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


def seed_as_drawn(want: str) -> bytes:
    """seed.json as the sample was drawn from it: the working file while its sha256
    is the one the sample records, otherwise seed.json at the audit commit. The
    rulings of 2026-11-26 changed the working seed (an edge split, two removed),
    so the edge and reference indices the audit recorded hold only in that copy."""
    _, raw = read_inputs()
    if hashlib.sha256(raw).hexdigest() == want:
        return raw
    raw = subprocess.run(["git", "show", f"{AUDIT_COMMIT}:seed.json"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    if hashlib.sha256(raw).hexdigest() != want:
        sys.exit(f"no seed.json with the sample's sha256 {want} (working copy or {AUDIT_COMMIT})")
    return raw


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with the file on disk")
    args = ap.parse_args(argv)
    if args.check:
        on_disk = json.load(open(OUT, encoding="utf-8"))
        # rebuild from the graph the sample was drawn from, not the graph as it stands now
        sample = build(read_inputs()[0], seed_as_drawn(on_disk["seed_sha256"]))
        if on_disk != sample:
            sys.exit(f"{os.path.relpath(OUT, ROOT)} differs from a fresh build")
        print(f"{os.path.relpath(OUT, ROOT)}: reproduces ({sample['n']} items)")
        return
    sample = build(*read_inputs())
    if os.path.exists(OUT):
        sys.exit(f"{os.path.relpath(OUT, ROOT)} exists; it is built once. Use --check to compare.")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sample, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {sample['n']} items")


if __name__ == "__main__":
    main()
