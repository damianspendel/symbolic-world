#!/usr/bin/env python3
"""Numbers from the v3.0.0 reading records (backlog v3.0.0, items 5, 6, C and D).

  python3 tools/review/analyze.py refs     # JSON, from every pipeline/review/v3_refs_<reader>.json
  python3 tools/review/analyze.py recall   # JSON, from every pipeline/review/v3_recall_<reader>.json
  python3 tools/review/analyze.py stages   # JSON, from every pipeline/review/v3_stages_<reader>.json

Definitions are in docs/READING_PROTOCOL_v3.md.

References (item D): support accuracy overall, by volume and by the pipeline's
voice label; agreement of the reader's voice with the pipeline's, with the full
confusion matrix; and, where two readers read the same items, raw agreement and
Cohen's kappa on both questions. Rates carry a Wilson 95% interval on the
unweighted count, and a weighted point estimate that uses each item's stratum
weight (population of its cell over the number drawn from it).

Recall (item C): captured over total, weighted by volume, with a 95% interval
from a stratified bootstrap (paragraphs resampled inside each volume, 10,000
draws, fixed seed), and the blind recall from the step-1 list alone.

Stages (reading C): the reader's answers against what the pipeline did, by
group. Three headline shares, each with a Wilson 95% interval: of the claims the
pipeline removed (gate-rejected plus audit-dropped), the share the reader finds
Not supported, beside the same share among the controls; of the claims kept
despite an audit finding, the share found Partly or Not supported; of the gate's
node or relation corrections, the share where the reader prefers the correction.
For those pairs the reader answered about A and B, and the record's ab_order
says which was the proposal.

Reader files named smoke-* are skipped. The functions take records as
arguments, so tests/test_review_analyze.py runs them on synthetic records.
"""
from __future__ import annotations

import collections
import glob
import json
import math
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REVIEW = os.path.join(ROOT, "pipeline", "review")
BOOT = 10_000
BOOT_SEED = 20261113
VOICES = ["jung-asserts", "jung-reports-parallel", "jung-quotes-source"]
SUPPORTED = {"supported"}
SUPPORTED_OR_PARTLY = {"supported", "partly"}


def wilson(k, n, z=1.96):
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)]


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None


def rate(items, recs, ok):
    """k/n, Wilson interval and weighted estimate for answers in `ok`."""
    ids = [i for i in recs if i in items]
    k = sum(recs[i]["support"] in ok for i in ids)
    w = sum(items[i]["weight"] for i in ids)
    wk = sum(items[i]["weight"] for i in ids if recs[i]["support"] in ok)
    return {"k": k, "n": len(ids), "pct": pct(k, len(ids)), "ci95": wilson(k, len(ids)),
            "weighted_pct": round(100 * wk / w, 1) if w else None}


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def refs_report(sample, readers):
    items = {it["item"]: it for it in sample["items"]}
    out = {"graph_release": sample["graph_release"], "sample_n": sample["n"], "readers": {}}
    for name, recs in readers.items():
        r = {"items_read": len(recs)}
        r["supported"] = rate(items, recs, SUPPORTED)
        r["supported_or_partly"] = rate(items, recs, SUPPORTED_OR_PARTLY)
        r["support_answers"] = dict(collections.Counter(x["support"] for x in recs.values()))
        by_vol = collections.defaultdict(dict)
        for i, rec in recs.items():
            by_vol[items[i]["volume"]][i] = rec
        r["supported_by_volume"] = {v: rate(items, rs, SUPPORTED) for v, rs in sorted(by_vol.items())}
        by_voice = collections.defaultdict(dict)
        for i, rec in recs.items():
            by_voice[items[i]["pipeline_claim_type"]][i] = rec
        r["supported_by_pipeline_voice"] = {v: rate(items, by_voice[v], SUPPORTED) for v in VOICES if by_voice[v]}
        pairs = [(items[i]["pipeline_claim_type"], rec["voice"]) for i, rec in recs.items()]
        k = sum(a == b for a, b in pairs)
        r["voice_agreement"] = {"k": k, "n": len(pairs), "pct": pct(k, len(pairs)), "ci95": wilson(k, len(pairs)),
                                "kappa_reader_vs_pipeline": kappa(pairs)}
        r["voice_agreement_by_pipeline_voice"] = {
            v: {"k": sum(a == b for a, b in pairs if a == v), "n": sum(a == v for a, _ in pairs)}
            for v in VOICES if any(a == v for a, _ in pairs)}
        conf = collections.Counter(pairs)
        r["voice_confusion_pipeline_rows_reader_columns"] = {a: {b: conf[(a, b)] for b in VOICES} for a in VOICES}
        secs = sorted(x.get("seconds", 0) for x in recs.values() if x.get("seconds"))
        if secs:
            r["reading_time"] = {"median_seconds": secs[len(secs) // 2], "total_hours": round(sum(secs) / 3600, 2)}
        out["readers"][name] = r
    names = list(readers)
    out["between_readers"] = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = readers[names[i]], readers[names[j]]
            common = sorted(set(a) & set(b))
            entry = {"items_read_by_both": len(common)}
            for field in ("support", "voice"):
                pairs = [(a[x][field], b[x][field]) for x in common]
                entry[field] = {"raw_agreement_pct": pct(sum(p == q for p, q in pairs), len(pairs)),
                                "cohens_kappa": kappa(pairs)}
            out["between_readers"][f"{names[i]} / {names[j]}"] = entry
    return out


def paragraph_counts(rec):
    """captured, total, blind captured, blind total for one paragraph record."""
    rows = rec["listed"]
    matched = {r["match"] for r in rows if r["match"].startswith("G")}
    missing = sum(r["match"] == "missing" for r in rows)
    accepted_unlisted = sum(1 for g, v in rec["graph_judgements"].items()
                            if v in SUPPORTED_OR_PARTLY and g not in matched)
    captured = len(matched) + accepted_unlisted
    return captured, captured + missing, len(matched), len(matched) + missing


def recall_report(sample, readers, boot=BOOT):
    items = {it["item"]: it for it in sample["items"]}
    out = {"graph_release": sample["graph_release"], "sample_n": sample["n"], "readers": {}}
    for name, recs in readers.items():
        rows = [(items[i]["stratum"], items[i]["weight"], *paragraph_counts(r)) for i, r in recs.items()]

        def est(rs, blind=False):
            num = sum(w * (bc if blind else c) for _, w, c, t, bc, bt in rs)
            den = sum(w * (bt if blind else t) for _, w, c, t, bc, bt in rs)
            return num / den if den else None

        by = collections.defaultdict(list)
        for row in rows:
            by[row[0]].append(row)
        rng = random.Random(BOOT_SEED)
        r = {"paragraphs_read": len(recs)}
        for blind, label in ((False, "recall"), (True, "blind_recall")):
            point = est(rows, blind)
            draws = sorted(x for x in (est([rng.choice(v) for v in by.values() for _ in v], blind)
                                       for _ in range(boot)) if x is not None)
            r[label] = {"pct": round(100 * point, 1) if point is not None else None,
                        "ci95": [round(100 * draws[int(0.025 * len(draws))], 1),
                                 round(100 * draws[int(0.975 * len(draws)) - 1], 1)] if draws else [None, None]}
        r["captured_unweighted"] = sum(x[2] for x in rows)
        r["relations_unweighted"] = sum(x[3] for x in rows)
        r["graph_claims_judged"] = dict(collections.Counter(v for x in recs.values()
                                                            for v in x["graph_judgements"].values()))
        r["paragraphs_with_no_relation"] = sum(bool(x.get("no_relation")) for x in recs.values())
        secs = sorted(x.get("seconds", 0) for x in recs.values() if x.get("seconds"))
        if secs:
            r["reading_time"] = {"median_seconds": secs[len(secs) // 2], "total_hours": round(sum(secs) / 3600, 2)}
        out["readers"][name] = r
    return out


REMOVED = ("gate-rejected", "audit-dropped")
STAGE_GROUPS = ("gate-rejected", "audit-dropped", "kept-despite-finding", "corrected-node-relation",
                "corrected-voice-confidence", "control")


def share(values, ok):
    k, n = sum(v in ok for v in values), len(values)
    return {"k": k, "n": n, "pct": pct(k, n), "ci95": wilson(k, n)}


def stage_answers(item, rec):
    """The reader's support for the claim as proposed, and for a node or relation
    correction the support for the correction and the preference, by side."""
    if "support" in rec:
        return {"proposal": rec["support"]}
    order = rec.get("ab_order") or item.get("ab_order")
    prop, corr = ("A", "B") if order == "proposal-A" else ("B", "A")
    pref = {prop: "proposal", corr: "correction"}.get(rec["prefer"], rec["prefer"])
    return {"proposal": rec[f"support_{prop}"], "correction": rec[f"support_{corr}"], "prefer": pref}


def stages_report(sample, readers):
    items = {it["item"]: it for it in sample["items"]}
    out = {"sample": "stages", "sample_n": sample["n"], "strata": sample["strata"], "readers": {}}
    for name, recs in readers.items():
        by = collections.defaultdict(list)
        for i, rec in recs.items():
            by[items[i]["group"]].append(stage_answers(items[i], rec))
        prop = {g: [a["proposal"] for a in by[g]] for g in STAGE_GROUPS}
        removed = [v for g in REMOVED for v in prop[g]]
        pairs = by["corrected-node-relation"]
        r = {"items_read": len(recs),
             "removed_not_supported": share(removed, {"not-supported"}),
             "controls_not_supported": share(prop["control"], {"not-supported"}),
             "kept_despite_finding_partly_or_not": share(prop["kept-despite-finding"], {"partly", "not-supported"}),
             "corrections_preferred": share([a["prefer"] for a in pairs], {"correction"}),
             "by_group": {}}
        for g in STAGE_GROUPS:
            if not prop[g]:
                continue
            r["by_group"][g] = {"answers": dict(collections.Counter(prop[g])),
                                "supported": share(prop[g], SUPPORTED),
                                "not_supported": share(prop[g], {"not-supported"}),
                                "partly_or_not": share(prop[g], {"partly", "not-supported"})}
        if pairs:
            r["by_group"]["corrected-node-relation"]["correction_answers"] = dict(
                collections.Counter(a["correction"] for a in pairs))
            r["by_group"]["corrected-node-relation"]["preference"] = dict(
                collections.Counter(a["prefer"] for a in pairs))
        secs = sorted(x.get("seconds", 0) for x in recs.values() if x.get("seconds"))
        if secs:
            r["reading_time"] = {"median_seconds": secs[len(secs) // 2], "total_hours": round(sum(secs) / 3600, 2)}
        out["readers"][name] = r
    return out


def load_readers(mode):
    out = {}
    for path in sorted(glob.glob(os.path.join(REVIEW, f"v3_{mode}_*.json"))):
        name = os.path.basename(path)[len(f"v3_{mode}_"):-5]
        if name != "sample" and not name.startswith("smoke"):
            out[name] = {r["item"]: r for r in json.load(open(path))}
    return out


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = argv[0] if argv and argv[0] in ("refs", "recall", "stages") else "refs"
    files = {"refs": "v3_reference_sample.json", "recall": "v3_recall_sample.json", "stages": "v3_stages_sample.json"}
    sample = json.load(open(os.path.join(REVIEW, files[mode])))
    readers = load_readers(mode)
    if not readers:
        sys.exit("no reader records yet")
    report = {"refs": refs_report, "recall": recall_report, "stages": stages_report}[mode](sample, readers)
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
