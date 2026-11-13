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
and from the records of Study B rather than from seed.json:

  stages      185 items in six groups. 110 proposals from the windowed and
              second-pass generations, in five groups by what the pipeline did
              with them: rejected by the gate, dropped after an audit finding,
              kept despite a finding, corrected by the gate (node or relation;
              voice or confidence), and controls the gate and the audit both
              passed. And 75 of the 100 clean controls of Study B: every
              control that at least one of four gates flagged, plus 20 of those
              none flagged. The group stays hidden from the reader. Read in
              reading C of tools/review/server.py.

The Study B draw reads only tracked files: the plant manifest for the controls
and their locators, and the four gates' verdict records for the flags. Its size
is set by STUDYB_READ_ALL_IF_FLAGGED_BY and STUDYB_UNFLAGGED_DRAWN below. To
change it before any reading starts, edit those two lines, delete
pipeline/review/v3_stages_sample.json and run the script again. The 110 stage
items keep their selection, since they come from their own generator.

  python3 tools/review/draw_samples.py --overlap   # Study B controls that are also an item of A or C

The sample files hold ids, published quotes and locators only. No paragraph
text: the server reads that from data/paragraphs.jsonl at serve time, and it
never leaves this machine. The stages sample holds no quote or triple at all:
most of its proposals were never published, so the server reads them from the
local pipeline/work records, and a Study B control from pipeline/work/study_b/
items.json. For the relabelled group the file does carry the claim type and
confidence before and after the gate's correction: labels, not text, and the
server never sends them to the browser.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import random
import re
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

# Reading C, sixth group: the clean controls of Study B (Damian, 2026-11-13).
STUDYB_MANIFEST = os.path.join(ROOT, "docs", "experiments", "study_b", "plant_manifest.json")
STUDYB_GATES = [
    # (key, gate, verdict record)
    ("fable-5", "Fable 5, the original study", "docs/experiments/study_b/verdicts.jsonl"),
    ("fable-5-2", "Fable 5.2", "docs/experiments/baselines/fable_current.json"),
    ("opus-5-5", "Opus 5.5", "docs/experiments/baselines/self_verification_opus.json"),
    ("gemini-3-1-pro", "Gemini 3.1 Pro", "docs/experiments/baselines/auditor_gemini_as_gate.json"),
]
STUDYB_FLAG_RULE = "verdict CORRECTED or FALSE (any flag)"
# Every control flagged by at least one of these gates is read; the rest form the pool
# from which STUDYB_UNFLAGGED_DRAWN are drawn. 75 = 55 + 20.
STUDYB_READ_ALL_IF_FLAGGED_BY = ("fable-5", "fable-5-2", "opus-5-5", "gemini-3-1-pro")
STUDYB_UNFLAGGED_DRAWN = 20
STUDYB_GROUP = "studyb-control"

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


def studyb_flags():
    """n -> the keys of the gates that flagged that clean control, and the sha256 of each record."""
    manifest = json.load(open(STUDYB_MANIFEST))
    clean = {i["n"]: i for i in manifest["items"] if i["class"] == "clean"}
    flags = {n: [] for n in clean}
    digests = {"plant_manifest": hashlib.sha256(open(STUDYB_MANIFEST, "rb").read()).hexdigest()}
    for key, _, path in STUDYB_GATES:
        raw = open(os.path.join(ROOT, path), "rb").read()
        digests[key] = hashlib.sha256(raw).hexdigest()
        if path.endswith(".jsonl"):
            verdicts = {json.loads(line)["n"]: json.loads(line)["verdict"] for line in raw.decode().splitlines() if line.strip()}
        else:
            verdicts = {i["n"]: i["verdict"] for i in json.loads(raw)["items"]}
        assert set(clean) <= set(verdicts), f"{path} lacks a verdict on some control"
        for n in clean:
            if verdicts[n] in ("CORRECTED", "FALSE"):
                flags[n].append(key)
    return clean, flags, digests


def draw_studyb(rng):
    clean, flags, digests = studyb_flags()
    read_all = sorted(n for n in clean if set(flags[n]) & set(STUDYB_READ_ALL_IF_FLAGGED_BY))
    pool = sorted(n for n in clean if n not in set(read_all))
    drawn = sorted(rng.sample(pool, STUDYB_UNFLAGGED_DRAWN))
    items = []
    for stratum, ns, weight in (("flagged", read_all, 1.0),
                                ("unflagged", drawn, round(len(pool) / len(drawn), 4))):
        for n in ns:
            m = clean[n]
            vol, para = re.fullmatch(r"CW(\w+) §(\d+)", m["citation"]).groups()
            items.append({"id": f"studyb-{n}", "studyb_n": n, "volume": vol, "paragraph": int(para),
                          # hidden from the reader by the server
                          "group": STUDYB_GROUP, "studyb_stratum": stratum, "gates_flagged": flags[n],
                          "pipeline_claim_type": m["presented"]["claim_type"],
                          "pipeline_confidence": m["presented"]["confidence"],
                          "weight": weight})
    by_count = collections.Counter(len(flags[n]) for n in clean)
    meta = {"controls": len(clean), "gates": [{"key": k, "gate": g, "record": p,
                                               "flagged": sum(k in f for f in flags.values())}
                                              for k, g, p in STUDYB_GATES],
            "flag_rule": STUDYB_FLAG_RULE,
            "read_all_if_flagged_by": list(STUDYB_READ_ALL_IF_FLAGGED_BY),
            "flagged_read_all": len(read_all), "unflagged_population": len(pool),
            "unflagged_drawn": len(drawn),
            "controls_by_number_of_gates_flagging": {str(k): by_count[k] for k in range(len(STUDYB_GATES) + 1)},
            "records_sha256": digests}
    strata = [{"group": STUDYB_GROUP, "drop_label": None, "studyb_stratum": "flagged",
               "population": len(read_all), "drawn": len(read_all)},
              {"group": STUDYB_GROUP, "drop_label": None, "studyb_stratum": "unflagged",
               "population": len(pool), "drawn": len(drawn)}]
    return items, strata, meta


def stamp_relabels(items):
    """Claim type and confidence before and after the gate's correction, for the
    relabelled group: read from the local pipeline/work records through the
    server's own resolver, which checks every item id."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import server  # noqa: E402
    want = [it for it in items if it["group"] == "corrected-voice-confidence"]
    res = server.resolve_proposals(want, ROOT)
    for it in want:
        it["label_proposed"] = res[it["id"]]["label_proposed"]
        it["label_corrected"] = res[it["id"]]["label_corrected"]


def build_stages():
    items, strata, digest, other = draw_stages(random.Random(f"{SEED}-stages"))
    stamp_relabels(items)
    sb_items, sb_strata, sb_meta = draw_studyb(random.Random(f"{SEED}-studyb"))
    items = items + sb_items
    # one reading order over all six groups, from its own generator
    random.Random(f"{SEED}-stages-order").shuffle(items)
    for i, it in enumerate(items, 1):
        it["item"] = i
    rules = {g: rule for g, _, rule in STAGE_GROUPS}
    groups = [{"group": g, "drawn": n, "rule": rules[g]} for g, n, _ in STAGE_GROUPS]
    groups.append({"group": STUDYB_GROUP, "drawn": len(sb_items),
                   "rule": "a clean control of Study B: every one that at least one of the gates in "
                           "studyb.read_all_if_flagged_by flagged, and a simple random sample of the rest"})
    return {"sample": "stages", "unit": "proposed reference or Study B control", "random_seed": SEED,
            "drawn_by": "tools/review/draw_samples.py",
            "stage_items_sha256": digest, "stage_items_release": "v2.4.0",
            "design": "reading C: proposals from the windowed and second-pass generations of "
                      "tools/findings/stage_items.json, in five disjoint groups assigned in the order listed "
                      "(each proposal to the first group whose rule it meets); a fixed number drawn from each "
                      "by simple random sampling without replacement; audit-dropped split across its three "
                      "labels by largest remainder; for corrected-node-relation, "
                      "which side is shown as A is a balanced random assignment, recorded as ab_order. "
                      "Sixth group: the clean controls of Study B, every control a listed gate flagged and a "
                      "simple random sample of the rest (generator seeded '<seed>-studyb'). One reading order "
                      "over all six groups (generator seeded '<seed>-stages-order')",
            "groups": groups,
            "population": sum(s["population"] for s in strata),
            "population_outside_groups": other,
            "studyb": sb_meta,
            "n": len(items), "strata": strata + sb_strata, "items": items}


def overlap_report():
    """Study B controls that are the same reference (subject, relation, object,
    volume, paragraph) as an item of reading A or of reading C's other groups, and
    those that only share the paragraph. Reads the local records; prints counts."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import server  # noqa: E402
    stages = json.load(open(STAGES_OUT))
    refs = json.load(open(REF_OUT))
    sb = [it for it in stages["items"] if it["group"] == STUDYB_GROUP]
    others = [it for it in stages["items"] if it["group"] != STUDYB_GROUP]
    claims = server.resolve_proposals(others, ROOT)
    claims.update(server.resolve_studyb(sb, ROOT))
    key = lambda c, it: (c["subject"], c["relation"], c["object"], str(it["volume"]), int(it["paragraph"]))
    a_refs = {(it["subject"], it["relation"], it["object"], str(it["volume"]), int(it["paragraph"])): it["item"]
              for it in refs["items"]}
    c_refs = {}
    for it in others:
        c = claims[it["id"]]
        for side in ("proposal", "correction"):
            if side in c:
                c_refs[key(c[side], it)] = it["item"]
    a_paras = {(str(it["volume"]), int(it["paragraph"])) for it in refs["items"]}
    c_paras = {(str(it["volume"]), int(it["paragraph"])) for it in others}
    out = {"studyb_controls": len(sb), "same_reference_as_A": [], "same_reference_as_C": [],
           "same_paragraph_as_A": 0, "same_paragraph_as_C": 0}
    for it in sb:
        k = key(claims[it["id"]]["proposal"], it)
        if k in a_refs:
            out["same_reference_as_A"].append({"C_item": it["item"], "A_item": a_refs[k]})
        if k in c_refs:
            out["same_reference_as_C"].append({"C_item": it["item"], "other_C_item": c_refs[k]})
        out["same_paragraph_as_A"] += k[3:] in a_paras
        out["same_paragraph_as_C"] += k[3:] in c_paras
    return out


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
    ap.add_argument("--overlap", action="store_true",
                    help="count Study B controls that are also an item of reading A or C (reads local records)")
    args = ap.parse_args()
    if args.overlap:
        print(json.dumps(overlap_report(), indent=1))
        return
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
