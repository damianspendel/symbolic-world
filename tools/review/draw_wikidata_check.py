#!/usr/bin/env python3
"""Draw the Wikidata spot check: 38 links for tab W of the reading app.

  python3 tools/review/draw_wikidata_check.py           # writes the sample if it is not drawn yet
  python3 tools/review/draw_wikidata_check.py --check   # redraws in memory and compares with the file

This is a separate check of tools/linking/wikidata_links.json, outside the
registration note: none of readings A to D and none of their measures. The
registered draws stay in tools/review/draw_samples.py, untouched.

The sample, in this order:

  part b  the 8 links accepted on thin evidence, in file order
  part c  30 of the other links, random.Random(20261113).sample(...)

numbered 1 to 38. Each item carries the link's kind (figure, author or text),
its key, the node's label (the seed.json label at the links' graph release for a
figure, the string itself for an author or a text), the Q-id, the Wikidata label
and description, the Wikidata URL and, for a figure, the public concept page.
The header records the links file's sha256 and the seed. No corpus text.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import json
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from draw_samples import TAG, load_tagged_seed  # noqa: E402  (seed.json at v2.4.0, sha256 pinned)

LINKS = os.path.join(ROOT, "tools", "linking", "wikidata_links.json")
OUT = os.path.join(ROOT, "pipeline", "review", "v3_wikidata_check_sample.json")
SEED = 20261113
N_SAMPLED = 30
THIN = {"christ", "aion", "faust", "brunhilde", "Kabbala denudata", "Lambspringk", "Hoghelande",
        "Rosarium philosophorum"}
SITE = "https://symbolicworld.observer"


def draw(raw: bytes, graph: dict) -> dict:
    doc = json.loads(raw)
    if doc.get("graph_release") != TAG:
        sys.exit(f"wikidata_links.json names graph release {doc.get('graph_release')}, expected {TAG}")
    links = doc["links"]
    part_b = [l for l in links if l["key"] in THIN]
    if len(part_b) != len(THIN):
        sys.exit(f"{len(part_b)} thin accepts in the links file, expected {len(THIN)}")
    part_c = random.Random(SEED).sample([l for l in links if l["key"] not in THIN], N_SAMPLED)
    labels = {n["id"]: n["label"] for n in graph["nodes"]}
    items = []
    for n, (part, l) in enumerate([("b", l) for l in part_b] + [("c", l) for l in part_c], start=1):
        if l["kind"] == "figure":
            if l["key"] not in labels:
                sys.exit(f"figure {l['key']} is not a node of seed.json at {TAG}")
            label = labels[l["key"]]
        else:
            label = l["key"]
        it = {"item": n, "part": part, "kind": l["kind"], "key": l["key"], "label": label, "qid": l["qid"],
              "wikidata_label": l.get("wikidata_label"), "wikidata_description": l.get("wikidata_description"),
              "wikidata_url": f"https://www.wikidata.org/wiki/{l['qid']}"}
        if l["kind"] == "figure":
            it["concept_url"] = f"{SITE}/concept-{l['key']}"
        items.append(it)
    return {
        "_about": "Tab W of tools/review/server.py: a spot check of 38 links from the graph to Wikidata. "
                  "A separate check, outside the registration note for the v3.0.0 readings: no measure of "
                  "readings A to D depends on it. Drawn by tools/review/draw_wikidata_check.py.",
        "check": "wikidata",
        "registered": False,
        "source": "tools/linking/wikidata_links.json",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "graph_release": TAG,
        "seed": SEED,
        "design": {"b": f"the {len(part_b)} links accepted on thin evidence, in file order: {sorted(THIN)}",
                   "c": f"random.Random({SEED}).sample(the other {len(links) - len(part_b)} links, {N_SAMPLED})"},
        "question": "Is the link right: does the Wikidata item name the same thing as the graph node? "
                    "A note is required when the answer is Wrong.",
        "n": len(items),
        "items": items,
    }


def build(raw: bytes | None = None) -> dict:
    graph, _ = load_tagged_seed()
    if raw is None:
        with open(LINKS, "rb") as f:
            raw = f.read()
    return draw(raw, graph)


def links_as_drawn(want: str) -> bytes:
    """The links file as it stood when the sample was drawn: the working file if its
    sha256 is the one the sample records, else the committed version that has it.
    The file grew after the draw (Damian's decisions of 2026-11-26
    added three links and a no_link list); the sample stays the draw it was."""
    rel = os.path.relpath(LINKS, ROOT)
    if not os.path.exists(LINKS):
        sys.exit(f"{rel} is not in this checkout")
    with open(LINKS, "rb") as f:
        raw = f.read()
    if hashlib.sha256(raw).hexdigest() == want:
        return raw
    revs = subprocess.run(["git", "log", "--format=%H", "--", rel], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout.split()
    for rev in revs:
        old = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
        if hashlib.sha256(old).hexdigest() == want:
            return old
    sys.exit(f"no version of {rel} has the sample's sha256 {want}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="redraw in memory and compare with the file on disk")
    args = ap.parse_args(argv)
    if args.check:
        on_disk = json.load(open(OUT, encoding="utf-8"))
        # redraw from the links file as it stood at the draw, not as it stands now
        sample = build(links_as_drawn(on_disk["source_sha256"]))
        if on_disk != sample:
            sys.exit(f"{os.path.relpath(OUT, ROOT)} differs from a fresh draw")
        print(f"{os.path.relpath(OUT, ROOT)}: reproduces ({sample['n']} items)")
        return
    sample = build()
    if os.path.exists(OUT):
        sys.exit(f"{os.path.relpath(OUT, ROOT)} exists; it is drawn once. Use --check to compare.")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(sample, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {sample['n']} items")


if __name__ == "__main__":
    main()
