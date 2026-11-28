# Releases

<!-- EDITORIAL NOTE — for whoever edits this file. Not rendered: the releases
     generator strips HTML comments before it parses or renders anything, so
     these conventions stay with the file without being read at the reader.

     STRUCTURE. Every entry carries the same four sections in the same order —
     mining status, governance, core build, UI — so two releases can be read
     against each other line for line. An entry opens with a `status:` line and
     a `pin:` line, in that order.

     POINTERS. Artifacts inside the repository are named as repo-relative paths
     in `code formatting`: the repository is not public until the release
     ceremony, so they are paths today and become links when it is. Pages on the
     site are given as real links, extensionless by the site's own convention.

     FIGURES. This file carries no typed figure. Counts are written as named
     tokens in double braces and bound from the graph, the calibration records
     and the committed experiment receipts by web/build-atlas.mjs; a token the
     build cannot bind fails the build rather than shipping as literal braces.
     Where a number is small and not count-like, write the word. The quoted
     share binds from tools/findings/quote_share_report.py --json as
     {{quote_share_aggregate}}, the aggregate percentage,
     {{quote_share_highest}}, the highest volume and its percentage, and
     {{quote_share_table}}, the per-volume table, which goes on a line of its
     own outside a list.

     ORDER. Entries are sorted newest-first by the version in their heading, so
     a new entry can be appended anywhere in the file. -->

The paper, *Trust, Layered*, describes v2.0.0.

Each entry opens with the graph version, the ruleset version it shipped with
(the two are deliberately separate numbers) and the calibration record in force
when the release was cut.

## v3.0.0: a person reads the graph, and a query service

<!-- PLACEHOLDER: a draft, to be replaced by the maintainer's own words. Swap the text below this comment up to the next "## "
     heading; keep the status and pin lines and the {{tokens}}, which the build binds
     from docs/releases/v3.0.0.json. Two draft lines wait for confirmation and stay
     out of the rendered page until then:
     - linked data: the atlas's concepts in Wikidata's Mix'n'match tool (catalogue
       8685), with the 28 person-checked concept links entered as confirmed; the
       check of 29 Nov found them not yet recorded.
     - pin: the calibration record is the binding one at the freeze; confirm it. -->

status: frozen 2026-11-28, not yet released. Tag `v3.0.0`, GitHub Release,
Zenodo record under the concept DOI.
pin: graph v3.0.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- No new mining. After the corrections below the graph holds {{nodes}} nodes,
  {{edges}} relations, {{refs}} references.

### governance

- A person read {{reading_a_n}} references drawn from v2.4.0, under rules
  registered on 13 November 2026 before any reading. {{reading_a_supported}} are
  supported, {{reading_a_partly}} partly supported and {{reading_a_not_supported}}
  not supported. Weighted to the graph, {{reading_a_weighted_pct}}% are supported
  (95% interval {{reading_a_ci_low}} to {{reading_a_ci_high}}).
- The same reader re-read {{reading_d_n}} of them two weeks later. The two
  readings agree on "supported or partly" in {{reading_d_agree_supported_or_partly}}
  of {{reading_d_n}}.
- The registration note, its addenda, the reading records and the reading tools
  are published, under `pipeline/review/` and `tools/review/`.
- The faults the reading found are corrected in this release:
  {{corrections_applied}} of {{corrections_flagged}} items, retiring
  {{corrections_retired}} identifiers. Each retired address leads to a record of
  what replaced it. The last item follows in a later release.
- Every reference now carries an audit stamp, and the release records which
  stamps were added afterwards.
- The build refuses a release in which any volume's share of quoted words passes
  its cap, or any note quotes more than 25 words.
- A takedown request is acknowledged within five business days and decided
  within 30 days.
- Each finding in the article has one command that reproduces it from the release
  tag, checked on every push.

### linked data

- A SPARQL query service at sparql.symbolicworld.observer, described on
  [/sparql](https://symbolicworld.observer/sparql). It holds the graph and its
  vocabulary, the same data as the Turtle files. /sparql gives
  {{sparql_examples}} example questions, each with a link that runs it. The
  Zenodo record stays the permanent copy.
- The RDF export records each human review: {{human_reviews}} reviews of
  {{human_reviewed_claims}} claims, each with reviewer, date, verdict and the
  record it comes from. The {{human_reviewed_claims_in_graph}} of these claims
  still in the graph reach the human-reviewed rung.
- The export marks claims whose check record carries a correction note.
- The VoID file names the query service.
- Retired concept addresses, under w3id too, lead to a record of what became of
  the concept.

### UI

- Concept pages and claim records show the correction note beside an audit stamp.
- The relations waiting for a family ruling say why each one waits.
- "Verified" now appears only where a quote was checked against its paragraph,
  not for a model's verdict.
- /method lists each of its claims with the record behind it.
- /opus-claims explains how it groups its claims.
- /about says how to cite the atlas, with the concept DOI and the version DOI.
- /evidence has a tile for the query service.
- /opus: the seventh picture fits the screen, so the panels fade on laptop
  windows too.

## v2.5.0: Wikidata links and a page for the concordance

status: released 2026-11-27. Tag `v2.5.0`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.5.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- The data of v2.4.1, unchanged: {{nodes}} nodes, {{edges}} relations,
  {{refs}} references over {{batches}} batches.

### governance

- The release has 208 links to Wikidata: 158 figures, 42 source authors and
  8 source texts.
- `tools/linking/wikidata_links.json` keeps a record of each link.

### core build

- The RDF export links figures, source authors and source texts to Wikidata
  by `skos:closeMatch`. Authors and texts have IRIs of their own; claims
  point to them. [/vocabulary](/vocabulary) lists the three new terms.
- Addresses under `https://w3id.org/symbolicworld/` answer a request for
  Turtle with the RDF file. Claim, reference and edge addresses open their
  record page.
- Concept titles no longer repeat a Latin name. The lapis philosophorum page
  adds its English name, philosophers' stone.

### UI

- The concept page of each linked figure names its Wikidata entry.
- [/concordance](/concordance) is a page of its own: the alchemical terms A
  to Z, each beside the concepts of Jung's psychology that he reads through
  it.
- [/opus](/opus) opens on the first picture; the concept pages of the
  figures in the pictures link to it.
- Changes to the dispute form
- [/about](/about) ends with a homage to the Buddha and a dedication.

## v2.4.1: corrections to the method page

status: released 2026-11-13. Tag `v2.4.1`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.4.1 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- A patch release on the data of v2.4.0, unchanged: {{nodes}} nodes,
  {{edges}} relations, {{refs}} references over {{batches}} batches. This
  release mines nothing new.

### governance

- [/method](/method) now claims only what the records show. The family-gate
  figures pool every calibration run at the ruleset in force, failed runs
  included, and the page says that check is not cross-vendor. The audit step
  says how adjudication settled the auditor's findings. The page states the
  quote cap, the seeded corrupted claims, the human rulings and the proposer
  as the records support them.

### core build

- [/record](/record) gives each claim, edge and reference in the RDF export a
  page of its own, so their IRIs resolve.
- The site check after a deploy finds Cloudflare's injected script by its
  opening. It had cut the inline script at the end of /opus and reported a
  false difference.

### UI

- [/opus](/opus) has a night mode: true black for the nigredo, with a lighter
  rule above it.
- /opus has its own title and description, and a link to one of its pictures
  scrolls to that picture.
- On a desktop screen, no panel on /opus scrolls inside itself.

## v2.4.0: the alchemical trilogy, mined a second time

status: released 2026-11-13. Tag `v2.4.0`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.4.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- Mined CW 12, 13 and 14 a second time, in 26 windows of seventy
  paragraphs. The first pass predates the form rule and the reporting clause.
- References name their source author and text; nodes carry their Latin
  form and aliases. The stages of the work are in the graph as data.
- Quotations have a cap of 9% per volume.
- Graph: {{nodes}} nodes, {{edges}} relations, {{refs}} references over
  {{batches}} batches; {{pending}} relations await adjudication.

### governance

- The RDF export is rebuilt, and its VoID files name the site's Turtle
  files as their data dump.
- Three subtitles that went live after the v2.3.0 tag reach the repository.

### core build

- [/opus](/opus) replaces the concordance in the menu. The
  [concordance](/atlas#/concordance) stays, with the new terms.
- The atlas size ceiling is 6.0 MB.

### UI

- [/opus](/opus) follows Jung's reading of the ten woodcuts of the *Rosarium
  philosophorum* in CW 16, from Jung's own copy on e-rara.ch, and
  [/opus-claims](/opus-claims) lists what he says of the same figures across
  the trilogy.
- [/query](/query) suggests concepts and relations as you type.
- [/method](/method) says "Validated by a person" and adds a row on recall.
- Concept pages again carry the note on how a machine checks their
  quotations, and set each citation off with a colon.

## v2.3.0: CW 16, CW 7 and CW 6

status: released 2026-11-11. Tag `v2.3.0`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.3.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- Mined three arcs end to end since v2.2.0: CW 16, *The Practice of
  Psychotherapy*; CW 7, *Two Essays on Analytical Psychology*; and CW 6,
  *Psychological Types*, chapters X and XI, paragraphs 556 to 844.
- An outside audit covered the trilogy references that had never had one; its
  findings changed three claim types and lowered one confidence.
- Graph: {{nodes}} nodes, {{edges}} relations, {{refs}} references over
  {{batches}} batches; {{pending}} relations await adjudication.
- Mining pauses until the rulings for a second pass over CW 12, 13 and 14
  are in.

### governance

- w3id.org registered the symbolicworld namespace (perma-id pull
  request 7091).
- Three names in the RDF export that repeated a quote are shorter.

### core build

- The site serves the RDF export: graph, ontology and VoID as Turtle
  under CC BY 4.0, with no quotations. Every build regenerates it, the
  release commits a copy to the repository, and preflight refuses a quotes
  file.
- `/nutshell` forwards to [/method](/method); the method poster left the site.

### UI

- [/evidence](/evidence) in three groups: how the checks work, design, data.
- The [concordance](/atlas#/concordance) and [support](/support) are back in the menu.
- Method links go to /method, and the design page has one name,
  "The design".

## v1.3.0: the published baseline

status: released and frozen. Retrospective.
pin: graph v1.3.0 · ruleset none (the family layer did not exist yet) ·
calibration record none

### mining status

- Mined CW 14 with seven incidental volumes: {{frozen_nodes}} nodes,
  {{frozen_edges}} relations, {{frozen_refs}} references.
- Ran at 0 to 0.5% clause predicates; this material predates the windowed pipeline.

### governance

- Pinned these counts to the `v1.3.0` tag in `tools/check_paper_facts.py`.
- Published the method in `docs/PAPER.md`.

### core build

- Released to Zenodo, concept DOI
  [10.5281/zenodo.21631523](https://doi.org/10.5281/zenodo.21631523).
- Froze the snapshot at [/v1.3/](/v1.3/); no generator writes it.

### UI

- The atlas as published, with its own ledger and dispute log.

## v2.0: the graph as a queryable instrument

status: released 2026-09-05. Tag `v2.0.0`, GitHub Release, Zenodo record
[10.5281/zenodo.22339291](https://doi.org/10.5281/zenodo.22339291) under the
concept DOI; the v1.3 record is marked superseded and retained. Paper:
*Trust, Layered*, promoted to docs/PAPER.md after four cross-vendor hostile
passes. The v1.4 and v1.5 plans are folded in.
pin: graph v2.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- Mined the trilogy (CW 12, 13, 14), Aion to b-cw9ii-7, CW 9i to
  b-cw9i-10, and CW 8 to b-cw8-14 (2026-08-28): six volumes end to end.
- Graph: {{nodes}} nodes, {{edges}} relations, {{refs}} references over
  {{batches}} merged batches, all on the [ledger](/ledger); {{normalized}}
  relations normalized, the verbatim string frozen beside each.
- Families: {{assigned}} assigned, {{pending}} queued, {{no_family}} no
  family, {{text_undecided}} text undecided ([families](/families)).
- Found the clause-predicate defect in the first CW 12 batch, b-cw12-1:
  {{clause_edges}} relations whose predicate held a whole proposition. One
  line of the mining brief caused it. A form rule replaced that line at
  b-cw9ii-3, and no batch since has shown the defect.
- We kept the affected relations. Each had passed its check, and the
  normalization layer records a short form beside the original.

### governance

- Moved the ruleset to {{ruleset}}, {{families}} families; every version
  carries a PASS record and `tools/check_paper_facts.py` refuses one
  without it.
- Re-ran every `amplified-by` edge under ruling 1; `amplification` now holds
  none; [the page](/family-amplification) carries the count.
- Declared {{declarations_active}} inverse and symmetric pairs, each citing
  its ruleset line.
- Calibrated the family gate: {{cal_caught}}/{{cal_planted}} planted errors
  caught, {{cal_clean}}/{{cal_clean_of}} clean left alone. The gate is a
  Gemini model ({{gate_model}}), as is one of the two classifying models: they
  share a vendor and differ only in role.
- Checked {{ev_items}} assignments against {{ev_works}} works:
  {{ev_agrees}}/{{ev_treated}} treated agreed, {{ev_disagrees}} disagreed,
  {{ev_split}} split; {{ev_rulings}} rules changed. Receipts in
  `docs/experiments/external_validity_2026-08/`.
- Withdrew the calibration figures from before August, which the original
  harness could not support. Marked the comparison of the first two *Aion*
  batches as confounded: the first miner was watched and the second ran
  blind.
- Added release checks: ledger freshness, the batch manifest, the size budget,
  the copy contract, and a check of the poster's numbers against the graph.

### core build

- Launched on Cloudflare Pages 2026-08-07; emitted [/graph.json](/graph.json),
  the declarations, the batch manifest, the family map and the ontology scan.
- Shipped the query engine (`tools/query/kg_query.py`, read-only) with
  read-time closure and the Turtle export; no transitivity anywhere.

### UI

- Added [releases](/releases), [ontology](/ontology), [query](/query), a page
  per family and per batch; facets, permalinks and the assignment-history
  chip on the ledger.
- Added in a nutshell, the method poster on its own page (retired on
  2026-11-11, and `/nutshell` now redirects to `/method`).

## v2.1.0: CW 11 and the atlas as an instrument

status: released 2026-10-23. Tag `v2.1.0`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.1.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- Mined CW 11, *Psychology and Religion: West and East*, end to end:
  fourteen windows, paragraphs 1 to 1018.
- Graph: {{nodes}} nodes, {{edges}} relations, {{refs}} references over
  {{batches}} batches; {{pending}} relations awaited adjudication when mining
  finished the volume.
- Mining stops at CW 11, with CW 5 and CW 16 on hold.

### governance

- The poster re-renders at each deploy with live counts and a dated caption.
- The legal statement's figures come from the graph at the tag.
- A citation file joins the repository, and the integrity check is green
  again; contributing and security files added.
- Two reader-raised items from issue 2 are on the backlog: mining around
  quotations, and an editorial layer for connections Jung never states.

### core build

- A `quote contains` search in the query CLI and its browser port, over the
  graph's own quotes only, with parity tests.
- The maintainer's rewrite of every page carried into the generators.
- The root is a landing page for the reader; the atlas moved to
  [/atlas](/atlas), and old links forward to it.

### UI

- New: the ranked [concepts](/concepts) index, concept dossiers,
  [routes](/routes) between any two concepts, a [support](/support) page,
  an [about](/about) page.
- A day theme with a reader toggle; night is warmer and softer.
- Orientation for first visits: quote search on the query page, a pairs
  count, full list and lens filter on the concordance, zoom buttons and keys
  and a core view on the atlas, larger node targets when zoomed out.
- The footer navigation is gone; `routes` and `support` joined the menu.

## v2.2.0: CW 5, *Symbols of Transformation*

status: released 2026-10-31. Tag `v2.2.0`, GitHub Release, Zenodo record
under the concept DOI.
pin: graph v2.2.0 · ruleset {{ruleset}} · calibration record {{calibration_record}} (PASS)

### mining status

- Mined CW 5, *Symbols of Transformation*, end to end: ten windows,
  paragraphs 1 to 685.
- Graph: {{nodes}} nodes, {{edges}} relations, {{refs}} references over
  {{batches}} batches; {{pending}} relations await adjudication.
- One CW 11 reference, to paragraph 960, waited for a ruling after the auditor
  objected to its ellipsis. A Fable-family ruling upheld it and lowered its
  confidence from high to medium.
- Mining resumes with CW 16, one window nightly.

### governance

- A standing rule on what goes public: the repository tracks only the
  published artifact, and a release push needs the history audit and
  approval of the files added since the last tag.
- Sixteen working notes, superseded plans and unused figures left the
  tracked tree.
- NOTICE names a contact for removal requests.

### core build

- The deploy check sets aside Cloudflare's analytics beacon and email
  encoding before it compares the live site with the build.

### UI

- Concept pages link to the atlas, and a concept selected on the atlas links
  back to its page.
- The about page ends with a contact line for concerns.
