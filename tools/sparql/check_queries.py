"""Run the example queries in queries/ on the graph file with rdflib and on a
SPARQL endpoint, and compare the rows.

  python3 tools/sparql/check_queries.py GRAPH.ttl http://localhost:7878/query
  python3 tools/sparql/check_queries.py GRAPH.ttl https://ENDPOINT/query

The endpoint's default graph must hold GRAPH.ttl and nothing else. Every value
is compared by its lexical form, row by row, in the order the query returns.
Where the rows differ and the query ends in LIMIT, both sides run again without
it: if the full results agree, the two engines picked different rows among
those that tie on the ORDER BY key at the limit, which SPARQL leaves open.
Exit status 1 if any full result differs.
"""
import glob
import json
import re
import os
import sys
import time
import urllib.request

import rdflib

HERE = os.path.dirname(os.path.abspath(__file__))


def local_rows(g, q):
    res = g.query(q)
    names = [str(v) for v in res.vars]
    return names, [tuple('' if r[i] is None else str(r[i]) for i in range(len(names))) for r in res]


def remote_rows(url, q):
    req = urllib.request.Request(url, data=q.encode(), method='POST', headers={
        'Content-Type': 'application/sparql-query',
        'Accept': 'application/sparql-results+json',
        'User-Agent': 'symbolicworld-check-queries'})
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.load(r)
    names = d['head']['vars']
    return names, [tuple(b.get(n, {}).get('value', '') for n in names) for b in d['results']['bindings']]


def main(graph, url):
    g = rdflib.Graph()
    t = time.time()
    g.parse(graph, format='turtle')
    print(f'rdflib: {len(g)} triples from {graph}, loaded in {time.time() - t:.0f} s')
    differ = 0
    for path in sorted(glob.glob(os.path.join(HERE, 'queries', '*.rq'))):
        q = open(path).read()
        name = os.path.basename(path)
        t = time.time()
        ln, lr = local_rows(g, q)
        tl = time.time() - t
        t = time.time()
        rn, rr = remote_rows(url, q)
        tr = time.time() - t
        if ln != rn:
            verdict = f'DIFFER: variables {ln} against {rn}'
        elif lr == rr:
            verdict = 'same'
        elif sorted(lr) == sorted(rr):
            verdict = 'same rows, order differs'
        elif re.search(r'\bLIMIT\s+\d+\s*$', q.strip()):
            full = re.sub(r'\s+LIMIT\s+\d+\s*$', '', q.strip())
            fa, fb = local_rows(g, full)[1], remote_rows(url, full)[1]
            verdict = (f'same full result ({len(fa)} rows); ties at the LIMIT picked differently'
                       if sorted(fa) == sorted(fb) else 'DIFFER')
        else:
            verdict = 'DIFFER'
        if verdict.startswith('DIFFER'):
            differ += 1
        print(f'{name:34s} rows {len(lr):3d} / {len(rr):3d}  rdflib {tl:5.1f} s  endpoint {tr:5.2f} s  {verdict}')
        if verdict != 'same':
            only_l = [r for r in lr if r not in rr]
            only_r = [r for r in rr if r not in lr]
            for r in only_l[:5]:
                print('    rdflib only:  ', r)
            for r in only_r[:5]:
                print('    endpoint only:', r)
    print(f'{differ} of {len(glob.glob(os.path.join(HERE, "queries", "*.rq")))} queries differ in their full result')
    return 1 if differ else 0


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
