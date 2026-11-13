#!/usr/bin/env python3
"""Stage-by-stage counts of the mining pipeline, from records only.

  python3 tools/findings/ablation.py                  # the table as JSON, v2.4.0
  python3 tools/findings/ablation.py --summary        # overall and per volume only
  python3 tools/findings/ablation.py --write-expected

Stages, counted in references:
  proposed -> after pre-check -> gate -> after gate -> audit -> passed by the
  audit -> after adjudication -> merged

Inputs, and nothing else:
  git show <release>:pipeline/state.json        batch list, windows, result prose
  git show <release>:seed.json                  merged references and their stamps
  git show <release>:pipeline/batches/*.json    July 2026 candidates and gate verdicts
  tools/findings/ablation_counts.json           counts reduced from the gitignored
                                                pipeline/work by extract_ablation_counts.py

A stage with no record is null, and the window's `missing` list says why. No
count is inferred from a neighbouring stage. ABLATION.md documents the record
map and every rule used here; tests/test_ablation.py requires the output to
equal expected_ablation_<release>.json.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RELEASE = "v2.4.0"
COUNTS = os.path.join(HERE, "ablation_counts.json")
VOLUME_ORDER = ["5", "6", "7", "8", "9i", "9ii", "11", "12", "13", "14", "16", "12+14"]
# july-tracked: CW 14 candidate sets and cw8_candidates1, records under pipeline/batches
# staged: b-union-1/2 and b-cw9ii-1..7, stage-1 and stage-2 gate files
# staged-first-pass: b-cw12-1..9 and b-cw13-1..7 of the first pass
# windowed: pre-check, gate, cross-vendor, merge script (b-cw9i-1 to b-cw6-5)
# trilogy-second-pass: the same with an adjudication file (b-cw14-*, *-pass2)
GENERATION_ORDER = ["july-tracked", "staged-first-pass", "staged", "windowed", "trilogy-second-pass"]
# Eras (ABLATION.md, "Eras"): by the batch's place in state.json's batch list, which
# is the order the batches ran. The windowed b-* batches begin at b-cw12-1; the form
# rule binds from b-cw9ii-3; the second pass is the -pass2 ids and the b-cw14-* ids.
ERA_ORDER = ["july", "windowed-pre-form-rule", "form-rule", "second-pass"]
FIRST_WINDOWED = "b-cw12-1"
FIRST_FORM_RULE = "b-cw9ii-3"


ERA_RULES = {
    "july": "before b-cw12-1 in state.json: the CW 14 candidate sets and cw8_candidates1",
    "windowed-pre-form-rule": "b-cw12-1 up to b-cw9ii-2 in state.json order, before the form rule",
    "form-rule": "b-cw9ii-3 onward in state.json order, first pass",
    "second-pass": "the trilogy second pass from 2026-11-11: b-cw14-* and *-pass2",
}


def eras(batch_ids):
    """Era label for every batch id in state.json order."""
    ids = list(batch_ids)
    i_win, i_form = ids.index(FIRST_WINDOWED), ids.index(FIRST_FORM_RULE)
    out = {}
    for i, bid in enumerate(ids):
        if bid.endswith("-pass2") or re.match(r"b-cw14-\d+$", bid):
            out[bid] = "second-pass"
        elif i < i_win:
            out[bid] = "july"
        elif i < i_form:
            out[bid] = "windowed-pre-form-rule"
        else:
            out[bid] = "form-rule"
    return out
# the trilogy second pass began on 2026-11-11 (pipeline/mining/trilogy_windows.json);
# its CW 12 and CW 13 windows reuse the first pass's batch names in their audit
# stamps, so a stamp's date says which pass wrote it
SECOND_PASS_FROM = "2026-11-11"
AUDIT_PASS = {"PASS", "SUPPORTED"}
GATE_DROP = {"FALSE"}
NOT_MINING = re.compile(r"^(exp|retro-stamp|xv-)")

_cache: dict = {}


def git_show(release, path):
    key = (release, path)
    if key not in _cache:
        r = subprocess.run(["git", "show", f"{release}:{path}"], cwd=ROOT, capture_output=True)
        _cache[key] = r.stdout if r.returncode == 0 else None
    return _cache[key]


def git_json(release, path):
    raw = git_show(release, path)
    return None if raw is None else json.loads(raw)


def sha(release, path):
    return hashlib.sha256(git_show(release, path)).hexdigest()


# ------------------------------------------------------------ tracked records

STAMP_PATTERNS = [
    (re.compile(r"pre-merge, (b-[a-z0-9-]+), ([A-Za-z-]+), (\d{4}-\d{2}-\d{2})"), ""),
    (re.compile(r"post-merge repair, (b-[a-z0-9-]+), ([A-Za-z-]+), (\d{4}-\d{2}-\d{2})"), "post-merge:"),
    (re.compile(r"\((b-[a-z0-9-]+) post-merge check, (\d{4}-\d{2}-\d{2})"), "post-merge:")]


def stamp_of(ref):
    """(batch name, second pass?, label) for a reference whose audit stamp names a
    window, else None."""
    s = str(ref.get("crossvendor_checked") or "")
    for pat, prefix in STAMP_PATTERNS:
        m = pat.search(s)
        if m:
            if len(m.groups()) == 3:
                name, lab, date = m.groups()
            else:
                (name, date), lab = m.groups(), "CHECKED"
            # only the CW 12 and CW 13 names were used by both passes
            second = bool(re.match(r"b-cw1[23]-\d+$", name)) and date >= SECOND_PASS_FROM
            return name, second, prefix + lab
    return None


def stamps(seed):
    """Per batch name and pass: how many references at the tag carry its audit stamp,
    by the label the stamp records."""
    out = collections.defaultdict(collections.Counter)
    for e in seed["edges"]:
        for r in e.get("references") or []:
            st = stamp_of(r)
            if st:
                out[(st[0], st[1])][st[2]] += 1
    return out


def stamp_classes(seed):
    """Every reference at the tag by the kind of audit stamp it carries."""
    c = collections.Counter()
    for e in seed["edges"]:
        for r in e.get("references") or []:
            s = r.get("crossvendor_checked")
            if not s:
                c["no stamp"] += 1
            elif re.search(r"pre-merge, b-", s):
                c["pre-merge audit, names a window"] += 1
            elif re.search(r"post-merge repair, b-|\(b-[a-z0-9-]+ post-merge check", s):
                c["post-merge audit, names a window"] += 1
            elif "xv-trilogy-july" in s:
                c["post-merge due diligence, xv-trilogy-july"] += 1
            elif "E7 full-volume audit" in s:
                c["E7 full-volume audit"] += 1
            elif "E6 stratified audit" in s:
                c["E6 stratified audit"] += 1
            elif "retro-stamp" in s:
                c["retro-stamp sweep"] += 1
            elif "(" not in s:
                c["model name only"] += 1
            else:
                c["other"] += 1
    return dict(sorted(c.items()))


def tracked_refs(doc):
    n = 0
    for e in doc.get("candidate_edges") or doc.get("candidates") or []:
        n += len(e["references"]) if "references" in e else 1
    return n


def gate_diff(cands, verdicts):
    """Correction kinds of a July gate file: a field counts when the gate's
    correction gives it a value different from the candidate's."""
    edges = cands.get("candidate_edges") or []
    kinds = collections.Counter()
    for v in verdicts:
        c = v.get("correction") or {}
        if not isinstance(c, dict) or not c:
            continue
        n = v.get("n")
        e = edges[n - 1] if isinstance(n, int) and 0 < n <= len(edges) else {}
        r = (e.get("references") or [e.get("reference") or {}])[0]
        for k, val in c.items():
            have = e.get(k, r.get(k))
            if val not in (None, "") and val != have:
                kinds[k] += 1
    return dict(sorted(kinds.items()))


def prose_counts(result):
    """The two numbers the site's method page reads from a batch's result prose,
    with web/build-atlas.mjs's own patterns (first match each)."""
    p = re.search(r"Mined\s+\d+\s*candidates?/(\d+)\s*refs", result or "", re.I)
    m = re.search(r"\+(\d+)\s*refs", result or "", re.I)
    return (int(p[1]) if p else None), (int(m[1]) if m else None)


def volume_of(b):
    m = re.match(r"\s*CW\s*([0-9]+i*)", b.get("window") or "")
    if m:
        return m[1]
    m = re.match(r"(?:b-)?cw([0-9]+i*)[-_]", b["id"])
    if m:
        return m[1]
    return None


# ------------------------------------------------------------------ the table

def verdict_split(verdicts, keep):
    if verdicts is None:
        return None, None
    a = sum(v for k, v in verdicts.items() if k in keep)
    return a, sum(verdicts.values()) - a


def row(b, local, tracked, st, release, era=None):
    bid = b["id"]
    base = bid[:-len("-pass2")] if bid.endswith("-pass2") else bid
    loc = local.get(bid) or {}
    gen = loc.get("generation") or "july-tracked"
    second = bid.endswith("-pass2")
    missing = list(loc.get("missing") or [])
    notes = [f"{k}: {v}" for k, v in sorted(loc.items()) if k.endswith("window_note")]
    r = {"id": bid, "window": b.get("window"), "volume": volume_of(b), "generation": gen, "era": era}

    # proposals and pre-check
    proposed, prechecked = loc.get("proposed"), loc.get("prechecked")
    gate = loc.get("gate")
    t = tracked.get(bid) or {}
    if proposed is None and "proposed" in t:
        proposed = t["proposed"]
        missing = [m for m in missing if not m.startswith("proposals")]
    if gate is None and "gate" in t:
        gate = t["gate"]
        missing = [m for m in missing if not m.startswith("gate:")]
    if "volume" in t:
        r["volume"] = t["volume"]
    if gen == "july-tracked":
        r["generation"] = "july-tracked"
        if proposed is None:
            missing.append("proposals: no candidates file")
        missing.append("pre-check: the July pipeline records none per batch")
        if gate is None:
            missing.append("gate: no gate verdict file")
        missing.append("audit: no per-batch cross-vendor record (later whole-volume audits stamp references, not batches)")
        missing.append("adjudication: none recorded per batch")
    r["proposed"] = proposed
    r["after_precheck"] = prechecked

    # gate
    r["gate_records"] = gate["records"] if gate else None
    r["gate_verdicts"] = gate["verdicts"] if gate else None
    corrections = dict(gate.get("corrections") or {}) if gate else {}
    if loc.get("stage2"):
        for k, v in loc["stage2"]["issues"].items():
            corrections["stage2:" + k] = corrections.get("stage2:" + k, 0) + v
    r["gate_correction_kinds"] = dict(sorted(corrections.items())) if gate else None
    if gate and set(gate["verdicts"]) <= {"TRUE", "CORRECTED", "FALSE"}:
        after_gate = gate["records"] - sum(gate["verdicts"].get(k, 0) for k in GATE_DROP)
    else:
        after_gate = loc.get("after_gate_record")
        if gate and after_gate is None and gen != "july-tracked":
            missing.append("after gate: the gate's labels do not decide what survived and no post-gate file exists")
        if gen == "july-tracked" and gate:
            missing.append("after gate: SUPPORTED/PARTIAL/WRONG labels do not decide what survived and no post-gate file exists")
    r["after_gate"] = after_gate

    # audit
    audit = loc.get("audit")
    r["audit_records"] = audit["records"] if audit else None
    r["audit_verdicts"] = audit["verdicts"] if audit else None
    passed, flagged = verdict_split(audit["verdicts"] if audit else None, AUDIT_PASS)
    r["after_audit"] = passed
    r["audit_flagged"] = flagged

    # adjudication
    rep = loc.get("replay")
    if rep:
        r["adjudication_outcomes"] = {k: v for k, v in rep["outcomes"].items()
                                      if k not in ("audit-pass", "gate-dropped")}
        r["after_adjudication"] = rep["kept"]
        r["adjudication_record"] = loc.get("adjudication_record")
    else:
        r["adjudication_outcomes"] = None
        r["after_adjudication"] = loc.get("after_adjudication_record")
        r["adjudication_record"] = None

    # merged: references at the tag that carry this window's audit stamp
    s = st.get((base, second)) if gen != "july-tracked" else None
    if gen == "july-tracked" or bid in ("b-cw12-1", "b-cw12-2", "b-cw12-3", "b-cw12-4", "b-union-1"):
        r["merged"] = None
        r["merged_stamps"] = None
        missing.append("merged: references from this batch carry no stamp naming it, so they cannot be counted per batch")
    else:
        r["merged"] = sum(s.values()) if s else 0
        r["merged_stamps"] = dict(sorted(s.items())) if s else {}
    mined, plus = prose_counts(b.get("result"))
    r["prose_mined_refs"], r["prose_plus_refs"] = mined, plus

    # checks: counts that should agree and do not
    issues = []

    def check(cond, text):
        if cond:
            issues.append(text)

    if proposed is not None and prechecked is not None:
        check(prechecked > proposed, f"after pre-check {prechecked} exceeds proposed {proposed}")
    if prechecked is not None and r["gate_records"] is not None and gen != "staged":
        check(r["gate_records"] != prechecked, f"gate has {r['gate_records']} verdicts for {prechecked} pre-checked references")
    if after_gate is not None and r["audit_records"] is not None:
        check(r["audit_records"] != after_gate, f"audit has {r['audit_records']} verdicts for {after_gate} references after the gate")
    if r["after_adjudication"] is not None and r["merged"] is not None:
        check(r["after_adjudication"] != r["merged"],
              f"after adjudication {r['after_adjudication']}, but {r['merged']} references at {release} carry this window's stamp")
    if rep:
        for k in ("no-gate-verdict", "no-audit-verdict", "unadjudicated", "finding-no-adjudication-record"):
            check(rep["outcomes"].get(k), f"replay: {rep['outcomes'].get(k)} references {k}")
        check(rep["gate_records_unused"], f"replay: {rep['gate_records_unused']} gate verdicts match no pre-checked reference")
        check(rep["audit_records_unused"], f"replay: {rep['audit_records_unused']} audit verdicts match no gated reference")
        if r["merged_stamps"] is not None:
            p = r["merged_stamps"].get("PASS", 0)
            check(p != rep["outcomes"].get("audit-pass", 0),
                  f"{rep['outcomes'].get('audit-pass', 0)} audit PASS verdicts, {p} PASS stamps at {release}")
    if mined is not None and proposed is not None:
        check(mined != proposed, f"result prose says {mined} references mined, the proposals file holds {proposed}")
    if plus is not None and r["merged"] is not None:
        check(plus != r["merged"], f"result prose says +{plus} refs, {r['merged']} references at {release} carry the stamp")
    if loc.get("deferred_records"):
        notes.append(f"{loc['deferred_records']} reference deferred to a later Fable-family ruling (deferred_for_fable.json)")
    if loc.get("second_run_unmerged"):
        notes.append("a second, unmerged gate and audit run is on file (SECONDPASS_UNMERGED); the merged run's gate file is not")

    stage_vals = [proposed, prechecked, r["gate_records"], after_gate, r["audit_records"],
                  r["after_audit"], r["after_adjudication"], r["merged"]]
    if all(v is None for v in stage_vals[:7]):
        status = "missing"
    elif issues:
        status = "inconsistent"
    elif any(v is None for v in stage_vals):
        status = "partial"
    else:
        status = "complete"
    r["status"] = status
    r["issues"] = issues
    r["missing"] = sorted(set(missing))
    r["notes"] = notes
    return r


STAGES = ["proposed", "after_precheck", "gate_records", "after_gate", "audit_records",
          "after_audit", "after_adjudication", "merged"]


def aggregate(rows):
    """Two views of a group of windows. `funnel` sums only the windows whose every
    stage has a count, so each step compares the same windows. `columns` sums each
    stage over every window that has it and says how many windows that is."""
    full = [r for r in rows if all(r[s] is not None for s in STAGES)]
    funnel = {s: sum(r[s] for r in full) for s in STAGES}
    funnel["windows"] = len(full)
    cols = {}
    for s in STAGES:
        have = [r[s] for r in rows if r[s] is not None]
        cols[s] = {"sum": sum(have), "windows": len(have)}
    gate_v, audit_v, adj, kinds = (collections.Counter() for _ in range(4))
    for r in rows:
        gate_v.update(r["gate_verdicts"] or {})
        audit_v.update(r["audit_verdicts"] or {})
        adj.update(r["adjudication_outcomes"] or {})
        kinds.update(r["gate_correction_kinds"] or {})
    status = collections.Counter(r["status"] for r in rows)
    return {"windows": len(rows), "status": dict(sorted(status.items())),
            "funnel_complete_windows": funnel, "columns": cols,
            "gate_verdicts": dict(sorted(gate_v.items())), "audit_verdicts": dict(sorted(audit_v.items())),
            "adjudication_outcomes": dict(sorted(adj.items())),
            "gate_correction_kinds": dict(sorted(kinds.items()))}


def tracked_july(release):
    """The July 2026 records under pipeline/batches, read at the tag."""
    out = {}
    listing = subprocess.run(["git", "ls-tree", "--name-only", release, "pipeline/batches/"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
    files = {os.path.basename(p): p for p in listing}
    orphans = []
    for name, path in files.items():
        m = re.match(r"cw14_candidates(\d+)\.json$", name)
        if m:
            bid = f"cw14_candidates{m[1]}"
            cands = git_json(release, path)
            rec = {"proposed": tracked_refs(cands), "volume": "14", "files": [path]}
            gpath = files.get(f"gate{m[1]}_verdicts.json")
            if gpath:
                v = git_json(release, gpath)
                rec["gate"] = {"records": len(v), "verdicts": dict(sorted(collections.Counter(x["verdict"] for x in v).items())),
                               "corrections": gate_diff(cands, v)}
                rec["files"].append(gpath)
            out[bid] = rec
    for n in sorted({re.match(r"gate(\d+)_", k)[1] for k in files if re.match(r"gate\d+_verdicts", k)}, key=int):
        if f"cw14_candidates{n}.json" not in files:
            orphans.append(f"pipeline/batches/gate{n}_verdicts.json")
    c = git_json(release, "pipeline/batches/cw8_candidates1.json")
    out["cw8_candidates1"] = {"proposed": tracked_refs(c), "volume": "8", "files": ["pipeline/batches/cw8_candidates1.json"]}
    for bid in ("b-cw12-1", "b-cw12-2", "b-cw12-3", "b-cw12-4", "b-union-1", "b-union-2"):
        cpath = f"pipeline/batches/{bid}_candidates.json"
        if cpath[len("pipeline/batches/"):] not in files:
            continue
        cands = git_json(release, cpath)
        rec = {"proposed": tracked_refs(cands), "files": [cpath]}
        vols = {str(r["volume"]) for e in cands["candidate_edges"]
                for r in (e.get("references") or [e.get("reference")])}
        rec["volume"] = "+".join(sorted(vols, key=lambda v: VOLUME_ORDER.index(v))) if len(vols) > 1 else vols.pop()
        vpath = f"pipeline/batches/{bid}_verdicts.json"
        if vpath[len("pipeline/batches/"):] in files:
            v = git_json(release, vpath)
            rec["gate"] = {"records": len(v), "verdicts": dict(sorted(collections.Counter(x["verdict"] for x in v).items())),
                           "corrections": gate_diff(cands, v)}
            rec["files"].append(vpath)
        out[bid] = rec
    return out, orphans


def run(release=DEFAULT_RELEASE):
    state = git_json(release, "pipeline/state.json")
    seed = git_json(release, "seed.json")
    with open(COUNTS, "rb") as f:
        counts_raw = f.read()
    counts = json.loads(counts_raw)
    local = counts["batches"]
    tracked, orphans = tracked_july(release)
    st = stamps(seed)
    era = eras(b["id"] for b in state["batches"])
    rows = [row(b, local, tracked, st, release, era[b["id"]]) for b in state["batches"]
            if str(b.get("status", "")).startswith("merged") and not NOT_MINING.match(b["id"])]

    by_vol = collections.defaultdict(list)
    for r in rows:
        by_vol[r["volume"]].append(r)
    volumes = {v: aggregate(by_vol[v]) for v in VOLUME_ORDER if v in by_vol}
    by_gen = collections.defaultdict(list)
    for r in rows:
        by_gen[r["generation"]].append(r)
    generations = {g: aggregate(by_gen[g]) for g in GENERATION_ORDER if g in by_gen}
    by_era = collections.defaultdict(list)
    for r in rows:
        by_era[r["era"]].append(r)
    era_rows = {e: {"rule": ERA_RULES[e], "batches": [r["id"] for r in by_era[e]], **aggregate(by_era[e])}
                for e in ERA_ORDER if e in by_era}

    # the site's figure, recomputed the way web/build-atlas.mjs computes it, and the
    # same windows counted from the records instead of the prose
    site = [r for r in rows if r["prose_mined_refs"] is not None and r["prose_plus_refs"] is not None]
    rec_prop = [r["proposed"] for r in site if r["proposed"] is not None]
    rec_merged = [r["merged"] for r in site if r["merged"] is not None]
    site_figure = {
        "method": "web/build-atlas.mjs: merged batches whose result prose matches both "
                  "'Mined N candidates/M refs' and '+K refs'; sum of M and of K",
        "windows": len(site),
        "proposed_from_prose": sum(r["prose_mined_refs"] for r in site),
        "merged_from_prose": sum(r["prose_plus_refs"] for r in site),
        "same_windows_from_records": {
            "proposed": sum(rec_prop), "windows_with_proposals_file": len(rec_prop),
            "merged_stamps": sum(rec_merged), "windows_with_stamps": len(rec_merged)},
        "windows_where_prose_and_records_differ": [
            {"id": r["id"], "prose_mined": r["prose_mined_refs"], "proposals_file": r["proposed"],
             "prose_plus": r["prose_plus_refs"], "stamped": r["merged"]}
            for r in site if r["proposed"] != r["prose_mined_refs"] or r["merged"] != r["prose_plus_refs"]],
    }
    graph_refs = sum(len(e.get("references") or []) for e in seed["edges"])
    vol_refs = collections.Counter(str(r["volume"]) for e in seed["edges"] for r in e.get("references") or [])
    by_status = collections.defaultdict(list)
    for r in rows:
        by_status[r["status"]].append(r["id"])
    return {
        "release": release,
        "inputs": {"state_sha256": sha(release, "pipeline/state.json"),
                   "seed_sha256": sha(release, "seed.json"),
                   "counts_sha256": hashlib.sha256(counts_raw).hexdigest(),
                   "counts_release": counts.get("release")},
        "graph": {"references": graph_refs, "references_by_volume": {v: vol_refs[v] for v in VOLUME_ORDER if v in vol_refs},
                  "references_by_audit_stamp": stamp_classes(seed)},
        "overall": aggregate(rows),
        "by_volume": volumes,
        "by_generation": generations,
        "by_era": era_rows,
        "windows_by_status": {k: by_status[k] for k in ("complete", "partial", "inconsistent", "missing")},
        "site_figure": site_figure,
        "orphan_records": orphans,
        "windows": rows,
    }


def summary(out):
    keep = ("release", "inputs", "graph", "overall", "by_volume", "by_generation", "by_era", "site_figure")
    s = {k: out[k] for k in keep}
    s["problem_windows"] = [{"id": r["id"], "status": r["status"], "issues": r["issues"], "missing": r["missing"]}
                            for r in out["windows"] if r["status"] != "complete"]
    return s


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=DEFAULT_RELEASE)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--write-expected", action="store_true")
    args = ap.parse_args(argv)
    out = run(args.release)
    text = json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    if args.write_expected:
        path = os.path.join(HERE, f"expected_ablation_{args.release}.json")
        open(path, "w", encoding="utf-8").write(text)
        print(f"wrote {os.path.relpath(path, ROOT)}")
    else:
        sys.stdout.write(json.dumps(summary(out), indent=1, ensure_ascii=False) + "\n" if args.summary else text)


if __name__ == "__main__":
    main()
