#!/usr/bin/env python3
"""One row per proposed reference, with its outcome at every stage.

  python3 tools/findings/extract_stage_items.py           # write stage_items.json
  python3 tools/findings/extract_stage_items.py --check   # compare, write nothing

ablation.py counts each window's references stage by stage. This script follows
each reference instead: proposed, pre-checked, gated, audited, adjudicated,
merged. It reads the same records, in the gitignored pipeline/work and in git at
the tag, and writes tools/findings/stage_items.json, which git tracks.

A row holds the batch, volume, paragraph, era, an item id, the record and
position the proposal was read from, and one label per stage. It holds no node
id, relation, quote, paragraph text, reason or note: a rejected proposal was
never published, so its triple stays on this machine. The item id is the first
16 hex digits of sha256("batch|subject|relation|object|volume|paragraph") over
the proposal as the miner wrote it, with "#2", "#3" appended to the hashed string
for a repeat of the same proposal in one window. tools/review/server.py
recomputes it to find the proposal at serve time.

A stage whose record is absent is null for every row of the window, and the
window's entry in `windows` says why. A row's stage is also null when the item
never reached that stage; `dropped_at` says where it left. ABLATION.md,
"Per-item table", gives the rules.
"""
from __future__ import annotations

import argparse
import collections
import glob
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "query"))
import ablation as A  # noqa: E402
import extract_ablation_counts as X  # noqa: E402
from export_rdf import claim_ids  # noqa: E402

WORK = X.WORK
STALE = X.STALE
OUT = os.path.join(HERE, "stage_items.json")
RELEASE = A.DEFAULT_RELEASE

GATE_KEEP = {"TRUE", "CORRECTED", "SUPPORTED", "PARTIAL", "supported", "partial_corrected"}
AUDIT_PASS = {"PASS", "SUPPORTED"}


def item_id(batch, s, r, o, vol, para, rep=1):
    raw = f"{batch}|{s}|{r}|{o}|{vol}|{para}" + (f"#{rep}" if rep > 1 else "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def ensure_ids(items, batch):
    seen = collections.Counter()
    for it in items:
        s, r, o, vol, para = it["_prop"]
        seen[it["_prop"]] += 1
        it["id"] = item_id(batch, s, r, o, vol, para, seen[it["_prop"]])


def para_of(x):
    for k in ("paragraph", "_paragraph"):
        if x.get(k) is not None:
            return int(x[k])
    m = re.search(r"§\s*(\d+)", str(x.get("citation") or ""))
    return int(m[1]) if m else None


def flat_refs(doc, kinds=("candidates", "attaches")):
    """(edge, ref) in file order for a candidates-shaped record."""
    out = []
    for k in kinds:
        for e in doc.get(k) or doc.get("candidate_edges" if k == "candidates" else "_none") or []:
            refs = e.get("references") or ([e["reference"]] if e.get("reference") else [])
            for r in refs:
                out.append((e, r))
    return out


def new_item(bid, vol, s, r, o, para, record, index):
    return {"_prop": (s, r, o, str(vol), int(para)), "batch": bid, "volume": str(vol), "paragraph": int(para),
            "proposal_record": record, "proposal_index": index,
            "precheck": None, "gate": None, "gate_corrections": None, "gate_kept": None, "audit": None,
            "adjudication": None, "kept": None, "merged": None, "claim_id": None, "_final": None}


# ------------------------------------------------------------------ windowed

def windowed(bid, base, vol, win):
    """b-cw9i-1 to b-cw6-5 and the trilogy second pass: candidates, pre-check, gate,
    audit and adjudication are all keyed by subject, relation, object, paragraph."""
    meta = {"missing": []}
    cand = X.R.load(f"{base}_candidates.json")
    pre = X.R.load(f"{base}_prechecked.json")
    gate = X.R.load(f"{base}_gate.json")
    xv = X.R.load(f"{base}_crossvendor.json")
    if X.R.exists(f"{base}_adjudication.json"):
        adj = X.adjudication_file(base)
    else:
        adj = X.merge_script_adjudication(base)[0]
    if not X.belongs(cand, win)[0]:
        cand = None
    if not X.belongs(pre, win)[0]:
        pre = None
    items = []
    if cand is not None:
        for i, (e, r) in enumerate(flat_refs(cand)):
            items.append(new_item(bid, r.get("volume") or vol, e["subject"], e["relation"], e["object"],
                                  r["paragraph"], f"pipeline/work/{base}_candidates.json", i))
    elif pre is not None:
        meta["missing"].append("proposals: no candidates file; rows rebuilt from the pre-checked file and its dropped list")
        for i, (e, r) in enumerate(flat_refs(pre)):
            items.append(new_item(bid, r.get("volume") or vol, e["subject"], e["relation"], e["object"],
                                  r["paragraph"], f"pipeline/work/{base}_prechecked.json", i))
        for i, d in enumerate(pre.get("dropped") or []):
            s, r, o = d["triple"]
            it = new_item(bid, vol, s, r, o, d["paragraph"], f"pipeline/work/{base}_prechecked.json#dropped", i)
            items.append(it)
    else:
        meta["missing"].append("proposals: no candidates or pre-checked file")
        return items, meta

    # pre-check
    if pre is not None:
        passed = collections.Counter((e["subject"], e["relation"], e["object"], int(r["paragraph"]))
                                     for e, r in flat_refs(pre))
        failed = collections.Counter((*d["triple"], int(d["paragraph"])) for d in pre.get("dropped") or [])
        for it in items:
            k = (it["_prop"][0], it["_prop"][1], it["_prop"][2], it["paragraph"])
            if passed[k] > 0:
                passed[k] -= 1
                it["precheck"] = "pass"
            elif failed[k] > 0:
                failed[k] -= 1
                it["precheck"] = "fail"
        left = sum(passed.values()) + sum(failed.values())
        if left:
            meta["unmatched_precheck_records"] = left
    else:
        meta["missing"].append("pre-check: no pre-checked file")

    gate_v = {}
    if gate is not None:
        for v in gate["verdicts"]:
            gate_v.setdefault((v["subject"], v["relation"], v["object"], int(v["paragraph"])), []).append(v)
    else:
        meta["missing"].append("gate: no gate verdict file for the merged run")
    xv_v = {}
    if xv is not None:
        for v in xv["results"]:
            xv_v.setdefault((v["subject"], v["relation"], v["object"], int(v["paragraph"])), []).append(v)
    else:
        meta["missing"].append("audit: no cross-vendor file")
    if adj is None:
        meta["missing"].append("adjudication: no adjudication file or merge script")

    for it in items:
        if it["precheck"] != "pass":
            continue
        k = (it["_prop"][0], it["_prop"][1], it["_prop"][2], it["paragraph"])
        s, rel, o = k[:3]
        if gate is not None:
            g = (gate_v.get(k) or [None]).pop(0) if gate_v.get(k) else None
            if g is None:
                continue
            it["gate"] = X.label(g["verdict"])
            it["gate_kept"] = g["verdict"] != "FALSE"
            if g["verdict"] == "CORRECTED":
                c = g.get("corrections") or {}
                it["gate_corrections"] = sorted(X.label(x) for x in c)
                s, rel, o = c.get("subject", s), c.get("relation", rel), c.get("object", o)
            if g["verdict"] == "FALSE":
                continue
        xk = (s, rel, o, k[3])
        if xv is None:
            continue
        lst = xv_v.get(xk) or xv_v.get(k)
        if not lst:
            continue
        x = lst.pop(0)
        it["audit"] = X.label(x["verdict"])
        it["_final"] = (s, rel, o, it["volume"], k[3])
        if gate is None:
            # b-cw11-8: the merged run's gate file is gone; the audit is keyed by the
            # final triple, so a gate correction cannot be seen here
            pass
        if x["verdict"] == "PASS":
            it["kept"] = True
            it["_final"] = (s, rel, o, it["volume"], k[3])
            continue
        if adj is None:
            continue
        if adj["rule"] == "drop-all-findings":
            it["adjudication"] = "dropped-by-fixed-rule"
        else:
            for name in adj["order"]:
                if xk in adj["sets"].get(name, ()):
                    it["adjudication"] = X.OUTCOME[name]
                    break
            else:
                it["adjudication"] = ("dropped-unlisted" if adj["rule"] == "unlisted-finding-dropped"
                                      else "unadjudicated")
        it["kept"] = it["adjudication"] in X.KEPT
        if it["kept"]:
            if it["adjudication"] == "kept-relation-corrected" and adj.get("relations"):
                rel = adj["relations"].get(xk, rel)
            it["_final"] = (s, rel, o, it["volume"], k[3])
    return items, meta


# ------------------------------------------------------------------ staged

def stage1(base):
    """Stage-1 input items and verdicts, both keyed by n."""
    s1in = X.R.load(f"{base}_stage1_input.json")
    if isinstance(s1in, dict):
        s1in = s1in.get("items")
    s1 = X.R.load(f"{base}_stage1_verdicts.json")
    if s1 is None and glob.glob(os.path.join(WORK, f"{base}_stage1_verdicts_chunk*.json")):
        s1 = [x for p in sorted(glob.glob(os.path.join(WORK, f"{base}_stage1_verdicts_chunk*.json")))
              for x in X.R.load(os.path.basename(p))]
    s1v = s1["verdicts"] if isinstance(s1, dict) else s1
    s2 = X.R.load(f"{base}_stage2_verdicts.json")
    if s2 is None and glob.glob(os.path.join(WORK, f"{base}_stage2_flags_chunk*.json")):
        s2 = [x for p in sorted(glob.glob(os.path.join(WORK, f"{base}_stage2_flags_chunk*.json")))
              for x in X.R.load(os.path.basename(p))]
    if isinstance(s2, dict):
        s2 = s2.get("verdicts", s2.get("flags", []))
    return s1in, s1v, s2


def correction_kinds(v, src):
    c = v.get("correction") or {}
    if not c:
        return None
    if not isinstance(c, dict):
        return ["unstructured"]
    kinds = sorted(X.label(k) for k, val in c.items() if k not in src or src.get(k) != val)
    return kinds or None


def staged(bid, base, vol, win, stale_xv, tracked_cands):
    """b-union-1/2, b-cw9ii-1..7 and the first pass over CW 12 and CW 13.

    The gate's input (stage1_input) is the unit the gate and stage 2 saw, keyed by
    n. The audit's chunks are keyed by n over the post-gate set. Where the post-gate
    order cannot be reconstructed and checked, the audit stays null for the rows."""
    meta = {"missing": []}
    s1in, s1v, s2 = stage1(base)
    cand = X.R.load(f"{base}_candidates.json")
    # the second pass reused b-cw12-1..8 and b-cw13-1..7 for its plain-name files
    foreign = cand is not None and not X.belongs(cand, win)[0]
    if foreign:
        cand = None
    pre = X.R.load(f"{base}_prechecked.json")
    if not X.belongs(pre, win)[0]:
        pre = None
    pre_kinds = ("candidates", "attaches")
    if pre is None and X.R.exists(f"{base}_precheck.json"):
        # b-union-2 wrote its pre-check output as a list of edges
        pre, pre_kinds = X.R.load(f"{base}_precheck.json"), ("edges",)
    corrected = X.R.load(f"{base}_corrected.json")
    if isinstance(corrected, list):
        corrected = {"candidates": corrected}
    if corrected is not None and win and corrected.get("window") and \
            X.window_bounds(str(corrected.get("window"))) != win:
        corrected = None

    items = []
    if cand is not None:
        for i, (e, r) in enumerate(flat_refs(cand)):
            items.append(new_item(bid, r.get("volume") or vol, e["subject"], e["relation"], e["object"],
                                  r["paragraph"], f"pipeline/work/{base}_candidates.json", i))
    elif tracked_cands is not None:
        path, doc = tracked_cands
        for i, (e, r) in enumerate(flat_refs(doc)):
            items.append(new_item(bid, r.get("volume") or vol, e["subject"], e["relation"], e["object"],
                                  r["paragraph"], f"{path}@{RELEASE}", i))
    elif s1in:
        meta["missing"].append("proposals: no candidates file for this window; rows are the gate's input")
        for i, x in enumerate(s1in):
            items.append(new_item(bid, x.get("volume") or vol, x["subject"], x["relation"], x["object"],
                                  para_of(x), f"pipeline/work/{base}_stage1_input.json", i))
            items[-1]["precheck"] = None
    else:
        meta["missing"].append("proposals: no record")
        return items, meta

    by_key = collections.defaultdict(list)
    for it in items:
        by_key[(it["_prop"][0], it["_prop"][1], it["_prop"][2], it["paragraph"])].append(it)

    def take(s, r, o, p, want=None):
        for it in by_key.get((s, r, o, p), []):
            if want is None or want(it):
                return it
        return None

    # pre-check
    if pre is not None:
        claimed = set()
        for e, r in flat_refs(pre, pre_kinds):
            it = take(e["subject"], e["relation"], e["object"], int(r["paragraph"]),
                      lambda x: id(x) not in claimed)
            if it:
                claimed.add(id(it))
                it["precheck"] = "pass"
        for it in items:
            if id(it) not in claimed:
                it["precheck"] = "fail"
    else:
        meta["missing"].append("pre-check: no pre-checked file for this window")

    # stage-1 gate and stage-2 flags, by n onto the rows
    gated = {}
    if s1in and s1v is not None:
        nkey = "n" if "n" in s1in[0] else "id"
        src_by_n = {x[nkey]: x for x in s1in}
        claimed = set()
        unmatched = 0
        for x in s1in:
            if items and items[0]["proposal_record"].endswith("_stage1_input.json"):
                it = items[s1in.index(x)]
            else:
                it = take(x["subject"], x["relation"], x["object"], para_of(x),
                          lambda y: id(y) not in claimed and y["precheck"] != "fail")
            if it is None:
                unmatched += 1
                continue
            claimed.add(id(it))
            gated[x[nkey]] = it
        for v in s1v:
            it = gated.get(v.get(nkey) if nkey == "id" else v.get("n"))
            if it is None:
                continue
            it["gate"] = X.label(v.get("verdict"))
            it["gate_corrections"] = correction_kinds(v, src_by_n.get(v.get(nkey), {}))
        for f in s2 or []:
            it = gated.get(f.get("n"))
            if it is not None:
                it["gate_corrections"] = sorted((it["gate_corrections"] or []) + ["stage2:" + X.label(f.get("issue"))])
        if unmatched:
            meta["gate_input_unmatched"] = unmatched
    else:
        meta["missing"].append("gate: no per-item stage-1 verdicts (a tally at most)")

    xvr = X.chunks(base, stale=stale_xv) if (stale_xv or not foreign) else []
    if base == "b-cw12-4":
        xvr = X.R.load("b-cw12-4_crossvendor_verdicts.json") or []
    if base == "b-union-2":
        xvr = X.R.load("b-union-2_crossvendor_verdicts.json") or []
    xv_items = X.R.load(f"{base}_crossvendor_items.json")
    return items, meta, {"base": base, "pre": pre, "pre_kinds": pre_kinds, "corrected": corrected,
                         "gated": gated, "xvr": xvr, "xv_items": xv_items}


# ------------------------------------------------------------------ july

def july(bid, rec, release):
    """CW 14 candidate sets, cw8_candidates1, and the tracked b-cw12-1..3, b-union-1:
    candidates and gate verdicts in git, gate verdicts keyed by edge number."""
    meta = {"missing": ["pre-check: the July pipeline records none per batch"]}
    items = []
    path = rec["files"][0]
    doc = A.git_json(release, path)
    edges = doc.get("candidate_edges") or doc.get("candidates") or []
    for n, e in enumerate(edges, 1):
        refs = e.get("references") or ([e["reference"]] if e.get("reference") else [])
        for r in refs:
            it = new_item(bid, r.get("volume") or rec.get("volume"), e["subject"], e["relation"], e["object"],
                          r["paragraph"], f"{path}@{release}", len(items))
            it["_edge_n"] = n
            it["_edge_refs"] = len(refs)
            items.append(it)
    if len(rec["files"]) > 1:
        v = A.git_json(release, rec["files"][1])
        byn = {x.get("n"): x for x in v}
        for it in items:
            x = byn.get(it["_edge_n"])
            if x is None:
                continue
            it["gate"] = X.label(x.get("verdict"))
            c = x.get("correction") or {}
            if isinstance(c, dict) and c:
                e = edges[it["_edge_n"] - 1]
                r = (e.get("references") or [e.get("reference") or {}])[0]
                kinds = sorted(k for k, val in c.items() if val not in (None, "") and val != e.get(k, r.get(k)))
                it["gate_corrections"] = kinds or None
    else:
        meta["missing"].append("gate: no gate verdict file")
    meta["missing"].append("audit: no per-batch cross-vendor record")
    meta["missing"].append("merged: no stamp names this batch")
    return items, meta


# ------------------------------------------------------------------ merged

def merged_pool(seed):
    """Stamped references at the tag by (batch name, second pass?), with claim ids."""
    pool = collections.defaultdict(list)
    for e in seed["edges"]:
        for ref, cid in claim_ids(e):
            st = A.stamp_of(ref)
            if st:
                pool[(st[0], st[1])].append({"key": (e["subject"], e["relation"], e["object"], str(ref["volume"]),
                                                     int(ref["paragraph"])),
                                             "label": st[2], "claim_id": cid})
    return pool


def attach_merged(items, pool_refs):
    """Match kept rows to the stamped references of their window: first by the final
    triple and locator, then, for rows still open, by subject, object and locator
    (a relation renamed after the gate), then by locator alone when one row and one
    reference remain at that paragraph."""
    open_refs = list(pool_refs)
    open_items = [it for it in items if it["kept"] and it["_final"]]

    def run(keyf_item, keyf_ref):
        nonlocal open_refs, open_items
        idx = collections.defaultdict(list)
        for r in open_refs:
            idx[keyf_ref(r)].append(r)
        rest = []
        for it in open_items:
            lst = idx.get(keyf_item(it))
            if lst:
                r = lst.pop(0)
                it["merged"], it["claim_id"] = True, r["claim_id"]
                it["_stamp"] = r["label"]
                open_refs.remove(r)
            else:
                rest.append(it)
        open_items = rest

    def passes():
        nonlocal open_items
        run(lambda it: it["_final"], lambda r: r["key"])
        run(lambda it: (it["_final"][0], it["_final"][2], it["_final"][3], it["_final"][4]),
            lambda r: (r["key"][0], r["key"][2], r["key"][3], r["key"][4]))
        counts = collections.Counter((it["_final"][3], it["_final"][4]) for it in open_items)
        rcounts = collections.Counter((r["key"][3], r["key"][4]) for r in open_refs)
        run(lambda it: (it["_final"][3], it["_final"][4]) if counts[(it["_final"][3], it["_final"][4])] == 1 else None,
            lambda r: (r["key"][3], r["key"][4]) if rcounts[(r["key"][3], r["key"][4])] == 1 else ("x",))

    passes()
    left_kept = len(open_items)
    # audited rows with no adjudication record: a stamped reference shows they merged
    open_items = [it for it in items if it["kept"] is None and it["_final"] and it["audit"] is not None]
    if open_refs and open_items:
        passes()
    for it in items:
        if it["merged"] is None:
            it["merged"] = False
    return left_kept, len(open_refs)


# ------------------------------------------------------------------ main

def post_gate(items, ctx, meta):
    """Audit and adjudication for the staged generations.

    The audit's verdicts are keyed by n over the set the gate passed on. Which list
    n indexes differs by window, so each window is read with the one rule its files
    support, and the rule is recorded in `audit_alignment`:

      own-n         the post-gate file carries n (b-cw9ii-2: the gate's n;
                    b-cw9ii-1: crossvendor_items.json)
      prechecked-0  n is the position from 0 in the pre-checked file (b-cw9ii-3..7);
                    accepted only when every reference in corrected.json sits at
                    its n there
      corrected-1   n is the position from 1 in corrected.json, written after the
                    gate (the CW 12 and CW 13 first pass)
      gate-n        no post-gate file, and the audit's n are the gate's own n
                    (b-union-2)

    Each rule is then checked against the stamps at the tag (`audit_stamp_check`)."""
    xvr, corrected, gated = ctx["xvr"], ctx["corrected"], ctx["gated"]
    post_audit = corrected is not None and ("xv_tally" in corrected or "adjudication" in corrected)
    rows_by_para = collections.defaultdict(list)
    for it in items:
        if it["precheck"] != "fail" and it["gate"] not in ("WRONG", "wrong", "FALSE"):
            rows_by_para[it["paragraph"]].append(it)
    used = set()

    def row_for(s, r, o, p):
        cands = [x for x in rows_by_para.get(p, []) if id(x) not in used]
        exact = [x for x in cands if x["_prop"][:3] == (s, r, o)]
        it = (exact or (cands if len(cands) == 1 else []) or [None])[0]
        if it is None and cands:
            same_so = [x for x in cands if (x["_prop"][0], x["_prop"][2]) == (s, o)]
            it = same_so[0] if same_so else cands[0]
        if it is not None:
            used.add(id(it))
        return it

    by_n, rule = {}, None
    if ctx["xv_items"]:
        rule = "own-n"
        for x in ctx["xv_items"]:
            s, r, o = x["_edge_key"]
            it = row_for(s, r, o, int(x["_paragraph"]))
            if it:
                by_n[x["n"]] = (it, (s, r, o, it["volume"], int(x["_paragraph"])))
        if corrected is not None and not post_audit:
            # b-cw9ii-1: corrected.json, written after the gate, is what the audit read
            kept = {id(it) for it, _ in by_n.values()}
            for it in items:
                if it["gate"] is not None:
                    it["gate_kept"] = id(it) in kept
    elif corrected is not None and "refs" in corrected and gated:
        rule = "own-n"
        for r in corrected["refs"]:
            it = gated.get(r["n"])
            if it and it["paragraph"] == int(r["paragraph"]):
                used.add(id(it))
                by_n[r["n"]] = (it, (r["subject"], r["relation"], r["object"], it["volume"], int(r["paragraph"])))
        for n, it in gated.items():
            if n not in by_n:
                by_n[n] = (it, it["_prop"][:3] + (it["volume"], it["paragraph"]))
    elif corrected is not None and "refs" in corrected and ctx["pre"] is not None:
        flat = flat_refs(ctx["pre"], ctx["pre_kinds"])
        if all(0 <= r["n"] < len(flat) and int(flat[r["n"]][1]["paragraph"]) == int(r["paragraph"])
               for r in corrected["refs"]):
            rule = "prechecked-0"
            fin = {r["n"]: (r["subject"], r["relation"], r["object"], int(r["paragraph"])) for r in corrected["refs"]}
            for n, (e, r) in enumerate(flat):
                it = row_for(e["subject"], e["relation"], e["object"], int(r["paragraph"]))
                if it:
                    f = fin.get(n, (e["subject"], e["relation"], e["object"], int(r["paragraph"])))
                    by_n[n] = (it, f[:3] + (it["volume"], f[3]))
    elif corrected is not None and not post_audit:
        rule = "corrected-1"
        for n, (e, r) in enumerate(flat_refs(corrected), 1):
            it = row_for(e["subject"], e["relation"], e["object"], int(r["paragraph"]))
            if it:
                by_n[n] = (it, (e["subject"], e["relation"], e["object"], it["volume"], int(r["paragraph"])))
        # what the gate passed on is what corrected.json holds
        kept = {id(it) for it, _ in by_n.values()}
        for it in items:
            if it["gate"] is not None:
                it["gate_kept"] = id(it) in kept
    elif gated and xvr and {x.get("n") for x in xvr} <= set(gated):
        # b-union-2, b-cw12-4: no post-gate file; the audit's n are the gate's n
        # (b-cw12-4's audit skips n=5, the reference the gate run dropped)
        rule = "gate-n"
        by_n = {n: (it, it["_prop"][:3] + (it["volume"], it["paragraph"])) for n, it in gated.items()}

    if not xvr:
        meta["missing"].append("audit: no cross-vendor verdicts")
    elif rule is None:
        meta["missing"].append("audit: verdicts are keyed by n, and no file says which list n indexes")
    else:
        meta["audit_alignment"] = rule
        miss = 0
        for x in xvr:
            hit = by_n.get(x.get("n"))
            if hit is None:
                miss += 1
                continue
            it, fin = hit
            it["audit"] = X.label(x.get("verdict"))
            it["_final_candidate"] = fin
        if miss:
            meta["audit_verdicts_unaligned"] = miss

    # adjudication: a file written after the audit says what survived
    adjd = X.R.load(f"{ctx['base']}_adjudicated.json")
    kept_finals = None
    if post_audit:
        kept_finals = collections.Counter((r["subject"], r["relation"], r["object"], int(r["paragraph"]))
                                          for r in corrected["refs"])
    elif adjd is not None:
        kept_finals = collections.Counter((e["subject"], e["relation"], e["object"], int(r["paragraph"]))
                                          for e, r in flat_refs(adjd))
    if kept_finals is None:
        meta["missing"].append("adjudication: no structured record of what the audit's flags became")
    audited = []
    for it in items:
        fin = it.pop("_final_candidate", None)
        if it["audit"] is None:
            continue
        it["_final"] = fin
        if kept_finals is None:
            it["kept"] = True if it["audit"] in AUDIT_PASS else None
        else:
            audited.append(it)
    # match the post-audit file by triple and paragraph, then by paragraph alone (an
    # adjudication that rewrote the triple)
    for exact in (True, False):
        if kept_finals is None:
            break
        loose = collections.Counter()
        if not exact:
            for (s_, r_, o_, p_), n in kept_finals.items():
                loose[p_] += n
        for it in audited:
            if it["kept"] is not None:
                continue
            fin = it["_final"]
            k = fin[:3] + (fin[4],)
            if exact and kept_finals[k] > 0:
                kept_finals[k] -= 1
            elif not exact and loose[fin[4]] > 0:
                loose[fin[4]] -= 1
            else:
                continue
            it["kept"] = True
            if it["audit"] not in AUDIT_PASS:
                it["adjudication"] = "kept-after-finding"
        if exact:
            kept_finals = +kept_finals
    for it in audited:
        if it["kept"] is None:
            it["kept"] = False
            it["adjudication"] = "dropped-after-finding" if it["audit"] not in AUDIT_PASS else "dropped-after-pass"


def dropped_at(it):
    """Where the row left the pipeline: None when it merged (or survived every stage
    on record), "not-recorded" when the records stop before its fate is known."""
    if it["merged"]:
        return None
    if it["precheck"] == "fail":
        return "precheck"
    if it["gate_kept"] is False or it["gate"] in ("FALSE", "WRONG", "wrong"):
        return "gate"
    if it["kept"] is False:
        return "adjudication"
    if it["kept"] and it["merged"] is False:
        return "after-adjudication"
    if it["kept"] and it["merged"] is None:
        return None
    return "not-recorded"


PUBLIC = ("id", "batch", "volume", "paragraph", "era", "generation", "proposal_record", "proposal_index",
          "precheck", "gate", "gate_corrections", "gate_kept", "audit", "adjudication", "kept", "merged", "claim_id",
          "dropped_at")


def build(release=RELEASE):
    X.R = X.Reader()
    state = A.git_json(release, "pipeline/state.json")
    seed = A.git_json(release, "seed.json")
    counts = json.load(open(A.COUNTS, encoding="utf-8"))["batches"]
    tracked, _ = A.tracked_july(release)
    trilogy = json.load(open(os.path.join(ROOT, "pipeline", "mining", "trilogy_windows.json")))
    era = A.eras(b["id"] for b in state["batches"])
    pool = merged_pool(seed)
    rows, windows = [], {}
    for b in state["batches"]:
        bid = b["id"]
        if not str(b.get("status", "")).startswith("merged") or A.NOT_MINING.match(bid):
            continue
        base = bid[:-len("-pass2")] if bid.endswith("-pass2") else bid
        loc = counts.get(bid) or {}
        gen = loc.get("generation") or "july-tracked"
        vol = A.volume_of(b) or (tracked.get(bid) or {}).get("volume")
        second = bid.endswith("-pass2")
        win = X.window_bounds(b.get("window"))
        m = re.match(r"b-cw(\d+i*)-(\d+)$", base)
        stamped_window = gen != "july-tracked" and bid not in ("b-cw12-1", "b-cw12-2", "b-cw12-3",
                                                               "b-cw12-4", "b-union-1")
        pool_refs = pool.get((base, second), []) if stamped_window else []
        if gen in ("windowed", "trilogy-second-pass"):
            if gen == "trilogy-second-pass":
                win = tuple(trilogy["windows"][m[1]][int(m[2]) - 1])
            items, meta = windowed(bid, base, vol, win)
        elif gen in ("staged", "staged-first-pass"):
            stale = bool(glob.glob(os.path.join(STALE, f"{base}_crossvendor_c*.json")))
            tc = None
            if bid in tracked and tracked[bid]["files"][0].endswith("_candidates.json"):
                tc = (tracked[bid]["files"][0], A.git_json(release, tracked[bid]["files"][0]))
            res = staged(bid, base, vol, win, stale, tc)
            if len(res) == 2:
                items, meta = res
            else:
                items, meta, ctx = res
                if bid in tracked and len(tracked[bid]["files"]) > 1 and not any(it["gate"] for it in items):
                    # b-cw12-1..3, b-union-1: the gate verdicts are tracked, keyed by edge n
                    v = A.git_json(release, tracked[bid]["files"][1])
                    jitems, _ = july(bid, tracked[bid], release)
                    for a, j in zip(items, jitems):
                        a["gate"], a["gate_corrections"] = j["gate"], j["gate_corrections"]
                    meta["missing"] = [x for x in meta["missing"] if not x.startswith("gate:")]
                post_gate(items, ctx, meta)
        else:
            items, meta = july(bid, tracked.get(bid) or {"files": []}, release) if bid in tracked else ([], {"missing": ["no record"]})
        ensure_ids(items, bid)
        if stamped_window:
            left_items, left_refs = attach_merged(items, pool_refs)
            meta["merged_unmatched"] = {"kept_rows": left_items, "stamped_references": left_refs}
            pairs = [(it["audit"], it.get("_stamp")) for it in items if it["merged"] and it["audit"]
                     and not str(it.get("_stamp")).startswith("post-merge")]
            same = [a == b or (a, b) == ("FINDING", "FINDING-adjudicated") for a, b in pairs]
            meta["audit_stamp_check"] = {"agree": sum(same), "disagree": len(same) - sum(same)}
            if len(same) > sum(same):
                meta["audit_stamp_check"]["pairs"] = sorted(f"{a}/{b}" for (a, b), ok in zip(pairs, same) if not ok)
        else:
            for it in items:
                it["merged"] = None
        for it in items:
            it["era"], it["generation"] = era[bid], gen
            it["dropped_at"] = dropped_at(it)
        windows[bid] = {"era": era[bid], "generation": gen, "volume": vol, "items": len(items),
                        **{k: v for k, v in meta.items() if v not in (None, [], {})}}
        rows.extend({k: it[k] for k in PUBLIC} for it in items)
    return rows, windows


def totals(rows):
    """Per window, the counts ablation.py reports, computed from the rows."""
    out = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        c = out[r["batch"]]
        c["rows"] += 1
        c["after_precheck"] += r["precheck"] == "pass"
        c["gate_records"] += r["gate"] is not None
        c["after_gate"] += r["gate_kept"] is True
        c["audit_records"] += r["audit"] is not None
        c["after_audit"] += r["audit"] in AUDIT_PASS
        c["after_adjudication"] += bool(r["kept"])
        c["merged"] += r["merged"] is True
    return out


def document(release=RELEASE):
    rows, windows = build(release)
    by_era = collections.Counter(r["era"] for r in rows)
    doc = {
        "_about": "One row per proposed reference, from tools/findings/extract_stage_items.py. No node id, "
                  "relation, quote, paragraph text, reason or note. The id is sha256 of "
                  "batch|subject|relation|object|volume|paragraph (first 16 hex digits); "
                  "tools/review/server.py recomputes it from the local proposal record.",
        "release": release,
        "id_rule": "sha256('batch|subject|relation|object|volume|paragraph' + ('#k' for the k-th repeat, k>1))[:16]",
        "rows": len(rows),
        "rows_by_era": {e: by_era[e] for e in A.ERA_ORDER if e in by_era},
        "windows": windows,
        "items": rows,
        "sha256": dict(sorted(X.R.read.items())),
    }
    return doc


def dump(doc):
    """Readable and diff-friendly: one row per line."""
    head = {k: v for k, v in doc.items() if k not in ("items", "windows", "sha256")}
    parts = [json.dumps(head, indent=1, ensure_ascii=False)[:-2] + ",",
             ' "windows": {']
    w = list(doc["windows"].items())
    parts += [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" + ("," if i < len(w) - 1 else "")
              for i, (k, v) in enumerate(w)]
    parts.append(" },")
    parts.append(' "items": [')
    parts += ["  " + json.dumps(r, ensure_ascii=False) + ("," if i < len(doc["items"]) - 1 else "")
              for i, r in enumerate(doc["items"])]
    parts.append(" ],")
    parts.append(' "sha256": ' + json.dumps(doc["sha256"], indent=1).replace("\n", "\n ") )
    parts.append("}")
    return "\n".join(parts) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="rebuild in memory and compare with the written file")
    args = ap.parse_args(argv)
    if not os.path.isdir(WORK):
        sys.exit("pipeline/work is not here: this extractor runs only where the pipeline ran")
    doc = document()
    text = dump(doc)
    if args.check:
        same = os.path.exists(OUT) and open(OUT, encoding="utf-8").read() == text
        print("stage_items.json reproduces" if same else "stage_items.json DIFFERS from the local records")
        sys.exit(0 if same else 1)
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {doc['rows']} rows, {len(doc['windows'])} windows")


if __name__ == "__main__":
    main()
