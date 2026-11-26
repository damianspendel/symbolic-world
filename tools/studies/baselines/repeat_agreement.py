#!/usr/bin/env python3
"""Run-to-run agreement of the gate baselines (README "Repeat runs").

Each gate ran three times on the 200 Study B items with the same runner, prompt,
inputs and scorer: Opus r1/r4/r5, Gemini r2/r6/r7, Fable r3/r8/r9. This tool reads
the tracked per-run results files (labels and scores only) and reports, per gate:

  - per run: sensitivity and specificity with Wilson 95% intervals under the
    pre-registered rule and the any-flag rule, and the spread across runs
  - per pair of runs: the share of items with the same verdict class (flagged =
    CORRECTED or FALSE, passed = TRUE) and Cohen's kappa, over the 100 planted
    items, the 100 controls and all 200; Fleiss' kappa across the three runs
  - the 55 controls flagged by at least one gate in the first round (r1, r2, r3):
    how many change class between this gate's runs; and over all 100 controls,
    how many this gate flags in every run against in at least one run

  usage RUN    write pipeline/work/baselines/RUN/usage_summary.json for a repeat
               run: Gemini from usage.jsonl, Claude from the subagent transcripts
               named in pipeline/work/baselines/repeat_agents.json
  analyze      write docs/experiments/baselines/repeat_agreement.json and print
               the README tables
  determinism  Gemini only: compare r2, r6, r7 on the full verdict, the
               corrections and the reason text (local files, nothing tracked)
"""
import argparse
import itertools
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "studies"))
import study_b_score  # noqa: E402  wilson()

BASE = ROOT / "pipeline" / "work" / "baselines"
OUT = ROOT / "docs" / "experiments" / "baselines"
# The subagent transcripts the usage step reads, from the folder named by SW_TRANSCRIPTS.
TRANSCRIPTS = pathlib.Path(os.environ.get("SW_TRANSCRIPTS", "SW_TRANSCRIPTS-not-set"))

GATES = {
    "opus": {"model": "claude-opus-5-5",
             "runs": {"r1": "self_verification_opus", "r4": "repeat_opus_run2",
                      "r5": "repeat_opus_run3"}},
    "gemini": {"model": "gemini-3.1-pro-preview",
               "runs": {"r2": "auditor_gemini_as_gate", "r6": "repeat_gemini_run2",
                        "r7": "repeat_gemini_run3"}},
    "fable": {"model": "claude-fable-5-2",
              "runs": {"r3": "fable_current", "r8": "repeat_fable_run2",
                       "r9": "repeat_fable_run3"}},
}
FIRST_ROUND = ("r1", "r2", "r3")
GEMINI_PRICE = {"input": 2.0, "output_including_thinking": 12.0}  # USD per 1M, as round 1


def rate(k, n):
    lo, hi = study_b_score.wilson(k, n)
    return {"k": k, "n": n, "ci95": [round(100 * lo, 1), round(100 * hi, 1)]}


def cohen(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def fleiss(rows):
    """rows: per item, a list of 0/1 ratings from m raters."""
    n, m = len(rows), len(rows[0])
    p1 = sum(sum(r) for r in rows) / (n * m)
    pj = [p1, 1 - p1]
    pi = []
    for r in rows:
        c1 = sum(r)
        c0 = m - c1
        pi.append((c1 * (c1 - 1) + c0 * (c0 - 1)) / (m * (m - 1)))
    pbar, pe = sum(pi) / n, sum(p * p for p in pj)
    return None if pe == 1 else round((pbar - pe) / (1 - pe), 3)


def load(name):
    return json.loads((OUT / f"{name}.json").read_text(encoding="utf-8"))


def flags(res):
    return {i["n"]: int(i["verdict"] != "TRUE") for i in res["items"]}


def analyze():
    first = {r: load(GATES[g]["runs"][r]) for g in GATES for r in GATES[g]["runs"]
             if r in FIRST_ROUND}
    classes = {i["n"]: i["class"] for i in first["r1"]["items"]}
    controls = sorted(n for n, c in classes.items() if c == "clean")
    planted = sorted(n for n, c in classes.items() if c != "clean")
    first_flagged = sorted({n for r in FIRST_ROUND for n in controls if flags(first[r])[n]})
    out = {"design": "three runs per gate on the 200 Study B items; flagged = CORRECTED or "
                     "FALSE, passed = TRUE",
           "run_coverage": {
               "three_runs": {g: list(spec["runs"]) for g, spec in GATES.items()},
               "first_run": "r1, r2, r3 (2026-11-13, commit 6756105e); the repeats are "
                            "r4 to r9, the same day",
               "not_repeated": {
                   "claude-fable-5": "Study B's original gate keeps its one run "
                                     "(2026-09-01/02). The Claude Code subagent model setting "
                                     "takes only the aliases sonnet, opus, haiku and fable; "
                                     "fable resolved to claude-fable-5-2, and the run has "
                                     "no other sanctioned way to call claude-fable-5."},
           },
           "flag_reference": "first_round_flagged_controls are the controls flagged by at least "
                             "one gate in the first run (r1, r2 or r3); reading C's Study B "
                             "group uses those first-run flags only",
           "first_round_flagged_controls": len(first_flagged),
           "first_round_flagged_control_items": first_flagged,
           "gates": {}}
    for g, spec in GATES.items():
        if not all((OUT / f"{name}.json").exists() for name in spec["runs"].values()):
            print(f"{g}: not all three runs are scored yet, skipped")
            continue
        runs = {r: load(name) for r, name in spec["runs"].items()}
        fl = {r: flags(res) for r, res in runs.items()}
        per_run = {}
        for r, res in runs.items():
            pr, af = res["pre_registered_rule"], res["any_flag_rule"]
            per_run[r] = {
                "file": spec["runs"][r] + ".json",
                "gate_model": res["gate_model"],
                "pre_registered": {"sensitivity": rate(pr["sensitivity"]["k"], 100),
                                   "specificity": rate(pr["specificity"]["k"], 100)},
                "any_flag": {"sensitivity": rate(af["sensitivity"]["k"], 100),
                             "specificity": rate(af["specificity"]["k"], 100)},
                "verdict_counts": res["verdict_counts"],
            }
        spread = {}
        for rule in ("pre_registered", "any_flag"):
            for m in ("sensitivity", "specificity"):
                ks = [per_run[r][rule][m]["k"] for r in runs]
                spread[f"{rule}.{m}"] = [min(ks), max(ks)]
        pairs = {}
        for a, b in itertools.combinations(runs, 2):
            row = {}
            for label, ns in (("planted", planted), ("controls", controls),
                              ("all", planted + controls)):
                xa, xb = [fl[a][n] for n in ns], [fl[b][n] for n in ns]
                row[label] = {"same": sum(x == y for x, y in zip(xa, xb)), "n": len(ns),
                              "cohen_kappa": cohen(xa, xb)}
            pairs[f"{a}-{b}"] = row
        fk = {}
        for label, ns in (("planted", planted), ("controls", controls),
                          ("all", planted + controls)):
            fk[label] = fleiss([[fl[r][n] for r in runs] for n in ns])
        flip55 = [n for n in first_flagged if len({fl[r][n] for r in runs}) > 1]
        all_runs = [n for n in controls if all(fl[r][n] for r in runs)]
        any_run = [n for n in controls if any(fl[r][n] for r in runs)]
        planted_unstable = [n for n in planted if len({fl[r][n] for r in runs}) > 1]
        out["gates"][g] = {
            "model": spec["model"], "runs": per_run, "spread_min_max": spread,
            "pairwise": pairs, "fleiss_kappa": fk,
            "first_round_55": {
                "changed_class_between_runs": len(flip55),
                "flagged_in_every_run": sum(1 for n in first_flagged
                                            if all(fl[r][n] for r in runs)),
                "passed_in_every_run": sum(1 for n in first_flagged
                                           if not any(fl[r][n] for r in runs)),
                "changed_items": flip55,
            },
            "controls_100": {"flagged_in_every_run": len(all_runs),
                             "flagged_in_at_least_one_run": len(any_run),
                             "flagged_in_every_run_items": all_runs,
                             "flagged_in_some_run_items": any_run},
            "planted_100": {"changed_class_between_runs": len(planted_unstable),
                            "changed_items": planted_unstable},
        }
    if all((BASE / r / "verdicts.jsonl").exists() for r in ("r2", "r6", "r7")):
        out["gemini_temperature_0"] = {
            "question": "does temperature 0 make gemini-3.1-pro-preview repeat itself on the "
                        "same request?",
            **determinism(),
            "tokens_per_run": {r: json.loads((BASE / r / "usage_summary.json").read_text())
                               ["totals"] for r in ("r2", "r6", "r7")}}
    path = OUT / "repeat_agreement.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}")
    for g, d in out["gates"].items():
        print(f"\n## {g} ({d['model']})")
        for r, x in d["runs"].items():
            p, a = x["pre_registered"], x["any_flag"]
            print(f"  {r}: pre-reg sens {p['sensitivity']['k']} {p['sensitivity']['ci95']} "
                  f"spec {p['specificity']['k']} {p['specificity']['ci95']} | any-flag sens "
                  f"{a['sensitivity']['k']} {a['sensitivity']['ci95']}  {x['verdict_counts']}")
        print("  spread", d["spread_min_max"])
        for pr, row in d["pairwise"].items():
            print(f"  {pr}: " + "; ".join(
                f"{k} {v['same']}/{v['n']} k={v['cohen_kappa']}" for k, v in row.items()))
        print("  fleiss", d["fleiss_kappa"])
        print("  55:", {k: v for k, v in d["first_round_55"].items() if k != "changed_items"},
              "| controls:", d["controls_100"]["flagged_in_every_run"], "every /",
              d["controls_100"]["flagged_in_at_least_one_run"], "some",
              "| planted changed:", d["planted_100"]["changed_class_between_runs"])
    return 0


def usage(run):
    d = BASE / run
    if run in ("r6", "r7"):
        recs = [json.loads(l) for l in (d / "usage.jsonl").read_text().splitlines() if l.strip()]
        tot = {k: sum(r["usageMetadata"].get(k, 0) for r in recs)
               for k in ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount",
                         "totalTokenCount")}
        cost = (tot["promptTokenCount"] * GEMINI_PRICE["input"] +
                (tot["candidatesTokenCount"] + tot["thoughtsTokenCount"]) *
                GEMINI_PRICE["output_including_thinking"]) / 1e6
        summary = {
            "source": f"usageMetadata of each generateContent response "
                      f"(pipeline/work/baselines/{run}/usage.jsonl)",
            "model": "gemini-3.1-pro-preview",
            "modelVersion": sorted({r.get("modelVersion") for r in recs}),
            "finishReason": sorted({r.get("finishReason") for r in recs}),
            "calls": len(recs), "retries": sum(r["attempt"] - 1 for r in recs),
            "totals": tot,
            "per_chunk": [{"chunk": r["chunk"], **r["usageMetadata"]} for r in recs],
            "price_usd_per_1M": {**GEMINI_PRICE, "tier": "paid standard, prompts <= 200k tokens",
                                 "source": "aistudio.google.com/docs/pricing, read 2026-11-13"},
            "cost_usd": round(cost, 4),
            "dates": sorted({r["at"][:10] for r in recs}),
        }
    else:
        agents = json.loads((BASE / "repeat_agents.json").read_text())[run]
        per, models, dates = [], set(), set()
        for chunk, aid in sorted(agents.items()):
            files = list(TRANSCRIPTS.glob(f"*/subagents/agent-{aid}.jsonl"))
            if len(files) != 1:
                raise SystemExit(f"{run} {chunk}: transcript for {aid} not found once under {TRANSCRIPTS}")
            seen, row, tools = {}, {"input_tokens": 0, "cache_creation_input_tokens": 0,
                                    "cache_read_input_tokens": 0, "output_tokens": 0}, 0
            cm = set()
            for line in files[0].read_text(encoding="utf-8").splitlines():
                x = json.loads(line)
                if x.get("type") != "assistant":
                    continue
                msg = x["message"]
                cm.add(msg.get("model"))
                dates.add(x.get("timestamp", "")[:10])
                tools += sum(1 for c in msg.get("content", []) if c.get("type") == "tool_use")
                seen[msg["id"]] = msg.get("usage", {})
            for u in seen.values():
                for k in row:
                    row[k] += u.get(k, 0) or 0
            models |= cm
            per.append({"chunk": chunk, "agent_id": aid, "api_calls": len(seen),
                        "tool_calls": tools, **row, "models": sorted(cm)})
        tot = {k: sum(p[k] for p in per) for k in ("input_tokens", "cache_creation_input_tokens",
                                                   "cache_read_input_tokens", "output_tokens")}
        summary = {
            "source": "Claude Code subagent transcripts, per-API-call usage, "
                      "deduplicated by message id",
            "models": sorted(models), "dates": sorted(dates), "subagents": len(per),
            "api_calls": sum(p["api_calls"] for p in per),
            "tool_calls": sum(p["tool_calls"] for p in per),
            "totals": tot, "per_chunk": per, "cost_usd": None,
            "not_measured": "Claude Code subagent calls expose no per-call dollar price. "
                            "Token counts include each subagent's "
                            "harness system prompt and the repo CLAUDE.md, not the gate input "
                            "alone.",
        }
    (d / "usage_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(run, json.dumps({k: summary[k] for k in summary if k not in ("per_chunk",)}))
    return 0


def determinism():
    """Gemini r2, r6, r7: how often the three temperature-0 calls give the same answer."""
    def rows(run):
        return {json.loads(l)["n"]: json.loads(l) for l in
                (BASE / run / "verdicts.jsonl").read_text().splitlines() if l.strip()}
    v = {r: rows(r) for r in ("r2", "r6", "r7")}
    ns = sorted(v["r2"])
    same_label = sum(1 for n in ns if len({v[r][n]["verdict"] for r in v}) == 1)
    same_corr = sum(1 for n in ns if len({json.dumps(v[r][n]["corrections"], sort_keys=True)
                                          for r in v}) == 1)
    same_reason = sum(1 for n in ns if len({v[r][n]["reason"] for r in v}) == 1)
    same_nonempty_reason = sum(1 for n in ns if len({v[r][n]["reason"] for r in v}) == 1
                               and v["r2"][n]["reason"])
    same_all = sum(1 for n in ns if len({json.dumps([v[r][n]["verdict"], v[r][n]["corrections"],
                                                     v[r][n]["reason"]], sort_keys=True)
                                         for r in v}) == 1)
    raw_identical, pair_identical = [], []
    for c in range(1, 9):
        texts = {r: (BASE / r / f"raw_c{c:02d}.json").read_text() for r in v}
        raw_identical.append(len(set(texts.values())) == 1)
        pair_identical += [f"c{c:02d} {a}={b}" for a, b in itertools.combinations(texts, 2)
                           if texts[a] == texts[b]]
    res = {"items": len(ns), "same_three_way_label": same_label,
           "same_corrections": same_corr, "same_reason_text": same_reason,
           "same_nonempty_reason_text": same_nonempty_reason,
           "same_label_corrections_and_reason": same_all,
           "chunks_byte_identical_in_all_three": sum(raw_identical),
           "run_pairs_compared_per_chunk": 24,
           "chunk_pairs_byte_identical": pair_identical}
    print(json.dumps(res))
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("usage")
    u.add_argument("run", choices=["r4", "r5", "r6", "r7", "r8", "r9"])
    sub.add_parser("analyze")
    sub.add_parser("determinism")
    a = ap.parse_args()
    if a.cmd == "usage":
        sys.exit(usage(a.run))
    if a.cmd == "analyze":
        sys.exit(analyze())
    determinism()
