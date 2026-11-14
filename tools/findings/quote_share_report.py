#!/usr/bin/env python3
"""The quoted share of the graph, per volume and in aggregate, and the gate on it
(BACKLOG item 17).

  python3 tools/findings/quote_share_report.py               # report and gate; exit 1 on a breach
  python3 tools/findings/quote_share_report.py --markdown    # the table for a release entry
  python3 tools/findings/quote_share_report.py --json        # the figures as JSON
  python3 tools/findings/quote_share_report.py --ref v2.4.0  # seed.json at a tag, through git

Share = quoted letter tokens over corpus letter tokens, both counted with
words() from tests/test_graph.py. The numerator is every reference's quote in
seed.json, grouped by the reference's volume. The denominator is the volume's
total in tools/findings/corpus_token_counts.json, a tracked file of counts
written from the local corpus by corpus_token_counts.py, so this script and
its test run in CI without the corpus. The aggregate is over the volumes the
graph cites.

The gate fails when
  - any volume's share exceeds CAP_PCT, the per-volume cap in
    pipeline/mining/quote_share.py (9.0, Damian 2026-11-11), the same constant
    the trilogy prechecks apply at mining time;
  - the aggregate exceeds AGGREGATE_CAP_PCT, once Damian sets it. While it is
    None the aggregate is reported and never fails;
  - the graph cites a volume the counts file does not cover.
It runs from tests/test_quote_share.py, tools/pages/preflight.py and CI.

Release step. At the freeze, from the tagged tree, run
  python3 tools/findings/corpus_token_counts.py --check
  python3 tools/findings/quote_share_report.py --markdown
The first confirms the denominators against the local corpus; the second
prints a markdown table of per-volume and aggregate shares. docs/RELEASES.md
binds its figures as {{tokens}} from the release record rather than as typed
numbers (its editorial note), so pasting the table there types figures into
the file; binding them as tokens needs web/build-atlas.mjs to read --json.
"""
import argparse
import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "pipeline", "mining"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_graph import words  # noqa: E402
from quote_share import CAP_PCT  # noqa: E402
from corpus_token_counts import volume_key, OUT as COUNTS_PATH  # noqa: E402

# The ceiling on the aggregate share, in percent of the mined volumes.
# Damian's to set (BACKLOG item 17); not set yet. While None the gate reports
# the aggregate and does not fail on it.
AGGREGATE_CAP_PCT = None


def load_seed(ref=None):
    if ref is None:
        with open(os.path.join(ROOT, "seed.json"), encoding="utf-8") as f:
            return json.load(f)
    raw = subprocess.run(["git", "show", f"{ref}:seed.json"], cwd=ROOT,
                         capture_output=True, check=True).stdout
    return json.loads(raw)


def load_counts(path=COUNTS_PATH):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {v: d["letter_tokens"] for v, d in data["volumes"].items()}


def compute(seed, counts):
    quoted, refs = {}, {}
    for e in seed["edges"]:
        for r in e.get("references", []):
            v = str(r.get("volume"))
            quoted[v] = quoted.get(v, 0) + len(words(r.get("quote", "")))
            refs[v] = refs.get(v, 0) + 1
    rows = []
    for v in sorted(quoted, key=volume_key):
        c = counts.get(v)
        rows.append({"volume": v, "references": refs[v], "quoted": quoted[v], "corpus": c,
                     "pct": (100.0 * quoted[v] / c) if c else None})
    covered = [r for r in rows if r["corpus"]]
    q = sum(r["quoted"] for r in covered)
    c = sum(r["corpus"] for r in covered)
    return {"volumes": rows,
            "aggregate": {"volumes": len(covered), "references": sum(r["references"] for r in covered),
                          "quoted": q, "corpus": c, "pct": (100.0 * q / c) if c else 0.0}}


_UNSET = object()


def evaluate(report, cap_pct=None, aggregate_cap_pct=_UNSET):
    """The breaches, as sentences. Empty means the gate passes. The caps default
    to the module constants, read at call time."""
    cap_pct = CAP_PCT if cap_pct is None else cap_pct
    aggregate_cap_pct = AGGREGATE_CAP_PCT if aggregate_cap_pct is _UNSET else aggregate_cap_pct
    fails = []
    for r in report["volumes"]:
        if r["corpus"] is None:
            fails.append(f"CW {r['volume']}: cited by the graph but missing from corpus_token_counts.json")
        elif r["pct"] > cap_pct:
            fails.append(f"CW {r['volume']}: {r['pct']:.2f}% exceeds the per-volume cap of {cap_pct}%")
    agg = report["aggregate"]["pct"]
    if aggregate_cap_pct is not None and agg > aggregate_cap_pct:
        fails.append(f"aggregate: {agg:.2f}% exceeds the aggregate cap of {aggregate_cap_pct}%")
    return fails


def render_text(report):
    cap_pct, aggregate_cap_pct = CAP_PCT, AGGREGATE_CAP_PCT
    out = ["quoted share: quoted letter tokens / corpus letter tokens (tests/test_graph.py words())"]
    for r in report["volumes"]:
        pct = f"{r['pct']:5.2f}%" if r["pct"] is not None else "  n/a "
        corpus = r["corpus"] if r["corpus"] is not None else "?"
        out.append(f"  CW {r['volume']:<4} {r['quoted']:>7} / {corpus:>8} = {pct}  (cap {cap_pct}%)")
    a = report["aggregate"]
    cap = f"cap {aggregate_cap_pct}%" if aggregate_cap_pct is not None else "no cap set: Damian's to set"
    out.append(f"  all      {a['quoted']:>7} / {a['corpus']:>8} = {a['pct']:5.2f}%  ({cap}; "
               f"{a['references']} references, {a['volumes']} volumes)")
    hi = max((r for r in report["volumes"] if r["pct"] is not None), key=lambda r: r["pct"], default=None)
    if hi:
        out.append(f"  highest: CW {hi['volume']} at {hi['pct']:.2f}%")
    return "\n".join(out)


def render_markdown(report):
    out = ["| Volume | Quoted words | Volume words | Quoted share |",
           "|---|---:|---:|---:|"]
    for r in report["volumes"]:
        pct = f"{r['pct']:.2f}%" if r["pct"] is not None else "n/a"
        corpus = f"{r['corpus']:,}" if r["corpus"] is not None else "n/a"
        out.append(f"| CW {r['volume']} | {r['quoted']:,} | {corpus} | {pct} |")
    a = report["aggregate"]
    out.append(f"| All {a['volumes']} volumes | {a['quoted']:,} | {a['corpus']:,} | {a['pct']:.2f}% |")
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ref", help="read seed.json at this git ref instead of the working tree")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--markdown", action="store_true", help="print the release-notes table")
    g.add_argument("--json", action="store_true", help="print the figures as JSON")
    args = ap.parse_args(argv)
    report = compute(load_seed(args.ref), load_counts())
    fails = evaluate(report)
    if args.markdown:
        print(render_markdown(report))
    elif args.json:
        print(json.dumps(dict(report, cap_pct=CAP_PCT, aggregate_cap_pct=AGGREGATE_CAP_PCT,
                              breaches=fails), indent=1))
    else:
        print(render_text(report))
    if fails:
        print("QUOTED SHARE OVER CAP", file=sys.stderr)
        for f in fails:
            print(f"FAIL {f}", file=sys.stderr)
        return 1
    if not (args.markdown or args.json):
        print("quoted share within caps")
    return 0


if __name__ == "__main__":
    sys.exit(main())
