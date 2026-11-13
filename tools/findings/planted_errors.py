#!/usr/bin/env python3
"""Planted-error studies of the verification gates, recomputed from records.

  python3 tools/findings/planted_errors.py                  # print every figure as JSON
  python3 tools/findings/planted_errors.py --write-expected # refresh expected_planted_errors.json
  python3 tools/findings/planted_errors.py --extract        # rebuild planted_errors_records.json
                                                            # from the local pipeline/work files

No model is called. Three studies are recomputed:

  study_b      reference gate on realistic corruptions, n=200 (2026-09-01/02).
               Reads the tracked receipts in docs/experiments/study_b/ only.
               The catch rule is the pre-registered one, imported from
               tools/studies/study_b_score.py so the two cannot diverge:
               flagged (CORRECTED or FALSE) AND the reason names the
               corrupted component.
  e1b          reference gate on coarse corruptions, n=200 (2026-07-27).
               The key and verdicts live only in the gitignored pipeline/work.
               --extract reduces them to item id, batch, class, planted flag
               and verdict (no quote, no paragraph, no gate reason) and writes
               tools/findings/planted_errors_records.json, which this script
               reads. The catch rule is pipeline/calibrate.py's: any verdict
               other than SUPPORTED.
  family_gate  relation-family gate, 60 assignments with 19 planted per run
               (2026-08-12/13). Reads the tracked records in
               pipeline/family_calibration/records/. A catch is WRONG with the
               original family named (pipeline/family_calibration/score.py).

Every rate carries a Wilson 95% interval. Each published figure is listed
with its source and compared with the recomputed count.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HERE = os.path.dirname(os.path.abspath(__file__))
STUDY_B = os.path.join(ROOT, "docs", "experiments", "study_b")
FAMILY_RECORDS = os.path.join(ROOT, "pipeline", "family_calibration", "records")
RECORDS = os.path.join(HERE, "planted_errors_records.json")
EXPECTED = os.path.join(HERE, "expected_planted_errors.json")
WORK = os.path.join(ROOT, "pipeline", "work")

sys.path.insert(0, os.path.join(ROOT, "tools", "studies"))
import study_b_score  # noqa: E402  the pre-registered Study B catch rule

STUDY_B_CLASSES = ["near-referent-drift", "subject-expansion",
                   "analogy-to-identity", "hedge-deletion"]
E1B_CLASSES = ["reversal", "object-swap", "overreach", "voice-flip"]
E1B_SEED = 20260727  # pipeline/calibrate.py SEED
FAMILY_CLASSES = ["K1", "K2", "K3", "K4"]
BINDING_FAMILY_RECORD = "2026-08-13_v072_run4.json"


# ---------------------------------------------------------------- statistics

def wilson_raw(k, n, z=1.96):
    """Wilson score interval in percent, unrounded."""
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [100 * max(0.0, c - h), 100 * min(1.0, c + h)]


def wilson(k, n):
    return [round(x, 1) for x in wilson_raw(k, n)]


def rate(k, n):
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None,
            "ci95": wilson(k, n)}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def rel(path):
    return os.path.relpath(path, ROOT)


# ---------------------------------------------------------------- Study B

def study_b():
    manifest = load(os.path.join(STUDY_B, "plant_manifest.json"))
    stamp = (manifest["study_seed"], manifest["planted_at"])
    items = {int(i["n"]): i for i in manifest["items"]}

    verdicts = {}
    with open(os.path.join(STUDY_B, "verdicts.jsonl"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    for line in lines:
        if not line.strip():
            continue
        v = json.loads(line)
        if (v["study_seed"], v["planted_at"]) != stamp:
            raise SystemExit(f"study_b n={v['n']}: verdict stamp disagrees with the manifest")
        if int(v["n"]) in verdicts:
            raise SystemExit(f"study_b n={v['n']}: duplicate verdict")
        verdicts[int(v["n"])] = v
    if set(verdicts) != set(items):
        raise SystemExit("study_b: verdict set does not match the plant manifest")

    caught, flagged, n_cls = Counter(), Counter(), Counter()
    tn = fp = 0
    missed = []
    for n, it in sorted(items.items()):
        v = verdicts[n]
        is_flag = v["verdict"] in study_b_score.FLAG
        if it["class"] == "clean":
            fp += is_flag
            tn += not is_flag
            continue
        cls = it["class"]
        n_cls[cls] += 1
        named, _ = study_b_score.names_component(
            cls, it["field"], it["true_value"], it["planted_value"],
            v["verdict"], v.get("corrections"), v.get("reason"))
        flagged[cls] += is_flag
        if is_flag and named:
            caught[cls] += 1
        else:
            missed.append(n)

    tp = sum(caught.values())
    corrupt = sum(n_cls.values())
    figures = {"sensitivity": rate(tp, corrupt), "specificity": rate(tn, tn + fp)}
    for cls in STUDY_B_CLASSES:
        figures[cls] = rate(caught[cls], n_cls[cls])

    # The tracked RESULT.json is the scorer's own output; its miss list must
    # name the same items this recomputation misses.
    result = load(os.path.join(STUDY_B, "RESULT.json"))
    recorded_missed = sorted(m["n"] for m in result["misses"])

    return {
        "design": {
            "question": "catch rate on realistic, subtle corruptions",
            "preregistered": "2026-08-28 (DESIGN.md)",
            "planted_at": manifest["planted_at"],
            "verdicts_committed": "2026-09-02",
            "seed": manifest["study_seed"],
            "graph_commit": manifest["commit"],
            "gate_model": sorted({v["gate_model"] for v in verdicts.values()}),
            "n": len(items),
            "n_by_class": {**{c: n_cls[c] for c in STUDY_B_CLASSES},
                           "clean": tn + fp},
            "catch_rule": "verdict CORRECTED or FALSE and the reason or corrections "
                          "name the corrupted component (mechanical term match, "
                          "tools/studies/study_b_score.py)",
        },
        "sources": {
            "tracked": [rel(os.path.join(STUDY_B, f)) for f in
                        ("DESIGN.md", "plant_manifest.json", "verdicts.jsonl", "RESULT.json")]
                       + ["tools/studies/study_b_score.py"],
            "local_only": [],
        },
        "figures": figures,
        "flagged_any": {
            "note": "not published; any CORRECTED or FALSE verdict, the E1b rule, "
                    "for comparison only",
            "pooled": rate(sum(flagged.values()), corrupt),
            **{cls: rate(flagged[cls], n_cls[cls]) for cls in STUDY_B_CLASSES},
        },
        "missed_items": missed,
        "missed_items_match_RESULT_json": missed == recorded_missed,
    }


# ---------------------------------------------------------------- E1b

def e1b():
    if not os.path.exists(RECORDS):
        raise SystemExit(f"{rel(RECORDS)} missing: run with --extract on a machine "
                         "that holds pipeline/work/calib2_*")
    rec = load(RECORDS)["e1b"]
    items = rec["items"]
    caught, n_cls = Counter(), Counter()
    tn = fp = 0
    missed = []
    for it in items:
        flag = it["verdict"] != "SUPPORTED"
        if not it["planted"]:
            fp += flag
            tn += not flag
            continue
        n_cls[it["class"]] += 1
        if flag:
            caught[it["class"]] += 1
        else:
            missed.append(it["n"])
    tp = sum(caught.values())
    corrupt = sum(n_cls.values())
    figures = {"sensitivity": rate(tp, corrupt), "specificity": rate(tn, tn + fp)}
    for cls in E1B_CLASSES:
        figures[cls] = rate(caught[cls], n_cls[cls])
    figures["structural_pooled"] = rate(caught["reversal"] + caught["object-swap"],
                                        n_cls["reversal"] + n_cls["object-swap"])
    recorded = sorted(n for n, _ in rec["recorded_score"]["missed"])
    return {
        "design": {
            "question": "catch rate on coarse seeded corruptions",
            "date": "2026-07-27",
            "seed": rec["seed"],
            "gate_model": "Claude Fable 5 per exp1b_expanded_calibration.md; "
                          "the verdict files carry no model stamp",
            "n": len(items),
            "n_by_class": {**{c: n_cls[c] for c in E1B_CLASSES}, "clean": tn + fp},
            "batches": "8 blind batches of 25",
            "catch_rule": "any verdict other than SUPPORTED (PARTIAL or WRONG); "
                          "no diagnosis required (pipeline/calibrate.py score)",
        },
        "sources": {
            "tracked": ["docs/experiments/exp1b_expanded_calibration.md",
                        "pipeline/calibrate.py", rel(RECORDS)],
            "local_only": rec["extracted_from"],
        },
        "key_checks": rec["key_checks"],
        "figures": figures,
        "missed_items": sorted(missed),
        "missed_items_match_calib2_score": sorted(missed) == recorded,
    }


# ---------------------------------------------------------------- family gate

def norm(f):
    return str(f or "").strip().strip(".").lower()


def family_record(path):
    r = load(path)
    per = defaultdict(lambda: [0, 0])
    for it in r["items"]:
        per[it["class"]][1] += 1
        if str(it["verdict"]).upper() == "WRONG" and norm(it["should_be"]) == norm(it["was"]):
            per[it["class"]][0] += 1
    caught = sum(c for c, _ in per.values())
    planted = len(r["items"])
    clean = r["n"] - r["n_planted"]
    left_alone = clean - len(r["false_positives"])
    stored_ok = (r["sensitivity"]["caught"] == caught and r["sensitivity"]["of"] == planted
                 and r["specificity"]["clean_left_alone"] == left_alone
                 and r["specificity"]["of"] == clean and planted == r["n_planted"])
    return {
        "file": os.path.basename(path),
        "definitions_version": r["definitions_version"],
        "planted_at": r["planted_at"],
        "draw_seed": r["draw_seed"],
        "plant_seed": r["plant_seed"],
        "gate_model": r["gate_model"],
        "verdict": r["verdict"],
        "sensitivity": rate(caught, planted),
        "specificity": rate(left_alone, clean),
        "by_class": {c: {"k": per[c][0], "n": per[c][1]} for c in FAMILY_CLASSES},
        "matches_stored_record": stored_ok,
    }


def family_gate():
    recs = [family_record(p) for p in sorted(glob.glob(os.path.join(FAMILY_RECORDS, "*.json")))]
    by_version = defaultdict(list)
    for r in recs:
        by_version[r["definitions_version"]].append(r)
    pooled = {}
    for v, rs in by_version.items():
        k = sum(r["sensitivity"]["k"] for r in rs)
        n = sum(r["sensitivity"]["n"] for r in rs)
        ck = sum(r["specificity"]["k"] for r in rs)
        cn = sum(r["specificity"]["n"] for r in rs)
        pooled[v] = {"runs": len(rs), "pass_runs": sum(r["verdict"] == "PASS" for r in rs),
                     "sensitivity": rate(k, n), "specificity": rate(ck, cn)}
    binding = next(r for r in recs if r["file"] == BINDING_FAMILY_RECORD)

    out = {
        "design": {
            "question": "does the family gate catch a wrong family label, naming the right one",
            "dates": "2026-08-12 to 2026-08-13",
            "n_per_run": 60,
            "planted_per_run": {"K1 near-miss": 8, "K2 far-miss": 4,
                                "K3 sink-swap": 4, "K4 false-refuse": 3},
            "clean_per_run": 41,
            "seeds": "fresh draw and plant seed per run, stamped in each record",
            "gate_model": sorted({r["gate_model"] for r in recs}),
            "catch_rule": "verdict WRONG and should_be equals the original family; "
                          "PARTIAL never counts (pipeline/family_calibration/score.py)",
            "pass_bar": "every planted item caught, set before the first run",
        },
        "sources": {"tracked": ["pipeline/family_calibration/records/*.json",
                                "pipeline/family_calibration/score.py"],
                    "local_only": []},
        "runs": recs,
        "pooled_by_version": pooled,
        "binding_record": binding,
    }
    local = load(RECORDS).get("family_binding_raw") if os.path.exists(RECORDS) else None
    if local:
        items = local["items"]
        caught = sum(1 for i in items if i["planted"] and i["verdict"] == "WRONG"
                     and i["family_named_correctly"])
        clean_ok = sum(1 for i in items if not i["planted"] and i["verdict"] == "SUPPORTED")
        out["binding_record_raw_check"] = {
            "source": local["extracted_from"],
            "plant_seed": local["plant_seed"],
            "sensitivity": rate(caught, sum(i["planted"] for i in items)),
            "specificity": rate(clean_ok, sum(not i["planted"] for i in items)),
        }
    return out


# ---------------------------------------------------------------- published figures

PUBLISHED = [
    # study, figure key, k, n, published CI (or None), where it is stated
    ("study_b", "sensitivity", 76, 100, [67, 83], "docs/PAPER.md §4.2; study_b/RESULTS.md"),
    ("study_b", "specificity", 88, 100, [80, 93], "docs/PAPER.md §4.2; study_b/RESULTS.md"),
    ("study_b", "near-referent-drift", 24, 25, [80, 99], "docs/PAPER.md §4.2 and R3 row"),
    ("study_b", "subject-expansion", 24, 25, [80, 99], "docs/PAPER.md §4.2"),
    ("study_b", "analogy-to-identity", 18, 25, [52, 86], "docs/PAPER.md §4.2 and R3 row"),
    ("study_b", "hedge-deletion", 10, 25, [23, 59], "docs/PAPER.md §4.2 and R4 row"),
    ("e1b", "sensitivity", 86, 100, [78, 91], "exp1b_expanded_calibration.md; docs/PAPER.md §4.2"),
    ("e1b", "specificity", 93, 100, [86, 97], "exp1b_expanded_calibration.md; docs/PAPER.md §4.2"),
    ("e1b", "reversal", 23, 25, [75, 98], "exp1b_expanded_calibration.md"),
    ("e1b", "object-swap", 24, 25, [80, 99], "exp1b_expanded_calibration.md"),
    ("e1b", "overreach", 21, 25, [65, 94], "exp1b_expanded_calibration.md"),
    ("e1b", "voice-flip", 18, 25, [52, 86], "exp1b_expanded_calibration.md"),
    ("e1b", "structural_pooled", 47, 50, [84, 98], "exp1b_expanded_calibration.md"),
    ("family_gate", "binding.sensitivity", 19, 19, None,
     "method page (web/public/method.html), from the latest v0.7.2 PASS record"),
    ("family_gate", "binding.specificity", 39, 41, None,
     "method page (web/public/method.html), from the latest v0.7.2 PASS record"),
    ("family_gate", "v0.7.2_pooled.sensitivity", 73, 76, None, "docs/PAPER.md §4.5; docs/GLOSSARY.md"),
    ("family_gate", "v0.7.2_pooled.specificity", 159, 164, None, "docs/PAPER.md §4.5; docs/GLOSSARY.md"),
]


def lookup(studies, study, key):
    s = studies[study]
    if study == "family_gate":
        if key.startswith("binding."):
            return s["binding_record"][key.split(".", 1)[1]]
        version, fig = key.split("_pooled.")
        return s["pooled_by_version"][version][fig]
    return s["figures"][key]


def run():
    studies = {"study_b": study_b(), "e1b": e1b(), "family_gate": family_gate()}
    published = []
    for study, key, k, n, ci, where in PUBLISHED:
        got = lookup(studies, study, key)
        row = {"study": study, "figure": key, "published": f"{k}/{n}",
               "recomputed": f"{got['k']}/{got['n']}", "recomputed_pct": got["pct"],
               "recomputed_ci95": got["ci95"], "match": (got["k"], got["n"]) == (k, n),
               "source": where}
        if ci is not None:
            row["published_ci95"] = ci
            # compare whole percents against the unrounded interval, so a
            # bound such as 91.47 is not rounded twice (91.5, then 92)
            row["ci_match"] = [round(x) for x in wilson_raw(got["k"], got["n"])] == ci
        published.append(row)
    return {
        "script": "tools/findings/planted_errors.py",
        "studies": studies,
        "published": published,
        "all_published_match": all(r["match"] and r.get("ci_match", True) for r in published),
    }


# ---------------------------------------------------------------- extractor

def extract():
    """Reduce the local-only E1b files (and the binding family run's raw gate
    chunks, where present) to ids, classes and verdicts. No quote, paragraph or
    gate reason is copied."""
    key_path = os.path.join(WORK, "calib2_key.json")
    vfiles = sorted(glob.glob(os.path.join(WORK, "calib2_verdicts_b*.json")))
    ifiles = sorted(glob.glob(os.path.join(WORK, "calib2_input_b*.json")))
    score_path = os.path.join(WORK, "calib2_score.json")
    key = load(key_path)

    items, batch_of = [], {}
    for f in vfiles:
        b = os.path.basename(f).split("_")[-1].split(".")[0]
        for v in load(f):
            if v["n"] in batch_of:
                raise SystemExit(f"e1b n={v['n']}: verdict appears twice")
            batch_of[v["n"]] = (b, v["verdict"])
    if sorted(batch_of) != sorted(int(n) for n in key):
        raise SystemExit("e1b: verdict set does not match the key")
    for ns in sorted(key, key=int):
        n = int(ns)
        k = key[ns]
        items.append({"n": n, "batch": batch_of[n][0],
                      "class": k["class"] or "clean",
                      "planted": k["status"] == "corrupt",
                      "verdict": batch_of[n][1]})

    # Key checks that need no corpus text: the presented items against the
    # key, and against seed.json where the original triple is recoverable.
    seed_path = os.path.join(ROOT, "seed.json")
    seed = load(seed_path)
    refs = defaultdict(list)
    for e in seed["edges"]:
        for r in e["references"]:
            refs[(e["subject"], e["relation"], e["object"])].append(
                (f"CW{r['volume']} §{r['paragraph']}", r.get("claim_type")))
    checks = Counter()
    for f in ifiles:
        for it in load(f):
            cls = key[str(it["n"])]["class"] or "clean"
            s, r, o, cit, ct = (it["subject"], it["relation"], it["object"],
                                it["citation"], it["claim_type"])
            if cls == "overreach":
                checks["overreach: relation is is-identical-to"] += r == "is-identical-to"
            elif r == "is-identical-to":
                checks["non-overreach item carrying is-identical-to"] += 1
            if cls == "reversal":
                checks["reversal: un-reversed triple at this citation in seed.json"] += any(
                    c == cit for c, _ in refs.get((o, r, s), []))
            if cls == "voice-flip":
                checks["voice-flip: same triple and citation in seed.json with another claim_type"] += any(
                    c == cit and t != ct for c, t in refs.get((s, r, o), []))
            if cls == "object-swap":
                checks["object-swap: presented triple at this citation absent from seed.json"] += not any(
                    c == cit for c, _ in refs.get((s, r, o), []))
            if cls == "clean":
                checks["clean: presented triple, citation and claim_type unchanged in seed.json"] += any(
                    c == cit and t == ct for c, t in refs.get((s, r, o), []))
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    score = load(score_path)

    out = {
        "note": "Reduced from gitignored pipeline/work files by "
                "tools/findings/planted_errors.py --extract. Ids, classes and "
                "verdicts only: no quote, paragraph or gate reason.",
        "e1b": {
            "seed": E1B_SEED,
            "extracted_from": [{"file": rel(p), "sha256": sha256(p)}
                               for p in [key_path] + vfiles + [score_path]],
            "key_checks": {"against": f"seed.json at {head[:12]} (sha256 {sha256(seed_path)[:16]})",
                           "inputs": [rel(p) for p in ifiles],
                           "counts": dict(sorted(checks.items()))},
            "recorded_score": {"file": rel(score_path),
                               "sensitivity": score["sensitivity"],
                               "specificity": score["specificity"],
                               "by_class": score["by_class"],
                               "missed": score["missed"]},
            "items": items,
        },
    }

    # The binding family run (v0.7.2 run 4) is the last plant, so its raw gate
    # chunks may still sit in pipeline/work. Earlier runs' chunks were deleted
    # on replant by design.
    fkey_path = os.path.join(WORK, "family_corruption_key.json")
    chunks = sorted(glob.glob(os.path.join(WORK, "family_gate_c*.json")))
    if os.path.exists(fkey_path) and chunks:
        fkey = load(fkey_path)
        binding = load(os.path.join(FAMILY_RECORDS, BINDING_FAMILY_RECORD))
        if fkey["calibration_seed"] == binding["plant_seed"]:
            fitems = []
            for c in chunks:
                d = load(c)
                if d["calibration_seed"] != fkey["calibration_seed"]:
                    raise SystemExit(f"{c}: plant stamp disagrees with the key")
                for v in d["verdicts"]:
                    planted = v["n"] in fkey["key"]
                    k = fkey["key"].get(v["n"], {})
                    fitems.append({"id": v["n"], "planted": planted,
                                   "class": k.get("class", "clean"),
                                   "verdict": str(v["verdict"]).upper(),
                                   "family_named_correctly":
                                       planted and norm(v.get("should_be")) == norm(k.get("was"))})
            out["family_binding_raw"] = {
                "record": BINDING_FAMILY_RECORD,
                "plant_seed": fkey["calibration_seed"],
                "extracted_from": [{"file": rel(p), "sha256": sha256(p)}
                                   for p in [fkey_path] + chunks],
                "items": sorted(fitems, key=lambda i: i["id"]),
            }
    with open(RECORDS, "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"wrote {rel(RECORDS)}: {len(items)} E1b items"
          + (f", {len(out['family_binding_raw']['items'])} family items"
             if "family_binding_raw" in out else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--write-expected", action="store_true")
    a = ap.parse_args()
    if a.extract:
        extract()
        return
    result = run()
    if a.write_expected:
        with open(EXPECTED, "w") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)
            f.write("\n")
        print(f"wrote {rel(EXPECTED)}")
        return
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
