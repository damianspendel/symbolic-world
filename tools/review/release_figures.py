"""Figures from the human review and its corrections, as release-note tokens.

  python3 tools/review/release_figures.py --json

web/build-atlas.mjs binds these into docs/RELEASES.md, so the release notes carry
no typed figure. Every value is computed from a committed record:
  reading A and D       pipeline/review/v3_refs_author*.json, and the weighted
                        estimate tools/review/analyze.py reports for them
  the corrections       the reading A items named in the graph's notes and in
                        web/retired-ids.json
  the human reviews     tools/query/export_rdf.py's human_reviews()
  the query examples    the .rq files at the top of tools/sparql/examples/
"""
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "query"))


def load(path):
    return json.load(open(os.path.join(ROOT, path), encoding="utf-8"))


def figures():
    a = load("pipeline/review/v3_refs_author.json")
    d = load("pipeline/review/v3_refs_author-reread.json")
    answers = {k: sum(1 for x in a if x["support"] == k) for k in ("supported", "partly", "not-supported")}
    analysis = json.loads(subprocess.run([sys.executable, os.path.join(ROOT, "tools", "review", "analyze.py"), "refs"],
                                         capture_output=True, text=True, check=True, cwd=ROOT).stdout)
    head = analysis["readers"]["author"]["supported_weighted_headline"]
    first = {x["item"]: x["support"] for x in a}
    ok = ("supported", "partly")
    agree = sum(1 for x in d if (x["support"] in ok) == (first[x["item"]] in ok))

    # the reading A items the corrections name: in the graph's notes and in the retired ids
    named = set()
    text = json.dumps(load("seed.json")) + json.dumps(load("web/retired-ids.json"))
    for m in re.finditer(r"reading A,? item (\d+)", text):
        named.add(int(m.group(1)))
    retired = [r for r in load("web/retired-ids.json")["retired"] if "reading A" in r.get("why", "")]
    flagged = {x["item"] for x in a if x["support"] != "supported"}

    import export_rdf
    reviews = export_rdf.human_reviews()
    seed = load("seed.json")
    present = {local for e in seed["edges"] for _, local in export_rdf.claim_ids(e)}

    return {
        "reading_a_n": len(a),
        "reading_a_supported": answers["supported"],
        "reading_a_partly": answers["partly"],
        "reading_a_not_supported": answers["not-supported"],
        "reading_a_weighted_pct": head["pct"],
        "reading_a_ci_low": head["ci95"][0],
        "reading_a_ci_high": head["ci95"][1],
        "reading_d_n": len(d),
        "reading_d_agree_supported_or_partly": agree,
        "corrections_flagged": len(flagged),
        "corrections_applied": len(named & flagged),
        "corrections_retired": len(retired),
        "human_reviews": sum(len(v) for v in reviews.values()),
        "human_reviewed_claims": len(reviews),
        "human_reviewed_claims_in_graph": len(set(reviews) & present),
        "sparql_examples": len(glob.glob(os.path.join(ROOT, "tools", "sparql", "examples", "*.rq"))),
    }


if __name__ == "__main__":
    print(json.dumps(figures(), indent=1))
