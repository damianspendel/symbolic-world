# JungKG — product backlog

Ideas parked for later, not yet scheduled. The canonical graph and its § discipline
always come first; nothing here may compromise the trust model (every canonical edge
§-anchored + independently verified).

Entries sit under the four sections the release notes use: mining status,
governance, core build and UI. Each heading carries a priority. v3.0.0 needs the
P1 entries. P2 comes next, before the next mining pass or after the v3.0.0 work.
P3 has no date. "To check" marks an entry whose state nobody has confirmed. The
parentheses name the section an entry came from, so references such as "v3.0.0
item 6" still resolve. Done and dropped entries are no longer listed: the git
history and the release notes record them.

## Mining status

### P3. Mining at 20% quote coverage (added 2026-11-29; v4.0.0, an idea to assess)

**Mining at 20% quote coverage (v4.0.0, idea).** Assess mining with quoted words up to 20% of a volume, against today's cap of 9% per volume and in aggregate. Before any mining: the legal basis for that share under the quotation exceptions the atlas relies on (`docs/LEGAL.md`), the effect on the build's quote-share gate and the takedown terms, and what the extra coverage would add for readers (recall, citations per concept). Decide only after that assessment.
Done when: a written assessment exists and the maintainer has decided yes or no.

### P2. For the mining record after the trilogy pass (v2.4.0 scope)

- For the mining record after the trilogy pass, not this build: whether v0.7.2 changed any declaration (receipts cite v0.7.1); the edge with no reference (albedo precedes rubedo), a design decision on the design page and a defect in the definitions document; the definitions document's "Twenty-five candidates" against "The 24 families"; why 103 citations have no audit stamp.

### P2. Wikidata links for newly mined material (added 2026-11-26, unscheduled)

Damian asked on 2026-11-26 how CI should handle Wikidata links for newly mined material, and sent the proposal below to the backlog.

To be done before any new mining merges. The trilogy re-mine is already complete (2026-11-13), so the trigger is the next mining pass of any kind. Owner: build, on Damian's word.

Today the tests guard the links that exist. `tests/test_wikidata_links.py` and the exporter refuse a link to a missing node or source string, a malformed Q-id, a target linked twice, a link one model family both proposed and checked, and two source strings with one slug. A node renamed or removed by a merge therefore already stops the export. No routine makes links for new material. The gaps, checked against the code on 2026-11-26:

1. No step for new concepts. `tools/linking/wikidata_candidates.py` reads `seed.json` at the v2.4.0 tag, and the links file's `graph_release` is v2.4.0. A newly mined figure, source author or source text gets no link, and no test says so.
2. The non-links are not on record. 158 of 272 figure nodes are linked, along with 42 of 52 source-author strings and 8 of 36 source-text strings. Seven of the author strings are group names that get no IRI at all (the alchemists, other, the Gnostics, the Church Fathers, Chinese alchemy, the Cabalists, the Ophites). For every other unlinked target, the outcome (no candidate, a proposer's "none", or a checker's rejection) sits only in the git-ignored `pipeline/work/wikidata/` files. Only Saturn and the dwarf are recorded, under `no_link`.
3. The spot check is one-off. The export states 38 checked, all right, from a sample drawn from the links file at one sha256. Links added later would sit under that sentence unsampled. The three links decided on 26 November are noted by hand in the `spot_check` note.
4. Wikidata drift. Entries get merged, redirected or deleted, and the stored label is a snapshot. Nothing rechecks the Q-ids.

The practice:

- After each mining merge, candidates for the new figures, authors and texts only, read from the merged `seed.json` and not a fixed tag. Then a proposer and a checker from different model families, as now.
- A completeness test in CI. Every figure node and every source string is in exactly one of four states: linked, not linked with a recorded reason (the existing `no_link`, extended to the 114 figures and the other unlinked strings), a group name (the exporter's existing list), or pending. A release states the number pending, and Damian decides whether a non-empty pending list may ship.
- A spot check per batch: the thin accepts plus a seeded sample of the new links, recorded per batch in `spot_check`. The export states the running totals: links checked, and links added since the last check.
- At release time, in the release checks and not the everyday tests, because it needs the network: one pass confirming that every Q-id still resolves and is not a redirect, with label changes reported for Damian to rule on.

Done when the completeness test runs in CI, the delta procedure is written in `tools/linking/README.md`, and the release check exists. The working files hold a proposal and a check for all 354 targets of the first run (272 figures, 47 author strings, 35 text strings), so back-filling the reasons for the unlinked ones needs no new model run, only care that those git-ignored files survive until then.

### P2. Proposer records at each merge (v2.3.0: the RDF export)

Ruled and built (Damian, 2026-11-06: "yes to both proposer decisions"). The documented procedure counts as a source, labelled as such. The table is `tools/query/proposers.json`, and each attribution in it is tested against the record it cites. In the export, a claim links by `prov:wasGeneratedBy` to `swk:proposal-<batch>`, which carries `sw:batch`, `sw:proposerAsRecorded` and `sw:attributionSource`. Counts at b-cw16-5: "record" 1,962 claims (221 with the agent `claude-opus-5`, 1,741 by family only), "procedure" 1,871, none 726 (the 666 July references and b-cw11-8's 60). `sw:batch` now has the domain `sw:Stage`. Still open: a new batch counts as "procedure" until it gets a "records" entry, so once the mining task writes the miner's model id, adding that entry is a step of each merge.

### P2. Attribution-aware mining around quotations (reader feedback, issue 2, item 1)

1. **Attribution-aware mining around quotations** (future major release).
   Mine around the places where Jung quotes or reports another author,
   reading the neighbouring sentences to settle who is speaking and what Jung
   does with the claim. Trigger case: CW 14 §136, "Paracelsus likewise calls
   sulphur the soul", is not in the graph; Paracelsus carries 4 relations and
   5 references. Constraints: this re-mines covered ground, and the standing
   rule is one mining pass per window, ever, so each window needs the
   author's explicit override, named per window. It belongs after the first
   pass on the key volumes is complete (CW 11 is mid-arc; CW 5 and CW 16 are
   unmined). The miner-blinding rules apply to any new prompt.

### P3 (to check). Review great-mother vs the-mother node split (hostile-review remediations)

- Review great-mother vs the-mother node split (b-union-1 §403 edge may want retargeting to the new the-mother figure node; decided 2026-07-27 when both gates rejected the convention on b-cw12-4 n9)

### P3 (to check). Continuous seeded corruption during the per-window family sweep (family layer item 6)

6. **Continuous seeded corruption during the per-window family sweep** (editorial ruling,
   2026-08-10). Item 5 makes the calibration fire on ruleset change; this makes
   it fire continuously. Plant a small number of corrupted assignments into each
   window's family stage and measure what the gate returns, so the instrument is
   watched between versions rather than trusted between them. The repo already
   runs exactly this pattern one layer down: the quote canaries plant seven
   corruptions on every test run and fail the build if any survives. The family
   layer has no equivalent, and that asymmetry is the weakest joint in the trust
   story — citations are continuously probed, their classification is not.

   **Injection point: the gate's input, never the arms'.** The two blind arms are
   proposers; corrupting what they see corrupts the proposal. What gets planted
   are wrong assignments slipped into the stream the gate reviews,
   indistinguishable from real ones. The gate is already a stateless call blind
   to any answer key, which is what makes this possible at all.

   **Contamination is the one risk that could reach the published graph**, so it
   needs three defences rather than one: every planted item carries a synthetic
   marker; a strip step keyed to that marker runs before merge, unconditionally;
   and CI asserts no marker survives in `seed.json`. That third check is
   deterministic, offline and free — so unlike the calibration in item 5, this
   design gives CI something real to enforce.

   **Read it as a trend, not a per-window verdict.** Five planted items in a
   ~40-edge window carries no statistical weight alone; fifty across ten windows
   shows whether the gate is decaying. Drift is precisely what a one-off
   calibration cannot see, so the accumulating read is the point, not a
   limitation.

   **It measures reliability, not validity — and the page must say so.** A caught
   planted error proves the gate still catches the errors WE know how to make. It
   says nothing about whether the families carve Jung's thought correctly; that is
   item 4's question and no internal instrument can answer it. Stated carelessly
   ("we plant errors and catch them all") this reads to an outsider as a far
   stronger claim than it is — the kind of overclaim the r/alchemy critic caught
   us in once already.

   **It does not replace item 5.** Live windows contain only whichever families
   that material happens to use, so coverage is opportunistic and would rarely
   hit the specific boundaries a version revision changed. Focused recalibration
   gives stratified coverage of new rules; continuous seeding watches for decay
   between versions. Two jobs, both needed.

   Cost: roughly 10–15% overhead on the gate stage per window.

## Governance

### P2. The identifier policy in words (added 2026-12-06; v3.1.0)

**The identifier policy in words.** Damian decided on 2026-12-06 to state it in a public doc, for the next minor release. The build already enforces most of it: `web/build-atlas.mjs` refuses a retired node or edge back in the graph and a replacement that does not exist, and writes a redirect from each retired node's concept page to `/record`. `tests/test_record_index.py` checks that `web/retired-ids.json` lists every node, edge and claim id of v2.4.0 that the graph no longer holds. No doc says any of this. A property proposal on Wikidata for the node identifier is in preparation, and its reviewers ask whether identifiers are stable.

- The sentence, as Damian chose it on 2026-12-07: "A published identifier is never reused. When the graph drops an identifier, the list of retired identifiers names it with its replacement, if there is one, and its URL keeps resolving to a page that says what became of it." The phrase "the list of retired identifiers" links `web/retired-ids.json` on GitHub.
- Where: the "The RDF export" section of `/vocabulary`, which `web/build-atlas.mjs` writes. It is the page that documents the namespace the identifiers live in.
- The sentence says "never reused" and not "never renamed". The data model handles a rename as a retirement that names its replacement, and the old URL keeps resolving.
- The checks compare the graph with v2.4.0 only, so an identifier first published in v3.0.0 or later is not yet covered. The same work moves the comparison to every release tag, so the sentence covers all published identifiers. Only one identifier has left the graph so far: the node `affectivity`, in v3.0.0, listed with no replacement.

Done when: `/vocabulary` carries the sentence, the checks compare against every release tag, and Damian has seen the page on localhost before the deploy that carries it.

### P2. The reading registration addenda 7 to 9 in the release (added 2026-12-01; v3.0.1, "bug fixes and hygiene")

**The reading registration addenda 7 to 9 in the release.** Damian decided on 2026-12-01 to include them in v3.0.1. The published `docs/READING_REGISTRATION_v3_ADDENDA.md` stops at addendum 6. Addenda 7, 8 and 9 set the rules for reading B by pooling (tab P) and record how the creator used tab B's "withdrawn" mark.

- The release carries the file as the mining branch holds it after addendum 9, byte for byte. No other file from the reading work comes with it: no reading records, no paper drafts, and no tab P code beyond what v3.0.0 published.
- No tracked file refers to the addenda file by path, so it brings nothing else in.
- Tab P is not read before v3.0.1 is public, so the rules are on the public record before any of reading B starts.

Done when: the v3.0.1 tag carries the addenda file byte-identical to the mining branch's copy after addendum 9, and Damian has approved it in the list of files added since v3.0.0.

### P1. Human review of 100 references, with a ruling app (v3.0.0 item 6)

6. **Human review of 100 references, with a ruling app.** Owner: build revives `tools/review_server.py`, Damian reads. Done when a seeded stratified sample from the pinned release, two questions per item, a committed record and a blind second-reader mode over the same sample exist. Done also means that the AI disclosure section of `docs/LEGAL.md` states the human reading with its numbers once it exists.

### P1. A recall measurement (v3.0.0 item 5)

5. **A recall measurement.** Owner: build makes the sampler, the reading form and the protocol for what counts as a missed relation. Damian reads. Done when a seeded sample of mined paragraphs, a committed record, a number with its interval and the method page's recall row are all in place.

### P1. SPARQL for academics, for the article (added 2026-11-29)

**SPARQL for academics, for the article.** Make the query service answer the questions Jung scholars ask, so the article's linked-data section can show it in use.
- One example per article finding that reproduces it from the live service.
- Examples framed as research questions: who Jung cites on a concept and where, how his voice shifts by volume, which concepts travel together across volumes.
- Every example carries the release and DOI it answers from, so a result can be cited.
- List the service where scholars look for datasets; the research note of 29 Nov on getting the most from a SPARQL endpoint names the candidates.
- Done when: the article can point to at least five examples, each answering a stated scholarly question.

### P2. Dispute function uplift (added 2026-11-29; v4.0.0, a proposal)

**Dispute function uplift (v4.0.0), proposal.** The design choices are open. Replace the hand-kept dispute log with one generated record per dispute: stable id and IRI, target claim id, aspect, source, status, outcome, decider, dates and credit. Add an intake path that needs no GitHub account. Add a different-family model pre-check that recommends and never decides. Show open disputes on the claim. Export disputes in RDF without objection or quote text, linked to retired ids. Publish one service level. Open choices: eleven decisions in the maintainer's design note of 29 Nov (intake, aspects, appeal, credit, backfill, and whether the paper counts it as a check stage).
Done when: a test dispute filed without a GitHub account appears as open on its claim, is decided, shows on /disputes and /record, is returned by a SPARQL example query, and the tests bind the counts.

### P2. Private details in files already public (added 2026-11-29; a later release)

**Private details in files already public.** `tools/pages/RUNBOOK.md` names the Mac mini's Cloudflare tunnel, and `docs/experiments/query_layer_build_report_2026-08-13.md` and `pipeline/family/OPUS_ARM_PROMPT.md` (line 15) hold local folder paths (/Users/...), and `manage.sh` (line 189) names the same tunnel. All of them have been public since earlier releases, so history stays as it is; clean the current files in a later release and add the patterns to the content gate so they do not come back. Done when: neither pattern appears in the tip and the gate fails on them.

### P1. A ruling sitting aimed at the identity finding (v3.0.0 item 14)

14. **A ruling sitting aimed at the identity finding.** Owner: Damian, with the existing ruling page. Done when the pending relations where the two arms split between `archetypal-identity` and another family have a ruling. Counted 2026-11-13 from `pipeline/work/family_pending_queue.json`: 102 relations (114 references), 17 of them split against `symbolization`.

### P1. D. Human agreement (v3.0.0 item 22, findings from the records)

22. **D. Human agreement.** `tools/review/analyze.py refs` gives support accuracy overall, by volume and by voice, voice agreement with the pipeline and its confusion matrix, and Cohen's kappa where a second reader exists. `tests/test_review_analyze.py` checks it on synthetic records until Damian's exists. Owner: build, then Damian reads.

### P1. C. Coverage (v3.0.0 item 21, findings from the records)

21. **C. Coverage.** `one_pass_share` in `tools/findings/findings.py` already gives the one-pass share. The recall estimator in `tools/review/analyze.py` reads Damian's 40-paragraph record and gives the weighted recall with a stratified bootstrap interval, as the reading guide describes. Owner: build, then Damian reads. Done when his record exists and the command gives the number.

### P1. Results the existing records give now, at no cost (v3.0.0, kinds of error the judges catch)

- **Results the existing records give now, at no cost.** The four-judge table on the 200 Study B items with false alarms; the result that the size of the planted change does not explain detection; and the nesting of misses (every item Opus missed, all four judges missed). The script that computed them is not in the repository. It needs a home under `tools/findings/` with an expected output and a test. Owner: build. Not started.

### P1. A graded study, awaiting Damian's word (v3.0.0, kinds of error the judges catch)

- **A graded study, awaiting Damian's word (not a go).** A dose and response design, registered before any run. Referent distance: the object swapped for a node 1, 2 and 3 or more steps away. Relation strength: 1, 2 and 3 notches up a fixed scale from comparison to identity, a scale Damian fixes once. Commitment at a usable size: 100 deleted hedges in place of Study B's 25. About 30 base claims at 3 levels on each of the 2 graded dimensions, about 380 items with the hedges and 100 controls, through four judges. It needs none of Damian's reading hours. Owner: build, on Damian's word. Done when the registered design, the run records and one command that prints the catch rate per level exist.

### P1. Titles that name the resource (v3.0.0 item 10)

10. **Titles that name the resource.** The Zenodo record and `CITATION.cff` carry the method paper's title, "Trust, Layered". The README's opening line links the paper and sends readers to `CITATION.cff` to cite. Owner: build prepares, Damian edits Zenodo. Done when a reader who follows the DOI sees the resource's name.

### P1. Adoption figures at the freeze (v3.0.0 item 13)

13. **Adoption figures at the freeze.** Zenodo views and downloads, beacon visits, reader issues. Owner: build. Done when one small script has written a dated record.

### P1. A Software Heritage archive of the repository (v3.0.0 item 12)

12. **A Software Heritage archive of the repository.** Owner: Damian, or build on his word. Done when the identifier is on record for the supplementary statement.

### P1. After the v2.3.0 DOI: list the dataset in the SSH Open Marketplace (added 2026-11-06; v3.0.0 item 16)

Damian's decision: "add to 2.3". The entry goes on marketplace.sshopencloud.eu as entry type Datasets.

- Damian signs in with MyAccessID and submits the entry himself. Nothing in the build submits it.
- It waits until the v2.3.0 tag and GitHub Release have minted the Zenodo version DOI, so the entry can cite that DOI beside the concept DOI, 10.5281/zenodo.21631523.
- The fields: licence (CC BY 4.0 for the data, with the quotation exclusion as NOTICE states it), maintainer, both DOIs, and https://symbolicworld.observer.
- The build's part is the text Damian pastes in: title, short description, keywords, licence line and DOIs. The description goes through Vale before he gets it.
- Before preparing that text, re-read the live contribute page on the marketplace. The earlier research read it from a mirror, so the field list may differ.

16. **The entry in the SSH Open Marketplace.** Already on this backlog (section "After the v2.3.0 DOI"). Owner: Damian submits. Done when the marketplace lists it with the DOIs.

### P1. Damian's own items, outside the build (v3.0.0)

Damian's own items, outside the build: an ORCID, and a second reader for the 100 if he finds one.

### P2. Reviewer identity as first-class provenance (human-in-the-loop process)

- **Reviewer identity as first-class provenance.** Validation records currently carry
  `validated_by: "author"` only. Extend to stable reviewer ids with a role
  (author / second-annotator / community), so every human judgment is attributable —
  and surface the reviewer id in the public verification log and in the per-citation
  evidence view, exactly like model verifier stamps. Community reviewers could link
  an ORCID or stay pseudonymous-but-stable; the log shows who (or which id) validated
  what, when, under which tool mode (anchored/unanchored). *(Added 2026-07-31.)*

### P3. Queue analytics for sittings (v2.0 candidates item 5)

5. **Queue analytics for sittings.** Auto-rank the pending queue by
   disagreement shape (identity|correspondence 14, composition|position 13,
   ... as of tonight) and surface the governing boundary rule beside each
   shape — the sitting starts where the mass is.

### P3. Verification architecture: make it declaratively manageable (added 2026-07-27)

Today the verification stack (structure gate, voice specialist, sweeps, seeded
calibrations) lives as prompt text inside orchestration calls — it works, but
it is not inspectable or tunable as a *thing*. Backlog: a small declarative layer.

- `pipeline/verifiers.yaml` — one entry per verifier stage: name, model, axis
  (structure | voice | ...), prompt template (file ref), output schema, and its
  calibration set + last measured sensitivity/specificity. Adding a specialist
  for a new corpus axis = adding a YAML block, not editing orchestration.
- `pipeline/verify.py` — single runner: takes a candidates file + stage name,
  builds the payload from the corpus, invokes the model, writes verdicts in the
  standard shape. Same runner powers production gating, sweeps, and calibrations
  (a calibration is just a run over a seeded input with a key file).
- Per-stage calibration tracked in the YAML (date, seed, scores) so "how good is
  this verifier" is data, not memory; recalibration is a one-command re-run.
- Verdict application (corrections/merge/provenance) already uniform — extract the
  apply step into `pipeline/apply_verdicts.py` so every stage shares one code path.
- Payoff: the paper's "specialist decomposition" becomes an operable pattern —
  new corpus, new axes, same machinery; and the assumptions register can link
  each verifier to its measured performance.

### P3. Paragraph-hash verification pack (hostile-review remediations item 4)

4. **Paragraph-hash verification pack** — publish letter-normalized hashes of all
   cited paragraphs so third parties with any edition can verify quote anchoring
   without us distributing copyrighted text.

## Core build

### P2. Bollingen page numbers back in the atlas (added 2026-12-01; v3.0.1, "bug fixes and hygiene")

**Bollingen page numbers back in the atlas.** Damian decided on 2026-12-01 to bring them back, in v3.0.1. Releases v1.3.0 to v2.2.0 showed a page number on the references the page map covers, 525 of today's 6,882. Since v2.3.0 (2026-11-11) the atlas shows none, and nobody decided that. `web/build-atlas.mjs` reads the map from `app/Sources/Resources/pages.json`, a file git stopped tracking on 2026-07-27, and writes an empty map without a warning when the file is missing. Every build since 11 November ran in a checkout without it.

- Track the page file on the release branch: numbers only, 173 entries, 2.5 kB, the same bytes as its last tracked version.
- The build stops with an error when the file is missing.
- A test that the built `web/src/atlas.json` carries the map.

The map covers 173 paragraphs in CW 9i, 9ii, 11, 12, 13, 14 and 16, and none in CW 5 to 8. Extending it is not part of this entry.

- Correct the two docs that overstate the coverage, one line each, as part of the same work (Damian, 2026-12-01). `docs/LEGAL.md` line 16 lists "a Bollingen edition page number" among what each reference includes, and `docs/REVIEW.md` line 60 says the page concordance is "carried per §". Each should say that page numbers appear only for the references the page map covers. Damian approves the exact wording when the release work opens.

Done when: the release build's `atlas.json` holds the 173 entries, a build without the file fails, the atlas shows "Bollingen · p." on the references the map covers, and the two docs carry the wording Damian approved.

### P2. A fixed length for commit hashes on batch pages (added 2026-12-01; v3.0.1, "bug fixes and hygiene")

**A fixed length for commit hashes on batch pages.** Damian decided on 2026-12-01 to pin it. `tools/build_ledger_page.py` prints `git log --pretty=%h`, and git picks that length from the size of the repository. The repository passed 65,536 objects on 2026-11-30, the hashes went from 8 to 9 characters, and one rebuild changed 131 batch pages that had nothing else to change.

- Pass a fixed `--abbrev` to both `git log` calls in `commits_for`. Git still lengthens a prefix that would be ambiguous.
- With the commit-link entry below, the pinned length applies to the public hashes the pages will print.

Done when: two builds either side of a repack print the same hashes, and a test checks the length.

### P2. Batch-page commit links that resolve on GitHub (added 2026-12-01; v3.0.1, "bug fixes and hygiene")

**Batch-page commit links that resolve on GitHub.** Damian decided on 2026-12-01 how to fix them. Each batch page links its commits to `https://github.com/damianspendel/symbolic-world/commit/<hash>`, using the hash from the history the build runs in. The public history is a filtered rewrite with different hashes, so on the v3.0.0 pages 162 of 199 distinct link strings name a commit the public repository does not hold.

- Where a commit has a public counterpart, link to the public hash. On 2026-12-01, 157 of the 162 had one: 133 match on author time and author, and 24 also need the subject to choose between candidates.
- Each row prints the public commit's subject, so the page and GitHub show the same title (Damian, 2026-12-01).
- The 4 commits with no public counterpart (5 link strings) come off the pages (Damian, 2026-12-01). All 4 were left out of the public history.

Done when: every commit link on every batch page resolves in the public repository and shows the public subject, the 4 commits are gone from the pages, and a check fails the build on a link that does not resolve.

### P2. Release builds run from the release branch (added 2026-12-01; v3.0.1, "bug fixes and hygiene")

**Release builds run from the release branch.** Damian's rule of 2026-12-01: any build whose output goes into a commit or a deploy runs on the release branch only. A build on the mining branch is for local testing, and its output is never committed or deployed. A build there sees commits that only the mining branch holds, which the batch pages then list, and local files the release branch does not have, so its output differs from the release build. The rule stands in `tools/pages/RUNBOOK.md`, under "Where builds run".

Done when: v3.0.1's generated files and its deploy both come from a build on its release branch.

### P2. Leaner repository: generated pages out of git (added 2026-11-29; v4.0.0)

**Leaner repository: generated pages out of git.** 1,476 of the 1,926 files in v3.0.0 (41 MB) are pages the build generates (concept, batch and family pages), and each release rewrites many of them, so the history grows by thousands of blobs per release. Stop tracking the generated pages; build them from seed.json on deploy and in CI; attach a zipped site snapshot to each GitHub release (and so to Zenodo), so any version's site stays recoverable. Also fold the 16 check queries under tools/sparql/queries into the 12 examples, and retire web/public/v1.3/. Done when: the tip tracks no generated page, CI and the Pages deploy build them, and the release carries the site snapshot.

### P2. A SPARQL query page (v3.0.0 item 2)

2. **A SPARQL query page.** Owner: build. Done when a reader can run a query against the Turtle export from the site. Parked on 2026-11-13: the build prepares nothing until Damian picks it up.

### P2. A human editorial layer for connections no sentence of Jung's makes (reader feedback, issue 2, item 2)

2. **A human editorial layer for connections no sentence of Jung's makes,
   with a governed process.** Trigger case: "Mary (Mother of God)" (17
   relations) and "The Assumption of Mary" (3 relations) have no direct
   relation; the identity-drift gap is already listed among the known limits
   on the method page. The design question is a layer in the atlas's own
   voice, a fourth voice beside Jung asserts, Jung reports doctrine and Jung
   quotes a named source: each connection made by a person, labelled
   editorial and never attributed to Jung, with the reasoning recorded, kept
   apart from the sourced graph and switchable off by the reader. It also
   covers canonical figures with several representations. Constraints: every
   existing rule on sourced claims stays untouched, and a design document
   comes before any build.

### P2. C. A register for figures (concordance redesign)

- **C. A register for figures.** High. Mercurius, Filius Philosophorum, Rex and the Anthropos on the laboratory side, Anima and Animus on the psyche side. Needs an explicit list in the build, like `LAB_CONCEPTS`, with each assignment ruled by Damian, about 30 figures. An hour of code plus his review.

### P3. Query-to-citation export (v2.0 candidates item 6)

6. **Query-to-citation export.** `kg_query.py --cite` emitting an edge list
   with quotes and CW citations in a copy-pasteable scholarly form — the
   graph answering a question WITH its receipts is the whole point of the
   instrument.

### P3. Multi-edition §→page concordances (features)

- **Multi-edition §→page concordances.** Ship Bollingen first; add other printings /
  the Gesammelte Werke so "open the paragraph" works for more owned editions.

### P3. Tradition-first reverse index (features)

- **Tradition-first reverse index.** Browse the graph by tradition (Kabbalah, Gnostic,
  alchemy, Christian mysticism) rather than by psychological concept (Theo).

### P3. User-contributed amplifications (features)

- **User-contributed amplifications.** Let people add their own amplifications — the
  images and parallels *they* see around a symbol. **Hard constraint:** these live in a
  **separate, clearly-labeled layer**, visually and structurally distinct from Jung's
  §-anchored amplifications; they never merge into the verified graph or borrow its
  authority. Optional: let a user cite their own source. Serves Theo (correspondence
  practitioner) and Dana (dreamer) especially. *(Added 2026-07-23.)*

## UI

### P2. An installable site (added 2026-12-07; v3.1.0)

**An installable site.** Damian included it in v3.1.0 on 2026-12-07 ("installable site and connector included"; the connector is a separate repository and not this entry). A web app manifest and the favicon's circumpunct at 192 and 512 px, so that Chrome on Android and the desktop offers "Install app" and the iPhone's "Add to Home Screen" opens the atlas without browser bars.

- `web/public/site.webmanifest`, as proposed for Damian's look: name "The Symbolic World", short name "Symbolic World", start and id `/atlas`, scope `/`, display `standalone`, background and theme colour `#191511` (the icon's ground), a one-sentence description, and three icons: 192 and 512 px with rounded corners, and a 512 px maskable one in a full square, its ring inside the 80% safe zone.
- Every page head links the manifest beside the favicon tags. Preflight checks the links, the manifest's install fields and each icon's pixel size.
- No service worker and no offline copy. The browser documentation, read on 2026-12-07: Chrome dropped the service-worker requirement for installing from the menu in version 108 on Android and 112 on the desktop, but its automatic install prompt still wants one, so the install sits in the browser menu and no banner appears. MDN: a service worker is "not a requirement for a PWA to be installable". WebKit: a manifest with `display` set to `standalone` makes a Home Screen web app, and `apple-touch-icon` takes precedence over the manifest's icons. Installing needs HTTPS, and `localhost` counts.
- No `theme-color` meta on the pages: the site has a day theme, and a fixed dark browser bar would clash with it. The installed app takes the colour from the manifest.

Done when: Damian has seen the manifest fields and icons on localhost, and after the deploy Chrome offers "Install app" from its menu and an iPhone's "Add to Home Screen" opens `/atlas` without browser bars.

### P2. A favicon for the site (added 2026-11-29; v3.1.0)

**A favicon for the site.** Damian chose it on 2026-11-29, for the next minor release and not before. Today the site has none: `/favicon.ico` answers 404 and no page carries `link rel="icon"`. The design is a circumpunct, the sign for Sol, gold and the self, in the site's palette: `--ground` #191511 and `--gold` #d9b44a from `chrome.css`. The source, on a 64 by 64 viewBox:

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#191511"/><circle cx="32" cy="32" r="21" fill="none" stroke="#d9b44a" stroke-width="6"/><circle cx="32" cy="32" r="6" fill="#d9b44a"/></svg>
```

- `web/public/favicon.svg`, as above.
- `web/public/favicon.ico` at 16 and 32 px, for browsers and crawlers that ask for `/favicon.ico`.
- `web/public/apple-touch-icon.png` at 180 px.
- In the head of every page the build writes (both generators and the vite entry): `<link rel="icon" href="/favicon.svg" type="image/svg+xml">`, `<link rel="icon" href="/favicon.ico" sizes="32x32">` and `<link rel="apple-touch-icon" href="/apple-touch-icon.png">`.
- Preflight and the manifest expect the three files.

Done when: the three files ship in `dist`, every page links them, preflight fails on a page without the links or a missing file, and Damian has seen the icon on localhost before the deploy that carries it.

### P2. Related resources (added 2026-12-01; v3.1.0)

**Related resources.** Damian decided on 2026-12-01 to put it on the backlog, and on 2026-12-07 he named the release v3.1.0 ("3.1. it is."), and settled the page and its lines: the ARAS concordance and the six resources beside it ("yes, /resources, draft the six lines"; "all of them"; "good"). It is a short, curated list of other finding aids for Jung's *Collected Works*, one plain line per resource saying what a reader would use it for.

- Why: it serves readers who want other ways into the *Collected Works*, and it is the place for the link to the ARAS concordance (<https://aras.org/concordance>), which the paper cites as reference 25. It also gives the libraries that list the atlas a page to point to.
- Where: a page of its own at `/resources`, outside the top menu, which keeps its eight entries. A line on `/about` and a line at the foot of `/concordance` link to it.
- The list stays short and descriptive. Each line says what the resource is for, and the page carries no reciprocal-link wording. Links out do nothing for the site's own ranking.
- The text, as Damian approved it on 2026-12-07:

> Other finding aids for the Collected Works
>
> The atlas shows how Jung relates one concept to another. These resources answer other questions about the same books.
>
> Free online
>
> - ARAS Concordance (free). A search of the Collected Works by word or topic, built by Thornton Ladd and kept by ARAS. Use it to find every place a word occurs. It is a different thing from the atlas's own concordance page, which pairs alchemical terms with Jung's concepts.
> - Abstracts of the Collected Works of C. G. Jung (free). A short summary of each chapter and paper, volume by volume, on the IAAP site. Use it to see what a paper covers before you read it.
> - Jung Lexicon, by Daryl Sharp (free ebook). Jung's terms in alphabetical order, each explained with extracts from the Collected Works. Use it for a definition in Jung's own usage.
>
> Books
>
> - General Index, Collected Works volume 20 (book). The printed index to the whole edition, down to the paragraph number. Use it to find a name, a text or a subject across all volumes.
> - General Bibliography, Collected Works volume 19 (book). A list of Jung's published writings. Use it to find when and where a work first appeared.
> - The Collected Works, digital edition (book). Princeton's edition of all twenty volumes, with full-text search. Use it to read the paragraph a reference points to.
> - A Critical Dictionary of Jungian Analysis, by Andrew Samuels, Bani Shorter and Fred Plaut (book). Short entries on the terms of Jungian analysis, written from a critical standpoint. Use it for a second view of a term beside Jung's own.

- Links, checked on 2026-12-07 (200 and read unless noted), and all opened by Damian the same day:
  - ARAS Concordance: <https://aras.org/concordance>
  - Abstracts: <https://iaap.org/resources/academic-resources/collected-works-abstracts/>
  - Jung Lexicon: <https://innercitybooks.net/2015/12/09/free-ebook-jung-lexicon-a-primer-of-terms-and-concepts-by-daryl-sharp/>, the publisher's own post
  - Critical Dictionary: <https://www.routledge.com/A-Critical-Dictionary-of-Jungian-Analysis/Samuels-Shorter-Plaut/p/book/9780415059107> (200, not read)
  - Princeton: the press refuses automated requests. Damian opened the addresses himself on 2026-12-07 ("all links worked"): <https://press.princeton.edu/collected-works/collected-c-g-jung/> for the edition, <https://press.princeton.edu/node/50831> for volume 20, <https://press.princeton.edu/node/48862> for the digital edition, and <https://press.princeton.edu/isbn/9780691259437> for volume 19, which now has its link on the page.
- Two phrases that rested partly on memory went on 2026-12-07, by Damian's choice ("take both"): "the originals and the translations" (volume 19) and the Critical Dictionary's "with their history and the objections raised against them". The safer lines above replace them, so nothing is left to confirm against the books.

Done when: `/resources` is live with the seven lines, every link opened by a person, the lines on `/about` and `/concordance` in place, and Damian has seen it on localhost before the deploy that carries it.

### P2. F. An index of the alchemists and texts Jung cites (concordance redesign)

- **F. An index of the alchemists and texts Jung cites.** Medium. A section on `/concordance`, not a new page: Dorn, Maier, Khunrath, Zosimos, the Rosarium and others, each with the claims Jung quotes or reports from them. Needs a normalized source field. Today 383 of 5,292 references carry a free-text `source`. Low cost for the code, and the data comes from the re-mine.

### P2. Work pages (added 2026-11-10)

Damian's decision on item A5 of spec-reader-v1: "backlog work pages, until we've mined CW 6 and before the trilogy". Backlog entry only, nothing built. Descoped from v2.4.0 on 2026-11-12 ("descope the works pages from this release"); no release named yet.

- One page per work at `/work-<id>`: title, volume, years written and revised, coverage as "claims from N of M paragraphs", the most-cited concepts in the work's paragraph range, and the claims in paragraph order. An index at `/works`. Each concept page gains an "appears in" line.
- The data exists: `works.json` at the repo root (commit 9da0c608, 73 works over the eleven extracted volumes, with a tiling test).
- Timing: after the mining chat finishes CW 6, before the trilogy. Build it behind a gate `EMIT_WORK_PAGES`, switched off until Damian has reviewed it on localhost.

### P2. Family pages: a second humanizer pass (v2.1 item 3)

3. **Family pages: a second humanizer pass** (Damian, 2026-10-22, after
   reading the live correspondence page: "look like they need humanization").
   The first pass only cut the closer and the repeated catchphrases. What the
   page still carries, in two layers with two owners:
   - The page template (build track, the family-page block in the atlas
     builder): "That was already done before any of this began", "The tail is
     the informative part:", "which is not the same as belonging here", "the
     queue is not a backlog", "A row this small is the items themselves", the
     "Agreement is not endorsement" line. Contrast forms and colon reveals
     throughout. Note the anti-overclaim test requires the agreement limit
     stated outside the fold on every family page, so reword that sentence
     and keep it.
   - The quoted definition and boundary text (Track B, the family definitions
     document): the site states it quotes the document and never paraphrases
     it, so "The workhorse of the comparative method", the em dash in
     "structural likeness asserted without identity", the caps emphasis and
     the "not X; not Y; not Z" boundary triads can only change in the
     document itself. A wording-only bump (v0.7.3, changelog entry saying
     wording only, no boundary moved) still needs a fresh calibration PASS
     record, because the paper-facts check refuses any ruleset version
     without one. Decide first whether that cost is worth it or whether a
     ruleset may read like a ruleset.
   Do the template layer first; it ships as a data-free UI change under the
   usual review.

### P2. v2.4.0: run Vale over the glossary (added 2026-11-06 for v2.3.0; moved 2026-11-11)

Damian's decision: "add to backlog for 2.3.0 to run vale over the glossary entries". Backlog entry only, nothing edited yet.

- The file is `docs/GLOSSARY.md`, 39 entries. Vale reported 78 hits on 2026-11-06, all in the entries written in August and September. The mining trends entry added that day has none.
- By rule: 55 passives, 18 filler adverbs, 3 antithesis tags and 2 contrast lines.
- The glossary's opening says the entries keep the words Damian got at the time. So the pass proposes each rewrite to him, old wording beside new, and changes an entry only on his yes.
- A passive stays where the entry does not care who acts. Those hits get a note saying why, and no edit.
- No definition changes meaning. The pass is wording only, and it ends with the hook run again and the remaining hits listed.
- 2026-11-10, Damian: the pass also runs the declauding skill (github.com/oaustegard/claude-skills, folder `declauding`) beside Vale. Install and run the skill as the section "Prose review by Fable 5.2 with the declauding skill" sets out.

### P2. Prose review by Fable 5.2 with the declauding skill (added 2026-11-10)

Damian, 2026-11-10: a Fable 5.2 session installs the declauding skill and reviews the AI-generated text. Nothing installed, no review started.

- A Fable 5.2 session installs the declauding skill and reviews the AI-generated prose. On the site that is `docs/METHOD_COPY.md`, the concept-page template in `web/build-atlas.mjs`, the vocabulary page and `docs/GLOSSARY.md`. In the docs it is `README.md` and the release notes (`docs/RELEASES.md`, `docs/releases/`).
- The skill's source, named by Damian on 2026-11-10: github.com/oaustegard/claude-skills, folder `declauding`, MIT licence, latest commit 6baa7290 (10 Nov 2026). The points below come from a reading of its README and hook that day.
  - The folder holds `SKILL.md`, references, five Python scripts and `hooks/hooks.json`. The hook is a Stop hook that runs `scripts/fresh_eyes.py hook` when someone installs the folder as a plugin. Install the skill folder alone, without the hook, unless Damian decides otherwise.
  - `declaude_review.py` sends headers and opening and closing sentences to Gemini when `GEMINI_API_KEY` is set, or to Claude when `ANTHROPIC_API_KEY` is set. With neither set, it prints the prompt for an agent to answer. Run it with neither key set.
  - `declaude_rank.py` needs torch and transformers. Leave it out.
  - Pin the commit you install. Read `SKILL.md` and every script in full before installing: nobody has read them yet.
- Fable 5.2 reviewing text Opus wrote keeps proposer and verifier in different model families. Text Fable wrote needs a reviewer from another family. `docs/METHOD_COPY.md` is one such file: the Fable session authored it, per the comment beside `methodPath` in `web/build-atlas.mjs`.
- The review proposes edits only. Damian approves each change, and the approved set comes with a "Changes in this pass" list.

### P3. v2.4.0: book links to Bookshop.org (added 2026-11-06 for v2.3.0; moved 2026-11-11)

Damian's decision: "add the book links (Bookshop.org) to the build backlog for 2.3.0." Backlog entry only, nothing built yet. It is the site's first revenue feature.

- One "get this volume" link per Collected Works volume, placed where a citation names its volume: the concept pages, and the works bar in the atlas, which is the only volume list today. A page links each volume once, however many of its citations come from it.
- The links carry Damian's Bookshop.org affiliate ID. He signs up for the programme himself, and the build waits for his ID.
- Bookshop.org runs separate US and UK sites and does not cover Switzerland. For each volume Damian picks the site and the edition (Princeton/Bollingen or Routledge), and the map records both beside the link.
- A one-line affiliate disclosure on the site, in Damian's wording.
- The map covers the same volumes as the volume title map, `VOL_LABEL` in `web/build-atlas.mjs`. That map has CW 5, 8, 9i, 9ii, 11, 12, 13, 14 and 16 today. The mining chat needs CW 6 and CW 7 added to it before the first deploy that carries citations from them, and the book-link map gets the same two entries at the same time.
- Plain links only. No tracking script, and nothing beyond the affiliate parameter in the URL.

### P3. Atlas: drag a whole group to spread the map out (added 2026-11-11, unscheduled)

Damian: "backlog idea for the graph: drag and drop the groups (the psyche, the figures) to space things out". Backlog entry only, with no version yet.

- On /atlas the reader can drag a whole cluster or register group, such as the psyche or the figures, and the nodes in it move together. That spreads a crowded part of the map apart without moving one node at a time.
- No one has built or specified it. A spec would settle what counts as a group (the register, the node type, or a layout cluster), whether a dragged position persists, and whether it changes the lapis assembly animation, which stays as it is.

### P3. Reader's guide to the papers we cite (added 2026-07-27)

The author wants plain-language breakdowns of the papers cited in docs/PAPER.md to
understand the core claims — especially the hallucination-rate and KG-extraction
benchmarks (KGGen, GraphRAG accuracy studies, citation-hallucination surveys) and
which citations are preprints/non-peer-reviewed ("nonpublications") vs published.
Deliverable: one short annotated-bibliography doc, per-paper: what it measured,
how, headline number, and how much weight it can bear.

### P3 (to check). Ontology page re-aligned with the v2.0 paper's §4 (v2.0 milestone item 6)

6. **Ontology page re-aligned with the v2.0 paper's §4** (added 2026-08-18,
   release chat). `/ontology` (3,250 words) predates the layered-warrant
   vocabulary. It keeps the two-tier idea and the verified/assigned split,
   which stay, but at release it must carry: the naming ("a provenance-bearing
   assertion graph with a governed semantic overlay", the deliberate
   non-goals as decisions), the four layers A–D with the `salt symbolizes
   the-self` walk-through, the warrant ladder with populations bound from the
   graph (Human-agreed at 0, stated), seven active declarations and the
   derived-row count at closure, the normalization token-cap fact (104 of 260
   over the proposal's cap, or the amended cap once Damian rules), and the
   pitfall scan re-rendered with two severity axes (conventional pitfall vs
   operational impact here; triage item F26). Copy change: needs Damian's
   review before any deploy that carries it; the data-redeploy authorization
   does not cover it. Same pass should re-read `/families` and the method
   page for the same vocabulary drift.

### P3 (to check). The evidence-page prose items (v2.4.0 scope)

- The evidence-page prose items Damian deferred on 2026-11-11 ("Rest as per Friday"), with these defaults: a limits row on /method saying that nothing measures what the map lacks (recall); the status-dot words stay as they are; "gold set" becomes "human-validated"; one terminology sweep across the evidence pages (claim, relation, edge, reference, record); the cuts on /ontology (the 15-row catalogue table into the fold) and /releases (toward about 700 words). The questions themselves are in the build chat's report on the evidence-page prose pass of 2026-11-11.

### P3 (to check). D. Latin names and aliases in titles, descriptions and search (concordance redesign)

- **D. Latin names and aliases in titles, descriptions and search.** High. "arbor philosophica" as a searchable name, and "also called" lines from the 22 `synonym-of` edges. Needs `latin` on about 250 laboratory nodes. The build can lift about 20 from labels now, and the re-mine supplies the rest. Low cost for the first 20, medium after.
