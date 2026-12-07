# The Symbolic World

An atlas and dataset of C. G. Jung's Collected Works. Each connection between two concepts carries a verbatim quote of at most 25 words, with its volume and paragraph, so a reader can check it against the book.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21631523.svg)](https://doi.org/10.5281/zenodo.21631523)
[![integrity](https://github.com/damianspendel/symbolic-world/actions/workflows/tests.yml/badge.svg)](https://github.com/damianspendel/symbolic-world/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/damianspendel/symbolic-world)](https://github.com/damianspendel/symbolic-world/releases/latest)

Live atlas: [symbolicworld.observer](https://symbolicworld.observer). Method paper: [docs/PAPER.md](docs/PAPER.md). How to cite: see [CITATION.cff](CITATION.cff).

![The atlas, showing the graph and a selected concept](docs/img/atlas.png)

The graph holds 1243 concepts, 5134 relations and 6882 citations as of release v3.1.0. Mining of the eleven volumes the graph covers finished in November 2026.

### Ways in

- Explore the atlas at symbolicworld.observer, or start from the ranked concepts index.
- Query the graph from the command line with `tools/query/kg_query.py`.
- Dispute an edge: every citation in the atlas expands to a record and a button that copies a prefilled report. Open it as a [GitHub issue](https://github.com/damianspendel/symbolic-world/issues).
- Read it as linked data: the Turtle files under `exports/rdf/` (graph, ontology and VoID, CC BY 4.0), in the namespace `https://w3id.org/symbolicworld/ns#`.
- Ask it in SPARQL: the query editor at https://sparql.symbolicworld.observer/, the endpoint for programs at https://sparql.symbolicworld.observer/query, and twelve example questions on [/sparql](https://symbolicworld.observer/sparql) and in `tools/sparql/examples/`.

A claim's IRI, `https://w3id.org/symbolicworld/claim/<id>`, opens its evidence page at `https://symbolicworld.observer/record?claim=<id>`, and reference and edge IRIs work the same way.

To cite the atlas, use `CITATION.cff`.

### Project status

Mining of the Collected Works has finished CW 5, 7, 8, 9i, 9ii, 11, 12, 13, 14 and 16, and CW 6 chapters X and XI. The second pass over CW 12, 13 and 14 is complete as of v2.4.0. Issues get a reply within seven days.

## Dispute an edge

Every citation in the atlas expands to its check record and a **dispute
button** that copies a prefilled report. Submit it as a
[GitHub issue](https://github.com/damianspendel/symbolic-world/issues) — disputed
edges are re-reviewed with your objection attached, and outcomes (upheld /
corrected / removed) are published here. If a cited paragraph does not support
its edge, that finding falsifies the edge, publicly.

## Repository map

| Path | Contents |
|---|---|
| `seed.json` | The graph: nodes, edges, references with the full check record |
| `docs/PAPER.md` | Research paper (methods, experiments E0–E10, results) |
| `docs/experiments/` | Every experiment: designs, keys, verdicts, adjudications |
| `docs/ASSUMPTIONS.md` | 16-item assumptions register + community-verification protocol |
| `docs/LEGAL.md` | Legal statement (quotation basis, licensing, takedown) |
| `exports/rdf/` | The RDF export: graph, ontology and VoID as Turtle, CC BY 4.0 |
| `tools/sparql/` | The query service: its image, the twelve example questions and their checks |
| `tools/findings/` | The article's findings, one command each, from the release tags |
| `tools/linking/` | The Wikidata links, and how two model families made and checked them |
| `pipeline/` | Construction pipeline: runners, transaction ledger (`state.json`), batches |
| `tests/test_graph.py` | Integrity validators + 7 self-testing corruption canaries |
| `web/` | The atlas web app (Vite + Cytoscape) |
| `james/` | Second-corpus replication (James, *Varieties*): full reproduction package + [visual graph](https://symbolicworld.observer/james) |
| `manage.sh` | Build / deploy / service management |

## Copyright posture

The Collected Works texts are **not** in this repository and never were. Only ≤25-word
attributed quotations, § numbers, and page numbers are published, in reliance on
quotation and fair-use exceptions. The licence terms (MIT for the code, CC BY 4.0
for the dataset's original structure and metadata, the quotations excluded from
both) are in [NOTICE](NOTICE), and the full position, including the takedown
commitment, is in [docs/LEGAL.md](docs/LEGAL.md).

## Authorship

Damian Spendel, with AI collaborators: Claude Opus 4.8 and Opus 5 (proposal),
Claude Fable 5.x (claim checking, and a draft structure of the paper), Gemini 3.1 Pro
(cross-vendor audit, and the checking of the paper's claims), Claude Code
(orchestration). See the AI-use disclosure on the paper's title page.
