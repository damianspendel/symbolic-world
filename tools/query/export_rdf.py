#!/usr/bin/env python3
"""
export_rdf — emit the graph as Turtle, with families as super-properties.

Read-only, like kg_query: seed.json is opened and never written. With --out-dir
it writes the four files of the publishable export; otherwise it prints the
structure and provenance file to stdout, or to --out.

The shape is the two-tier pattern the precedents table takes from W3C
(FAMILY_DEFINITIONS v0.7.1, line 125): verbatim relations are leaf properties,
families are super-properties, and nothing is renamed. What this exporter
deliberately does NOT emit is documented in the header it writes into every
file it produces.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import unicodedata
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from kg_query import (  # noqa: E402
    Graph, active_declarations, effective_relation, load_json,
    DEFAULT_SEED, DEFAULT_DECLARATIONS,
)

VOCABULARY = load_json(os.path.join(HERE, "vocabulary.json"))
PROPOSERS = load_json(os.path.join(HERE, "proposers.json"))
# Batch records from 2026-11-07 on carry a models field naming the proposer.
BATCH_MODELS = {
    b["id"]: b["models"]["proposer"]
    for b in load_json(os.path.join(HERE, "..", "..", "pipeline", "state.json"))["batches"]
    if (b.get("models") or {}).get("proposer")
}

# The human reviews (release decision 4 for v3.0.0, 28 Nov 2026): the gold set
# of 29 July 2026 and the closed reading records. Each review is one
# sw:HumanReview stage, and a claim read twice has two. The reviewer is the
# person the records name "author".
REPO = os.path.join(HERE, "..", "..")
REVIEW_SETS = (
    ("gold", os.path.join(REPO, "web", "public", "validations.json"), "web/public/validations.json (the gold set)"),
    ("a", os.path.join(REPO, "pipeline", "review", "v3_refs_author.json"), "pipeline/review/v3_refs_author.json (reading A)"),
    ("d", os.path.join(REPO, "pipeline", "review", "v3_refs_author-reread.json"),
     "pipeline/review/v3_refs_author-reread.json (reading D, a re-read of reading A's first 25 items)"),
)
REVIEWER = "author"
REVIEWER_PAIRS = [("a", "prov:Person"), ("rdfs:label", '"Damian Spendel"'),
                  ("rdfs:comment", '"The author, who also built the pipeline. The review records name him author."')]

# The namespace is the "namespace" line of vocabulary.json.
BASE = VOCABULARY["namespace"]
PROVISIONAL = VOCABULARY.get("namespace_provisional", True)
# What each file says about the namespace. While the flag in vocabulary.json is
# true, the files carry the provisional warning; once it is false (w3id.org PR
# 7091, merged 2026-11-06), they state the registration instead.
REGISTERED_NOTE = f"# The namespace {BASE} is registered at w3id.org."

# Damian ruled (2026-11-05) that quotes are found elsewhere: "omit" writes no
# quotes file, and a reader finds each quote on its concept page. "separate"
# would write them to their own file, outside the CC BY grant. No mode puts a
# quote in the CC BY file.
QUOTES_MODE = "omit"

DOI = "10.5281/zenodo.21631523"
# the author's ORCID iD, as the VoID file's creator (v3.0.0)
CREATOR = "https://orcid.org/0009-0000-7576-8223"


def release_version():
    """The release the export belongs to: .zenodo.json's version, as the record states it."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), ".zenodo.json")
    return json.load(open(path, encoding="utf-8"))["version"]
LICENSE = "https://creativecommons.org/licenses/by/4.0/"
GRAPH_FILE = "symbolicworld-graph.ttl"
# The SPARQL service (v3.0.0): the release export, served read-only by Oxigraph at its
# own address. web/build-atlas.mjs names the same address (SPARQL_ADDRESS).
SPARQL_ENDPOINT = "https://sparql.symbolicworld.observer/query"
QUOTES_FILE = "symbolicworld-quotes.ttl"
ONTOLOGY_FILE = "symbolicworld-ontology.ttl"
VOID_FILE = "symbolicworld-void.ttl"

# Links to Wikidata (v3.0.0 item 1). The file keeps every link with its check
# record. Kind "figure" names a graph node (key = node id) and is exported on
# the node. Kinds "author" and "text" name a source_author or source_text string
# of seed.json; since 2026-11-26 they go into the
# RDF export only, on IRIs of their own, and nowhere on the site. A link is
# exported only where link_accepted says so.
LINKS_FILE = os.path.join(HERE, "..", "linking", "wikidata_links.json")
WIKIDATA_ENTITY = "http://www.wikidata.org/entity/"
QID = re.compile(r"Q[1-9][0-9]*\Z")

# Source strings that name a group or a catch-all rather than one author or one
# text. They get no IRI: an IRI for "the alchemists" or "other"
# would read as one agent or one work.
GENERIC_SOURCES = frozenset({"the alchemists", "other", "the gnostics", "the church fathers",
                             "chinese alchemy", "the cabalists", "the ophites"})
# (reference field, link kind, prefix, claim property, rdf:type)
SOURCE_KINDS = (("source_author", "author", "swauthor", "sw:sourceAuthor", "prov:Agent"),
                ("source_text", "text", "swtext", "sw:sourceText", "sw:SourceText"))

PREFIXES = [
    ("rdf", "http://www.w3.org/1999/02/22-rdf-syntax-ns#"),
    ("rdfs", "http://www.w3.org/2000/01/rdf-schema#"),
    ("owl", "http://www.w3.org/2002/07/owl#"),
    ("sw", BASE + "ns#"),
    ("swf", BASE + "family/"),
    ("swr", BASE + "relation/"),
    ("swn", BASE + "node/"),
    ("skos", "http://www.w3.org/2004/02/skos/core#"),
    ("wd", WIKIDATA_ENTITY),
]
PROVENANCE_PREFIXES = PREFIXES + [
    ("xsd", "http://www.w3.org/2001/XMLSchema#"),
    ("prov", "http://www.w3.org/ns/prov#"),
    ("dcterms", "http://purl.org/dc/terms/"),
    ("swe", BASE + "edge/"),
    ("swc", BASE + "claim/"),
    ("swt", BASE + "reference/"),
    ("swk", BASE + "stage/"),
    ("swg", BASE + "agent/"),
    ("swauthor", BASE + "author/"),
    ("swtext", BASE + "text/"),
]
NS = dict(PROVENANCE_PREFIXES)

SAFE_LOCAL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*\Z")


def term(prefix, base, local):
    """A prefixed name where the local part is safe for one, else a full IRI."""
    if SAFE_LOCAL.fullmatch(local):
        return f"{prefix}:{local}"
    # a full IRI may not contain spaces or the characters < > " { } | \ ^ `;
    # percent-encode the local part (a verbatim relation string can carry any of them)
    return f"<{base}{quote(local, safe='-_.~!$&*+,;=:@/')}>"


def literal(text):
    escaped = (text.replace("\\", "\\\\").replace('"', '\\"')
               .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
    return f'"{escaped}"'


def model_family(record):
    """'opus (Claude Opus family, ...)' -> 'Opus'."""
    return record.split()[0].capitalize()


def link_accepted(link):
    """A link is exported when the checker accepted it, or when the two models
    disagreed and the maintainer decided to link (a `decision` record,
    2026-11-26). A decision, where there is one, is what counts."""
    decision = link.get("decision")
    if decision:
        return decision.get("verdict") == "accept" and bool(decision.get("decided_by"))
    return link["check"] == "accept"


def wikidata_links(graph, path=LINKS_FILE):
    """The exported links: {node id: qid} in seed node order, for figure links the
    checker accepted. A link naming no node, a malformed QID, a node linked twice,
    or a link proposed and checked by the same model family stops the export."""
    links = load_json(path)["links"]
    ids = {node["id"] for node in graph.nodes}
    chosen = {}
    for link in links:
        if link["kind"] != "figure" or not link_accepted(link):
            continue
        key, qid = link["key"], link["qid"]
        if key not in ids:
            raise ValueError(f"{path}: figure link {key} -> {qid} names no node in {graph.path}")
        if not QID.match(qid):
            raise ValueError(f"{path}: {key} has a malformed QID {qid!r}")
        if key in chosen:
            raise ValueError(f"{path}: node {key} is linked twice")
        if model_family(link["proposed_by"]) == model_family(link["checked_by"]):
            raise ValueError(f"{path}: {key} was proposed and checked by one family")
        chosen[key] = qid
    return {node["id"]: chosen[node["id"]] for node in graph.nodes if node["id"] in chosen}


def source_slug(string):
    """'Pico della Mirandola' -> 'pico-della-mirandola'."""
    ascii_ = unicodedata.normalize("NFKD", string).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")


def source_entities(graph, path=LINKS_FILE):
    """{kind: {string: (slug, qid or None)}} for "author" and "text", sorted by
    string. Every source_author and source_text string of seed.json gets an IRI
    except the generic ones; a string with an accepted link carries its Q-id. A
    link naming no such string, a malformed Q-id, a string linked twice, a link
    one family both proposed and checked, or two strings with one slug stops the
    export."""
    links = load_json(path)["links"]
    out = {}
    for field, kind, *_ in SOURCE_KINDS:
        strings = sorted({ref[field] for edge in graph.edges for ref in edge.get("references") or []
                          if ref.get(field) and ref[field].lower() not in GENERIC_SOURCES})
        slugs = {}
        for string in strings:
            slug = source_slug(string)
            if not slug or slug in slugs:
                raise ValueError(f"{kind} {string!r} has the slug {slug!r}, already taken by {slugs.get(slug)!r}")
            slugs[slug] = string
        chosen = {}
        for link in links:
            if link["kind"] != kind or not link_accepted(link):
                continue
            key, qid = link["key"], link["qid"]
            if key not in strings:
                raise ValueError(f"{path}: {kind} link {key} -> {qid} names no {field} string in {graph.path}")
            if not QID.match(qid):
                raise ValueError(f"{path}: {key} has a malformed QID {qid!r}")
            if key in chosen:
                raise ValueError(f"{path}: {kind} {key} is linked twice")
            if model_family(link["proposed_by"]) == model_family(link["checked_by"]):
                raise ValueError(f"{path}: {key} was proposed and checked by one family")
            chosen[key] = qid
        out[kind] = {string: (source_slug(string), chosen.get(string)) for string in strings}
    return out


def spot_check_state(path=LINKS_FILE):
    """(done, date) from the links file. The export states a spot check only once
    the maintainer has marked the sample, so the VoID never claims one early."""
    if not os.path.exists(path):
        return False, None
    sc = load_json(path).get("spot_check") or {}
    return bool(sc.get("done")) and bool(sc.get("date")), sc.get("date")


def spot_check_sentence(path=LINKS_FILE):
    """One sentence on the maintainer's spot check, from the links file only."""
    done, date = spot_check_state(path)
    if not done:
        return "A seeded sample awaits the maintainer's spot check."
    sc = load_json(path)["spot_check"]
    n, right, wrong = sc.get("checked"), sc.get("right"), sc.get("wrong")
    found = f"found all {n} right" if wrong == 0 else f"found {right} right and {wrong} wrong"
    return (f"The maintainer spot-checked {n} links on {date}, a seeded sample and the links "
            f"accepted on thin evidence, and {found}.")


def link_families(path=LINKS_FILE, kinds=("figure",)):
    """(proposer families, checker families) over the exported links of these
    kinds, as words."""
    links = [l for l in load_json(path)["links"] if l["kind"] in kinds and link_accepted(l)]
    def words(field):
        return " and ".join(sorted({model_family(l[field]) for l in links}))
    return words("proposed_by"), words("checked_by")


def decided_links(path=LINKS_FILE, kinds=("figure", "author", "text")):
    """Exported links of these kinds that carry the maintainer's decision."""
    return [l for l in load_json(path)["links"]
            if l["kind"] in kinds and l.get("decision") and link_accepted(l)]


def source_counts(sources):
    """(author IRIs, linked authors, text IRIs, linked texts)."""
    a, t = sources["author"], sources["text"]
    return (len(a), sum(1 for _, q in a.values() if q), len(t), sum(1 for _, q in t.values() if q))


def links_note(count, sources):
    proposer, checker = link_families(kinds=("figure", "author", "text"))
    authors, linked_authors, texts, linked_texts = source_counts(sources)
    decided = len(decided_links())
    return [
        f"# Links to Wikidata: {count} nodes carry skos:closeMatch to a Wikidata item,",
        "# in their node blocks. The claims block mints an IRI for each source author",
        f"# ({authors}) and source text ({texts}) a claim names, except group names such",
        "# as \"the alchemists\" and \"other\"; a claim points to them by sw:sourceAuthor",
        f"# and sw:sourceText. {linked_authors} of the authors and {linked_texts} of the texts carry",
        "# skos:closeMatch; the rest have an IRI and a label only. These source links",
        "# are in this export only, not on the website. Each link was proposed by one",
        f"# model family ({proposer}) from a public Wikidata search and checked by a",
        f"# second ({checker}); {decided} also carry the maintainer's decision, where",
        "# the two families had disagreed. "
        + spot_check_sentence(),
        "# Only accepted links are here. The check records are in",
        "# tools/linking/wikidata_links.json in the repository.",
    ]


def header(graph, declarations, split_strings, unresolved_declarations, links, sources):
    today = datetime.date.today().isoformat()
    lines = [
        "# The Symbolic World — structure and provenance, Turtle. CC BY 4.0.",
        f"# Generated by tools/query/export_rdf.py on {today} from",
        f"# {os.path.basename(graph.path)} sha256:{graph.digest[:12]} "
        f"({len(graph.nodes)} nodes, {len(graph.edges)} edges) and",
        f"# {os.path.basename(declarations['_path'])}, transcribed from "
        f"FAMILY_DEFINITIONS "
        f"{declarations.get('transcribed_from', {}).get('document_version', '?')}.",
        "#",
        *([
            "# THE NAMESPACE IS PROVISIONAL. This repository has never minted one; the",
            f"# base IRI {BASE} is not registered, so",
            "# these IRIs do not resolve yet. It should be settled by a human before",
            "# anything is published against it.",
        ] if PROVISIONAL else [REGISTERED_NOTE]),
        "#",
        "# Shape: verbatim relations are leaf properties, families are",
        "# super-properties (FAMILY_DEFINITIONS line 125, the W3C two-tier",
        "# pattern). Nothing is renamed; the frozen relation layer stays frozen.",
        "#",
        "# NO TRANSITIVITY AXIOM APPEARS IN THIS FILE, on any property or family.",
        "# FAMILY_DEFINITIONS rejects transitivity outright (line 131): the",
        "# alchemical sequences this graph records are cyclical — the uroboros and",
        "# the Rex cycle — so a transitive `precedes` derives A precedes A. A",
        "# reasoner reading this file will not manufacture chains, because the file",
        "# licenses none.",
        "#",
        "# rdfs:subPropertyOf is asserted ONLY for relation strings that sit in",
        "# exactly one family across the whole graph. Family assignment is per EDGE",
        "# and never per string (FAMILY_DEFINITIONS, rule 1), so a string used in",
        "# two families has no true string-level super-property and gets none here.",
        f"# {len(split_strings)} of the graph's assigned strings split that way; they are",
        "# listed below the family block, with the families they span, and they",
        "# still appear as leaf properties on their edges.",
        "#",
        "# A plain triple carries no family, so the per-edge assignment lives on the",
        "# edge's sw:Relation record in the claims block, not on the triple. Read an",
        "# edge's family there. A reasoner applying rdfs:subPropertyOf can place an",
        "# unassigned edge under the one family its string belongs to; the record,",
        "# not that inference, says whether the edge has a family.",
        "#",
        "# Leaf properties and edge triples use the effective relation only. A verbatim",
        "# string that was normalized away is not in this file: a long predicate can",
        "# repeat the source's words, and this file is under CC BY. The frozen layer",
        "# stays frozen in seed.json.",
        "#",
        "# owl:inverseOf and owl:SymmetricProperty come only from the ACTIVE",
        "# declarations, one axiom per declaration.",
    ]
    if unresolved_declarations:
        lines += [
            "# Declarations restricted to one family are NOT emitted as axioms:",
            "# OWL has no way to scope an inverse to a subset of a property's uses,",
            "# and an unscoped axiom would say more than the document declared.",
        ]
        for decl in unresolved_declarations:
            lines.append(f"#   withheld: {decl['id']} "
                         f"(declared for family {decl['applies_to_family']} only)")
    lines += [
        "#",
        "# The quoted words are NOT in this file. Each reference gives the volume and",
        "# paragraph, and the quote is on the concept page at symbolicworld.observer.",
        "#",
        *links_note(len(links), sources),
        "",
    ]
    return lines


def build(graph, declarations, links=None, sources=None):
    links = wikidata_links(graph) if links is None else links
    sources = source_entities(graph) if sources is None else sources
    families = graph.family_of_string()
    string_families = {}
    for family, strings in families.items():
        for string in strings:
            string_families.setdefault(string, set()).add(family)
    split = sorted(s for s, f in string_families.items() if len(f) > 1)
    single = {s: next(iter(f)) for s, f in string_families.items() if len(f) == 1}

    restricted = [d for d in active_declarations(declarations)
                  if d.get("applies_to_family")]

    out = header(graph, declarations, split, restricted, links, sources)
    for prefix, iri in PREFIXES:
        out.append(f"@prefix {prefix}: <{iri}> .")
    out.append("")

    out.append("# ---- families as super-properties " + "-" * 41)
    out.append("")
    for family in sorted(families):
        out.append(f"{term('swf', PREFIXES[4][1], family)} a owl:ObjectProperty ;")
        out.append(f"    rdfs:label {literal(family)} ;")
        out.append(f"    rdfs:comment {literal(f'Relation family {family}, as defined in docs/FAMILY_DEFINITIONS.md. An assignment on record, not a checked fact.')} .")
        out.append("")

    out.append("# ---- leaf properties " + "-" * 54)
    out.append("")
    all_strings = sorted({effective_relation(e) for e in graph.edges})
    for string in all_strings:
        subject = term("swr", PREFIXES[5][1], string)
        out.append(f"{subject} a owl:ObjectProperty ;")
        if string in single:
            out.append(f"    rdfs:label {literal(string)} ;")
            out.append(f"    rdfs:subPropertyOf "
                       f"{term('swf', PREFIXES[4][1], single[string])} .")
        else:
            out.append(f"    rdfs:label {literal(string)} .")
        out.append("")

    out.append("# ---- strings this graph uses in more than one family " + "-" * 22)
    out.append("# No super-property is asserted for these; the family lives on the edge.")
    for string in split:
        out.append(f"#   {string}: " + ", ".join(sorted(string_families[string])))
    out.append("")

    out.append("# ---- declared inverses and symmetry " + "-" * 39)
    out.append("")
    for decl in active_declarations(declarations):
        if decl.get("applies_to_family"):
            continue
        if decl["kind"] == "inverse":
            out.append(f"{term('swr', PREFIXES[5][1], decl['forward'])} owl:inverseOf "
                       f"{term('swr', PREFIXES[5][1], decl['inverse'])} .")
        else:
            out.append(f"{term('swr', PREFIXES[5][1], decl['relation'])} a "
                       f"owl:SymmetricProperty .")
    out.append("")

    out.append("# ---- nodes " + "-" * 64)
    out.append("")
    for node in graph.nodes:
        out.append(f"{term('swn', PREFIXES[6][1], node['id'])} a sw:Node ;")
        out.append(f"    rdfs:label {literal(node.get('label', node['id']))} ;")
        if node["id"] in links:
            out.append(f"    sw:nodeType {literal(node.get('type', 'unknown'))} ;")
            out.append(f"    skos:closeMatch wd:{links[node['id']]} .")
        else:
            out.append(f"    sw:nodeType {literal(node.get('type', 'unknown'))} .")
        out.append("")

    out.append("# ---- edges " + "-" * 64)
    out.append("# One triple line per stored edge, on the EFFECTIVE relation. Edges that")
    out.append("# share subject, relation and object give the same triple; the sw:Relation")
    out.append("# records below keep them apart. No derived, inferred or closure row")
    out.append("# appears here.")
    out.append("")
    for edge in graph.edges:
        out.append(
            f"{term('swn', PREFIXES[6][1], edge['subject'])} "
            f"{term('swr', PREFIXES[5][1], effective_relation(edge))} "
            f"{term('swn', PREFIXES[6][1], edge['object'])} ."
        )
    out.append("")
    return "\n".join(out)


# ---- claims and provenance ------------------------------------------------

AUDIT_VERDICTS = ("PASS", "SUPPORTED", "PARTIAL", "WRONG",
                  "FINDING-adjudicated", "SPLIT-ADJUDICATED")
RECORD_TO_TERM = {i["record"]: i["id"] for i in VOCABULARY["individuals"] if "record" in i}


def edge_id(edge):
    """Stable across normalization: the frozen wording identifies the edge."""
    key = f"{edge['subject']}|{edge['relation']}|{edge['object']}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def claim_ids(edge):
    """(reference, local id) in seed order. A reference is identified by its place,
    so repairing a quote leaves the IRI alone; a second reference to one paragraph
    takes a numeral."""
    seen, out = {}, []
    base = edge_id(edge)
    for ref in edge.get("references") or []:
        place = f"{ref['volume']}-{ref['paragraph']}"
        seen[place] = seen.get(place, 0) + 1
        out.append((ref, f"{base}-{place}" + (f"-{seen[place]}" if seen[place] > 1 else "")))
    return out


def parse_audit(record):
    """What a crossvendor_checked string states: agent, date, verdict, batch. A part
    the string does not state comes back None, and nothing is emitted for it."""
    head = record.split(" (")[0].strip()
    date = re.search(r"\d{4}-\d{2}-\d{2}", record)
    batch = re.search(r"\bb-[a-z0-9-]*[a-z0-9]", record)
    tokens = re.split(r"[,;:()\s]+", record.split(" — ")[0])
    verdict = next((v for v in AUDIT_VERDICTS if v in tokens), None)
    return {"agent": head, "date": date.group(0) if date else None,
            "verdict": verdict, "batch": batch.group(0) if batch else None}


def date_literal(value):
    return f'"{value}"^^xsd:date'


def statement(subject, pairs):
    lines = [f"{subject} " + " ;\n    ".join(f"{p} {o}" for p, o in pairs) + " ."]
    return lines[0]


def named(prefix, local):
    return term(prefix, NS[prefix], local)


def stage_block(local, kind, target, agent=None, date=None, extra=()):
    """One prov:Activity. Only the fields the record states are passed in."""
    pairs = [("a", f"sw:{kind}")]
    if target:
        pairs.append(("prov:used", target))
    if agent:
        pairs.append(("prov:wasAssociatedWith", named("swg", agent)))
    if date:
        pairs.append(("dcterms:date", date_literal(date)))
    pairs.extend(extra)
    return statement(named("swk", local), pairs)


def audit_block(local, target, record, correction_note=False):
    parsed = parse_audit(record)
    extra = [("sw:auditRecord", literal(record))]
    if parsed["verdict"]:
        extra.append(("sw:verdict", literal(parsed["verdict"])))
    if parsed["batch"]:
        extra.append(("sw:batch", literal(parsed["batch"])))
    # release decision 5 for v3.0.0: the reference has a correction note, which
    # shows on /record beside this stamp. Its text can quote the paragraph, so
    # the CC BY file carries the flag and not the words
    if correction_note:
        extra.append(("sw:hasCorrectionNote", "true"))
    return stage_block(local, "CrossVendorAudit", target, parsed["agent"], parsed["date"], extra), parsed["agent"]


def human_reviews():
    """{claim local id: [review]} in the order of REVIEW_SETS. A gold-set entry
    names its claim by subject|relation|object and place, which gives the local id
    of the first reference at that place; the readings store the id itself."""
    out = {}
    for name, path, record in REVIEW_SETS:
        data = load_json(path)
        rows = data["validations"] if name == "gold" else data
        for row in rows:
            if name == "gold":
                key = hashlib.sha256(row["key"].encode("utf-8")).hexdigest()[:16]
                local, date = f"{key}-{row['volume']}-{row['paragraph']}", row["date"]
            else:
                local, date = row["claim_id"], row["saved"][:10]
            out.setdefault(local, []).append({"set": name, "date": date, "verdict": row["support"],
                                              "record": record, "release": row.get("graph_release")})
    return out


def review_block(local, claim, review):
    extra = [("sw:reviewVerdict", literal(review["verdict"])), ("sw:reviewRecord", literal(review["record"]))]
    if review["release"]:
        extra.append(("sw:reviewedRelease", literal(review["release"])))
    if review["set"] == "d":
        extra.append(("sw:rereadOf", named("swk", f"{local}-review-a")))
    return stage_block(f"{local}-review-{review['set']}", "HumanReview", claim, REVIEWER, review["date"], extra)


def proposer_for(batch):
    """(agent, as recorded, source) for a mining batch, from proposers.json or the
    models field of the batch record in pipeline/state.json. A batch with its own
    record, or inside an arc whose close note covers every window, is "record"; any
    other b- batch is "procedure". None for an excluded batch and for a reference
    whose audit names no batch."""
    if not batch or batch in PROPOSERS["excluded"]:
        return None
    entry = PROPOSERS["records"].get(batch)
    if entry is None and batch in BATCH_MODELS:
        entry = {"agent": BATCH_MODELS[batch], "as_recorded": BATCH_MODELS[batch]}
    if entry is None:
        arc, _, window = batch.rpartition("-")
        covered = PROPOSERS["arc_records"].get(arc)
        if covered and window.isdigit() and int(window) <= covered["windows"]:
            entry = covered
    if entry is not None:
        return entry.get("agent"), entry["as_recorded"], "record"
    return None, PROPOSERS["procedure"]["as_recorded"], "procedure"


def assigned_by(value):
    """A `by` string as recorded, less a parenthetical that quotes the text: this
    goes in the CC BY file."""
    if "'" in value or '"' in value:
        return value.split(" (")[0]
    return value


def gate_family(agent):
    """'claude-fable-5' -> 'Claude Fable 5', as web/src/checker.js names it on the
    site (Damian, 2026-11-26). None for an id of another shape."""
    m = re.match(r"claude-([a-z]+)-(\d+)\b", agent)
    return f"Claude {m.group(1).capitalize()} {m.group(2)}" if m else None


def agent_pairs(agent, gates):
    """A gate agent keeps its IRI, takes its family as its label, and says that the
    record names the family only. Other agents keep the id as recorded."""
    if agent == REVIEWER:
        return REVIEWER_PAIRS
    family = gate_family(agent) if agent in gates else None
    if not family:
        return [("a", "prov:SoftwareAgent"), ("rdfs:label", literal(agent))]
    return [("a", "prov:SoftwareAgent"), ("rdfs:label", literal(family)),
            ("rdfs:comment", literal(f"The records identify this gate as {agent}, an id that names the "
                                     f"model family only, not a model version."))]


def build_claims(graph, sources=None):
    """Relation records, claims, references and stages. Reads only seed.json fields.
    Notes and normalization qualifiers stay out: they can carry quoted words."""
    sources = source_entities(graph) if sources is None else sources
    out, agents, proposals = [], set(), {}
    gates = {ref["verified_by"] for edge in graph.edges for ref in edge.get("references") or []
             if ref.get("verified_by")}
    gates |= {edge["relation_normalized"]["verified_by"] for edge in graph.edges
              if isinstance(edge.get("relation_normalized"), dict) and edge["relation_normalized"].get("verified_by")}

    reviews = human_reviews()
    for edge in graph.edges:
        eid = edge_id(edge)
        subject = named("swe", eid)
        effective = effective_relation(edge)
        family = edge.get("relation_family") or {}
        norm = edge.get("relation_normalized")
        pairs = [("a", "sw:Relation"),
                 ("rdf:subject", named("swn", edge["subject"])),
                 ("rdf:predicate", named("swr", effective)),
                 ("rdf:object", named("swn", edge["object"]))]
        if family.get("value"):
            pairs.append(("sw:family", named("swf", family["value"])))
        if family.get("state"):
            pairs.append(("sw:familyState", "sw:" + RECORD_TO_TERM[family["state"]]))
        rungs = []
        checks, stages = [], []
        if family:
            extra = []
            if family.get("by"):
                extra.append(("sw:assignedBy", literal(assigned_by(family["by"]))))
            if family.get("audit"):
                extra.append(("sw:familyAudit", literal(family["audit"])))
            stages.append(stage_block(f"{eid}-family", "FamilyAssignment", subject,
                                      date=family.get("date"), extra=extra))
            checks.append(named("swk", f"{eid}-family"))
        if family.get("state") == "assigned":
            rungs.append("sw:FamilyAssigned")
        if isinstance(norm, dict) and norm.get("relation"):
            rungs.append("sw:Normalized")
            if norm.get("proposed_by") or norm.get("proposed_date"):
                stages.append(stage_block(f"{eid}-norm-proposal", "Proposal", subject,
                                          norm.get("proposed_by"), norm.get("proposed_date")))
                checks.append(named("swk", f"{eid}-norm-proposal"))
                if norm.get("proposed_by"):
                    agents.add(norm["proposed_by"])
            if norm.get("verified_by") or norm.get("verified_date"):
                stages.append(stage_block(f"{eid}-norm-gate", "GateCheck", subject,
                                          norm.get("verified_by"), norm.get("verified_date")))
                checks.append(named("swk", f"{eid}-norm-gate"))
                if norm.get("verified_by"):
                    agents.add(norm["verified_by"])
            if norm.get("crossvendor_checked"):
                block, agent = audit_block(f"{eid}-norm-audit", subject, norm["crossvendor_checked"])
                stages.append(block)
                checks.append(named("swk", f"{eid}-norm-audit"))
                agents.add(agent)
        pairs += [("sw:reachedRung", r) for r in rungs]
        pairs += [("sw:checkedBy", c) for c in checks]
        out.append(statement(subject, pairs))
        out.extend(stages)

        for ref, local in claim_ids(edge):
            claim, reference = named("swc", local), named("swt", local)
            pairs = [("a", "sw:Claim"), ("sw:ofRelation", subject), ("sw:hasEvidence", reference)]
            if ref.get("claim_type"):
                pairs.append(("sw:voice", "sw:" + RECORD_TO_TERM[ref["claim_type"]]))
            if ref.get("source"):
                pairs.append(("sw:voiceSource", literal(ref["source"])))
            for field, kind, prefix, prop, _ in SOURCE_KINDS:
                if ref.get(field) in sources[kind]:
                    pairs.append((prop, named(prefix, sources[kind][ref[field]][0])))
            confidence = ref.get("confidence")
            if confidence:
                level = confidence.split("->")[-1].strip()
                pairs.append(("sw:commitment", "sw:" + RECORD_TO_TERM[level]))
                if level != confidence:
                    pairs.append(("sw:confidenceAsRecorded", literal(confidence)))
            # "verified" means attested and gate-passed (the paper's §2)
            if ref.get("verified"):
                pairs += [("sw:reachedRung", "sw:Attested"), ("sw:reachedRung", "sw:ModelSupported")]
            if ref.get("crossvendor_checked"):
                pairs.append(("sw:reachedRung", "sw:CrossChecked"))
            stages = []
            if ref.get("verified_by") or ref.get("verified_date"):
                # a reference with a correction note and no audit stage carries the
                # flag on its gate stage instead (release decision 5)
                flag = [("sw:hasCorrectionNote", "true")] if ref.get("correction_note") and not ref.get("crossvendor_checked") else []
                stages.append(stage_block(f"{local}-gate", "GateCheck", claim,
                                          ref.get("verified_by"), ref.get("verified_date"), flag))
                pairs.append(("sw:checkedBy", named("swk", f"{local}-gate")))
                if ref.get("verified_by"):
                    agents.add(ref["verified_by"])
            if ref.get("crossvendor_checked"):
                block, agent = audit_block(f"{local}-audit", claim, ref["crossvendor_checked"],
                                           bool(ref.get("correction_note")))
                stages.append(block)
                pairs.append(("sw:checkedBy", named("swk", f"{local}-audit")))
                agents.add(agent)
                batch = parse_audit(ref["crossvendor_checked"])["batch"]
                proposer = proposer_for(batch)
                if proposer:
                    proposals[batch] = proposer
                    pairs.append(("prov:wasGeneratedBy", named("swk", f"proposal-{batch}")))
            # a person read this claim: the rung, whatever the verdict, and one
            # stage per review, the verdict beside it (release decision 4)
            for review in reviews.pop(local, []):
                if ("sw:reachedRung", "sw:HumanReviewed") not in pairs:
                    pairs.append(("sw:reachedRung", "sw:HumanReviewed"))
                stages.append(review_block(local, claim, review))
                pairs.append(("sw:checkedBy", named("swk", f"{local}-review-{review['set']}")))
                agents.add(REVIEWER)
            out.append(statement(claim, pairs))
            out.append(statement(reference, [("a", "sw:Reference"),
                                             ("sw:volume", literal(str(ref["volume"]))),
                                             ("sw:paragraph", str(ref["paragraph"]))]))
            out.extend(stages)

    if reviews:
        # reviews of claims a later correction retired: the review describes the
        # claim as read, and its IRI resolves through /record to what became of it
        out += ["", "# ---- reviews of claims no longer in the graph " + "-" * 30]
        for local, rows in sorted(reviews.items()):
            for review in rows:
                out.append(review_block(local, named("swc", local), review))
            agents.add(REVIEWER)

    out += ["", "# ---- one Proposal per mining batch " + "-" * 40]
    for batch in sorted(proposals):
        agent, as_recorded, source = proposals[batch]
        extra = [("sw:batch", literal(batch)),
                 ("sw:proposerAsRecorded", literal(as_recorded)),
                 ("sw:attributionSource", literal(source))]
        out.append(stage_block(f"proposal-{batch}", "Proposal", None, agent, extra=extra))
        if agent:
            agents.add(agent)

    head = ["", "# ---- claims and provenance " + "-" * 48,
            "# One sw:Relation per edge, one sw:Claim and one sw:Reference per citation.",
            "# Stages are prov:Activity records with only what seed.json states. Dates are",
            "# xsd:date on dcterms:date because the record holds no time of day, and",
            "# prov:endedAtTime requires one. A claim links to its batch's sw:Proposal",
            "# by prov:wasGeneratedBy, where tools/query/proposers.json or the models field",
            "# of the batch record in pipeline/state.json gives a source: \"record\" (a",
            "# batch record names the proposer) or \"procedure\" (the documented",
            "# mining procedure does). A claim whose audit names no batch, or whose batch",
            "# is excluded there, has no Proposal stage. No record gives a mining date.",
            "# Notes and normalization qualifiers are not exported: they can carry quoted",
            "# words, and this file is under CC BY. An audit stage carries",
            "# sw:hasCorrectionNote where the reference has a correction note, which shows on",
            "# the claim's /record page. A sw:HumanReview is one person's reading of a claim",
            "# against its paragraph, with the verdict, the date and the record it comes from.", ""]
    for prefix, iri in PROVENANCE_PREFIXES:
        head.append(f"@prefix {prefix}: <{iri}> .")
    head.append("")
    for agent in sorted(agents):
        head.append(statement(named("swg", agent), agent_pairs(agent, gates)))
    head += ["", "# ---- source authors and texts " + "-" * 45,
             "# One IRI per source_author or source_text string as seed.json records it,",
             "# labelled with that string. Two strings for one work are not merged. A",
             "# skos:closeMatch appears only where tools/linking/wikidata_links.json holds",
             "# an accepted link with its check record.", ""]
    for field, kind, prefix, prop, rdf_type in SOURCE_KINDS:
        for string, (slug, qid) in sources[kind].items():
            pairs = [("a", rdf_type), ("rdfs:label", literal(string))]
            if qid:
                pairs.append(("skos:closeMatch", f"wd:{qid}"))
            head.append(statement(named(prefix, slug), pairs))
    return "\n".join(head + out) + "\n"


def build_graph_file(graph, declarations, links=None, sources=None):
    sources = source_entities(graph) if sources is None else sources
    return build(graph, declarations, links, sources) + build_claims(graph, sources)


def build_quotes(graph):
    """The quotations, each naming its source, under the exclusion in docs/LEGAL.md §6."""
    rights = ("The verbatim quotations from C. G. Jung's Collected Works are excluded from the "
              "MIT and CC BY 4.0 grants. They remain with their rights holders and appear here "
              "in reliance on quotation and fair-use exceptions: 17 U.S.C. 107, CDPA s. 30, "
              "InfoSoc Directive art. 5(3)(d) and URG art. 25. Anyone who reuses the dataset "
              "must make their own assessment of the quotations for their own use.")
    out = ["# The Symbolic World — quotations, Turtle.",
           "#",
           "# THE CC BY 4.0 GRANT DOES NOT COVER THIS FILE.",
           f"# {rights}",
           "# Each quotation is at most 25 words from one paragraph of the Collected Works,",
           "# translated by R.F.C. Hull, Bollingen Series XX. The statement of the basis is",
           "# docs/LEGAL.md in the repository. The file also holds the frozen wording of",
           "# normalized relations, since a long predicate can repeat the source's words.",
           "#",
           f"# THE NAMESPACE IS PROVISIONAL: {BASE} is not registered." if PROVISIONAL else REGISTERED_NOTE,
           ""]
    for prefix, iri in PROVENANCE_PREFIXES:
        out.append(f"@prefix {prefix}: <{iri}> .")
    out += ["", statement(f"<{BASE}data/quotations>", [
        ("dcterms:title", literal("The Symbolic World: quotations")),
        ("dcterms:rights", literal(rights)),
        ("dcterms:source", literal("C. G. Jung, Collected Works, translated by R.F.C. Hull, Bollingen Series XX")),
    ]), ""]
    for edge in graph.edges:
        for ref, local in claim_ids(edge):
            out.append(statement(named("swt", local), [
                ("sw:quote", literal(ref["quote"])),
                ("sw:volume", literal(str(ref["volume"]))),
                ("sw:paragraph", str(ref["paragraph"])),
            ]))
    # the frozen wording of normalized relations: see the graph file's header
    frozen = {}
    for edge in graph.edges:
        if effective_relation(edge) != edge["relation"]:
            frozen[edge_id(edge)] = edge["relation"]
    out += ["", "# ---- frozen wording of normalized relations " + "-" * 31, ""]
    for string in sorted(set(frozen.values())):
        out.append(statement(named("swr", string), [("a", "owl:ObjectProperty"), ("rdfs:label", literal(string))]))
    for eid, string in frozen.items():
        out.append(statement(named("swe", eid), [("sw:verbatimRelation", named("swr", string))]))
    return "\n".join(out) + "\n"


# ---- the ontology of claims and warrants -----------------------------------

def vocab_term(name):
    """A vocabulary.json reference: prefixed names pass through, bare ids are ours."""
    return name if ":" in name else f"sw:{name}"


def build_ontology(graph):
    ontology = f"<{BASE}ns>"
    out = ["# The Symbolic World — an ontology of claims and warrants, built on PROV-O. CC BY 4.0.",
           "#",
           f"# THE NAMESPACE IS PROVISIONAL: {BASE} is not registered." if PROVISIONAL else REGISTERED_NOTE,
           "#",
           "# This describes what the atlas records about a claim. It is not a domain ontology",
           "# of Jung's concepts: no class hierarchy over the nodes, no domain or range on any",
           "# relation or family, nothing inferred from a node's type. NO TRANSITIVITY AXIOM",
           "# APPEARS IN THIS FILE. The families are object properties; the verbatim relations",
           "# are leaf properties under them in the graph file, for strings in exactly one family.",
           "#",
           "# The graph file links nodes to Wikidata by skos:closeMatch. No term in this file",
           "# is linked.",
           ""]
    for prefix, iri in PROVENANCE_PREFIXES:
        out.append(f"@prefix {prefix}: <{iri}> .")
    out += ["", statement(ontology, [
        ("a", "owl:Ontology"),
        ("rdfs:label", literal(VOCABULARY["title"])),
        ("rdfs:comment", literal(VOCABULARY["definition_note"])),
        ("owl:imports", "<http://www.w3.org/ns/prov-o#>"),
        ("dcterms:license", f"<{LICENSE}>"),
        ("dcterms:creator", literal("Damian Spendel")),
        ("owl:versionInfo", literal(release_version())),
        ("dcterms:modified", date_literal(datetime.date.today().isoformat())),
    ]), ""]

    def common(item):
        return [("rdfs:label", literal(item["label"])), ("rdfs:comment", literal(item["comment"])),
                ("rdfs:isDefinedBy", ontology)]

    individuals = VOCABULARY["individuals"]
    for item in VOCABULARY["classes"]:
        pairs = [("a", "owl:Class")] + [("rdfs:subClassOf", vocab_term(p)) for p in item.get("parents", [])]
        if item.get("closed"):
            members = " ".join(f"sw:{i['id']}" for i in individuals if i["class"] == item["id"])
            pairs.append(("owl:oneOf", f"( {members} )"))
        out.append(statement(f"sw:{item['id']}", pairs + common(item)))
    out.append("")
    for item in individuals:
        pairs = [("a", "owl:NamedIndividual"), ("a", f"sw:{item['class']}")]
        if item.get("record"):
            pairs.append(("sw:recordedAs", literal(item["record"])))
        out.append(statement(f"sw:{item['id']}", pairs + common(item)))
    for item in VOCABULARY["annotation_properties"]:
        out.append(statement(f"sw:{item['id']}", [("a", "owl:AnnotationProperty")] + common(item)))
    out.append("")
    for kind, group in (("owl:ObjectProperty", "object_properties"), ("owl:DatatypeProperty", "datatype_properties")):
        for item in VOCABULARY[group]:
            pairs = [("a", kind)] + [("rdfs:subPropertyOf", vocab_term(p)) for p in item.get("parents", [])]
            if item.get("domain"):
                pairs.append(("rdfs:domain", vocab_term(item["domain"])))
            if item.get("range"):
                pairs.append(("rdfs:range", vocab_term(item["range"])))
            if item.get("xsd"):
                pairs.append(("rdfs:range", f"xsd:{item['xsd']}"))
            out.append(statement(f"sw:{item['id']}", pairs + common(item)))
    out += ["", "# ---- the relation families " + "-" * 48, ""]
    for family in sorted(graph.family_of_string()):
        out.append(statement(named("swf", family), [
            ("a", "owl:ObjectProperty"),
            ("rdfs:label", literal(family)),
            ("rdfs:comment", literal(f"Relation family {family}, as defined in docs/FAMILY_DEFINITIONS.md. An assignment on record, not a checked fact.")),
            ("rdfs:isDefinedBy", ontology)]))
    return "\n".join(out) + "\n"


# ---- VoID ------------------------------------------------------------------

def count_triples(text):
    import rdflib
    return len(rdflib.Graph().parse(data=text, format="turtle"))


def build_void(graph, graph_text, ontology_text, quotes_text, links, sources=None):
    today = datetime.date.today().isoformat()
    sources = source_entities(graph) if sources is None else sources
    authors, linked_authors, texts, linked_texts = source_counts(sources)
    dataset = f"<{BASE}data/graph>"
    linkset = f"<{BASE}data/graph-wikidata>"
    source_linkset = f"<{BASE}data/sources-wikidata>"
    wikidata = "<https://www.wikidata.org/>"
    proposer, checker = link_families()
    references = sum(len(e.get("references") or []) for e in graph.edges)
    partitions = (("sw:Node", len(graph.nodes)), ("sw:Relation", len(graph.edges)),
                  ("sw:Claim", references), ("sw:Reference", references),
                  ("sw:HumanReview", sum(len(rows) for rows in human_reviews().values())))
    out = ["# The Symbolic World — VoID description. CC BY 4.0.",
           "#",
           *([f"# THE NAMESPACE IS PROVISIONAL: {BASE} is not registered, so the IRIs here",
              "# do not resolve yet."] if PROVISIONAL else [REGISTERED_NOTE]),
           "#",
           f"# The graph file's {len(links)} skos:closeMatch links from nodes to Wikidata, and",
           f"# its {linked_authors + linked_texts} from source authors and texts, are described below as two",
           "# void:Linksets, each a subset of the graph dataset.",
           "",
           "@prefix void: <http://rdfs.org/ns/void#> .",
           "@prefix foaf: <http://xmlns.com/foaf/0.1/> ."]
    for prefix, iri in PROVENANCE_PREFIXES:
        out.append(f"@prefix {prefix}: <{iri}> .")
    pairs = [("a", "void:Dataset"),
             ("dcterms:title", literal("The Symbolic World: structure and provenance")),
             ("dcterms:description", literal(f"A knowledge graph of C. G. Jung's Collected Works, generated from seed.json sha256:{graph.digest[:12]}.")),
             ("dcterms:creator", f"<{CREATOR}>"),
             ("dcterms:license", f"<{LICENSE}>"),
             ("dcterms:identifier", literal(DOI)),
             ("owl:versionInfo", literal(release_version())),
             ("dcterms:isPartOf", f"<https://doi.org/{DOI}>"),
             ("dcterms:modified", date_literal(today)),
             ("void:uriSpace", literal(BASE)),
             ("void:vocabulary", f"<{BASE}ns>"),
             ("void:vocabulary", "<http://www.w3.org/ns/prov#>"),
             # the file itself, as the site serves it (Damian, 2026-11-11, for v2.4.0):
             # the w3id data/ address answers 302 to the DOI landing page
             ("void:dataDump", f"<https://symbolicworld.observer/{GRAPH_FILE}>"),
             ("void:sparqlEndpoint", f"<{SPARQL_ENDPOINT}>"),
             ("void:triples", f'{count_triples(graph_text)}'),
             ("void:entities", f"{sum(n for _, n in partitions)}")]
    pairs += [("void:classPartition", f"[ void:class {c} ; void:entities {n} ]") for c, n in partitions]
    if links:
        pairs.append(("void:subset", linkset))
    if linked_authors + linked_texts:
        pairs.append(("void:subset", source_linkset))
    # rdfs:seeAlso, not void:subset: the quotations must not read as part of a CC BY dataset
    if quotes_text is not None:
        pairs.append(("rdfs:seeAlso", f"<{BASE}data/quotations>"))
    out += ["", statement(dataset, pairs), "",
            statement(f"<{BASE}ns>", [
                ("a", "void:Dataset"),
                ("dcterms:title", literal(VOCABULARY["title"])),
                ("dcterms:license", f"<{LICENSE}>"),
                ("void:dataDump", f"<https://symbolicworld.observer/{ONTOLOGY_FILE}>"),
                ("void:triples", f"{count_triples(ontology_text)}")])]
    if links:
        out += ["", statement(linkset, [
            ("a", "void:Linkset"),
            ("dcterms:title", literal("The Symbolic World: links to Wikidata")),
            ("dcterms:description", literal(
                "Links from nodes of the graph to Wikidata items, by skos:closeMatch. "
                f"Each link was proposed by one model family ({proposer}) from a public "
                f"Wikidata search and checked by a second family ({checker}). "
                + spot_check_sentence() + " "
                + "Only links the checker accepted are "
                "exported; the check records are in tools/linking/wikidata_links.json in "
                "the repository.")),
            ("void:subjectsTarget", dataset),
            ("void:objectsTarget", wikidata),
            ("void:linkPredicate", "skos:closeMatch"),
            ("void:triples", f"{len(links)}")])]
    if linked_authors + linked_texts:
        s_proposer, s_checker = link_families(kinds=("author", "text"))
        decided = decided_links(kinds=("author", "text"))
        dates = sorted({l["decision"]["date"] for l in decided})
        out += ["", statement(source_linkset, [
            ("a", "void:Linkset"),
            ("dcterms:title", literal("The Symbolic World: source authors and texts linked to Wikidata")),
            ("dcterms:description", literal(
                "Links from the source authors and source texts that claims name (sw:sourceAuthor, "
                "sw:sourceText) to Wikidata items, by skos:closeMatch: "
                f"{linked_authors} of {authors} authors and {linked_texts} of {texts} texts. "
                f"Each link was proposed by one model family ({s_proposer}) from a public Wikidata "
                f"search and checked by a second family ({s_checker}). "
                + (f"For {len(decided)} where the two disagreed, the maintainer decided "
                   f"on {' and '.join(dates)}. " if decided else "")
                + spot_check_sentence() + " "
                + "A source with no accepted link has an IRI and a label and no closeMatch. These "
                "links are in the RDF export only, not on the website; the check records are in "
                "tools/linking/wikidata_links.json in the repository.")),
            ("void:subjectsTarget", dataset),
            ("void:objectsTarget", "<https://www.wikidata.org/>"),
            ("void:linkPredicate", "skos:closeMatch"),
            ("void:triples", f"{linked_authors + linked_texts}")])]
    if links or linked_authors + linked_texts:
        out += ["", statement(wikidata, [
                ("a", "void:Dataset"),
                ("dcterms:title", literal("Wikidata")),
                ("foaf:homepage", wikidata),
                ("void:uriSpace", literal(WIKIDATA_ENTITY))])]
    if quotes_text is not None:
        # dcterms:rights, not dcterms:license: the CC BY grant excludes this subset
        out += ["", statement(f"<{BASE}data/quotations>", [
            ("a", "void:Dataset"),
            ("dcterms:title", literal("The Symbolic World: quotations")),
            ("dcterms:rights", literal("Excluded from the CC BY 4.0 grant. See the statement in the file and docs/LEGAL.md.")),
            ("void:dataDump", f"<{BASE}data/{QUOTES_FILE}>"),
            ("void:triples", f"{count_triples(quotes_text)}"),
            ("void:entities", f"{references}")])]
    return "\n".join(out) + "\n"


def build_all(graph, declarations, quotes_mode=None):
    """{file name: Turtle text} for the publishable export."""
    mode = quotes_mode or QUOTES_MODE
    links = wikidata_links(graph)
    sources = source_entities(graph)
    files = {GRAPH_FILE: build_graph_file(graph, declarations, links, sources),
             ONTOLOGY_FILE: build_ontology(graph)}
    quotes = build_quotes(graph) if mode == "separate" else None
    if quotes is not None:
        files[QUOTES_FILE] = quotes
    files[VOID_FILE] = build_void(graph, files[GRAPH_FILE], files[ONTOLOGY_FILE], quotes, links, sources)
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="export_rdf",
        description="Emit seed.json as Turtle. Read-only; the graph is never written.")
    parser.add_argument("--seed", default=DEFAULT_SEED)
    parser.add_argument("--declarations", default=DEFAULT_DECLARATIONS)
    parser.add_argument("--out", help="write the graph file here instead of stdout")
    parser.add_argument("--out-dir", help="write all four files of the export here")
    args = parser.parse_args(argv)

    graph = Graph(args.seed)
    declarations = load_json(args.declarations)
    declarations["_path"] = args.declarations
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        for name, text in build_all(graph, declarations).items():
            with open(os.path.join(args.out_dir, name), "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"wrote {os.path.join(args.out_dir, name)}: {len(text.encode('utf-8'))} bytes", file=sys.stderr)
        return 0

    turtle = build_graph_file(graph, declarations)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(turtle)
        print(f"wrote {args.out}: {len(turtle.splitlines())} lines, "
              f"{len(graph.edges)} edge triples", file=sys.stderr)
    else:
        sys.stdout.write(turtle)
    return 0


if __name__ == "__main__":
    sys.exit(main())
