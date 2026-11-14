#!/usr/bin/env python3
"""Per-volume letter-token totals of the local corpus, the denominators of the
quoted share (tools/findings/quote_share_report.py).

  python3 tools/findings/corpus_token_counts.py           # rewrite the JSON
  python3 tools/findings/corpus_token_counts.py --check   # recompute, compare, exit 1 on drift

Reads data/paragraphs.jsonl, which is local-only and never committed, and
writes tools/findings/corpus_token_counts.json, which is tracked. The file
holds counts only (paragraphs and letter tokens per volume), no corpus text,
so the quote-share gate runs in CI where the corpus is absent. Tokens are
counted with words() from tests/test_graph.py, the tokenizer the 25-word quote
cap and pipeline/mining/quote_share.py use.

Rewrite the file whenever the corpus gains a volume or is re-extracted, and
run --check before a release.
"""
import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from test_graph import words  # noqa: E402

CORPUS = os.path.join(ROOT, "data", "paragraphs.jsonl")
OUT = os.path.join(ROOT, "tools", "findings", "corpus_token_counts.json")


def volume_key(v):
    digits = "".join(c for c in v if c.isdigit())
    return (int(digits) if digits else 0, v)


def compute(path=CORPUS):
    vols = {}
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    for line in lines:
        p = json.loads(line)
        v = vols.setdefault(str(p["volume"]), {"paragraphs": 0, "letter_tokens": 0})
        v["paragraphs"] += 1
        v["letter_tokens"] += len(words(p["text"]))
    ordered = {k: vols[k] for k in sorted(vols, key=volume_key)}
    return {
        "about": "Letter tokens per volume of the local corpus, the denominators of the quoted share. "
                 "Counts only, no corpus text. Written and checked by tools/findings/corpus_token_counts.py.",
        "source": "data/paragraphs.jsonl (local-only, gitignored)",
        "tokenizer": "tests/test_graph.py words(): re.findall(r\"[a-z]+\", text.lower())",
        "volumes": ordered,
        "total_letter_tokens": sum(v["letter_tokens"] for v in ordered.values()),
    }


def load(path=OUT):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="recompute from the corpus and compare with the tracked file")
    args = ap.parse_args(argv)
    if not os.path.exists(CORPUS):
        print(f"corpus not found at {os.path.relpath(CORPUS, ROOT)}; it is local-only", file=sys.stderr)
        return 2
    fresh = compute()
    if args.check:
        if not os.path.exists(OUT):
            print("FAIL: tools/findings/corpus_token_counts.json is missing")
            return 1
        stored = load()
        if stored["volumes"] != fresh["volumes"]:
            for v in sorted(set(stored["volumes"]) | set(fresh["volumes"]), key=volume_key):
                a, b = stored["volumes"].get(v), fresh["volumes"].get(v)
                if a != b:
                    print(f"  CW {v}: file {a} != corpus {b}")
            print("FAIL: corpus_token_counts.json does not match the corpus; rerun without --check")
            return 1
        print(f"ok: corpus_token_counts.json matches the corpus "
              f"({len(fresh['volumes'])} volumes, {fresh['total_letter_tokens']} letter tokens)")
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(fresh, f, indent=1)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(fresh['volumes'])} volumes, "
          f"{fresh['total_letter_tokens']} letter tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main())
