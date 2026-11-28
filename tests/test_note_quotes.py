"""The notes the site shows beside a reference keep within the quote cap.

Since release decision 5 for v3.0.0 (28 Nov 2026) a reference's correction_note
shows beside its audit stamp on /record and the concept pages, and the atlas
panel shows it and the vocabulary_note too. A note may quote the paragraph, and
no quoted span in it may run past MAX_QUOTE_WORDS, counted as tests/test_graph.py
counts a quote. A quoted span is text between quotation marks that open after a
space, a bracket, a colon or the start, and close before a space or punctuation,
so an apostrophe inside a word is not taken for a quotation mark.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_graph import MAX_QUOTE_WORDS, words  # noqa: E402

SHOWN = ("correction_note", "vocabulary_note")
SPAN = re.compile(r"(?:(?<=\s)|(?<=^)|(?<=[(\[:]))(?:[“\"]([^”\"]+)[”\"]|[‘']([A-Za-z][^‘’']*?[A-Za-z.!?…,])[’'])"
                  r"(?=[\s,.;:)\]]|$)")


def quoted_spans(text):
    return [m.group(1) or m.group(2) for m in SPAN.finditer(text)]


def test_spans_are_found_and_counted():
    assert quoted_spans("it reads 'the self is wholeness', not more") == ["the self is wholeness"]
    assert quoted_spans('a "double" one') == ["double"]
    assert quoted_spans("Jung's own words, not a quote") == []


def test_no_shown_note_quotes_more_than_the_cap():
    seed = json.load(open(os.path.join(ROOT, "seed.json"), encoding="utf-8"))
    over = []
    for e in seed["edges"]:
        for r in e.get("references") or []:
            for field in SHOWN:
                for span in quoted_spans(r.get(field) or ""):
                    n = len(words(span))
                    if n > MAX_QUOTE_WORDS:
                        over.append(f"{e['subject']}|{e['relation']}|{e['object']} CW {r['volume']} "
                                    f"{r['paragraph']} {field}: {n} words")
    assert not over, "\n".join(over)
