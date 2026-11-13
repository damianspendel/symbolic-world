#!/usr/bin/env python3
"""Draw the v3.0.0 reading samples.

  python3 tools/review/draw_samples.py            # writes any sample file not yet drawn
  python3 tools/review/draw_samples.py --check    # redraws in memory, compares all three

The graph is read from the tag (`git show v2.4.0:seed.json`), never from the
working tree, and the draw refuses to run if its sha256 differs from PINNED_SHA.
So the samples stay valid while the build and the rulings move seed.json on.

Two samples (backlog v3.0.0, items 5 and 6):

  references  100 references, stratified by volume x voice: one per non-empty
              cell, the rest proportional (largest remainder). Each item carries
              its cell weight, and estimates are weighted by it. Read in tools/review/server.py --mode refs.
  recall      40 paragraphs from every extracted paragraph (all were mined),
              stratified by volume, proportional. Each item carries the graph's
              claims on that paragraph as they stood at v2.4.0, shown to the
              reader only after the blind listing step. Read in --mode recall.

A third sample, `stages` (reading C), comes from tools/findings/stage_items.json
rather than from seed.json:

  stages      110 proposals from the windowed and second-pass generations, in
              five groups by what the pipeline did with them: rejected by the
              gate, dropped after an audit finding, kept despite a finding,
              corrected by the gate (node or relation; voice or confidence),
              and controls the gate and the audit both passed. The group stays
              hidden from the reader. Read in --mode stages.

The sample files hold ids, published quotes and locators only. No paragraph
text: the server reads that from data/paragraphs.jsonl at serve time, and it
never leaves this machine. The stages sample holds no quote or triple at all:
most of its proposals were never published, so the server reads them from the
local pipeline/work records.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import random
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "query"))
from export_rdf import claim_ids  # noqa: E402  (the RDF's own claim ids)

TAG = "v2.4.0"
PINNED_SHA = "42ab7afdd4b88d29f355758dd61d4b547e4dc6365fd1dd95ef027b3f29ac6903"
SEED = 20261113          # the date the samples were specified; recorded, never changed
N_REFERENCES = 100
N_PARAGRAPHS = 40
OUT_DIR = os.path.join(ROOT, "pipeline", "review")
REF_OUT = os.path.join(OUT_DIR, "v3_reference_sample.json")
RECALL_OUT = os.path.join(OUT_DIR, "v3_recall_sample.json")
CORPUS = os.path.join(ROOT, "data", "paragraphs.jsonl")
JULY_SAMPLE = os.path.join(ROOT, "pipeline", "gold_sample_50.json")
STAGES_OUT = os.path.join(OUT_DIR, "v3_stages_sample.json")
STAGE_ITEMS = os.path.join(ROOT, "tools", "findings", "stage_items.json")

# Reading C (approved by Damian, 2026-11-13). Groups are disjoint: a proposal goes
# to the first group whose rule it meets, in this order.
STAGE_GENERATIONS = ("windowed", "trilogy-second-pass")
NODE_OR_RELATION = {"subject", "relation", "object"}
VOICE_OR_CONFIDENCE = {"claim_type", "confidence"}
AUDIT_DROPS = ("dropped-by-fixed-rule", "dropped-substantive", "dropped-unlisted")
STAGE_GROUPS = [
    # (group, drawn, rule)
    ("gate-rejected", 20, "gate FALSE"),
    ("corrected-node-relation", 15, "gate CORRECTED, the correction changes subject, relation or object"),
    ("audit-dropped", 20, "audit FINDING, then dropped (fixed rule, substantive, or on no list); "
                          "drawn in proportion to the three labels"),
    ("kept-despite-finding", 20, "audit FINDING, then kept with the finding overruled"),
    ("corrected-voice-confidence", 15, "gate CORRECTED, the correction changes claim type or confidence only"),
    ("control", 20, "gate TRUE, audit PASS, merged"),
]

VOLUME_ORDER = ["5", "6", "7", "8", "9i", "9ii", "11", "12", "13", "14", "16"]
VOICES = ["jung-asserts", "jung-reports-parallel", "jung-quotes-source"]


def load_tagged_seed():
    raw = subprocess.run(["git", "show", f"{TAG}:seed.json"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    digest = hashlib.sha256(raw).hexdigest()
    if digest != PINNED_SHA:
        sys.exit(f"seed.json at {TAG} has sha256 {digest}, expected {PINNED_SHA}. Refusing to draw.")
    return json.loads(raw), digest


def allocate(sizes: dict, n: int, floor: int = 0) -> dict:
    """Proportional allocation by largest remainder, after giving every cell
    `floor` items so that no reference has a zero chance of selection. Ties
    broken by key order."""
    alloc = {k: min(floor, v) for k, v in sizes.items()}
    rest = n - sum(alloc.values())
    total = sum(sizes.values())
    quotas = {k: alloc[k] + rest * v / total for k, v in sizes.items()}
    alloc = {k: int(q) for k, q in quotas.items()}
    order = sorted(sizes, key=lambda k: (-(quotas[k] - alloc[k]), list(sizes).index(k)))
    for k in order[: n - sum(alloc.values())]:
        alloc[k] += 1
    return alloc


def draw_references(graph, rng):
    population = []
    for ei, edge in enumerate(graph["edges"]):
        for ri, (ref, local) in enumerate(claim_ids(edge)):
            population.append((ei, ri, local, edge, ref))
    cells = collections.defaultdict(list)
    for item in population:
        ref = item[4]
        cells[(str(ref["volume"]), ref["claim_type"])].append(item)
    keys = [(v, c) for v in VOLUME_ORDER for c in VOICES if (v, c) in cells]
    assert sum(len(cells[k]) for k in keys) == len(population), "a reference fell outside the strata"
    alloc = allocate({k: len(cells[k]) for k in keys}, N_REFERENCES, floor=1)

    july = set()
    if os.path.exists(JULY_SAMPLE):
        for s in json.load(open(JULY_SAMPLE)):
            july.add((s["subject"], s["relation"], s["object"], str(s["volume"]), int(s["paragraph"]), s["quote"]))

    items = []
    for key in keys:
        k = alloc[key]
        if not k:
            continue
        for ei, ri, local, edge, ref in rng.sample(cells[key], k):
            items.append({
                "edge_index": ei, "ref_index": ri, "claim_id": local,
                "subject": edge["subject"], "relation": edge["relation"], "object": edge["object"],
                "volume": str(ref["volume"]), "paragraph": ref["paragraph"], "quote": ref["quote"],
                "source": ref.get("source_author") or ref.get("source"),
                # pipeline labels: kept for analysis, stripped by the server before display
                "pipeline_claim_type": ref["claim_type"], "pipeline_confidence": ref.get("confidence"),
                "stratum": f"CW {key[0]} / {key[1]}",
                "weight": round(len(cells[key]) / k, 4),
                "in_july_sample": (edge["subject"], edge["relation"], edge["object"], str(ref["volume"]),
                                   int(ref["paragraph"]), ref["quote"]) in july,
            })
    rng.shuffle(items)  # reading order: mixed, so no volume is read in a block
    for i, it in enumerate(items, 1):
        it["item"] = i
    strata = [{"stratum": f"CW {v} / {c}", "population": len(cells[(v, c)]), "drawn": alloc[(v, c)]}
              for v, c in keys]
    return items, strata, len(population)


def draw_paragraphs(graph, rng):
    paras = collections.defaultdict(list)
    for line in open(CORPUS):
        p = json.loads(line)
        paras[str(p["volume"])].append(p["paragraph"])
    claims = collections.defaultdict(list)
    for ei, edge in enumerate(graph["edges"]):
        for ri, (ref, local) in enumerate(claim_ids(edge)):
            claims[(str(ref["volume"]), ref["paragraph"])].append({
                "edge_index": ei, "ref_index": ri, "claim_id": local,
                "subject": edge["subject"], "relation": edge["relation"], "object": edge["object"],
                "quote": ref["quote"], "pipeline_claim_type": ref["claim_type"],
            })
    keys = [v for v in VOLUME_ORDER if v in paras]
    alloc = allocate({v: len(paras[v]) for v in keys}, N_PARAGRAPHS)
    items = []
    for v in keys:
        for para in sorted(rng.sample(sorted(paras[v]), alloc[v])):
            items.append({"volume": v, "paragraph": para,
                          "stratum": f"CW {v}", "weight": round(len(paras[v]) / alloc[v], 4),
                          "graph_claims": claims.get((v, para), [])})
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["item"] = i
    strata = [{"stratum": f"CW {v}", "population": len(paras[v]), "drawn": alloc[v]} for v in keys]
    return items, strata, sum(len(paras[v]) for v in keys)


def stage_group(row):
    """The reading-C group of one stage_items.json row, or None."""
    if row["generation"] not in STAGE_GENERATIONS:
        return None
    if not row["proposal_record"].endswith(("_candidates.json", "_prechecked.json")):
        return None  # a pre-check drop listed without its quote
    kinds = set(row["gate_corrections"] or [])
    if row["gate"] == "FALSE":
        return "gate-rejected"
    if row["gate"] == "CORRECTED" and kinds & NODE_OR_RELATION:
        return "corrected-node-relation"
    if row["adjudication"] in AUDIT_DROPS:
        return "audit-dropped"
    if row["adjudication"] == "kept-finding-overruled":
        return "kept-despite-finding"
    if row["gate"] == "CORRECTED" and kinds & VOICE_OR_CONFIDENCE:
        return "corrected-voice-confidence"
    if row["gate"] == "TRUE" and row["audit"] == "PASS" and row["merged"] is True:
        return "control"
    return None


def draw_stages(rng):
    raw = open(STAGE_ITEMS, "rb").read()
    rows = json.loads(raw)["items"]
    cells = collections.defaultdict(list)
    for r in rows:
        g = stage_group(r)
        if g == "audit-dropped":
            cells[(g, r["adjudication"])].append(r)
        elif g:
            cells[(g, None)].append(r)
    plan = []
    for g, n, _ in STAGE_GROUPS:
        if g == "audit-dropped":
            alloc = allocate({k: len(cells[(g, k)]) for k in AUDIT_DROPS}, n)
            plan += [((g, k), alloc[k]) for k in AUDIT_DROPS]
        else:
            plan.append(((g, None), n))
    items = []
    for key, k in plan:
        for r in rng.sample(cells[key], k):
            it = {"id": r["id"], "batch": r["batch"], "volume": r["volume"], "paragraph": r["paragraph"],
                  "proposal_record": r["proposal_record"], "proposal_index": r["proposal_index"],
                  # hidden from the reader by the server
                  "group": key[0], "drop_label": key[1],
                  "weight": round(len(cells[key]) / k, 4)}
            items.append(it)
        if key[0] == "corrected-node-relation":
            # balanced: half the pairs (rounded up) show the proposal as A
            sides = ["proposal-A"] * ((k + 1) // 2) + ["correction-A"] * (k // 2)
            rng.shuffle(sides)
            for it, side in zip(items[-k:], sides):
                it["ab_order"] = side
    rng.shuffle(items)
    for i, it in enumerate(items, 1):
        it["item"] = i
    strata = []
    for (g, lab), k in plan:
        strata.append({"group": g, "drop_label": lab, "population": len(cells[(g, lab)]), "drawn": k})
    excluded = collections.Counter(r["generation"] for r in rows if r["generation"] in STAGE_GENERATIONS
                                   and stage_group(r) is None)
    return items, strata, hashlib.sha256(raw).hexdigest(), sum(excluded.values())


def build_stages():
    items, strata, digest, other = draw_stages(random.Random(f"{SEED}-stages"))
    rules = {g: rule for g, _, rule in STAGE_GROUPS}
    return {"sample": "stages", "unit": "proposed reference", "random_seed": SEED,
            "drawn_by": "tools/review/draw_samples.py",
            "stage_items_sha256": digest, "stage_items_release": "v2.4.0",
            "design": "reading C: proposals from the windowed and second-pass generations of "
                      "tools/findings/stage_items.json, in six disjoint groups assigned in the order listed "
                      "(each proposal to the first group whose rule it meets); a fixed number drawn from each "
                      "by simple random sampling without replacement; audit-dropped split across its three "
                      "labels by largest remainder; reading order shuffled; for corrected-node-relation, "
                      "which side is shown as A is a balanced random assignment, recorded as ab_order",
            "groups": [{"group": g, "drawn": n, "rule": rules[g]} for g, n, _ in STAGE_GROUPS],
            "population": sum(s["population"] for s in strata),
            "population_outside_groups": other,
            "n": len(items), "strata": strata, "items": items}


def build():
    graph, digest = load_tagged_seed()
    common = {"graph_release": TAG, "seed_sha256": digest, "random_seed": SEED,
              "drawn_by": "tools/review/draw_samples.py"}
    # One generator per sample, each seeded from SEED and the sample's name, so
    # changing one design never moves the other sample.
    ref_items, ref_strata, ref_pop = draw_references(graph, random.Random(f"{SEED}-references"))
    rec_items, rec_strata, rec_pop = draw_paragraphs(graph, random.Random(f"{SEED}-recall"))
    refs = {**common, "sample": "references", "unit": "reference",
            "design": "stratified by volume x voice, one per non-empty cell and the rest proportional "
                      "by largest remainder, "
                      "simple random sampling without replacement inside each cell",
            "population": ref_pop, "n": len(ref_items), "strata": ref_strata, "items": ref_items}
    recall = {**common, "sample": "recall", "unit": "paragraph",
              "design": "stratified by volume, proportional allocation by largest remainder, "
                        "simple random sampling without replacement inside each volume; "
                        "population is every extracted paragraph, cited or not",
              "population": rec_pop, "corpus_sha256": hashlib.sha256(open(CORPUS, "rb").read()).hexdigest(),
              "n": len(rec_items), "strata": rec_strata, "items": rec_items}
    return refs, recall


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="redraw and compare with the files on disk")
    args = ap.parse_args()
    refs, recall = build()
    stages = build_stages()
    if args.check:
        ok = True
        for path, new in ((REF_OUT, refs), (RECALL_OUT, recall), (STAGES_OUT, stages)):
            old = json.load(open(path))
            old.pop("drawn_on", None)
            same = old == new
            ok &= same
            print(f"{'same' if same else 'DIFFERENT'}  {os.path.relpath(path, ROOT)}")
        sys.exit(0 if ok else 1)
    os.makedirs(OUT_DIR, exist_ok=True)
    today = datetime.date.today().isoformat()
    for path, data in ((REF_OUT, refs), (RECALL_OUT, recall), (STAGES_OUT, stages)):
        if os.path.exists(path):
            print(f"{os.path.relpath(path, ROOT)} exists and is not redrawn; use --check.")
            continue
        with open(path, "w") as f:
            json.dump({"drawn_on": today, **data}, f, indent=1, ensure_ascii=False)
            f.write("\n")
        print(f"wrote {os.path.relpath(path, ROOT)}: {data['n']} of {data['population']}")


if __name__ == "__main__":
    main()
