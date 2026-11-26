#!/usr/bin/env python3
"""Numbers from the v3.0.0 reading records, as the registration note's part 5 sets them.

  python3 tools/review/analyze.py refs                # readings A and D, from pipeline/review/v3_refs_<reader>.json
  python3 tools/review/analyze.py recall              # reading B
  python3 tools/review/analyze.py stages              # reading C
  python3 tools/review/analyze.py refs --time-only    # reading time alone, on a reading not yet complete
  python3 tools/review/analyze.py wikidata            # the separate Wikidata check (tab W), not a reading
  python3 tools/review/analyze.py audit-rulings       # the rulings on the nine audit findings (tab R), not a reading

The analysis refuses to run unless every item in a reader's scope has a full
answer (note, part 10). The scope is the whole sample, or the first N items in
reading order when the server ran with --first N or for the re-read (reading D,
reader <name>-reread, the first 25 of A). `--time-only` is the one exception.

Reading A. Support: the share Supported, weighted by stratum, is the headline
figure, with a 95% interval from a bootstrap that resamples items inside each
pipeline voice class (10,000 draws, seed 20261113). The unweighted share, with a
Wilson 95% interval, is printed beside it.
Voice agreement with the pipeline, overall and for each pipeline class, with
Wilson intervals and the confusion table. Commitment agreement: over items
Supported or Partly, the hedge answer against the pipeline's confidence (yes with
medium or low, no with high; "high -> medium" counts as medium). Fault kinds,
each beside the planted-error class it matches. Between readers: raw agreement
and Cohen's kappa on support, voice and hedge, and the share Supported among the
items on which both agree on support. Reading D is the pair <name> /
<name>-reread.

Reading B. Recall: captured over total, weighted by volume, with a 95% interval
from a bootstrap inside each volume, and blind recall from step 1 alone; an
unstratified bootstrap beside it as a check.

Reading C. Of the 40 removed claims, the share Not supported, pooled and for the
20 rejected and the 20 dropped apart, beside the 20 controls, each with a Wilson
interval, and the dropped by drop label as counts. Of the 20 kept despite a
finding, the share Partly or Not supported. Counts with no rate for the 15
reworded corrections (the preference, and support for proposal and correction
side by side) and the 15 relabelled ones (the reader's voice or hedge against
the label after correction). For the Study B controls: faulty when support is
Partly or Not supported, or the voice differs from the item's, or the hedge
answer does not match the item's confidence. For each gate, its flags and the
number faulty with a Wilson interval; the share faulty among the unflagged
sample; corrected specificity and catch rate for each gate, with the unflagged
sample scaled up to its population and a range from the Wilson interval on that
sample; faulty controls by the number of gates that flagged them.

The Wikidata check (tab W) is no reading of the registration note and none of
the measures above. `wikidata` counts Right and Wrong for each part of its
sample (b, the links accepted on thin evidence; c, the seeded sample) and lists
every Wrong with its note. Like the readings, it refuses to run until every one
of the 38 items has an answer, a Wrong with a note.

Tab R is no reading either. `audit-rulings` lists, once all nine items have a
full ruling, each item's locator, the finding's kind and the ruling: Uphold with
what changes and the corrected value, or Overrule with the reason for the audit
note. It applies nothing to seed.json; that is a later step, on Damian's go.

Reading time. A time over 300 seconds leaves the time measure, on every item of
readings A, C and D and of tab W; reading B's cut is 1,200 seconds; reading A
item 33 is invalid for timing (addenda 4 and 5). The report gives the count left
out by reason, and the mean, the median and the total of the times kept.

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
import statistics
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REVIEW = os.path.join(ROOT, "pipeline", "review")
BOOT = 10_000
BOOT_SEED = 20261113
VOICES = ["jung-asserts", "jung-reports-parallel", "jung-quotes-source"]
SUPPORTED = {"supported"}
SUPPORTED_OR_PARTLY = {"supported", "partly"}
PARTLY_OR_NOT = {"partly", "not-supported"}
REREAD = "-reread"
REREAD_SCOPE = 25
FILES = {"refs": "v3_reference_sample.json", "recall": "v3_recall_sample.json", "stages": "v3_stages_sample.json"}

# Question 4 of the note, part 2: each answer and the planted-error class it matches.
FAULTS = {
    "analogy-made-identity": ["analogy-to-identity (Study B)", "identity-overreach (E1b)"],
    "neighbouring-node": ["near-referent-drift (Study B)"],
    "subject-widened": ["subject-expansion (Study B)"],
    "unrelated-node": ["object-swap (E1b)"],
    "direction-reversed": ["reversal (E1b)"],
    "relation-otherwise-wrong": [],
    "other": [],
}
# Catch rates of the planted classes, Fable 5 as the gate. Study B from
# docs/experiments/study_b/RESULT.json (pre-registered rule); E1b from
# docs/experiments/exp1b_expanded_calibration.md, whose score file is local.
E1B_CAUGHT = {"reversal": (23, 25), "object-swap": (24, 25), "identity-overreach": (21, 25), "voice-flip": (18, 25)}
STUDYB_RESULT = os.path.join(ROOT, "docs", "experiments", "study_b", "RESULT.json")
OTHER_CLASSES = {"hedge-deletion (Study B)": "question 3 against the pipeline's confidence: commitment agreement",
                 "voice-flip (E1b)": "question 2 against the pipeline's voice: voice agreement"}


def wilson(k, n, z=1.96):
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round(100 * (c - h) / d, 1), round(100 * (c + h) / d, 1)]


def wilson_raw(k, n, z=1.96):
    """The Wilson interval as proportions, unrounded."""
    if not n:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def pct(k, n):
    return round(100.0 * k / n, 1) if n else None


def share(values, ok):
    values = list(values)
    k, n = sum(v in ok for v in values), len(values)
    return {"k": k, "n": n, "pct": pct(k, n), "ci95": wilson(k, n)}


def counts(k, n):
    return {"k": k, "n": n}


def percentile_ci(draws):
    draws = sorted(x for x in draws if x is not None)
    if not draws:
        return [None, None]
    return [round(100 * draws[int(0.025 * len(draws))], 1), round(100 * draws[int(0.975 * len(draws)) - 1], 1)]


def weighted_share(rows):
    """rows: (weight, hit)."""
    w = sum(x for x, _ in rows)
    return sum(x for x, h in rows if h) / w if w else None


def rate(items, recs, ok, boot=0):
    """k/n with a Wilson interval, and the weighted estimate; with boot > 0, a
    95% interval for the weighted estimate from a bootstrap that resamples items
    inside each pipeline voice class."""
    ids = [i for i in recs if i in items]
    k = sum(recs[i]["support"] in ok for i in ids)
    rows = [(items[i]["weight"], recs[i]["support"] in ok) for i in ids]
    wp = weighted_share(rows)
    out = {"k": k, "n": len(ids), "pct": pct(k, len(ids)), "ci95": wilson(k, len(ids)),
           "weighted_pct": round(100 * wp, 1) if wp is not None else None}
    if boot:
        by = collections.defaultdict(list)
        for i in ids:
            by[items[i]["pipeline_claim_type"]].append((items[i]["weight"], recs[i]["support"] in ok))
        rng = random.Random(BOOT_SEED)
        strata = [by[v] for v in sorted(by)]
        out["weighted_ci95"] = percentile_ci(
            weighted_share([rng.choice(s) for s in strata for _ in s]) for _ in range(boot))
        out["weighted_ci95_method"] = f"bootstrap within pipeline voice class, {boot} draws, seed {BOOT_SEED}"
    return out


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    po = sum(a == b for a, b in pairs) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def confidence_class(conf):
    """'high', 'medium' or 'low'; a confidence lowered from high counts as what it became."""
    return str(conf or "").split("->")[-1].strip()


def hedge_matches(hedge, conf):
    return (hedge == "yes") == (confidence_class(conf) in ("medium", "low"))


# Reading-time rule, addenda 4 and 5. Damian, 2026-11-26: a reading time over five minutes is
# rejected, since the page may stand open meanwhile; then, after 33 items of reading A, reading B gets its own
# cut of 20 minutes and the 5-minute rule holds for every item of readings A, C and D and of tab
# W, whatever the save date (items 1 to 32 of reading A included). A time over its mode's cut
# leaves the time measure only; the answer stays in every other measure and the record keeps the
# seconds as saved. INVALID_TIMES lists single times found invalid whatever their length: reading
# A item 33, whose page stood open while he answered other questions (2,391 s, saved 2026-11-26
# 08:40:34). The report gives the count left out by reason, and the mean, the median and the total
# of the times kept ("in stats, give average and median, then").
TIME_CUT_SECONDS = 300
RECALL_CUT_SECONDS = 1200
TIME_CUTS = {"refs": TIME_CUT_SECONDS, "stages": TIME_CUT_SECONDS, "wikidata": TIME_CUT_SECONDS,
             "recall": RECALL_CUT_SECONDS}
INVALID_TIMES = {("refs", "author", 33)}


def reading_time(recs, mode=None, reader=None):
    kept, left_out = [], collections.Counter()
    cut = TIME_CUTS.get(mode)
    for item, x in recs.items():
        sec = x.get("seconds")
        if not sec:
            continue
        if (mode, reader, item) in INVALID_TIMES:
            left_out["invalid (addendum 4)"] += 1
        elif cut is not None and sec > cut:
            left_out[f"over {cut} s"] += 1
        else:
            kept.append(sec)
    if not kept and not left_out:
        return None
    out = {"items_timed": len(kept),
           "mean_seconds": round(statistics.mean(kept), 1) if kept else None,
           "median_seconds": statistics.median(kept) if kept else None,
           "total_seconds": sum(kept), "total_hours": round(sum(kept) / 3600, 2),
           "cut_seconds": cut,
           "times_left_out": {"count": sum(left_out.values()), "by_reason": dict(left_out)}}
    return out


def fault_table(recs_iter):
    c = collections.Counter(r.get("fault") for r in recs_iter if r.get("fault"))
    return {f: {"count": c[f], "planted_classes": FAULTS[f]} for f in FAULTS}


def planted_catch_rates():
    """The catch rate of each planted class that a fault answer matches."""
    out = {f"{k} (E1b)": {"caught": a, "n": n, "pct": pct(a, n), "gate": "claude-fable-5",
                          "source": "docs/experiments/exp1b_expanded_calibration.md"}
           for k, (a, n) in E1B_CAUGHT.items()}
    if os.path.exists(STUDYB_RESULT):
        r = json.load(open(STUDYB_RESULT))
        for k, v in r["by_class"].items():
            out[f"{k} (Study B)"] = {"caught": v["caught"], "n": v["n"], "pct": v["pct"], "gate": r.get("gate_model"),
                                     "source": "docs/experiments/study_b/RESULT.json"}
    return out


# ---------- completeness (note, part 10) ----------

def answered(rec, kind):
    """True when the record answers every question its item asks."""
    if kind == "recall":
        return isinstance(rec.get("listed"), list) and all(r.get("match") for r in rec["listed"]) \
            and isinstance(rec.get("graph_judgements"), dict)
    if kind == "ab":
        return all(rec.get(k) for k in ("support_A", "support_B", "voice", "prefer"))
    s = rec.get("support")
    if s not in ("supported", "partly", "not-supported") or rec.get("voice") not in VOICES:
        return False
    if s in SUPPORTED_OR_PARTLY and rec.get("hedge") not in ("yes", "no"):
        return False
    if s in PARTLY_OR_NOT and rec.get("fault") not in FAULTS:
        return False
    if rec.get("fault") == "other" and not str(rec.get("notes") or "").strip():
        return False
    return True


def scope_of(name, recs, sample_n):
    if name.endswith(REREAD):
        return min(REREAD_SCOPE, sample_n)
    firsts = {r.get("scope_first") for r in recs.values()}
    if len(firsts) > 1:
        raise ValueError(f"{name}: records carry different scopes {sorted(map(str, firsts))}")
    f = firsts.pop() if firsts else None
    return min(f, sample_n) if f else sample_n


def incomplete(mode, sample, readers):
    """reader -> the items in scope without a full answer. Empty when every reader is done."""
    items = {it["item"]: it for it in sample["items"]}
    out = {}
    for name, recs in readers.items():
        n = scope_of(name, recs, sample["n"])
        missing = []
        for i in range(1, n + 1):
            kind = "recall" if mode == "recall" else "ab" if items[i].get("ab_order") else "single"
            if i not in recs or not answered(recs[i], kind):
                missing.append(i)
        if missing:
            out[name] = missing
    return out


# ---------- reading A (and D) ----------

def agreement(a, b, field):
    common = [x for x in sorted(set(a) & set(b)) if field in a[x] and field in b[x]]
    pairs = [(a[x][field], b[x][field]) for x in common]
    return {"n": len(pairs), "raw_agreement_pct": pct(sum(p == q for p, q in pairs), len(pairs)),
            "cohens_kappa": kappa(pairs)}


def refs_report(sample, readers, boot=BOOT):
    items = {it["item"]: it for it in sample["items"]}
    out = {"graph_release": sample["graph_release"], "sample_n": sample["n"], "readers": {}}
    for name, recs in readers.items():
        r = {"items_read": len(recs)}
        sup = rate(items, recs, SUPPORTED, boot=boot)
        # the note, part 5: the weighted figure is the headline, the unweighted one is reported beside it
        r["supported_weighted_headline"] = {"pct": sup["weighted_pct"], "ci95": sup["weighted_ci95"],
                                            "interval": sup["weighted_ci95_method"]}
        r["supported_unweighted_beside_it"] = {"k": sup["k"], "n": sup["n"], "pct": sup["pct"], "ci95": sup["ci95"],
                                               "interval": "Wilson 95%"}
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
        r["voice_agreement_by_pipeline_voice"] = {}
        for v in VOICES:
            n = sum(a == v for a, _ in pairs)
            if n:
                kv = sum(a == b for a, b in pairs if a == v)
                r["voice_agreement_by_pipeline_voice"][v] = {"k": kv, "n": n, "pct": pct(kv, n), "ci95": wilson(kv, n)}
        conf = collections.Counter(pairs)
        r["voice_confusion_pipeline_rows_reader_columns"] = {a: {b: conf[(a, b)] for b in VOICES} for a in VOICES}
        hedged = [(rec["hedge"], items[i]["pipeline_confidence"]) for i, rec in recs.items()
                  if rec["support"] in SUPPORTED_OR_PARTLY and rec.get("hedge")]
        kc = sum(hedge_matches(h, c) for h, c in hedged)
        r["commitment_agreement"] = {"k": kc, "n": len(hedged), "pct": pct(kc, len(hedged)),
                                     "ci95": wilson(kc, len(hedged)),
                                     "table_pipeline_confidence_rows_hedge_columns": {
                                         c: {h: sum(1 for hh, cc in hedged if confidence_class(cc) == c and hh == h)
                                             for h in ("yes", "no")} for c in ("high", "medium", "low")}}
        r["fault_kinds"] = fault_table(recs.values())
        t = reading_time(recs, "refs", name)
        if t:
            r["reading_time"] = t
        out["readers"][name] = r
    out["planted_class_catch_rates"] = planted_catch_rates()
    out["planted_classes_without_a_fault_row"] = OTHER_CLASSES
    names = list(readers)
    out["between_readers"] = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = readers[names[i]], readers[names[j]]
            common = sorted(set(a) & set(b))
            entry = {"items_read_by_both": len(common)}
            for field in ("support", "voice", "hedge"):
                entry[field] = agreement(a, b, field)
            agree = [x for x in common if a[x]["support"] == b[x]["support"]]
            entry["supported_where_both_agree_on_support"] = share((a[x]["support"] for x in agree), SUPPORTED)
            key = f"{names[i]} / {names[j]}"
            if names[j] == names[i] + REREAD or names[i] == names[j] + REREAD:
                entry["reading_D"] = True
            out["between_readers"][key] = entry
    return out


# ---------- reading B ----------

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
            r[label] = {"pct": round(100 * point, 1) if point is not None else None,
                        "ci95": percentile_ci(est([rng.choice(v) for v in by.values() for _ in v], blind)
                                              for _ in range(boot))}
        # a check, not a registered figure: the same bootstrap with no strata
        rng = random.Random(BOOT_SEED)
        r["recall_unstratified_bootstrap_check"] = {
            "ci95": percentile_ci(est([rng.choice(rows) for _ in rows]) for _ in range(boot)),
            "method": f"paragraphs resampled across all volumes, {boot} draws, seed {BOOT_SEED}"}
        r["captured_unweighted"] = sum(x[2] for x in rows)
        r["relations_unweighted"] = sum(x[3] for x in rows)
        r["graph_claims_judged"] = dict(collections.Counter(v for x in recs.values()
                                                            for v in x["graph_judgements"].values()))
        r["paragraphs_with_no_relation"] = sum(bool(x.get("no_relation")) for x in recs.values())
        t = reading_time(recs, "recall", name)
        if t:
            r["reading_time"] = t
        out["readers"][name] = r
    return out


# ---------- reading C ----------

REMOVED = ("gate-rejected", "audit-dropped")
STUDYB = "studyb-control"
STAGE_GROUPS = ("gate-rejected", "audit-dropped", "kept-despite-finding", "corrected-node-relation",
                "corrected-voice-confidence", "control", STUDYB)


def stage_answers(item, rec):
    """The reader's support for the claim as proposed, and for a node or relation
    correction the support for the correction and the preference, by side."""
    if "support" in rec:
        return {"proposal": rec["support"]}
    order = rec.get("ab_order") or item.get("ab_order")
    prop, corr = ("A", "B") if order == "proposal-A" else ("B", "A")
    pref = {prop: "proposal", corr: "correction"}.get(rec["prefer"], rec["prefer"])
    return {"proposal": rec[f"support_{prop}"], "correction": rec[f"support_{corr}"], "prefer": pref}


def faulty_parts(item, rec):
    """The parts of a Study B control the reader finds wrong (note, part 3)."""
    parts = []
    if rec["support"] in PARTLY_OR_NOT:
        parts.append("support")
    if rec["voice"] != item["pipeline_claim_type"]:
        parts.append("voice")
    if rec.get("hedge") and not hedge_matches(rec["hedge"], item["pipeline_confidence"]):
        parts.append("hedge")
    return parts


def studyb_report(sample, items, recs):
    meta = sample["studyb"]
    gates = [g["key"] for g in meta["gates"]]
    sb = [i for i in recs if items[i]["group"] == STUDYB]
    faulty = {i: bool(faulty_parts(items[i], recs[i])) for i in sb}
    flagged = [i for i in sb if items[i]["studyb_stratum"] == "flagged"]
    unflagged = [i for i in sb if items[i]["studyb_stratum"] == "unflagged"]
    pop_u = meta["unflagged_population"]
    out = {"read": len(sb), "faulty": sum(faulty.values()),
           "faulty_by_part": dict(collections.Counter(p for i in sb for p in faulty_parts(items[i], recs[i]))),
           "faulty_rule": "support Partly or Not supported, or voice differs from the item's, "
                          "or the hedge answer does not match the item's confidence"}
    ku = sum(faulty[i] for i in unflagged)
    out["unflagged_sample_faulty"] = {**share((faulty[i] for i in unflagged), {True}),
                                      "estimates_population_of": pop_u}
    # clean controls among the unflagged population: point, and the range from the
    # Wilson interval on the sample, scaled by population over sample
    nu = len(unflagged)
    scale = pop_u / nu if nu else None
    cu = nu - ku
    lo, hi = wilson_raw(cu, nu)
    clean_u = {"point": cu * scale if nu else None, "low": pop_u * lo if nu else None,
               "high": pop_u * hi if nu else None}
    out["unflagged_clean_estimate"] = {k: round(v, 2) if v is not None else None for k, v in clean_u.items()}
    out["unflagged_scale"] = f"{pop_u}/{nu}"
    per_gate = {}
    for g in gates:
        fl = [i for i in flagged if g in items[i]["gates_flagged"]]
        kf = sum(faulty[i] for i in fl)
        clean_flagged = [i for i in flagged if not faulty[i]]
        passed_clean = sum(1 for i in clean_flagged if g not in items[i]["gates_flagged"])
        faulty_flagged = [i for i in flagged if faulty[i]]

        def spec(cu_):
            return (passed_clean + cu_) / (len(clean_flagged) + cu_) if (len(clean_flagged) + cu_) else None

        def catch(cu_):
            fu = pop_u - cu_
            return kf / (len(faulty_flagged) + fu) if (len(faulty_flagged) + fu) else None

        if nu:
            sp = {"point": spec(clean_u["point"]), "range": sorted([spec(clean_u["low"]), spec(clean_u["high"])])}
            ca = {"point": catch(clean_u["point"]), "range": sorted([catch(clean_u["low"]), catch(clean_u["high"])])}
        else:
            sp = ca = {"point": None, "range": [None, None]}
        r100 = lambda x: round(100 * x, 1) if x is not None else None  # noqa: E731
        per_gate[g] = {
            "flagged": len(fl), "flagged_and_faulty": {**share((faulty[i] for i in fl), {True})},
            "corrected_specificity_pct": {"point": r100(sp["point"]), "range": [r100(x) for x in sp["range"]]},
            "catch_rate_pct": {"point": r100(ca["point"]), "range": [r100(x) for x in ca["range"]]},
        }
    out["per_gate"] = per_gate
    by_n = {}
    for k in range(len(gates) + 1):
        ids = [i for i in sb if len(items[i]["gates_flagged"]) == k]
        by_n[str(k)] = counts(sum(faulty[i] for i in ids), len(ids))
    out["faulty_by_number_of_gates_flagging"] = by_n
    return out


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
             "rejected_not_supported": share(prop["gate-rejected"], {"not-supported"}),
             "dropped_not_supported": share(prop["audit-dropped"], {"not-supported"}),
             "controls_not_supported": share(prop["control"], {"not-supported"}),
             "kept_despite_finding_partly_or_not": share(prop["kept-despite-finding"], PARTLY_OR_NOT),
             "by_group": {}}
        lab = collections.defaultdict(collections.Counter)
        for i, rec in recs.items():
            if items[i]["group"] == "audit-dropped":
                lab[items[i]["drop_label"]][rec["support"]] += 1
        r["dropped_by_label_counts"] = {k: dict(v) for k, v in sorted(lab.items())}
        # the two corrected groups: counts, no rate (each is under 20)
        side = collections.Counter((a["proposal"], a["correction"]) for a in pairs)
        r["reworded_corrections_counts"] = {
            "n": len(pairs), "prefer_correction": sum(a["prefer"] == "correction" for a in pairs),
            "preference": dict(collections.Counter(a["prefer"] for a in pairs)),
            "support_proposal_rows_correction_columns": {
                p: {c: side[(p, c)] for c in ("supported", "partly", "not-supported")}
                for p in ("supported", "partly", "not-supported")}}
        rl = [i for i in recs if items[i]["group"] == "corrected-voice-confidence"]
        vc = [i for i in rl if items[i]["label_corrected"]["claim_type"] != items[i]["label_proposed"]["claim_type"]]
        cc = [i for i in rl if items[i]["label_corrected"]["confidence"] != items[i]["label_proposed"]["confidence"]]
        cc_asked = [i for i in cc if recs[i].get("hedge")]

        def all_match(i):
            it, rec = items[i], recs[i]
            ok = True
            if i in vc:
                ok &= rec["voice"] == it["label_corrected"]["claim_type"]
            if i in cc:
                ok &= bool(rec.get("hedge")) and hedge_matches(rec["hedge"], it["label_corrected"]["confidence"])
            return ok
        # Counted apart, never as a mismatch (registration note, part 5): an item whose confidence
        # changed but which has no hedge answer (judged Not supported), and an item whose confidence
        # change the hedge answer cannot show (medium -> low, say: yes fits both).
        no_hedge = [i for i in cc if not recs[i].get("hedge")]
        cannot_tell = [i for i in cc if recs[i].get("hedge") and
                       hedge_matches("yes", items[i]["label_corrected"]["confidence"])
                       == hedge_matches("yes", items[i]["label_proposed"]["confidence"])
                       and hedge_matches("no", items[i]["label_corrected"]["confidence"])
                       == hedge_matches("no", items[i]["label_proposed"]["confidence"])]
        apart = set(no_hedge) | set(cannot_tell)
        scored = [i for i in rl if i not in apart]
        r["relabelled_corrections_counts"] = {
            "n": len(rl),
            "matches_label_after_correction": sum(all_match(i) for i in scored),
            "does_not_match": sum(not all_match(i) for i in scored),
            "apart_no_hedge_answer": len(no_hedge),
            "apart_hedge_cannot_show_the_change": len([i for i in cannot_tell if i not in no_hedge]),
            "voice_changed": counts(sum(recs[i]["voice"] == items[i]["label_corrected"]["claim_type"] for i in vc), len(vc)),
            "confidence_changed": {**counts(sum(hedge_matches(recs[i]["hedge"], items[i]["label_corrected"]["confidence"])
                                                for i in cc_asked), len(cc)),
                                   "hedge_not_asked": len(cc) - len(cc_asked),
                                   # medium -> low, say: the hedge answer is yes for both, so it cannot
                                   # tell the label after correction from the one before
                                   "same_hedge_answer_before_and_after": sum(
                                       hedge_matches("yes", items[i]["label_corrected"]["confidence"])
                                       == hedge_matches("yes", items[i]["label_proposed"]["confidence"]) for i in cc)},
            "rule": "an item matches when every label the gate changed matches the reader's answer: voice against "
                    "the corrected claim type, hedge against the corrected confidence. Items with no hedge answer "
                    "(judged Not supported) and items whose confidence change the hedge answer cannot show are "
                    "counted apart, not as mismatches"}
        for g in STAGE_GROUPS:
            if not prop[g]:
                continue
            r["by_group"][g] = {"answers": dict(collections.Counter(prop[g]))}
        single = [rec for rec in recs.values() if "support" in rec]
        r["fault_kinds"] = fault_table(single)
        r["fault_kinds_by_group"] = {g: dict(collections.Counter(recs[i]["fault"] for i in recs
                                                                 if items[i]["group"] == g and recs[i].get("fault")))
                                     for g in STAGE_GROUPS}
        if any(items[i]["group"] == STUDYB for i in recs):
            r["studyb_controls"] = studyb_report(sample, items, recs)
        t = reading_time(recs, "stages", name)
        if t:
            r["reading_time"] = t
        out["readers"][name] = r
    out["planted_class_catch_rates"] = planted_catch_rates()
    return out


def load_readers(mode, review=None):
    out = {}
    for path in sorted(glob.glob(os.path.join(review or REVIEW, f"v3_{mode}_*.json"))):
        name = os.path.basename(path)[len(f"v3_{mode}_"):-5]
        if name != "sample" and not name.startswith("smoke"):
            out[name] = {r["item"]: r for r in json.load(open(path))}
    return out


# ---------- the Wikidata check (tab W): outside the registered measures ----------

WIKIDATA_FILE = "v3_wikidata_check_sample.json"
WIKIDATA_PARTS = {"b": "accepted on thin evidence", "c": "seeded sample"}


def load_wikidata_readers(review=None):
    out = {}
    for path in sorted(glob.glob(os.path.join(review or REVIEW, "v3_wikidata_*.json"))):
        name = os.path.basename(path)[len("v3_wikidata_"):-5]
        if not name.endswith("_sample") and not name.startswith("smoke"):
            out[name] = {r["item"]: r for r in json.load(open(path))}
    return out


def wikidata_answered(rec):
    return rec.get("verdict") == "right" or (rec.get("verdict") == "wrong"
                                             and bool(str(rec.get("notes") or "").strip()))


def wikidata_incomplete(sample, readers):
    """reader -> the items without a full answer. Empty when every reader is done."""
    out = {}
    for name, recs in readers.items():
        missing = [i for i in range(1, sample["n"] + 1) if i not in recs or not wikidata_answered(recs[i])]
        if missing:
            out[name] = missing
    return out


def wikidata_report(sample, readers):
    items = {it["item"]: it for it in sample["items"]}
    out = {"check": "wikidata", "registered": False,
           "note": "A separate check of tools/linking/wikidata_links.json, outside the registration note.",
           "source_sha256": sample["source_sha256"], "seed": sample["seed"], "readers": {}}
    for name, recs in readers.items():
        parts = {}
        for p, title in WIKIDATA_PARTS.items():
            ids = [i for i, it in items.items() if it["part"] == p]
            parts[p] = {"title": title, "n": len(ids),
                        "right": sum(1 for i in ids if recs[i]["verdict"] == "right"),
                        "wrong": sum(1 for i in ids if recs[i]["verdict"] == "wrong")}
        wrong = [{"item": i, "part": items[i]["part"], "kind": items[i]["kind"], "key": items[i]["key"],
                  "label": items[i]["label"], "qid": items[i]["qid"], "wikidata_label": items[i]["wikidata_label"],
                  "notes": recs[i].get("notes", "")}
                 for i in sorted(items) if recs[i]["verdict"] == "wrong"]
        out["readers"][name] = {"parts": parts,
                                "total": {"n": len(items), "right": sum(v["right"] for v in parts.values()),
                                          "wrong": len(wrong)},
                                "wrong": wrong, "reading_time": reading_time(recs, "wikidata", name)}
    return out


def wikidata_main(time_only=False):
    sample = json.load(open(os.path.join(REVIEW, WIKIDATA_FILE), encoding="utf-8"))
    readers = load_wikidata_readers()
    if not readers:
        sys.exit("no records for the Wikidata check yet")
    if time_only:
        print(json.dumps({name: {"items_saved": len(recs), "reading_time": reading_time(recs, "wikidata", name)}
                          for name, recs in readers.items()}, indent=1))
        return
    gaps = wikidata_incomplete(sample, readers)
    if gaps:
        sys.exit("Refusing: the Wikidata check is not complete. Items without a full answer: "
                 + "; ".join(f"{k}: {len(v)} ({', '.join(map(str, v[:12]))}{', ...' if len(v) > 12 else ''})"
                             for k, v in gaps.items())
                 + ". Use --time-only for reading time.")
    print(json.dumps(wikidata_report(sample, readers), indent=1, ensure_ascii=False))


# ---------- the audit rulings (tab R): outside the registered measures, applied to nothing ----------

AUDIT_FILE = "v3_audit_rulings_sample.json"
AUDIT_CHANGES = ("drop-reference", "correct-claim-type", "correct-relation-or-object", "correct-quote")


def audit_answered(rec, item=None):
    # Keep (overrule) needs a reason, except on an item whose sample holds no default
    # reason for Keep: the server's rule (tools/review/server.py), which saved item 8 so.
    if rec.get("ruling") == "overrule":
        return bool(str(rec.get("reason") or "").strip()) or (item is not None and not item.get("keep_default", True))
    if rec.get("ruling") == "uphold" and rec.get("change") in AUDIT_CHANGES:
        return rec["change"] == "drop-reference" or bool(str(rec.get("detail") or "").strip())
    return False


def audit_incomplete(sample, readers):
    """reader -> the items without a full ruling. Empty when every reader is done."""
    out = {}
    items = {it["item"]: it for it in sample["items"]}
    for name, recs in readers.items():
        missing = [i for i in range(1, sample["n"] + 1) if i not in recs or not audit_answered(recs[i], items.get(i))]
        if missing:
            out[name] = missing
    return out


def audit_report(sample, readers):
    items = {it["item"]: it for it in sample["items"]}
    out = {"check": "audit_rulings", "registered": False, "audit": sample["audit"],
           "audit_commit": sample["audit_commit"], "audit_sha256": sample["audit_sha256"],
           "applied": "nothing: the rulings go to seed.json in a later step, on Damian's go",
           "readers": {}}
    for name, recs in readers.items():
        rows = []
        for i in sorted(items):
            it, rec = items[i], recs[i]
            row = {k: it[k] for k in ("item", "audit_n", "claim_id", "edge_index", "ref_index", "subject",
                                      "relation", "object", "volume", "paragraph", "claim_type", "confidence",
                                      "finding_kind")}
            row["ruling"] = rec["ruling"]
            if rec["ruling"] == "uphold":
                row.update({"change": rec["change"], "detail": rec.get("detail", "")})
            else:
                row["reason"] = rec["reason"]
            rows.append(row)
        out["readers"][name] = {
            "upheld": sum(r["ruling"] == "uphold" for r in rows),
            "overruled": sum(r["ruling"] == "overrule" for r in rows),
            "by_kind": {k: dict(collections.Counter(r["ruling"] for r in rows if r["finding_kind"] == k))
                        for k in sorted({r["finding_kind"] for r in rows})},
            "changes": dict(collections.Counter(r["change"] for r in rows if r["ruling"] == "uphold")),
            "rulings": rows}
    return out


def audit_main():
    sample = json.load(open(os.path.join(REVIEW, AUDIT_FILE), encoding="utf-8"))
    readers = load_readers("audit_rulings")
    if not readers:
        sys.exit("no rulings on the audit findings yet")
    gaps = audit_incomplete(sample, readers)
    if gaps:
        sys.exit("Refusing: the audit rulings are not complete. Items without a full ruling: "
                 + "; ".join(f"{k}: {len(v)} ({', '.join(map(str, v))})" for k, v in gaps.items()))
    print(json.dumps(audit_report(sample, readers), indent=1, ensure_ascii=False))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    time_only = "--time-only" in argv
    argv = [a for a in argv if a != "--time-only"]
    if argv and argv[0] == "wikidata":
        return wikidata_main(time_only)
    if argv and argv[0] == "audit-rulings":
        return audit_main()
    mode = argv[0] if argv and argv[0] in FILES else "refs"
    sample = json.load(open(os.path.join(REVIEW, FILES[mode])))
    readers = load_readers(mode)
    if not readers:
        sys.exit("no reader records yet")
    if time_only:
        print(json.dumps({name: {"items_saved": len(recs), "reading_time": reading_time(recs, mode, name)}
                          for name, recs in readers.items()}, indent=1))
        return
    gaps = incomplete(mode, sample, readers)
    if gaps:
        sys.exit("Refusing: a reading is not complete (registration note, part 10). Items without a full answer: "
                 + "; ".join(f"{k}: {len(v)} ({', '.join(map(str, v[:12]))}{', ...' if len(v) > 12 else ''})"
                             for k, v in gaps.items())
                 + ". Use --time-only for reading time.")
    report = {"refs": refs_report, "recall": recall_report, "stages": stages_report}[mode](sample, readers)
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
