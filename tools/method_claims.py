#!/usr/bin/env python3
"""The /method claims register: every statement on /method, and every method
claim on /evidence, against the record or script that proves it.

  python3 tools/method_claims.py              # check the pages against docs/METHOD_CLAIMS.json
  python3 tools/method_claims.py --sentences  # print each page's sentences as the check splits them
  python3 tools/method_claims.py --sources    # print every source value as JSON

The register is docs/METHOD_CLAIMS.json; its header states which sentences
count as factual. The check reads the generated pages (web/public/method.html,
web/public/evidence.html), splits the page's main content into sentences and
requires:

  (a) every sentence is either a claim in the register or listed as
      non-factual, and no non-factual sentence carries a figure;
  (b) every figure in a claim's sentence is accounted for, in order, by the
      claim's figures or labels, and each figure equals what its source
      produces now; a frozen figure's registered value must equal it too;
  (c) every fact a claim asserts without a number holds in its record.

Sources are computed here, in Python, from the tracked records and the
tools/findings scripts, independently of web/build-atlas.mjs, which prints the
same figures from its own code. A disagreement between the two is the failure
this register exists to catch.

Some sources need what CI does not have: a release tag (fetch-depth 0 brings
them) or the local corpus (data/, never committed). Such a source reports
itself unavailable and the check names it rather than passing it.
"""
from __future__ import annotations

import ast
import glob

import inspect
import json
import os
import re
import subprocess
import sys
from html.parser import HTMLParser

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REGISTER = os.path.join(ROOT, "docs", "METHOD_CLAIMS.json")
FINDINGS = os.path.join(ROOT, "tools", "findings")


class Unavailable(Exception):
    """A source that cannot be computed in this checkout (tag or corpus missing)."""


# --------------------------------------------------------------- sentences

BLOCK = {"p", "li", "h1", "h2", "h3", "td", "th", "figcaption", "div", "section",
         "figure", "ul", "ol", "table", "tr", "thead", "tbody", "br"}
# the /evidence card parts, which the page shows as separate lines
BLOCK_SPAN = re.compile(r"\b(land-card-[tdk]|land-starts)\b")


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.spans = [], 0, []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self.skip += 1
        if tag == "span":
            block = bool(BLOCK_SPAN.search(dict(attrs).get("class") or ""))
            self.spans.append(block)
            self.out.append("\n" if block else " ")
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip -= 1
        if tag == "span":
            self.out.append("\n" if (self.spans.pop() if self.spans else False) else " ")
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", data))   # source line breaks are layout


def page_main(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    m = re.search(r"<main\b[^>]*>(.*?)</main>", raw, re.S)
    if not m:
        raise SystemExit(f"{path}: no <main> element")
    return m.group(1)


# abbreviations whose full stop does not end a sentence
_PROTECT = [("C. G. ", "C.\x00G.\x00"), ("e.g. ", "e.g.\x00"), ("i.e. ", "i.e.\x00")]


def sentences(fragment):
    p = _Text()
    p.feed(fragment)
    text = "".join(p.out)
    out = []
    for block in text.split("\n"):
        block = re.sub(r"\s+([.,;:)])", r"\1", re.sub(r"\s+", " ", block)).strip()
        if not block:
            continue
        for a, b in _PROTECT:
            block = block.replace(a, b)
        for s in re.split(r"(?<=[.?!])\s+(?=[A-Z0-9“\"'(*/])", block):
            s = s.strip()
            for a, b in _PROTECT:
                s = s.replace(b, a)
            if s:
                out.append(s)
    return out


# A figure is a number written in digits, or a number word from two to twenty.
# "one" is left out: the pages use it as an article far more than as a count
# ("one claim", "one of the two"); a sentence where it is a count names it in
# its figures anyway. Digits inside identifiers do not count: version strings
# (v0.7.2), model ids (gemini-3.1-pro-preview), DOIs, CW volume ids such as 9ii,
# and paragraph signs (§264).
NUM_WORDS = ("two three four five six seven eight nine ten eleven twelve thirteen "
             "fourteen fifteen sixteen seventeen eighteen nineteen twenty").split()
FIGURE = re.compile(r"(?<![\w.\-/§])(\d+(?:\.\d+)?)(?![\w\-/]|\.\d)|\b(" + "|".join(NUM_WORDS) + r")\b",
                    re.I)


def figures_in(sentence):
    return [m.group(1) or m.group(2).lower() for m in FIGURE.finditer(sentence)]


def shape(sentence):
    """The sentence with every figure replaced by #: the key a claim is found by,
    so a live count can move without unmapping its sentence."""
    return FIGURE.sub("#", sentence)


# ----------------------------------------------------------------- records

_cache: dict = {}


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _json(rel):
    if rel not in _cache:
        _cache[rel] = json.loads(_read(rel))
    return _cache[rel]


def seed():
    return _json("seed.json")


def refs():
    return [r for e in seed()["edges"] for r in e.get("references", [])]


def _unversioned():
    """Settled family records that name no ruleset version in any field."""
    return [fam(e) for e in seed()["edges"]
            if fam(e).get("state") in ("assigned", "no-family", "text-undecided")
            and not re.search(r"\bv\d+\.\d", json.dumps(fam(e)))]


def fam(e):
    return e.get("relation_family") or {}


def by_values():
    return [str(fam(e).get("by") or "") for e in seed()["edges"]]


def script(name):
    """The output of a tools/findings script, run in-process (each takes under a
    second). ablation.py reads its release tag through git; without the tag it
    is unavailable."""
    key = ("script", name)
    if key not in _cache:
        sys.path.insert(0, FINDINGS)
        try:
            mod = __import__(name)
            if name == "ablation":
                tag = mod.DEFAULT_RELEASE
                if not tag_exists(tag):
                    raise Unavailable(f"tag {tag} not in this clone (ablation.py reads it)")
                _cache[key] = json.loads(json.dumps(mod.run(tag)))
            else:
                _cache[key] = json.loads(json.dumps(mod.run()))
        finally:
            sys.path.remove(FINDINGS)
    return _cache[key]


def tag_exists(tag):
    return subprocess.run(["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                          cwd=ROOT, capture_output=True).returncode == 0


def at(obj, path):
    for k in path:
        obj = obj[k]
    return obj


def tag_seed(tag):
    key = ("tag_seed", tag)
    if key not in _cache:
        r = subprocess.run(["git", "show", f"{tag}:seed.json"], cwd=ROOT, capture_output=True)
        if r.returncode:
            raise Unavailable(f"tag {tag} not in this clone")
        _cache[key] = json.loads(r.stdout)
    return _cache[key]


def binding_ruleset():
    return re.search(r"^# Relation families.*?(v[\d.]+)", _read("docs/FAMILY_DEFINITIONS.md"), re.M).group(1)


def calib_runs(version):
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "pipeline", "family_calibration", "records", "*.json"))):
        with open(f, encoding="utf-8") as fh:
            r = json.load(fh)
        if r.get("definitions_version") == version:
            out.append(r)
    return out


def pooled(field):
    """planted_errors.py's family-gate figures pooled over every run at the
    binding ruleset: studies.family_gate.pooled_by_version.<ruleset>.<field>."""
    return at(script("planted_errors"), ["studies", "family_gate", "pooled_by_version", binding_ruleset()] + field)


def adjudication(cls):
    """Step 4's outcome classes over ablation.py's overall.adjudication_outcomes."""
    o = at(script("ablation"), ["overall", "adjudication_outcomes"])
    test = {"dropped": lambda k: k.startswith("dropped-"),
            "corrected": lambda k: re.match(r"^kept-.*-corrected$", k) is not None,
            "overruled": lambda k: k == "kept-finding-overruled",
            "deferred": lambda k: k == "deferred",
            "all": lambda k: True}[cls]
    return sum(v for k, v in o.items() if test(k))


def test_graph_tree():
    return ast.parse(_read("tests/test_graph.py"))


def canary_cases():
    """The corruptions tests/test_graph.py canaries() plants: the keys of its
    `cases` dict, read from the source (running it needs the corpus)."""
    fn = next(n for n in ast.walk(test_graph_tree()) if isinstance(n, ast.FunctionDef) and n.name == "canaries")
    d = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign)
             and any(isinstance(t, ast.Name) and t.id == "cases" for t in n.targets))
    return len(d.keys)


def test_graph_constant(name):
    for n in test_graph_tree().body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets):
            return ast.literal_eval(n.value)
    raise KeyError(name)


def test_graph_passes():
    """Runs tests/test_graph.py, which needs the gitignored corpus."""
    if not os.path.exists(os.path.join(ROOT, "data", "paragraphs.jsonl")):
        raise Unavailable("the corpus (data/paragraphs.jsonl) is local-only")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_graph.py")],
                       cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0 and "ALL PASSED" in r.stdout


def file_size_label(rel):
    """The size as the build prints it under the /evidence download links
    (fmtSize in web/build-atlas.mjs: MB to one decimal from 1 MB, else whole kB)."""
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        raise Unavailable(f"{rel} is generated by the build and not in this checkout")
    n = os.path.getsize(path)
    return f"{n / 1e6:.1f}" if n >= 1e6 else str(max(1, round(n / 1e3)))


def module_constant(rel, name):
    return re.search(rf'^{name}\s*=\s*"([^"]+)"', _read(rel), re.M).group(1)


def wilson_level():
    sys.path.insert(0, FINDINGS)
    try:
        import planted_errors
        z = inspect.signature(planted_errors.wilson_raw).parameters["z"].default
    finally:
        sys.path.remove(FINDINGS)
    return {1.96: 95, 1.645: 90, 2.576: 99}[z]


def works():
    return _json("works.json")["works"]


def volumes_cited():
    """The cited volumes in works.json order, each once: the works bar's segments."""
    have = {str(r["volume"]) for r in refs()}
    return [v for v in dict.fromkeys(str(w["volume"]) for w in works()) if v in have]


def in_works(r):
    return any(str(w["volume"]) == str(r["volume"])
               and w["first_paragraph"] <= int(r["paragraph"]) <= w["last_paragraph"] for w in works())


def has_ref(subject, relation, obj, volume, paragraph):
    return any(e["subject"] == subject and e["relation"] == relation and e["object"] == obj
               and any(str(r["volume"]) == volume and int(r["paragraph"]) == paragraph
                       for r in e["references"]) for e in seed()["edges"])


def stamps():
    return [str(r["crossvendor_checked"]) for r in refs() if r.get("crossvendor_checked")]


def premerge():
    """(date, batch) of every pre-merge audit stamp."""
    return [(m.group(3), m.group(1)) for s in stamps()
            for m in [re.search(r"pre-merge, (b-[a-z0-9-]+), ([A-Za-z-]+), (\d{4}-\d{2}-\d{2})", s)] if m]


def volumes_from(batch):
    """Volumes with a b-* window at or after `batch` in state.json's order."""
    ids = [b["id"] for b in _json("pipeline/state.json")["batches"]]
    out = set()
    for bid in ids[ids.index(batch):]:
        m = re.match(r"b-cw(\d+i*)-", bid)
        if m:
            out.add(m.group(1))
    return out


def _merged(b):
    """A merged batch. Status strings are freeform prose (CLAUDE.md trap 6), so
    the word is matched at the start only, never as a substring."""
    return re.match(r"merged(?: \(|$)", str(b.get("status", ""))) is not None


# the gate model as the batch result of its day names it, before
# batches[].models existed: "gated by Fable 5" (b-cw9ii-1, 2026-08-05),
# "Fable 5.1" or the id claude-fable-5-1 (from b-cw11-4, 2026-10-19)
_GATE_IN_PROSE = re.compile(r"\b(?:gated by|gate ran (?:in-session )?on|Fable gate ran in-session \([^)]*?)"
                            r"\s*(?:Fable (\d+(?:\.\d+)?)|claude-fable-(\d+(?:-\d+)?))\b")


def gate_versions():
    """Every gate model version recorded for a merged batch, as a model id:
    batches[].models.gate where recorded (since 2026-11-06), else the version
    the batch's result names in a gate phrase."""
    out = set()
    for b in _json("pipeline/state.json")["batches"]:
        if not _merged(b):
            continue
        g = (b.get("models") or {}).get("gate")
        if g:
            out.add(str(g))
            continue
        for m in _GATE_IN_PROSE.finditer(str(b.get("result", ""))):
            out.add("claude-fable-" + (m.group(1) or m.group(2)).replace(".", "-"))
    return sorted(out)


FAMILY_BY = ("opus+gemini-agreed", "arms-disagree", "human-adjudication", "precedent (human-adjudication",
             "calibration-flag", "gate-disputes-agreed", "relation-corrected")


def ledger():
    return _read("web/public/ledger.html")


def graph_json_complete():
    if not os.path.exists(os.path.join(ROOT, "web", "public", "graph.json")):
        raise Unavailable("web/public/graph.json is generated by the build and not in this checkout")
    g = _json("web/public/graph.json")
    return len(g["nodes"]) == len(seed()["nodes"]) and len(g["edges"]) == len(seed()["edges"])


# Every source the register may name, as a function of the tracked records.
# The register tells the reader the record path and field, or the script
# command and output key; this table is where the check computes it.
def sparql_release():
    """The release the SPARQL tile names: SPARQL_PREVIEW_RELEASE while the build's
    SPARQL_PREVIEW is true, else the build's version (web/build-atlas.mjs)."""
    src = open(os.path.join(ROOT, "web", "build-atlas.mjs"), encoding="utf-8").read()
    if re.search(r"^const SPARQL_PREVIEW = true$", src, re.M):
        return re.search(r"^const SPARQL_PREVIEW_RELEASE = '([^']+)'$", src, re.M).group(1)
    return re.search(r"^  version: '([^']+)',", src, re.M).group(1)


SOURCES = {
    # the SPARQL service's tile on /evidence (v3.0.0)
    "sparql.examples": lambda: len(glob.glob(os.path.join(ROOT, "tools", "sparql", "examples", "*.rq"))),
    "sparql.release": sparql_release,
    "sparql.wikidata_examples": lambda: sum(
        "SERVICE <https://query.wikidata.org/" in open(f, encoding="utf-8").read()
        for f in glob.glob(os.path.join(ROOT, "tools", "sparql", "examples", "*.rq"))),
    # the graph, seed.json
    "graph.nodes": lambda: len(seed()["nodes"]),
    "graph.edges": lambda: len(seed()["edges"]),
    "graph.references": lambda: len(refs()),
    "graph.node_kinds": lambda: len({n["type"] for n in seed()["nodes"]}),
    "graph.volumes_cited": volumes_cited,
    "graph.all_refs_gated_by_fable": lambda: all(str(r.get("verified_by", "")).startswith("claude-fable")
                                                 and r.get("verified") is True for r in refs()),
    "graph.all_refs_quoted": lambda: all(str(r.get("quote", "")).strip() for r in refs()),
    "graph.all_refs_stamped_with_date_and_verdict": lambda: all(r.get("verified_by") and r.get("verified_date")
                                                                for r in refs()),
    "graph.all_refs_in_works": lambda: all(in_works(r) for r in refs()),
    "graph.all_refs_cite_a_paragraph": lambda: all(isinstance(r.get("paragraph"), int) for r in refs()),
    "graph.claim_lapis_9ii_264": lambda: has_ref("lapis", "is-projection-of", "the-self", "9ii", 264),
    "graph.cites_cw14_p1": lambda: any(str(r["volume"]) == "14" and int(r["paragraph"]) == 1 for r in refs()),
    "works.cw9ii_is_aion": lambda: any(str(w["volume"]) == "9ii" and "Aion" in w["title"] for w in works()),
    # the audit stamps, seed.json references[].crossvendor_checked
    "audit.stamped": lambda: len(stamps()),
    "audit.unstamped": lambda: len(refs()) - len(stamps()),
    "audit.stamped_pct": lambda: round(100 * len(stamps()) / len(refs())),
    "audit.stamps_bare": lambda: sum(1 for s in stamps() if "(" not in s),
    "audit.stamps_name_gemini": lambda: all(s.startswith("gemini") for s in stamps()),
    "audit.premerge_is_the_rule": lambda: len(premerge()) > len(stamps()) / 2,
    "audit.no_window_after_first_aion_audited_post_merge": lambda: (lambda ids: all(
        ids.index(b) <= ids.index("b-cw9ii-1")
        for s in stamps() for b in re.findall(r"post-merge[^,]*, (b-[a-z0-9-]+)|\((b-[a-z0-9-]+) post-merge", s)
        for b in [b[0] or b[1]] if b in ids))([x["id"] for x in _json("pipeline/state.json")["batches"]]),
    "audit.first_aion_window_audited_after_merge": lambda: (
        any("post-merge repair, b-cw9ii-1," in s for s in stamps())
        and not any("pre-merge, b-cw9ii-1," in s for s in stamps())),
    "audit.volume_and_sample_passes": lambda: (any("full-volume audit" in s for s in stamps())
                                               and any("stratified audit" in s for s in stamps())),
    "audit.unstamped_in_aion_or_later": lambda: {str(r["volume"]) for r in refs() if not r.get(
        "crossvendor_checked")} <= volumes_from("b-cw9ii-1"),
    # step 4: python3 tools/findings/ablation.py
    "ablation.windows": lambda: at(script("ablation"), ["overall", "windows"]),
    "ablation.windows_with_adjudication_record": lambda: sum(
        1 for w in script("ablation")["windows"] if w["adjudication_record"]),
    "ablation.windows_with_adjudicated_findings": lambda: sum(
        1 for w in script("ablation")["windows"] if w["adjudication_outcomes"]),
    "ablation.some_windows_lack_adjudication": lambda: any(
        w["adjudication_outcomes"] is None for w in script("ablation")["windows"]),
    "ablation.findings": lambda: adjudication("all"),
    "ablation.dropped": lambda: adjudication("dropped"),
    "ablation.corrected": lambda: adjudication("corrected"),
    "ablation.overruled": lambda: adjudication("overruled"),
    "ablation.deferred": lambda: adjudication("deferred"),
    "ablation.precheck_drops": lambda: (lambda f: f["after_precheck"] < f["proposed"])(
        at(script("ablation"), ["overall", "funnel_complete_windows"])),
    "ablation.site_windows": lambda: at(script("ablation"), ["site_figure", "windows"]),
    "ablation.site_proposed": lambda: at(script("ablation"), ["site_figure", "proposed_from_prose"]),
    "ablation.site_merged": lambda: at(script("ablation"), ["site_figure", "merged_from_prose"]),
    # per-batch model ids, pipeline/state.json batches[].models (recorded from 2026-11-06)
    "state.recorded_models_split": lambda: all(
        str(b["models"]["proposer"]).startswith("claude-opus") and str(b["models"]["gate"]).startswith("claude-fable")
        and str(b["models"]["auditor"]).startswith("gemini")
        for b in _json("pipeline/state.json")["batches"] if (b.get("models") or {}).get("proposer")),
    # the gate's model version across merged batches (gate_versions above), and
    # the per-claim record, which names the family id only (claude-fable-5, no
    # version suffix): Damian's version sentence, 2026-11-26
    "state.gate_versions": gate_versions,
    "state.gate_version_changed": lambda: len(gate_versions()) > 1,
    "graph.verified_by_names_family_only": lambda: all(
        re.fullmatch(r"claude-[a-z]+-\d+", str(r.get("verified_by", ""))) for r in refs()),
    # the quote rule and its canaries, tests/test_graph.py
    "rule.max_quote_words": lambda: test_graph_constant("MAX_QUOTE_WORDS"),
    "rule.counts_letter_runs": lambda: 'return re.findall(r"[a-z]+", s.lower())' in _read("tests/test_graph.py"),
    "rule.edge_endpoints": lambda: (lambda ks: ks.pop() if len(ks) == 1 else None)(
        {sum(1 for k in ("subject", "object") if e.get(k)) for e in seed()["edges"]}),
    "rule.canaries": canary_cases,
    "rule.canary_miss_fails": lambda: "[canary] validators failed to catch" in _read("tests/test_graph.py"),
    "rule.test_graph_passes": test_graph_passes,
    # people, rulings and disputes
    "human.validations": lambda: sum(1 for v in _json("web/public/validations.json")["validations"]
                                     if any(f"{e['subject']}|{e['relation']}|{e['object']}" == v["key"]
                                            and any(str(r["volume"]) == str(v["volume"]) and str(r["paragraph"]) == str(v["paragraph"])
                                                    for r in e["references"]) for e in seed()["edges"])),
    "human.validations_by_one_person": lambda: {v["by"] for v in _json("web/public/validations.json")["validations"]}
                                               == {"author"},
    "ledger.human_chips": lambda: ledger().count('title="Author gold-set validation'),
    "human.rulings": lambda: sum(1 for b in by_values() if b.startswith("human-adjudication")),
    "human.queue": lambda: len(_json("web/src/pending.json")["items"]),
    "disputes.count": lambda: len(_json("web/public/disputes.json")["disputes"]),
    "disputes.all_have_objection_and_outcome": lambda: all(
        d.get("objection") and d.get("outcome") for d in _json("web/public/disputes.json")["disputes"]),
    # the relation families
    "families.count": lambda: len(re.findall(r"^### \d+\.\s+[a-z-]+", _read("docs/FAMILY_DEFINITIONS.md"), re.M)),
    "families.ruleset": binding_ruleset,
    "families.arms": lambda: len("opus+gemini".split("+")) if any(
        b.startswith("opus+gemini-agreed") for b in by_values()) else None,
    "families.by_values_known": lambda: all(b.startswith(FAMILY_BY) for b in by_values()),
    "families.pending_mostly_disagreement": lambda: (lambda p: p.count("arms-disagree") > len(p) / 2
                                                     and len(p) > p.count("arms-disagree"))(
        [re.split(r"[ (]", str(fam(e).get("by")))[0] for e in seed()["edges"]
         if fam(e).get("state") == "pending-adjudication"]),
    "families.pending_equals_queue": lambda: sum(
        1 for e in seed()["edges"] if fam(e).get("state") == "pending-adjudication") == len(
        _json("web/src/pending.json")["items"]),
    "families.labels_by_agreement_or_person": lambda: all(
        str(fam(e).get("by")).startswith(("opus+gemini-agreed", "human-adjudication", "precedent (human-adjudication"))
        for e in seed()["edges"] if fam(e).get("state") == "assigned"),
    "families.assignments_carry_ruleset": lambda: all(
        re.search(r"\bv\d+\.\d", json.dumps(fam(e))) for e in seed()["edges"]
        if fam(e).get("state") in ("assigned", "no-family", "text-undecided")),
    "families.unversioned": lambda: len(_unversioned()),
    "families.unversioned_only_august_2026": lambda: bool(_unversioned()) and all(
        str(f.get("date", "")).startswith("2026-08") for f in _unversioned()),
    "families.later_stamps_marked": lambda: all(
        fam(e).get("ruleset_stamp", "").startswith("added ") for e in seed()["edges"]
        if fam(e).get("ruleset") and fam(e)["ruleset"] not in str(fam(e).get("by"))),
    "families.unclassified_kinds": lambda: len({fam(e).get("state") for e in seed()["edges"]}
                                               - {"assigned", "pending-adjudication", None}),
    "families.arms_agreed": lambda: sum(1 for b in by_values() if b.startswith("opus+gemini-agreed")),
    "families.arms_compared": lambda: sum(1 for b in by_values() if b.startswith(
        ("opus+gemini-agreed", "arms-disagree", "human-adjudication"))),
    "families.arms_pct": lambda: "%.1f" % (100 * SOURCES["families.arms_agreed"]() / SOURCES["families.arms_compared"]()),
    "families.arms_other": lambda: len(seed()["edges"]) - SOURCES["families.arms_compared"](),
    "families.other_rest_on_precedent_or_check": lambda: all(
        b.startswith(("precedent", "calibration-flag", "gate-disputes-agreed", "relation-corrected")) for b in by_values()
        if not b.startswith(("opus+gemini-agreed", "arms-disagree", "human-adjudication"))),
    "families.definitions_by_fable": lambda: "drafted 2026-08-06 by the Fable-family" in _read(
        "docs/FAMILY_DEFINITIONS.md"),
    "families.classifiers_not_fable": lambda: (
        module_constant("pipeline/family/classify_gemini_full.py", "MODEL").startswith("gemini")
        and os.path.exists(os.path.join(ROOT, "pipeline", "family", "OPUS_ARM_PROMPT.md"))),
    # the family gate's calibration: python3 tools/findings/planted_errors.py
    "calib.runs": lambda: pooled(["runs"]),
    "calib.failed": lambda: pooled(["runs"]) - pooled(["pass_runs"]),
    "calib.planted_per_run": lambda: (lambda ns: ns.pop() if len(ns) == 1 else None)(
        {r["sensitivity"]["of"] for r in calib_runs(binding_ruleset())}),
    "calib.failed_runs_missed_one": lambda: all(
        r["sensitivity"]["caught"] == r["sensitivity"]["of"] - 1
        for r in calib_runs(binding_ruleset()) if r["verdict"] != "PASS"),
    "calib.pass_bar_is_all": lambda: all(
        (r["verdict"] == "PASS") == (r["sensitivity"]["caught"] == r["sensitivity"]["of"])
        for r in calib_runs(binding_ruleset())),
    "calib.caught": lambda: pooled(["sensitivity", "k"]),
    "calib.planted": lambda: pooled(["sensitivity", "n"]),
    "calib.caught_pct": lambda: "%.1f" % pooled(["sensitivity", "pct"]),
    "calib.caught_lo": lambda: "%.1f" % pooled(["sensitivity", "ci95"])[0],
    "calib.caught_hi": lambda: "%.1f" % pooled(["sensitivity", "ci95"])[1],
    "calib.interval_level": wilson_level,
    "calib.clean": lambda: pooled(["specificity", "k"]),
    "calib.clean_of": lambda: pooled(["specificity", "n"]),
    "calib.gate_model": lambda: (lambda ms: ms.pop() if len(ms) == 1 else sorted(ms))(
        {r["gate_model"] for r in calib_runs(binding_ruleset())}),
    "calib.gate_is_a_classifier": lambda: SOURCES["calib.gate_model"]() == module_constant(
        "pipeline/family/classify_gemini_full.py", "MODEL"),
    "calib.cross_vendor": lambda: SOURCES["calib.gate_model"]().split("-")[0] != module_constant(
        "pipeline/family/classify_gemini_full.py", "MODEL").split("-")[0],
    # external validity: docs/experiments/external_validity_2026-08/results.json
    "ev.works": lambda: _json("docs/experiments/external_validity_2026-08/results.json")["works_consulted"],
    "ev.treated": lambda: _json("docs/experiments/external_validity_2026-08/results.json")["treated"],
    "ev.agrees": lambda: _json("docs/experiments/external_validity_2026-08/results.json")["agrees"],
    "ev.disagrees": lambda: _json("docs/experiments/external_validity_2026-08/results.json")["disagrees"],
    "ev.split": lambda: _json("docs/experiments/external_validity_2026-08/results.json")["scholars_split"],
    "ev.design_page_lists_them": lambda: 'id="checked"' in _read("web/public/ontology.html"),
    # the release the paper describes: git show v1.3.0:seed.json
    "v130.nodes": lambda: len(tag_seed("v1.3.0")["nodes"]),
    "v130.edges": lambda: len(tag_seed("v1.3.0")["edges"]),
    "v130.references": lambda: sum(len(e.get("references", [])) for e in tag_seed("v1.3.0")["edges"]),
    "v130.snapshot_served": lambda: all(os.path.exists(os.path.join(ROOT, "web", "public", "v1.3", f))
                                        for f in ("index.html", "ledger.html")),
    "v130.had_no_families": lambda: not any("relation_family" in e for e in tag_seed("v1.3.0")["edges"]),
    # /evidence: the ledger and the data files
    "ledger.every_reference": lambda: ledger().count('class="refrow"') == len(refs()),
    "export.licence": lambda: module_constant("tools/query/export_rdf.py", "LICENSE"),
    "export.graph_ttl": lambda: file_size_label("web/public/symbolicworld-graph.ttl"),
    "export.ontology_ttl": lambda: file_size_label("web/public/symbolicworld-ontology.ttl"),
    "export.void_ttl": lambda: file_size_label("web/public/symbolicworld-void.ttl"),
    "export.graph_json": lambda: file_size_label("web/public/graph.json"),
    "export.graph_json_complete": graph_json_complete,
    # the citation block: .zenodo.json and CITATION.cff
    "cite.title": lambda: _json(".zenodo.json")["title"],
    "cite.creators": lambda: "; ".join(c["name"] for c in _json(".zenodo.json")["creators"]),
    "cite.concept_doi": lambda: re.search(r"10\.5281/zenodo\.\d+", _read("CITATION.cff")).group(0),
}


def source_value(name):
    key = ("src", name)
    if key not in _cache:
        try:
            _cache[key] = ("ok", SOURCES[name]())
        except Unavailable as e:
            _cache[key] = ("unavailable", str(e))
    return _cache[key]


def fact_value(fact):
    """A fact names a source, or reads a file for a passage (source "contains")."""
    if fact["source"] == "contains":
        return "ok", fact["text"] in _read(fact["path"])
    return source_value(fact["source"])


# ------------------------------------------------------------------- check

_WORDS = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
          10: "ten", 11: "eleven", 12: "twelve"}


def load_register(path=REGISTER):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def page_sentences(reg, page, override=None):
    frag = override if override is not None else page_main(os.path.join(ROOT, reg["pages"][page]))
    return sentences(frag)


def _claim_problems(c, shown, unavailable):
    """What is wrong with one claim against the figures its sentence shows."""
    out = []
    figs, labels = list(c.get("figures", [])), list(c.get("labels", []))
    order = c.get("order") or "f" * len(figs) + "l" * len(labels)
    if len(order) != len(figs) + len(labels):
        return [f"{c['id']}: 'order' names {len(order)} slots for {len(figs) + len(labels)} figures and labels"]
    expect, fi, li = [], iter(figs), iter(labels)
    for k in order:
        expect.append(("f", next(fi)) if k == "f" else ("l", next(li)))
    if len(shown) != len(expect):
        return [f"{c['id']}: the sentence shows {len(shown)} figure(s) ({', '.join(shown) or 'none'}), "
                f"the register accounts for {len(expect)}"]
    for val, (kind, spec) in zip(shown, expect):
        if kind == "l":
            if val != spec["text"]:
                out.append(f"{c['id']}: label {spec['text']!r} expected, the page shows {val!r}")
            continue
        state, got = source_value(spec["source"])
        if state == "unavailable":
            unavailable.append(f"{c['id']}: {spec['source']}: {got}")
            continue
        want = _WORDS.get(got, str(got)) if spec.get("as_word") else str(got)
        if val != want:
            out.append(f"{c['id']}: the page shows {val}, {spec['source']} gives {want}")
        if "value" in spec and str(spec["value"]) != want:
            out.append(f"{c['id']}: the register's frozen value {spec['value']}, {spec['source']} gives {want}")
    for fact in c.get("facts", []):
        state, got = fact_value(fact)
        name = fact["source"] if fact["source"] != "contains" else f"{fact['path']} contains {fact['text']!r}"
        if state == "unavailable":
            unavailable.append(f"{c['id']}: {name}: {got}")
        elif got != fact["equals"]:
            out.append(f"{c['id']}: asserts {name} = {fact['equals']!r}, the record gives {got!r}")
        if fact.get("in_sentence") and str(fact["equals"]) not in c["sentence"]:
            out.append(f"{c['id']}: the sentence does not carry {fact['equals']!r}")
    return out


def check(reg=None, pages=None):
    """(problems, open_findings, unavailable). `pages` maps a page to
    replacement main-content HTML, for the tests."""
    reg = reg or load_register()
    pages = pages or {}
    problems, open_findings, unavailable = [], [], []
    claims, non_factual = reg["claims"], reg["non_factual"]

    ids = [c["id"] for c in claims]
    for d in sorted({i for i in ids if ids.count(i) > 1}):
        problems.append(f"duplicate claim id {d}")
    for c in claims:
        for spec in c.get("figures", []) + [f for f in c.get("facts", []) if f["source"] != "contains"]:
            if spec["source"] not in SOURCES:
                problems.append(f"{c['id']}: unknown source {spec['source']}")
        if not (c.get("figures") or c.get("facts") or c.get("basis")):
            problems.append(f"{c['id']}: names no figure, fact or basis")
    if problems:
        return problems, open_findings, unavailable

    for page in reg["pages"]:
        sents = page_sentences(reg, page, pages.get(page))
        by_shape = {}
        for c in claims:
            if c["page"] == page:
                by_shape.setdefault(shape(c["sentence"]), []).append(c)
        nf = {s["sentence"]: s for s in non_factual if s["page"] == page}
        seen_claims, seen_nf = set(), set()
        for s in sents:
            if s in nf:
                seen_nf.add(s)
                continue
            match = by_shape.get(shape(s))
            if not match:
                figs = figures_in(s)
                why = f" (it carries {', '.join(figs)})" if figs else ""
                problems.append(f"{page}: a sentence with no register entry{why}: \"{s}\"")
                continue
            c = match[0]
            seen_claims.add(c["id"])
            found = _claim_problems(c, figures_in(s), unavailable)
            if c.get("open_finding"):
                # An open finding excuses only the mismatch it records (open_finding_tolerates);
                # any other mismatch in the same sentence fails like any claim.
                tolerated = set(c.get("open_finding_tolerates") or [])
                if not tolerated:
                    problems.append(f"{c['id']}: an open finding must name the mismatch it tolerates")
                excused = [f for f in found if f in tolerated]
                problems.extend(f for f in found if f not in tolerated)
                if excused:
                    open_findings.append(f"{c['id']}: {c['open_finding']} [{'; '.join(excused)}]")
                else:
                    problems.append(f"{c['id']}: the open finding no longer reproduces; clear it from the register")
            else:
                problems.extend(found)
        for c in claims:
            if c["page"] == page and c["id"] not in seen_claims:
                problems.append(f"{c['id']}: the registered sentence is not on {page}: \"{c['sentence']}\"")
        for s, entry in nf.items():
            if s not in seen_nf:
                problems.append(f"{page}: a listed non-factual sentence is not on the page: \"{s}\"")
            digits = [f for f in figures_in(s) if f[0].isdigit()]
            words = [f for f in figures_in(s) if not f[0].isdigit()]
            if digits:
                problems.append(f"{page}: a non-factual sentence carries a number ({', '.join(digits)}): \"{s}\"")
            if sorted(words) != sorted(lb["text"] for lb in entry.get("labels", [])):
                problems.append(f"{page}: a non-factual sentence's number words ({', '.join(words) or 'none'}) "
                                f"are not exactly its labels: \"{s}\"")
    return problems, open_findings, unavailable


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sentences", action="store_true")
    ap.add_argument("--sources", action="store_true")
    a = ap.parse_args(argv)
    reg = load_register()
    if a.sentences:
        for page in reg["pages"]:
            for s in page_sentences(reg, page):
                print(f"{page}\t{s}")
        return 0
    if a.sources:
        print(json.dumps({k: source_value(k)[1] for k in SOURCES}, indent=1, default=str))
        return 0
    problems, open_findings, unavailable = check(reg)
    for u in unavailable:
        print("unavailable here:", u)
    for o in open_findings:
        print("open finding:", o)
    for p in problems:
        print("FAIL:", p)
    by_page = {}
    for c in reg["claims"]:
        by_page[c["page"]] = by_page.get(c["page"], 0) + 1
    summary = ", ".join(f"{p} {n}" for p, n in by_page.items())
    if problems:
        print(f"\nMETHOD CLAIMS: {len(problems)} problem(s); register has {len(reg['claims'])} claims ({summary})")
        return 1
    print(f"METHOD CLAIMS: {len(reg['claims'])} claims ({summary}) and {len(reg['non_factual'])} non-factual "
          f"sentences agree with the pages; {len(open_findings)} open finding(s)"
          + (f"; {len(unavailable)} source(s) unavailable here" if unavailable else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
