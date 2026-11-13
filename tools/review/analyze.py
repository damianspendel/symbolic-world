#!/usr/bin/env python3
"""Numbers from the v3.0.0 reading records (backlog v3.0.0, items 5 and 6).

  python3 tools/review/analyze.py refs      # every pipeline/review/v3_refs_<reader>.json
  python3 tools/review/analyze.py recall    # every pipeline/review/v3_recall_<reader>.json

Definitions are in docs/READING_PROTOCOL_v3.md. Estimates are weighted by the
stratum weight each sample item carries (population of its cell over the number
drawn from it). Intervals: Wilson 95% on the unweighted count for the reference
rates, a stratified bootstrap (paragraphs resampled inside each volume, fixed
seed) for recall. Reader files named smoke-* are skipped.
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


def wilson(k, n, z=1.96):
    if not n:
        return (float("nan"),) * 2
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def kappa(pairs):
    n = len(pairs)
    if not n:
        return float("nan")
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def readers(mode):
    out = {}
    for path in sorted(glob.glob(os.path.join(REVIEW, f"v3_{mode}_*.json"))):
        name = os.path.basename(path)[len(f"v3_{mode}_"):-5]
        if name != "sample" and not name.startswith("smoke"):
            out[name] = {r["item"]: r for r in json.load(open(path))}
    return out


def pct(x):
    return f"{100 * x:.1f}%"


def refs():
    sample = json.load(open(os.path.join(REVIEW, "v3_reference_sample.json")))
    items = {it["item"]: it for it in sample["items"]}
    rs = readers("refs")
    if not rs:
        sys.exit("no reader records yet")
    for name, recs in rs.items():
        n = len(recs)
        print(f"== reader {name}: {n} of {sample['n']} items, release {sample['graph_release']}")
        w_all = sum(items[i]["weight"] for i in recs)
        for label, ok in (("supported", {"supported"}), ("supported or partly", {"supported", "partly"})):
            k = sum(r["support"] in ok for r in recs.values())
            wk = sum(items[i]["weight"] for i, r in recs.items() if r["support"] in ok)
            lo, hi = wilson(k, n)
            print(f"  {label}: {k}/{n} = {pct(k / n)} (95% CI {pct(lo)} to {pct(hi)}); weighted {pct(wk / w_all)}")
        agree = [(items[i]["pipeline_claim_type"], r["voice"]) for i, r in recs.items()]
        k = sum(a == b for a, b in agree)
        lo, hi = wilson(k, n)
        print(f"  voice agrees with the pipeline: {k}/{n} = {pct(k / n)} (95% CI {pct(lo)} to {pct(hi)})")
        for v in ("jung-asserts", "jung-reports-parallel", "jung-quotes-source"):
            sub = [(a, b) for a, b in agree if a == v]
            if sub:
                kk = sum(a == b for a, b in sub)
                print(f"    pipeline says {v}: {kk}/{len(sub)} agree")
        conf = collections.Counter(agree)
        print("  confusion, pipeline -> reader:", {f"{a} -> {b}": c for (a, b), c in sorted(conf.items()) if a != b})
        secs = [r.get("seconds", 0) for r in recs.values() if r.get("seconds")]
        if secs:
            print(f"  reading time: median {sorted(secs)[len(secs) // 2]} s per item, total {sum(secs) / 3600:.1f} h")
    names = list(rs)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = rs[names[i]], rs[names[j]]
            common = sorted(set(a) & set(b))
            print(f"== {names[i]} and {names[j]}: {len(common)} items read by both")
            for field in ("support", "voice"):
                pairs = [(a[x][field], b[x][field]) for x in common]
                po = sum(p == q for p, q in pairs) / max(len(pairs), 1)
                print(f"  {field}: raw agreement {pct(po)}, Cohen's kappa {kappa(pairs):.2f}")


def paragraph_counts(rec):
    """captured, total and the blind-only pair for one paragraph record."""
    rows = rec["listed"]
    matched = {r["match"] for r in rows if r["match"].startswith("G")}
    missing = sum(r["match"] == "missing" for r in rows)
    accepted_unlisted = sum(1 for g, v in rec["graph_judgements"].items()
                            if v in ("supported", "partly") and g not in matched)
    captured = len(matched) + accepted_unlisted
    return captured, captured + missing, len(matched), len(matched) + missing


def recall():
    sample = json.load(open(os.path.join(REVIEW, "v3_recall_sample.json")))
    items = {it["item"]: it for it in sample["items"]}
    rs = readers("recall")
    if not rs:
        sys.exit("no reader records yet")
    for name, recs in rs.items():
        print(f"== reader {name}: {len(recs)} of {sample['n']} paragraphs, release {sample['graph_release']}")
        rows = [(items[i]["stratum"], items[i]["weight"], *paragraph_counts(r)) for i, r in recs.items()]

        def est(rs_, blind=False):
            num = sum(w * (b_c if blind else c) for _, w, c, t, b_c, b_t in rs_)
            den = sum(w * (b_t if blind else t) for _, w, c, t, b_c, b_t in rs_)
            return num / den if den else float("nan")

        by = collections.defaultdict(list)
        for row in rows:
            by[row[0]].append(row)
        rng = random.Random(BOOT_SEED)
        for blind in (False, True):
            boots = []
            for _ in range(BOOT):
                draw = [rng.choice(v) for v in by.values() for _ in v]
                boots.append(est(draw, blind))
            boots = sorted(b for b in boots if b == b)
            label = "blind recall (reader's own list only)" if blind else "recall"
            if not boots:
                print(f"  {label}: no relations listed yet")
                continue
            lo, hi = boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]
            print(f"  {label}: {pct(est(rows, blind))} (95% bootstrap CI {pct(lo)} to {pct(hi)})")
        tot = collections.Counter()
        for _, _, c, t, b_c, b_t in rows:
            tot["captured"] += c
            tot["relations"] += t
        print(f"  unweighted: {tot['captured']} of {tot['relations']} relations in the graph")
        judged = collections.Counter(v for r in recs.values() for v in r["graph_judgements"].values())
        print(f"  graph claims on these paragraphs, as judged: {dict(judged)}")
        print(f"  paragraphs with no relation: {sum(bool(r.get('no_relation')) for r in recs.values())}")
        secs = [r.get("seconds", 0) for r in recs.values() if r.get("seconds")]
        if secs:
            print(f"  reading time: median {sorted(secs)[len(secs) // 2]} s per paragraph, total {sum(secs) / 3600:.1f} h")


if __name__ == "__main__":
    {"refs": refs, "recall": recall}[sys.argv[1] if len(sys.argv) > 1 else "refs"]()
