#!/usr/bin/env python3
"""Reduce the local-only mining records in pipeline/work to stage counts.

  python3 tools/findings/extract_ablation_counts.py           # write ablation_counts.json
  python3 tools/findings/extract_ablation_counts.py --check   # compare, write nothing

pipeline/work is gitignored and exists only on the machine that ran the
pipeline. Its files carry quotes and paragraph text, so they never leave that
machine. This script reads them and writes tools/findings/ablation_counts.json,
which holds counts, verdict labels, correction kinds and the sha256 of every
file it read. It writes no quote, no paragraph text, no reason and no note.
tools/findings/ablation.py builds the stage table from that file plus the
tagged state.json and seed.json; ABLATION.md says which record feeds which
stage.

A count is written only when a record holds it. A stage whose record is absent
is written as null with the reason in `missing`, never estimated.
"""
from __future__ import annotations

import argparse
import ast
import collections
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WORK = os.path.join(ROOT, "pipeline", "work")
STALE = os.path.join(WORK, "stale_first_pass")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ablation_counts.json")
RELEASE = "v2.4.0"

LABEL = re.compile(r"^[A-Za-z][A-Za-z_ -]{0,39}$")


def label(x):
    """Verdict labels and correction kinds only; anything longer is not a label."""
    return x if isinstance(x, str) and LABEL.match(x) else "<unlabelled>"


def counter(values):
    c = collections.Counter(label(v) for v in values)
    return {k: c[k] for k in sorted(c)}


class Reader:
    """Loads files under pipeline/work and remembers each one's sha256."""

    def __init__(self):
        self.read = {}

    def path(self, name, stale=False):
        return os.path.join(STALE if stale else WORK, name)

    def exists(self, name, stale=False):
        return os.path.exists(self.path(name, stale))

    def load(self, name, stale=False):
        p = self.path(name, stale)
        if not os.path.exists(p):
            return None
        raw = open(p, "rb").read()
        self.read[os.path.relpath(p, WORK)] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    def source(self, name):
        p = self.path(name)
        if not os.path.exists(p):
            return None
        raw = open(p, "rb").read()
        self.read[os.path.relpath(p, WORK)] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8")


R = Reader()


def state_batches():
    raw = subprocess.run(["git", "show", f"{RELEASE}:pipeline/state.json"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    return json.loads(raw)["batches"]


def nrefs(doc, keys=("candidates", "attaches")):
    """References in a candidates-shaped record (each edge carries `references`)."""
    n = 0
    for k in keys:
        for e in doc.get(k) or []:
            if "references" in e:
                n += len(e["references"])
            elif "reference" in e:
                n += 1
    return n


def ref_keys(doc):
    for kind in ("candidates", "attaches"):
        for e in doc.get(kind) or []:
            for r in e.get("references") or []:
                yield kind, e, r, (e["subject"], e["relation"], e["object"], int(r["paragraph"]))


def window_bounds(text):
    m = re.search(r"(\d+)\s*-\s*(\d+)", text or "")
    return (int(m[1]), int(m[2])) if m else None


def out_of_window(doc, bounds):
    if not bounds:
        return None
    lo, hi = bounds
    return sum(1 for *_, k in ref_keys(doc) if not lo <= k[3] <= hi)


def belongs(doc, expect):
    """(accept, note) for a plain-name file read as the record of the window `expect`.

    Accepted when its window field names `expect`, or when the field names another
    window but every reference lies inside `expect` and none inside the named one
    (a header copied from the previous window). Rejected otherwise: the file is the
    record of a different window that reused the batch name."""
    if doc is None or not expect:
        return doc is not None, None
    named = window_bounds(str(doc.get("window") or ""))
    if named is None or named == expect:
        return True, None
    paras = [k[3] for *_, k in ref_keys(doc)]
    inside = all(expect[0] <= p <= expect[1] for p in paras)
    in_named = any(named[0] <= p <= named[1] for p in paras)
    note = f"window field names {named[0]}-{named[1]}, batch field {doc.get('batch')}"
    if paras and inside and not in_named:
        return True, note + "; every reference lies in this window, so read as this window's record"
    return False, note + "; not this window's record"


# ---------------------------------------------------------------- adjudication
# The windowed merges (b-cw9i-1 to b-cw6-5) keep their adjudication as Python
# constants inside pipeline/work/merge_<batch>.py. They are read with ast,
# never executed.

ADJ_NAMES = ("DEFERRED", "CORRECT_CLAIMTYPE", "CORRECT_CONFIDENCE", "UPHELD", "UPHELD_NOTES",
             "SUBSTANTIVE", "CORRECT_RELATION")


def _keys(node, env):
    if isinstance(node, ast.Dict):
        return {ast.literal_eval(k) for k in node.keys}
    if isinstance(node, (ast.Set, ast.List, ast.Tuple)):
        return {ast.literal_eval(e) for e in node.elts}
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("set", "frozenset"):
        if not node.args:
            return set()
        a = node.args[0]
        if isinstance(a, ast.Name) and a.id in env:
            return set(env[a.id])
        return _keys(a, env)
    raise ValueError(ast.dump(node)[:80])


def merge_script_adjudication(batch):
    src = R.source(f"merge_{batch}.py")
    if src is None:
        return None, None
    env, unresolved = {}, []
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ADJ_NAMES:
                try:
                    env[name] = _keys(node.value, env)
                except (ValueError, SyntaxError):
                    unresolved.append(name)
    i = src.find("== 'FINDING'")
    block = src[i:src.find("kept.append", i)] if i >= 0 else ""
    if "xk in" not in block:
        rule = "drop-all-findings"
    elif "unadjudicated cross-vendor finding" in block:
        rule = "unlisted-finding-stops-merge"
    else:
        rule = "unlisted-finding-dropped"
    adj = {n: {tuple(k) for k in env.get(n, set())} for n in ADJ_NAMES}
    adj["UPHELD"] |= adj.pop("UPHELD_NOTES")
    return {"sets": adj, "rule": rule, "unresolved": unresolved,
            "order": ("DEFERRED", "CORRECT_CLAIMTYPE", "CORRECT_CONFIDENCE", "UPHELD", "SUBSTANTIVE")}, src


def adjudication_file(batch):
    adj = R.load(f"{batch}_adjudication.json")
    if adj is None:
        return None

    def k4(s):
        p = s.split("|")
        return (p[0], p[1], p[2], int(p[3]))

    sets = {
        "DEFERRED": set(),
        "CORRECT_CLAIMTYPE": {k4(k) for k in adj.get("correct_claimtype", {})},
        "CORRECT_CONFIDENCE": {k4(k) for k in adj.get("correct_confidence", {})},
        "UPHELD": {k4(k) for k in adj.get("upheld_notes", {})},
        "CORRECT_RELATION": {k4(k) for k in adj.get("correct_relation", {})},
        "SUBSTANTIVE": {k4(k) for k in adj.get("substantive", [])},
    }
    # pipeline/mining/merge_trilogy.py checks these in this order
    return {"sets": sets, "rule": "unlisted-finding-stops-merge", "unresolved": [],
            "order": ("CORRECT_CLAIMTYPE", "CORRECT_CONFIDENCE", "UPHELD", "CORRECT_RELATION", "SUBSTANTIVE")}


OUTCOME = {"DEFERRED": "deferred", "CORRECT_CLAIMTYPE": "kept-claim-type-corrected",
           "CORRECT_CONFIDENCE": "kept-confidence-corrected", "UPHELD": "kept-finding-overruled",
           "CORRECT_RELATION": "kept-relation-corrected", "SUBSTANTIVE": "dropped-substantive"}
KEPT = {"kept-claim-type-corrected", "kept-confidence-corrected", "kept-finding-overruled",
        "kept-relation-corrected"}


def replay(pre, gate, xv, adj):
    """Walk every pre-checked reference through gate, audit and adjudication the way
    the merge scripts do, counting outcomes only. Nothing is written to seed.json."""
    gate_v = {(v["subject"], v["relation"], v["object"], int(v["paragraph"])): v for v in gate["verdicts"]}
    xv_v = {(v["subject"], v["relation"], v["object"], int(v["paragraph"])): v for v in xv["results"]}
    out = collections.Counter()
    gate_seen, xv_seen = set(), set()
    for _, e, r, k in ref_keys(pre):
        g = gate_v.get(k)
        if g is None:
            out["no-gate-verdict"] += 1
            continue
        gate_seen.add(k)
        if g["verdict"] == "FALSE":
            out["gate-dropped"] += 1
            continue
        s, rel, o = e["subject"], e["relation"], e["object"]
        if g["verdict"] == "CORRECTED":
            c = g.get("corrections") or {}
            s, rel, o = c.get("subject", s), c.get("relation", rel), c.get("object", o)
        xk = (s, rel, o, k[3])
        x = xv_v.get(xk) or xv_v.get(k)
        if x is None:
            out["no-audit-verdict"] += 1
            continue
        xv_seen.add(xk if xk in xv_v else k)
        if x["verdict"] == "PASS":
            out["audit-pass"] += 1
            continue
        if adj is None:
            out["finding-no-adjudication-record"] += 1
            continue
        if adj["rule"] == "drop-all-findings":
            out["dropped-by-fixed-rule"] += 1
            continue
        for name in adj["order"]:
            if xk in adj["sets"].get(name, ()):
                out[OUTCOME[name]] += 1
                break
        else:
            out["dropped-unlisted" if adj["rule"] == "unlisted-finding-dropped" else "unadjudicated"] += 1
    out = dict(sorted(out.items()))
    kept = out.get("audit-pass", 0) + sum(v for k, v in out.items() if k in KEPT)
    return {"outcomes": out, "kept": kept,
            "gate_records_unused": len(set(gate_v) - gate_seen),
            "audit_records_unused": len(set(xv_v) - xv_seen)}


# ------------------------------------------------------------------ generations

def windowed(bid, base, expect_window):
    """Pre-check, gate, cross-vendor, merge: b-cw9i-1 to b-cw6-5, and the trilogy pass."""
    rec, missing = {}, []
    cand = R.load(f"{base}_candidates.json")
    pre = R.load(f"{base}_prechecked.json")
    gate = R.load(f"{base}_gate.json")
    xv = R.load(f"{base}_crossvendor.json")
    trilogy = R.exists(f"{base}_adjudication.json")
    adj = adjudication_file(base) if trilogy else merge_script_adjudication(base)[0]
    rec["adjudication_record"] = (f"{base}_adjudication.json" if trilogy
                                  else (f"merge_{base}.py" if adj else None))

    for name, d in (("candidates", cand), ("prechecked", pre)):
        ok, note = belongs(d, expect_window)
        if note:
            rec[f"{name}_window_note"] = note
        if not ok and d is not None:
            if name == "candidates":
                cand = None
            else:
                pre = None
    if cand is not None:
        rec["proposed"] = nrefs(cand)
        rec["proposed_out_of_window"] = out_of_window(cand, expect_window)
    else:
        rec["proposed"] = None
        missing.append("proposals: no candidates file")
    if pre is not None:
        rec["prechecked"] = nrefs(pre)
        rec["precheck_dropped_entries"] = len(pre.get("dropped") or [])
        rec["prechecked_out_of_window"] = out_of_window(pre, expect_window)
    else:
        rec["prechecked"] = None
        missing.append("pre-check: no prechecked file")
    if gate is not None:
        v = gate["verdicts"]
        rec["gate"] = {"records": len(v), "verdicts": counter(x["verdict"] for x in v),
                       "corrections": counter(k for x in v if x["verdict"] == "CORRECTED"
                                              for k in (x.get("corrections") or {}))}
    else:
        rec["gate"] = None
        missing.append("gate: no gate verdict file")
    if xv is not None:
        rec["audit"] = {"records": len(xv["results"]), "verdicts": counter(x["verdict"] for x in xv["results"])}
    else:
        rec["audit"] = None
        missing.append("audit: no cross-vendor file")
    if adj is None:
        missing.append("adjudication: no adjudication file or merge script")
    elif adj["unresolved"]:
        missing.append(f"adjudication: constants not literal {adj['unresolved']}")
    rec["adjudication_rule"] = adj["rule"] if adj else None
    rec["replay"] = replay(pre, gate, xv, adj) if (pre and gate and xv) else None
    if bid == "b-cw11-8":
        rec["second_run_unmerged"] = {
            "gate_records": len((R.load(f"{base}_gate_SECONDPASS_UNMERGED.json") or {}).get("verdicts", [])),
            "audit_records": len((R.load(f"{base}_crossvendor_SECONDPASS_UNMERGED.json") or {}).get("results", []))}
    if R.exists(f"{base}_deferred_for_fable.json"):
        rec["deferred_records"] = len(R.load(f"{base}_deferred_for_fable.json").get("deferred", []))
    rec["missing"] = missing
    return rec


def chunks(base, stale):
    pat = os.path.join(STALE if stale else WORK, f"{base}_crossvendor_c[0-9][0-9].json")
    out = []
    for p in sorted(glob.glob(pat)):
        d = R.load(os.path.basename(p), stale=stale)
        out.extend(d if isinstance(d, list) else d.get("results", []))
    return out


def staged(bid, base, expect_window, stale_xv):
    """The July-August pipeline: stage-1 gate, stage-2 voice gate, cross-vendor chunks."""
    rec, missing = {}, []
    s1in = R.load(f"{base}_stage1_input.json")
    s1 = R.load(f"{base}_stage1_verdicts.json")
    if s1 is None and glob.glob(os.path.join(WORK, f"{base}_stage1_verdicts_chunk*.json")):
        s1 = [x for p in sorted(glob.glob(os.path.join(WORK, f"{base}_stage1_verdicts_chunk*.json")))
              for x in R.load(os.path.basename(p))]
    s1v = s1["verdicts"] if isinstance(s1, dict) else s1
    s2 = R.load(f"{base}_stage2_verdicts.json")
    if s2 is None and glob.glob(os.path.join(WORK, f"{base}_stage2_flags_chunk*.json")):
        s2 = [x for p in sorted(glob.glob(os.path.join(WORK, f"{base}_stage2_flags_chunk*.json")))
              for x in R.load(os.path.basename(p))]
    corrected = R.load(f"{base}_corrected.json")
    if isinstance(corrected, list):
        # b-cw9ii-1 wrote a bare list of edges after the gate
        corrected = {"candidates": corrected}
    pre = None
    # the first-pass trilogy windows lost their candidates and prechecked files to the
    # second pass, which reused the plain batch name; only a file whose window field
    # names this batch's window is read as this batch's record
    for name, key in (("candidates", "proposed"), ("prechecked", "prechecked")):
        d = R.load(f"{base}_{name}.json")
        ok, note = belongs(d, expect_window)
        if note:
            rec[f"{name}_window_note"] = note
        if not ok:
            d = None
        rec[key] = nrefs(d) if d is not None else None
        if d is None:
            missing.append(f"{'proposals' if key == 'proposed' else 'pre-check'}: no {name} file for this window")
        if name == "prechecked":
            pre = d
    if pre is not None:
        rec["precheck_dropped_entries"] = len(pre.get("dropped") or [])

    if s1v is not None:
        corr = collections.Counter()
        items = {x.get("n"): x for x in (s1in or [])} if isinstance(s1in, list) else {}
        for v in s1v:
            c = v.get("correction") or {}
            if not isinstance(c, dict):
                corr["unstructured"] += 1
                continue
            src = items.get(v.get("n"), {})
            for k, val in c.items():
                if k not in src or src.get(k) != val:
                    corr[k] += 1
        rec["gate"] = {"records": len(s1v), "verdicts": counter(x.get("verdict") for x in s1v),
                       "corrections": dict(sorted(corr.items())),
                       "stage1_input_records": len(s1in) if isinstance(s1in, list) else None}
    elif isinstance(corrected, dict) and corrected.get("gate_tally"):
        t = corrected["gate_tally"]
        rec["gate"] = {"records": sum(v for v in t.values() if isinstance(v, int)),
                       "verdicts": {label(k): v for k, v in sorted(t.items()) if isinstance(v, int)},
                       "corrections": {}, "from": "gate_tally in corrected.json"}
    else:
        rec["gate"] = None
        missing.append("gate: no stage-1 verdicts or gate tally")
    if s2 is not None:
        flags = s2 if isinstance(s2, list) else s2.get("verdicts", s2.get("flags", []))
        rec["stage2"] = {"flags": len(flags), "issues": counter(x.get("issue") for x in flags)}
    if corrected is not None:
        if expect_window and corrected.get("window") and window_bounds(str(corrected.get("window"))) != expect_window:
            rec["corrected_window_note"] = f"window field {corrected.get('window')!s:.20}"
        n = len(corrected["refs"]) if "refs" in corrected else nrefs(corrected)
        # b-cw9ii-2 to -7 wrote corrected.json after the audit's adjudication (it
        # carries xv_tally or adjudication); the others wrote it after the gate
        post_audit = "xv_tally" in corrected or "adjudication" in corrected
        rec["after_adjudication_record" if post_audit else "after_gate_record"] = n
    else:
        missing.append("gate output: no corrected file")
    xvr = chunks(base, stale=stale_xv)
    if base == "b-cw12-4":
        xvr = R.load("b-cw12-4_crossvendor_verdicts.json") or []
        rec["audit_file"] = "b-cw12-4_crossvendor_verdicts.json"
    if base == "b-union-2":
        xvr = R.load("b-union-2_crossvendor_verdicts.json") or []
    if xvr:
        rec["audit"] = {"records": len(xvr), "verdicts": counter(x.get("verdict") for x in xvr)}
        rec["audit_chunks_from"] = "stale_first_pass" if stale_xv else "work"
    else:
        rec["audit"] = None
        missing.append("audit: no cross-vendor verdicts")
    adjd = R.load(f"{base}_adjudicated.json")
    if adjd is not None:
        rec["after_adjudication_record"] = nrefs(adjd)
    if "after_adjudication_record" not in rec:
        missing.append("adjudication: no structured record of what the audit's flags became")
    rec["missing"] = missing
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="compare with the written file, write nothing")
    args = ap.parse_args(argv)
    if not os.path.isdir(WORK):
        sys.exit("pipeline/work is not here: this extractor runs only where the pipeline ran")
    trilogy = json.load(open(os.path.join(ROOT, "pipeline", "mining", "trilogy_windows.json")))
    out = {}
    for b in state_batches():
        bid = b["id"]
        if not bid.startswith("b-"):
            continue
        base = bid[:-len("-pass2")] if bid.endswith("-pass2") else bid
        m = re.match(r"b-cw(\d+i*)-(\d+)$", base)
        win = window_bounds(b.get("window"))
        if bid.endswith("-pass2") or (m and m[1] == "14"):
            win = tuple(trilogy["windows"][m[1]][int(m[2]) - 1])
            rec = windowed(bid, base, win)
            rec["generation"] = "trilogy-second-pass"
        elif R.exists(f"{base}_gate.json") or R.exists(f"{base}_gate_SECONDPASS_UNMERGED.json") or \
                (R.exists(f"{base}_prechecked.json") and R.exists(f"{base}_crossvendor.json")):
            if m and m[1] in ("12", "13"):
                # first-pass trilogy id whose plain-name files now hold the second pass
                rec = staged(bid, base, win, stale_xv=True)
                rec["generation"] = "staged-first-pass"
            else:
                rec = windowed(bid, base, win)
                rec["generation"] = "windowed"
        else:
            stale = bool(glob.glob(os.path.join(STALE, f"{base}_crossvendor_c*.json")))
            rec = staged(bid, base, win, stale_xv=stale)
            rec["generation"] = "staged-first-pass" if base.startswith(("b-cw12", "b-cw13")) else "staged"
        out[bid] = rec
    doc = {"_about": "Counts only, reduced from the gitignored pipeline/work by "
                     "tools/findings/extract_ablation_counts.py. No quote, paragraph text, reason or note. "
                     "sha256 lists every local file read, so a rerun on the same files reproduces this file.",
           "release": RELEASE,
           "batches": out,
           "sha256": dict(sorted(R.read.items()))}
    text = json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    if args.check:
        same = os.path.exists(OUT) and open(OUT, encoding="utf-8").read() == text
        print("ablation_counts.json reproduces" if same else "ablation_counts.json DIFFERS from the local records")
        sys.exit(0 if same else 1)
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(out)} batches, {len(R.read)} local files read")


if __name__ == "__main__":
    main()
