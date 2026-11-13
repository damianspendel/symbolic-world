#!/usr/bin/env python3
"""Score a gate baseline with Study B's scorer, unchanged.

tools/studies/study_b_score.py is imported, not copied. Its two path constants
are pointed at the baseline: WORK stays at Study B's sealed key
(pipeline/work/study_b/key.json), DOCS becomes pipeline/work/baselines/RUN/score/,
which receives a copy of the run's verdicts.jsonl. study_b_score.main() then runs
as written and leaves its RESULT.json and RESULTS.md (with gate reasons) in that
local directory. Its RESULT.json labels every run "claude-fable-5", a constant in
the scorer; this wrapper replaces that label with the run's own gate model.

Two rules are reported:
  pre-registered  Study B's: CORRECTED or FALSE and the reason or corrections
                  name the corrupted component (study_b_score.names_component)
  any flag        E1b's: any CORRECTED or FALSE, no diagnosis required
                  (as tools/findings/planted_errors.py reports "flagged_any")

The tracked file, docs/experiments/baselines/RUN_NAME.json, holds verdict labels,
corrected field names and scores only: no paragraph text, no quote, no reason.

  python3 tools/studies/baselines/score_baseline.py r1
  python3 tools/studies/baselines/score_baseline.py study_b   # reproduces 76/100, 88/100
"""
import argparse
import contextlib
import io
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "studies"))
import study_b_score  # noqa: E402  the pre-registered scorer, unchanged

BASE = ROOT / "pipeline" / "work" / "baselines"
OUT = ROOT / "docs" / "experiments" / "baselines"
STUDY_B_DOCS = ROOT / "docs" / "experiments" / "study_b"
CLASSES = ["near-referent-drift", "subject-expansion", "analogy-to-identity", "hedge-deletion"]

RUNS = {
    "r1": {"name": "self_verification_opus",
           "label": "Self-verification: the proposer's family (Opus) as the gate"},
    "r2": {"name": "auditor_gemini_as_gate",
           "label": "Auditor family as the gate: gemini-3.1-pro-preview"},
    "r3": {"name": "fable_current",
           "label": "Planted errors on the current Fable model"},
    # repeat runs, the same runner on fresh, blind gates (README "Repeat runs")
    "r4": {"name": "repeat_opus_run2", "label": "Repeat run 2 of r1: Opus (claude-opus-5-5) as the gate"},
    "r5": {"name": "repeat_opus_run3", "label": "Repeat run 3 of r1: Opus (claude-opus-5-5) as the gate"},
    "r6": {"name": "repeat_gemini_run2", "label": "Repeat run 2 of r2: gemini-3.1-pro-preview as the gate"},
    "r7": {"name": "repeat_gemini_run3", "label": "Repeat run 3 of r2: gemini-3.1-pro-preview as the gate"},
    "r8": {"name": "repeat_fable_run2", "label": "Repeat run 2 of r3: the current Fable model as the gate"},
    "r9": {"name": "repeat_fable_run3", "label": "Repeat run 3 of r3: the current Fable model as the gate"},
    "study_b": {"name": None,
                "label": "Study B as recorded (claude-fable-5, 2026-09-01/02): reproduction check"},
}


def rate(k, n):
    lo, hi = study_b_score.wilson(k, n)
    return {"k": k, "n": n, "pct": round(study_b_score.pct(k, n), 1),
            "ci95": [round(100 * lo, 1), round(100 * hi, 1)]}


def score(run):
    if run == "study_b":
        verdict_src = STUDY_B_DOCS / "verdicts.jsonl"
        work = BASE / "study_b_check"
    else:
        work = BASE / run
        verdict_src = work / "verdicts.jsonl"
    score_dir = work / "score"
    score_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(verdict_src, score_dir / "verdicts.jsonl")

    study_b_score.DOCS = score_dir  # WORK keeps pointing at Study B's key
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = study_b_score.main(False)
    if rc != 0:
        raise SystemExit(f"study_b_score.main returned {rc}")
    res = json.loads((score_dir / "RESULT.json").read_text(encoding="utf-8"))

    verdicts = {}
    for line in (score_dir / "verdicts.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            v = json.loads(line)
            verdicts[int(v["n"])] = v
    models = sorted({v["gate_model"] for v in verdicts.values()})
    res["gate_model"] = models[0] if len(models) == 1 else models
    (score_dir / "RESULT.json").write_text(json.dumps(res, indent=1, ensure_ascii=False),
                                           encoding="utf-8")

    key = json.loads((study_b_score.WORK / "key.json").read_text(encoding="utf-8"))["key"]
    missed = {m["n"] for m in res["misses"]}
    items, flagged, n_cls = [], {c: 0 for c in CLASSES}, {c: 0 for c in CLASSES}
    clean_flag = clean_n = 0
    for ns in sorted(key, key=int):
        n, k, v = int(ns), key[ns], verdicts[int(ns)]
        is_flag = v["verdict"] in study_b_score.FLAG
        cls = "clean" if k["status"] == "clean" else k["class"]
        corr = v.get("corrections")
        row = {"n": n, "class": cls, "verdict": v["verdict"],
               "corrected_fields": sorted(corr) if isinstance(corr, dict) else []}
        if cls == "clean":
            clean_n += 1
            clean_flag += is_flag
        else:
            n_cls[cls] += 1
            flagged[cls] += is_flag
            row["caught"] = n not in missed
        items.append(row)

    corrupt = sum(n_cls.values())
    s, sp = res["sensitivity"], res["specificity"]
    return {
        "run": run,
        "label": RUNS[run]["label"],
        "gate_model": res["gate_model"],
        "study": "B", "study_seed": res["study_seed"], "planted_at": res["planted_at"],
        "graph_commit": res["commit"],
        "scorer": "tools/studies/study_b_score.py (unchanged, imported)",
        "pre_registered_rule": {
            "rule": "CORRECTED or FALSE, and the reason or corrections name the corrupted component",
            "sensitivity": rate(s["caught"], s["n"]),
            "specificity": rate(sp["clean_true"], sp["n"]),
            "by_class": {c: rate(res["by_class"][c]["caught"], res["by_class"][c]["n"])
                         for c in CLASSES},
            "flagged_not_diagnosed": res["flagged_not_diagnosed"],
            "flagged_not_diagnosed_by_class": {c: res["by_class"][c]["flagged_not_diagnosed"]
                                               for c in CLASSES},
            "missed_items": sorted(missed),
            "flagged_controls": sorted(c["n"] for c in res["control_flags"]),
        },
        "any_flag_rule": {
            "rule": "any CORRECTED or FALSE (E1b's rule); specificity is unchanged by it",
            "sensitivity": rate(sum(flagged.values()), corrupt),
            "specificity": rate(clean_n - clean_flag, clean_n),
            "by_class": {c: rate(flagged[c], n_cls[c]) for c in CLASSES},
        },
        "verdict_counts": {x: sum(1 for i in items if i["verdict"] == x)
                           for x in ("TRUE", "CORRECTED", "FALSE")},
        "items": items,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run", choices=list(RUNS))
    ap.add_argument("--usage", help="usage summary JSON to embed (from the run directory)")
    a = ap.parse_args()
    out = score(a.run)
    pr, af = out["pre_registered_rule"], out["any_flag_rule"]
    print(f"{a.run} ({out['gate_model']}): sensitivity {pr['sensitivity']['k']}/100 "
          f"{pr['sensitivity']['ci95']}, specificity {pr['specificity']['k']}/100 "
          f"{pr['specificity']['ci95']}; any-flag sensitivity {af['sensitivity']['k']}/100")
    for c in CLASSES:
        print(f"  {c:22s} {pr['by_class'][c]['k']}/25 {pr['by_class'][c]['ci95']}  "
              f"any-flag {af['by_class'][c]['k']}/25")
    if a.run == "study_b":
        recorded = json.loads((STUDY_B_DOCS / "RESULT.json").read_text(encoding="utf-8"))
        ok = (pr["sensitivity"]["k"] == recorded["sensitivity"]["caught"]
              and pr["specificity"]["k"] == recorded["specificity"]["clean_true"])
        print("reproduces Study B's RESULT.json:", ok)
        return 0 if ok else 1
    if a.usage:
        out["usage"] = json.loads(pathlib.Path(a.usage).read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{RUNS[a.run]['name']}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
