#!/usr/bin/env python3
"""Findings from a release, one command each.

  python3 tools/findings/findings.py                 # every finding, v2.4.0
  python3 tools/findings/findings.py identity_voice  # one finding
  python3 tools/findings/findings.py --release v3.0.0
  python3 tools/findings/findings.py --write-expected

Each finding reads seed.json from release tags through git, never from the
working tree, and prints JSON. tests/test_findings.py compares the output with
tools/findings/expected_<release>.json on every push, so a number in the
article can only change when a release changes it.

The expected values stay pinned to v2.4.0 on purpose, in v3.0.0 too: reading A
drew its 100 references from v2.4.0, so the findings it is set beside are
measured on the same release. v3.0.0 adds no expected file.

Definitions used throughout:
  reference  one entry in an edge's `references`; the unit of every count
  voice      the reference's claim_type; "other voice" is jung-reports-parallel
             or jung-quotes-source
  family     the edge's relation_family.value when its state is "assigned";
             every other state (pending-adjudication, no-family,
             text-undecided) counts as unassigned and drops out of family
             comparisons
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RELEASE = "v2.4.0"
# finding 3 compares the trilogy before and after the second pass. v2.3.0 is the
# last release before the second pass began (2026-11-11); its CW 12-14
# references are all first-pass references.
FIRST_PASS_RELEASE = "v2.3.0"
TRILOGY = ("12", "13", "14")
VOLUME_ORDER = ["5", "6", "7", "8", "9i", "9ii", "11", "12", "13", "14", "16"]
ASSERTS = "jung-asserts"
IDENTITY = "archetypal-identity"
SELF = "the-self"

_cache: dict = {}


def seed_at(release):
    if release not in _cache:
        raw = subprocess.run(["git", "show", f"{release}:seed.json"], cwd=ROOT,
                             capture_output=True, check=True).stdout
        _cache[release] = (json.loads(raw), hashlib.sha256(raw).hexdigest())
    return _cache[release]


def family(edge):
    f = edge.get("relation_family") or {}
    return f.get("value") if f.get("state") == "assigned" else None


def refs(seed):
    for e in seed["edges"]:
        for r in e.get("references") or []:
            yield e, r


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)]


def mantel_haenszel(strata):
    """strata: {key: [a, b, c, d]}, a/b = exposed with/without outcome,
    c/d = unexposed with/without. Returns the MH odds ratio, its 95% interval
    (Robins-Breslow-Greenland) and the continuity-corrected CMH test."""
    R = S = PR = PS_QR = QS = 0.0
    A = EA = VA = 0.0
    for a, b, c, d in strata.values():
        n = a + b + c + d
        if n < 2:
            continue
        r, s = a * d / n, b * c / n
        p, q = (a + d) / n, (b + c) / n
        R += r
        S += s
        PR += p * r
        PS_QR += p * s + q * r
        QS += q * s
        A += a
        EA += (a + b) * (a + c) / n
        VA += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
    orr = R / S
    var = PR / (2 * R * R) + PS_QR / (2 * R * S) + QS / (2 * S * S)
    lo, hi = math.exp(math.log(orr) - 1.96 * math.sqrt(var)), math.exp(math.log(orr) + 1.96 * math.sqrt(var))
    chi2 = (abs(A - EA) - 0.5) ** 2 / VA
    return {"odds_ratio": round(orr, 2), "ci95": [round(lo, 2), round(hi, 2)],
            "cmh_chi2": round(chi2, 1), "p_value": float(f"{math.erfc(math.sqrt(chi2 / 2)):.2g}")}


def identity_voice(release):
    """Identity claims are less often in Jung's own voice than symbolization
    claims, inside every volume with enough of both."""
    seed, _ = seed_at(release)
    by_family = collections.defaultdict(lambda: [0, 0])          # family -> [asserts, total]
    by_vol = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    strata = collections.defaultdict(lambda: [0, 0, 0, 0])
    bound_low = collections.defaultdict(lambda: [0, 0, 0, 0])    # pending counted as non-identity
    bound_high = collections.defaultdict(lambda: [0, 0, 0, 0])   # pending counted as identity
    self_counts = collections.Counter()
    for e, r in refs(seed):
        f, vol, own = family(e), str(r["volume"]), r["claim_type"] == ASSERTS
        state = (e.get("relation_family") or {}).get("state")
        if f:
            by_family[f][0] += own
            by_family[f][1] += 1
            by_vol[vol][f][0] += own
            by_vol[vol][f][1] += 1
            cell = (0 if not own else 1) if f == IDENTITY else (2 if not own else 3)
            strata[vol][cell] += 1
            bound_low[vol][cell] += 1
            bound_high[vol][cell] += 1
        elif state == "pending-adjudication":
            bound_low[vol][2 if not own else 3] += 1
            bound_high[vol][0 if not own else 1] += 1
        if SELF in (e["subject"], e["object"]) and f in ("symbolization", IDENTITY):
            self_counts[f"{f}, {'jung-asserts' if own else 'other voice'}"] += 1
    types = {n["id"]: n["type"] for n in seed["nodes"]}

    def stratified(key, control=lambda f: True):
        cells = collections.defaultdict(lambda: [0, 0, 0, 0])
        for e, r in refs(seed):
            f = family(e)
            if not f or not (f == IDENTITY or control(f)):
                continue
            other = r["claim_type"] != ASSERTS
            cells[key(e, r)][(0 if other else 1) if f == IDENTITY else (2 if other else 3)] += 1
        return mantel_haenszel(cells)

    by_types = lambda e, r: (str(r["volume"]), types[e["subject"]], types[e["object"]])
    shares = {f: {"jung_asserts_pct": pct(*by_family[f]), "references": by_family[f][1],
                  "ci95": wilson(*by_family[f])}
              for f in (IDENTITY, "symbolization", "classification")}
    per_volume = {}
    for v in VOLUME_ORDER:
        i, s = by_vol[v][IDENTITY], by_vol[v]["symbolization"]
        if i[1] >= 15 and s[1] >= 15:
            per_volume[f"CW {v}"] = {"identity_pct": pct(*i), "identity_n": i[1],
                                     "symbolization_pct": pct(*s), "symbolization_n": s[1]}
    return {
        "claim": "references under archetypal-identity are less often in Jung's own voice "
                 "than references under symbolization, within each volume",
        "jung_asserts_share_by_family": shares,
        "per_volume_with_15_or_more_of_each": per_volume,
        "gap_holds_in_every_listed_volume": all(p["identity_pct"] < p["symbolization_pct"]
                                                for p in per_volume.values()),
        "odds_other_voice_identity_vs_other_assigned_families_by_volume": mantel_haenszel(strata),
        "same_test_within_volume_and_subject_type": stratified(
            lambda e, r: (str(r["volume"]), types[e["subject"]]))["odds_ratio"],
        "same_test_within_volume_subject_type_and_object_type": stratified(by_types),
        "identity_vs_symbolization_within_volume_subject_type_and_object_type": stratified(
            by_types, lambda f: f == "symbolization"),
        "bounds_if_pending_relations_were_ruled": {
            "all_pending_ruled_other_family": mantel_haenszel(bound_low)["odds_ratio"],
            "all_pending_ruled_identity": mantel_haenszel(bound_high)["odds_ratio"],
        },
        "the_self_references": dict(sorted(self_counts.items())),
    }


def voice_by_subject_type(release):
    """Claims about alchemical substances are mostly reported, claims about
    concepts mostly Jung's own. Proposed by Gemini 3.1 Pro on 2026-11-13 from the
    v2.4.0 table, verified and scripted here."""
    seed, _ = seed_at(release)
    types = {n["id"]: n["type"] for n in seed["nodes"]}
    c = collections.defaultdict(lambda: [0, 0])
    cells = collections.defaultdict(lambda: [0, 0, 0, 0])
    for e, r in refs(seed):
        t, own = types[e["subject"]], r["claim_type"] == ASSERTS
        c[t][0] += own
        c[t][1] += 1
        if t in ("Substance", "Concept"):
            cells[str(r["volume"])][(0 if not own else 1) if t == "Substance" else (2 if not own else 3)] += 1
    return {"claim": "the voice of a claim depends on the kind of thing it is about: claims whose "
                     "subject is a substance are far less often Jung's own than claims about concepts",
            "proposed_by": "gemini-3.1-pro-preview, 2026-11-13; verified by script",
            "jung_asserts_pct_by_subject_type": {t: {"pct": pct(*c[t]), "references": c[t][1]}
                                                 for t in sorted(c, key=lambda t: -c[t][1])},
            "odds_other_voice_substance_vs_concept_subject_by_volume": mantel_haenszel(cells)}


def voice_by_volume(release):
    """The share of references that report or quote others, by volume."""
    seed, _ = seed_at(release)
    c = collections.defaultdict(lambda: [0, 0])
    for _, r in refs(seed):
        c[str(r["volume"])][0] += r["claim_type"] != ASSERTS
        c[str(r["volume"])][1] += 1
    return {"claim": "the share of references in another voice than Jung's own varies by volume",
            "other_voice_pct_by_volume": {f"CW {v}": {"pct": pct(*c[v]), "references": c[v][1]}
                                          for v in VOLUME_ORDER if c[v][1]}}


def one_pass_share(release):
    """How much of the two-pass trilogy the first pass held."""
    def trilogy(rel):
        seed, _ = seed_at(rel)
        n, paras = 0, set()
        for _, r in refs(seed):
            if str(r["volume"]) in TRILOGY:
                n += 1
                paras.add((str(r["volume"]), r["paragraph"]))
        return n, paras
    n0, p0 = trilogy(FIRST_PASS_RELEASE)
    n1, p1 = trilogy(release)
    return {"claim": "one mining pass over CW 12, 13 and 14 held about a third of what two passes found",
            "first_pass_release": FIRST_PASS_RELEASE,
            "trilogy_references_after_first_pass": n0, "trilogy_references_after_second_pass": n1,
            "added_by_second_pass": n1 - n0, "first_pass_share_pct": pct(n0, n1),
            "paragraphs_cited_after_first_pass": len(p0), "paragraphs_cited_after_second_pass": len(p1),
            "paragraphs_first_cited_by_second_pass": len(p1 - p0),
            "caveat": "the second pass ran under different instructions; this bounds what one pass "
                      "misses from below and is no replication"}


def concept_spread(release):
    """How many volumes each node appears in."""
    seed, _ = seed_at(release)
    vols = collections.defaultdict(set)
    for e, r in refs(seed):
        vols[e["subject"]].add(str(r["volume"]))
        vols[e["object"]].add(str(r["volume"]))
    mined = {str(r["volume"]) for _, r in refs(seed)}
    hist = collections.Counter(len(v) for v in vols.values())
    every = sorted(n for n, v in vols.items() if v == mined)
    return {"claim": "a small core of concepts runs through every mined volume",
            "nodes": len(seed["nodes"]), "volumes_mined": len(mined),
            "nodes_by_number_of_volumes": {str(k): hist[k] for k in sorted(hist)},
            "nodes_in_every_volume": every}


def named_sources(release):
    """Which named sources Jung's references cite most."""
    seed, _ = seed_at(release)
    authors = collections.Counter(r["source_author"] for _, r in refs(seed) if r.get("source_author"))
    return {"claim": "Dorn is the source Jung's references name most often",
            "references_naming_an_author": sum(authors.values()),
            "references_naming_a_text": sum(1 for _, r in refs(seed) if r.get("source_text")),
            "top_authors": dict(authors.most_common(10))}


FINDINGS = {f.__name__: f for f in (identity_voice, voice_by_subject_type, voice_by_volume, one_pass_share, concept_spread, named_sources)}


def run(release, names):
    _, digest = seed_at(release)
    return {"release": release, "seed_sha256": digest,
            "findings": {n: FINDINGS[n](release) for n in names}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", help="findings to run; default all")
    ap.add_argument("--release", default=DEFAULT_RELEASE)
    ap.add_argument("--write-expected", action="store_true")
    args = ap.parse_args(argv)
    names = args.names or list(FINDINGS)
    unknown = [n for n in names if n not in FINDINGS]
    if unknown:
        sys.exit(f"unknown finding {unknown}; choose from {list(FINDINGS)}")
    out = run(args.release, names)
    text = json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    if args.write_expected:
        path = os.path.join(HERE, f"expected_{args.release}.json")
        open(path, "w").write(text)
        print(f"wrote {os.path.relpath(path, ROOT)}")
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
