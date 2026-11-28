"""Run the examples in tools/sparql/examples/ against a SPARQL service and record
each one's row count, as the /sparql page states them.

  python3 tools/sparql/run_examples.py https://ENDPOINT/query
  python3 tools/sparql/run_examples.py exports/rdf/symbolicworld-graph.ttl

The second form runs the examples with rdflib on the graph file, the default
graph the service loads: the counts a release's export gives before the
service holds it. The Wikidata examples still ask Wikidata live.

Writes tools/sparql/examples/results.json: the address, the date, and per example
its rows and seconds, or the error it gave. Exit status 1 if any example fails.
The two Wikidata examples ask Wikidata live, so they depend on it being up.
"""
import datetime
import glob
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = os.path.join(HERE, "examples")


def run(url, query):
    req = urllib.request.Request(url, data=query.encode(), method="POST", headers={
        "Content-Type": "application/sparql-query",
        "Accept": "application/sparql-results+json",
        "User-Agent": "symbolicworld-run-examples"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return len(json.load(r)["results"]["bindings"])


def file_runner(path):
    import rdflib
    g = rdflib.Graph()
    g.parse(path)
    return lambda query: len(list(g.query(query)))


def main(url):
    runner = file_runner(url) if url.endswith(".ttl") else (lambda query: run(url, query))
    out, failed = {"endpoint": url if not url.endswith(".ttl") else f"{url}, with rdflib", "date": datetime.date.today().isoformat(), "examples": {}}, 0
    for path in sorted(glob.glob(os.path.join(EXAMPLES, "*.rq")) + glob.glob(os.path.join(EXAMPLES, "held", "*.rq"))):
        name = os.path.basename(path)[:-3]
        t = time.time()
        try:
            rows = runner(open(path).read())
            out["examples"][name] = {"rows": rows, "seconds": round(time.time() - t, 2)}
            print(f"{name:28s} {rows:4d} rows  {time.time() - t:5.2f} s")
        except Exception as e:  # recorded, not hidden
            failed += 1
            out["examples"][name] = {"error": str(e)[:200]}
            print(f"{name:28s} FAILED: {e}")
    json.dump(out, open(os.path.join(EXAMPLES, "results.json"), "w"), indent=1)
    print(f"{len(out['examples']) - failed} of {len(out['examples'])} ran")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
