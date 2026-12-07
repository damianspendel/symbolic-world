// Build step for "The Atlas": detect thematic communities, compute a STABLE baked
// layout, and project the verified graph into the shapes the v1.4 UI needs.
// Reads ../seed.json (+ page concordance, ../docs/FAMILY_DEFINITIONS.md, and any
// pending-review queue left in ../pipeline/work/). Writes only under web/.
//
//   src/atlas.json     meta · nodes · edges · clusters · pages · concordance
//   src/families.json  family definitions extracted verbatim from the doc
//   src/pending.json   the family review queue, or an explicit "absent" marker
//   public/families.html  the complete definitions document, rendered
//
//   node → { id, label, type, tradition, latin, color, cluster, register, x, y }
//   edge → { id, key, source, target, relation, relation_normalized, family,
//            layer, kind, volumes, confidence, refs }
import { readFileSync, writeFileSync, existsSync, mkdirSync } from 'fs'
import { familyMap, byKind } from './family-map.mjs'
import { byVolume, select as querySelect, routesBetween } from './query-semantics.mjs'
import { readQuoteShare, quoteShareTokens } from './quote-share.mjs'
import { checkerName as _checkerName } from './src/checker.js'
// a claim's checker by family (the "checked by" wording); an id the helper cannot name stops the build
const checkerName = (id) => _checkerName(id) || (() => { console.error(`no family name for checker id ${id}: build refused`); process.exit(1) })()

// The off switch for the per-concept static pages (spec-concept-pages-v1).
// When false: no concept page is registered, no sitemap entry is written, and
// the preflight concept checks skip — a disabled build is green and emits what
// a build without the concept loop would. tools/pages/preflight.py reads this
// constant from the source, so the flag and the gate cannot disagree.
const EMIT_CONCEPT_PAGES = true

// The off switch for the /concepts ranked index (spec-instrument-v1, stage I1).
// When false: the page is not registered, no sitemap entry is written, and
// tools/pages/preflight.py (which reads this constant from the source) fails a
// lingering concepts.html as an unexpected file rather than letting it ride.
const EMIT_CONCEPTS_INDEX = true

// The quote search on /query (spec-orientation-v1, item 1). The matching
// rule lives in query-semantics.mjs beside the CLI's; this gate governs only
// the page's field, its import and its highlighting. Off, query.html is the
// pre-stage page byte for byte.
const EMIT_QUOTE_SEARCH = true

// spec-seo-minor-v1, item 1: concept pages open with a plain lede, carry a
// title that fits 60 characters and a description that fits 155, and mark
// their interface labels data-nosnippet. Off, today's markup returns.
const CONCEPT_SEARCH_HEAD = true

// spec-reader-v1, item A1 (with A7): the concept page laid out for a reader.
// It opens on one computed line and the most cited claims, groups the rows
// under reader headings (each row keeps its family as a link), folds each
// quote's check record into a "checked" toggle, prints a relation's hyphens as
// spaces (the stored string stays in the title attribute) and prints an exact
// repeat of a quote once. Off, today's layout returns.
const CONCEPT_READER_LAYOUT = true

// spec-reader-v1, item A3 (names only, Damian 2026-11-10): a search box on the
// landing page that finds a concept by its label, id or Latin name and goes to
// its page. The names load from /concept-names.json when the box takes focus,
// so the page's first load does not grow. tools/pages/preflight.py reads this
// literal to expect the names file in dist. Off, the landing page is today's.
const HOME_SEARCH = true

// spec-reader-v1, item A4: the reader menu. Six entries in one unlabelled
// group (concepts, search, atlas, routes, evidence, about), and an /evidence
// page that lists what the provenance, reference and about groups held. The
// app's static menu in web/atlas.html is rewritten from the same list, and
// tools/build_ledger_page.py and tools/pages/preflight.py read this literal.
// Off, the four-group menu returns.
const MENU_READER = true

// The SPARQL service (v3.0.0): a tile on /evidence and the /sparql page of example
// questions. The tile, the page and the run links name the service's own
// address, and the release they name is the build's version.
const SPARQL_ADDRESS = 'https://sparql.symbolicworld.observer'

// spec-reader-v1, item A6: three worked examples on /routes and on /query,
// each a link that fills the form and runs it, and plain words for the hints
// that named record fields. The build runs every example against the graph
// and stops if one returns nothing. Off, both pages are today's.
const QUERY_EXAMPLES = true

// spec-reader-v1, item B1: every sitemap row carries a lastmod. A concept or
// family page takes the latest verified_date among the references it shows;
// any other page takes the date of the last commit that touched its sources.
// A row whose date cannot be read carries none: never the build date.
const SITEMAP_LASTMOD = true

// spec-reader-v1, item B2 (DefinedTerm only, Damian 2026-11-10): one JSON-LD
// block per concept page naming the term, its URL, the /concepts set and its
// Latin name. No Quotation items: no quote enters machine-readable markup.
const CONCEPT_JSONLD = true

// spec-reader-v1, item B3 (llms.txt only, Damian 2026-11-10): a plain
// /llms.txt naming the method page, the dataset, the concept URL pattern,
// /concepts, the licence with its quotation exclusion and the removal contact.
// No per-concept markdown: the quotes stay on the concept pages. The same gate
// adds the Google-Extended and Applebot-Extended groups to robots.txt (BACKLOG
// v2.1 item). tools/pages/preflight.py reads this literal. Off, robots.txt is
// today's and no llms.txt is written.
const EMIT_LLMS_TXT = true

// spec-reader-v1, item B4: where a node's Latin form differs from its label,
// the page title carries both, "Label (latin)", and the h1 keeps the Latin in
// italics. A Latin field that only repeats the label is not printed twice.
// Today's three Latin fields repeat their labels; the entity layer fills the rest.
const TITLE_BOTH_NAMES = true

// spec-reader-v1 follow-up (Damian, 2026-11-10): the header is one row. The
// breadcrumb under the brand goes, because the menu already marks the page
// you are on, and the day/night switch moves up to the end of the top row.
// The atlas keeps its second row for its own controls. Off, the two-row header
// with the breadcrumb returns.
const HEADER_ONE_ROW = true
const ns0 = (html) => `<span data-nosnippet>${html}</span>`
const EXAMPLES_CSS = QUERY_EXAMPLES ? '\n.examples { font: .66rem/1.8 var(--mono); color: var(--ink-faint); margin: .6rem 0 0; }\n.examples a { color: var(--gold); text-decoration: none; }\n.examples a:hover { text-decoration: underline; }\n' : ''

// spec-seo-minor-v1, item 2: the batch pages and /ledger are provenance
// records, kept for readers who follow a link but not offered to search:
// they carry noindex, follow and leave the sitemap. tools/build_ledger_page.py,
// which writes them, reads this literal; preflight fails a sitemap URL whose
// page carries noindex. Off, the sitemap lists them again.
const NOINDEX_PROVENANCE = true

// Thin concept pages, decided on 28 Nov 2026 (rule B with the click exception):
// a concept page whose references cite fewer than MIN_PASSAGES distinct
// passages, counted as distinct (volume, paragraph) pairs, carries noindex,
// follow and leaves the sitemap, as the provenance pages above do. The page
// itself stays, with every link to it. A slug on THIN_CONCEPT_KEEP stays in
// search whatever its count: concept-round-table is the one page under the
// threshold that had a search click from 1 Sep to 28 Nov 2026. Off, every
// concept page is listed again.
const NOINDEX_THIN_CONCEPTS = true
const MIN_PASSAGES = 3
const THIN_CONCEPT_KEEP = ['concept-round-table']

// spec-seo-minor-v1, item 4: the Dataset JSON-LD on the landing page names the
// concept DOI as its identifier and the release as its version.
const DATASET_LD_IDENTIFIER = true

// spec-seo-minor-v1, item 4: every generated page names the social preview
// (web/public/social-preview.png, 1280x640, the image set on GitHub) as its
// og:image, and the landing page's card becomes summary_large_image.
// tools/pages/preflight.py reads this literal to expect the image in dist.
const EMIT_OG_IMAGE = true
const OG_IMAGE_META = EMIT_OG_IMAGE ? `<meta property="og:image" content="https://symbolicworld.observer/social-preview.png">
<meta property="og:image:width" content="1280">
<meta property="og:image:height" content="640">
<meta property="og:image:alt" content="The Symbolic World: an atlas of C. G. Jung's Collected Works, with the graph of concepts">
` : ''

// The /about page (spec-orientation-v1, item 4): audience-led copy, first in
// the about group. Off, the page is not registered and tools/pages/preflight.py
// fails a lingering about.html as unexpected.
const EMIT_ABOUT_PAGE = true

// The latest release's version DOI, shown in the how-to-cite block on /about
// beside the concept DOI. Update it at each release, once Zenodo has minted
// the new version's DOI.
const LATEST_RELEASE = { version: 'v3.0.1', doi: '10.5281/zenodo.24730830' }
const CONCEPT_DOI = '10.5281/zenodo.21631523'

// The off switch for the /routes page (spec-instrument-v1, stage I3; own page
// and menu entry by Damian's ruling 2026-10-13 — routes are the beginner
// surface, the query panel stays the advanced one). When false: the page is
// not registered and tools/pages/preflight.py fails a lingering routes.html
// as an unexpected file. The search itself (routesBetween) ships in query.js
// either way; it is inert without this page.
const ROUTES_IN_UI = true

// v2.4.0: /opus, the Rosarium page, replaces the concordance in the menu and on
// the landing card (Damian, 2026-11-12: "/opus will replace /concordance").
// Off, the page is not written and the landing card points at the concordance
// as before; the menu entry is written literally (the menu parity test reads
// the list as text), so switching the page off means editing the menu too.
const EMIT_OPUS_PAGE = true

// The concordance page (2026-11-13): a static, indexable /concordance
// page built from the same bridges as the app view. Off, the page is not
// written and no sitemap entry is made.
const EMIT_CONCORDANCE_PAGE = true

// The ten pictures of /opus (number, title, CW 16 paragraph range, colour
// stage) and the figures each one shows. Defined here, ahead of the concept
// pages, because a concept page in a picture's set links to that picture on
// /opus. /opus-claims reads the same sets.
const OPUS_PICTURES = [
  [1, 'The Mercurial Fountain', 402, 409, 'none'],
  [2, 'King and Queen', 410, 449, 'none'],
  [3, 'The Naked Truth', 450, 452, 'none'],
  [4, 'Immersion in the Bath', 453, 456, 'none'],
  [5, 'The Conjunction', 457, 466, 'none'],
  [6, 'Death', 467, 474, 'black'],
  [7, 'The Ascent of the Soul', 475, 482, 'black'],
  [8, 'Purification', 483, 493, 'fade'],
  [9, 'The Return of the Soul', 494, 524, 'white'],
  [10, 'The New Birth', 525, 539, 'white']
]
const CLAIMS_SETS = {
  1: ['mercurial-fountain', 'fountain', 'aqua-permanens', 'quintessence', 'axiom-of-maria'],
  2: ['rex', 'regina', 'sol', 'luna'],
  3: ['veritas'],
  4: ['bath', 'night-sea-journey', 'solutio', 'dissolutio', 'rex-marinus', 'the-sea'],
  5: ['coniunctio', 'hierosgamos', 'union-of-opposites'],
  6: ['nigredo', 'mortificatio', 'putrefactio', 'sol-niger', 'death'],
  7: ['sublimatio', 'cauda-pavonis', 'benedicta-viriditas', 'soul'],
  8: ['dew', 'ablutio', 'albedo'],
  9: ['unio-mentalis', 'reunion-with-the-body', 'unus-mundus', 'anima-mundi'],
  10: ['rebis', 'filius-philosophorum', 'rebirth', 'lapis', 'anthropos'],
  close: ['rubedo', 'citrinitas']
}

// The support link (Ko-fi, decision of 2026-10-21): one footer link on every
// generated page, the /support page and its menu entry, nothing else monetized.
// Empty renders nothing anywhere. tools/build_ledger_page.py reads this
// constant from the source, so the python pages follow the same knob.
const SUPPORT_URL = 'https://ko-fi.com/symbolicworld'

const here = (p) => new URL(p, import.meta.url)
const seed = JSON.parse(readFileSync(here('../seed.json')))

// Publication gate is structural: refuse to build if any reference is unverified.
for (const e of seed.edges)
  for (const r of (e.references || []))
    if (!r.verified) { console.error(`UNVERIFIED ref in ${e.subject}->${e.object} (CW${r.volume} §${r.paragraph}) — build refused`); process.exit(1) }
// Bollingen page numbers, "<volume>:<paragraph>" to page (v3.0.1). The file is tracked and the
// build stops without it: from v2.3.0 to v3.0.0 a missing file emptied the map without a warning.
const PAGES_FILE = 'bollingen-pages.json'
let pages
try { pages = JSON.parse(readFileSync(here(PAGES_FILE))) } catch (err) {
  console.error(`PAGE MAP: web/${PAGES_FILE} is missing or unreadable (${String(err.message).split('\n')[0]}), build refused`)
  process.exit(1)
}

// ---------------------------------------------------------------- palette ---
// R0.2 — the Seven Metals. Node type is coloured by its metal, so the legend is
// itself a claim about the material. One block here and one in style.css are the
// whole surface of this decision.
const TYPE_COLOR = {
  Concept:   '#d4af37',  // gold — Sol
  Symbol:    '#c2cdd6',  // silver — Luna
  Figure:    '#c58152',  // copper — Venus
  Operation: '#b5502f',  // iron — Mars
  Substance: '#63997f',  // verdigris — the oxide
  Motif:     '#8b96a5',  // lead — Saturn
  Archetype: '#d4af37'   // no live nodes; reads as Concept
}
// the three alchemical phase colours a node may override its metal with
const PHASE = { black: '#1c1c1c', white: '#e8e2d0', red: '#b23a2e' }

// ------------------------------------------------- R10.0 · the token table ---
// Every colour in the artifact resolves here. This file writes them out three
// ways so nothing has to restate a hex: src/tokens.css for the app (imported by
// style.css), public/chrome.css for the generated pages, and src/tokens.json for
// tools/build_ledger_page.py. A literal hex anywhere else is a contract breach
// and the consistency sweep greps for exactly that.

// ---- the public dataset -----------------------------------------------------
// /graph.json is the citable data download: the full verified graph as built,
// with provenance. A 76-node relic from the site's first week sat at this URL
// until 2026-08-07; this emission replaces it every build so it can never go
// stale again.
import { readFileSync as _rf, writeFileSync as _wf } from 'node:fs'
function emitPublicDataset(seed, meta) {
  const out = {
    _about: 'The Symbolic World — a knowledge graph of C. G. Jung\'s Collected Works. ' +
      'Every edge cites its CW volume and paragraph with a verbatim quote (max 25 words) and the ' +
      'provenance of a three-model chain (proposer, gate, cross-vendor auditor). ' +
      'Method: https://symbolicworld.observer/atlas#/method',
    _license: 'The original structure, relations, claim typing and metadata are CC BY 4.0, while the verbatim quotations from the Collected Works are excluded from that licence, remain with their rights holders and appear under quotation and fair-use exceptions (see NOTICE in the repository).',
    _version: meta.version,
    _generated: meta.built,
    _counts: meta.counts,
    _frozen_release: meta.frozen,
    nodes: seed.nodes,
    edges: seed.edges,
  }
  _wf(new URL('./public/graph.json', import.meta.url), JSON.stringify(out, null, 1))
  console.log(`graph.json: public dataset emitted — ${seed.nodes.length} nodes, ${seed.edges.length} edges`)
}

const TOKENS = {
  ground: '#191511', 'ground-2': '#1e1a15', panel: '#241e17',
  ink: '#f0e9da', 'ink-faint': '#a89f8d', 'ink-dim': '#867f72', 'ink-bright': '#ffffff',
  'ink-label': '#cfc7b4',
  // Item 24 (editorial ruling, 2026-08-14) — the page gutter. One number, one
  // token, consumed by the header, the title band and every content column, so
  // the site has a single left edge. Overridden once for narrow screens below.
  'page-gutter': '4.5rem',
  // Item 24 addendum — the reading measure, one number. Three surfaces had
  // drifted to 64ch, 66ch and 68ch for the same paragraph role, and a page-local
  // measure is what put disputes on a different left edge before the gutter
  // ruling made left edges independent of width.
  measure: '68ch',
  // Item 26 (editorial ruling, 2026-08-14) — the hybrid. One outer container,
  // capped and centred as a block; everything inside keeps the single left edge.
  'page-max': '1400px',
  gold: '#d9b44a', 'gold-dim': '#a3853a',
  surface: 'rgba(36, 30, 23, 0.94)', well: 'rgba(20, 17, 13, 0.6)', hairline: '#3a3226',
  'm-concept': TYPE_COLOR.Concept, 'm-symbol': TYPE_COLOR.Symbol, 'm-figure': TYPE_COLOR.Figure,
  'm-operation': TYPE_COLOR.Operation, 'm-substance': TYPE_COLOR.Substance, 'm-motif': TYPE_COLOR.Motif,
  sage: '#7fc9a0', rubedo: '#d0685a', amber: '#d9a84f', teal: '#9ec9c3', muted: '#888888',
  // interaction accents
  hi: '#f5d76e',            // the lit / highlighted state
  sel: '#f0cf82',           // the selected state
  'edge-idle': '#6a6251',   // an edge with no layer colour
  'layer-structural': '#55503f',
  // chip and badge borders, keyed to the state they carry
  'b-sage': '#3a6b52', 'b-teal': '#44646a', 'b-amber': '#7a6330', 'b-rubedo': '#6a3a32',
  'b-ok': '#3a564a',
  // R10.10 family lenses — one hue per bridge kind, kept inside the metals range
  // (gold, silver, verdigris) so the lens never introduces a foreign palette
  'lens-symbolization': '#d4af37',   // gold, as Concept
  'lens-correspondence': '#c2cdd6',  // silver, as Symbol
  'lens-projection': '#63997f',      // verdigris, as Substance
  // the nigredo/albedo/rubedo phase colours, for nodes that carry one
  'phase-black': '#1c1c1c', 'phase-white': '#e8e2d0', 'phase-red': '#b23a2e',
  display: '"Hoefler Text", "Baskerville", "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif',
  serif: '"Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif',
  mono: 'ui-monospace, "SF Mono", Menlo, monospace'
}
// Day theme (Damian, 2026-10-22: softer night + day cool + a toggle). DAY
// holds only the keys that change; lenses, layout numbers and fonts are
// identical in both themes. The atlas follows the theme like every other
// surface: main.js resolves its canvas colours from these tokens live.
const DAY = {
  ground: '#f6f5f1', 'ground-2': '#efeeea', panel: '#ffffff',
  ink: '#21242a', 'ink-faint': '#5c6370', 'ink-dim': '#646b78', 'ink-bright': '#000000',
  'ink-label': '#3a3f49',
  gold: '#8a6a1b', 'gold-dim': '#7f6315',
  surface: 'rgba(255, 255, 255, 0.94)', well: 'rgba(33, 36, 42, 0.05)', hairline: '#dcdde0',
  sage: '#3f7a60', rubedo: '#a8443a', amber: '#8a6410', teal: '#42756e', muted: '#7a7f87',
  // the metals, darkened for light ground, on the canvas and in the chips
  'm-concept': '#8a6a1b', 'm-symbol': '#53606f', 'm-figure': '#8f5327',
  'm-operation': '#a8482a', 'm-substance': '#2f6b52', 'm-motif': '#575f6d',
  // the albedo phase: white reads as nothing on a light canvas
  'phase-white': '#a39d90',
  hi: '#7a5e10', sel: '#8a6a1b',
  'edge-idle': '#b9bcc2', 'layer-structural': '#c4c7cc',
  'b-sage': '#9cc4ae', 'b-teal': '#a8c6c2', 'b-amber': '#d3b26a', 'b-rubedo': '#d6a099',
  'b-ok': '#a9c7b6'
}
const cssVars = (obj, keys) => (keys || Object.keys(obj)).map(k => `  --${k}: ${obj[k]};`).join('\n')
const rootBlock = () => ':root {\n' + cssVars(TOKENS) + '\n}\n' +
  '[data-theme="day"] {\n' + cssVars(DAY) + '\n}\n'

// V2-R10 — the site menu, in one place for JavaScript. tools/build_ledger_page.py
// holds the same list for the pages python writes, and a test compares the two
// rendered menus link for link. Order is fixed: the atlas first, then the
// surfaces that read it, then the record of how it was built.
// The taxonomy (editorial ruling, 2026-08-13): four groups, fixed order. The
// group label is a quiet signpost, not a heading — it says what kind of place
// the links under it lead to, and carries no weight of its own. Batches are
// deliberately absent: they are reached through the ledger's facet links and
// through the release entries that shipped them, and putting 57 of them behind
// a menu item is what made the ledger unwieldy in the first place.
const MENU_LEGACY = [
  ['explore', [['/atlas#/atlas', 'atlas'], ['/routes', 'routes'], ['/query', 'query'], ['/atlas#/concordance', 'concordance']]],
  ['reference', [['/concepts', 'concepts'], ['/families', 'families']]],
  ['provenance', [['/ledger', 'ledger'], ['/releases', 'releases'], ['/disputes', 'disputes']]],
  ['about', [...(EMIT_ABOUT_PAGE ? [['/about', 'about']] : []), ['/atlas#/method', 'method'], ['/ontology', 'design'], ...(SUPPORT_URL ? [['/support', 'support']] : [])]]
]
// The concordance and support came back in the interim build (Damian,
// 2026-11-10: "the whole concordance part vanished. That was a key value
// proposition"; 2026-11-11: "reintroduce the support page with the Ko-fi").
const MENU_READER_LIST = [
  ['', [['/concepts', 'concepts'], ['/query', 'search'], ['/atlas', 'atlas'], ['/opus', 'opus'], ['/routes', 'routes'], ['/evidence', 'evidence'], ...(SUPPORT_URL ? [['/support', 'support']] : []), ...(EMIT_ABOUT_PAGE ? [['/about', 'about']] : [])]]
]
const MENU = MENU_READER ? MENU_READER_LIST : MENU_LEGACY
// The reader menu's atlas link has no route after the #, so the app plays its
// assembly from the lapis on every visit through the menu (Damian, 2026-11-10:
// "that stays please, never remove that"). A /atlas#/... link skips it.
const ATLAS_HREF = MENU_READER ? '/atlas' : '/atlas#/atlas'
// V2-R11 — the header fragment. Row one is identical on every surface; row two
// carries whatever varies.
// The theme boot (before paint: stored choice, else the OS preference) and
// one delegated click handler for every .themetoggle, static or rendered
// later. The glyph is drawn by CSS from data-theme, so dynamic headers need
// no JS of their own.
const THEME_JS = `// GENERATED by build-atlas.mjs — the theme boot and toggle, one copy for
// every surface. Loaded blocking in <head> so the attribute lands before
// first paint; the glyph is CSS, so there is nothing to sync.
(function () {
  try {
    var t = localStorage.getItem('sw-theme') ||
      (matchMedia('(prefers-color-scheme: light)').matches ? 'day' : 'night')
    document.documentElement.dataset.theme = t
  } catch (e) { document.documentElement.dataset.theme = 'night' }
  document.addEventListener('click', function (e) {
    var b = e.target && e.target.closest && e.target.closest('.themetoggle')
    if (!b) return
    var d = document.documentElement
    d.dataset.theme = d.dataset.theme === 'day' ? 'night' : 'day'
    try { localStorage.setItem('sw-theme', d.dataset.theme) } catch (err) {}
    document.dispatchEvent(new CustomEvent('sw-theme', { detail: d.dataset.theme }))
  })
})()
`
writeFileSync(here('./public/theme.js'), THEME_JS)
const THEME_SNIPPET = '<script src="/theme.js"></script>'
// the site's icons and the web app manifest (v3.1.0), in the head of every generated page;
// tools/build_ledger_page.py and web/atlas.html carry the same four tags
const ICON_HEAD = '<link rel="icon" href="/favicon.svg" type="image/svg+xml">\n<link rel="icon" href="/favicon.ico" sizes="32x32">\n<link rel="apple-touch-icon" href="/apple-touch-icon.png">\n<link rel="manifest" href="/site.webmanifest">'
const THEME_BUTTON = '<button class="themetoggle" type="button" title="switch between day and night" aria-label="switch between day and night"></button>'

const siteHeader = (current, where, tools = '') => HEADER_ONE_ROW ? `<header class="site-header">
<div class="hrow hrow-1"><a class="brand" href="/">The Symbolic World</a>${topMenu(current)}${tools ? `<span class="hdr-tools">${tools}</span>` : ''}${THEME_BUTTON}</div>
</header>` : `<header class="site-header">
<div class="hrow hrow-1"><a class="brand" href="/">The Symbolic World</a>${topMenu(current)}</div>
<div class="hrow hrow-2"><span class="where">${esc(where || '')}</span>${tools ? `<span class="hdr-tools">${tools}</span>` : ''}${THEME_BUTTON}</div>
</header>`
const topMenu = (current) => '<nav class="topmenu">' + MENU.map(([group, items]) =>
  `<span class="mgrp">${group ? `<span class="mgroup">${group}</span>` : ''}` + items.map(([href, label]) =>
    `<a href="${href}"${href === current ? ' aria-current="page"' : ''}>${label}</a>`).join('') + '</span>'
).join('') + '</nav>'

const nbr = new Map(seed.nodes.map(n => [n.id, new Set()]))
for (const e of seed.edges) {
  if (nbr.has(e.subject) && nbr.has(e.object)) { nbr.get(e.subject).add(e.object); nbr.get(e.object).add(e.subject) }
}
const deg = id => nbr.get(id).size

// --- regions = curated domains keyed off node type (stable & meaningful) ---
// Region ids are namespaced ('dom-…') so a compound region parent can never
// collide with a real node id (e.g. the CW8 concept node 'psyche').
const DOMAIN = {
  Concept:   { id: 'dom-psyche',  label: 'The Psyche',           color: TYPE_COLOR.Concept },
  Archetype: { id: 'dom-psyche',  label: 'The Psyche',           color: TYPE_COLOR.Concept },
  Operation: { id: 'dom-opus',    label: 'The Opus',             color: TYPE_COLOR.Operation },
  Substance: { id: 'dom-materia', label: 'The Materia',          color: TYPE_COLOR.Substance },
  Symbol:    { id: 'dom-symbols', label: 'The Symbols',          color: TYPE_COLOR.Symbol },
  Figure:    { id: 'dom-figures', label: 'The Figures',          color: TYPE_COLOR.Figure },
  Motif:     { id: 'dom-motifs',  label: 'Motifs & Traditions',  color: TYPE_COLOR.Motif }
}
const nodeCluster = new Map()
const sizes = new Map()
for (const n of seed.nodes) {
  const d = DOMAIN[n.type] || { id: 'dom-other', label: 'Other', color: '#888' }
  nodeCluster.set(n.id, d.id)
  sizes.set(d.id, (sizes.get(d.id) || 0) + 1)
}
const clusters = []
const seenDomain = new Set()
for (const n of seed.nodes) {
  const d = DOMAIN[n.type] || { id: 'other', label: 'Other', color: '#888' }
  if (seenDomain.has(d.id)) continue
  seenDomain.add(d.id)
  clusters.push({ id: d.id, label: d.label, color: d.color, metal: n.type, size: sizes.get(d.id) })
}
clusters.sort((a, b) => b.size - a.size)

// --- stable regional layout: anchor each region on a ring, then place its nodes
//     on a phyllotaxis (sunflower) spiral. Deterministic and force-free, so
//     spacing is guaranteed even for nodes whose only links cross regions
//     (a force layout collapses those into a corner). Highest-degree nodes sit
//     at each region's centre; SPREAD sets the minimum gap between nodes. ---
const GOLDEN = Math.PI * (3 - Math.sqrt(5))
const SPREAD = 125
const CX = 2050, CY = 1650, RING = 2100
const anchors = {}
clusters.forEach((c, i) => {
  const a = (i / clusters.length) * 2 * Math.PI - Math.PI / 2
  anchors[c.id] = { x: CX + RING * Math.cos(a), y: CY + RING * Math.sin(a) }
})
let pos = {}
for (const c of clusters) {
  const ids = seed.nodes.filter(n => nodeCluster.get(n.id) === c.id).map(n => n.id)
    .sort((x, y) => deg(y) - deg(x))   // hubs first -> centre
  const a = anchors[c.id]
  ids.forEach((id, i) => {
    const r = SPREAD * Math.sqrt(i + 0.5)
    const th = i * GOLDEN
    pos[id] = { x: Math.round(a.x + r * Math.cos(th)), y: Math.round(a.y + r * Math.sin(th)) }
  })
}

// ------------------------------------------------------- R8.5 · registers ---
// The Concordance splits the graph into two registers. Membership is derived
// from node `type`, with two explicit lists for the nodes whose type does not
// settle it — recorded here, never inferred at runtime.
//   psyche side      Concept
//   laboratory side  Substance, Operation, Symbol
//   neither          Figure, Motif (they populate both traditions)
const LAB_CONCEPTS = new Set([
  // Concept-typed nodes that belong to the laboratory: alchemical doctrine,
  // Paracelsan physiology, and the arcane substances named as principles.
  'alchemy', 'hermetic-philosophy', 'aniadus', 'aquaster', 'archeus', 'ares',
  'axiom-of-maria', 'iliaster', 'lumen-naturae', 'mysterium-magnum', 'sapientia',
  'scaiolae', 'spiritus-mundi', 'substantia-coelestis', 'tetrameria', 'theoria',
  'unio-mentalis', 'vir-unus',
  // the trilogy second pass (Damian, 2026-11-13: "OK as is"; reasons in the
  // build track's draft of that day)
  'accrescent-soul', 'amor-perfectissimus', 'anima-corporalis', 'anima-media-natura',
  'astrum', 'chemistry', 'cogitatio', 'corpus-astrale', 'corpus-mysticum',
  'discretio-intellectualis', 'illuminatio', 'increatum', 'intermediate-realm',
  'labor-sophiae', 'pagoyum', 'seed-of-unity', 'spiritus-vegetativus', 'subtle-body',
  'tetrasomia', 'three-regimina', 'unio-naturalis', 'veritas'
])
const PSYCHE_OPERATIONS = new Set([
  // Operation-typed nodes that are psychological technique, not laboratory work.
  'active-imagination', 'amplification', 'shadow-confrontation',
  // the trilogy second pass (Damian, 2026-11-13): contemplative practice
  'heating', 'tapas'
])
const registerOf = (n) => {
  if (n.type === 'Concept') return LAB_CONCEPTS.has(n.id) ? 'laboratory' : 'psyche'
  if (n.type === 'Operation') return PSYCHE_OPERATIONS.has(n.id) ? 'psyche' : 'laboratory'
  if (n.type === 'Substance' || n.type === 'Symbol') return 'laboratory'
  return ''            // Figure, Motif — no register
}

const atlasNodes = seed.nodes.map(n => ({
  id: n.id, label: n.label, type: n.type, tradition: n.tradition || '', latin: n.latin || '',
  color: n.color_phase ? PHASE[n.color_phase] : (TYPE_COLOR[n.type] || '#888'),
  phase: n.color_phase || '',
  cluster: nodeCluster.get(n.id), register: registerOf(n), x: pos[n.id].x, y: pos[n.id].y
}))
const registerById = Object.fromEntries(atlasNodes.map(n => [n.id, n.register]))

// --------------------------------------------------------- R3.2 · edges -----
// `relation_family` has not merged yet. Absence is carried honestly: family is
// null, and the UI renders nothing family-related rather than an empty chip.
// The merged layer records an administrative `state` alongside the family, and
// only `assigned` carries a value — a pending or refused edge has `value: null`.
// Reading the state field rather than parsing the value is what keeps R4.1's
// three states distinct: "queued for a human" and "no family carried" must never
// collapse into the same record, and neither may be mistaken for "not yet
// assigned at all" (an edge with no relation_family key).
const STATE_MAP = {
  assigned: 'family',
  'pending-adjudication': 'pending',
  'no-family': 'unclassified',
  'text-undecided': 'unclassified',
  'not-a-relation': 'not-a-relation'
}
const familyOf = (e) => {
  const raw = e.relation_family
  if (!raw) return null
  if (typeof raw === 'string') {          // legacy flat form
    const m = raw.match(/^unclassified\(([^)]+)\)$/)
    const st = raw === 'not-a-relation' ? 'not-a-relation' : m ? (m[1] === 'pending-adjudication' ? 'pending' : 'unclassified') : 'family'
    return { value: raw, state: st, reason: m ? m[1] : '', name: st === 'family' ? raw : '', assigned_by: '', assigned_date: '', reason_text: '' }
  }
  const rawState = raw.state || (raw.value || raw.family ? 'assigned' : '')
  const state = STATE_MAP[rawState] || 'unclassified'
  const name = raw.value || raw.family || ''
  // A single canonical value per edge, so chips, filters and counts agree.
  const value = state === 'family' ? name
    : rawState === 'not-a-relation' ? 'not-a-relation'
    : `unclassified(${rawState || 'unspecified'})`
  return {
    value, state, name: state === 'family' ? name : '',
    reason: state === 'family' ? '' : rawState,
    assigned_by: raw.by || raw.assigned_by || raw.proposed_by || '',
    assigned_date: raw.date || raw.assigned_date || raw.proposed_date || '',
    reason_text: raw.reason || '',
    adjudicated_by: raw.adjudicated_by || '', adjudicated_date: raw.adjudicated_date || ''
  }
}

const atlasEdges = seed.edges.map((e, i) => {
  const refs = e.references || []
  const layer = e.bridge ? 'bridge' : e.layer === 'amplification' ? 'amplification' : (!refs.length) ? 'structural' : 'spine'
  const rn = e.relation_normalized || null
  return {
    id: 'e' + i,
    key: `${e.subject}|${e.relation}|${e.object}`,
    source: e.subject, target: e.object,
    relation: e.relation,
    // R3.4 — the verbatim relation stays primary. The normalized verb phrase and
    // its qualifiers ride alongside as a layer above the verified claim.
    relation_normalized: rn ? {
      relation: rn.relation,
      qualifiers: Object.fromEntries(Object.entries(rn.qualifiers || {}).filter(([, v]) => v)),
      verified_by: rn.verified_by || '', verified_date: rn.verified_date || ''
    } : null,
    family: familyOf(e),
    layer, kind: e.kind || '',
    volumes: [...new Set(refs.map(r => String(r.volume)))],
    // Design proposal 2 — a hedged claim should not read as a flat one.
    confidence: refs.length ? (refs.some(r => r.confidence === 'medium') ? 'medium' : 'high') : '',
    refs   // full records: volume, paragraph, quote, claim_type, confidence, gates
  }
})

const famStates = {}
for (const e of atlasEdges) if (e.family) famStates[e.family.state] = (famStates[e.family.state] || 0) + 1
const familyLayerPresent = atlasEdges.some(e => e.family)

// ------------------------------------------------- R8 · the Concordance -----
// R8.2 — the bridge set is selected by family once the family layer exists;
// until then every cited cross-register edge is offered and the mode is recorded
// so the UI can say which rule produced the list.
const BRIDGE_FAMILIES = new Set(['symbolization', 'correspondence', 'projection'])
const bridgeMode = familyLayerPresent ? 'family' : 'cross-register'
const bridges = atlasEdges.filter(e => {
  const a = registerById[e.source], b = registerById[e.target]
  if (!a || !b || a === b) return false
  if (!e.refs.length) return false
  if (bridgeMode === 'family') return e.family && BRIDGE_FAMILIES.has(e.family.value)
  return true
}).map(e => e.id)

// R8.3 — the evidence-mix strip: what share of a node's references come from the
// alchemical trilogy versus everything else. Computed here, never at runtime.
const VOL_GROUP = v => (['12', '13', '14'].includes(String(v)) ? 'alchemical' : 'other')
const mix = {}
for (const e of atlasEdges)
  for (const id of [e.source, e.target])
    for (const r of e.refs) {
      const m = mix[id] || (mix[id] = { alchemical: 0, other: 0, total: 0, volumes: {} })
      m[VOL_GROUP(r.volume)]++; m.total++
      m.volumes[r.volume] = (m.volumes[r.volume] || 0) + 1
    }

// R8.4 / R9.8 — the guided six. Curation selects WHICH verified edges to walk;
// it never edits what they say. Each stop is anchored to the exact citation the
// spec names, so the walk cannot silently drift onto a different edge between
// the same two nodes. A stop whose citation is not in the graph is DROPPED and
// reported, never quietly substituted.
const GUIDED = [
  ['the-self', 'lapis', '9ii', 264, 'The stone the alchemists sought is a projection of the self.'],
  ['the-unconscious', 'prima-materia', '12', 431, 'The prima materia they worked on is the unconscious under another name.'],
  ['individuation', 'the-opus', '9ii', 418, 'The work itself pictures the process, stage by stage.'],
  ['the-opposites', 'mercurius', '12', 404, 'The marriage that completes the work: what unites the opposites.'],
  ['collective-unconscious', 'mercurius', '13', 284, 'The uniting substance stands for the deepest layer of the psyche.'],
  ['anima', 'salt', '14', 321, 'So the correspondence is structural: a substance read as a person.']
]
// R10.10 — the reverse walk. The historical reader travelled the other way:
// from the substances in front of them to the psychology they turned out to be
// describing. Same verified edges, opposite direction of travel.
const GUIDED_REVERSE = [
  ['the-unconscious', 'prima-materia', '12', 431, 'Begin where the alchemist began: with the raw material in the vessel.'],
  ['the-opposites', 'mercurius', '12', 404, 'Mercurius, the substance that reconciles what will not mix.'],
  ['collective-unconscious', 'mercurius', '13', 284, 'The same substance, read as a layer of the psyche.'],
  ['anima', 'salt', '14', 321, 'Salt: its bitterness turns out to name a person.'],
  ['individuation', 'the-opus', '9ii', 418, 'The work, followed to its end, is a process of becoming whole.'],
  ['the-self', 'lapis', '9ii', 264, 'And the stone at the end of it is the self.']
]
const resolveWalk = (spec, name) => spec.map(([a, b, vol, para, gloss]) => {
  const es = atlasEdges.filter(e =>
    ((e.source === a && e.target === b) || (e.source === b && e.target === a)) &&
    e.refs.some(r => String(r.volume) === vol && Number(r.paragraph) === para))
  if (!es.length) { console.warn(`GUIDED STOP DROPPED (${name}) — ${a}/${b} CW ${vol} §${para} is not in the graph`); return null }
  return { psyche: a, laboratory: b, gloss, cite: `CW ${vol} §${para}`, edges: es.map(e => e.id) }
}).filter(Boolean)
const guided = resolveWalk(GUIDED, 'psyche-first')
const guidedReverse = resolveWalk(GUIDED_REVERSE, 'laboratory-first')

// R9.8 — the curated core. Ranked by evidence weight: reference count first,
// then the psyche-side node's bridge degree. The ranking is recorded here so
// "the load-bearing thirty" is a computed claim about the data rather than a
// hand-picked list, and "show all" is the same list unranked.
const bridgeDegree = {}
for (const id of bridges) {
  const e = atlasEdges.find(x => x.id === id)
  for (const n of [e.source, e.target]) bridgeDegree[n] = (bridgeDegree[n] || 0) + 1
}
const journeys = [
  { id: 'psyche', title: 'From the psyche', lead: 'Follow the narrative on the front page: each stop is the clause it came from, with its cited edge.', dir: 'psyche-first' },
  { id: 'laboratory', title: 'From the laboratory', lead: 'The way a historical reader travelled: start at the substances, arrive at the psychology.', dir: 'laboratory-first' }
]
const CORE_N = 30
const core = [...bridges].sort((x, y) => {
  const a = atlasEdges.find(e => e.id === x), b = atlasEdges.find(e => e.id === y)
  const psy = e => registerById[e.source] === 'psyche' ? e.source : e.target
  return b.refs.length - a.refs.length ||
    (bridgeDegree[psy(b)] || 0) - (bridgeDegree[psy(a)] || 0) ||
    a.id.localeCompare(b.id)
}).slice(0, CORE_N)

// ------------------------------------- family definitions, extracted ---------
// R3.3 — sourced from docs/FAMILY_DEFINITIONS.md, never paraphrased. The chip
// panel shows the document's own words; a mismatch here is a build failure, not
// a cosmetic one.
const esc = s => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))
// esc is for text; an attribute value also needs its quote mark escaped, or a
// description holding a straight quote ends early (spec-seo-minor-v1, item 4)
const escAttr = s => esc(s).replace(/"/g, '&quot;')
const inline = s => esc(s)
  .replace(/`([^`]+)`/g, '<code>$1</code>')
  .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
  .replace(/\*([^*]+)\*/g, '<em>$1</em>')
  .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>')

let families = [], famVersion = '', boundaryRules = [], famDoc = ''
// R3.6 — the external-validity figures on the families page interpolate from
// the committed receipts, never from typed literals, so the copy cannot drift
// from the record (editorial ruling, 2026-08-12: "no drift"). Missing file = no section
// rather than stale numbers.
const evPath = here('../docs/experiments/external_validity_2026-08/results.json')
const EV = existsSync(evPath) ? JSON.parse(readFileSync(evPath, 'utf8')) : null

const famPath = here('../docs/FAMILY_DEFINITIONS.md')
if (existsSync(famPath)) {
  famDoc = readFileSync(famPath, 'utf8')
  famVersion = (famDoc.match(/^# Relation families.*?(v[\d.]+)/m) || [, ''])[1]

  // the boundary-rules section, bullet by bullet
  const brSec = famDoc.split(/^## Boundary rules[^\n]*$/m)[1]
  if (brSec) {
    const body = brSec.split(/^## /m)[0]
    for (const b of body.split(/\n(?=- )/)) {
      const t = b.trim().replace(/^- /, '').replace(/\s*\n\s*/g, ' ')
      if (t) boundaryRules.push({ title: (t.match(/^\*\*([^*]+)\*\*/) || [, ''])[1].replace(/[:*]+$/, '').replace(/`/g, ''), html: inline(t) })
    }
  }

  const secs = famDoc.split(/\n(?=### )/).filter(s => /^### \d+\./.test(s))
  for (const s of secs) {
    const head = s.match(/^### (\d+)\.\s+([a-z-]+)(.*)$/m)
    if (!head) continue
    const body = s.slice(s.indexOf('\n') + 1)
    // split on the bolded labels the document uses
    const parts = body.split(/\n(?=\*\*[A-Z])/)
    const definition = parts[0].trim().replace(/\s*\n\s*/g, ' ')
    const labelled = {}
    for (const p of parts.slice(1)) {
      const m = p.match(/^\*\*([^*]+?):?\*\*\s*/)
      if (!m) continue
      labelled[m[1].replace(/:$/, '')] = p.slice(m[0].length).trim().replace(/\s*\n\s*/g, ' ')
    }
    const seedText = labelled['Seeds'] || ''
    // seeds read as `subject relation object` (CW citation) — take the first three
    const seeds = []
    for (const m of seedText.matchAll(/`([^`]+)`(?:\s*(?:\/\s*`[^`]+`\s*)*)?(?:\s*\(([^)]*§[^)]*)\))?/g)) {
      if (seeds.length >= 3) break
      if (!/\s/.test(m[1])) continue        // bare relation strings are not examples
      seeds.push({ text: m[1], cite: (m[2] || '').split(',')[0].trim() })
    }
    // The document writes its labels as **Boundary:**, **Inverse pair declared:**
    // and so on; the extraction above strips the colon when it keys them, so the
    // renderers put it back. Item 27 fixed Boundary; the finalizer extended it
    // to every label the family pages render from the document.
    const notes = Object.entries(labelled)
      .filter(([k]) => k !== 'Boundary' && k !== 'Seeds')
      .map(([k, v]) => ({ label: k, html: inline(v) }))
    families.push({
      n: Number(head[1]), id: head[2], name: head[2],
      added: (head[3].match(/\*\(([^)]+)\)\*/) || [, ''])[1],
      definition_html: inline(definition),
      boundary_html: labelled['Boundary'] ? inline(labelled['Boundary']) : '',
      seeds, seeds_html: inline(seedText), notes
    })
  }
}

// The three administrative states get their explanations from the document's own
// rule 4, so R4.3's hover text is sourced rather than invented.
// Release decision 7 for v3.0.0 (28 Nov 2026, "precise"): not every queued
// relation is an arms disagreement. Each pending record's `by` names why it is
// queued; the counts come from seed.json at every build. A reason not in this
// map is counted under "other reasons" and named as such.
const PENDING_REASON = {
  'arms-disagree': { one: 'the two model arms disagreed on its family', many: 'the two model arms disagreed on the family' },
  'calibration-flag': { one: 'a calibration run of the family gate flagged it', many: 'a calibration run of the family gate flagged them' },
  'gate-disputes-agreed': { one: 'the gate disputed the family both arms agreed on', many: 'the gate disputed a family both arms agreed on' },
  'relation-corrected': { one: 'its relation was corrected and no arm has judged it yet', many: 'their relation was corrected and no arm has judged it yet' }
}
const pendingReasonOf = (fam) => String((fam && fam.by) || '').split(' (')[0]
const pendingCounts = {}
for (const e of seed.edges) {
  const f = e.relation_family || {}
  if (f.state !== 'pending-adjudication') continue
  const k = PENDING_REASON[pendingReasonOf(f)] ? pendingReasonOf(f) : 'other'
  pendingCounts[k] = (pendingCounts[k] || 0) + 1
}
const pendingTotal = Object.values(pendingCounts).reduce((a, b) => a + b, 0)
const pendingSummary = (() => {
  const arms = pendingCounts['arms-disagree'] || 0, rest = pendingTotal - arms
  const head = `${arms} of the ${pendingTotal} queued relations are there because ${PENDING_REASON['arms-disagree'].many}.`
  if (!rest) return head
  if (pendingCounts.other) return `${head} The other ${rest} are queued for other reasons.`
  const parts = Object.keys(PENDING_REASON).filter(k => k !== 'arms-disagree' && pendingCounts[k])
    .map(k => `${PENDING_REASON[k].many} (${pendingCounts[k]})`)
  const list = parts.length > 1 ? parts.slice(0, -1).join(', ') + ', or ' + parts[parts.length - 1] : parts[0]
  return `${head} The other ${rest} are queued because ${list}.`
})()
console.log(`pending reasons: ${JSON.stringify(pendingCounts)} · ${pendingSummary}`)
const STATE_NOTE = {
  family: 'Classified: this edge was assigned a relation family, checked by the calibrated gate.',
  pending: `Pending review: a human ruling is queued. Not yet judged. ${pendingSummary}`,
  unclassified: 'No family: a well-formed relation that the vocabulary does not cover. Counted, not hidden.',
  'not-a-relation': 'Not a relation: the relation slot holds a clause. Excluded from every family denominator.',
  absent: 'The family layer has not merged into this build. No edge carries a family yet.'
}

// R3.5 — the relation-string -> family map, derived from seed.json every build
// (web/family-map.mjs). It is emitted as data and consumed by the families page;
// no hand-maintained copy of it exists anywhere.
const famMap = familyMap(seed)
console.log(`family map: ${famMap.totals.families} families over ` +
  `${famMap.totals.assigned_strings} relation strings ` +
  `(${famMap.totals.split_strings} land in more than one), ` +
  `${famMap.totals.homeless_strings} homeless strings, ` +
  `${famMap.totals.pending} pending`)

writeFileSync(here('./src/families.json'), JSON.stringify({
  version: famVersion, source: 'docs/FAMILY_DEFINITIONS.md', doc_url: './families',
  state_note: STATE_NOTE, boundary_rules: boundaryRules, families, map: famMap,
  pending_summary: pendingSummary,
  pending_reason: Object.fromEntries(Object.entries(PENDING_REASON).map(([k, v]) => [k, v.one]))
}))

// The families page: reader-facing exposition first, then the definitions
// document in full — the "full definitions" destination in R3.3. The exposition
// is kept in its own variable because the copy assertions scan it and must NOT
// scan the rendered source document (see the note above copySources).
// counts the families copy computes itself; the copy contract allows them
// (read below, where the contract's allowlist is built)
const FAM_COPY_NUMBERS = []
const famPageCopy = famVersion ? familiesPageCopy(famMap, famVersion) : ''
writeFileSync(here('./public/families.html'), renderDoc(famDoc, famPageCopy))

// ------------------------------------------------ R7 · the review queue -----
// Copied in when the assignment pass leaves one behind; otherwise an explicit
// absence the UI can explain rather than a silently empty list.
const queuePath = here('../pipeline/work/family_pending_queue.json')
let pending = { present: false, generated: new Date().toISOString().slice(0, 10), items: [] }
if (existsSync(queuePath)) {
  const q = JSON.parse(readFileSync(queuePath, 'utf8'))
  const items = Array.isArray(q) ? q : (q.items || q.queue || [])
  pending = { present: true, generated: q.generated || new Date().toISOString().slice(0, 10), source: 'pipeline/work/family_pending_queue.json', items }
}
writeFileSync(here('./src/pending.json'), JSON.stringify(pending))

// ---------------------------------------------- R10.0 · the shared chrome ---
// Breadcrumb, back control and search field are defined ONCE, here, and used by
// the app and by every generated page. R10.6 wants the breadcrumb in the same
// place on every route; the only way that stays true is for there to be a single
// rule set.
const chromeBlock = () => `
.page-bar {
  position: sticky; top: 0; z-index: 50;
  display: flex; align-items: center; gap: 0.9rem;
  height: 3rem; max-width: var(--page-max); margin-inline: auto; padding: 0 var(--page-gutter);
  background: var(--surface); border-bottom: 1px solid var(--hairline);
}
.page-bar .back {
  font: 0.62rem var(--mono); letter-spacing: 0.05em; text-transform: none;
  color: var(--ink-faint); background: none; border: 0; padding: 0;
  cursor: pointer; text-decoration: none; white-space: nowrap;
}
.page-bar .back:hover, .page-bar .back:focus-visible { color: var(--gold); outline: none; }
.page-bar .where {
  font: 0.62rem var(--mono); letter-spacing: 0.05em; text-transform: none;
  color: var(--gold-dim); white-space: nowrap;
}
.page-bar .spacer { margin-left: auto; }
/* Item 18 / V2-R13, reversed by editorial ruling 2026-08-14 — the content
   column. Two kinds and no more: PROSE for pages that are read, RECORDS for
   surfaces that carry rows and tables. Both CENTER in the viewport at their own
   max-width, with identical centering math on every page, so the column's
   centre is the viewport's centre on every surface and switching pages never
   moves it. The first attempt anchored both kinds to the header's left gutter;
   that made the releases page read as hard left against the rest of the site,
   and centred is the look this site has. */
/* Item 26 — .page-main IS the container: capped at --page-max and centred as a
   block, which is the only centring on the site outside the landing hero. Its
   padding is the gutter, so the one left edge is measured from the container's
   left rather than the viewport's, and below --page-max the container binds to
   the viewport and every number is what it was before the cap existed. */
.page-main {
  max-width: var(--page-max); margin-inline: auto;
  padding: 1.6rem var(--page-gutter) 5rem;
}
/* Item 22 — the scrollbar gutter is always reserved, on the document and on the
   panel layer alike, so a centred column does not shift by the scrollbar's
   width when a reader crosses from a page to an in-app view. */
html { scrollbar-gutter: stable; }
#mode-panel { scrollbar-gutter: stable; }
.page-main.prose > *, .method-page > * { max-width: 46rem; }
.page-main.records > *, #mode-panel .page > * { max-width: 64rem; }
#mode-panel .page { max-width: var(--page-max); margin-inline: auto; padding: 1.6rem var(--page-gutter) 5rem; }
#mode-panel .page.method-page > * { max-width: 46rem; }

/* Item 15 (editorial ruling, 2026-08-13) — the title band, defined once. A page
   announces itself the same way everywhere: a quiet eyebrow naming the KIND of
   surface, the title at h1, and an optional one-line subtitle under it. Before
   this the breadcrumb was rendering at body size in ink — the .page-bar rule
   that used to style it went away with the bar — so on a page with no eyebrow
   it read as a second title. */
.site-header .where {
  font: 0.62rem var(--mono); letter-spacing: 0.05em; color: var(--gold-dim);
  white-space: nowrap; text-transform: none;
}
.site-header .where a { color: var(--gold-dim); text-decoration: none; }
.site-header .where a:hover { color: var(--gold); }
.eyebrow, .titleband .eyebrow {
  font: 0.6rem/1 var(--mono); letter-spacing: 0.26em; text-transform: uppercase;
  color: var(--gold-dim); margin: 0 0 0.35rem;
}
.sub, .titleband .sub {
  font-size: 0.95rem; line-height: 1.6; color: var(--ink-faint);
  margin-bottom: 1.2rem;
}
/* every paragraph that is read, at one measure, from the chrome — a page may
   not set its own */
p, .intro, .sub, .lede2, .note { max-width: var(--measure); }
/* Item 22 — the band's geometry, fixed and defined once. Its top is the content
   column's padding-top and nothing else: no element inside it carries a margin
   of its own, so a page that leaves a browser default on its h1 (the families
   document did, 21px of UA margin-top) cannot push the title down. The gap
   between eyebrow and title is one number, here. */
/* Item 23, then item 24 — the band is decoupled from the column kind, and since
   item 24 that needs no centring trick: every column starts at the same gutter,
   so the band starts there too. It keeps the readable cap on its right. No
   kind-scoped selector goes anywhere near it. */
.titleband { width: min(46rem, 100%); margin: 0 0 1rem; }
.titleband > :first-child { margin-top: 0; }
.titleband .eyebrow { margin: 0 0 0.35rem; }
.titleband h1 { margin: 0; }
.titleband .sub { margin: 0.5rem 0 0; }
/* The band's two selectors carry a class more than a view's own paragraph rule,
   so a view that styles its paragraphs cannot repaint the band by accident —
   which is exactly what the method view was doing to its eyebrow. */

/* Item 15 — page-level search and filter inputs sit at the right of the second
   row, on every surface that has one. The cluster is the mechanism: anything in
   it is pushed right together, so a page cannot half-do it. */
.site-header .hdr-tools { margin-left: auto; display: flex; align-items: center; gap: 0.9rem; }
.site-header .hrow-2 .spacer { margin-left: auto; }
/* the tallest thing the reserved row can carry, sized so the row's height is a
   constant rather than a function of what a surface happens to put in it */
.site-header .std-search { width: min(320px, 34vw); height: 2rem; padding: 0 0.9rem; }
/* Item 21 — a PAGE-LOCAL filter is not header furniture: it sits with the facets
   it belongs to and takes the same input styling, so the filtering system reads
   as one control family in one place. */
.facet-filter { width: min(28rem, 100%); }

/* Item 14 (editorial ruling, 2026-08-13) — one heading scale for the whole
   site. The face, the size step and the colour of a heading level are the same
   on a generated page and in an in-app view; only margins stay with the page
   that sets them. Before this the same level was 1.25rem gold on a batch page,
   1.3rem ink on the ledger, 1.35rem gold on a family page and 1.7rem ink in the
   method view, which read as four different sites. Bare element selectors, so
   any component that genuinely needs its own treatment can still say so with a
   class and win on specificity. */
h1 {
  font-family: var(--display); font-size: 2rem; font-weight: 500;
  color: var(--ink); letter-spacing: -0.01em; line-height: 1.16;
}
h2 {
  font-family: var(--display); font-size: 1.35rem; font-weight: 500;
  color: var(--gold); letter-spacing: -0.005em;
}
h3 { font-family: var(--display); font-size: 1.1rem; font-weight: 500; color: var(--ink); }
h4 {
  font: 0.6rem var(--mono); letter-spacing: 0.16em; text-transform: uppercase;
  color: var(--gold-dim); font-weight: 400;
}

/* V2-R11 — the site header. One structure and one geometry everywhere: a
   fixed-width brand block, then the menu. Nothing whose width varies with the
   page may sit before the menu, so it lands on the same pixel whichever page
   you arrive on; the breadcrumb, the version chip and the app's controls go on
   the second row. Sticky, so it stays put while a long page scrolls. */
.site-header {
  position: sticky; top: 0; z-index: 60;
  background: var(--ground); border-bottom: 1px solid var(--hairline);
}
.site-header .hrow {
  display: flex; align-items: center; gap: 1rem;
  max-width: var(--page-max); margin-inline: auto; padding: 0 var(--page-gutter);
}
.site-header .hrow-1 { height: 3rem; }
/* Item 22 — the second row is RESERVED: a constant height whether it carries a
   breadcrumb, the tools cluster, both or neither. The header's bottom edge is
   therefore at the same y on every surface, which is what the title band's
   offset is measured from. Nothing in the row is taller than this, so the row
   is exactly this height on desktop; on narrow screens it wraps and grows, as
   the rest of the header does. */
.site-header .hrow-2 { height: 2.9rem; padding-bottom: 0; gap: 0.9rem; flex-wrap: wrap; }${HEADER_ONE_ROW ? `
/* the one-row header: the switch sits at the end of the top row */
.site-header .hrow-1 .themetoggle { margin-left: auto; flex: 0 0 auto; }
.site-header .hrow-1 .hdr-tools { margin-left: auto; }
.site-header .hrow-1 .hdr-tools + .themetoggle { margin-left: .4rem; }` : ''}
.site-header .brand {
  flex: 0 0 11.5rem; font-family: var(--display); font-size: 1.05rem; font-weight: 500;
  color: var(--ink); text-decoration: none; white-space: nowrap; letter-spacing: 0.005em;
}
.site-header .brand h1 { font: inherit; margin: 0; }
.site-header .hdr-right { margin-left: auto; display: flex; align-items: center; gap: 0.9rem; }
/* The app's header is the same structure. style.css keeps #topbar fixed rather
   than sticky — the atlas body does not scroll, so fixed and sticky look the
   same there — and its id outranks this class, which is why only the box model
   is restated here. */
#topbar.site-header { display: block; height: auto; padding: 0; }
@media (max-width: 760px) {
  /* one override of the one token, and the whole site's left edge follows */
  :root { --page-gutter: 1rem; }
  /* the reserved row wraps and grows on a phone, like the rest of the header */
  .site-header .hrow-2 { height: auto; min-height: 2.4rem; padding-bottom: 0.4rem; }
  .site-header .brand { flex: 0 0 auto; }
  .site-header .hrow { gap: 0.6rem; }
  .site-header .hrow-1 { height: auto; padding-top: 0.45rem; flex-wrap: wrap; }${HEADER_ONE_ROW ? `
  /* the one-row header on a phone: brand and switch share the first line, the
     menu takes the whole second line */
  .site-header .hrow-1 .themetoggle { order: 1; }
  .site-header .hrow-1 .topmenu { order: 2; flex: 1 0 100%; padding-bottom: .35rem; }
  /* eight entries outrun a 375px line (interim build, 2026-11-11); the reader
     menu's one group has no label to orphan, so its items may wrap */
  .site-header .hrow-1 .topmenu .mgrp { flex-wrap: wrap; row-gap: .15rem; }` : ''}
}
/* V2-R10 — the site menu. One definition, used by the app's header, by every
   generated page's header, and by the pages the python generator writes. */
.topmenu { display: flex; flex-wrap: wrap; align-items: baseline; gap: 0.15rem 0.8rem; }
/* a group wraps as a unit, so its label can never be orphaned from its items */
.topmenu .mgrp { display: inline-flex; align-items: baseline; gap: 0.55rem; }
.topmenu .mgroup {
  font: 0.5rem var(--mono); letter-spacing: 0.18em; text-transform: uppercase;
  color: var(--ink-dim);
}
.topmenu a {
  font: 0.62rem var(--mono); letter-spacing: 0.05em; color: var(--ink-faint);
  text-decoration: none; white-space: nowrap; padding: 0.1rem 0;
}
.topmenu a:hover, .topmenu a:focus-visible { color: var(--gold); outline: none; }
.topmenu a[aria-current="page"] { color: var(--gold); }
.std-search {
  width: min(340px, 38vw);
  background: var(--surface); border: 1px solid var(--hairline); border-radius: 999px;
  padding: 0.5rem 0.9rem; color: var(--ink); font-family: var(--serif); font-size: 0.9rem; outline: none;
}
.std-search:focus { border-color: var(--gold-dim); }
.themetoggle {
  margin-left: auto; background: none; border: 1px solid var(--hairline); border-radius: 999px;
  color: var(--ink-faint); font-size: .72rem; line-height: 1; padding: .22rem .6rem; cursor: pointer;
}
.themetoggle:hover, .themetoggle:focus-visible { color: var(--gold); border-color: var(--gold-dim); outline: none; }
.themetoggle::before { content: "\\2600\\FE0E day"; font-family: var(--mono); letter-spacing: .05em; }
[data-theme="day"] .themetoggle::before { content: "\\263E\\FE0E night"; }
.hdr-tools + .themetoggle { margin-left: 0.4rem; }
`

// ------------------------------------------------- R5.5 · the works bar -----
// One segment per volume, sized and lit by that volume's REFERENCE count. The
// bar is a data statement before it is a control: it shows where the evidence
// is deep and where it is thin. Counts are computed here so the strip never
// recomputes them at runtime.
const VOL_LABEL = {
  '5': 'Symbols of Transformation', '6': 'Psychological Types', '7': 'Two Essays on Analytical Psychology',
  '8': 'Structure & Dynamics of the Psyche',
  '9i': 'Archetypes & the Collective Unconscious', '9ii': 'Aion',
  '11': 'Psychology & Religion', '12': 'Psychology & Alchemy',
  '13': 'Alchemical Studies', '14': 'Mysterium Coniunctionis',
  '16': 'Practice of Psychotherapy'
}
const volRefs = {}, volEdges = {}
for (const e of atlasEdges) {
  for (const r of e.refs) volRefs[String(r.volume)] = (volRefs[String(r.volume)] || 0) + 1
  for (const v of e.volumes) volEdges[v] = (volEdges[v] || 0) + 1
}
// V2-R8 — collection order, through the one comparator (web/query-semantics.mjs).
const volumes = Object.keys(volRefs).sort(byVolume)
  .map(v => ({ volume: v, label: VOL_LABEL[v] || '', references: volRefs[v], edges: volEdges[v] || 0 }))

// The voice facet (claim_type) joins the chip row; its values come from the data.
const voices = {}
for (const e of atlasEdges) for (const r of e.refs) if (r.claim_type) voices[r.claim_type] = (voices[r.claim_type] || 0) + 1

// ------------------------------------------------------------- atlas.json ---
const refCount = seed.edges.reduce((a, e) => a + (e.references || []).length, 0)
const meta = {
  version: 'v3.0.1',   // the release label; between releases the ceremony leaves it on the last tag
  built: new Date().toISOString().slice(0, 10),
  // spec-orientation-v1, item 3: the forty most connected concepts by relation
  // count, named here so the atlas's "core" control is a build-time set
  core: (() => {
    const deg = {}
    for (const e of seed.edges) { deg[e.subject] = (deg[e.subject] || 0) + 1; deg[e.object] = (deg[e.object] || 0) + 1 }
    return Object.entries(deg).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 40).map(([id]) => id)
  })(),
  counts: { nodes: atlasNodes.length, edges: atlasEdges.length, references: refCount },
  // The frozen published release the paper describes. A constant because the tag
  // is frozen; the live counts above are read from the graph on every build.
  frozen: { version: 'v1.3.0', nodes: 248, edges: 669, references: 699, url: '/v1.3/' },
  familyLayer: { present: familyLayerPresent, version: famVersion, states: famStates, families: families.length },
  normalized: atlasEdges.filter(e => e.relation_normalized).length,
  bridgeMode, volumes, voices,
  layers: Object.fromEntries(['spine', 'amplification', 'bridge', 'structural']
    .map(l => [l, atlasEdges.filter(e => e.layer === l).length]))
}
writeFileSync(here('./src/atlas.json'), JSON.stringify({
  meta, nodes: atlasNodes, edges: atlasEdges, clusters, pages,
  concordance: { bridges, core, guided, guidedReverse, journeys, mix, bridgeDegree, registers: { psyche: 'The Psyche', laboratory: 'The Laboratory' } }
}))

emitPublicDataset(seed, meta)
console.log(`atlas: ${atlasNodes.length} nodes, ${atlasEdges.length} edges, ${refCount} references, ${clusters.length} regions`)
console.log('regions:', clusters.map(c => `${c.label} (${c.size})`).join(' · '))
console.log(`families: ${families.length} extracted (${famVersion || 'no version'}), ${boundaryRules.length} boundary rules`)
console.log(`family layer on edges: ${familyLayerPresent ? JSON.stringify(famStates) : 'ABSENT — no edge carries relation_family'}`)
console.log(`normalized relations: ${meta.normalized} · concordance bridges: ${bridges.length} (${bridgeMode}), core ${core.length} · walks: psyche ${guided.length}/${GUIDED.length}, laboratory ${guidedReverse.length}/${GUIDED_REVERSE.length}`)
console.log(`review queue: ${pending.present ? pending.items.length + ' items' : 'absent'}`)
console.log('works bar:', volumes.map(v => `CW ${v.volume} ${v.references}`).join(' · '))

// ---------------------------------------------------------------------------
// A small markdown renderer, sufficient for FAMILY_DEFINITIONS.md: headings,
// paragraphs, lists, tables and inline emphasis. Deliberately not a dependency.
function renderMarkdown(md) {
  const out = []
  const lines = md.split('\n')
  let i = 0, list = null
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null } }
  while (i < lines.length) {
    const l = lines[i]
    if (/^\s*$/.test(l)) { closeList(); i++; continue }
    const h = l.match(/^(#{1,6})\s+(.*)$/)
    if (h) { closeList(); out.push(`<h${h[1].length}>${inline(h[2])}</h${h[1].length}>`); i++; continue }
    if (/^\|/.test(l) && /^\|[\s:|-]+\|?\s*$/.test(lines[i + 1] || '')) {
      closeList()
      const cells = r => r.replace(/^\||\|$/g, '').split('|').map(c => inline(c.trim()))
      out.push('<div class="tw"><table><thead><tr>' + cells(l).map(c => `<th>${c}</th>`).join('') + '</tr></thead><tbody>')
      i += 2
      while (i < lines.length && /^\|/.test(lines[i])) { out.push('<tr>' + cells(lines[i]).map(c => `<td>${c}</td>`).join('') + '</tr>'); i++ }
      out.push('</tbody></table></div>'); continue
    }
    const li = l.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/)
    if (li) {
      const want = /^\d/.test(li[2]) ? 'ol' : 'ul'
      if (list !== want) { closeList(); out.push(`<${want}>`); list = want }
      let text = li[3]
      while (i + 1 < lines.length && /^\s{2,}\S/.test(lines[i + 1]) && !/^\s*([-*]|\d+\.)\s/.test(lines[i + 1])) { text += ' ' + lines[++i].trim() }
      out.push(`<li>${inline(text)}</li>`); i++; continue
    }
    closeList()
    let para = l
    while (i + 1 < lines.length && !/^\s*$/.test(lines[i + 1]) && !/^(#{1,6}\s|\||\s*([-*]|\d+\.)\s)/.test(lines[i + 1])) para += ' ' + lines[++i].trim()
    out.push(`<p>${inline(para)}</p>`); i++
  }
  closeList()
  return out.join('\n')
}

// ------------------------------------------- the families page · the copy ---
// BACKLOG item 3 and its anti-overclaim checklist bind every sentence below.
// Six things this page may not do, each paired with what it does instead:
//   · never "verified families" — a family is ASSIGNED; "verified" belongs to
//     the quote and its paragraph, and the page says so in as many words
//   · never "the gate catches errors" flat — it catches the classes we plant;
//     the figures are version-bound and live in the calibration records, not in
//     this copy, so they cannot go stale here
//   · never any implication of scholarly consensus — the page states that the
//     families are ours, internally calibrated and externally unvalidated
//   · never a tidy total — no-family, text-undecided, the pending queue and the
//     homeless strings are shown with real counts beside the assigned ones
//   · never "families reveal the structure of Jung's thought" — they record how
//     WE sorted relations he wrote
//   · agreement is not correctness, said where agreement is described
// Every number on the page comes from the derived map; the copy assertion at the
// foot of this file scans the rendered result and fails the build on a literal
// that atlas.json meta and the map cannot account for.
function familiesPageCopy(map, version) {
  const t = map.totals
  const num = n => `<strong>${n}</strong>`
  const stringList = (rows) => rows.map(r =>
    `<span class="sstr"><code>${esc(r.string)}</code><i>${r.edges}</i></span>`).join('')

  // V2-R2 — each family name links to its own page, where the definition is
  // quoted in full beside the family's live counts and its queued items.
  const famBlocks = map.families.map(f => `<section class="fam">
  <h3><a href="/family-${esc(f.family)}">${esc(f.family)}</a> <em>${f.edges}</em></h3>
  <div class="strs">${stringList(f.strings)}</div>
</section>`).join('\n')
  const empty = families.map(f => f.id).filter(id => !map.families.some(f => f.family === id))

  const provRows = map.provenance.map(p =>
    `<tr><td>${esc(p.kind)}</td><td>${p.edges}</td></tr>`).join('')

  // X1 of the prose review (2026-11-11): the one full statement of how a
  // family is assigned. The calibrated gate audited only part of the
  // assignments (its v0.7.1 re-audit), so the count is read from the records.
  const gateAudited = seed.edges.filter(e => e.relation_family && /SUPPORTED/.test(String(e.relation_family.audit || ''))).length
  const settled = t.assigned + t.no_family + t.text_undecided
  FAM_COPY_NUMBERS.push(gateAudited, settled)

  return `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1>Families</h1>
<p class="sub">Which relation strings fall in which family, and the document that defines the families.</p></div>

<p>A family is a classification assigned to a relation whose quote and paragraph a model has already checked. The <a href="/ontology">design page</a> explains why the layer exists, and the <a href="/method">method page</a> covers the checks.</p>
<p>Two models classify each relation blind, each reading the definitions document and neither seeing the other's answer. Where they name the same family, the assignment stands, and a person rules where the two differ. ${num(gateAudited)} of the assignments also carry a supporting audit by the calibrated family gate.</p>

<h2>Where the layer stands</h2>
<div class="tw"><table>
<thead><tr><th>State</th><th>Relations</th><th>What it means</th></tr></thead>
<tbody>
<tr><td>assigned</td><td>${t.assigned}</td><td>both arms named the same family, or a person ruled</td></tr>
<tr><td>pending a ruling</td><td>${t.pending}</td><td>the arms disagreed, or a check disputed their agreement; queued for a ruling</td></tr>
<tr><td>no family</td><td>${t.no_family}</td><td>well-formed relation, our vocabulary does not cover it</td></tr>
<tr><td>text undecided</td><td>${t.text_undecided}</td><td>the source sentence hedges between two families</td></tr>
</tbody></table></div>
<p>The ${num(settled)} settled records are the assigned relations plus those with no family or an undecided text. How each was reached:</p>
<div class="tw"><table><thead><tr><th>Arrived at by</th><th>Relations</th></tr></thead><tbody>${provRows}</tbody></table></div>

<h2>The map: which relation strings land in which family</h2>
<p>Each family with the relation strings assigned to it, rebuilt from the graph at every build. ${num(t.families)} families over the ${num(t.assigned_strings)} relation strings that carry at least one assigned relation; the number beside each string is how many relations carry it. ${num(t.split_strings)} of those strings appear under more than one family: a family is assigned to an edge in its paragraph, never to a string in the abstract. <code>is</code> alone spans identity, classification and position.</p>
${famBlocks}
${empty.length ? `<p>${empty.map(id => `<a href="/family-${esc(id)}">${esc(id)}</a>`).join(', ')} ${empty.length === 1 ? 'is a family in the ruleset that currently holds no assigned relation' : 'are families in the ruleset that currently hold no assigned relation'}, so ${empty.length === 1 ? 'it has' : 'they have'} no block above. ${empty.length === 1 ? 'The page is' : 'The pages are'} kept, and ${empty.length === 1 ? 'reports' : 'report'} the count as zero: a family emptied by a reclassification is a finding, and dropping the page would hide the finding.</p>` : ''}

<h2>What fits nowhere</h2>
<p>${num(t.homeless_strings)} relation strings carry a relation that is well formed and that no family covers. They are counted here and left unassigned:</p>
<div class="strs homeless">${stringList(map.homeless)}</div>
${map.text_undecided.length ? `<p>And the strings where Jung's sentence itself hedges between two families:</p>
<div class="strs homeless">${stringList(map.text_undecided)}</div>` : ''}

<p>The boundary rules are in the definitions document below.</p>
${EV ? `<p class="meta">We checked a sample of the assignments once against outside scholarship. <a href="/ontology#checked">The result is on the design page.</a></p>
` : ''}`
}

function renderDoc(md, frontCopy) {
  const version = famVersion
  // F1 of the prose review (2026-11-11): the reader is told where the page's
  // own copy ends and the definitions document begins, at that boundary, and
  // the document sits in a closed fold. Its counts date from its drafting.
  const out = [frontCopy || '', '<hr>',
    `<p class="docnote">Everything from here down is the definitions document at ${esc(version)}, shown as written. Counts inside it date from its drafting; the live counts are in the tables above.</p>`,
    `<details class="docfold"><summary>The definitions document, ${esc(version)}</summary>`,
    renderMarkdown(md), '</details>']
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="canonical" href="https://symbolicworld.observer/families">
<meta name="description" content="The relation families of The Symbolic World, a knowledge graph of Jung&#39;s Collected Works: the definitions document in full, the map of relation strings to families, and how each settled record was arrived at.">
<title>Relation families ${esc(version)} · The Symbolic World</title>
<link rel="stylesheet" href="./chrome.css">
${THEME_SNIPPET}
${ICON_HEAD}
<style>
/* Page-specific only. Palette and chrome come from chrome.css (R10.0). */
* { box-sizing: border-box; }
body { line-height: 1.62; }
/* the shared scale sets face, size and colour (chrome.css) */
h1 { margin-bottom: .4rem; }
h2 { margin: 2.6rem 0 .6rem; }
h3 { margin: 1.8rem 0 .4rem; }
p, li { margin-bottom: .7rem; font-size: 1rem; }
ul, ol { padding-left: 1.3rem; margin-bottom: .7rem; }
code { font: .86em var(--mono); color: var(--gold); background: rgba(212, 175, 55, .07); padding: .05em .3em; border-radius: 3px; }
.tw { overflow-x: auto; margin: .8rem 0 1.2rem; }
table { border-collapse: collapse; width: 100%; font-size: .88rem; }
th, td { border: 1px solid var(--hairline); padding: .5rem .7rem; text-align: left; vertical-align: top; }
th { color: var(--gold); font-weight: 500; background: var(--panel); }
.gen { font: .68rem var(--mono); color: var(--ink-faint); margin-top: 3rem; border-top: 1px solid var(--hairline); padding-top: .8rem; }
hr { border: 0; border-top: 1px solid var(--hairline); margin: 3rem 0 2rem; }
.fam { margin: 1.1rem 0; }
.fam h3 { margin: 0 0 .35rem; color: var(--ink); }
.fam h3 em { font-style: normal; font: .7rem var(--mono); color: var(--gold-dim); margin-left: .5rem; letter-spacing: 0; }
.strs { display: flex; flex-wrap: wrap; gap: .3rem .4rem; margin-bottom: .8rem; }
.sstr { display: inline-flex; align-items: baseline; gap: .3rem; border: 1px solid var(--hairline);
  border-radius: 3px; padding: .1rem .35rem; background: var(--panel); }
.sstr code { background: none; padding: 0; font-size: .78rem; }
.sstr i { font: .64rem var(--mono); font-style: normal; color: var(--ink-dim); }
.homeless .sstr { border-color: var(--b-amber); }
.worked li { border-left: 2px solid var(--hairline); padding-left: .8rem; margin-bottom: 1rem; }
.docnote { border-left: 2px solid var(--b-amber); padding-left: .8rem; color: var(--ink-faint); font-size: .92rem; }
.docfold table { display: block; overflow-x: auto; }
.docfold code { overflow-wrap: anywhere; }
.docfold > summary { cursor: pointer; font-family: var(--display); font-size: 1.15rem; color: var(--gold); margin: .4rem 0 1rem; }
</style></head>
<body>
${siteHeader('/families', 'Relation families')}
<main class="page-main prose">
${out.join('\n')}
</main></body></html>`
}

// Three emissions, one table. The app imports tokens.css from style.css; the
// generated pages link chrome.css; the Python ledger generator reads tokens.json.
writeFileSync(here('./src/tokens.css'), `/* GENERATED by build-atlas.mjs from TOKENS — do not edit. */\n${rootBlock()}${chromeBlock()}`)
writeFileSync(here('./public/chrome.css'), `/* GENERATED by build-atlas.mjs from TOKENS — do not edit. */\n${rootBlock()}${chromeBlock()}
body { background: var(--ground); color: var(--ink); font-family: var(--serif); margin: 0; }
a { color: var(--gold); }
.page-body { max-width: 900px; margin: 0 auto; padding: 1.4rem clamp(1rem, 4vw, 2.5rem) 4rem; }
`)
writeFileSync(here('./src/tokens.json'), JSON.stringify(TOKENS, null, 1))

// V2-R11 / item 12 — the header as a template, for the app. The in-app routes
// render inside #mode-panel, which covers the topbar, so before this they showed
// a different bar of their own: the menu was not merely unpinned there, it was
// not on screen. main.js now renders THIS fragment, which is the same one the
// generated pages carry, so there is one header in the project rather than one
// per surface. {{BRAND_HREF}} differs because a full page load is wrong inside
// the app; {{ROW2}} is whatever that surface puts on the second row.
writeFileSync(here('./src/chrome.json'), JSON.stringify({
  _about: 'GENERATED by build-atlas.mjs. The site header, as a template. Consumed by web/src/main.js; the same structure the generated pages carry.',
  header: HEADER_ONE_ROW ? `<header class="site-header">
<div class="hrow hrow-1"><a class="brand" href="{{BRAND_HREF}}">The Symbolic World</a>${topMenu('')}{{TOOLS}}${THEME_BUTTON}</div>
</header>` : `<header class="site-header">
<div class="hrow hrow-1"><a class="brand" href="{{BRAND_HREF}}">The Symbolic World</a>${topMenu('')}</div>
<div class="hrow hrow-2">{{ROW2}}${THEME_BUTTON}</div>
</header>`,
  menu: MENU
}))
{
  // the two hand-kept pages, the app's static header and /disputes, carry the
  // same menu, rewritten from MENU so they cannot drift; a file is written only
  // when its menu changed
  for (const [rel, current] of [['./atlas.html', ATLAS_HREF], ['./public/disputes.html', '/disputes']]) {
    const path = here(rel)
    const page = readFileSync(path, 'utf8')
    // with the one-row header, /disputes takes the whole generated header; the
    // app keeps its own header, whose menu alone is rewritten
    const synced = HEADER_ONE_ROW && rel === './public/disputes.html'
      ? page.replace(/<header class="site-header">[\s\S]*?<\/header>/, siteHeader(current, '').trim())
      : page.replace(/<nav class="topmenu">[\s\S]*?<\/nav>/, topMenu(current))
    if (synced !== page) { writeFileSync(path, synced); console.log(`menu: web/${rel.slice(2)} rewritten from MENU`) }
  }
}


// ------------------------------------------------------ #/method · the page ---
// docs/METHOD_COPY.md is authored by the Fable session and wired VERBATIM: this
// build substitutes {{tokens}}, renders the two figures and converts markdown.
// It never edits prose. Bare numbers in the copy are frozen measured results,
// registered in the copy assertion's method-constants allowlist below with the
// sources the document itself records.
// The family-gate calibration records, read before the method page because its
// copy binds the record in force (2026-11-11); the releases page reads them too.
const calibRecords = []
const calibDir = here('../pipeline/family_calibration/records')
try {
  for (const f of readdirSync(calibDir)) {
    if (!f.endsWith('.json')) continue
    const rec = JSON.parse(readFileSync(new URL(`../pipeline/family_calibration/records/${f}`, import.meta.url), 'utf8'))
    calibRecords.push({ file: `pipeline/family_calibration/records/${f}`, ...rec })
  }
} catch { /* no records directory — handled below */ }
const bindingCalib = calibRecords
  .filter(r => r.definitions_version === famVersion && r.verdict === 'PASS')
  .sort((a, b) => String(a.planted_at || a.file).localeCompare(String(b.planted_at || b.file)))
  .pop()
// The method page reports the family gate pooled over every calibration run at
// the binding ruleset, PASS and FAIL alike (v2.4.1, method correction A; the
// "Best of N" rule in docs/GLOSSARY.md: report the pooled rate, not the best
// run). The releases pin above still names the PASS record. A Wilson 95%
// interval goes with the pooled sensitivity. The build refuses if the runs did
// not plant the same number of errors, since the copy says each run planted the
// same count.
const poolRuns = calibRecords.filter(r => r.definitions_version === famVersion)
const pooledCalib = poolRuns.length ? (() => {
  const perRun = [...new Set(poolRuns.map(r => r.sensitivity.of))]
  if (perRun.length !== 1) {
    console.error(`METHOD PAGE: the ${famVersion} calibration runs planted different error counts (${perRun.join(', ')}); ` +
      `the copy says each run planted the same number, so the build refuses.`)
    process.exit(1)
  }
  const caught = poolRuns.reduce((n, r) => n + r.sensitivity.caught, 0)
  const planted = poolRuns.reduce((n, r) => n + r.sensitivity.of, 0)
  const z = 1.959963984540054, p = caught / planted, d = 1 + z * z / planted
  const centre = (p + z * z / (2 * planted)) / d
  const half = z * Math.sqrt(p * (1 - p) / planted + z * z / (4 * planted * planted)) / d
  return {
    runs: poolRuns.length, failed: poolRuns.filter(r => r.verdict !== 'PASS').length, planted_per_run: perRun[0],
    caught, planted,
    clean: poolRuns.reduce((n, r) => n + r.specificity.clean_left_alone, 0),
    clean_of: poolRuns.reduce((n, r) => n + r.specificity.of, 0),
    caught_pct: (100 * p).toFixed(1), caught_lo: (100 * (centre - half)).toFixed(1), caught_hi: (100 * (centre + half)).toFixed(1)
  }
})() : null
// The auditor's findings and how adjudication settled them (v2.4.1, method
// correction C), bound in v3.0.0 to tools/findings/ablation.py's recorded
// output, expected_ablation_v2.4.0.json, which tests/test_ablation.py holds
// equal to a fresh run of the script. Outcome classes: dropped-* is upheld and
// dropped, kept-*-corrected is upheld as a correction, kept-finding-overruled
// is overruled, deferred is deferred. The build refuses an outcome it cannot
// place, since the copy would then leave it out. docs/METHOD_CLAIMS.json maps
// each token to its output key.
const ABLATION_OUTPUT = here('../tools/findings/expected_ablation_v2.4.0.json')
const auditAdj = (() => {
  if (!existsSync(ABLATION_OUTPUT)) {
    console.error(`METHOD PAGE: ${ABLATION_OUTPUT} is missing; step 4 of the copy states its figures, so the build refuses.`)
    process.exit(1)
  }
  const abl = JSON.parse(readFileSync(ABLATION_OUTPUT, 'utf8'))
  const o = abl.overall.adjudication_outcomes
  const cls = k => k.startsWith('dropped-') ? 'dropped' : /^kept-.*-corrected$/.test(k) ? 'corrected'
    : k === 'kept-finding-overruled' ? 'overruled' : k === 'deferred' ? 'deferred' : null
  const unplaced = Object.keys(o).filter(k => !cls(k))
  if (unplaced.length) {
    console.error(`METHOD PAGE: adjudication outcome(s) ${unplaced.join(', ')} in ${ABLATION_OUTPUT} fit none of the copy's four classes; the build refuses.`)
    process.exit(1)
  }
  const sum = c => Object.entries(o).filter(([k]) => cls(k) === c).reduce((n, [, v]) => n + v, 0)
  return {
    audit_windows: abl.overall.windows,
    audit_adj_windows: abl.windows.filter(w => w.adjudication_outcomes && Object.keys(w.adjudication_outcomes).length).length,
    audit_findings: Object.values(o).reduce((n, v) => n + v, 0),
    audit_dropped: sum('dropped'), audit_corrected: sum('corrected'),
    audit_overruled: sum('overruled'), audit_deferred: sum('deferred')
  }
})()
const methodPath = here('../docs/METHOD_COPY.md')
let methodHTML = '', methodTokens = {}
if (existsSync(methodPath)) {
  const raw = readFileSync(methodPath, 'utf8')
  const body = raw.slice(raw.indexOf('\n---\n') + 5)   // drop the authoring front-matter

  // {{all_proposed}} / {{all_merged}} / {{windows_counted}} sum every merged
  // batch in pipeline/state.json whose result records both counts, so the next
  // window updates them without a code change. They replaced the newest
  // window's pair (interim build, 2026-11-11): a window where nothing was
  // removed made "the checks remove real material" read as 59 became 59.
  const st = JSON.parse(readFileSync(here('../pipeline/state.json'), 'utf8'))
  const merged = st.batches.filter(b => String(b.status || '').startsWith('merged'))
  const counted = merged.map(b => {
    const res = String(b.result || '')
    const p = res.match(/Mined\s+\d+\s*candidates?\/(\d+)\s*refs/i)
    const m = res.match(/\+(\d+)\s*refs/i)
    return p && m ? [Number(p[1]), Number(m[1])] : null
  }).filter(Boolean)
  const allProposed = counted.reduce((n, [p]) => n + p, 0)
  const allMerged = counted.reduce((n, [, m]) => n + m, 0)
  if (!counted.length || allMerged >= allProposed) {
    console.error(`METHOD PAGE: cannot derive all_proposed/all_merged from pipeline/state.json ` +
      `(${counted.length} windows, ${allProposed} proposed, ${allMerged} merged). ` +
      `The copy states them as measured facts, so the build refuses rather than print a wrong pair.`)
    process.exit(1)
  }
  const validations = JSON.parse(readFileSync(here('./public/validations.json'), 'utf8')).validations || []

  const xvStamped = atlasEdges.reduce((n, e) => n + e.refs.filter(r => r.crossvendor_checked).length, 0)
  methodTokens = {
    nodes: meta.counts.nodes, edges: meta.counts.edges, refs: meta.counts.references,
    xv_stamped: xvStamped,
    xv_pct: Math.round(100 * xvStamped / meta.counts.references),
    all_proposed: allProposed, all_merged: allMerged, windows_counted: counted.length,
    // a validation counts while its claim is in the graph (one was dropped by a later ruling, 2026-11-26)
    human_chips: validations.filter(v => seed.edges.some(e => `${e.subject}|${e.relation}|${e.object}` === v.key && (e.references || []).some(r => String(r.volume) === String(v.volume) && String(r.paragraph) === String(v.paragraph)))).length,
    // item 34 — the dispute count is derived from the same file the disputes
    // page reads, so the two surfaces cannot disagree again
    disputes: JSON.parse(readFileSync(here('./public/disputes.json'), 'utf8')).disputes.length,
    ev_works: EV ? EV.works_consulted : 0, ev_agrees: EV ? EV.agrees : 0,
    ev_treated: EV ? EV.treated : 0,
    ev_disagrees: EV ? EV.disagrees : 0, ev_split: EV ? EV.scholars_split : 0,
    families: families.length,
    queue: pending.items ? pending.items.length : 0,
    // citations with no audit stamp (2026-11-11: the copy says how many), and
    // stamps that name only the model, with no audit or date
    unstamped: meta.counts.references - xvStamped,
    stamps_bare: atlasEdges.reduce((n, e) => n + e.refs.filter(r => r.crossvendor_checked && !/\(/.test(String(r.crossvendor_checked))).length, 0),
    // the two classifying models' agreement, live (Damian, 2026-11-11: "go with
    // the live figure"): agreed = records the arms agreed on; compared adds the
    // records of a disagreement, open or ruled by a person
    ...(() => {
      const by = seed.edges.map(e => String((e.relation_family || {}).by || ''))
      const agreed = by.filter(b => b.startsWith('opus+gemini-agreed')).length
      const disagreed = by.filter(b => b.startsWith('arms-disagree') || b.startsWith('human-adjudication')).length
      const compared = agreed + disagreed
      return { arms_agreed: agreed, arms_compared: compared, arms_pct: (100 * agreed / compared).toFixed(1),
        arms_other: seed.edges.length - compared }
    })(),
    // the family gate's calibration at the binding ruleset, pooled over every
    // run (v2.4.1, method correction A); the releases pin still names the PASS
    // record
    ruleset: famVersion,
    cal_runs: pooledCalib ? pooledCalib.runs : 0,
    cal_failed: pooledCalib ? pooledCalib.failed : 0,
    cal_planted_per_run: pooledCalib ? pooledCalib.planted_per_run : 0,
    cal_caught: pooledCalib ? pooledCalib.caught : 0,
    cal_planted: pooledCalib ? pooledCalib.planted : 0,
    cal_caught_pct: pooledCalib ? pooledCalib.caught_pct : '0.0',
    cal_caught_lo: pooledCalib ? pooledCalib.caught_lo : '0.0',
    cal_caught_hi: pooledCalib ? pooledCalib.caught_hi : '0.0',
    cal_clean: pooledCalib ? pooledCalib.clean : 0,
    cal_clean_of: pooledCalib ? pooledCalib.clean_of : 0,
    // edges a person settled (v2.4.1, method correction D3): relation_family.by
    // starting "human-adjudication"; a precedent drawn from a ruling is not counted
    human_rulings: seed.edges.filter(e => String((e.relation_family || {}).by || '').startsWith('human-adjudication')).length,
    // settled family records that name no ruleset version in any field (Damian,
    // 2026-11-26): the ruleset in force on their day cannot
    // be told, so they stay unstamped and the page counts them. The sentence
    // says "made in August 2026"; the build refuses a record outside that month.
    ...(() => {
      const settled = ['assigned', 'no-family', 'text-undecided']
      const gaps = seed.edges.map(e => e.relation_family || {})
        .filter(f => settled.includes(f.state) && !/\bv\d+\.\d/.test(JSON.stringify(f)))
      const late = gaps.filter(f => !String(f.date || '').startsWith('2026-08'))
      if (!gaps.length || late.length) {
        console.error(`METHOD PAGE: ${gaps.length} settled family record(s) name no ruleset version, ` +
          `${late.length} dated outside August 2026; the /method sentence on them no longer holds as worded.`)
        process.exit(1)
      }
      const words = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve']
      return { unversioned: words[gaps.length] || String(gaps.length) }
    })(),
    // step 4's audit findings (method correction C), from the ablation output
    ...auditAdj
  }

  // the two figures, rendered in the page's own node/relation styling
  const claimEdge = atlasEdges.find(e => e.key === 'lapis|is-projection-of|the-self')
  const claimRef = claimEdge && claimEdge.refs.find(r => String(r.volume) === '9ii' && Number(r.paragraph) === 264)
  if (!claimEdge || !claimRef) {
    console.error('METHOD PAGE: the figure edge lapis|is-projection-of|the-self (CW 9ii §264) is not in the graph — refusing to draw a claim that is not there.')
    process.exit(1)
  }
  const figClaim = `<figure class="fig fig-claim">
    <div class="claim-fig">
      <span class="fig-node" data-type="Symbol">${esc(nodeLabel(claimEdge.source))}</span>
      <span class="fig-rel">${esc(claimEdge.relation)} <i>→</i></span>
      <span class="fig-node" data-type="Concept">${esc(nodeLabel(claimEdge.target))}</span>
      <span class="fig-cite">CW ${esc(claimRef.volume)} §${esc(claimRef.paragraph)}</span>
    </div>
    <figcaption>One claim visualized.</figcaption>
  </figure>`
  // figure (c) — the metals legend. The six live node kinds in the copy's own
  // order, each swatch painted from the palette token that the DOMAIN table
  // already uses to colour that kind in the atlas. The build refuses if a token
  // has drifted from its DOMAIN colour, so the legend cannot describe a palette
  // the map is not drawing with. (Archetype is omitted: no live nodes, and it
  // reads as Concept.)
  const METALS = [
    ['Concept', 'gold'], ['Symbol', 'silver'], ['Figure', 'copper'],
    ['Operation', 'iron'], ['Substance', 'verdigris'], ['Motif', 'lead']
  ]
  for (const [kind] of METALS) {
    const token = TOKENS[`m-${kind.toLowerCase()}`]
    if (!DOMAIN[kind] || DOMAIN[kind].color !== token) {
      console.error(`METHOD PAGE: metals legend — --m-${kind.toLowerCase()} (${token}) is not the DOMAIN colour for ${kind} (${DOMAIN[kind] && DOMAIN[kind].color}). ` +
        `The legend may not name a colour the atlas does not use.`)
      process.exit(1)
    }
  }
  const figMetals = `<figure class="fig">
    <ul class="metals-fig">${METALS.map(([kind, metal]) =>
      `<li><i class="metal-dot" style="background:var(--m-${kind.toLowerCase()})"></i>` +
      `<span class="metal-kind">${esc(kind)}</span><span class="metal-name">${esc(metal)}</span></li>`).join('')}</ul>
    <figcaption>The metals legend: six node kinds, six metals.</figcaption>
  </figure>`

  const maxV = Math.max(...volumes.map(v => v.references))
  const figWorks = `<figure class="fig">
    <div class="works-fig">${volumes.map(v => `<span class="work-fig" style="flex:${v.references} 1 0;opacity:${(0.3 + 0.7 * v.references / maxV).toFixed(2)}"><span>CW ${esc(v.volume)}</span></span>`).join('')}</div>
    <figcaption>The works bar from the foot of the atlas: one segment per volume, its width set by the volume's citations.</figcaption>
  </figure>`

  // the block in "The paper" names the paper by its own title, the heading of
  // docs/PAPER.md; the creators still come from the Zenodo record
  const cit = JSON.parse(readFileSync(here('../.zenodo.json'), 'utf8'))
  const paperTitle = readFileSync(here('../docs/PAPER.md'), 'utf8').split('\n')[0].replace(/^#\s+/, '').replace(/\*/g, '').trim()
  const figCite = `<div class="cite-block">
    <div class="cite-title">${esc(paperTitle)}</div>
    <div class="cite-meta">${esc((cit.creators || []).map(c => c.name).join('; '))}</div>
    <div class="cite-doi">DOI <a href="https://doi.org/10.5281/zenodo.21631523">10.5281/zenodo.21631523</a> · concept DOI, resolves to the latest release</div>
  </div>`

  let md = body
  for (const [k, v] of Object.entries(methodTokens)) md = md.split(`{{${k}}}`).join(String(v))
  md = md.replace(/\[figure: one claim, drawn[\s\S]*?\]\n/, '@@FIG_CLAIM@@\n')
         .replace(/\[figure: the works bar[\s\S]*?\]\n/, '@@FIG_WORKS@@\n')
         .replace(/\[figure: the metals legend[\s\S]*?\]\n/, '@@FIG_METALS@@\n')
         .replace(/\[citation block[\s\S]*?\]\n?/, '@@FIG_CITE@@\n')
  const leftover = md.match(/\{\{(\w+)\}\}/)
  if (leftover) { console.error(`METHOD PAGE: unbound token {{${leftover[1]}}} in the copy`); process.exit(1) }
  methodHTML = renderMarkdown(md)
    .replace('<p>@@FIG_CLAIM@@</p>', figClaim)
    .replace('<p>@@FIG_WORKS@@</p>', figWorks)
    .replace('<p>@@FIG_METALS@@</p>', figMetals)
    .replace('<p>@@FIG_CITE@@</p>', figCite)
  // An unrendered [figure: …] bracket means the copy grew a figure the build does
  // not draw. It would ship as literal square-bracket prose, so fail instead.
  const unrendered = methodHTML.match(/\[figure:[^\]]*\]|@@FIG_\w+@@/)
  if (unrendered) {
    console.error(`METHOD PAGE: the copy carries a figure the build does not render — ${unrendered[0].slice(0, 80)}`)
    process.exit(1)
  }
  writeFileSync(here('./src/method.json'), JSON.stringify({ html: methodHTML, tokens: methodTokens, source: 'docs/METHOD_COPY.md' }))
  console.log(`method page: wired — ${Object.entries(methodTokens).map(([k, v]) => k + '=' + v).join(' · ')}`)
}
function nodeLabel(id) { const n = atlasNodes.find(x => x.id === id); return n ? n.label : id }

// ===========================================================================
// V2 — the v2.0 UI slice (docs/ATLAS_REQUIREMENTS.md, V2-R1..R6)
//
// Four generated surfaces join the site: release notes, one page per relation
// family, a query panel over the kg_query semantics, and an ontology page
// carrying the QA scan. They are built here rather than hand-written for the
// same reason the families page is: every number on them has to come from the
// graph, the committed receipts or a tool's own output, and a page whose
// figures are typed goes stale the next time a window merges.
//
// Three rules bind every page below, and the build enforces each of them:
//   · the canonical URL is extensionless (CLAUDE.md, 2026-08-10), so a page
//     registers a slug and the file name is derived from it, never the reverse;
//   · registration also writes the sitemap entry and the footer nav, so a page
//     cannot ship unreachable or unlisted;
//   · the page's prose joins the copy contract at the foot of this file.
// ===========================================================================
import { execFileSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readdirSync, mkdtempSync, statSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'

const repoDir = new URL('../', import.meta.url).pathname
const fileURLToPathSafe = (u) => decodeURIComponent(u.pathname)
const seedDigest = createHash('sha256').update(readFileSync(here('../seed.json'))).digest('hex')
const buildDate = new Date().toISOString().slice(0, 10)
const gitCommit = (() => {
  try { return execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: repoDir, encoding: 'utf8' }).trim() }
  catch { return '' }
})()

// Pages already on the site, described here so the sitemap and the footer nav
// can be generated whole rather than maintained in two places.
const SITE_PAGES = [
  { slug: '', title: 'The Symbolic World', nav: 'home', changefreq: 'weekly', priority: '1.0' },
  // the app itself, at /atlas since 2026-10-23 (web/atlas.html is the vite entry)
  { slug: 'atlas', title: 'The atlas', nav: 'the atlas', changefreq: 'daily', priority: '0.9' },
  { slug: 'ledger', title: 'Ledger', nav: 'ledger', changefreq: 'daily', priority: '0.8', noindex: NOINDEX_PROVENANCE },
  { slug: 'families', title: 'Relation families', nav: 'families', changefreq: 'weekly', priority: '0.6' },
  { slug: 'disputes', title: 'Dispute log', nav: 'disputes', changefreq: 'weekly', priority: '0.5' }
  // graph.json and the /v1.3/ snapshot left the sitemap (spec-concept-pages-v1,
  // Stage A3): a sitemap entry is for pages, and both are still linked from
  // pages — graph.json keeps its Dataset JSON-LD discovery channel.
]
const NEW_PAGES = []          // { slug, title, where, style, body, nav, changefreq, priority }
const V2_COPY = []            // [name, prose] pairs for the copy contract
// Every figure these pages interpolate, collected as it is computed and handed
// to the copy contract. The check keeps its teeth: a literal that none of these
// derivations produced still fails the build.
const V2_NUMBERS = []
const derived = (...ns) => { for (const n of ns) if (Number.isFinite(Number(n))) V2_NUMBERS.push(Number(n)); return ns[0] }

// Evidence — quotes, relation strings, node labels, citations — is the graph's
// own record and is not copy. It is marked with class="ev" where it lands in a
// generated page and stripped before the copy scan, on the same reasoning the
// scan already applies to atlas.json: rewriting the record to suit a style rule
// would falsify it.
const stripEvidence = (html) => html
  .replace(/<(\w+)[^>]*class="[^"]*\bev\b[^"]*"[^>]*>[\s\S]*?<\/\1>/g, ' ')

// V2-R7 — the batch delta pages are written by tools/build_ledger_page.py, from
// the same pass over the same data that writes the ledger. They are registered
// here so the sitemap is generated whole: one list of the site's URLs, whichever
// generator produced the page behind each one. The slug rule is the ledger
// generator's, restated in one line rather than imported across languages, and
// the test that matches sitemap entries against files on disk is what keeps the
// two honest.
const batchSlug = (id) => 'batch-' + String(id).toLowerCase()
  .replace(/[^a-z0-9]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '')

function registerExternalPage(p) {
  SITE_PAGES.push({ slug: p.slug, title: p.title, nav: null, changefreq: p.changefreq || 'monthly', priority: p.priority || '0.3', noindex: !!p.noindex })
}

function registerPage(p) {
  NEW_PAGES.push(p)
  SITE_PAGES.push({ slug: p.slug, title: p.title, nav: p.nav || null, changefreq: p.changefreq || 'weekly', priority: p.priority || '0.5',
    ...(p.lastmod ? { lastmod: p.lastmod } : {}), ...(p.noindex ? { noindex: true } : {}) })
  return p
}
// B1: the newest verified_date among a page's references
const latestVerified = (edges) => edges.flatMap(e => e.refs.map(r => r.verified_date))
  .filter(d => /^\d{4}-\d{2}-\d{2}$/.test(String(d))).sort().pop()
// B1: what each other page is built from, for its last-commit date (paths from the repo root)
const PAGE_SOURCES = {
  atlas: ['web/atlas.html', 'web/src/main.js', 'seed.json'],
  families: ['docs/FAMILY_DEFINITIONS.md', 'seed.json', 'web/build-atlas.mjs'],
  disputes: ['web/public/disputes.html', 'web/public/disputes.json'],
  vocabulary: ['tools/query/vocabulary.json', 'web/build-atlas.mjs'],
  method: ['docs/METHOD_COPY.md', 'web/build-atlas.mjs']
}
const DEFAULT_SOURCES = ['web/build-atlas.mjs', 'seed.json']
const commitDates = new Map()
const lastCommitDate = (paths) => {
  const key = paths.join('\u0000')
  if (!commitDates.has(key)) {
    let d = ''
    try { d = execFileSync('git', ['log', '-1', '--format=%cs', '--', ...paths], { cwd: here('..'), encoding: 'utf8' }).trim() } catch { d = '' }
    commitDates.set(key, /^\d{4}-\d{2}-\d{2}$/.test(d) ? d : '')
  }
  return commitDates.get(key)
}

// The shared shell: page-bar in the fixed position R10.6 wants, chrome.css for
// the palette, an extensionless canonical, and the footer nav.
const V2_STYLE = `
* { box-sizing: border-box; margin: 0; padding: 0; }
body { min-height: 100vh; }
/* face, size and colour come from the shared scale in chrome.css; only the
   rhythm between headings and text belongs to the page */
h1 { margin: .3rem 0 .6rem; }
h2 { margin: 2.2rem 0 .5rem; }
h3 { margin: 1.4rem 0 .35rem; }
h4 { margin: 1.3rem 0 .45rem; }
p { font-size: .92rem; line-height: 1.62; }
p + p { margin-top: .6rem; }
a { color: var(--gold); }
code { font: .86em var(--mono); color: var(--gold); background: rgba(212,175,55,.07); padding: .05em .3em; border-radius: 3px; }
.dim { color: var(--ink-faint); }
.meta { font: .62rem/1.7 var(--mono); color: var(--ink-faint); }
.chip { font: .56rem var(--mono); letter-spacing: .03em; padding: .12rem .46rem; border-radius: 99px;
        border: 1px solid var(--hairline); white-space: nowrap; color: var(--ink-faint); display: inline-block; }
.f-ok { color: var(--m-substance); border-color: var(--b-ok); }
.f-pend { color: var(--amber); border-color: var(--b-amber); }
.f-none { color: var(--ink-dim); border-style: dashed; }
.receipts { margin-top: 1.1rem; border: 1px solid var(--hairline); border-left: 3px solid var(--gold-dim);
  border-radius: 0 8px 8px 0; background: var(--well); padding: .7rem .85rem;
  font: .62rem/1.75 var(--mono); color: var(--ink-faint); overflow-x: auto; }
.receipts b { color: var(--gold-dim); font-weight: 400; letter-spacing: .12em;
  text-transform: uppercase; font-size: .55rem; display: block; margin-bottom: .3rem; }
.receipts .hash { color: var(--ink-label); }
.callout { border: 1px solid var(--hairline); border-left: 3px solid var(--m-symbol); border-radius: 0 8px 8px 0;
  padding: .7rem .9rem; background: rgba(194,205,214,.045); margin-top: 1rem; }
.callout p { font-size: .85rem; color: var(--ink-label); max-width: 72ch; }
.tw { overflow-x: auto; margin: .6rem 0 1rem; }
table { border-collapse: collapse; width: 100%; font-size: .86rem; }
th, td { border-bottom: 1px solid var(--hairline); padding: .38rem .5rem; text-align: left; vertical-align: top; }
th { font: .55rem var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--ink-dim); }
td.n { font-family: var(--mono); font-size: .78rem; }
/* V2-R9 — progressive disclosure. Native details/summary: no script, and the
   page still works with the fold closed. */
.disclose { border: 1px solid var(--hairline); border-radius: 8px; padding: .55rem .8rem; margin: .6rem 0 .8rem; background: var(--surface); }
.disclose > summary { cursor: pointer; font-size: .88rem; line-height: 1.6; color: var(--ink-label); list-style: none; }
.disclose > summary::-webkit-details-marker { display: none; }
.disclose > summary::before { content: "\\25b8"; color: var(--gold-dim); margin-right: .5rem; display: inline-block; }
.disclose[open] > summary::before { transform: rotate(90deg); }
.disclose > summary .more { display: block; font: .58rem var(--mono); letter-spacing: .1em; text-transform: uppercase; color: var(--gold-dim); margin-top: .25rem; }
.disclose[open] > summary { margin-bottom: .5rem; }
`


function renderPage(p) {
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
${p.notFound ? '<meta name="robots" content="noindex">' : `<link rel="canonical" href="https://symbolicworld.observer/${p.slug}">`}
${p.noindex ? '<meta name="robots" content="noindex, follow">\n' : ''}${p.description ? `<meta name="description" content="${escAttr(p.description)}">\n` : ''}${OG_IMAGE_META}<title>${esc(p.titleFull || (p.title + ' · The Symbolic World'))}</title>
<link rel="stylesheet" href="/chrome.css">
${THEME_SNIPPET}
${ICON_HEAD}
<style>${V2_STYLE}${p.style || ''}</style>
${p.head || ''}</head>
<body>
${siteHeader('/' + p.slug, p.where)}
<main class="page-main ${p.kind || 'prose'}">
${p.body}
</main></body></html>`
}

// --------------------------------------------------- V2-R1 · /releases -----
// The page is assembled from docs/RELEASES.md. The prose is that file's; the
// figures are tokens bound here, so an entry cannot state a count the graph and
// the receipts do not currently produce, and an unbound token fails the build
// rather than shipping as literal braces.

const declPath = here('../pipeline/family/relation_declarations.json')
const DECL = existsSync(declPath) ? JSON.parse(readFileSync(declPath, 'utf8')) : null
const activeDecls = DECL ? DECL.active.filter(d => !d.dormant) : []
// Item 34 — a declaration's `source.section` is the document's own markdown
// heading ("### 1. symbolization"). It is displayed as a label, so the marker is
// stripped here at the renderer, never in the transcription or the document.
const sectionLabel = (t) => String(t).replace(/^\s*#+\s*/, '')

const releasesPath = here('../docs/RELEASES.md')
if (existsSync(releasesPath)) {
  if (!bindingCalib) {
    console.error(`RELEASES PAGE: no calibration record with verdict PASS for ruleset ${famVersion || '(none)'} under ` +
      `pipeline/family_calibration/records/. The version pin names that record, so the build refuses rather than print a pin it cannot evidence.`)
    process.exit(1)
  }
  const state = JSON.parse(readFileSync(here('../pipeline/state.json'), 'utf8'))
  const mergedBatches = state.batches.filter(b => String(b.status || '').startsWith('merged')).length
  // The quoted share, from tools/findings/quote_share_report.py
  // --json through web/quote-share.mjs. When the report does not run, the three
  // tokens stay unbound and an entry that uses one fails the build below.
  const quoteShareReport = readQuoteShare(repoDir)
  const quoteShare = quoteShareReport ? quoteShareTokens(quoteShareReport) : null
  if (quoteShare) derived(...quoteShare.numbers)
  else console.warn('releases: tools/findings/quote_share_report.py --json did not run; the {{quote_share_*}} tokens are unbound')
  const relTokens = {
    ruleset: famVersion,
    calibration_record: bindingCalib.file,
    nodes: meta.counts.nodes, edges: meta.counts.edges, refs: meta.counts.references,
    batches: mergedBatches, normalized: meta.normalized,
    assigned: famMap.totals.assigned, pending: famMap.totals.pending,
    no_family: famMap.totals.no_family, text_undecided: famMap.totals.text_undecided,
    // the DOCUMENT's family count, not the map's: the map counts families that
    // currently hold an assigned edge, and a family holding none is still in
    // the ruleset (amplification, after ruling 1's re-run, is exactly that)
    families: families.length, declarations_active: activeDecls.length,
    cal_caught: bindingCalib.sensitivity.caught, cal_planted: bindingCalib.sensitivity.of,
    cal_clean: bindingCalib.specificity.clean_left_alone, cal_clean_of: bindingCalib.specificity.of,
    gate_model: bindingCalib.gate_model,
    ev_items: EV ? EV.items : '', ev_passes: EV ? EV.passes : '', ev_works: EV ? EV.works_consulted : '',
    ev_treated: EV ? EV.treated : '', ev_agrees: EV ? EV.agrees : '',
    ev_disagrees: EV ? EV.disagrees : '', ev_split: EV ? EV.scholars_split : '',
    ev_not_treated: EV ? EV.not_treated : '', ev_rulings: EV ? EV.rulings_produced : '',
    // the same rule tools/ontology_qa/quality.py applies for its P24 check: a
    // predicate of four or more hyphen tokens is carrying a proposition
    clause_edges: seed.edges.filter(e => (e.relation.match(/-/g) || []).length >= 4).length,
    // the frozen release the paper describes, from the same constants CI pins
    // the paper's assertions to — a retrospective entry states them, and they
    // do not move
    frozen_nodes: meta.frozen.nodes, frozen_edges: meta.frozen.edges,
    frozen_refs: meta.frozen.references,
    // references whose paragraph the Bollingen page map covers (v3.0.1)
    paged_refs: seed.edges.reduce((n, e) => n + (e.references || []).filter(r => pages[`${r.volume}:${r.paragraph}`]).length, 0),
    ...(quoteShare ? quoteShare.tokens : {}),
    // the human review and its corrections, from the committed records (v3.0.0)
    ...JSON.parse(execFileSync('python3', [`${repoDir}tools/review/release_figures.py`, '--json'], { encoding: 'utf8', cwd: repoDir })),
  }
  derived(...Object.values(relTokens))
  // A released entry states what that release shipped with, so its figures come
  // from its own record in docs/releases/<tag>.json, never from the live graph:
  // bound live, v2.0 had read as if it shipped with today's counts. The record
  // is written once, at the freeze, with --write-release-record=<tag>. Only an
  // entry still in preparation binds live, and an entry whose status says
  // released without a record stops the build.
  const recordArg = process.argv.find(a => a.startsWith('--write-release-record='))
  if (recordArg) {
    const tag = recordArg.split('=')[1]
    if (!/^v\d+\.\d+\.\d+$/.test(tag)) { console.error(`RELEASE RECORD: '${tag}' is not a vX.Y.Z tag`); process.exit(1) }
    const out = here(`../docs/releases/${tag}.json`)
    if (existsSync(out)) { console.error(`RELEASE RECORD: ${tag} already has a record; a record is written once`); process.exit(1) }
    mkdirSync(here('../docs/releases'), { recursive: true })
    writeFileSync(out, JSON.stringify({ tag, written: new Date().toISOString().slice(0, 10),
      computed_from: 'the working tree at the freeze, by web/build-atlas.mjs --write-release-record', tokens: relTokens }, null, 1) + '\n')
    console.log(`release record: wrote docs/releases/${tag}.json`)
  }
  const tagOfHeading = (h) => {
    const m = h.match(/^##\s+v(\d+)\.(\d+)(?:\.(\d+))?/)
    return m ? `v${m[1]}.${m[2]}.${m[3] || 0}` : null
  }
  // Item 30 — an HTML comment in this file is an editorial note for whoever
  // edits it, not copy for whoever reads the page. Stripped before anything
  // else looks at the text, so a note can sit anywhere in the file.
  const relSrc = readFileSync(releasesPath, 'utf8').replace(/<!--[\s\S]*?-->/g, '')
  const [preamble, ...rawEntries] = relSrc.split(/\n(?=## )/).map((chunk, i) => {
    if (i === 0) return chunk
    const tag = tagOfHeading(chunk)
    const recPath = tag && here(`../docs/releases/${tag}.json`)
    let tokens = relTokens, source = 'live'
    if (recPath && existsSync(recPath)) {
      tokens = JSON.parse(readFileSync(recPath, 'utf8')).tokens; source = `docs/releases/${tag}.json`
      derived(...Object.values(tokens))
      // the quoted-share table is a string of figures; its integers come from the
      // same record, so they join the allowlist as the record's other figures do
      if (tokens.quote_share_table) derived(...(String(tokens.quote_share_table).match(/\d+/g) || []))
    } else if (/^status:\s*released/im.test(chunk)) {
      console.error(`RELEASES PAGE: '${chunk.split('\n')[0]}' says released but has no docs/releases/${tag}.json. ` +
        `A released entry binds from its own record; write it at the freeze with --write-release-record=${tag}.`)
      process.exit(1)
    }
    // {{name}} binds the figure as recorded; {{name:,}} binds a whole number with
    // thousands separators (1243 -> 1,243), for prose that writes it that way
    let bound = chunk
    for (const [k, v] of Object.entries(tokens)) {
      bound = bound.split(`{{${k}}}`).join(String(v))
      if (Number.isInteger(v)) bound = bound.split(`{{${k}:,}}`).join(v.toLocaleString('en-US'))
    }
    const left = bound.match(/\{\{(\w+)\}\}/)
    if (left) { console.error(`RELEASES PAGE: unbound token {{${left[1]}}} in '${chunk.split('\n')[0]}' (bound from ${source})`); process.exit(1) }
    console.log(`releases: ${tag || chunk.split('\n')[0]} bound from ${source}`)
    return bound
  })

  // one entry per "## " heading; `status:` and `pin:` are the two labelled
  // lines an entry opens with, and everything after a "### " is a section
  const entries = rawEntries.map(chunk => {
    const lines = chunk.split('\n')
    const heading = lines[0].replace(/^##\s+/, '')
    const status = (chunk.match(/^status:\s*([\s\S]*?)(?=\n(?:pin:|###|$))/m) || [, ''])[1].trim().replace(/\s*\n\s*/g, ' ')
    const pin = (chunk.match(/^pin:\s*(.*)$/m) || [, ''])[1].trim()
    const sections = chunk.split(/\n(?=### )/).slice(1).map(s => ({
      title: s.split('\n')[0].replace(/^###\s+/, ''),
      body: renderMarkdown(s.slice(s.indexOf('\n') + 1))
    }))
    return { heading, status, pin, sections, future: /^skeleton/i.test(status) }
  })
  // Newest first, from the version in each heading rather than from the order
  // the file happens to be written in. An entry whose heading carries no
  // version keeps its position at the end rather than sorting as zero.
  const versionOf = (h) => {
    const m = h.match(/v(\d+)\.(\d+)(?:\.(\d+))?/)
    return m ? [Number(m[1]), Number(m[2]), Number(m[3] || 0)] : null
  }
  entries.sort((a, b) => {
    const va = versionOf(a.heading), vb = versionOf(b.heading)
    if (!va && !vb) return 0
    if (!va) return 1
    if (!vb) return -1
    return (vb[0] - va[0]) || (vb[1] - va[1]) || (vb[2] - va[2])
  })
  // V2-R7 — a batch named in a release entry links to its delta page. The link
  // is made from pipeline/state.json's own ids, in text nodes only, so a batch
  // that does not exist is left as plain text rather than linked into a 404.
  const batchIds = new Set(state.batches.map(b => b.id))
  const idPattern = /\b(b-[a-z0-9]+(?:-[a-z0-9]+)*|cw\d+_candidates\d+)\b/g
  const linkBatches = (html) => html.replace(/>([^<]+)</g, (whole, text) =>
    '>' + text.replace(idPattern, (id) =>
      batchIds.has(id) ? `<a href="/${batchSlug(id)}">${id}</a>` : id) + '<')

  // The calibration record is named by its date and run, not its file path
  // (prose review R3, 2026-11-11); the path stays in the receipts.
  const pinHtml = (pin) => `<div class="pin">` + inline(pin
    .replace(/pipeline\/family_calibration\/records\/(\d{4}-\d{2}-\d{2})_v\d+(?:_run(\d+))?\.json/g,
      (m, d, run) => `of ${d}${run ? `, run ${run}` : ''}`))
    .replace(/(graph|ruleset)\s+(v[\d.]+|pending)/g, '$1 <span class="v">$2</span>') + `</div>`
  const relBody = `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1>Releases</h1>
<p class="sub">What each release changed.</p></div>
${renderMarkdown(preamble.split('\n').slice(1).join('\n'))}
${entries.map(e => `<section class="rel-entry${e.future ? ' future' : ''}">
<h2>${inline(e.heading)}</h2>
<div class="meta">${inline(e.status)}</div>
${pinHtml(e.pin)}
${e.sections.map(s => `<h4>${inline(s.title)}</h4>\n${linkBatches(s.body)}`).join('\n')}
</section>`).join('\n')}
<div class="receipts"><b>receipts</b>
prose from <code>docs/RELEASES.md</code>; counts read from seed.json <span class="hash">sha256:${seedDigest.slice(0, 12)}</span>;<br>
ruleset ${esc(famVersion)} with calibration record <code>${esc(bindingCalib.file)}</code> (${esc(bindingCalib.verdict)});<br>
external-validity figures from <code>docs/experiments/external_validity_2026-08/results.json</code>; built ${buildDate}
</div>`
  const relStyle = `
.rel-entry { border: 1px solid var(--hairline); border-radius: 10px; padding: 1rem 1.1rem; margin: 1rem 0; background: var(--surface); }
.rel-entry.future { opacity: .6; border-style: dashed; }
.rel-entry h2 { margin-top: 0; }
.pin { font: .62rem/1.7 var(--mono); color: var(--ink-label); border-left: 3px solid var(--gold-dim);
  padding: .4rem .7rem; background: rgba(212,175,55,.05); border-radius: 0 6px 6px 0; margin: .5rem 0 .8rem; overflow-x: auto; }
.pin .v { color: var(--gold); }
.rel-entry ul { list-style: none; margin: .3rem 0 .2rem; }
.rel-entry li { font-size: .89rem; line-height: 1.6; padding: .16rem 0 .16rem .95rem; position: relative; max-width: var(--measure); }
.rel-entry li::before { content: "\\00b7"; position: absolute; left: .2rem; color: var(--edge-idle); }
`
  registerPage({
    slug: 'releases', title: 'Releases', where: 'releases', nav: 'releases',
    changefreq: 'monthly', priority: '0.5',
    description: 'Release notes for The Symbolic World, a knowledge graph of Jung’s Collected Works: what each release added, with its versions and sources.',
    style: relStyle, body: relBody
  })
  V2_COPY.push(['public/releases.html (generated from docs/RELEASES.md)', stripEvidence(relBody)])
  console.log(`releases: ${entries.length} entries — pin ruleset ${famVersion}, record ${bindingCalib.file} (${bindingCalib.verdict})`)
}

// ------------------------------------------- V2-R2 · /family-<name> -------
// One page per family in the ruleset — including a family that currently holds
// no edge, which is reported at zero rather than dropped. The definition is
// quoted from docs/FAMILY_DEFINITIONS.md through the same extraction the
// families page uses; nothing here paraphrases it. Counts come from the derived
// map, pending items from the graph, and the external-validity row from the
// committed receipts, so no figure on these pages is typed.
const effRel = (e) => (e.relation_normalized && e.relation_normalized.relation) || e.relation
const famRows = new Map(famMap.families.map(f => [f.family, f]))
const pendingRows = atlasEdges
  .filter(e => e.family && e.family.state === 'pending')
  .map(e => ({
    subject: nodeLabel(e.source), object: nodeLabel(e.target),
    rel: e.relation, eff: effRel(e),
    by: (e.family.assigned_by || '').trim(), reason: (e.family.reason_text || '').trim(),
    cite: e.refs.length ? `CW ${e.refs[0].volume} §${e.refs[0].paragraph}` : '',
    quote: e.refs.length ? (e.refs[0].quote || '') : ''
  }))

const EVROWS = (EV && EV.per_family && EV.per_family.rows) || []
const evTable = (currentFamily) => {
  if (!EVROWS.length) return ''
  const rows = EVROWS.map(r => `<tr class="${r.total ? 'total' : ''}${r.family === currentFamily ? ' this' : ''}">` +
    `<td>${esc(r.label.replace('personif.', 'personification'))}</td><td class="n">${esc(r.agrees)}</td><td class="n">${esc(r.disagrees)}</td>` +
    `<td class="n">${esc(r.split)}</td><td class="n">${esc(r.not_treated)}</td></tr>`).join('\n')
  return `<div class="tw"><table>
<thead><tr><th>family</th><th>agrees</th><th>disagrees</th><th>split</th><th>not treated</th></tr></thead>
<tbody>${rows}</tbody></table></div>`
}

const famPages = []
for (const fam of families) {
  const row = famRows.get(fam.id) || { edges: 0, strings: [] }
  const strings = row.strings
  const stringSet = new Set(strings.map(s => s.string))
  const singles = strings.filter(s => s.edges === 1).length
  const pend = pendingRows.filter(p => stringSet.has(p.eff))
  const decls = activeDecls.filter(d => d.kind === 'inverse'
    ? (stringSet.has(d.forward) || stringSet.has(d.inverse))
    : stringSet.has(d.relation))
  const evRow = EVROWS.find(r => r.family === fam.id)
  const lead = strings.slice(0, 12)
  const tail = strings.slice(12)
  const tailSum = tail.reduce((a, s) => a + s.edges, 0)
  derived(row.edges, strings.length, singles, pend.length, decls.length, tailSum, tail.length,
    ...strings.map(s => s.edges))

  const stringChips = lead.map(s =>
    `<span class="chip ev${s.edges >= 5 ? ' lead' : ''}"><code>${esc(s.string)}</code> <span class="n">${s.edges}</span></span>`).join('')
    + (tail.length ? `<span class="chip f-none">and ${tail.length} more, ${tailSum} relations between them</span>` : '')

  const seedList = fam.seeds.length ? `<ul class="seeds">${fam.seeds.map(s =>
    `<li class="ev">${esc(s.text)}${s.cite ? ` <span class="cite">${esc(s.cite)}</span>` : ''}</li>`).join('')}</ul>`
    : `<p class="dim">The definition names no worked example, so none is shown. Inventing one here would put a claim on the page that the document does not make.</p>`

  const declBlock = decls.length ? `<h4>declared pairs</h4>
<ul class="seeds">${decls.map(d => `<li><span class="ev"><code>${esc(d.kind === 'inverse' ? `${d.forward} / ${d.inverse}` : d.relation)}</code></span>: ${esc(d.kind)}${d.applies_to_family ? `, restricted to the ${esc(d.applies_to_family)} family` : ''}, transcribed from <span class="ev">${esc(sectionLabel(d.source[0].section))} (line ${d.source[0].line})</span></li>`).join('')}</ul>
<p class="meta">A declaration licenses a row in the other direction when the query panel's closure toggle is on, and nothing else. It is read at query time and never written into the graph.</p>` : ''

  const pendBlock = pend.length ? `<h4>pending a ruling: items carrying a string this family covers</h4>
<div class="queue">${pend.slice(0, 6).map(p => `<div class="qitem">
<div class="triple ev">${esc(p.subject)} <span class="rel">${esc(p.rel)}</span> ${esc(p.object)} <span class="cite">${esc(p.cite)}</span></div>
<div class="why ev">${esc(p.by)}${p.reason ? ` — ${esc(p.reason)}` : ''}</div>
</div>`).join('')}
${pend.length > 6 ? `<p class="meta">${pend.length - 6} more. These are edges whose two model arms did not agree, or whose agreement the calibrated gate disputed. They carry a relation string this family covers, which is not the same as belonging here. The ruling has not been made, and the queue is not a backlog to be cleared by machine.</p>`
    : `<p class="meta">These are edges whose two model arms did not agree, or whose agreement the calibrated gate disputed. Carrying a string this family covers is not the same as belonging here; the ruling has not been made.</p>`}
</div>` : `<h4>pending a ruling</h4>
<p class="dim">No queued item carries a relation string this family covers.</p>`

  // V2-R9 — headline in a line, the table behind a native <details>. The limit
  // stays outside the fold: a reader who never expands still reads what the
  // check does not show.
  const evHeadline = evRow
    ? `Checked against ${EV.works_consulted} works of scholarship: across the sample, ${EV.agrees} of ${EV.treated} treated items agreed with our family. This family: ${esc(evRow.agrees)} agreed, ${esc(evRow.disagrees)} disagreed, ${esc(evRow.split)} split, ${evRow.not_treated} not treated.`
    : `Checked against ${EV.works_consulted} works of scholarship: across the sample, ${EV.agrees} of ${EV.treated} treated items agreed with our family. The sample did not reach this family.`
  const evBlock = EVROWS.length ? `<h2>Checked against readers of Jung</h2>
<details class="disclose">
<summary>${evHeadline}<span class="more">the whole table</span></summary>
${evTable(fam.id)}
<p class="meta">A row this small is the items themselves; no rate over a handful of items carries precision worth reporting. The check asked which kind of relation a reader of the literature would say Jung asserts, not whether Jung's claim is true, which the gate and the audit had already asked of the paragraph. The table lists disagreements beside agreements. Full worksheets: <code>docs/experiments/external_validity_2026-08/</code>.</p>
</details>
<p class="meta">Agreement is not endorsement: no scholar reviewed this vocabulary, and the sample is small enough to name in a sentence.</p>` : ''

  const zeroNote = row.edges === 0 ? `<p>No edge in the graph currently carries this family. A family with no members stays in the ruleset and is reported at zero rather than dropped: dropping it would hide the reclassification that emptied it, and the empty count is a finding about the definition.</p>` : ''

  const body = `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1><span class="ev">${esc(fam.name)}</span></h1>
<p class="sub"><span class="chip f-ok">assigned, not verified</span> What this family covers, what it fails to cover, and every relation string in the graph that lands in it.</p></div>
<p>A family is <em>assigned</em>: two models read the definitions document and named the same kind of relation, or a person ruled where they did not. The <em>check</em> is the other layer: a quote matched letter for letter against its paragraph, and the claim judged against that paragraph by a model of a different family from the proposer. That was already done before any of this began.</p>
<div class="countstrip">
  <span><b>${row.edges}</b> assigned relations</span>
  <span><b>${strings.length}</b> effective relation strings</span>
  <span><b>${pend.length}</b> queued items carry a string this family covers</span>
  <span><b>${decls.length}</b> declared ${decls.length === 1 ? 'pair' : 'pairs'}</span>
</div>
<div class="countstrip dim">
  <span>graph-wide: ${famMap.totals.assigned} assigned · ${famMap.totals.pending} awaiting a ruling · ${famMap.totals.no_family} no family · ${famMap.totals.text_undecided} text undecided · ${famMap.totals.edges} relations</span>
</div>
${zeroNote}

<h2>Definition</h2>
<p class="meta">Quoted from <code>docs/FAMILY_DEFINITIONS.md</code> ${esc(famVersion)}, family ${fam.n}${fam.added ? `, ${esc(fam.added)}` : ''}. The atlas quotes that document; it never paraphrases it.</p>
<blockquote class="quotebox ev">${fam.definition_html}</blockquote>
${fam.boundary_html ? `<p class="dim ev"><b>Boundary:</b> ${fam.boundary_html}</p>` : ''}
${fam.notes.length ? fam.notes.map(n => `<p class="dim ev"><b>${esc(n.label)}:</b> ${n.html}</p>`).join('\n') : ''}

<h2>Relation strings that land here</h2>
${strings.length ? `<div class="stringmap">${stringChips}</div>
<p class="meta">The number beside a string is how many relations carry it. ${singles ? `${singles} of these strings ${singles === 1 ? 'occurs' : 'occur'} exactly once` : 'No string here occurs only once'}. The tail is the informative part: a string used once usually carried its own qualifier in the sentence it came from. A string can appear under more than one family, and does.</p>`
    : `<p class="dim">No relation string lands here.</p>`}

<h4>seeds: the examples the definition names</h4>
${seedList}
${declBlock}
${pendBlock}
${evBlock}

<div class="receipts"><b>receipts</b>
counts read from seed.json <span class="hash">sha256:${seedDigest.slice(0, 12)}</span> via web/family-map.mjs;<br>
definition and seeds quoted from docs/FAMILY_DEFINITIONS.md ${esc(famVersion)};<br>
${EVROWS.length ? `external-validity row from docs/experiments/external_validity_2026-08/results.json (report v3, closed 2026-08-12);<br>` : ''}
built ${buildDate}
</div>
<div class="callout"><p>Checked once against outside scholarship on a small sample. No scholar has reviewed the vocabulary.</p></div>`

  const p = registerPage({
    ...(SITEMAP_LASTMOD ? { lastmod: latestVerified(atlasEdges.filter(e => e.family && e.family.state === 'family' && e.family.value === fam.id)) } : {}),
    slug: `family-${fam.id}`, title: `${fam.name} — a relation family`,
    where: `families · ${fam.name}`, nav: null, changefreq: 'weekly', priority: '0.4',
    description: `${fam.name}: a relation family in The Symbolic World’s graph of Jung’s Collected Works: definition, boundary rulings, and the edges assigned to it.`,
    style: '', body
  })
  famPages.push({ page: p, fam, edges: row.edges })
  V2_COPY.push([`public/family-${fam.id}.html (generated)`, stripEvidence(body)])
}
// The per-family pages must account for every assigned relation exactly once:
// the pages are the map, page by page, and a page that quietly dropped or
// double-counted a family would be a different claim about the layer.
const famPageTotal = famPages.reduce((a, f) => a + f.edges, 0)
if (famPageTotal !== famMap.totals.assigned) {
  console.error(`FAMILY PAGES: the per-family counts sum to ${famPageTotal}, the map's assigned total is ${famMap.totals.assigned}. ` +
    `A family in the graph has no page, or a page counts twice.`)
  process.exit(1)
}
const styleFamily = `
.countstrip { display: flex; flex-wrap: wrap; gap: .5rem .9rem; margin: .7rem 0 .2rem; font: .62rem var(--mono); color: var(--ink-faint); }
.countstrip b { color: var(--ink); font-weight: 400; }
.quotebox { border-left: 2px solid var(--hairline); padding: .2rem 0 .2rem .9rem; margin: .5rem 0 .7rem; font-size: .95rem; line-height: 1.6; max-width: var(--measure); }
.stringmap { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: .5rem; }
.stringmap .chip code { background: none; padding: 0; font-size: .78rem; color: inherit; }
.stringmap .chip .n { color: var(--ink-dim); }
.stringmap .chip.lead { color: var(--gold); border-color: var(--b-amber); }
.seeds { list-style: none; margin-top: .5rem; }
.seeds li { padding: .22rem 0; font-size: .9rem; max-width: var(--measure); }
.seeds .cite { font: .6rem var(--mono); color: var(--gold-dim); margin-left: .35rem; }
.queue { margin-top: .5rem; }
.qitem { border-left: 3px solid var(--b-amber); background: rgba(217,168,79,.05); border-radius: 0 6px 6px 0; padding: .45rem .7rem; margin: .4rem 0; }
.qitem .triple { font-size: .92rem; }
.qitem .rel { color: var(--gold); font-style: italic; }
.qitem .cite { font: .6rem var(--mono); color: var(--gold-dim); }
.qitem .why { font: .6rem/1.6 var(--mono); color: var(--ink-faint); margin-top: .2rem; }
tr.this td { color: var(--ink); background: rgba(212,175,55,.05); }
tr.total td { color: var(--ink-faint); }
`
for (const f of famPages) f.page.style = styleFamily
console.log(`family pages: ${famPages.length} written, ${famPageTotal} assigned relations accounted for ` +
  `(${famPages.filter(f => !f.edges).length} family with no assigned edge)`)

// Shared by the concept pages' identity line (spec-instrument-v1, I2) and the
// /concepts index (I1): one definition of a concept's standing — incident
// edges, citations on them, rank — computed once so the two surfaces cannot
// disagree. The counting rule is stated on /concepts.
const conceptStats = new Map(atlasNodes.map(n => [n.id, { edges: 0, refs: 0 }]))
for (const e of atlasEdges)
  for (const id of (e.source === e.target ? [e.source] : [e.source, e.target])) {
    const t = conceptStats.get(id)
    if (t) { t.edges++; t.refs += e.refs.length }
  }
const conceptRanked = [...atlasNodes].sort((a, b) => {
  const pa = conceptStats.get(a.id), pb = conceptStats.get(b.id)
  return pb.edges - pa.edges || pb.refs - pa.refs || a.label.localeCompare(b.label)
})
const conceptRankOf = new Map(conceptRanked.map((n, i) => [n.id, i + 1]))
const ordinal = (n) => { const s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]) }

// ------------------------------- concept pages (spec-concept-pages-v1) ------
// One small static page per atlas node, emitted the way the family pages are:
// everything on a page is read off the node and its edges, the evidence —
// quotes, relation strings, node labels, citation lines — is wrapped in
// class="ev" for the copy scan, and every count the page states is computed
// here and registered through derived(). The pages carry nav: null; they are
// reachable by URL and by search, never from the site chrome. The off switch
// is EMIT_CONCEPT_PAGES at the top of this file.
const styleConcept = `
.latin { font-style: italic; font-weight: 400; }
.atlas-cta { margin: .2rem 0 1rem; }
.atlas-cta a { display: inline-block; border: 1px solid var(--gold-dim); border-radius: 999px; padding: .4rem 1.1rem;
  font: .66rem var(--mono); letter-spacing: .08em; color: var(--gold); text-decoration: none; }
.atlas-cta a:hover { border-color: var(--gold); background: rgba(212, 175, 55, 0.08); }
.p-type { font: .58rem var(--mono); letter-spacing: .16em; text-transform: uppercase; color: var(--gold-dim); }
.cfam { font-size: 1.05rem; }
.crow { border: 1px solid var(--hairline); border-radius: 8px; padding: .55rem .8rem; margin: .5rem 0; background: var(--surface); }
.crow .triple { font-size: .95rem; }
.crow .rel { color: var(--gold); font-style: italic; }
.crow .prov { font: .58rem var(--mono); color: var(--ink-faint); margin-left: .5rem; white-space: nowrap; }
.cites { list-style: none; margin-top: .35rem; }
.cites li { font-size: .85rem; line-height: 1.55; color: var(--ink-label); padding: .15rem 0; }
.cites .cmeta { display: block; font: .58rem/1.6 var(--mono); color: var(--ink-faint); }
.vmix { display: flex; flex-wrap: wrap; gap: .35rem 1rem; margin: .6rem 0 .2rem; }
.vm { display: inline-flex; align-items: center; gap: .35rem; }
.vml { font: .58rem var(--mono); color: var(--ink-faint); white-space: nowrap; }
.vmc { font: .58rem var(--mono); color: var(--ink-label); font-variant-numeric: tabular-nums; }
.vtrack { width: 5.5rem; height: .45rem; border: 1px solid var(--hairline); border-radius: 2px; background: var(--ground-2); }
.vtrack i { display: block; height: 100%; background: var(--gold-dim); border-radius: 1px; }
.chips { display: flex; flex-wrap: wrap; gap: .3rem; margin: .5rem 0 .2rem; }
/* a data-nosnippet wrapper must not change layout (it sits inside a flex row) */
.ns { display: contents; }
.lede { font-size: 1.02rem; }
.chips .chip { text-decoration: none; }
.nbrs { margin: .7rem 0 .3rem; }
.nbrs-t { font: .58rem var(--mono); letter-spacing: .08em; color: var(--ink-faint); margin: 0 0 .25rem; max-width: none; }
.nbrs ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: .15rem 1rem; }
.nbrs li { font-size: .9rem; line-height: 1.6; margin: 0; }
.nbrs .vmc { margin-left: .25rem; }
${CONCEPT_READER_LAYOUT ? `
.voice { font: .62rem var(--mono); color: var(--ink-faint); margin-left: .35rem; white-space: nowrap; }
.prov a { color: inherit; }
details.chk { display: inline; margin-left: .35rem; }
details.chk summary { display: inline; cursor: pointer; font: .58rem var(--mono); color: var(--ink-faint); list-style: none; }
details.chk summary::-webkit-details-marker { display: none; }
details.chk summary::before { content: "\\25B8\\FE0E "; }
details.chk[open] summary::before { content: "\\25BE\\FE0E "; }
details.chk[open] .cmeta { display: block; }
.top { margin: .6rem 0 .4rem; }
.top-t { font: .58rem var(--mono); letter-spacing: .08em; color: var(--ink-faint); margin: 0 0 .25rem; max-width: none; }
.trow { border-left: 2px solid var(--gold-dim); padding: .2rem 0 .2rem .7rem; margin: .45rem 0; }
.trow .tq { font-size: .85rem; line-height: 1.55; color: var(--ink-label); margin: .1rem 0 0; max-width: none; }
.trow .tmore { font: .6rem var(--mono); margin: .2rem 0 0; max-width: none; }
.trow .tmore a { color: var(--gold); text-decoration: none; }
.trow .tmore a:hover { text-decoration: underline; }
.crow:target { border-color: var(--gold-dim); }
.crow { scroll-margin-top: 6rem; }
` : ''}`
// A concept page whose node is a figure of one of the
// Rosarium pictures links to that picture on /opus. The figures are the
// picture's set in CLAIMS_SETS, the same sets /opus-claims reads; the closing
// panel's set is not a picture and gets no link.
const OPUS_PICTURE_OF = new Map()
if (EMIT_OPUS_PAGE) for (const [k, ids] of Object.entries(CLAIMS_SETS)) {
  if (!/^\d+$/.test(k)) continue
  for (const id of ids) OPUS_PICTURE_OF.set(id, [...(OPUS_PICTURE_OF.get(id) || []), Number(k)])
}
// v3.0.0 item 1: a concept page whose node has a checked Wikidata link names the
// item beside its other outward links. tools/linking/wikidata_links.json is the
// record; only figure links the checker accepted name a node, the same filter
// tools/query/export_rdf.py applies for skos:closeMatch. Nothing goes into
// atlas.json or the app.
const WIKIDATA_OF = new Map()
// The link line (2026-11-26) names the entry, "Wikidata: Lilith (Q180627)", from
// the label recorded in wikidata_links.json; an entry with no English label shows the number.
const WIKIDATA_LABEL = new Map()
for (const l of JSON.parse(readFileSync(here('../tools/linking/wikidata_links.json'), 'utf8')).links) {
  // a maintainer's decision, where there is one, counts over the check (export_rdf.link_accepted)
  if (l.kind !== 'figure' || !(l.decision ? l.decision.verdict === 'accept' && l.decision.decided_by : l.check === 'accept')) continue
  if (!/^Q[1-9][0-9]*$/.test(l.qid)) throw new Error(`wikidata_links.json: ${l.key} has a malformed QID ${l.qid}`)
  WIKIDATA_OF.set(l.key, l.qid)
  const label = (l.decision && l.decision.wikidata_label) || l.wikidata_label
  if (label && String(label).trim()) WIKIDATA_LABEL.set(l.key, String(label).trim())
}
// Concordance links (2026-11-13): a concept page whose node
// has a card on /concordance links to that card. The alchemical (laboratory)
// side of each bridge is its card; /concordance groups its pairs with the same
// function, so the two lists cannot drift.
const concordanceSides = (e) => {
  const lab = registerById[e.source] === 'laboratory' ? e.source : e.target
  return { lab, psy: lab === e.source ? e.target : e.source }
}
const CONCORDANCE_TERMS = new Set()
if (EMIT_CONCORDANCE_PAGE) {
  const bridgeEdge = new Map(atlasEdges.map(e => [e.id, e]))
  for (const id of bridges) CONCORDANCE_TERMS.add(concordanceSides(bridgeEdge.get(id)).lab)
}
if (EMIT_CONCEPT_PAGES) {
  const thinOut = [], thinKept = []
  const conceptFamIds = new Set(families.map(f => f.id))
  const conceptFamName = new Map(families.map(f => [f.id, f.name]))
  const conceptLabel = new Map(atlasNodes.map(n => [n.id, n.label]))
  const edgesByNode = new Map(atlasNodes.map(n => [n.id, []]))
  for (const e of atlasEdges) {
    if (edgesByNode.has(e.source)) edgesByNode.get(e.source).push(e)
    if (e.target !== e.source && edgesByNode.has(e.target)) edgesByNode.get(e.target).push(e)
  }

  // RULES #10 — the label beside each relation derives from that edge's own
  // record: byKind over the `by` field for a settled assignment, the state's
  // own name otherwise. No sentence on the page speaks for the rows.
  const provLabel = (f) => {
    if (!f) return 'no family record'
    if (f.state === 'family') return byKind(f.assigned_by)
    if (f.state === 'pending') return 'queued for a human ruling'
    if (f.state === 'not-a-relation') return 'ruled not a relation'
    return f.reason === 'text-undecided' ? 'text undecided' : 'no family carried'
  }

  // the fixed register note every concept page opens with — one claim about
  // what the page is, no stronger claim anywhere below it
  const registerNote = 'A machine checks each quotation against the source paragraph. ' +
    'A documented procedure assigns the relation families. The ' +
    '<a href="/method">method page</a> sets out what the checks cover and what they leave out.'

  const NS = CONCEPT_SEARCH_HEAD ? ' data-nosnippet' : ''
  // Google honours data-nosnippet on span, div and section only, so a
  // paragraph's interface text is wrapped in a span rather than marked itself
  const ns = (html) => CONCEPT_SEARCH_HEAD ? `<span class="ns" data-nosnippet>${html}</span>` : html
  const PENDING = '·pending', UNCLASSIFIED = '·unclassified'

  // spec-reader-v1, A1: the reader headings. They are interface, a way to
  // shelve the rows, and say nothing about any single edge; each row still
  // names its own family and how that family was assigned. Every family of
  // FAMILY_DEFINITIONS sits under exactly one heading, or the build stops.
  const READER_GROUPS = [
    ['what-it-is', 'What this is', ['classification', 'archetypal-identity', 'composition', 'structural-position', 'privation']],
    ['what-it-does', 'What it does, and what acts on it', ['psychic-effect', 'generation', 'dependence', 'instrumentality', 'telos', 'derivation']],
    ['how-it-appears', 'How it appears', ['symbolization', 'manifestation', 'personification', 'projection']],
    ['beside-or-against', 'What it is set beside or against', ['correspondence', 'opposition', 'union', 'separation', 'prefiguration', 'amplification', 'kinship']],
    ['how-it-changes', 'How it changes', ['transformation', 'sequence']],
    ['named-source', 'How a named source reads it', ['doctrinal-attribution']],
    ['not-yet-sorted', 'Not yet sorted', []]
  ]
  const readerGroupOf = new Map(READER_GROUPS.flatMap(([key, , fams]) => fams.map(f => [f, key])))
  if (CONCEPT_READER_LAYOUT) {
    const shelved = [...readerGroupOf.keys()].sort(), defined = [...conceptFamIds].sort()
    if (shelved.length !== readerGroupOf.size || shelved.join() !== defined.join()) {
      throw new Error(`reader headings: families shelved ${shelved.join(', ')} do not match the definitions ${defined.join(', ')}`)
    }
  }
  const readerKeyOf = (e) => e.family && e.family.state === 'family' && readerGroupOf.has(e.family.value)
    ? readerGroupOf.get(e.family.value) : 'not-yet-sorted'
  const VOICE_WORDS = { 'jung-asserts': 'Jung asserts', 'jung-reports-parallel': 'Jung reports a parallel', 'jung-quotes-source': 'Jung quotes a source' }
  const voiceOf = (r) => VOICE_WORDS[r.claim_type] || r.claim_type
  const relShown = (s) => String(s).replace(/-/g, ' ')
  const confRank = (c) => c === 'high' ? 0 : c === 'medium' ? 1 : 2
  const firstVol = (e) => [...e.volumes].sort(byVolume)[0]
  const byVolOf = (a, b) => (a === undefined) - (b === undefined) || (a === undefined ? 0 : byVolume(a, b))
  // most citations first, then high confidence, then volume order
  const byCitations = (a, b) => b.refs.length - a.refs.length || confRank(a.confidence) - confRank(b.confidence) ||
    byVolOf(firstVol(a), firstVol(b)) || a.id.localeCompare(b.id, 'en', { numeric: true })
  // the top block ranks by distinct passages (volume and paragraph), the count
  // its label names and its link shows
  const passageCount = (e) => new Set(e.refs.map(r => `${r.volume}\u00a7${r.paragraph}`)).size
  const byPassages = (a, b) => passageCount(b) - passageCount(a) || byCitations(a, b)
  // an edge's best quote: high confidence, Jung's own voice, then volume and paragraph order
  const bestRef = (e) => [...e.refs].sort((a, b) => confRank(a.confidence) - confRank(b.confidence) ||
    (b.claim_type === 'jung-asserts') - (a.claim_type === 'jung-asserts') ||
    byVolume(a.volume, b.volume) || Number(a.paragraph) - Number(b.paragraph))[0]
  let conceptCount = 0
  const headOverflow = { titles: [], descriptions: [] }
  const foldName = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim()
  // An English name for a Latin label (24 Nov 2026), only where the node's
  // own alias gives it and two model families agreed (web/english-names.json).
  const ENGLISH_NAMES = JSON.parse(readFileSync(here('./english-names.json'), 'utf8')).names
  const SEED_ALIASES = new Map(seed.nodes.map(n => [n.id, n.aliases || []]))
  for (const node of atlasNodes) {
    const edges = edgesByNode.get(node.id)
    // B4: the Latin form, unless it only repeats the label
    // ...and unless the label already carries it, as "Salt (Sal)" carries "Sal"
    const latinShown = !TITLE_BOTH_NAMES ? node.latin
      : (node.latin && !foldName(node.label).includes(foldName(node.latin)) ? node.latin : '')
    const refTotal = edges.reduce((a, e) => a + e.refs.length, 0)
    const vols = [...new Set(edges.flatMap(e => e.volumes))].sort(byVolume)
    derived(edges.length, refTotal)
    const passages = new Set(edges.flatMap(e => e.refs.map(r => `${r.volume}\u00a7${r.paragraph}`))).size
    derived(passages)

    const groups = new Map()
    for (const e of edges) {
      const key = e.family && e.family.state === 'family' ? e.family.value
        : e.family && e.family.state === 'pending' ? PENDING
        : UNCLASSIFIED
      if (!groups.has(key)) groups.set(key, [])
      groups.get(key).push(e)
    }
    const rank = (k) => k === PENDING ? 1 : k === UNCLASSIFIED ? 2 : 0
    const order = [...groups.keys()].sort((a, b) =>
      rank(a) - rank(b) || groups.get(b).length - groups.get(a).length || String(a).localeCompare(String(b)))

    // Release decision 5 for v3.0.0 (28 Nov 2026): a reference's correction_note
    // shows beside its audit stamp, in the atlas panel's words ("Correction: ..."),
    // here, in the reader rows below and on /record. The data is unchanged.
    const row = (e) => {
      const out = e.source === node.id
      const otherId = out ? e.target : e.source
      const rel = (e.relation_normalized && e.relation_normalized.relation) || e.relation
      const other = `<a class="ev" href="/concept-${otherId}">${esc(conceptLabel.get(otherId) || otherId)}</a>`
      const self = `<span class="ev">${esc(node.label)}</span>`
      const cites = e.refs.map(r =>
        `<li class="ev">CW ${esc(r.volume)} §${esc(r.paragraph)} — “${esc(r.quote)}”` +
        `${NS ? ' ' : ''}<span class="cmeta"${NS}>${esc(r.claim_type)} · checked by ${esc(checkerName(r.verified_by))} on ${esc(r.verified_date)}` +
        `${r.crossvendor_checked ? ` · cross-checked: ${esc(r.crossvendor_checked)}` : ''}` +
        `${r.correction_note ? ` · Correction: ${esc(r.correction_note)}` : ''}</span></li>`).join('\n')
      return `<div class="crow">
<div class="triple">${out ? self : other} <span class="rel ev">${esc(rel)}</span> ${out ? other : self} <span class="prov"${NS}>${esc(provLabel(e.family))}</span></div>
${e.refs.length ? `<ul class="cites">\n${cites}\n</ul>` : ''}
</div>`
    }

    const anchorOf = (key) => 'g-' + (key === PENDING ? 'pending' : key === UNCLASSIFIED ? 'unclassified' : key)
    const groupBlocks = order.map(key => {
      const heading = key === PENDING ? 'pending adjudication'
        : key === UNCLASSIFIED ? 'unclassified'
        : conceptFamIds.has(key)
          ? `<a href="/family-${key}">${esc(conceptFamName.get(key) || key)}</a>`
          : esc(key)
      return `<h2 class="cfam" id="${anchorOf(key)}">${heading}</h2>\n${groups.get(key).map(row).join('\n')}`
    }).join('\n')

    // I2 — the identity line: the node's standing by the /concepts counting
    // rule, the same rank the index prints.
    const provLine = `${ordinal(derived(conceptRankOf.get(node.id)))} most connected of ` +
      `${derived(atlasNodes.length)} concepts · ${edges.length} relation${edges.length === 1 ? '' : 's'}, ` +
      `${refTotal} citation${refTotal === 1 ? '' : 's'}, each checked against its paragraph` +
      `${vols.length ? ` across CW ${vols.join(', ')}` : ''}.`

    // I2 — the evidence-mix strip: this node's citations by volume, bars
    // proportional to its own deepest volume. Counts computed here; the strip
    // is interface, not evidence, so it stays outside class="ev".
    const volCounts = {}
    for (const e of edges) for (const r of e.refs) volCounts[r.volume] = (volCounts[r.volume] || 0) + 1
    const volMax = Math.max(1, ...Object.values(volCounts))
    const volStrip = Object.keys(volCounts).sort(byVolume).map(v =>
      `<span class="vm"><span class="vml">CW ${esc(v)}</span><span class="vtrack"><i style="width:${derived(Math.round(volCounts[v] / volMax * 100))}%"></i></span><span class="vmc">${derived(volCounts[v])}</span></span>`
    ).join('\n')

    // I2 — the family-mix chips: one per group below, in the groups' own
    // order, each anchoring to its heading.
    const chips = order.map(key => {
      const n = groups.get(key).length
      const label = key === PENDING ? 'pending' : key === UNCLASSIFIED ? 'unclassified' : (conceptFamName.get(key) || key)
      const cls = key === PENDING ? 'f-pend' : key === UNCLASSIFIED ? 'f-none' : 'f-ok'
      return `<a class="chip ${cls}" href="#${anchorOf(key)}">${esc(label)} ${derived(n)}</a>`
    }).join('\n')

    // The way onward (Damian, 2026-11-04): the eight concepts this one shares
    // the most citations with. Every name repeats a row below, so the block
    // adds no claim; the counts are computed here and stay interface.
    const neighbourById = new Map()
    for (const e of edges) {
      const otherId = e.source === node.id ? e.target : e.source
      if (otherId === node.id) continue
      if (!neighbourById.has(otherId)) neighbourById.set(otherId, { id: otherId, cites: 0, rels: 0 })
      const nb = neighbourById.get(otherId)
      nb.cites += e.refs.length
      nb.rels += 1
    }
    const labelOf = (id) => conceptLabel.get(id) || id
    const neighbours = [...neighbourById.values()]
      .sort((a, b) => b.cites - a.cites || b.rels - a.rels || labelOf(a.id).localeCompare(labelOf(b.id)))
      .slice(0, 8)
    const neighbourBlock = neighbours.length ? `<div class="nbrs"${NS}>
<p class="nbrs-t">most connected neighbours, by citations shared with this concept</p>
<ul>
${neighbours.map(nb => `<li><a class="ev" href="/concept-${nb.id}">${esc(labelOf(nb.id))}</a><span class="vmc">${derived(nb.cites)}</span></li>`).join('\n')}
</ul>
</div>` : ''

    // spec-seo-minor-v1, item 1: the lede says what the page is about, in
    // words a search result can show. Every count is computed (RULE 17);
    // "passages" are distinct (volume, paragraph) pairs, not references.
    const typeWord = String(node.type || 'concept').toLowerCase()
    const article = /^[aeiou]/.test(typeWord) ? 'an' : 'a'
    const count = (n, w) => `${derived(n)} ${w}${n === 1 ? '' : 's'}`
    const volList = vols.length ? ` (CW ${vols.join(', ')})` : ''
    const lede = `<p class="lede"><span class="ev">${esc(node.label)}</span> is ${article} ${esc(typeWord)} in C. G. Jung’s Collected Works.` +
      (edges.length ? ` The atlas holds ${count(edges.length, 'relation')} for it` +
        (passages ? `, drawn from ${count(passages, 'passage')} quoted with volume and paragraph${volList}` : '') + '.' : '') + '</p>'

    const pics = OPUS_PICTURE_OF.get(node.id) || []
    const opusLink = pics.length ? `<p>${ns(`<a href="/opus#picture-${pics[0]}">Shown in picture${pics.length > 1 ? 's' : ''} ${pics.map(n => derived(n)).join(' and ')} of the Rosarium →</a>`)}</p>\n` : ''
    const concLink = CONCORDANCE_TERMS.has(node.id) ? `<p>${ns(`<a href="/concordance#${node.id}">In the concordance →</a>`)}</p>\n` : ''
    const qid = WIKIDATA_OF.get(node.id)
    const wdLabel = WIKIDATA_LABEL.get(node.id)
    const wikidataLink = qid ? `<p class="meta">${ns(`Wikidata: <a href="https://www.wikidata.org/wiki/${qid}">${wdLabel ? `<span class="ev">${esc(wdLabel)}</span> (${qid})` : qid}</a>`)}</p>\n` : ''

    // spec-reader-v1, A1 and A7
    let readerBody = null
    if (CONCEPT_READER_LAYOUT) {
      const tripleOf = (e) => {
        const out = e.source === node.id
        const otherId = out ? e.target : e.source
        const rel = (e.relation_normalized && e.relation_normalized.relation) || e.relation
        const other = `<a class="ev" href="/concept-${otherId}">${esc(conceptLabel.get(otherId) || otherId)}</a>`
        const self = `<span class="ev">${esc(node.label)}</span>`
        return `${out ? self : other} <span class="rel ev" title="${esc(rel)}">${esc(relShown(rel))}</span> ${out ? other : self}`
      }
      const famTag = (e) => {
        const f = e.family
        const name = f && f.state === 'family' && conceptFamIds.has(f.value)
          ? `<a href="/family-${f.value}">${esc(conceptFamName.get(f.value) || f.value)}</a> · ` : ''
        return `<span class="prov"${NS}>${name}${esc(provLabel(f))}</span>`
      }
      const quoteHead = (r, voices) => `CW ${esc(r.volume)} §${esc(r.paragraph)}: “${esc(r.quote)}”` +
        ` <span class="voice"${NS}>${esc(voices)}</span>`
      // A7: an exact repeat (same volume, paragraph and quote) prints once,
      // with every check record kept in its fold
      const citeLines = (e) => {
        const same = new Map()
        for (const r of e.refs) {
          const k = `${r.volume}\u0000${r.paragraph}\u0000${r.quote}`
          if (!same.has(k)) same.set(k, [])
          same.get(k).push(r)
        }
        return [...same.values()].map(rs => {
          const voices = [...new Set(rs.map(voiceOf))].join(' / ')
          const records = rs.map(r => `<span class="cmeta"${NS}>${esc(r.claim_type)} · checked by ${esc(checkerName(r.verified_by))} on ${esc(r.verified_date)}` +
            `${r.crossvendor_checked ? ` · cross-checked: ${esc(r.crossvendor_checked)}` : ''}` +
            `${r.correction_note ? ` · Correction: ${esc(r.correction_note)}` : ''}</span>`).join('')
          return `<li class="ev">${quoteHead(rs[0], voices)} <details class="chk"><summary>${ns('checked')}</summary>${records}</details></li>`
        }).join('\n')
      }
      const readerRow = (e) => `<div class="crow" id="r-${e.id}">
<div class="triple">${tripleOf(e)} ${famTag(e)}</div>
${e.refs.length ? `<ul class="cites">\n${citeLines(e)}\n</ul>` : ''}
</div>`

      const shelves = READER_GROUPS
        .map(([key, heading]) => [key, heading, edges.filter(e => readerKeyOf(e) === key).sort(byCitations)])
        .filter(([, , rows]) => rows.length)
      const shelfBlocks = shelves.map(([key, heading, rows]) =>
        `<h2 class="cfam" id="g-${key}">${esc(heading)}</h2>\n${rows.map(readerRow).join('\n')}`).join('\n')
      const shelfChips = shelves.map(([key, heading, rows]) =>
        `<a class="chip ${key === 'not-yet-sorted' ? 'f-pend' : 'f-ok'}" href="#g-${key}">${esc(heading)} ${derived(rows.length)}</a>`).join('\n')

      // the opening line: every figure computed (RULE 17)
      const opening = `<p class="lede">${count(edges.length, 'relation')}` +
        (passages ? ` from ${count(passages, 'passage')}` : '') +
        (vols.length ? ` in CW ${vols.join(', ')}` : '') +
        ` · ${ordinal(derived(conceptRankOf.get(node.id)))} most connected of ${derived(atlasNodes.length)} concepts.</p>`
      // the most cited claims repeat rows below, so the block adds no claim;
      // a page with three relations or fewer shows them all below instead
      const top = edges.length > 3 ? [...edges].sort(byPassages).slice(0, 3) : []
      // each row links to its full row below, where every passage is quoted
      // with its check record
      const topBlock = top.length ? `<div class="top">
<p class="top-t"${NS}>claims with the most passages</p>
${top.map(e => { const r = bestRef(e), n = passageCount(e); return `<div class="trow"><div class="triple">${tripleOf(e)}</div>` +
  (r ? `<p class="tq ev">${quoteHead(r, voiceOf(r))}</p>` : '') +
  `<p class="tmore"${NS}><a href="#r-${e.id}">${derived(n)} ${n === 1 ? 'passage, quoted' : 'passages, each quoted'} below ↓</a></p></div>` }).join('\n')}
</div>` : ''

      readerBody = `<div class="titleband"><p class="eyebrow">${ns('concept')}</p>
<h1><span class="ev">${esc(node.label)}</span>${latinShown ? ` <em class="latin ev">${esc(latinShown)}</em>` : ''}</h1>
<p class="sub">${ns(`<span class="p-type">${esc(node.type)}${node.register ? ` · ${esc(node.register)}` : ''}</span>`)}</p></div>
${opening}
${topBlock}
<p class="meta">${ns('Quotations are mechanically checked against the source paragraph. The method is documented <a href="/method">here</a>.')}</p>
<p class="atlas-cta">${ns(`<a href="/atlas#/n/${node.id}">see its relations on the atlas →</a>`)}</p>
${opusLink}${concLink}${wikidataLink}${refTotal ? `<div class="vmix"${NS}>\n${volStrip}\n</div>` : ''}
${neighbourBlock}
${shelves.length > 1 ? `<p class="chips">${ns(`\n${shelfChips}\n`)}</p>` : ''}
${shelfBlocks}
<p class="meta">${ns(`<a href="/atlas#/n/${node.id}">open in the atlas</a> · <a href="/ledger">the ledger</a>`)}</p>`
    }

    const body = readerBody || `<div class="titleband"><p class="eyebrow">${ns('concept')}</p>
<h1><span class="ev">${esc(node.label)}</span>${latinShown ? ` <em class="latin ev">${esc(latinShown)}</em>` : ''}</h1>
<p class="sub">${ns(`<span class="p-type">${esc(node.type)}${node.register ? ` · ${esc(node.register)}` : ''}</span>`)}</p></div>
${CONCEPT_SEARCH_HEAD ? lede + '\n' : ''}<p class="meta">${ns(registerNote)}</p>
<p>${ns(provLine)}</p>
<p class="atlas-cta">${ns(`<a href="/atlas#/n/${node.id}">see its relations on the atlas →</a>`)}</p>
${opusLink}${concLink}${wikidataLink}${refTotal ? `<div class="vmix"${NS}>\n${volStrip}\n</div>` : ''}
${neighbourBlock}
${order.length > 1 ? `<p class="chips">${ns(`\n${chips}\n`)}</p>` : ''}
${groupBlocks}
<p class="meta">${ns(`<a href="/atlas#/n/${node.id}">open in the atlas</a> · <a href="/ledger">the ledger</a>`)}</p>`

    // spec-seo-minor-v1, item 1: a title that fits 60 and a description that
    // fits 155. A label shortens by dropping a trailing parenthetical, then by
    // cutting at the first ; , : or " / "; the brand is added only when it fits.
    const english = ENGLISH_NAMES[node.id] ? ENGLISH_NAMES[node.id].english : ''
    if (english && !(SEED_ALIASES.get(node.id) || []).includes(english)) throw new Error(`english-names.json: ${node.id} names "${english}", which is not one of its aliases`)
    const withEnglish = english ? `${node.label} (${english})` : ''
    const labelSteps = TITLE_BOTH_NAMES && latinShown ? [`${node.label} (${latinShown})`, node.label] : [node.label]
    if (withEnglish) labelSteps.unshift(withEnglish)
    const noParen = node.label.replace(/\s*\([^()]*\)\s*$/, '')
    if (noParen && noParen !== node.label) labelSteps.push(noParen)
    const cut = noParen.search(/;|,|:| \/ /)
    if (cut > 0) labelSteps.push(noParen.slice(0, cut).trim())
    let titleFull = null, titleLabel = node.label
    for (const v of labelSteps) {
      const base = `${v} in Jung’s Collected Works`
      if ((base + ' · The Symbolic World').length <= 60) { titleFull = base + ' · The Symbolic World'; titleLabel = v; break }
      if (base.length <= 60) { titleFull = base; titleLabel = v; break }
      // the English name is worth the shorter suffix: "Lapis philosophorum (philosophers’ stone) in Jung"
      if (v === withEnglish && `${v} in Jung`.length <= 60) { titleFull = `${v} in Jung`; titleLabel = v; break }
    }
    if (!titleFull) { titleLabel = labelSteps[labelSteps.length - 1]; titleFull = `${titleLabel} in Jung’s Collected Works`; headOverflow.titles.push(node.id) }
    const descOf = (v, withVols) => passages
      ? `${v} in C. G. Jung’s Collected Works: ${count(passages, 'passage')} quoted with volume and paragraph${withVols ? volList : ''}, ${passages === 1 ? '' : 'each '}machine-checked against the source text.`
      : `${v} in C. G. Jung’s Collected Works: ${count(edges.length, 'relation')} in a knowledge graph of the Collected Works.`
    const descSteps = [...(withEnglish ? [[withEnglish, true], [withEnglish, false]] : []),
      [node.label, true], [node.label, false], ...labelSteps.slice(withEnglish ? 2 : 1).map(v => [v, false])]
    let description = null, descLabel = node.label
    for (const [v, withVols] of descSteps) {
      const d = descOf(v, withVols)
      if (d.length <= 155) { description = d; descLabel = v; break }
    }
    if (withEnglish && descLabel !== withEnglish && passages) {
      // a shorter sentence that keeps the English name when the full one does not fit 155
      const d = `${withEnglish} in C. G. Jung’s Collected Works: ${count(passages, 'passage')} quoted and machine-checked against the source text.`
      if (d.length <= 155) { description = d; descLabel = withEnglish }
    }
    if (!description) { descLabel = labelSteps[labelSteps.length - 1]; description = descOf(descLabel, false); headOverflow.descriptions.push(node.id) }

    const conceptLd = CONCEPT_JSONLD ? `<script type="application/ld+json">${JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'DefinedTerm',
      name: node.label,
      ...((node.latin || english) ? { alternateName: [node.latin, english].filter(Boolean).length === 1
        ? (node.latin || english) : [node.latin, english].filter(Boolean) } : {}),
      url: `https://symbolicworld.observer/concept-${node.id}`,
      inDefinedTermSet: { '@type': 'DefinedTermSet', name: 'Concepts in The Symbolic World', url: 'https://symbolicworld.observer/concepts' }
    }).replace(/</g, '\\u003c')}</script>` : ''
    const conceptSlug = 'concept-' + node.id
    const thin = NOINDEX_THIN_CONCEPTS && passages < MIN_PASSAGES
    const kept = thin && THIN_CONCEPT_KEEP.includes(conceptSlug)
    if (thin && !kept) thinOut.push(conceptSlug)
    if (kept) thinKept.push(conceptSlug)
    registerPage({
      ...(thin && !kept ? { noindex: true } : {}),
      ...(SITEMAP_LASTMOD ? { lastmod: latestVerified(edges) } : {}),
      ...(CONCEPT_JSONLD ? { head: conceptLd } : {}),
      slug: 'concept-' + node.id,
      title: `${node.label} — ${node.type} in Jung’s Collected Works`,
      ...(CONCEPT_SEARCH_HEAD ? { titleFull } : {}),
      where: `concepts · ${node.label}`,
      nav: null, changefreq: 'weekly', priority: '0.3',
      description: CONCEPT_SEARCH_HEAD ? description
        : `${node.label} in Jung’s Collected Works: relations and verbatim, paragraph-referenced citations, machine-checked against the source text. Part of The Symbolic World, a knowledge graph of the Collected Works.`,
      style: styleConcept, body
    })
    // the label is evidence (one is the number 1330), so the copy contract reads
    // the title and description with it removed, as stripEvidence does in the body
    V2_COPY.push([`public/concept-${node.id}.html (generated)`, stripEvidence(body) +
      (CONCEPT_SEARCH_HEAD ? '\n' + titleFull.split(titleLabel).join('') + '\n' + description.split(descLabel).join('') : '')])
    conceptCount++
  }
  console.log(`concept pages: ${conceptCount} written, one per atlas node`)
  if (NOINDEX_THIN_CONCEPTS) {
    const ids = new Set(atlasNodes.map(n => 'concept-' + n.id))
    const stray = THIN_CONCEPT_KEEP.filter(s => !ids.has(s))
    if (stray.length) throw new Error(`THIN_CONCEPT_KEEP names no concept page: ${stray.join(', ')}`)
    console.log(`thin concepts: ${conceptCount - thinOut.length} in search, ${thinOut.length} noindex (under ${MIN_PASSAGES} passages), ${thinKept.length} kept by the list (${thinKept.join(', ') || 'none'})`)
  }
  if (CONCEPT_SEARCH_HEAD) {
    writeFileSync(here('./src/concept-head-overflow.json'), JSON.stringify(headOverflow, null, 1) + '\n')
    console.log(`concept heads: ${headOverflow.titles.length} titles over 60 after shortening` +
      `${headOverflow.titles.length ? ` (${headOverflow.titles.join(', ')})` : ''}; ${headOverflow.descriptions.length} descriptions over 155` +
      `${headOverflow.descriptions.length ? ` (${headOverflow.descriptions.join(', ')})` : ''}`)
  }
} else {
  console.log('concept pages: EMIT_CONCEPT_PAGES is false — none registered')
}

// --------------------------- /concepts index (spec-instrument-v1, stage I1) --
// One ranked table over every atlas node: the internal-linking hub for the
// concept pages (which carry nav: null and are otherwise reached only by URL).
// The two figures per row are computed here, from the same definition the
// concept pages print, and the definition itself is stated on the page. Sorting
// and the type filter are a small inline script over data attributes the build
// writes — the script computes nothing the build has not already computed.
const styleConceptsIndex = `
.csearch { margin: .8rem 0 .2rem; }
.cidx td.n { font-variant-numeric: tabular-nums; }
.cidx td.bar { width: 24%; min-width: 7rem; }
.cidx .bar i { display: block; height: .5rem; background: var(--gold-dim); border-radius: 2px; }
.cidx td, .cidx th { padding: .3rem .5rem; }
.ctrl button { font: .62rem var(--mono); letter-spacing: .05em; color: var(--ink-faint);
  background: none; border: 1px solid var(--hairline); border-radius: 99px;
  padding: .14rem .55rem; cursor: pointer; }
.ctrl button[aria-pressed="true"] { color: var(--gold); border-color: var(--gold-dim); }
.ctrl select { font: .66rem var(--mono); color: var(--ink-label); background: var(--surface);
  border: 1px solid var(--hairline); border-radius: 4px; padding: .14rem .3rem; }
`
if (EMIT_CONCEPTS_INDEX) {
  const perNode = conceptStats
  const ranked = conceptRanked
  const maxEdges = Math.max(...ranked.map(n => perNode.get(n.id).edges))
  const maxRefs = Math.max(...ranked.map(n => perNode.get(n.id).refs))
  const types = [...new Set(ranked.map(n => n.type))].sort()

  const rows = ranked.map((n, i) => {
    const t = perNode.get(n.id)
    const rb = derived(Math.round(t.edges / maxEdges * 100))
    const cb = derived(Math.round(t.refs / maxRefs * 100))
    derived(i + 1, t.edges, t.refs)
    return `<tr data-type="${esc(n.type)}"${n.latin ? ` data-l="${esc(n.latin)}"` : ''} data-r="${t.edges}" data-c="${t.refs}" data-rb="${rb}" data-cb="${cb}">
<td class="n">${i + 1}</td>
<td><a class="ev" href="/concept-${n.id}">${esc(n.label)}</a></td>
<td class="meta">${esc(n.type)}</td>
<td class="n">${t.edges}</td>
<td class="n">${t.refs}</td>
<td class="bar"><i style="width:${rb}%"></i></td>
</tr>`
  }).join('\n')

  const conceptsBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>Concepts</h1>
<p class="sub">Every concept in the graph ranked by its cited evidence.</p></div>
<p>${derived(atlasNodes.length)} concepts, ${derived(atlasEdges.length)} relations, ${derived(meta.counts.references)} citations.
Each row links to that concept's own page: its relations grouped by family, with
the verbatim, paragraph-referenced quotations behind each one.</p>
<p class="csearch"><input id="cq" class="std-search facet-filter" type="search" placeholder="find a concept: anima, lapis, mandala…" aria-label="find a concept by name" autocomplete="off" spellcheck="false"></p>
<p class="meta ctrl">rank by
<button data-k="r" aria-pressed="true">relations</button>
<button data-k="c" aria-pressed="false">citations</button>
&nbsp;·&nbsp; type <select id="tyf"><option value="">all</option>${types.map(t => `<option>${esc(t)}</option>`).join('')}</select></p>
<div class="tw"><table class="cidx"><thead>
<tr><th>#</th><th>concept</th><th>type</th><th>relations</th><th>citations</th><th></th></tr>
</thead><tbody>
${rows}
</tbody></table></div>
<p class="meta" id="cnone" hidden>No concept matches. The graph names each concept as Jung's translators do; try a shorter word.</p>
<script>
(() => {
  const tb = document.querySelector('.cidx tbody')
  const rows = [...tb.rows]
  const renumber = () => { let i = 0; for (const r of rows) if (!r.style.display) r.cells[0].textContent = ++i }
  const buttons = [...document.querySelectorAll('.ctrl button')]
  for (const btn of buttons) btn.addEventListener('click', () => {
    const k = btn.dataset.k
    for (const b of buttons) b.setAttribute('aria-pressed', String(b === btn))
    rows.sort((a, b) => Number(b.dataset[k]) - Number(a.dataset[k]))
    for (const r of rows) { tb.appendChild(r); r.querySelector('.bar i').style.width = r.dataset[k + 'b'] + '%' }
    renumber()
  })
  const tyf = document.getElementById('tyf'), cq = document.getElementById('cq'), none = document.getElementById('cnone')
  // umlauts match both ways: "Böhme" finds Boehme, "Brunhilde" finds Brünhilde
  const strip = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
  const expand = (s) => strip(s.toLowerCase().replace(/ä/g, 'ae').replace(/ö/g, 'oe').replace(/ü/g, 'ue'))
  for (const r of rows) { const s = r.cells[1].textContent + ' ' + (r.dataset.l || ''); r.dataset.k = strip(s) + ' | ' + expand(s) }
  const filter = () => {
    const ty = tyf.value, q1 = strip(cq.value), q2 = expand(cq.value)
    let shown = 0
    for (const r of rows) {
      const ok = (!ty || r.dataset.type === ty) && (!q1 || r.dataset.k.includes(q1) || r.dataset.k.includes(q2))
      r.style.display = ok ? '' : 'none'
      if (ok) shown++
    }
    none.hidden = shown > 0
    renumber()
  }
  tyf.addEventListener('change', filter)
  cq.addEventListener('input', filter)
})()
</script>`

  registerPage({
    slug: 'concepts', title: 'Concepts', where: 'concepts', nav: 'concepts', kind: 'records',
    changefreq: 'weekly', priority: '0.7',
    description: 'Every concept in The Symbolic World’s graph of Jung’s Collected Works, ranked by relations and citations, with a link to each concept’s page.',
    style: styleConceptsIndex, body: conceptsBody
  })
  V2_COPY.push(['public/concepts.html (generated)', stripEvidence(conceptsBody)])
  console.log(`concepts index: ${ranked.length} rows, ranked by relations (max ${maxEdges})`)
} else {
  console.log('concepts index: EMIT_CONCEPTS_INDEX is false — not registered')
}

// ------------------------------- /routes (spec-instrument-v1, stage I3) ----
// The beginner surface (Damian's ruling, 2026-10-13): routes sit in the menu
// before /query, which keeps the full filter set as the advanced surface. The
// page reads /graph.json and runs routesBetween from /query.js — the same
// module the panel and the CLI parity tests cover. Deep link: /routes?from&to.
if (ROUTES_IN_UI) {
  const routesStyle = `${EXAMPLES_CSS}
.filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: .7rem .9rem; margin-top: 1rem; }
.fld { display: flex; flex-direction: column; gap: .25rem; }
.fld label { font: .55rem var(--mono); letter-spacing: .14em; text-transform: uppercase; color: var(--ink-dim); }
.fld select { background: var(--panel); color: var(--ink); border: 1px solid var(--hairline);
  border-radius: 7px; padding: .42rem .6rem; font-family: var(--mono); font-size: .74rem; appearance: none; width: 100%; }
.fld .hint { font: .55rem var(--mono); color: var(--ink-dim); }
.runbtn { background: transparent; color: var(--gold); border: 1px solid var(--gold-dim);
  border-radius: 999px; padding: .34rem 1.1rem; font: .62rem var(--mono); letter-spacing: .1em; cursor: pointer; }
.fld > .runbtn { padding: .5rem 1.1rem; }
.route { border: 1px solid var(--hairline); border-radius: 8px; padding: .6rem .8rem; margin: .6rem 0; background: var(--surface); }
.rleg { padding: .3rem 0; }
.rleg + .rleg { border-top: 1px dashed var(--hairline); }
.rchain { font-size: .95rem; }
.rchain i { color: var(--gold); font-style: italic; }
.rchain .rarr { color: var(--edge-idle); }
.rcite { font-size: .82rem; color: var(--ink-faint); margin: .15rem 0 0 1rem; }
.rcite .rc { font: .58rem var(--mono); color: var(--gold-dim); }
.rcopy { background: none; border: 1px solid var(--hairline); border-radius: 99px; color: var(--ink-faint);
  font: .58rem var(--mono); letter-spacing: .05em; padding: .14rem .6rem; cursor: pointer; margin-top: .45rem; }
.rcopy:hover { color: var(--gold); border-color: var(--gold-dim); }
`

  // spec-reader-v1, A6: each example must find at least one route today
  let ROUTE_EXAMPLES_HTML = ''
  if (QUERY_EXAMPLES) {
    const pub = JSON.parse(readFileSync(here('./public/graph.json'), 'utf8'))
    const pubLabel = new Map(pub.nodes.map(n => [n.id, n.label || n.id]))
    const ROUTE_EXAMPLES = [['persona', 'mandala'], ['trickster', 'the-self'], ['lapis', 'the-self']]
    for (const [from, to] of ROUTE_EXAMPLES) {
      if (!routesBetween(pub, from, to, 3, 50).length) { console.error(`ROUTES EXAMPLE: ${from} to ${to} finds no route — refusing to offer it.`); process.exit(1) }
    }
    ROUTE_EXAMPLES_HTML = `<p class="examples">${ns0(`examples: ${ROUTE_EXAMPLES.map(([from, to]) =>
      `<a href="/routes?from=${from}&amp;to=${to}">${esc(pubLabel.get(from))} to ${esc(pubLabel.get(to))}</a>`).join(' · ')}`)}</p>\n`
  }
  const routesBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>Routes</h1>
<p class="sub">The chains of cited claims between any two concepts.</p></div>
<p>Pick two concepts and see the chains of claims that connect them.</p>
<div class="filters">
  <div class="fld"><label for="r-from">from</label><select id="r-from"></select><span class="hint">any concept in the graph</span></div>
  <div class="fld"><label for="r-to">to</label><select id="r-to"></select><span class="hint">routes run both ways; arrows show each claim's own direction</span></div>
  <div class="fld"><label aria-hidden="true">&nbsp;</label><button class="runbtn" type="button" id="runroutes" style="margin:0">find routes</button></div>
</div>
${ROUTE_EXAMPLES_HTML}<div class="routes" id="routes"><p class="dim" id="status">Reading the dataset…</p></div>
<p class="meta">Every leg is one claim with its paragraph and quote. The <a href="/query">query panel</a> carries the full filter set.</p>`

  const routesHead = `<script type="module">
import { routesBetween, labelIndex } from '/query.js'
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c])
let graph = null, labels = {}
const HOPS = 3, ROUTE_CAP = 50, ALT_DRAWN = 24
function routeLeg (hop, cur) {
  const e = hop.edge
  const a = esc(labels[cur] || cur), b = esc(labels[hop.next] || hop.next)
  const chain = hop.reversed
    ? a + ' <span class="rarr">\\u25c0\\u2500\\u2500</span> <i>' + esc(e.relation) + '</i> <span class="rarr">\\u2500\\u2500</span> ' + b
    : a + ' <span class="rarr">\\u2500\\u2500</span> <i>' + esc(e.relation) + '</i> <span class="rarr">\\u2500\\u2500\\u25b6</span> ' + b
  const cites = (e.references || []).map(r => '<div class="rcite"><span class="rc">CW ' + esc(r.volume) + ' \\u00a7' + esc(r.paragraph) + '</span> \\u2014 \\u201c' + esc(r.quote) + '\\u201d</div>').join('')
  return '<div class="rleg"><span class="rchain">' + chain + '</span>' + cites + '</div>'
}
function routeText (legs, from) {
  let cur = from
  const lines = []
  for (const hop of legs) {
    const e = hop.edge
    lines.push((labels[cur] || cur) + (hop.reversed ? ' <-[' : ' -[') + e.relation + (hop.reversed ? ']- ' : ']-> ') + (labels[hop.next] || hop.next))
    for (const r of e.references || []) lines.push('  CW ' + r.volume + ' \\u00a7' + r.paragraph + ' \\u2014 \\u201c' + r.quote + '\\u201d')
    cur = hop.next
  }
  return lines.join('\\n')
}
function drawRoute (legs, from, idx) {
  let cur = from, h = ''
  for (const hop of legs) { h += routeLeg(hop, cur); cur = hop.next }
  return '<div class="route">' + h + '<button class="rcopy" type="button" data-ri="' + idx + '">copy as citation list</button></div>'
}
let foundRoutes = [], routeFrom = ''
function runRoutes () {
  const from = $('r-from').value, to = $('r-to').value
  const out = $('routes')
  if (!from || !to) { out.innerHTML = '<p class="dim">Pick both ends.</p>'; return }
  if (from === to) { out.innerHTML = '<p class="dim">Pick two different concepts.</p>'; return }
  foundRoutes = routesBetween(graph, from, to, HOPS, ROUTE_CAP); routeFrom = from
  if (!foundRoutes.length) {
    out.innerHTML = '<p class="dim">No cited claim surveyed between these within ' + HOPS + ' hops. Extraction is per sentence; absence is not evidence.</p>'
    return
  }
  let html = drawRoute(foundRoutes[0], from, 0)
  if (foundRoutes.length > 1) {
    const alts = foundRoutes.slice(1, 1 + ALT_DRAWN).map((legs, i) => drawRoute(legs, from, i + 1)).join('')
    html += '<details class="disclose"><summary>' + (foundRoutes.length - 1) + ' other route' + (foundRoutes.length === 2 ? '' : 's') + ' within ' + HOPS + ' hops' + (foundRoutes.length >= ROUTE_CAP ? ' (search capped at ' + ROUTE_CAP + ')' : '') + '<span class="more">show them</span></summary>' + alts + (foundRoutes.length - 1 > ALT_DRAWN ? '<p class="dim">first ' + ALT_DRAWN + ' alternates drawn</p>' : '') + '</details>'
  }
  out.innerHTML = html
}
$('routes').addEventListener('click', (ev) => {
  const btn = ev.target.closest('button[data-ri]')
  if (!btn) return
  const text = routeText(foundRoutes[Number(btn.dataset.ri)], routeFrom)
  const done = () => { btn.textContent = 'copied'; setTimeout(() => { btn.textContent = 'copy as citation list' }, 1500) }
  const fallback = () => { const t = document.createElement('textarea'); t.value = text; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); done() }
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback)
  else fallback()
})
$('runroutes').addEventListener('click', runRoutes)
fetch('/graph.json').then(r => r.json()).then(g => {
  graph = g
  labels = labelIndex(graph)
  const ropts = graph.nodes.map(n => [n.id, n.label || n.id]).sort((a, b) => String(a[1]).localeCompare(String(b[1])))
  for (const id of ['r-from', 'r-to'])
    $(id).innerHTML = '<option value="">pick\\u2026</option>' + ropts.map(([v, l]) => '<option value="' + esc(v) + '">' + esc(l) + '</option>').join('')
  $('status').textContent = 'Pick two concepts and find routes.'
  const qp = new URLSearchParams(location.search)
  if (qp.get('from') && qp.get('to')) { $('r-from').value = qp.get('from'); $('r-to').value = qp.get('to'); runRoutes() }
}).catch(err => { $('status').textContent = 'The dataset did not load: ' + err })
</script>`

  registerPage({
    slug: 'routes', title: 'Routes', where: 'routes', nav: 'routes', kind: 'records',
    changefreq: 'weekly', priority: '0.6',
    description: 'Trace the chains of cited claims connecting any two concepts in Jung’s Collected Works, shortest first, every leg quoted, in The Symbolic World’s graph.',
    style: routesStyle, body: routesBody, head: routesHead
  })
  V2_COPY.push(['public/routes.html (generated)', stripEvidence(routesBody)])
  console.log('routes page: written (beginner surface; the search ships in query.js)')
} else {
  console.log('routes page: ROUTES_IN_UI is false — not registered')
}

// ------------------------------------------------- V2-R4 · /query ---------
// The query panel runs the kg_query semantics in the browser: web/query-semantics.mjs
// is copied verbatim to public/query.js, the declarations travel with it, and the
// page reads the published dataset at /graph.json. Nothing is recomputed here that
// the CLI computes differently — the CLI stays the reference implementation, and
// tests/test_site_generators.py compares the two on real filters.
if (DECL) {
  const declOut = JSON.stringify({
    _emitted_by: 'web/build-atlas.mjs from pipeline/family/relation_declarations.json',
    ...DECL
  })
  writeFileSync(here('./src/relation_declarations.json'), declOut)
  writeFileSync(here('./public/relation_declarations.json'), declOut)

  // Item 17 (editorial ruling, 2026-08-13): the identity walk is kept, not
  // deleted, and is not exposed in this release's UI. The tool keeps it
  // (tools/query/kg_query.py --walk), its tests keep it, and docs/QUERY.md
  // records it as not currently exposed. Re-enable by setting this to true.
  const WALK_IN_UI = false

  const semantics = readFileSync(here('./query-semantics.mjs'), 'utf8')
  writeFileSync(here('./public/query.js'), semantics)

  // The walk's header is not restated here: it is lifted out of kg_query.py, so
  // the page cannot promise a limit the tool has stopped honouring.
  const cliSrc = readFileSync(here('../tools/query/kg_query.py'), 'utf8')
  const headerMatch = cliSrc.match(/WALK_HEADER = \(\n([\s\S]*?)\n\)/)
  const identityMatch = cliSrc.match(/IDENTITY_FAMILY = "([^"]+)"/)
  if (!headerMatch || !identityMatch) {
    console.error('QUERY PAGE: cannot lift WALK_HEADER / IDENTITY_FAMILY out of tools/query/kg_query.py. ' +
      'The page states the walk\'s limits in the tool\'s own words, so the build refuses to invent them.')
    process.exit(1)
  }
  const walkHeader = (headerMatch[1].match(/"([^"]*)"/g) || [])
    .map(s => s.slice(1, -1)).join('').replace(/\\n/g, ' ').replace(/\s+/g, ' ')
    .replace('{family}', identityMatch[1]).trim()

  // the CLI's receipts footer, in the CLI's own format
  const tally = {}
  for (const e of seed.edges) {
    const st = (e.relation_family || {}).state || 'unrecorded'
    tally[st] = (tally[st] || 0) + 1
  }
  const order = ['assigned', 'pending-adjudication', 'no-family', 'text-undecided']
  const tallyParts = order.filter(k => k in tally).map(k => `${tally[k]} ${k}`)
    .concat(Object.keys(tally).sort().filter(k => !order.includes(k)).map(k => `${tally[k]} ${k}`))
  const receiptsFooter = `graph state: ${seed.nodes.length} nodes / ${seed.edges.length} edges; ` +
    `families ${tallyParts.join(', ')}; seed.json sha256:${seedDigest.slice(0, 12)}; ` +
    `declarations relation_declarations.json from FAMILY_DEFINITIONS ` +
    `${(DECL.transcribed_from || {}).document_version || '?'}, ${activeDecls.length} active`
  derived(seed.nodes.length, seed.edges.length, ...Object.values(tally), activeDecls.length)

  // spec-reader-v1, A6: each example must return rows today
  let QUERY_EXAMPLES_HTML = ''
  if (QUERY_EXAMPLES) {
    const pub = JSON.parse(readFileSync(here('./public/graph.json'), 'utf8'))
    const QUERY_EXAMPLE_LIST = [
      ['“shadow” in the quotes of CW 9ii', { quote: 'shadow', volume: '9ii' }],
      ['Mercurius as subject, in the symbolization family', { family: 'symbolization', subject: 'mercurius' }],
      ['Jung quoting a source, in CW 11', { claim_type: 'jung-quotes-source', volume: '11' }]
    ]
    for (const [label, f] of QUERY_EXAMPLE_LIST) {
      if (!querySelect(pub, DECL, { closure: false, ...f }).length) { console.error(`QUERY EXAMPLE: "${label}" returns no rows — refusing to offer it.`); process.exit(1) }
    }
    QUERY_EXAMPLES_HTML = `<p class="examples">${ns0(`examples: ${QUERY_EXAMPLE_LIST.map(([label, f]) =>
      `<a href="/query?${Object.entries(f).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&amp;')}">${esc(label)}</a>`).join(' · ')}`)}</p>\n`
  }
  // v2.4.0 (Damian, 11 Nov: subject, object and relation as you type, and a
  // dropdown for provenance). Relation suggests every verbatim and normalized
  // string in the graph; provenance offers the kinds of record the graph
  // holds, each matched as the start of relation_family.by, with its count.
  const QUERY_RELATIONS = [...new Set([...seed.edges.map(e => e.relation),
    ...seed.edges.map(e => (e.relation_normalized || {}).relation).filter(Boolean)])].sort()
  // each label's count is what the filter returns for it (the filter matches
  // part of the record, so a kind can also catch a record that mentions it)
  const provKinds = new Set(seed.edges.map(e => String((e.relation_family || {}).by || '').split(' (')[0]).filter(Boolean))
  const pubForProv = JSON.parse(readFileSync(here('./public/graph.json'), 'utf8'))
  // Each label gives the records of its own kind first, the count /method and
  // /families give; where the filter also catches records that only mention the
  // kind (human-adjudication catches the precedent drawn from a ruling), the
  // label says how many, so the list it returns still matches the label.
  const kindOf = (e) => String((e.relation_family || {}).by || '').split(' (')[0]
  const QUERY_PROVENANCE = [...provKinds].map(k => {
    const n = querySelect(pubForProv, DECL, { closure: false, provenance: k }).length
    const own = seed.edges.filter(e => kindOf(e) === k).length
    return [k, n, own]
  }).sort((a, b) => b[1] - a[1])
  derived(...QUERY_PROVENANCE.flatMap(([, n, own]) => [n, own, n - own]))
  const provLabel = ([k, n, own]) => n === own ? `${k} (${n})` : `${k} (${own}, and ${n - own} that mention${n - own === 1 ? 's' : ''} it)`
  const queryBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>Query the graph</h1>
<p class="sub">Filter the claims by volume, family, voice and the words in their quotes.</p></div>
${QUERY_EXAMPLES_HTML}
<div class="filters" id="filters">
  <div class="fld"><label for="f-family">family</label><select id="f-family"></select><span class="hint" id="h-family"></span></div>
  <div class="fld"><label for="f-state">state</label><select id="f-state"></select><span class="hint">assigned, or one of the three ways an edge carries no family</span></div>
  <div class="fld"><label for="f-subject">subject</label><input id="f-subject" placeholder="any" list="concept-list" autocomplete="off"><span class="hint">${QUERY_EXAMPLES ? 'a concept’s id, or part of its name' : 'node id, else substring of an id or a label'}</span></div>
  <div class="fld"><label for="f-object">object</label><input id="f-object" placeholder="any" list="concept-list" autocomplete="off"><span class="hint">same matching rule as subject</span></div>
  <div class="fld"><label for="f-volume">volume</label><select id="f-volume"></select><span class="hint">a reference cites this CW volume</span></div>
  <div class="fld"><label for="f-claim_type">claim type</label><select id="f-claim_type"></select><span class="hint">${QUERY_EXAMPLES ? 'whose voice the quote is in' : 'read off the reference, not the edge'}</span></div>
  <div class="fld"><label for="f-provenance">provenance</label><select id="f-provenance"><option value="">any</option>${QUERY_PROVENANCE.map((p) => `<option value="${esc(p[0])}">${esc(provLabel(p))}</option>`).join('')}</select><span class="hint">${QUERY_EXAMPLES ? 'part of the record of the family’s assignment' : 'substring of relation_family.by'}</span></div>
  <div class="fld"><label for="f-relation">relation</label><input id="f-relation" placeholder="verbatim or normalized" list="relation-list" autocomplete="off"><span class="hint" id="h-normalized"></span></div>${EMIT_QUOTE_SEARCH ? `
  <datalist id="concept-list"></datalist>
  <datalist id="relation-list">${QUERY_RELATIONS.map(r => `<option value="${esc(r)}">`).join('')}</datalist>
  <div class="fld"><label for="f-quote">quote contains</label><input id="f-quote" placeholder="words, or a &quot;phrase&quot;"><span class="hint">words inside the graph's own verbatim quotes, 25 words at most. This does not search the corpus.</span></div>` : ''}
</div>

<div class="toggles">
  <label class="tog"><input type="checkbox" id="t-closure"> closure: add the rows the active declarations license</label>
  <label class="tog"><input type="checkbox" id="t-quotes" checked> quotes: the graph's own excerpts</label>
  <button class="runbtn" type="button" id="run">run</button>
</div>

<div class="rows" id="rows"><p class="dim" id="status">Reading the dataset…</p></div>
<div class="receipts"><b>receipts</b><span id="receipts">${esc(receiptsFooter)}</span></div>
${WALK_IN_UI ? `<h2>Identity walk</h2>
<div class="callout"><p id="walkhead" class="ev">${esc(walkHeader)}</p></div>
<div class="filters" style="margin-top:.8rem">
  <div class="fld"><label for="w-start">start node</label><input id="w-start" placeholder="mercurius"><span class="hint">node id, else substring of an id or a label</span></div>
  <div class="fld"><label for="w-depth">depth</label><select id="w-depth"><option>1</option><option selected>2</option><option>3</option></select><span class="hint">a budget, not a measure of closeness</span></div>
  <div class="fld"><label aria-hidden="true">&nbsp;</label><button class="runbtn" type="button" id="runwalk" style="margin:0">walk</button></div>
</div>
<div class="walk" id="walk"></div>` : ''}
<script>
// v2.4.0 (Damian: "/query autocomplete is Friday please"): the subject and
// object fields suggest concepts as you type. The names load from
// /concept-names.json the first time either field takes focus; each
// suggestion fills in the concept's id, which the filter matches exactly.
(function(){var dl=document.getElementById('concept-list'),done=false;
function load(){if(done)return;done=true;fetch('/concept-names.json').then(function(r){return r.json()}).then(function(d){
var f=document.createDocumentFragment();d.concepts.forEach(function(c){var o=document.createElement('option');o.value=c[0];o.label=c[1]+(c[2]&&c[2]!==c[1]?' ('+c[2]+')':'');f.appendChild(o)});dl.appendChild(f)}).catch(function(){done=false})}
['f-subject','f-object'].forEach(function(id){var el=document.getElementById(id);if(el)el.addEventListener('focus',load)})})();
</script>
`

  const queryStyle = `${EXAMPLES_CSS}
.filters { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: .7rem .9rem; margin-top: 1rem; }
.fld { display: flex; flex-direction: column; gap: .25rem; }
.fld label { font: .55rem var(--mono); letter-spacing: .14em; text-transform: uppercase; color: var(--ink-dim); }
.fld input, .fld select { background: var(--panel); color: var(--ink); border: 1px solid var(--hairline);
  border-radius: 7px; padding: .42rem .6rem; font-family: var(--serif); font-size: .88rem; appearance: none; width: 100%; }
.fld select { font-family: var(--mono); font-size: .74rem; }
.fld .hint { font: .55rem var(--mono); color: var(--ink-dim); }
.toggles { display: flex; flex-wrap: wrap; gap: 1.1rem; align-items: center; margin: .95rem 0 .2rem;
  padding-top: .8rem; border-top: 1px solid var(--hairline); }
.tog { display: flex; align-items: center; gap: .45rem; font: .62rem var(--mono); color: var(--ink-label); cursor: pointer; }
.tog input { accent-color: var(--gold-dim); width: .85rem; height: .85rem; }
.runbtn { margin-left: auto; background: transparent; color: var(--gold); border: 1px solid var(--gold-dim);
  border-radius: 999px; padding: .34rem 1.1rem; font: .62rem var(--mono); letter-spacing: .1em; cursor: pointer; }
.fld > .runbtn { padding: .5rem 1.1rem; }
.rows { margin-top: 1rem; border-top: 1px solid var(--hairline); }
.row { padding: .55rem .2rem .55rem .55rem; border-bottom: 1px solid var(--hairline); }
.row .triple { display: flex; flex-wrap: wrap; align-items: baseline; gap: .45rem; font-size: .96rem; }
.row .rel { color: var(--gold); font-style: italic; }
.row .cite { font: .6rem var(--mono); color: var(--gold-dim); }
.row .quote { font-size: .85rem; color: var(--ink-faint); margin-top: .22rem; }${EMIT_QUOTE_SEARCH ? `
.row .quote mark { background: none; color: var(--gold); font-weight: 600; }` : ''}
.row.derived { border-left: 3px dashed var(--m-motif); background: rgba(139,150,165,.05);
  border-radius: 0 6px 6px 0; padding-left: .7rem; }
.row .prov { font: .58rem var(--mono); color: var(--m-motif); margin-top: .24rem; }
.c-derived { color: var(--m-motif); border-color: var(--m-motif); border-style: dashed; }
.rowcount { font: .62rem/1.7 var(--mono); color: var(--ink-faint); padding: .55rem .2rem; }
.walk .depth { font: .56rem var(--mono); letter-spacing: .16em; text-transform: uppercase; color: var(--gold-dim); margin: .9rem 0 .35rem; }
.hop { display: flex; flex-wrap: wrap; align-items: baseline; gap: .4rem; padding: .3rem 0 .3rem .9rem; border-left: 1px solid var(--hairline); font-size: .9rem; }
.hop .arrow { color: var(--edge-idle); }
.hop .via { font: .6rem var(--mono); color: var(--ink-dim); }
.hop .rel { color: var(--gold); font-style: italic; }
.hop .cite { font: .6rem var(--mono); color: var(--gold-dim); }
.hop .against { font: .56rem var(--mono); color: var(--m-motif); }
`

  // The page's own script. It renders; the semantics live in query.js.
  const ROW_CAP = 300
  derived(ROW_CAP)
  const queryHead = `<script type="module">
import { select, labelIndex, effectiveRelation, derivedRows, byVolume${EMIT_QUOTE_SEARCH ? ', quoteTerms, quoteMatches' : ''}${WALK_IN_UI ? ', walk, identityEdges' : ''} } from '/query.js'

const ROW_CAP = ${ROW_CAP}
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c])
let graph = null, decls = null, labels = {}

const cite = (refs) => refs.map(r => 'CW ' + r.volume + ' \\u00a7' + r.paragraph).join(', ')
const firstQuote = (refs) => { for (const r of refs) if (r.quote) return r.quote; return '' }

function fill (id, values, allLabel) {
  const el = $(id)
  el.innerHTML = '<option value="">' + allLabel + '</option>' +
    values.map(([v, n]) => '<option value="' + esc(v) + '">' + esc(v) + (n === null ? '' : ' \\u00b7 ' + n) + '</option>').join('')
}

function tallyBy (fn) {
  const t = new Map()
  for (const e of graph.edges) { const k = fn(e); if (k !== null && k !== undefined && k !== '') t.set(k, (t.get(k) || 0) + 1) }
  return [...t.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])))
}

function ready () {
  labels = labelIndex(graph)
  // families alphabetically (ruled at the v2.0 review); the other lists stay by count
  const fams = tallyBy(e => (e.relation_family || {}).value).sort((a, b) => String(a[0]).localeCompare(String(b[0])))
  fill('f-family', fams, 'any family')
  $('h-family').textContent = fams.length + ' families hold at least one assigned relation'
  fill('f-state', tallyBy(e => (e.relation_family || {}).state), 'any state')
  const vols = new Map(); const cts = new Map()
  for (const e of graph.edges) for (const r of (e.references || [])) {
    vols.set(String(r.volume), (vols.get(String(r.volume)) || 0) + 1)
    if (r.claim_type) cts.set(r.claim_type, (cts.get(r.claim_type) || 0) + 1)
  }
  // V2-R8 — volumes read in collection order, never by frequency or as strings
  fill('f-volume', [...vols.entries()].sort((a, b) => byVolume(a[0], b[0])), 'any volume')
  fill('f-claim_type', [...cts.entries()].sort((a, b) => b[1] - a[1]), 'any claim type')
  const normalized = graph.edges.filter(e => e.relation_normalized && e.relation_normalized.relation).length
  $('h-normalized').textContent = normalized + ' relations carry a normalized string beside the verbatim one'
  $('status').textContent = 'Ready. Run with no filter to read the whole graph.'${QUERY_EXAMPLES ? `
  // spec-reader-v1, A6: a link can fill the form; the run below then uses it
  const qp = new URLSearchParams(location.search)
  for (const k of ['family', 'state', 'subject', 'object', 'volume', 'claim_type', 'provenance', 'relation'${EMIT_QUOTE_SEARCH ? ", 'quote'" : ''}]) {
    if (qp.has(k) && $('f-' + k)) $('f-' + k).value = qp.get(k)
  }` : ''}
  run()
}

function filters () {
  const f = { closure: $('t-closure').checked }
  for (const k of ['family', 'state', 'subject', 'object', 'volume', 'claim_type', 'provenance']) f[k] = $('f-' + k).value.trim()
  f.relation = $('f-relation').value.trim()${EMIT_QUOTE_SEARCH ? `
  f.quote = $('f-quote').value.trim()
  // the quotes are what the search read, so they come on with the field
  if (quoteTerms(f.quote).length) $('t-quotes').checked = true` : ''}
  return f
}

${EMIT_QUOTE_SEARCH ? `// The quote shown is the one that matched, with every term marked. Matching
// is accent-insensitive, so the marks are placed through a map from the
// normalised text back to the original characters.
function matchedQuote (refs, terms) {
  for (const r of refs) if (r.quote && quoteMatches([r], terms)) return r.quote
  return firstQuote(refs)
}
function markTerms (quote, terms) {
  const chars = [...quote], norm = [], back = []
  chars.forEach((ch, i) => {
    for (const n of ch.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase()) { norm.push(n); back.push(i) }
  })
  const text = norm.join(''), hits = chars.map(() => false)
  for (const term of terms) {
    let at = text.indexOf(term)
    while (at >= 0) { for (let k = at; k < at + term.length; k++) hits[back[k]] = true; at = text.indexOf(term, at + 1) }
  }
  let out = '', open = false
  chars.forEach((ch, i) => {
    if (hits[i] && !open) { out += '<mark>'; open = true }
    if (!hits[i] && open) { out += '</mark>'; open = false }
    out += esc(ch)
  })
  return out + (open ? '</mark>' : '')
}
` : ''}function rowHtml (row) {
  const derivedRow = row.origin !== 'graph'${EMIT_QUOTE_SEARCH ? `
  const terms = quoteTerms($('f-quote').value.trim())
  const q = $('t-quotes').checked ? (terms.length ? matchedQuote(row.references, terms) : firstQuote(row.references)) : ''
  const qHtml = terms.length && q ? markTerms(q, terms) : esc(q)` : `
  const q = $('t-quotes').checked ? firstQuote(row.references) : ''`}
  return '<div class="row' + (derivedRow ? ' derived' : '') + '">' +
    '<div class="triple"><span>' + esc(labels[row.subject] || row.subject) + '</span> ' +
    '<span class="rel">' + esc(row.relation) + '</span> ' +
    '<span>' + esc(labels[row.object] || row.object) + '</span> ' +
    '<span class="cite">' + esc(cite(row.references)) + '</span>' +
    '<span class="chip ' + (row.family ? 'f-ok' : 'f-none') + '">' + esc(row.family || ('unclassified(' + (row.state || 'unrecorded') + ')')) + '</span>' +
    (derivedRow ? '<span class="chip c-derived">derived row \\u00b7 not an edge</span>' : '') +
    '</div>' +
    (q ? '<div class="quote">\\u201c' + ${EMIT_QUOTE_SEARCH ? 'qHtml' : 'esc(q)'} + '\\u201d</div>' : '') +
    (derivedRow ? '<div class="prov">' + esc(row.origin) + ' of ' + esc(row.derived_from.subject + ' ' + row.derived_from.relation + ' ' + row.derived_from.object) + '</div>' : '') +
    '</div>'
}

function run () {
  const f = filters()
  const rows = select(graph, decls, f)
  const stored = rows.filter(r => r.origin === 'graph').length
  const derivedCount = rows.length - stored
  const shown = rows.slice(0, ROW_CAP)
  const closureAll = f.closure ? derivedRows(graph, decls).length : null
  $('rows').innerHTML = shown.map(rowHtml).join('') +
    '<div class="rowcount"><b>' + stored + '</b> stored edges' +
    (f.closure ? ', +' + derivedCount + ' derived' : '') + '. ' +
    (rows.length > ROW_CAP ? 'The first ' + ROW_CAP + ' rows are drawn; narrow the filters, or run the same query on the command line for the whole set. ' : '') +
    (closureAll !== null ? 'Closure over the whole graph reads ' + closureAll + ' derived rows from ' + graph.edges.length + ' stored edges. ' : '') +
    'A copied number is an edge count: derived rows are readings of those edges in the other direction, not additions to them.</div>'
}

${WALK_IN_UI ? `function runWalk () {
  const needle = $('w-start').value.trim()
  const depth = Number($('w-depth').value)
  const out = $('walk')
  if (!needle) { out.innerHTML = '<p class="dim">Name a start node.</p>'; return }
  const ids = Object.keys(labels)
  let start = ids.includes(needle) ? needle : ids.find(id => id.toLowerCase() === needle.toLowerCase())
  if (!start) start = ids.filter(id => id.toLowerCase().includes(needle.toLowerCase()) || String(labels[id]).toLowerCase().includes(needle.toLowerCase())).sort()[0]
  if (!start) { out.innerHTML = '<p class="dim">No node matches that.</p>'; return }
  const levels = walk(graph, start, depth)
  const family = identityEdges(graph).length
  let html = '<p class="meta">start: ' + esc(labels[start] || start) + ' (' + esc(start) + ') \\u00b7 depth ' + depth +
    ' \\u00b7 ' + family + ' edges carry the identity family</p>'
  let hops = 0
  for (const level of levels) {
    if (!level.length) continue
    html += '<div class="depth">depth ' + level[0].depth + '</div>'
    for (const hop of level) {
      hops++
      html += '<div class="hop"><span>' + esc(labels[hop.from] || hop.from) + '</span><span class="arrow">\\u2192</span>' +
        '<span>' + esc(labels[hop.to] || hop.to) + '</span>' +
        '<span class="via">via ' + esc(labels[hop.edge.subject] || hop.edge.subject) + ' <span class="rel">' + esc(hop.edge.relation) + '</span> ' + esc(labels[hop.edge.object] || hop.edge.object) + '</span>' +
        '<span class="cite">' + esc(cite(hop.references)) + '</span>' +
        (hop.direction === 'reverse' ? '<span class="against">traversed against the edge</span>' : '') + '</div>'
    }
  }
  html += '<div class="rowcount">' + hops + ' hops. Each is one edge with its own citation. Reaching a term in two hops is not identity with the start, and the paragraph above the first hop says so rather than the line under the last.</div>'
  out.innerHTML = html
}` : ''}

$('run').addEventListener('click', run)
${WALK_IN_UI ? `$('runwalk').addEventListener('click', runWalk)` : ''}
for (const el of document.querySelectorAll('#filters input')) el.addEventListener('keydown', e => { if (e.key === 'Enter') run() })
${WALK_IN_UI ? `$('w-start').addEventListener('keydown', e => { if (e.key === 'Enter') runWalk() })` : ''}

Promise.all([fetch('/graph.json').then(r => r.json()), fetch('/relation_declarations.json').then(r => r.json())])
  .then(([g, d]) => { graph = g; decls = d; ready() })
  .catch(err => { $('status').textContent = 'The dataset did not load: ' + err })
</script>`

  registerPage({
    slug: 'query', title: 'Query the graph', where: 'query', nav: 'query', kind: 'records',
    changefreq: 'daily', priority: '0.6',
    description: 'Query The Symbolic World’s graph of Jung’s Collected Works in the browser: the command-line tool’s filters, run over the published dataset.',
    style: queryStyle, body: queryBody, head: queryHead
  })
  V2_COPY.push(['public/query.html (generated)', stripEvidence(queryBody)])
  console.log(`query panel: declarations ${activeDecls.length} active, ` +
    `identity walk ${WALK_IN_UI ? 'exposed' : 'held back from the UI (kept in tools/query/kg_query.py)'}`)
}

// ------------------------------------------------ V2-R5 · /ontology -------
// What the ontology is, what it deliberately is not, and the pitfall scan run
// fresh at build. The scan is consumed as JSON from tools/ontology_qa/quality.py
// rather than scraped from its prose, and every figure below is its output.
//
// The framing rule, from the anti-overclaim checklist: several of the scan's
// findings are decisions this project made on purpose, and one of them is the
// reason the project exists. The panel says which is which, in a column, and it
// neither counts a decision as a defect nor hides what a decision costs.
const QA_STANCE = [
  [/^P22/, 'design', 'The relation slot holds Jung\u2019s own predication, frozen verbatim. A closed property set would mean editing the claim to fit the schema, so the vocabulary stays open and the family layer classifies over it. An open vocabulary is hard to query by predicate, which is why the family layer and the routes exist.'],
  [/^P24 relation name/, 'open', 'A predicate carrying a whole proposition is the project\u2019s named defect. New mining is constrained by a form rule, and the normalization layer repairs the old edges beside their frozen originals rather than over them.'],
  [/^P24 node label/, 'open', 'A label that is a sentence cannot be matched across edges. Counted here, not yet repaired.'],
  [/^P02\/P30 synonymous/, 'family', 'A query by family returns every assigned relation in that family, whatever its string. Relations still waiting for a ruling are not returned. No string is declared equivalent to another, because each edge is assigned in its own paragraph.'],
  [/^P05\/P13/, 'declared', 'The declarations name the inverse pairs the document rules on. They are applied when a query asks for closure and are never written into the graph.'],
  [/^P25/, 'declared', 'Same answer: a symmetric declaration is read at query time. Asserting the second direction in the graph would put a claim in it that no paragraph was gated for.'],
  [/^P30 identity clusters/, 'design', 'Transitivity is rejected on every family. Identity chains can be read one edge at a time by the identity walk in the query tool, which prints each hop\u2019s own citation and asserts nothing about the ends; it is not exposed on the site in this release.'],
  [/^P04/, 'open', 'A detached component is a gap in what has been mined, not a decision.'],
  [/^P11\/P12/, 'design', 'No relation is given a domain or a range as a constraint. The observed signatures are a measurement of the corpus; a constraint would reject an edge because of what the schema expects rather than what the paragraph says.'],
  [/^P21/, 'open', 'The type tag is coarse and does little work. It colours the map and picks the Concordance registers; nothing rests on it.'],
  [/^P10/, 'design', 'Types are not declared disjoint. A node can function in two registers at once, and the graph would have to choose one to satisfy a disjointness axiom.'],
  [/^P06/, 'design', 'By design. The paper describes the graph as an associative network with a type tag.'],
  [/^P02 ambiguous/, 'design', '`is` is the word Jung used. The family assignment disambiguates it per edge, in the paragraph it came from, and the verbatim string stays as written.'],
  [/^P02 duplicate/, 'open', 'Two ids carrying the same label is a defect in the node set.'],
  [/^evidence gap/, 'design', 'The structural relations (sequence between stages) carry no citation by design and are excluded from the verified count. Any other relation without a reference is a defect and the structural check refuses it.']
]
// V2-R6 addendum (editorial review, 2026-08-13): the panel says where its checks
// come from. OOPS! numbers pitfalls; quality.py implements a subset of them and
// borrows the numbering. Two of the tool's uses are adaptations rather than the
// catalogue's literal case — the catalogue was written for class-shaped
// ontologies and this graph is relation-shaped — and the table says which, since
// a borrowed number presented as the catalogue's own finding would overclaim.
const PITFALLS = {
  P02: ['synonymous elements not declared equivalent', ''],
  P03: ['a bare `is` used where a subclass or type relation is meant', ''],
  P04: ['elements left unconnected to the rest of the ontology', ''],
  P05: ['an inverse relationship defined the wrong way round', 'read here as inverse pairs present in the vocabulary but undeclared'],
  P06: ['a defect in the class hierarchy', 'read here as the absence of a hierarchy to have a defect in'],
  P08: ['elements left without human-readable annotation', ''],
  P10: ['classes never declared disjoint', ''],
  P11: ['a property with no declared domain', ''],
  P12: ['equivalent properties not declared equivalent', ''],
  P13: ['inverse relationships not declared', ''],
  P21: ['a catch-all class doing the work of a distinction', ''],
  P22: ['no naming regularity across the vocabulary', ''],
  P24: ['a name that carries a definition instead of naming a term', 'applied here to predicates that carry a whole proposition, and to labels that are sentences'],
  P25: ['a relationship declared inverse to itself', 'read here as a symmetric relation asserted in one direction only'],
  P30: ['equivalent elements not declared equivalent', 'read here over identity chains between nodes']
}
const STANCE_LABEL = {
  design: 'recorded design decision',
  declared: 'answered by the declarations layer',
  family: 'answered by the family layer',
  open: 'open: recorded as a defect',
  unclassified: 'not classified'
}
let QA = null
try {
  QA = JSON.parse(execFileSync('python3',
    [`${repoDir}tools/ontology_qa/quality.py`, `${repoDir}seed.json`, '--json'],
    { encoding: 'utf8', maxBuffer: 32 * 1024 * 1024 }))
} catch (err) {
  console.warn(`ontology page: the QA scan did not run (${String(err.message).split('\n')[0]}). ` +
    `The page is not written this build — a panel dated today carrying yesterday's numbers would be worse than no panel.`)
}

if (QA && DECL) {
  const h = QA.headline
  const di = h.declared_inverses || {}
  const stanceOf = (tag) => {
    const hit = QA_STANCE.find(([re]) => re.test(tag))
    return hit ? { kind: hit[1], why: hit[2] } : { kind: 'unclassified', why: 'This finding has no recorded stance. It is shown as the scan reported it.' }
  }
  // The synonym findings (one per group of relation strings) share one stance
  // and differ only in two numbers, so they render as one row listing the
  // groups (prose review, 2026-11-11).
  const isSynonym = (f) => /^P02\/P30 synonymous/.test(f.tag)
  const findingRows = ['critical', 'important', 'minor'].flatMap(sev => {
    const syn = QA[sev].filter(isSynonym)
    return QA[sev].map(f => {
      if (isSynonym(f) && f !== syn[0]) return ''
      const s = stanceOf(f.tag)
      const finding = isSynonym(f)
        ? `<div class="ev tag">P02/P30 synonymous relations, ${syn.length} groups</div><ul class="ev fmsg">${syn.map(x =>
            `<li>${esc(x.tag.replace(/^P02\/P30 synonymous relations, /, ''))}: ${esc(x.message.replace(/ express the same semantics across /, ' over ').replace(/, with no equivalence declared\. A query on any one misses the rest\./, ''))}</li>`).join('')}</ul><div class="ev fmsg">In each group no equivalence is declared, so a query on any one string misses the rest.</div>`
        : `<div class="ev tag">${esc(f.tag)}</div><div class="ev fmsg">${esc(f.message)}</div>`
      return `<tr class="st-${s.kind}">
<td class="sev">${esc(sev)}</td>
<td>${finding}</td>
<td><span class="chip st-${s.kind}">${esc(STANCE_LABEL[s.kind])}</span><div class="why">${esc(s.why)}</div></td>
</tr>`
    })
  }).filter(Boolean).join('\n')
  const counts = { design: 0, declared: 0, family: 0, open: 0, unclassified: 0 }
  for (const sev of ['critical', 'important', 'minor']) for (const f of QA[sev]) counts[stanceOf(f.tag).kind]++
  derived(...Object.values(counts), QA.totals.critical + QA.totals.important + QA.totals.minor,
    h.hapax_relations, h.distinct_relations, h.sentence_shaped_relations, h.sentence_shaped_edges,
    h.detached_components, h.largest_component, h.components,
    di.active_declarations, di.observed_inverse_pairs_in_vocabulary, di.observed_pairs_declared,
    di.edges_carrying_a_declared_string, DECL.candidates_awaiting_ruling.length, DECL.rulings.length)

  // the definitions document's section, named for a reader: 'family 3
  // (manifestation)' or 'precedents table', without line numbers (O6)
  const declSourceLabel = (sec) => {
    const t = sectionLabel(sec)
    const fam = t.match(/^(\d+)\.\s*([a-z-]+)/)
    if (fam) return `definitions document, family ${fam[1]} (${fam[2]})`
    if (/precedents/i.test(t)) return 'definitions document, precedents table'
    return `definitions document, ${t}`
  }
  const declRows = activeDecls.map(d => `<tr>
<td class="ev"><code>${esc(d.kind === 'inverse' ? `${d.forward} / ${d.inverse}` : d.relation)}</code></td>
<td>${esc(d.kind)}${d.applies_to_family ? `<br><span class="dim">only where the edge carries <span class="ev">${esc(d.applies_to_family)}</span></span>` : ''}${d.carried_qualifier ? `<br><span class="dim">carries <span class="ev">${esc(d.carried_qualifier)}</span> into the derived row</span>` : ''}</td>
<td class="ev src">${d.source.map(s => esc(declSourceLabel(s.section))).join('<br>')}</td>
</tr>`).join('\n')

  // O7: a ruling is shown in words a reader can follow. The stored ruling stays
  // as written in pipeline/family/relation_declarations.json; a ruling with no
  // entry here is shown as stored.
  const RULING_FOR_READERS = {
    '2026-08-13': 'aspect-of is a plain inverse of manifests-as. is-dark-aspect-of is also an inverse, and the derived row keeps the words \u201cdark aspect\u201d. The general rule: a derived row carries everything the stored row asserted, and where it cannot, no declaration is made.'
  }
  const rulingRows = (DECL.rulings || []).map(r => `<tr>
<td class="n">${esc(r.date)}</td><td class="ev">${esc(r.ruled_by)}</td><td class="ev">${esc(RULING_FOR_READERS[r.date] || r.ruling)}</td>
</tr>`).join('\n')

  // the codes the tool actually cites, read out of its findings and its source,
  // so the table cannot list a pitfall the scan does not implement
  const toolSrc = readFileSync(here('../tools/ontology_qa/quality.py'), 'utf8')
  const cited = [...new Set([
    ...['critical', 'important', 'minor'].flatMap(sev => QA[sev].flatMap(f => f.tag.match(/P\d{2}/g) || [])),
    ...(toolSrc.match(/P\d{2}/g) || [])
  ])].sort()
  const pitfallRows = cited.map(code => {
    const entry = PITFALLS[code]
    return `<tr><td class="n">${esc(code)}</td><td>${entry ? esc(entry[0]) : 'no gloss recorded for this code'}</td>` +
      `<td class="dim">${entry && entry[1] ? esc(entry[1]) : 'as the catalogue has it'}</td></tr>`
  }).join('\n')
  derived(cited.length)

  // Item 34(e) — two drawn figures in the method page's claim-box idiom. Both
  // read the graph: the anatomy box shows a real edge with its own quote and
  // citation, and the two-tier box shows real strings with their real counts
  // clustering into the family they carry. Nothing here is typed.
  const anatomyEdge = atlasEdges.find(e => e.key === 'lapis|is-projection-of|the-self' && e.refs.length)
    || atlasEdges.find(e => e.refs.length && e.refs[0].quote && e.family && e.family.state === 'family')
  if (!anatomyEdge) { console.error('ONTOLOGY PAGE: no edge with a quote to draw'); process.exit(1) }
  const anatomyRef = anatomyEdge.refs.find(r => r.quote) || anatomyEdge.refs[0]
  const tierFamily = famMap.families[0]
  const tierStrings = tierFamily.strings.slice(0, 4)
  derived(tierFamily.edges, ...tierStrings.map(r => r.edges))

  const figAnatomy = `<figure class="ofig">
<div class="ofig-row">
  <span class="ofig-node ev">${esc(nodeLabel(anatomyEdge.source))}</span>
  <span class="ofig-rel ev">${esc(anatomyEdge.relation)} <i>&rarr;</i></span>
  <span class="ofig-node ev">${esc(nodeLabel(anatomyEdge.target))}</span>
  <span class="chip ev">CW ${esc(anatomyRef.volume)} §${esc(anatomyRef.paragraph)}</span>
</div>
<div class="ofig-quote ev">&ldquo;${esc(anatomyRef.quote)}&rdquo;</div>
<figcaption>One relation as the graph stores it: subject, the relation in Jung's own phrasing, object, the source quote, and the paragraph it came from.</figcaption>
</figure>`

  const figTiers = `<figure class="ofig">
<div class="ofig-tier">
  <div class="ofig-strings">${tierStrings.map(r =>
    `<span class="chip ev"><code>${esc(r.string)}</code> <span class="n">${r.edges}</span></span>`).join('')}</div>
  <span class="ofig-arm">&rarr;</span>
  <span class="chip f-ok ev">${esc(tierFamily.family)} <span class="n">${tierFamily.edges}</span></span>
</div>
<figcaption>The second tier: different relation strings, each checked in its own paragraph, assigned to one family.</figcaption>
</figure>`

  const ontBody = `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1>The design</h1>
<p class="sub">Why the graph has two tiers, what its quality scan found, and how it compared with outside scholarship.</p></div>
<p>The atlas is a network of asserted relations between named things. Each relation rests on a paragraph of the Collected Works and a quote from it. This page records the design decisions and the results of a standard pitfall scan over the graph.</p>
<p>The terms the RDF export uses for claims, references and their checks are on the <a href="/vocabulary">vocabulary</a> page.</p>

<h2>Two tiers</h2>
<p>Jung's relations come in many wordings, so the graph has two tiers.</p>
<p>The first tier is the relation in Jung's own wording.</p>
<p>The second tier is the family: a classification <em>over</em> the relation a model has already checked. Two models read the family definitions and classify each relation without seeing the other's answer. Where they name the same family, the assignment stands. Where they differ, a person rules. The <a href="/families">families page</a> sets out the whole procedure.</p>
<p>The families are this project's sorting of the relations Jung wrote. The field has not agreed on them and the graph does not claim they are his structure.</p>
${figAnatomy}
<p>Where a relation was a whole clause, a normalization layer records a cleaned verb phrase beside the frozen original. ${meta.normalized} relations carry that layer. The family layer classifies the normalized form where it exists.</p>

${figTiers}
<h2>The declarations</h2>
<p>Only two properties of relations are declared: inverses and symmetries.</p>
<div class="tw"><table><thead><tr><th>strings</th><th>kind</th><th>transcribed from</th></tr></thead><tbody>
${declRows}
</tbody></table></div>
<p class="meta">${activeDecls.length} active. ${DECL.candidates_awaiting_ruling.length} further pairs are recorded as candidates and are inert: the document has not ruled on them, and a declaration needs a document line to cite.</p>
${rulingRows ? `<h4>rulings behind them</h4>
<div class="tw"><table><thead><tr><th>date</th><th>ruled by</th><th>ruling</th></tr></thead><tbody>
${rulingRows}
</tbody></table></div>` : ''}

<h2>The pitfall catalogue</h2>
<p>The scan follows the OOPS! catalogue, the OntOlogy Pitfall Scanner, which numbers the modelling faults that recur in published ontologies and describes how to detect each one. The catalogue is a list of known issues rather than a standard to comply with and so can provide design guidance. Our scan script implements a subset against this graph and keeps the catalogue's numbering so a finding can be looked up in the literature. It is not the OOPS! service and does not run its full test set.</p>
<p class="meta">Poveda-Villal\u00f3n, G\u00f3mez-P\u00e9rez and Su\u00e1rez-Figueroa, "OOPS! (OntOlogy Pitfall Scanner!): An On-line Tool for Ontology Evaluation", <i>International Journal on Semantic Web and Information Systems</i> 10(2), 2014.</p>
<div class="tw"><table><thead><tr><th>pitfall</th><th>what the catalogue names</th><th>use here</th></tr></thead><tbody>
${pitfallRows}
</tbody></table></div>
<p class="meta">The catalogue was written for ontologies built out of classes and properties; this graph is relations between named things.</p>

<h2>What the scan found</h2>
<p>The scan runs at every build. The table gives each finding and our answer to it.</p>
<div class="qa">
  <div class="fig"><span class="figv ev">${h.hapax_pct.toFixed(1)}%</span><span class="figl">of relation strings are used exactly once <span class="ev">(${h.hapax_relations} of ${h.distinct_relations})</span></span></div>
  <div class="fig"><span class="figv ev">${h.sentence_shaped_relations}</span><span class="figl">sentence-shaped relation strings, on <span class="ev">${h.sentence_shaped_edges}</span> relations</span></div>
  <div class="fig"><span class="figv ev">${di.observed_pairs_declared}/${di.observed_inverse_pairs_in_vocabulary}</span><span class="figl">inverse pairs present in the vocabulary have a declaration <span class="ev">(${di.edges_carrying_a_declared_string}</span> relations carry a declared string)</span></div>
  <div class="fig"><span class="figv ev">${h.detached_components}</span><span class="figl">${h.detached_components === 1 ? 'component' : 'components'} detached; the main graph holds <span class="ev">${h.largest_component}</span> of ${h.nodes} nodes</span></div>
</div>
<details class="disclose">
<summary>${QA.totals.critical + QA.totals.important + QA.totals.minor} findings: ${counts.design} recorded design decisions, ${counts.family} answered by the family layer, ${counts.declared} by the declarations, ${counts.open} open defects.<span class="more">every finding, with its stance</span></summary>
<div class="tw"><table class="findings"><thead><tr><th>severity</th><th>the scan's finding</th><th>stance</th></tr></thead><tbody>
${findingRows}
</tbody></table></div>
</details>

${EVROWS.length ? `<h2 id="checked">Checked against readers of Jung</h2>
<p>In August 2026 we put a sample of these assignments to the secondary literature: ${EV.items} items, drawn by seeded stratification and weighted toward the contested families, checked in ${['zero','one','two','three','four'][EV.passes]} pre-registered passes against ${['zero','one','two','three','four','five','six','seven','eight','nine'][EV.works_consulted]} works of Jungian scholarship: Jacobi's <em>The Psychology of C. G. Jung</em>, Samuels, Shorter and Plaut's <em>A Critical Dictionary of Jungian Analysis</em>, von Franz's <em>Alchemy: An Introduction to the Symbolism and the Psychology</em>, ${['zero','one','two','three','four'][EV.edinger_volumes]} volumes of Edinger, and Abraham's <em>A Dictionary of Alchemical Imagery</em>. The check asked whether the <em>kind</em> of relation we recorded is the kind a reader of the literature would say Jung asserts.</p>

<p>The literature treats ${EV.treated} of the ${EV.assigned_purposive_scored} sampled assignments (the other ${EV.items - EV.assigned_purposive_scored} of the ${EV.items} items were queued arm-disagreements, scored separately); scholars' renderings agreed with our family on ${EV.agrees} of those ${EV.treated}, disagreed on ${EV.disagrees}, and split among themselves on ${EV.scholars_split}. The other ${EV.not_treated} pairs were not treated at all. The literature often does not discuss Jung's assertions about single images. The disagreements produced ${['zero','one','two','three','four','five','six','seven'][EV.rulings_produced]} rule changes, folded into the ruleset as ${esc(EV.ruleset_version_produced)}; the largest sends every <code>amplified-by</code> edge back for reclassification, because two independent reference authors read those relations as content claims, not adduced parallels.</p>
<details class="disclose">
<summary>The whole table, family by family.<span class="more">open</span></summary>
${evTable()}
</details>

<p>No scholar reviewed this vocabulary, so agreement means only that a scholar's rendering falls in the same family. Agreement was mostly on the everyday families. The check also measured the literature itself: the same reference author writes "X is Mercurius" and "X is a symbol of Mercurius" for the same pair, sometimes on one page. The full record (sample, per-item worksheets, both review passes, the disagreements in full) is committed at <code>docs/experiments/external_validity_2026-08/</code> in the repository.</p>
` : ''}

<div class="receipts"><b>receipts</b>
${EVROWS.length ? `external-validity result from <code>docs/experiments/external_validity_2026-08/results.json</code> (report v3, closed 2026-08-12);<br>` : ''}scan output from <code>tools/ontology_qa/quality.py --json</code> over seed.json <span class="hash">sha256:${seedDigest.slice(0, 12)}</span>, run at build;<br>
declarations from <code>pipeline/family/relation_declarations.json</code>, transcribed from FAMILY_DEFINITIONS ${esc((DECL.transcribed_from || {}).document_version || '?')};<br>
built ${buildDate}${gitCommit ? ` at commit ${gitCommit}` : ''}
</div>`

  const ontStyle = `
.ofig { border: 1px solid var(--hairline); border-radius: 10px; padding: .8rem .9rem; margin: 1rem 0; background: var(--surface); }
.ofig-row { display: flex; flex-wrap: wrap; align-items: baseline; gap: .5rem; }
.ofig-node { font-size: .98rem; color: var(--ink); border-bottom: 1px solid var(--hairline); }
.ofig-rel { color: var(--gold); font-style: italic; font-size: .92rem; }
.ofig-rel i { font-style: normal; color: var(--edge-idle); }
.ofig-quote { font-size: .88rem; color: var(--ink-faint); margin-top: .45rem; }
.ofig-tier { display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; }
.ofig-strings { display: flex; flex-wrap: wrap; gap: .3rem; }
.ofig-strings code { background: none; padding: 0; font-size: .78rem; color: inherit; }
.ofig .n { color: var(--ink-dim); }
.ofig-arm { color: var(--edge-idle); font-size: 1.1rem; }
.ofig figcaption { font: .6rem/1.7 var(--mono); color: var(--ink-faint); margin-top: .55rem; }
.absent { list-style: none; margin: .6rem 0; }
.absent li { font-size: .92rem; line-height: 1.6; padding: .3rem 0 .3rem 1rem; border-left: 2px solid var(--hairline); margin-bottom: .4rem; max-width: var(--measure); }
.qa { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: .7rem; margin: 1rem 0; }
.qa .fig { border: 1px solid var(--hairline); border-radius: 8px; padding: .6rem .75rem; background: var(--surface); }
.qa .figv { display: block; font-family: var(--display); font-size: 1.5rem; color: var(--gold); }
.qa .figl { display: block; font: .58rem/1.6 var(--mono); color: var(--ink-faint); margin-top: .2rem; }
table.findings td { font-size: .82rem; }
table.findings .sev { font: .55rem var(--mono); text-transform: uppercase; color: var(--ink-dim); white-space: nowrap; }
table.findings .tag { font: .62rem var(--mono); color: var(--ink-label); margin-bottom: .2rem; }
table.findings .fmsg { color: var(--ink-faint); font-size: .8rem; line-height: 1.5; }
table.findings .why { font-size: .78rem; line-height: 1.5; color: var(--ink-faint); margin-top: .25rem; max-width: 40ch; }
table.findings .src { font: .58rem var(--mono); }
.chip.st-design { color: var(--m-substance); border-color: var(--b-ok); }
.chip.st-declared { color: var(--teal); border-color: var(--b-teal); }
.chip.st-open { color: var(--amber); border-color: var(--b-amber); }
.chip.st-unclassified { color: var(--rubedo); border-color: var(--b-rubedo); }
.src { font: .58rem var(--mono); }
`
  registerPage({
    slug: 'ontology', title: 'The design', where: 'design',
    nav: 'design', changefreq: 'daily', priority: '0.5',
    description: 'The design of The Symbolic World’s graph of Jung’s Collected Works: its quality scan, the check against outside scholarship, and what is deliberately absent.',
    style: ontStyle, body: ontBody
  })
  V2_COPY.push(['public/ontology.html (generated)', stripEvidence(ontBody)])

  // ------------------------------------------------- /vocabulary (2026-11-05) --
  // The terms of the RDF export, so a term IRI has a page to resolve to. Each
  // term's anchor is its local name. tools/query/vocabulary.json is the source,
  // and tools/query/export_rdf.py writes the OWL file from the same list.
  const vocab = JSON.parse(readFileSync(here('../tools/query/vocabulary.json'), 'utf8'))
  const vocabRef = (t) => t.includes(':') ? `<code>${esc(t)}</code>` : `<a href="#${esc(t)}"><code>sw:${esc(t)}</code></a>`
  const vocabRow = (t, extra = []) => `<div class="vterm" id="${esc(t.id)}"><p class="vname"><code>sw:${esc(t.id)}</code></p>
<p>${esc(t.comment)}</p>${extra.length ? `\n<p class="meta">${extra.join(' · ')}</p>` : ''}</div>`
  const vocabPropRow = (t) => vocabRow(t, [
    ...(t.parents || []).map(p => `subproperty of ${vocabRef(p)}`),
    ...(t.domain ? [`on ${vocabRef(t.domain)}`] : []),
    ...(t.range ? [`takes ${vocabRef(t.range)}`] : []),
    ...(t.xsd ? [`takes <code>xsd:${esc(t.xsd)}</code>`] : [])])
  const vocabClassRow = (t) => vocabRow(t, (t.parents || []).map(p => `subclass of ${vocabRef(p)}`))
  const vocabClosed = vocab.classes.filter(c => c.closed)
  // The RDF export (interim build, 2026-11-11). Damian reversed the "Zenodo
  // only" default the same day ("Put the turtle files in the build today"), so
  // the build runs tools/query/export_rdf.py into web/public and the site serves
  // the three files from its root. They are regenerated on every build and kept
  // out of git (.gitignore). QUOTES_MODE in the exporter stays "omit", so no
  // quotes file is written, and preflight fails if one appears. Sizes on the
  // page are measured from the files just written. A failed export stops the
  // build, since the page links the files.
  const exportFiles = [
    ['symbolicworld-graph.ttl', 'the nodes, relations, claims, references and the stages that checked each claim'],
    ['symbolicworld-ontology.ttl', 'the terms on this page, as OWL'],
    ['symbolicworld-void.ttl', 'a VoID description of the dataset: its counts, licence and source']
  ]
  const exportSizes = {}
  try {
    execFileSync('python3', [`${repoDir}tools/query/export_rdf.py`, '--out-dir', fileURLToPathSafe(here('./public'))], { cwd: repoDir, stdio: 'ignore' })
    for (const [f] of exportFiles) exportSizes[f] = statSync(here('./public/' + f)).size
  } catch (err) {
    console.error(`RDF EXPORT: tools/query/export_rdf.py did not write the Turtle files (${String(err.message).split('\n')[0]}). The vocabulary and evidence pages link them, so the build refuses.`)
    process.exit(1)
  }
  const fmtSize = (b) => b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1e3))} kB`
  const exportLinks = exportFiles.map(([f]) => `<a href="/${esc(f)}" download>${esc(f)}</a> <span class="ev">${fmtSize(exportSizes[f])}</span>`)
  const exportBlock = `<section id="export" class="vexport">
<h2>The RDF export</h2>
<p>The export is three Turtle files, served from this site and regenerated with every update of the graph. Each release since v2.3.0 also carries them on the dataset's Zenodo record, <a href="https://doi.org/10.5281/zenodo.21631523">10.5281/zenodo.21631523</a>. Their licence is CC BY 4.0.</p>
<p>The files hold the nodes, the relations, one claim per citation, the references, and for each claim the stages that checked it, in PROV-O. They leave out the quotations, which stay on the concept pages, and any inference over the nodes.</p>
<ul>
${exportFiles.map(([f, d], i) => `<li>${exportLinks[i]}: ${esc(d)}</li>`).join('\n')}
</ul>
<p>The <a href="/ontology">design page</a> explains why the graph has no class hierarchy over its nodes and no transitivity.</p>
<p>The same data answers SPARQL queries at <code>${esc(SPARQL_ADDRESS.replace(/^https:\/\//, ''))}/query</code>, with <a href="/sparql">example questions</a>.</p>
<p>A claim's IRI, <code>https://w3id.org/symbolicworld/claim/&lt;id&gt;</code>, opens its evidence page at <code>/record?claim=&lt;id&gt;</code>, and reference and edge IRIs work the same way.</p>
<p>A published identifier is never reused. When the graph drops an identifier, <a href="https://github.com/damianspendel/symbolic-world/blob/master/web/retired-ids.json"><code>web/retired-ids.json</code></a> lists it with its replacement, if there is one, and its URL keeps resolving to a page that says what became of it.</p>
</section>`
  const vocabBody = `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1>Vocabulary</h1>
<p class="sub">The terms of the RDF export.</p></div>
<p>${esc(vocab.definition_note)}</p>
${exportBlock}
${vocab.namespace_provisional ? `<p class="meta">The namespace <code>${esc(vocab.namespace)}</code> is provisional and not yet registered, so these terms do not resolve yet. The prefix <code>sw:</code> stands for <code>${esc(vocab.namespace)}ns#</code>.</p>` : `<p class="meta">The prefix <code>sw:</code> stands for <code>${esc(vocab.namespace)}ns#</code>.</p>`}
<h2>Classes</h2>
${vocab.classes.map(vocabClassRow).join('\n')}
${vocabClosed.map(c => `<h2>${esc(c.label)}</h2>\n${vocab.individuals.filter(i => i.class === c.id).map(i => vocabRow(i)).join('\n')}`).join('\n')}
<h2>Properties</h2>
${[...vocab.object_properties, ...vocab.datatype_properties, ...vocab.annotation_properties].map(vocabPropRow).join('\n')}
<h2>Relation families</h2>
<p>The families are object properties under <code>${esc(vocab.namespace)}family/</code>. A verbatim relation sits under a family only if its string is in exactly one family. Each family has <a href="/families">its own page</a>, with its definition.</p>`
  registerPage({
    slug: 'vocabulary', title: 'Vocabulary', where: 'vocabulary',
    nav: null, changefreq: 'monthly', priority: '0.3',
    description: 'The terms of The Symbolic World’s RDF export: claims, references, the stages that check them, voice, commitment and the rungs of a warrant.',
    style: `.vterm, .vexport { scroll-margin-top: 7rem; }
.vexport ul { padding-left: 1.2rem; margin: .5rem 0 1rem; }
.vexport li { margin: .25rem 0; }
.vterm { margin: .9rem 0; }
.vterm p { margin: .1rem 0; }
.vname code { color: var(--gold); }`,
    body: vocabBody
  })
  V2_COPY.push(['public/vocabulary.html (generated)', stripEvidence(vocabBody)])

  // The SPARQL service's example questions (v3.0.0): one .rq file each in
  // tools/sparql/examples/ (the folder's top level only), its question and what it returns in its first two
  // lines, the row counts from tools/sparql/run_examples.py's last run. The
  // query timeout is read from the service's Dockerfile, so the page states the
  // figure the service runs with.
  // /about names the counts too, so the examples are read before it.
  const SPARQL_RUN_ORIGIN = SPARQL_ADDRESS
  const SPARQL_RELEASE = meta.version
  const SPARQL_DIR = here('../tools/sparql/examples/')
  const SPARQL_RESULTS = JSON.parse(readFileSync(new URL('results.json', SPARQL_DIR), 'utf8'))
  const SPARQL_TIMEOUT = Number((readFileSync(here('../tools/sparql/Dockerfile'), 'utf8').match(/"--timeout-s", "(\d+)"/) || [])[1])
  if (!SPARQL_TIMEOUT) { console.error('tools/sparql/Dockerfile: no --timeout-s found'); process.exit(1) }
  const SPARQL_EXAMPLES = readdirSync(SPARQL_DIR).filter(f => f.endsWith('.rq')).sort().map(f => {
    const text = readFileSync(new URL(f, SPARQL_DIR), 'utf8')
    const question = (text.match(/^# question: (.+)$/m) || [])[1]
    const returns = (text.match(/^# returns: (.+)$/m) || [])[1]
    if (!question || !returns) { console.error(`tools/sparql/examples/${f}: a question and a returns line are required`); process.exit(1) }
    const slug = f.replace(/^\d+-/, '').replace(/\.rq$/, '')
    const query = text.split('\n').filter(l => !l.startsWith('#')).join('\n').trim()
    const run = SPARQL_RESULTS.examples[f.replace(/\.rq$/, '')] || {}
    const link = `${SPARQL_RUN_ORIGIN}/#` + new URLSearchParams({ query, endpoint: `${SPARQL_RUN_ORIGIN}/query`, requestMethod: 'POST', outputFormat: 'table' })
    return { slug, question, returns, query, rows: run.rows, wikidata: /SERVICE <https:\/\/query\.wikidata\.org/.test(query), link }
  })
  const capital = (w) => w.charAt(0).toUpperCase() + w.slice(1)
  const numberWord = (n) => ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve',
    'thirteen', 'fourteen', 'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen', 'twenty'][n] || String(n)

  // ------------------------------------------------ /about ------------------
  // Who the atlas is for and what each can do with it (spec-orientation-v1,
  // item 4). The text is final wording from the outreach review, 2026-10-22,
  // with Damian's closing paragraph; it is carried, not rewritten here.
  if (EMIT_ABOUT_PAGE) {
    const aboutBody = `<div class="titleband"><p class="eyebrow">About</p>
<h1>About the atlas</h1>
<p class="sub">The purpose of the atlas.</p></div>
<p>The Symbolic World helps analysts, students, readers of alchemy and scholars of Jung find what Jung wrote and check it. Each connection between concepts carries a verbatim quote from the Collected Works, with its volume and paragraph, so any reader can test a claim against the book.</p>
<p>Analysts and trainees can look up where Jung treats a concept and follow it across volumes, with a citation ready to carry into their own work. The <a href="/query">query page</a> filters by volume, family and claim type, and it searches the words inside the quotes.</p>
<p>Further, we offer the graph as linked data, for readers who want to ask their own questions of it. The <a href="/sparql">query service</a> answers questions written in SPARQL, with ${numberWord(SPARQL_EXAMPLES.length)} worked examples, ${numberWord(SPARQL_EXAMPLES.filter(x => x.wikidata).length)} of which join the atlas with Wikidata. The graph and its vocabulary can also be downloaded as Turtle files from the <a href="/evidence">evidence page</a>.</p>
<p>Students can start from the <a href="/concepts">ranked concepts index</a> to see which ideas Jung returns to most, then open any concept's page for everything the graph holds on it. The <a href="/routes">routes page</a> traces how one concept reaches another.</p>
<p>Readers of alchemy can follow Jung's reading of the ten Rosarium pictures in <a href="/opus">the opus</a>, and use the <a href="/concordance">concordance</a>, which sets his psychological concepts beside the alchemical figures and operations he reads them through, with the citation for each pairing.</p>
<p>Scholars can treat the atlas as an inspectable index to the Collected Works. Every link names its source paragraph, says whether Jung asserts the claim, reports a doctrine or quotes a source, and records who checked it. Disputes sit on the <a href="/disputes">public log</a>. The original structure and metadata are open for reuse under CC BY 4.0, and the quotations stay with their rights holders.</p>
<p>The atlas maps what Jung says. A machine checks every quotation against the text. A documented procedure assigns the relation families, and a person can rule where the procedure disagrees. Neither step replaces scholarly review. The <a href="/method">method page</a> sets out what the checks cover and what they leave out.</p>
<p>Other finding aids answer other questions about the same books, from a word concordance to the General Index. They are listed on <a href="/resources">other finding aids</a>.</p>
<p>In case of concerns, please contact <a href="mailto:damian.spendel@gmail.com">the author</a>.</p>
<h2 id="cite">How to cite</h2>
<p>Cite the version DOI to reproduce a number, and the concept DOI to refer to the resource.</p>
<ul class="about-cite">
<li>Author: Damian Spendel, ORCID <a class="ev" href="https://orcid.org/0009-0000-7576-8223">0009-0000-7576-8223</a></li>
<li>Concept DOI, all versions: <a href="https://doi.org/${CONCEPT_DOI}">${CONCEPT_DOI}</a></li>
<li>Version DOI, ${LATEST_RELEASE.version}: <a href="https://doi.org/${LATEST_RELEASE.doi}">${LATEST_RELEASE.doi}</a></li>
</ul>
<p class="about-homage">Homage to the Buddha.<br>May this work benefit all sentient beings.</p>`
    // the closing dedication (2026-11-26): both lines at the end of the
    // page, small, in the faint ink of the meta lines
    const aboutStyle = `
.about-cite { padding-left: 1.2rem; margin: .4rem 0 1rem; }
.about-cite li { margin: .3rem 0; }
.about-cite a { font-family: var(--mono); font-size: .9em; overflow-wrap: anywhere; }
.about-homage { margin: 4rem 0 1rem; font-size: .88rem; line-height: 1.7; color: var(--ink-faint); }
`
    registerPage({
      slug: 'about', title: 'About', where: 'about', nav: 'about',
      changefreq: 'monthly', priority: '0.5',
      description: 'Who The Symbolic World is for: analysts, students, readers of alchemy and scholars of Jung, and what each can check against the Collected Works.',
      style: aboutStyle, body: aboutBody
    })
    V2_COPY.push(['public/about.html (generated)', stripEvidence(aboutBody)])
    console.log('about page: written')
  } else {
    console.log('about page: EMIT_ABOUT_PAGE is false — not registered')
  }

  // ------------------------------------------------ / (the landing) ---------
  // The two pictures are screenshots of /atlas in each theme, taken by hand
  // (2026-10-23); retake them when the atlas's look changes.
  // The root is a page for a reader who has never seen the site (Damian,
  // 2026-10-23): what the atlas is and for whom, four things to do, one real
  // link with its citation, and the atlas as a destination. The app moved to
  // /atlas with its intro untouched. A hash deep link that still arrives at
  // the root is forwarded to /atlas by the first script in the head, so every
  // /#/... link in circulation keeps working. The copy is the about page's
  // first paragraph (final wording from the outreach review, 2026-10-22) and
  // the four reader journeys that page describes, one card each.
  // The landing page's components (2026-11-11, Damian: "the visuals of the
  // evidence page could look a little like the new landing page, no? whatever
  // it is, ensure consistency"). One copy of the rules: the landing, /evidence
  // and /support all take them from here, so the three cannot drift apart.
  const LANDING_CSS = `.page-main.landing { padding-top: 2.4rem; }
.page-main.landing > * { max-width: none; }
.land-hero { margin-bottom: 3rem; }
.land-hero h1 { font-size: clamp(2.2rem, 5vw, 3.6rem); line-height: 1.05; margin: .4rem 0 0; }
.land-lead { margin-top: 1.2rem; }
.land-hero h1 em { font-style: italic; color: var(--gold); }
.land-lead { font-family: var(--display); font-size: clamp(1.1rem, 1.6vw, 1.35rem); line-height: 1.5; max-width: 34em; }
.land-tasks { margin-bottom: 3.5rem; }
.land-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(15rem, 1fr)); gap: 1rem; margin-top: 1rem; }
.land-card { position: relative; display: flex; flex-direction: column; gap: .5rem; padding: 1.3rem 1.3rem 1.4rem; border: 1px solid var(--hairline); border-radius: 8px; background: var(--panel); color: var(--ink); text-decoration: none; min-height: 44px; }
.land-card:hover, .land-card:focus-visible, .land-card:focus-within { border-color: var(--gold-dim); }
.land-starts { font-size: .86rem; line-height: 1.8; color: var(--ink-faint); }
.land-starts a { position: relative; z-index: 1; white-space: nowrap; color: var(--gold); text-decoration: none; }
.land-starts a:hover, .land-starts a:focus-visible { text-decoration: underline; }
.land-card-all { text-decoration: none; }
.land-card-all::after { content: ""; position: absolute; inset: 0; border-radius: 8px; }
.land-card-t { font-family: var(--display); font-size: 1.35rem; line-height: 1.2; }
.land-card-d { font-size: .92rem; line-height: 1.5; color: var(--ink-faint); }
.land-card-k { margin-top: auto; padding-top: .4rem; font: .6rem var(--mono); letter-spacing: .14em; text-transform: uppercase; color: var(--gold); }
`
  // /evidence (spec-reader-v1 A4; regrouped in the interim build of
  // 2026-11-11 to the slimming review's structure A, revised): three groups
  // of landing cards. Each card restates its page's own description, so the
  // page adds no claim. The RDF export has no page of its own: its card
  // opens the export section at the top of /vocabulary.
  const sparqlNumber = (n) => { derived(n); return n }
  const sparqlExample = (x) => {
    for (const n of (x.question + ' ' + x.returns).match(/\d+/g) || []) derived(Number(n))
    return `<section class="sq" id="${esc(x.slug)}">
<h2 class="ev">${esc(x.question)}</h2>
<p class="ev">${esc(x.returns)}${Number.isFinite(x.rows) ? ` <span class="meta">${sparqlNumber(x.rows)} ${x.rows === 1 ? 'row' : 'rows'} when last run, on ${esc(SPARQL_RESULTS.date)}.</span>` : ''}</p>
<p><a class="ev" href="${esc(x.link)}">Run it in the query editor</a></p>
<details class="sq-q"><summary>The query</summary><pre class="ev"><code>${esc(x.query)}</code></pre></details>
</section>`
  }
  const sparqlAddress = `${SPARQL_ADDRESS.replace(/^https:\/\//, '')}/query`
  // The two examples that join the atlas with Wikidata (Damian, 2026-11-28: "yes, keep them"):
  // their queries name source authors' Wikidata items, an exception to the ruling of
  // 2026-11-26 that keeps those items off the site's pages. tests/test_wikidata_links.py
  // allows them in these two examples only. The sentence below names what they add.
  const SPARQL_WIKIDATA = SPARQL_EXAMPLES.filter(x => x.wikidata)
  const sparqlWikidataLine = SPARQL_WIKIDATA.length === 2
    ? `${capital(numberWord(SPARQL_WIKIDATA.length))} of them join the atlas with Wikidata, to add when and where the authors Jung cites were born and on how many Wikimedia sites each has an article.`
    : (() => { console.error(`tools/sparql/examples: the Wikidata sentence names two examples, found ${SPARQL_WIKIDATA.length}`); process.exit(1) })()
  const sparqlBody = `<div class="titleband"><p class="eyebrow"><a href="/evidence">evidence</a></p>
<h1>Asking the graph in SPARQL</h1>
<p class="sub">${esc(capital(numberWord(SPARQL_EXAMPLES.length)))} example questions for the query service, each with a link that runs it.</p></div>
<p>${esc(sparqlWikidataLine)}</p>
<p><a href="${esc(SPARQL_ADDRESS)}/">Open the query editor</a>.</p>
<p>Address for programs: <code class="ev">${esc(sparqlAddress)}</code>. It answers SPARQL queries sent by GET or POST, with results as JSON, CSV or XML.</p>
<p>It holds release ${esc(SPARQL_RELEASE)}. A link run after the next release may return other rows.</p>
<p>It is read-only. A query stops after ${sparqlNumber(SPARQL_TIMEOUT)} seconds, and the first query after a quiet spell waits a few seconds while the service starts. The <a href="https://doi.org/${CONCEPT_DOI}">Zenodo record</a> is the permanent copy of the data, and this service may change or pause.</p>
<h2 class="sq-group">About the graph</h2>
${SPARQL_EXAMPLES.filter(x => !x.wikidata).map(sparqlExample).join('\n')}
${SPARQL_EXAMPLES.some(x => x.wikidata) ? `<h2 class="sq-group">With Wikidata</h2>
<p>These ask Wikidata live, through its query service at <code>query.wikidata.org</code>, so they depend on it being up. They were last checked on <span class="ev">${esc(SPARQL_RESULTS.date)}</span>. Wikidata is moving to a new query service, which this one cannot yet read, and plans to close the old one by <span class="ev">June 2027</span>, so these may need rewriting then.</p>
${SPARQL_EXAMPLES.filter(x => x.wikidata).map(sparqlExample).join('\n')}` : ''}`
  const SPARQL_CSS = `
.sq { margin: 1.6rem 0; }
.sq h2 { font-size: 1.12rem; line-height: 1.35; margin: 0 0 .35rem; }
.sq-group { margin-top: 2.4rem; }
.sq-q summary { cursor: pointer; font: .7rem var(--mono); letter-spacing: .08em; text-transform: uppercase; color: var(--gold-dim); }
.sq-q pre { overflow-x: auto; font-size: .74rem; line-height: 1.45; padding: .8rem; background: var(--paper-2, rgba(127,127,127,.08)); border-radius: 6px; }
`
  registerPage({
    slug: 'sparql', title: 'Asking the graph in SPARQL', where: 'evidence · sparql', nav: null, kind: 'prose',
    changefreq: 'monthly', priority: '0.4',
    description: `Example questions for the SPARQL service of The Symbolic World, a knowledge graph of Jung’s Collected Works, each with a link that runs it.`,
    style: SPARQL_CSS, body: sparqlBody
  })
  V2_COPY.push(['public/sparql.html (generated)', stripEvidence(sparqlBody)])
  console.log(`sparql page: ${SPARQL_EXAMPLES.length} examples, run links to ${SPARQL_RUN_ORIGIN}`)

  if (MENU_READER) {
    const EVIDENCE_GROUPS = [
      ['How the checks work', [
        ['/method', 'The method', 'How a claim gets into the graph, and what the checks do and do not cover.', 'method'],
        ['/ledger', 'The ledger', 'Every reference in the graph, with the batch that added it and the record of who checked it and when.', 'ledger'],
        ['/releases', 'Releases', 'What each release added, with its versions and sources.', 'releases'],
        ['/disputes', 'Disputes', 'Challenged claims, with the objection and the outcome of each.', 'disputes']
      ]],
      ['Design', [
        ['/ontology', 'The design', 'Why the graph has two tiers, what its quality scan found, and how it compared with outside scholarship.', 'design'],
        ['/families', 'Relation families', 'Which relation strings fall in which family, how many are settled, and the definitions document.', 'families'],
        ['/vocabulary', 'Vocabulary', 'The terms of the RDF export: claims, references, the stages that check them, voice, commitment and the rungs of a warrant.', 'vocabulary']
      ]],
      // Damian, 2026-11-11 ("Agreed with split"): vocabulary moves to Design.
      // The two Data cards share one shape (Damian, same day: "the tiles for RDF
      // export and Graph should align"): a title, one line, then the files as
      // download links with their sizes. They carry no footer link; the
      // detail is on /vocabulary#export, which the Vocabulary card leads to.
      ['Data', [
        [null, 'The RDF export', 'The graph as Turtle files, CC BY 4.0.', null, exportLinks],
        [null, 'The graph file', 'The whole graph as one JSON file.', null,
          [`<a href="/graph.json" download>graph.json</a> <span class="ev">${fmtSize(statSync(here('./public/graph.json')).size)}</span>`]],
        // the SPARQL service (v3.0.0): its address as text, since a bare GET answers
        // with JSON, and the examples page, which opens each question in the editor
        [null, 'The query service', `Ask the graph questions in SPARQL. It holds the graph and its vocabulary from release ${SPARQL_RELEASE}, the same data as the Turtle files.`, null,
          [`<a href="${esc(SPARQL_ADDRESS)}/">Open the query editor</a>`,
           `Address for programs: <span class="ev">${esc(SPARQL_ADDRESS.replace(/^https:\/\//, ''))}/query</span>`,
           `<a href="/sparql">${esc(capital(numberWord(SPARQL_EXAMPLES.length)))} example questions</a>, each with a link that runs it.`,
           esc(sparqlWikidataLine),
           `The <a href="https://doi.org/${CONCEPT_DOI}">Zenodo record</a> is the permanent copy. This service may change or pause.`]]
      ]]
    ]
    const evidenceBody = `<div class="titleband"><p class="eyebrow">Overview</p>
<h1>Evidence</h1>
<p class="sub">The records behind the atlas and how they are checked.</p></div>
${EVIDENCE_GROUPS.map(([group, cards]) => `<section class="land-tasks">
<p class="eyebrow">${group === 'How the checks work' ? `<a href="/method">${esc(group)}</a>` : esc(group)}</p>
<div class="land-grid">
${cards.map(([href, t, d, k, links]) => links
  ? `<div class="land-card"><span class="land-card-t">${esc(t)}</span><span class="land-card-d">${esc(d)}</span><span class="land-starts">${links.join('<br>')}</span>${href ? `<a class="land-card-k land-card-all" href="${href}">${esc(k)}</a>` : ''}</div>`
  : `<a class="land-card" href="${href}"><span class="land-card-t">${esc(t)}</span><span class="land-card-d">${esc(d)}</span><span class="land-card-k">${esc(k)}</span></a>`).join('\n')}
</div>
</section>`).join('\n')}`
    registerPage({
      slug: 'evidence', title: 'Evidence', where: 'evidence', nav: 'evidence', kind: 'prose landing',
      changefreq: 'monthly', priority: '0.5',
      description: 'The records behind The Symbolic World, a knowledge graph of Jung’s Collected Works: the method, ledger, releases, disputes, design, relation families and the data.',
      style: LANDING_CSS, body: evidenceBody
    })
    V2_COPY.push(['public/evidence.html (generated)', stripEvidence(evidenceBody)])
    console.log('evidence page: written')
  }

  // spec-reader-v1, A3: the landing search. A label that starts with the
  // query ranks first, then one with a word that starts with it, then any
  // other match; ties keep the /concepts order. Enter opens the first hit.
  const LANDING_SEARCH_JS = `(function(){
var names=null,loading=null,on=-1;
function fold(s){return String(s).toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/[-_]/g,' ')}
function load(){if(names||loading)return loading;loading=fetch('/concept-names.json').then(function(r){return r.json()}).then(function(d){names=d.concepts.map(function(c){return{id:c[0],label:c[1],latin:c[2]||'',keys:[fold(c[1]),fold(c[0]),fold(c[2]||'')]}});return names});return loading}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function rank(n,q){var best=9;n.keys.forEach(function(k){if(!k)return;var i=k.indexOf(q);if(i<0)return;var r=i===0?0:k.charAt(i-1)===' '?1:2;if(r<best)best=r});return best}
function show(box,hits,q){on=-1;if(!q){box.innerHTML='';return}
if(!hits.length){box.innerHTML='<span class="none">no concept by that name</span>';return}
box.innerHTML=hits.map(function(n){return '<a role="option" href="/concept-'+n.id+'">'+esc(n.label)+(n.latin?'<span class="latin">'+esc(n.latin)+'</span>':'')+'</a>'}).join('')}
document.addEventListener('DOMContentLoaded',function(){
var q=document.getElementById('land-q'),box=document.getElementById('land-hits');if(!q||!box)return;
function run(){var v=fold(q.value).trim();if(!v){show(box,[],'');return}
load().then(function(all){var hits=[];all.forEach(function(n,i){var r=rank(n,v);if(r<9)hits.push([r,i,n])});hits.sort(function(a,b){return a[0]-b[0]||a[1]-b[1]});show(box,hits.slice(0,8).map(function(h){return h[2]}),v)})}
q.addEventListener('focus',load,{once:true});q.addEventListener('input',run);
q.addEventListener('focus',function(){box.hidden=false});q.addEventListener('input',function(){box.hidden=false});document.addEventListener('pointerdown',function(e){if(!e.target.closest||!e.target.closest('.land-search'))box.hidden=true});
q.addEventListener('keydown',function(e){var links=box.querySelectorAll('a');if(e.key==='ArrowDown'||e.key==='ArrowUp'){if(!links.length)return;e.preventDefault();on=(on+(e.key==='ArrowDown'?1:links.length-1))%links.length;links.forEach(function(a,i){a.classList.toggle('on',i===on)});if(links[on].scrollIntoView)links[on].scrollIntoView({block:'nearest'})}
else if(e.key==='Enter'){var a=links[on<0?0:on];if(a){e.preventDefault();location.href=a.getAttribute('href')}}
else if(e.key==='Escape'){q.value='';show(box,[],'')}})})})()`
  {
    const landingEdge = atlasEdges.find(e => e.key === 'lapis|is-projection-of|the-self' && e.refs.length)
    if (!landingEdge) { console.error('LANDING PAGE: the figure edge lapis|is-projection-of|the-self is not in the graph — refusing to show a link that is not there.'); process.exit(1) }
    const landingRef = landingEdge.refs.find(r => r.quote) || landingEdge.refs[0]
    const lc = { nodes: derived(atlasNodes.length), edges: derived(atlasEdges.length), refs: derived(refCount) }
    const voice = String(landingRef.claim_type || '').replace(/-/g, ' ')
    // Plain links, so a crawler reaches concept pages from the root (Search
    // Console, 2026-11-04: about 8 of 785 pages indexed, /concept-anima unknown
    // to Google). Link text is written here, not taken from the node labels.
    // preflight fails if any of these pages is missing.
    const LANDING_STARTS = [['The Self', 'the-self'], ['Archetype', 'archetype'], ['The collective unconscious', 'collective-unconscious'], ['The shadow', 'the-shadow'], ['Anima', 'anima'], ['Animus', 'animus'], ['Individuation', 'individuation'], ['Synchronicity', 'synchronicity'], ['Dream', 'dream'], ['Mandala', 'mandala'], ['Mercurius', 'mercurius'], ['Coniunctio', 'coniunctio']]
    const landingBody = `<section class="land-hero">
<div class="titleband"><p class="eyebrow">The Symbolic World</p>
<h1>An atlas of Jung's <em>Collected Works</em></h1></div>
<p class="land-lead">The Symbolic World helps analysts, students, readers of alchemy and scholars of Jung find what Jung wrote and check it. Each connection between concepts carries a verbatim quote from the Collected Works, with its volume and paragraph, so any reader can test a claim against the book.</p>
<a class="land-cta" href="/atlas">Explore the atlas</a>
</section>
<section class="land-tasks">
<p class="eyebrow">Start with a question</p>
<div class="land-grid">
<div class="land-card"><span class="land-card-t">Look up a concept</span><span class="land-card-d">The ideas Jung returns to the most. Each concept's page holds everything the atlas has on it.</span>${HOME_SEARCH ? `
<span class="land-search"><input id="land-q" class="std-search facet-filter" type="search" placeholder="find a concept: anima, lapis, mandala…" aria-label="find a concept by name" aria-controls="land-hits" autocomplete="off" spellcheck="false"><span id="land-hits" class="land-hits" role="listbox"></span></span>` : ''}<span class="land-starts">Common starting points: ${LANDING_STARTS.map(([text, id]) => `<a href="/concept-${id}">${esc(text)}</a>`).join('&nbsp;&middot; ')}</span><a class="land-card-k land-card-all" href="/concepts">concepts</a></div>
<a class="land-card" href="/query"><span class="land-card-t">Check a claim against the book</span><span class="land-card-d">Filter by volume, family and claim type, and search the words inside the quotes.</span><span class="land-card-k">query</span></a>
${EMIT_OPUS_PAGE ? `<a class="land-card" href="/opus"><span class="land-card-t">Follow the alchemical work</span><span class="land-card-d">Jung's reading of the ten pictures of the Rosarium philosophorum.</span><span class="land-card-k">opus</span></a>` : `<a class="land-card" href="/atlas#/concordance"><span class="land-card-t">Set Jung beside the alchemists</span><span class="land-card-d">See his psychological concepts next to the alchemical figures and operations he reads them through, with a citation for each pairing.</span><span class="land-card-k">concordance</span></a>`}
<a class="land-card" href="/routes"><span class="land-card-t">Trace one idea to another</span><span class="land-card-d">See how one concept reaches another.</span><span class="land-card-k">routes</span></a>
</div>
</section>
<section class="land-link">
<div class="land-link-text">
<p class="eyebrow">One example</p>
<p class="land-claim ev"><a href="/concept-${esc(landingEdge.source)}">${esc(nodeLabel(landingEdge.source))}</a> <em>${esc(landingEdge.relation)}</em> <a href="/concept-${esc(landingEdge.target)}">${esc(nodeLabel(landingEdge.target))}</a></p>
<p class="land-note">The atlas holds ${lc.refs} such links. Every one names its source paragraph, says whether Jung asserts the claim or reports it, and records who checked it.</p>
</div>
<blockquote class="land-quote ev"><p>&ldquo;${esc(landingRef.quote)}&rdquo;</p><p class="meta">CW ${esc(landingRef.volume)} &sect;${esc(landingRef.paragraph)}${voice ? ' &middot; ' + esc(voice) : ''}${landingRef.verified_by ? ' &middot; checked by ' + esc(checkerName(landingRef.verified_by)) + ' on ' + esc(landingRef.verified_date) : ''}</p></blockquote>
</section>
<section class="land-atlas">
<a class="land-atlas-fig" href="/atlas"><img class="land-img-night" src="/atlas-preview-night.jpg" alt="The atlas: every concept drawn as a point on one map, coloured by its kind, with the links between them" width="747" height="720"><img class="land-img-day" src="/atlas-preview-day.jpg" alt="" width="747" height="720"></a>
<div class="land-atlas-text">
<p class="eyebrow">Or see the whole</p>
<h2>The atlas</h2>
<p>Every concept, figure, operation and substance on one map, with the links between them referenced by the paragraphs that justify them. It opens with a summary written from the graph itself.</p>
<a class="land-cta" href="/atlas">Open the atlas &darr;</a>
</div>
</section>
<footer class="land-foot">
<span>${lc.nodes} concepts &middot; ${lc.edges} relations &middot; ${lc.refs} citations</span>
<span>updated ${esc(meta.built)}</span>
<span>open data, CC BY</span>
</footer>`
    const landingStyle = `
${LANDING_CSS}${HOME_SEARCH ? `.land-search { position: relative; z-index: 3; display: block; }
.land-search .std-search { width: 100%; box-sizing: border-box; }
/* the hits float over the page, so the four cards keep their height */
.land-hits { position: absolute; top: 100%; left: 0; right: 0; display: flex; flex-direction: column; margin-top: .3rem; padding: .3rem; max-height: min(22rem, 60vh); overflow-y: auto; overscroll-behavior: contain; background: var(--panel); border: 1px solid var(--gold-dim); border-radius: 6px; box-shadow: 0 10px 28px rgba(0,0,0,.28); }
.land-hits:empty, .land-hits[hidden] { display: none; }
.land-hits a { padding: .35rem .5rem; border-radius: 4px; color: var(--ink); text-decoration: none; font-size: .92rem; }
.land-hits a:hover, .land-hits a:focus-visible, .land-hits a.on { background: var(--well); color: var(--gold); }
.land-hits .latin { font-style: italic; color: var(--ink-faint); margin-left: .4rem; }
.land-hits .none { padding: .35rem .5rem; font-size: .86rem; color: var(--ink-faint); }
` : ''}.land-link { display: flex; flex-wrap: wrap; gap: 2rem 3.5rem; align-items: flex-start; padding: 2.4rem 0; border-top: 1px solid var(--hairline); border-bottom: 1px solid var(--hairline); margin-bottom: 3.5rem; }
.land-link-text { flex: 1 1 22rem; min-width: 0; }
.land-claim { font-family: var(--display); font-size: 1.7rem; line-height: 1.25; margin: .5rem 0 .8rem; max-width: none; }
.land-claim em { font-style: normal; color: var(--gold); }
.land-claim a { color: inherit; text-decoration: underline; text-decoration-thickness: 1px; text-decoration-color: var(--gold-dim); text-underline-offset: .15em; }
.land-note { font-size: .95rem; line-height: 1.55; color: var(--ink-faint); }
.land-quote { flex: 1 1 22rem; min-width: 0; margin: 0; padding: 1.3rem 1.5rem; border-left: 2px solid var(--gold); background: var(--well); }
.land-quote p { font-family: var(--display); font-size: 1.2rem; line-height: 1.5; max-width: none; }
.land-quote .meta { margin-top: .8rem; font: .62rem/1.7 var(--mono); }
.land-atlas { display: flex; flex-wrap: wrap; gap: 2rem 3.5rem; align-items: center; margin-bottom: 3rem; }
.land-atlas-fig { flex: 1 1 24rem; min-width: 0; display: block; border: 1px solid var(--hairline); border-radius: 8px; overflow: hidden; background: var(--ground); }
.land-atlas-fig img { display: block; width: 100%; height: auto; }
/* the picture follows the theme: night by default, day under data-theme=day */
.land-atlas-fig .land-img-day { display: none; }
[data-theme="day"] .land-atlas-fig .land-img-day { display: block; }
[data-theme="day"] .land-atlas-fig .land-img-night { display: none; }
.land-atlas-text { flex: 1 1 18rem; min-width: 0; }
.land-atlas-text h2 { font-size: 1.9rem; margin: .4rem 0 .8rem; }
.land-atlas-text p { color: var(--ink-faint); font-size: .95rem; line-height: 1.55; }
.land-cta { display: inline-flex; align-items: center; min-height: 44px; margin-top: 1rem; padding: 0 1.4rem; border: 1px solid var(--gold); border-radius: 999px; font: .7rem var(--mono); letter-spacing: .16em; text-transform: uppercase; color: var(--gold); text-decoration: none; }
.land-cta:hover, .land-cta:focus-visible { background: var(--gold); color: var(--ground); }
.land-foot { display: flex; flex-wrap: wrap; gap: .5rem 1.8rem; padding-top: 1.2rem; border-top: 1px solid var(--hairline); font: .64rem/1.7 var(--mono); color: var(--ink-dim); }
.land-foot a { color: var(--ink-faint); text-decoration: none; }
.land-foot a:hover { color: var(--gold); }
`
    // Forward a hash route to the app: on load, and on a hash change too, since a
    // click on an old /#/... link from this page changes the hash without a load.
    const landingHead = `<script>(function(){var f=function(){if(/^#\\//.test(location.hash))location.replace('/atlas'+location.hash)};f();addEventListener('hashchange',f)})()</script>
${HOME_SEARCH ? `<script>${LANDING_SEARCH_JS}</script>\n` : ''}<meta property="og:title" content="The Symbolic World — an atlas of Jung's Collected Works">
<meta property="og:description" content="Every claim cites its exact CW volume and paragraph, with Jung's verbatim words. Explore the graph, the Concordance, and the public dispute log.">
<meta property="og:url" content="https://symbolicworld.observer/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="The Symbolic World">
<meta name="twitter:card" content="${EMIT_OG_IMAGE ? 'summary_large_image' : 'summary'}">
${EMIT_OG_IMAGE ? '<meta name="twitter:image" content="https://symbolicworld.observer/social-preview.png">\n' : ''}<meta name="twitter:title" content="The Symbolic World — an atlas of Jung's Collected Works">
<meta name="twitter:description" content="Every claim cites its exact CW volume and paragraph, with Jung's verbatim words.">
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Dataset",
  "name": "The Symbolic World — a knowledge graph of C. G. Jung's Collected Works",
  "description": "A knowledge graph of symbolic relations in Jung's Collected Works. Each relation carries a citation with CW volume, paragraph number, and a brief verbatim quotation, plus the provenance of a multi-model gating pipeline with a public dispute log. Mining of the eleven volumes the graph covers finished in November 2026.",
  "url": "https://symbolicworld.observer/",
  "sameAs": "https://doi.org/10.5281/zenodo.21631523",${DATASET_LD_IDENTIFIER ? `
  "identifier": "https://doi.org/10.5281/zenodo.21631523",
  "version": "${String(meta.version).replace(/^v/, '')}",` : ''}
  "isAccessibleForFree": true,
  "license": "https://creativecommons.org/licenses/by/4.0/",
  "creator": { "@type": "Person", "name": "Damian Spendel" },
  "keywords": ["Carl Jung", "Collected Works", "knowledge graph", "alchemy", "archetypes", "depth psychology", "citations", "digital humanities"],
  "distribution": { "@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": "https://symbolicworld.observer/graph.json" }
}
</script>`
    if (HOME_SEARCH) {
      // the names the landing search matches, in the /concepts rank order
      const names = conceptRanked.map(n => n.latin ? [n.id, n.label, n.latin] : [n.id, n.label])
      writeFileSync(here('./public/concept-names.json'), JSON.stringify({ concepts: names }) + '\n')
      console.log(`landing search: ${names.length} concept names written to /concept-names.json`)
    }
    writeFileSync(here('./public/index.html'), renderPage({
      slug: '', title: "An atlas of Jung's Collected Works", where: 'home', kind: 'prose landing',
      description: "A knowledge graph of C. G. Jung's Collected Works. Every symbolic relation, from the stone to the anima, cites its exact volume and paragraph with Jung's verbatim words. Method, dispute log and dataset all public.",
      head: landingHead, style: landingStyle, body: landingBody
    }))
    V2_COPY.push(['public/index.html (generated)', stripEvidence(landingBody)])
    console.log('landing page: written to / (the app is at /atlas)')
  }

  // ------------------------------------------------ /opus -------------------
  // The alchemical journey (v2.4.0; concept from the brainstorm chat, chosen by
  // Damian on 2026-11-12; colour table and the white hold approved the same
  // day). One scrolling page through the ten woodcuts of the Rosarium
  // philosophorum in the order Jung reads them in CW 16, "The Psychology of the
  // Transference". Each picture shows up to three verified claims from the
  // graph whose citation falls in its paragraph range (structure taken from the
  // book's headings, not a claim). The page background changes only where Jung
  // names a colour stage, at the paragraph that names it. Two quotes sit
  // outside the graph, allowed on this page only (Damian, 2026-11-12): each was
  // matched letter-exact against its paragraph, counted at 25 words or fewer,
  // and read by claude-fable-5-2 (Opus proposed them). The woodcuts are
  // placeholder frames until the scan's rights are cleared. /opus replaces the
  // concordance in the menu and on the landing card (Damian, 2026-11-12).
  if (EMIT_OPUS_PAGE) {
    const OPUS_VOICE = { 'jung-asserts': 'Jung asserts', 'jung-reports-parallel': 'Jung reports a parallel', 'jung-quotes-source': 'Jung quotes a source' }
    // the colour cites: the claim each stage change rests on (graph edges), and
    // where the change is stated
    const OPUS_STAGE = {
      6: { edge: 'coniunctio|followed-by|nigredo', para: 468, note: 'The page turns black where Jung names the nigredo.' },
      7: { edge: 'nigredo|parallels|dark-night-of-the-soul', para: 479, note: 'The black holds.' },
      // the wording after the Gemini hostile review (Damian, 2026-11-13): §493
      // names the turn, not its completion; the citation is in the sentence
      8: { edge: 'nigredo|precedes|albedo', para: 493, inline: true, note: 'Jung names the whitening at §484; at §493 the nigredo gives way to the albedo.' },
      9: { edge: 'nigredo|precedes|albedo', para: 515, note: 'White.' },
      10: { edge: null, para: null, note: 'Jung names no stage in these paragraphs; the white holds as a choice of display, not a claim.' }
    }
    // outside the graph; checked 2026-11-12 (exact match, length, Fable read).
    // The §479 Rosarium line left picture 7 on 2026-11-13 (fix b of the
    // pinned-panel backlog entry)
    const OPUS_OUTSIDE = {
      shimmer: { volume: '16', paragraph: 480, voice: 'jung-asserts', quote: 'The appearance of the colours in the alchemical vessel, the so-called cauda pavonis, denotes the spring, the renewal of life' },
      close: { volume: '12', paragraph: 334, voice: 'jung-asserts', quote: 'The albedo is, so to speak, the daybreak, but not till the rubedo is it sunrise.' }
    }
    // The claims on each picture, in a pinned order. Three a picture (Damian,
    // 2026-11-13: "we need to go back to three quotes, it just looks better",
    // reversing the four of the same morning). The order is his pattern: the
    // claim that frames the image, its figures, the psychological reading,
    // Jung's crux. A group shows as one claim: edges that share one quote, or
    // one edge with several quotes. CW 14 entries are trilogy picks, marked by
    // their cite. The order is explicit so a data change cannot reshuffle it;
    // the build refuses if an entry leaves the graph or a picture's colour cite
    // is not among its claims. The closing panel has its own pick, and the
    // red rests on CW 12 §334 (the yellow left the page on 2026-11-13).
    const OPUS_CLAIMS = 3
    const OPUS_ORDER = {
      1: [[['alchemy|derives-from|the-unconscious', '16', 407]], [['quintessence|derives-from|four-elements', '16', 402]],
          [['mercurius|is-counterpart-of|the-trinity', '16', 403]]],
      2: [[['the-unconscious|produces|symbol', '16', 414]],
          [['regina|represents|artifex', '16', 421], ['rex|represents|soror-mystica', '16', 421]], [['coniunctio|involves|incest', '16', 415]]],
      // picture 3 keeps two (Damian, 2026-11-13, after the Gemini hostile
      // review): coniunctio amplified-by sol/luna at §451 left, since the quote
      // is a marriage proposal, not an amplification
      3: [[['the-opus|requires|morality', '16', 451], ['the-opus|requires|morality', '16', 450]],
          [['repression|leads-to|dissociation', '16', 452]]],
      4: [[['bath|is-form-of|night-sea-journey', '16', 455]], [['rotundum|corresponds-to|wholeness', '16', 454]],
          [['wholeness|requires|soul', '16', 454]]],
      // picture 5: CW 14 §120 (Sol and Mercurius) gave way to §460 after the
      // Gemini hostile review (Damian, 2026-11-13)
      // pictures 5 and 9 keep two (Damian, 2026-11-13, round-2 review): §457
      // (the paragraph says "man of light", not Nous) and CW 14 §677 (the quote
      // never names the unio mentalis) left the page
      5: [[['coniunctio|expresses|union-of-opposites', '16', 460]], [['water|symbolizes|the-unconscious', '16', 459]]],
      // pictures carry CW 16 only from 2026-11-13 (Damian: the amplification
      // tile); the CW 14 claims that sat here moved into their tiles
      6: [[['death|precedes|rebirth', '16', 467]], [['coniunctio|followed-by|nigredo', '16', 468]]],
      7: [[['dissociation|is-analogous-to|schizophrenia', '16', 476]], [['mercurius|resists-integration-into|consciousness', '16', 478]],
          [['nigredo|parallels|dark-night-of-the-soul', '16', 479]]],
      8: [[['water|symbolizes|sapientia', '16', 485]], [['nigredo|precedes|albedo', '16', 493]]],
      9: [[['artifex|focuses-on|the-unconscious', '16', 498]], [['nigredo|precedes|albedo', '16', 515]]],
      10: [[['anthropos|parallels|christ', '16', 525]], [['denarius|means|christ', '16', 525]]]
    }
    // The amplification tile under each picture (Damian, 2026-11-13: "put it
    // into todays release"): what Jung says of the same figures in CW 12, 13 and
    // 14. Pinned picks: each quote names the picture's figure or operation (no
    // keyword matches); Jung asserts first, spread across volumes; nothing the
    // two Gemini reviews flagged (CW 14 §120, §677). Each pick was put to Gemini
    // with the question whether the quote, read in its paragraph, concerns the
    // figure or operation shown in the picture. The count is the picture's CW
    // 12, 13 and 14 rows on /opus-claims.
    const OPUS_TILES = {
      1: [['quintessence|produced-from|four-elements', '14', 439], ['mercurius|exemplifies|axiom-of-maria', '13', 272],
          ['mercurius|synonym-of|aqua-permanens', '12', 90], ['sol|descends-into|mercurial-fountain', '14', 23]],
      2: [['sol|opposes|luna', '14', 127], ['rex|represents|consciousness', '12', 496], ['rex|conforms-to|christ', '14', 349]],
      // picture 3 has no tile (Damian, 2026-11-13: "Picture 3, no tile, if
      // there's nothing, that's fine"): its two candidates concern Dorn's veritas,
      // not the naked truth of the woodcut
      4: [['night-sea-journey|is-a-descent-into|the-unconscious', '12', 436], ['the-sea|is-for-the-alchemists-their-own-darkness-namely|the-unconscious', '13', 183],
          ['solutio|dissolves|the-body', '14', 316], ['bath|renews|rex', '14', 504]],
      5: [['hierosgamos|symbolizes|union-of-opposites', '12', 43], ['coniunctio|is|death', '13', 457],
          ['coniunctio|parallels|christ-and-church', '14', 106], ['hierosgamos|embodies|union-of-opposites', '14', 207]],
      6: [['nigredo|corresponds-to|shadow-confrontation', '12', 41], ['rex|undergoes|mortificatio', '13', 106],
          ['nigredo|corresponds-to|the-unconscious', '14', 646], ['sol-niger|belongs-to|nigredo', '14', 113]],
      7: [['cauda-pavonis|symbolizes|wholeness', '12', 331], ['soul|returns-to|helios', '12', 66], ['regina|undergoes|cauda-pavonis', '14', 430]],
      8: [['albedo|emerges-from|the-unconscious', '14', 220], ['ablutio|precedes|albedo', '12', 334],
          ['nigredo|precedes|albedo', '13', 89], ['dew|belongs-to|albedo', '14', 155]],
      9: [['unio-mentalis|conjoined-with|the-body', '14', 664], ['reunion-with-the-body|precedes|unus-mundus', '14', 679],
          ['unio-mentalis|corresponds-to|individuation', '14', 670], ['anima-mundi|imprisoned-in|matter', '12', 414]],
      10: [['rebis|symbolizes|union-of-opposites', '14', 11], ['filius-philosophorum|is|lapis', '12', 530],
           ['lapis|represents-a-transcendent-totality-which-coincides-with|the-self', '13', 134], ['anthropos|stands-for|wholeness', '12', 210]]
    }
    const OPUS_TILE_MIN = 2
    // the tiles are off (Damian, 2026-11-13, option 2): each picture shows its
    // CW 16 claims only, and /opus-claims, linked under the intro, carries what
    // Jung says of the same figures elsewhere. The picks stay for a later return
    const OPUS_SHOW_TILES = false
    const OPUS_PICKS = { close: [['coniunctio|belongs-to|rubedo', '14', 307]] }
    const OPUS_YELLOW = ['citrinitas|coincides-with|rubedo', '12', 271]
    const edgeByKey = new Map(atlasEdges.map(e => [e.key, e]))
    const findPick = ([key, vol, para], hard = true) => {
      const e = edgeByKey.get(key)
      const r = e && e.refs.find(x => String(x.volume) === vol && Number(x.paragraph) === para && x.quote)
      if (!r && hard) { console.error(`OPUS PAGE: the pick ${key} at CW ${vol} §${para} is not in the graph — refusing to cite a claim that is not there.`); process.exit(1) }
      return r ? [e, r] : null
    }
    // the yellow left the page after the Gemini hostile review (Damian,
    // 2026-11-13): CW 12 §271 is a general remark inside a dream commentary.
    // The claim stays in the graph and on /opus-claims; the panel goes white to red
    const yellow = null
    // the woodcuts: Jung's own copy of the 1550 Rosarium, Stiftung der Werke von
    // C.G. Jung, Zürich, digitised on e-rara.ch (doi:10.3931/e-rara-10570, Public
    // Domain Mark); one crop per picture, paper tone kept (Damian, 2026-11-12)
    const woodcutFile = (n) => `opus-rosarium-${String(n).padStart(2, '0')}.jpg`
    const woodcutSize = (n) => { try { const b = readFileSync(here(`./public/${woodcutFile(n)}`)); let o = 2; while (o < b.length) { if (b[o] !== 0xFF) return null; const mk = b[o + 1], len = b.readUInt16BE(o + 2); if (mk >= 0xC0 && mk <= 0xCF && mk !== 0xC4 && mk !== 0xC8 && mk !== 0xCC) return [b.readUInt16BE(o + 7), b.readUInt16BE(o + 5)]; o += 2 + len } return null } catch { return null } }
    const inRange = (r, a, b) => String(r.volume) === '16' && Number(r.paragraph) >= a && Number(r.paragraph) <= b
    // Claims from outside CW 16 carry a visible mark (Damian, 2026-11-13, after
    // the Gemini hostile review: "Mark the claims in the subtitle")
    // A display quote for one reference whose stored quote is spliced (Damian,
    // 2026-11-13, after the Gemini hostile review): the unbroken passage from the
    // same paragraph that holds every fragment of the stored quote. Checked
    // 2026-11-13: exact substring of CW 16 §468, 19 words, claude-fable-5 read in
    // context, SUPPORTED as Jung asserts. The graph keeps its stored quote.
    const OPUS_QUOTE_DISPLAY = {
      'coniunctio|followed-by|nigredo|16|468': 'The coniunctio was incestuous and therefore sinful, leaving pollution behind it. The nigredo always appears in conjunction with tenebrositas'
    }
    // Display tidying (Damian, 2026-11-13: "go ahead"). The stored quotes stay
    // exact; /opus shows them without the footnote numerals and stray spaces of
    // the source text. Numerals and the lost dash are an explicit list keyed by
    // reference, since a general rule would strip real numbers ("4 to 3 to 2 to
    // 1" in §404); spaces before punctuation and inside brackets follow one rule
    // that leaves ellipses alone.
    const OPUS_TIDY = {
      '16|479': [['the Cross 7 concerning', 'the Cross concerning']],
      '14|388': [['rubedo 98 “', 'rubedo “']],
      '14|155': [['the soul; 195 in other words', 'the soul; in other words']],
      '14|11': [['body,” 54 an idea', 'body,” an idea']],
      '16|415': [['on principleincestuous', 'on principle—incestuous']]
    }
    const tidy = (q, v, p) => {
      let t = String(q)
      for (const [from, to] of OPUS_TIDY[`${v}|${p}`] || []) t = t.split(from).join(to)
      return t.replace(/\s+([,;:!?)\]]|\.(?!\.))/g, '$1').replace(/([(\[])\s+/g, '$1')
    }
    const shownQuote = (e, r) => {
      const d = OPUS_QUOTE_DISPLAY[`${e.key}|${r.volume}|${r.paragraph}`]
      if (!d) return tidy(r.quote, r.volume, r.paragraph)
      if (!String(r.quote).split(/\s*\.\.\.\s*/).every(f => d.includes(f.trim()))) { console.error(`OPUS PAGE: the display quote for ${e.key} at §${r.paragraph} no longer holds the stored quote's fragments`); process.exit(1) }
      return tidy(d, r.volume, r.paragraph)
    }
    const relatedTag = (v) => String(v) === '16' ? '' : `<p class="opus-related">Related claim · CW ${esc(v)}</p>`
    const claimLine = (e, r, mark = true) => `<li class="opus-claim${String(r.volume) === '16' || !mark ? '' : ' is-related'}">${mark ? relatedTag(r.volume) : ''}<p class="opus-rel"><a href="/concept-${esc(e.source)}">${esc(nodeLabel(e.source))}</a> <em title="${esc(e.relation)}">${esc(String(e.relation).replace(/-/g, ' '))}</em> <a href="/concept-${esc(e.target)}">${esc(nodeLabel(e.target))}</a></p>
<blockquote class="ev">&ldquo;${esc(shownQuote(e, r))}&rdquo;</blockquote><p class="opus-cite">CW ${esc(r.volume)} §${esc(r.paragraph)} · ${esc(OPUS_VOICE[r.claim_type] || r.claim_type)}</p></li>`
    const relLine = (e) => `<p class="opus-rel"><a href="/concept-${esc(e.source)}">${esc(nodeLabel(e.source))}</a> <em title="${esc(e.relation)}">${esc(String(e.relation).replace(/-/g, ' '))}</em> <a href="/concept-${esc(e.target)}">${esc(nodeLabel(e.target))}</a></p>`
    const claimGroup = (g) => {
      if (g.length === 1) return claimLine(g[0][0], g[0][1])
      const edges = [...new Map(g.map(([e]) => [e.key, e])).values()]
      const refs = [...new Map(g.map(([, r]) => [r.quote, r])).values()]
      return `<li class="opus-claim">${edges.map(relLine).join('\n')}
${refs.map(r => `<blockquote class="ev">&ldquo;${esc(tidy(r.quote, r.volume, r.paragraph))}&rdquo;</blockquote><p class="opus-cite">CW ${esc(r.volume)} §${esc(r.paragraph)} · ${esc(OPUS_VOICE[r.claim_type] || r.claim_type)}</p>`).join('\n')}</li>`
    }
    const trilogyRows = (n) => { const ids = new Set(CLAIMS_SETS[n]); let c = 0
      for (const e of atlasEdges) if (ids.has(e.source) || ids.has(e.target)) for (const r of e.refs) if (r.verified === true && r.quote && ['12', '13', '14'].includes(String(r.volume))) c++
      return c }
    const tileHtml = (n) => {
      const picks = (OPUS_TILES[n] || []).map(x => findPick(x))
      if (picks.length < OPUS_TILE_MIN) return ''
      for (const [e, r] of picks) if (!['12', '13', '14'].includes(String(r.volume))) { console.error(`OPUS PAGE: picture ${n}'s tile holds a CW ${r.volume} claim`); process.exit(1) }
      const total = trilogyRows(n); derived(total)
      // its own surface, a state on the bar, a second close at the foot (Damian,
      // 2026-11-13: "it's not obvious how to turn if off (so colour it somehow)")
      return `<details class="opus-tile"><summary><span class="t-closed">Amplification across the trilogy · ${total} claims ▾</span><span class="t-open">Close amplification ▴</span></summary>
<ul class="opus-claims">
${picks.map(([e, r]) => claimLine(e, r, false)).join('\n')}
</ul>
<p class="opus-tile-foot"><a href="/opus-claims#picture-${n}">All ${total} &rarr;</a><button type="button" class="opus-tile-close">Close amplification ▴</button></p>
</details>`
    }
    const sections = OPUS_PICTURES.map(([n, title, a, b, stage]) => {
      const pool = []
      for (const e of atlasEdges) for (const r of e.refs) if (inRange(r, a, b) && r.quote) pool.push([e, r])
      const st = OPUS_STAGE[n]
      const forced = st && st.edge ? pool.filter(([e, r]) => e.key === st.edge && Number(r.paragraph) === st.para) : []
      const rank = (x) => [x[1].claim_type === 'jung-asserts' ? 0 : 1, Number(x[1].paragraph)]
      const rest = pool.filter(x => !forced.includes(x)).sort((x, y) => { const a1 = rank(x), b1 = rank(y); return a1[0] - b1[0] || a1[1] - b1[1] })
      // a picture without a pinned order falls back to the ranking: the colour
      // cite first, then Jung asserts by paragraph
      const chosen = [], seen = new Set()
      for (const x of [...forced, ...rest]) { if (seen.has(x[0].key)) continue; seen.add(x[0].key); chosen.push(x); if (chosen.length === OPUS_CLAIMS) break }
      const fixed = OPUS_ORDER[n] ? OPUS_ORDER[n].map(g => g.map(x => findPick(x))) : null
      if (fixed) for (const g of fixed) if (new Set(g.map(([, r]) => r.quote)).size !== 1 && new Set(g.map(([e]) => e.key)).size !== 1) { console.error(`OPUS PAGE: picture ${n} groups claims that share neither one quote nor one edge`); process.exit(1) }
      if (fixed && forced.length && !fixed.some(g => g.some(([e, r]) => e.key === st.edge && Number(r.paragraph) === st.para))) { console.error(`OPUS PAGE: picture ${n}'s colour cite ${st.edge} at §${st.para} is not among its pinned claims`); process.exit(1) }
      const claimsHtml = fixed ? fixed.map(g => claimGroup(g)).join('\n') : chosen.map(([e, r]) => claimLine(e, r)).join('\n')
      if (st && st.edge && !forced.length) { console.error(`OPUS PAGE: picture ${n}'s colour cite ${st.edge} at CW 16 §${st.para} is not in the graph — refusing to colour the page on a claim that is not there.`); process.exit(1) }
      // picture 7 keeps the §480 quote only: the §479 Rosarium line left so the
      // picture fits the desktop stage (BACKLOG, "/opus: pinned panels scroll
      // inside themselves on desktop", fix b)
      const shimmer = n === 7 ? `<blockquote class="opus-outside">&ldquo;${esc(tidy(OPUS_OUTSIDE.shimmer.quote, '16', 480))}&rdquo;<span class="opus-cite">CW 16 §480 · Jung asserts · a quote outside the graph, checked against its paragraph</span></blockquote>` : ''
      const wsz = woodcutSize(n)
      const figure = wsz
        ? `<figure class="opus-cut"><img src="/${woodcutFile(n)}" width="${wsz[0]}" height="${wsz[1]}" alt="Woodcut ${n} of the Rosarium philosophorum (1550): ${esc(title)}" loading="${n <= 2 ? 'eager' : 'lazy'}"></figure>`
        : `<div class="opus-frame" role="img" aria-label="Placeholder for woodcut ${n} of the Rosarium philosophorum, ${esc(title)}"><span>Woodcut ${n}</span><span class="opus-frame-t">${esc(title)}</span><span class="opus-frame-n">image to follow</span></div>`
      return `<section class="opus-pic opus-seg" id="picture-${n}" data-stage="${stage}">
${figure}
<div class="opus-text">
<p class="eyebrow">Picture ${n} · CW 16 §${a} to §${b}</p>
<h2>${esc(title)}</h2>
${st ? `<p class="opus-stage">${esc(st.note)}${st.para && !st.inline ? ` CW 16 §${st.para}.` : ''}</p>` : ''}
<ul class="opus-claims">
${claimsHtml}
</ul>
${OPUS_SHOW_TILES ? tileHtml(n) : ''}
</div>
${shimmer}
</section>`
    }).join('\n')
    derived(1550)   // the Rosarium's first printing, a fact of the book, not a count
    const opusBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>The opus</h1>
<p class="sub">Jung's reading of the ten pictures of the Rosarium philosophorum.</p></div>
<p>The <em>Rosarium philosophorum</em> (Frankfurt, 1550) tells the alchemical work in ten woodcuts. Jung reads them in order in "The Psychology of the Transference" (CW 16), and each picture below carries claims from that reading. The colours change where Jung, or a text he quotes, names a stage.</p>
<p class="opus-aside"><a href="/opus-claims">What Jung says of the same figures across CW 12, 13, 14 and 16: the full table &rarr;</a></p>
<p class="opus-aside"><a href="/concordance">Jung's concepts beside the alchemical terms: the concordance &rarr;</a></p>
<div class="opus-ground" aria-hidden="true"><div class="opus-green"></div><div class="opus-peacock"></div><p class="opus-peacock-label">cauda pavonis, the peacock's tail</p></div>
<div class="opus-track" style="--opus-n: ${OPUS_PICTURES.length + 1}">
<div class="opus-pin">
${sections}
<section class="opus-close opus-seg" id="the-red" data-stage="red"${yellow ? ' data-yellow="1"' : ''}>
<div class="opus-text">
<p class="eyebrow">After the white</p>
<p class="opus-stage">The white turns red. CW 12 §334.</p>
${relatedTag('12')}<blockquote class="opus-outside">&ldquo;${esc(tidy(OPUS_OUTSIDE.close.quote, '12', 334))}&rdquo;<span class="opus-cite">CW 12 §334 · Jung asserts · a quote outside the graph, checked against its paragraph</span></blockquote>
<ul class="opus-claims">
${[...(yellow ? [yellow] : []), ...OPUS_PICKS.close.map(x => findPick(x))].map(([e, r]) => claimLine(e, r)).join('\n')}
</ul>
<p><a class="land-cta" href="/concept-rubedo">The rubedo &rarr;</a></p>
</div>
</section>
</div>
</div>
<p class="meta">Woodcuts from Jung's own copy of the <em>Rosarium philosophorum</em> (Frankfurt, 1550): Stiftung der Werke von C.G. Jung, Zürich, digitised by e-rara.ch, <a href="https://doi.org/10.3931/e-rara-10570">doi:10.3931/e-rara-10570</a>, Public Domain Mark. Picture titles and paragraph ranges follow the headings of CW 16. Quotations are tidied for display: footnote numbers and stray spaces from the source text are removed.</p>`
    const opusStyle = `
.page-main.prose > .opus-ground { position: fixed; inset: 0; max-width: none; width: auto; z-index: -1; background: transparent; transition: background-color .6s ease; pointer-events: none; }
.page-main.opus-black, .page-main.opus-white, .page-main.opus-red { transition: color .6s ease; }
.page-main.opus-black { color: #ece6d8; } .page-main.opus-black a { color: #e2c46b; }
.page-main.opus-white { color: #1d1a14; } .page-main.opus-white a { color: #7a5a12; }
.page-main.opus-red { color: #f6e9dc; } .page-main.opus-red a { color: #ffd9a8; }
.page-main.opus-black .eyebrow, .page-main.opus-black .opus-cite, .page-main.opus-black .meta { color: #b9ad94; }
.page-main.opus-white .eyebrow, .page-main.opus-white .opus-cite, .page-main.opus-white .meta { color: #6b5f48; }
.page-main.opus-red .eyebrow, .page-main.opus-red .opus-cite, .page-main.opus-red .meta { color: #f0d6c2; }
/* night (Damian, 2026-11-13, option B): the script paints the nigredo true
   black and the whites a darker paper tone (#d9d2c3); the red stays. On that
   paper the links, the picture title and the small print go darker to keep
   4.5:1, and a lighter rule marks the turn to black against the night page:
   under the header while the ground is black, and on picture 6's top edge
   when the page scrolls as a page. Day is untouched */
[data-theme="night"] .page-main.opus-white a, [data-theme="night"] .page-main.opus-white h2 { color: #5c430b; }
[data-theme="night"] .page-main.opus-white .eyebrow, [data-theme="night"] .page-main.opus-white .opus-cite, [data-theme="night"] .page-main.opus-white .meta { color: #544a37; }
[data-theme="night"] .page-main.prose > .opus-ground.is-nigredo::before { content: ""; position: absolute; left: 0; right: 0; top: var(--opus-top, 0px); height: 1px; background: rgba(236,230,216,.3); }
[data-theme="night"].opus-flow #picture-6 { border-top: 1px solid rgba(236,230,216,.3); }
.opus-pic { display: grid; grid-template-columns: minmax(0, 18rem) minmax(0, 1fr); gap: 1.5rem 2.5rem; align-items: start; padding: 4rem 0; min-height: 70vh; }
.opus-cut { margin: 0; }
.opus-cut img { display: block; width: 100%; height: auto; max-height: 62vh; object-fit: contain; background: #fbf8f1; border-radius: 4px; box-shadow: 0 1px 0 rgba(0,0,0,.08); }
/* the pinned stage (Damian, 2026-11-12: "i would like the images to fade in
   and out on scroll, not for the page to go down"). Without the script the
   sections simply follow one another; with it, a sticky stage sits over a
   tall track, one viewport of scroll per picture, and the pictures crossfade */
.opus-pinned .opus-track { position: relative; height: calc((var(--opus-n) + 1) * 100vh); }
.opus-pinned .opus-pin { position: sticky; top: var(--opus-top, 0px); height: calc(100vh - var(--opus-top, 0px)); overflow: hidden; }
.opus-pinned .opus-seg { position: absolute; inset: 0; min-height: 0; padding: 1.5rem 0; margin: 0; opacity: 0; visibility: hidden; transition: opacity .7s ease, visibility 0s linear .7s; overflow-y: auto; }
.opus-pinned .opus-seg.is-active { opacity: 1; visibility: visible; transition: opacity .7s ease, visibility 0s; }
/* no crossfade while the script sets or changes the mode: otherwise every panel fades out over
   the first one on opening, and a later heading shows for a moment */
.opus-hold .opus-seg { transition: none !important; }
.opus-pinned .opus-pic { align-items: center; }
.opus-pinned .opus-close { display: flex; flex-direction: column; justify-content: center; }
/* picture 7 has the most text: three claims and the §480 quote. Pinned, the quote
   sits under the woodcut, the woodcut column is narrower and the claims closer, so
   the panel needs no taller a window than picture 2 (2026-11-27). The panel takes
   its content's height and auto margins centre it in the stage, as the one-row
   grids of the other pictures are centred. On a phone the quote follows the
   claims as before */
.opus-pinned #picture-7 { grid-template-columns: minmax(0, 14rem) minmax(0, 1fr); grid-template-rows: auto 1fr; align-items: start; height: fit-content; max-height: 100%; margin-block: auto; }
.opus-pinned #picture-7 > .opus-cut { grid-column: 1; grid-row: 1; }
.opus-pinned #picture-7 > .opus-text { grid-column: 2; grid-row: 1 / span 2; }
.opus-pinned #picture-7 > .opus-outside { grid-column: 1; grid-row: 2; }
.opus-pinned #picture-7 .opus-claims { margin: .7rem 0; }
.opus-pinned #picture-7 .opus-claim { margin-bottom: .9rem; }
.opus-frame { aspect-ratio: 3 / 4; border: 1px dashed currentColor; border-radius: 6px; display: flex; flex-direction: column; justify-content: center; align-items: center; gap: .4rem; text-align: center; padding: 1rem; opacity: .75; font: .7rem var(--mono); letter-spacing: .08em; }
.opus-frame-t { font-family: var(--display); font-size: 1.1rem; letter-spacing: 0; }
.opus-text h2 { margin: .2rem 0 .8rem; }
.opus-stage { font-style: italic; }
.opus-claims { list-style: none; padding: 0; margin: 1rem 0; }
.opus-claim { margin: 0 0 1.3rem; }
.opus-rel { font-family: var(--display); font-size: 1.15rem; margin: 0 0 .3rem; }
.opus-rel em { font-style: normal; opacity: .8; }
.opus-claim blockquote, .opus-outside { margin: 0; padding: .2rem 0 .2rem .9rem; border-left: 2px solid currentColor; font-family: var(--display); font-size: 1.02rem; line-height: 1.5; }
.opus-cite { display: block; font: .64rem/1.7 var(--mono); margin-top: .3rem; }
.opus-tile { margin: 1.2rem 0 0; border-left: 3px solid rgba(217,180,74,.75); border-radius: 0 8px 8px 0; background: rgba(217,180,74,.10); }
.opus-tile[open] { background: rgba(217,180,74,.14); padding-bottom: .6rem; }
.opus-tile > summary { display: flex; align-items: center; width: 100%; min-height: 44px; cursor: pointer; list-style: none; padding: .7rem .9rem; border: 1px solid rgba(217,180,74,.55); border-left: 0; border-radius: 0 8px 8px 0; background: rgba(217,180,74,.20); font: .66rem var(--mono); letter-spacing: .1em; text-transform: uppercase; }
.opus-tile > summary:hover, .opus-tile > summary:focus-visible { background: rgba(217,180,74,.32); }
.opus-tile > summary::-webkit-details-marker { display: none; }
.opus-tile .t-open, .opus-tile[open] .t-closed { display: none; }
.opus-tile[open] .t-open { display: inline; }
.opus-tile .opus-claims { margin: .8rem 0 .2rem; padding: 0 .9rem; }
.opus-tile-foot { display: flex; flex-wrap: wrap; gap: .6rem 1.2rem; align-items: center; justify-content: space-between; margin: 0; padding: 0 .9rem; font-size: .82rem; }
.opus-tile-close { font: .62rem var(--mono); letter-spacing: .1em; text-transform: uppercase; color: inherit; background: rgba(217,180,74,.20); border: 1px solid rgba(217,180,74,.55); border-radius: 6px; padding: .55rem .8rem; min-height: 40px; cursor: pointer; }
.opus-tile-close:hover, .opus-tile-close:focus-visible { background: rgba(217,180,74,.32); }
/* desktop: an open tile takes the claim column's place, so the pinned panel
   does not grow (Damian, 2026-11-13: "adds a scroll bar") */
.opus-pinned .opus-pic.tile-open .opus-text > .opus-claims, .opus-pinned .opus-pic.tile-open .opus-text > .opus-outside { display: none; }
.opus-pinned .opus-pic.tile-open .opus-tile { margin-top: .6rem; }
.opus-tile .opus-claim { margin-bottom: .9rem; }
.opus-tile .opus-rel { font-size: 1.05rem; }
.opus-tile .opus-claim blockquote { font-size: .96rem; line-height: 1.45; }
.opus-flow .opus-pic .opus-tile { order: 3; }
.opus-related { font: .6rem var(--mono); letter-spacing: .12em; text-transform: uppercase; opacity: .75; margin: 0 0 .2rem; }
.opus-green, .opus-peacock { position: absolute; pointer-events: none; opacity: 0; }
.opus-green { inset: 0; background: radial-gradient(ellipse 85% 65% at 50% 105%, rgba(52,150,96,.55), rgba(30,90,60,.18) 55%, transparent 80%); }
.opus-peacock { left: -10%; right: -10%; top: 38%; height: 26vh; background: linear-gradient(90deg, transparent, #1d7a55 14%, #2353a8 32%, #c79a2e 52%, #6a3b9e 72%, #1d7a55 86%, transparent); filter: blur(22px); will-change: transform, opacity; }
.page-main.prose > .opus-ground .opus-peacock-label { position: absolute; left: auto; right: 1.5rem; top: calc(var(--opus-top, 0px) + .9rem); margin: 0; max-width: none; text-align: right; font: .72rem var(--mono); letter-spacing: .14em; color: #e8dcc0; opacity: 0; }
.opus-close { padding: 5rem 0 4rem; min-height: 60vh; }
.opus-aside { margin-top: .9rem; font-size: .82rem; opacity: .8; }
@media (max-width: 720px) { .opus-pic { grid-template-columns: 1fr; padding: 3rem 0; min-height: 0; gap: 1rem; } .opus-frame { max-width: 16rem; } .opus-cut img { max-height: 30vh; width: auto; max-width: 100%; margin: 0 auto; } .opus-pinned .opus-pic { align-items: start; } }
/* the phone layout (Damian, 2026-11-13: "go ahead with the phone lay out"):
   below 768px, or on a touch screen too short for the stage, the page scrolls
   as a page. Each picture reads title, woodcut, claims; the woodcut fades in
   as it enters; the ground follows the picture in view */
.opus-flow .opus-seg { scroll-margin-top: var(--opus-top, 0px); }
.opus-flow .opus-pic { display: flex; flex-direction: column; align-items: stretch; gap: 0; padding: 3rem 0; min-height: 0; }
.opus-flow .opus-pic > .opus-text { display: contents; }
.opus-flow .opus-pic .eyebrow { order: 0; }
.opus-flow .opus-pic h2 { order: 1; }
.opus-flow .opus-pic > .opus-cut, .opus-flow .opus-pic > .opus-frame { order: 2; margin: .4rem 0 1.2rem; }
.opus-flow .opus-pic .opus-stage, .opus-flow .opus-pic .opus-claims, .opus-flow .opus-pic .opus-outside { order: 3; }
/* the box is reserved from the width and height attributes before the image
   loads, so nothing jumps under a scrolling finger */
.opus-flow .opus-cut img { width: 100%; height: auto; max-height: 60vh; object-fit: contain; background: transparent; box-shadow: none; margin: 0 auto; opacity: 0; transition: opacity .9s ease; }
.opus-flow .opus-cut img.in { opacity: 1; }
.opus-flow .opus-close { min-height: 100vh; display: flex; flex-direction: column; justify-content: center; }
@media (prefers-reduced-motion: reduce) { .page-main.prose > .opus-ground, .page-main, .opus-pinned .opus-seg { transition: none !important; } .opus-flow .opus-cut img { opacity: 1 !important; transition: none !important; } }
`
    // the scroll. Two modes, chosen at load and on resize: the pinned stage
    // (one viewport of scroll per picture, crossfading) where the screen is wide
    // and tall enough, and plain page flow on phones and short touch screens,
    // erring toward flow. The stage also gives way to flow whenever any panel's
    // content is taller than the stage, so no panel scrolls inside itself
    // (BACKLOG, "/opus: pinned panels scroll inside themselves on desktop",
    // fix a): measured with the pinned layout applied, at load, once the fonts
    // are in, and on resize. In both, the stage of the picture in view sets the
    // ground with the same thresholds: the fade mixes black to white by how far
    // it has gone, picture 7 raises the green and sweeps the peacock band, the
    // closing panel warms white to red (the yellow branch stays for a
    // data-yellow panel, which the page no longer emits). At night the black is
    // #000 and the white #d9d2c3, and the text flips where the light and dark
    // inks' contrast cross on the moving ground (.55 into the fade, .58 into the
    // warming), not at the day thresholds; the theme toggle repaints at once.
    // A link to #picture-N (the concept pages carry one) scrolls the pinned
    // stage to that picture; in flow it lands the picture below the header.
    const OPUS_JS = `(function(){
var g=document.querySelector('.opus-ground'),m=document.querySelector('.page-main'),track=document.querySelector('.opus-track');if(!g||!m||!track)return;
var de=document.documentElement,segs=[].slice.call(track.querySelectorAll('.opus-seg')),head=document.querySelector('.site-header'),mode='';
function top(){var h=head?head.offsetHeight:0;de.style.setProperty('--opus-top',h+'px');return h}
function mix(a,b,t){return 'rgb('+a.map(function(v,i){return Math.round(v+(b[i]-v)*t)}).join(',')+')'}
var BLACK=[11,10,9],WHITE=[244,240,231],BLACK_N=[0,0,0],WHITE_N=[217,210,195],RED=[122,31,18],YELLOW=[216,170,52],cur=-1,gr=g.querySelector('.opus-green'),pk=g.querySelector('.opus-peacock'),pl=g.querySelector('.opus-peacock-label');
function ramp(t,a,b){return Math.min(1,Math.max(0,(t-a)/(b-a)))}
function colours(on,t){var gn=0,po=0,u=0;if(on){gn=ramp(t,.1,.42)*(1-ramp(t,.62,.9));u=ramp(t,.48,.94);po=Math.sin(Math.PI*u)}
if(gr)gr.style.opacity=gn.toFixed(3);if(pk){pk.style.opacity=(po*.6).toFixed(3);pk.style.transform='translateX('+(-90+180*u).toFixed(1)+'%)'}if(pl)pl.style.opacity=po.toFixed(3)}
function wantPinned(){var coarse=window.matchMedia&&matchMedia('(pointer: coarse)').matches;return innerWidth>=768&&!(coarse&&innerHeight<900)}
var io=null,imgs=[].slice.call(track.querySelectorAll('.opus-cut img'));
function hold(){de.classList.add('opus-hold');if(hold.p)return;hold.p=1;requestAnimationFrame(function(){requestAnimationFrame(function(){de.classList.remove('opus-hold');hold.p=0})})}
function overflows(){hold();var p=de.classList.contains('opus-pinned'),f=de.classList.contains('opus-flow'),o;top();de.classList.add('opus-pinned');de.classList.remove('opus-flow');o=segs.some(function(s){return s.scrollHeight>s.clientHeight+1});de.classList.toggle('opus-pinned',p);de.classList.toggle('opus-flow',f);return o}
function setMode(){var w=wantPinned()&&!overflows()?'pinned':'flow';if(w===mode)return;mode=w;hold();
de.classList.toggle('opus-pinned',w==='pinned');de.classList.toggle('opus-flow',w==='flow');
segs.forEach(function(s){s.classList.remove('is-active')});cur=-1;
if(w==='flow'){if('IntersectionObserver' in window){io=io||new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}})},{threshold:.15});imgs.forEach(function(im){if(!im.classList.contains('in'))io.observe(im)})}else imgs.forEach(function(im){im.classList.add('in')})}}
function where(h){var r,i,t;if(mode==='pinned'){r=track.getBoundingClientRect();var step=innerHeight,p=Math.max(0,(h-r.top)/step);i=Math.min(segs.length-1,Math.floor(p));t=Math.min(1,Math.max(0,p-i));if(r.top>h+step*0.5)i=-1;return [i,t]}
var y=innerHeight*0.5;i=-1;for(var k=0;k<segs.length;k++){if(segs[k].getBoundingClientRect().top<=y)i=k;else break}
if(i<0)return [-1,0];r=segs[i].getBoundingClientRect();return [i,Math.min(1,Math.max(0,(y-r.top)/r.height))]}
function tick(){var h=top(),w=where(h),i=w[0],t=w[1];
if(mode==='pinned'&&i!==cur){segs.forEach(function(s,k){s.classList.toggle('is-active',k===i)});cur=i}
var st=i<0?'none':segs[i].getAttribute('data-stage'),bg='transparent',cls='',N=de.dataset.theme==='night',K=N?BLACK_N:BLACK,W=N?WHITE_N:WHITE;
if(st==='black'){bg=mix(K,K,0);cls='opus-black'}
else if(st==='white'){bg=mix(W,W,0);cls='opus-white'}
else if(st==='fade'){bg=mix(K,W,t);cls=t<(N?.55:.5)?'opus-black':'opus-white'}
else if(st==='red'){var t2=Math.min(1,t*1.6);if(segs[i].getAttribute('data-yellow')){bg=t2<.5?mix(W,YELLOW,t2*2):mix(YELLOW,RED,(t2-.5)*2);cls=t2<.72?'opus-white':'opus-red'}else{bg=mix(W,RED,t2);cls=t2<(N?.58:.45)?'opus-white':'opus-red'}}
g.classList.toggle('is-nigredo',N&&cls==='opus-black');
colours(i>=0&&segs[i].id==='picture-7',t);
g.style.backgroundColor=bg;m.classList.remove('opus-black','opus-white','opus-red');if(cls)m.classList.add(cls)}
setMode();if(mode==='pinned'&&segs[0])segs[0].classList.add('is-active');
[].slice.call(document.querySelectorAll('.opus-tile')).forEach(function(d){var sec=d.closest('.opus-pic');d.addEventListener('toggle',function(){if(sec)sec.classList.toggle('tile-open',d.open)});var c=d.querySelector('.opus-tile-close');if(c)c.addEventListener('click',function(){d.open=false;var s=d.querySelector('summary');if(s)s.focus()})});
function jump(){var id=location.hash.slice(1),k=-1;if(!id)return;segs.forEach(function(s,j){if(s.id===id)k=j});if(k<0)return;var h=top();if(mode!=='pinned'){segs[k].scrollIntoView();return}var r=track.getBoundingClientRect();scrollTo(0,Math.round(scrollY+r.top-h+k*innerHeight+2));tick()}
addEventListener('scroll',tick,{passive:true});document.addEventListener('sw-theme',tick);addEventListener('resize',function(){setMode();tick()});addEventListener('hashchange',jump);addEventListener('load',function(){setMode();tick();setTimeout(jump,60)});if(document.fonts&&document.fonts.ready)document.fonts.ready.then(function(){setMode();tick()});tick();jump()})();`
    // SEO after v2.4.0, items 1 to 3 (Damian, 2026-11-13): a title a search can
    // match, a description of the page as it stands (the tiles are off), and
    // schema.org data for the page and its woodcuts, each image carrying the
    // alt text the page gives it
    const SITE = 'https://symbolicworld.observer'
    const opusName = 'Jung and the Rosarium philosophorum: the ten woodcuts'
    const opusDescription = 'The ten woodcuts of the Rosarium philosophorum from Jung’s own copy, each with quoted claims from his reading in CW 16 and the colour stages he names.'
    const woodcutLd = OPUS_PICTURES.filter(([n]) => woodcutSize(n)).map(([n, title]) => {
      const [w, h] = woodcutSize(n)
      return {
        '@type': 'ImageObject', '@id': `${SITE}/opus#woodcut-${n}`, position: n,
        contentUrl: `${SITE}/${woodcutFile(n)}`, encodingFormat: 'image/jpeg', width: w, height: h,
        name: `Woodcut ${n} of the Rosarium philosophorum (1550): ${title}`,
        caption: `Woodcut ${n} of the Rosarium philosophorum (1550): ${title}`,
        license: 'https://creativecommons.org/publicdomain/mark/1.0/',
        creditText: 'Stiftung der Werke von C.G. Jung, Zürich; digitised by e-rara.ch',
        isBasedOn: 'https://doi.org/10.3931/e-rara-10570'
      }
    })
    const opusLd = `<script type="application/ld+json">${JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'WebPage', '@id': `${SITE}/opus`, url: `${SITE}/opus`,
      name: opusName, description: opusDescription, inLanguage: 'en',
      isPartOf: { '@type': 'WebSite', name: 'The Symbolic World', url: `${SITE}/` },
      about: { '@type': 'Book', name: 'Rosarium philosophorum', datePublished: '1550', locationCreated: { '@type': 'Place', name: 'Frankfurt' } },
      ...(woodcutLd.length ? { primaryImageOfPage: { '@id': woodcutLd[0]['@id'] }, image: woodcutLd } : {})
    }).replace(/</g, '\\u003c')}</script>`
    registerPage({
      slug: 'opus', title: 'The opus', titleFull: `${opusName} · The Symbolic World`, where: 'opus', nav: 'opus',
      changefreq: 'monthly', priority: '0.6',
      description: opusDescription, head: opusLd,
      style: opusStyle, body: opusBody + `\n<script>${OPUS_JS}</script>`
    })
    V2_COPY.push(['public/opus.html (generated)', stripEvidence(opusBody)])
    console.log('opus page: written, pinned stage, woodcuts ' + (woodcutSize(1) ? 'in' : 'as placeholders') + ', yellow ' + (yellow ? 'in (CW 12 §271)' : 'off (ruled out 2026-11-13)'))

    // ------------------------------------------------ /opus-claims --------
    // Every verified claim on the figures of the ten pictures (Damian,
    // 2026-11-13: "concept sets are right, this release, please"). A section's
    // rows are the union of the verified references in its CW 16 paragraph range
    // and the verified references in CW 12, 13, 14 or 16 whose subject or object
    // is in its concept set. One row per reference; a claim may sit in more than
    // one section. Nothing here is new text: every quote is the seed's own.
    const nodeIds = new Set(atlasNodes.map(x => x.id))
    // the grouping note at the foot of the page (Damian, 2026-11-13) names the
    // sets of pictures 2 and 6 and keeps Mercurius out of picture 1 in words;
    // the build refuses if the sets drift from what the note says
    const sameSet = (a, b) => a.length === b.length && a.every(x => b.includes(x))
    if (!sameSet(CLAIMS_SETS[2], ['rex', 'regina', 'sol', 'luna']) || !sameSet(CLAIMS_SETS[6], ['nigredo', 'mortificatio', 'putrefactio', 'sol-niger', 'death']) || CLAIMS_SETS[1].includes('mercurius')) { console.error('OPUS CLAIMS: the grouping note names the sets of pictures 2 and 6 and leaves Mercurius out of picture 1; CLAIMS_SETS no longer says the same'); process.exit(1) }
    for (const [k, ids] of Object.entries(CLAIMS_SETS)) for (const id of ids) if (!nodeIds.has(id)) { console.error(`OPUS CLAIMS: concept ${id} (section ${k}) is not a node in the graph`); process.exit(1) }
    const CLAIM_VOLS = ['16', '14', '12', '13']
    const volRank = (v) => CLAIM_VOLS.indexOf(String(v))
    const claimRows = (range, set) => {
      const inSet = new Set(set), rows = []
      for (const e of atlasEdges) for (const r of e.refs) {
        if (r.verified !== true || !r.quote || volRank(r.volume) < 0) continue
        const byRange = range && String(r.volume) === '16' && Number(r.paragraph) >= range[0] && Number(r.paragraph) <= range[1]
        if (byRange || inSet.has(e.source) || inSet.has(e.target)) rows.push([e, r])
      }
      return rows.sort((x, y) => volRank(x[1].volume) - volRank(y[1].volume) || Number(x[1].paragraph) - Number(y[1].paragraph) || x[0].key.localeCompare(y[0].key))
    }
    const cLink = (id) => `<a href="/concept-${esc(id)}">${esc(nodeLabel(id))}</a>`
    const claimRow = ([e, r]) => `<tr data-v="${esc(r.volume)}"><td class="c-rel">${cLink(e.source)} <em>${esc(String(e.relation).replace(/-/g, ' '))}</em> ${cLink(e.target)}</td><td class="c-q">&ldquo;${esc(r.quote)}&rdquo;</td><td class="c-cite">CW ${esc(r.volume)} §${esc(r.paragraph)}</td><td class="c-type">${esc(OPUS_VOICE[r.claim_type] || r.claim_type)}</td></tr>`
    const claimSections = [...OPUS_PICTURES.map(([n, title, a, b]) => ({ id: `picture-${n}`, label: `Picture ${n} · ${title}`, thumb: `opus-rosarium-${String(n).padStart(2, '0')}-thumb.jpg`, range: [a, b], set: CLAIMS_SETS[n], extra: n === 1 ? ` Mercurius appears on picture 1 of <a href="/opus">the opus</a>; his own claims would swamp this table, so they are on <a href="/concept-mercurius">his page</a>.` : '' })),
      { id: 'the-red', label: 'After the white · the rubedo', thumb: null, range: null, set: CLAIMS_SETS.close, extra: '' }]
    let claimTotal = 0
    const counts = []
    const sectionsHtml = claimSections.map(sc => {
      const rows = claimRows(sc.range, sc.set)
      claimTotal += rows.length; counts.push([sc.id, rows.length])
      const thumb = sc.thumb ? `<img class="c-thumb" src="/${sc.thumb}" alt="" width="40" height="52" loading="lazy">` : `<span class="c-thumb c-swatch" aria-hidden="true"></span>`
      const scope = sc.range ? `Claims cited in CW 16 §${sc.range[0]} to §${sc.range[1]}, and claims in CW 12, 13, 14 and 16 on ` : `Claims in CW 12, 13, 14 and 16 on `
      return `<details class="c-sec" id="${sc.id}"><summary>${thumb}<span class="c-sum"><span class="c-title">${esc(sc.label)}</span><span class="c-count" data-total="${rows.length}">${rows.length} claims</span></span></summary>
<p class="c-intro">${scope}${sc.set.map(cLink).join(', ')}.${sc.extra}</p>
<table class="c-table ev"><thead><tr><th>Claim</th><th>Quote</th><th>Cite</th><th>Kind</th></tr></thead><tbody>
${rows.map(claimRow).join('\n')}
</tbody></table></details>`
    }).join('\n')
    derived(claimTotal, ...counts.map(c => c[1]))
    const claimsBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>The Rosarium pictures: every claim</h1>
<p class="sub">Every checked claim on the figures of the ten pictures, across CW 12, 13, 14 and 16.</p></div>
<p>Each section below gathers the claims cited in one picture's paragraphs of "The Psychology of the Transference" (CW 16) as well as claims on the same figures anywhere in CW 12, 13, 14 and 16. A claim can appear in more than one section. The pictures themselves, with up to three claims each, are on <a href="/opus">the opus page</a>.</p>
<p class="c-jump"><a href="#how-grouped">How the claims are grouped &darr;</a></p>
<div class="c-filter" role="group" aria-label="Show volumes">${CLAIM_VOLS.map(v => `<button type="button" class="chip c-chip on" data-v="${v}" aria-pressed="true">CW ${v}</button>`).join('')}</div>
${sectionsHtml}
<p class="meta">Every row is one reference in the graph, with the quote as stored. Sorted CW 16, 14, 12, 13, then by paragraph.</p>
<section class="c-how" id="how-grouped">
<h2>How the opus claims page groups its claims</h2>
<p>The opus claims page gathers, for each of the ten Rosarium pictures, the relevant claims from the graph.</p>
<p>By place. In "The Psychology of the Transference" (CW 16), Jung discusses the pictures one at a time. Each picture takes the paragraphs of its own section, from paragraphs ${OPUS_PICTURES[0][2]} to ${OPUS_PICTURES[0][3]} for the first to paragraphs ${OPUS_PICTURES[9][2]} to ${OPUS_PICTURES[9][3]} for the tenth. Every citation in that range sits under the picture. These rows are Jung's reading of the woodcut.</p>
<p>By figure. Each picture also has a set of the figures and operations it shows. The second picture's set is the king, the queen, the sun and the moon. The sixth picture's is the nigredo, mortificatio, putrefactio, the black sun and death. Every checked claim in CW 12, 13, 14 or 16 whose subject or object is in the set sits under the picture, wherever Jung makes it. These rows show what Jung says of the same figure elsewhere. They are not his comment on the woodcut.</p>
<p>A claim can sit under more than one picture. Mercurius stays out of the first picture's set, because his claims would fill the section. <a href="/concept-mercurius">His concept page</a> holds them.</p>
</section>`
    const claimsStyle = `
.c-filter { display: flex; flex-wrap: wrap; gap: .4rem; margin: 1rem 0 1.2rem; }
.c-chip { cursor: pointer; background: transparent; font-size: .66rem; padding: .25rem .7rem; }
.c-chip.on { color: var(--gold); border-color: var(--gold-dim); }
.c-sec { border: 1px solid var(--hairline); border-radius: 8px; margin: .6rem 0; background: var(--surface); }
.c-sec > summary { display: flex; align-items: center; gap: .8rem; padding: .55rem .8rem; cursor: pointer; list-style: none; }
.c-sec > summary::-webkit-details-marker { display: none; }
.c-thumb { width: 40px; height: 52px; object-fit: contain; flex: none; background: #fbf8f1; border-radius: 3px; }
.c-swatch { display: block; background: linear-gradient(#f4f0e7, #d8aa34 45%, #7a1f12); }
.c-sum { display: flex; flex-direction: column; min-width: 0; }
.c-title { font-family: var(--display); font-size: 1.05rem; }
.c-count { font: .62rem var(--mono); color: var(--ink-faint); letter-spacing: .04em; }
.c-intro { font-size: .84rem; color: var(--ink-label); padding: 0 .8rem; margin: .2rem 0 .6rem; }
.c-table { margin: 0 0 .4rem; }
.c-table td { font-size: .84rem; }
.c-rel { width: 28%; } .c-rel em { font-style: normal; color: var(--ink-label); }
.c-q { font-family: var(--display); }
.c-cite, .c-type { font: .66rem var(--mono); color: var(--ink-faint); white-space: nowrap; }
.c-jump { margin: .2rem 0 0; font-size: .86rem; }
.c-how { margin-top: 2.6rem; padding-top: 1.4rem; border-top: 1px solid var(--hairline); scroll-margin-top: 5rem; }
.c-how h2 { margin: 0 0 .8rem; }
.c-how p { max-width: none; }
.c-hide-16 tr[data-v="16"], .c-hide-14 tr[data-v="14"], .c-hide-12 tr[data-v="12"], .c-hide-13 tr[data-v="13"] { display: none; }
@media (max-width: 720px) {
  .c-table thead { display: none; }
  .c-table, .c-table tbody, .c-table tr, .c-table td { display: block; width: auto; }
  .c-table tr { padding: .6rem .8rem; border-bottom: 1px solid var(--hairline); }
  .c-table td { border: 0; padding: .1rem 0; }
  .c-cite, .c-type { display: inline-block !important; white-space: normal; margin-right: .6rem; }
}
`
    const CLAIMS_JS = `(function(){var m=document.querySelector('.page-main'),bs=[].slice.call(document.querySelectorAll('.c-chip'));if(!m)return;
function hash(){var h=location.hash.slice(1),d=h&&document.getElementById(h);if(d&&d.tagName==='DETAILS'){d.open=true;d.scrollIntoView()}}hash();addEventListener('hashchange',hash);
function counts(){[].slice.call(document.querySelectorAll('.c-sec')).forEach(function(s){var n=0;[].slice.call(s.querySelectorAll('tbody tr')).forEach(function(r){if(!m.classList.contains('c-hide-'+r.getAttribute('data-v')))n++});var c=s.querySelector('.c-count'),t=c.getAttribute('data-total');c.textContent=(String(n)===t?t:n+' of '+t)+' claims'})}
bs.forEach(function(b){b.addEventListener('click',function(){var v=b.getAttribute('data-v'),on=!b.classList.contains('on');b.classList.toggle('on',on);b.setAttribute('aria-pressed',on?'true':'false');m.classList.toggle('c-hide-'+v,!on);counts()})})})();`
    registerPage({
      slug: 'opus-claims', title: 'The Rosarium pictures: every claim', where: 'opus',
      changefreq: 'weekly', priority: '0.5',
      description: 'Every claim on the figures of the ten woodcuts of the Rosarium philosophorum, across CW 12, 13, 14 and 16, with the quote and citation for each.',
      style: claimsStyle, body: claimsBody + `\n<script>${CLAIMS_JS}</script>`
    })
    V2_COPY.push(['public/opus-claims.html (generated)', stripEvidence(claimsBody)])
    console.log(`opus claims page: ${claimTotal} rows — ` + counts.map(([id, c]) => `${id} ${c}`).join(', '))
  }

  // ------------------------------------------------ /concordance ------------
  // The concordance page (2026-11-13): a static page of the
  // concordance, so search engines can index it; the app view at
  // /atlas#/concordance sits behind a fragment they ignore. Built from the
  // `concordance` object the app reads: the same bridges, grouped by the
  // alchemical (laboratory-side) term, each pair with the relation as the edge
  // states it, one citation and its quote, all already on the concept pages.
  // The app view, the landing card and the menu are unchanged; repointing them
  // is Damian's call.
  if (EMIT_CONCORDANCE_PAGE) {
    const edgeById = new Map(atlasEdges.map(e => [e.id, e]))
    const famName = new Map(families.map(f => [f.id, f.name]))
    const CONC_VOICE = { 'jung-asserts': 'Jung asserts', 'jung-reports-parallel': 'Jung reports a parallel', 'jung-quotes-source': 'Jung quotes a source' }
    const confRank = (c) => c === 'high' ? 0 : c === 'medium' ? 1 : 2
    // one quote a pair: high confidence, Jung's own voice, then volume and paragraph
    const pickRef = (e) => [...e.refs].filter(r => r.quote).sort((a, b) => confRank(a.confidence) - confRank(b.confidence) ||
      (b.claim_type === 'jung-asserts') - (a.claim_type === 'jung-asserts') ||
      byVolume(a.volume, b.volume) || Number(a.paragraph) - Number(b.paragraph))[0]
    const fold = (s) => String(s).toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/^the\s+/, '')
    const byLabel = (a, b) => fold(nodeLabel(a)).localeCompare(fold(nodeLabel(b))) || a.localeCompare(b)
    const terms = new Map()
    for (const id of bridges) {
      const e = edgeById.get(id)
      const { lab, psy } = concordanceSides(e)
      if (registerById[lab] !== 'laboratory' || registerById[psy] !== 'psyche') { console.error(`CONCORDANCE PAGE: bridge ${id} (${e.key}) does not join the two registers`); process.exit(1) }
      const r = pickRef(e)
      if (!r) { console.error(`CONCORDANCE PAGE: bridge ${id} (${e.key}) has no quoted reference`); process.exit(1) }
      if (!terms.has(lab)) terms.set(lab, [])
      terms.get(lab).push({ e, psy, r })
    }
    const termIds = [...terms.keys()].sort(byLabel)
    // the concept pages link to these cards from CONCORDANCE_TERMS; the sets must agree
    if (termIds.length !== CONCORDANCE_TERMS.size || termIds.some(id => !CONCORDANCE_TERMS.has(id))) { console.error('CONCORDANCE PAGE: card set differs from CONCORDANCE_TERMS'); process.exit(1) }
    const pairTotal = derived(bridges.length), termTotal = derived(termIds.length)
    const cLink = (id) => `<a href="/concept-${esc(id)}">${esc(nodeLabel(id))}</a>`
    const row = ({ e, r }) => {
      const passages = new Set(e.refs.map(x => `${x.volume}§${x.paragraph}`)).size
      const fam = e.family && e.family.state === 'family' ? e.family.value : ''
      return `<li class="conc-row">
<p class="conc-pair ev">${cLink(e.source)} <em title="${escAttr(e.relation)}">${esc(String(e.relation).replace(/-/g, ' '))}</em> ${cLink(e.target)}</p>
<blockquote class="ev">&ldquo;${esc(r.quote)}&rdquo;</blockquote>
<p class="conc-cite"><span class="ev">CW ${esc(r.volume)} §${esc(r.paragraph)} · ${esc(CONC_VOICE[r.claim_type] || r.claim_type)}</span>${fam ? ` · <a href="/family-${esc(fam)}">${esc(famName.get(fam) || fam)}</a>` : ''}${passages > 1 ? ` · <a href="/concept-${esc(e.source)}#r-${esc(e.id)}">all ${derived(passages)} passages</a>` : ''}</p>
</li>`
    }
    const cards = termIds.map(lab => {
      const rows = terms.get(lab).sort((a, b) => byLabel(a.psy, b.psy) || a.e.id.localeCompare(b.e.id, 'en', { numeric: true }))
      return `<section class="conc-term" id="${esc(lab)}">
<h2><a class="ev" href="/concept-${esc(lab)}">${esc(nodeLabel(lab))}</a></h2>
<p class="conc-n">${derived(rows.length)} ${rows.length === 1 ? 'pair' : 'pairs'}</p>
<ul class="conc-rows">
${rows.map(row).join('\n')}
</ul>
</section>`
    }).join('\n')
    const index = termIds.map(lab => `<a class="ev" href="#${esc(lab)}">${esc(nodeLabel(lab))}</a>`).join(' · ')
    const concBody = `<div class="titleband"><p class="eyebrow">Explore</p>
<h1>The concordance</h1>
<p class="sub">Jung's psychological concepts beside the alchemical terms he reads them through.</p></div>
<p class="land-lead">Each pair joins an alchemical term to a concept of Jung's psychology through a relation of symbolization, correspondence or projection that a model has checked against its paragraph. The page groups the pairs by alchemical term. Each row quotes one passage, and the concept pages hold every citation.</p>
<p class="conc-count">${pairTotal} pairs · ${termTotal} alchemical terms</p>
<p class="conc-aside"><a href="/atlas#/concordance">The same pairs on a board, with two guided walks, in the atlas &rarr;</a></p>
<nav class="conc-index" aria-label="Alchemical terms">${index}</nav>
<div class="conc-grid">
${cards}
</div>
<p class="meta">A term is alchemical when the atlas puts it on the laboratory side: substances, operations, symbols, and the concepts listed as alchemical doctrine. Figures and motifs, Mercurius and the anima among them, belong to neither side yet and do not appear here. Each pair shows its highest-confidence citation, in Jung's own voice where it has one; where a pair rests on more passages, the link after the quote leads to them.</p>
<p class="meta">To find every place a word occurs in the Collected Works, use the ARAS Concordance, one of the <a href="/resources">other finding aids</a>.</p>`
    const concStyle = `${LANDING_CSS}
.page-main.landing > .land-lead { margin: 0 0 1rem; }
.conc-count { font: .66rem var(--mono); letter-spacing: .1em; text-transform: uppercase; color: var(--ink-faint); }
.conc-aside { margin-top: .5rem; font-size: .86rem; }
.conc-index { margin: 1.6rem 0 2rem; font-size: .86rem; line-height: 1.9; color: var(--ink-faint); }
.conc-index a { color: var(--gold); text-decoration: none; white-space: nowrap; }
.conc-index a:hover, .conc-index a:focus-visible { text-decoration: underline; }
.conc-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(22rem, 1fr)); gap: 1rem; align-items: start; margin-bottom: 2.5rem; }
.conc-term { border: 1px solid var(--hairline); border-radius: 8px; background: var(--panel); padding: 1.1rem 1.2rem .4rem; scroll-margin-top: 5rem; }
.conc-term:target { border-color: var(--gold-dim); }
.conc-term h2 { font-family: var(--display); font-size: 1.35rem; line-height: 1.2; margin: 0; }
.conc-term h2 a { color: var(--ink); text-decoration: none; }
.conc-term h2 a:hover { color: var(--gold); }
.conc-n { font: .6rem var(--mono); letter-spacing: .12em; text-transform: uppercase; color: var(--gold); margin: .3rem 0 .6rem; }
.conc-rows { list-style: none; padding: 0; margin: 0; }
.conc-row { padding: .7rem 0; border-top: 1px solid var(--hairline); }
.conc-pair { font-family: var(--display); font-size: 1.02rem; line-height: 1.35; margin: 0 0 .35rem; }
.conc-pair em { font-style: normal; color: var(--ink-faint); }
.conc-row blockquote { margin: 0; padding: .1rem 0 .1rem .8rem; border-left: 2px solid var(--gold-dim); font-family: var(--display); font-size: .95rem; line-height: 1.5; color: var(--ink-label); }
.conc-cite { font: .62rem/1.7 var(--mono); color: var(--ink-faint); margin-top: .35rem; }
.conc-cite a { color: var(--gold); }
@media (max-width: 720px) { .conc-grid { grid-template-columns: 1fr; } .conc-term { padding: .9rem .9rem .3rem; } .conc-index a { white-space: normal; } }
`
    registerPage({
      slug: 'concordance', title: 'The concordance', where: 'concordance', kind: 'prose landing',
      titleFull: 'The concordance: Jung’s concepts beside the alchemical terms · The Symbolic World',
      changefreq: 'weekly', priority: '0.6',
      description: 'Jung’s psychological concepts beside the alchemical terms he reads them through, grouped by term: each pair with its relation, CW paragraph and a quote.',
      style: concStyle, body: concBody
    })
    V2_COPY.push(['public/concordance.html (generated)', stripEvidence(concBody)])
    console.log(`concordance page: ${pairTotal} pairs over ${termTotal} alchemical terms`)
  } else {
    console.log('concordance page: EMIT_CONCORDANCE_PAGE is false — not registered')
  }

  // ------------------------------------------------ /support ----------------
  // One page, about group, exists only while SUPPORT_URL is set (2026-10-21):
  // the funding copy, the Ko-fi panel embedded as an iframe so a reader can
  // tip without leaving the site, and a plain link for anyone whose browser
  // blocks the frame. Nothing else monetized; no sitewide widget script.
  if (SUPPORT_URL) {
    const supportBody = `<div class="titleband"><p class="eyebrow">About</p>
<h1>Support</h1>
<p class="sub">How to help keep the atlas running.</p></div>
<p>Maintaining and evolving this project costs money: the domain, the model spend for checks, corrections and answers to disputes. A citation with its checks costs approximately ${'$'}0.09 to ${'$'}0.16 presently. A tip of any size helps. Thank you!</p>
<div class="kofi-panel">
<iframe id="kofiframe" src="${SUPPORT_URL}/?hidefeed=true&widget=true&embed=true&preview=true" style="border:none;width:100%;" height="620" title="Support The Symbolic World on Ko-fi"></iframe>
</div>
<p class="meta">If the panel does not load: <a href="${SUPPORT_URL}" rel="noopener">${SUPPORT_URL.replace('https://', '')}</a>.</p>`
    // the landing page's components, as on /evidence (interim build, 2026-11-11)
    const supportStyle = `${LANDING_CSS}
.page-main > .kofi-panel { border: 1px solid var(--hairline); border-radius: 10px; overflow: hidden; margin: 1.2rem 0 .6rem; background: var(--panel); max-width: 420px; }
`
    registerPage({
      slug: 'support', title: 'Support', where: 'support', nav: 'support',
      changefreq: 'monthly', priority: '0.4',
      description: 'Support The Symbolic World: a tip helps pay for the domain and the model checks behind the Jung atlas.',
      style: supportStyle, body: supportBody
    })
    V2_COPY.push(['public/support.html (generated)', stripEvidence(supportBody)])
    console.log('support page: written (Ko-fi panel embedded)')
  } else {
    console.log('support page: SUPPORT_URL is empty — not registered')
  }

  // ------------------------------------------------ /resources --------------
  // Other finding aids for the Collected Works (v3.1.0): the text the maintainer
  // approved on 2026-12-07, one line per resource saying what it is for. Outside
  // the top menu; /about and the foot of /concordance link to it. The list is
  // short and descriptive on purpose: links out do nothing for the site's own
  // ranking, and the page asks nothing back from the sites it names.
  {
    const res = (name, href, kind, text) =>
      `<li>${href ? `<a href="${href}" rel="noopener">${name}</a>` : name} (${kind}). ${text}</li>`
    const resourcesBody = `<div class="titleband"><p class="eyebrow">About</p>
<h1>Other finding aids for the Collected Works</h1>
<p class="sub">The atlas shows how Jung relates one concept to another. These resources answer other questions about the same books.</p></div>
<h2>Free online</h2>
<ul class="res-list">
${res('ARAS Concordance', 'https://aras.org/concordance', 'free', 'A search of the Collected Works by word or topic, built by Thornton Ladd and kept by ARAS. Use it to find every place a word occurs. It is a different thing from the atlas’s own <a href="/concordance">concordance page</a>, which pairs alchemical terms with Jung’s concepts.')}
${res('Abstracts of the Collected Works of C. G. Jung', 'https://iaap.org/resources/academic-resources/collected-works-abstracts/', 'free', 'A short summary of each chapter and paper, volume by volume, on the IAAP site. Use it to see what a paper covers before you read it.')}
${res('Jung Lexicon, by Daryl Sharp', 'https://innercitybooks.net/2015/12/09/free-ebook-jung-lexicon-a-primer-of-terms-and-concepts-by-daryl-sharp/', 'free ebook', 'Jung’s terms in alphabetical order, each explained with extracts from the Collected Works. Use it for a definition in Jung’s own usage.')}
</ul>
<h2>Books</h2>
<ul class="res-list">
${res('General Index, Collected Works volume 20', 'https://press.princeton.edu/node/50831', 'book', 'The printed index to the whole edition, down to the paragraph number. Use it to find a name, a text or a subject across all volumes.')}
${res('General Bibliography, Collected Works volume 19', 'https://press.princeton.edu/isbn/9780691259437', 'book', 'A list of Jung’s published writings, the originals and the translations. Use it to find when and where a work first appeared.')}
${res('The Collected Works, digital edition', 'https://press.princeton.edu/node/48862', 'book', 'Princeton’s edition of all twenty volumes, with full-text search. Use it to read the paragraph a reference points to.')}
${res('A Critical Dictionary of Jungian Analysis, by Andrew Samuels, Bani Shorter and Fred Plaut', 'https://www.routledge.com/A-Critical-Dictionary-of-Jungian-Analysis/Samuels-Shorter-Plaut/p/book/9780415059107', 'book', 'Short entries on the terms of Jungian analysis, with their history and the objections raised against them. Use it for a term’s meaning after Jung as well as in Jung.')}
</ul>`
    const resourcesStyle = `
.res-list { padding-left: 1.2rem; margin: .4rem 0 1.4rem; }
.res-list li { margin: .55rem 0; line-height: 1.6; }
`
    registerPage({
      slug: 'resources', title: 'Other finding aids', where: 'about · resources', nav: null, kind: 'prose',
      titleFull: 'Other finding aids for the Collected Works · The Symbolic World',
      changefreq: 'monthly', priority: '0.3',
      description: 'Other finding aids for C. G. Jung’s Collected Works: a word concordance, abstracts, a lexicon, the General Index and Bibliography, the digital edition and a critical dictionary.',
      style: resourcesStyle, body: resourcesBody
    })
    V2_COPY.push(['public/resources.html (generated)', stripEvidence(resourcesBody)])
    console.log('resources page: written, 7 finding aids')
  }

  // /nutshell retired in the interim build (Damian, 2026-11-10: structure A
  // revised, the poster dropped). web/public/_redirects sends the path to
  // /method with a 301, so links in circulation still land.
  // The scan's findings, kept for whatever reads them next (the #/method route
  // is the obvious candidate). The example lists are dropped: they come out of
  // set iteration inside the tool and are not stable between two runs over the
  // same graph, so committing them would churn a tracked file for no reading.
  writeFileSync(here('./src/ontology_qa.json'), JSON.stringify({
    ...QA,
    critical: QA.critical.map(({ tag, message }) => ({ tag, message })),
    important: QA.important.map(({ tag, message }) => ({ tag, message })),
    minor: QA.minor.map(({ tag, message }) => ({ tag, message })),
    _examples_dropped: 'the scan prints examples; their order is not stable between runs, so they are not carried into this file'
  }))
  console.log(`ontology page: scan ${QA.totals.critical}/${QA.totals.important}/${QA.totals.minor} findings — ` +
    `${counts.design} design, ${counts.declared} declared, ${counts.open} open, ${counts.unclassified} unclassified`)
}

// ------------------------------ /method (spec-concept-pages-v1, Stage B) ----
// The indexable twin of the SPA's #/method view: the same methodHTML the view
// reads from web/src/method.json, under the shared page shell, with a
// description and an extensionless canonical. The SPA route stays; the menu is
// unchanged (nav: null — the about group already points at /atlas#/method). The
// figure styling is the view's own, carried from web/src/style.css so the two
// surfaces draw the same figures.
// Frozen measured results quoted in the method copy, with the sources the copy
// document itself records. They are constants, not counts that move.
// Item 34(d3) — audited 2026-08-14. The scan only reads 3- and 4-digit
// literals, so every sub-100 entry this list used to carry (19, 20, 38, 40, 2,
// 86, 14, 7, 25, 5) was inert and is gone. What remains is enforced and is
// legitimately frozen: the paper-pinned v1.3.0 counts, which CI holds against
// the tag, and the DOI's two parts. The dispute count left this list entirely —
// it derives from disputes.json now. (Declared here since the static /method
// page's copy entry carries it too; the scan itself runs at the foot of the
// file.)
const METHOD_CONSTANTS = new Set([
  248, 669, 699,        // the release the paper describes, pinned to v1.3.0
  5281, 21631523        // the concept DOI
  // (v2.4.1 froze the audit-finding figures 134, 404, 176 and 139 here; on
  // v3.0.0 they bind as {{audit_*}} tokens to tools/findings/ablation.py's
  // output, so they join the allowlist as method tokens instead.)
])
if (methodHTML) {
  const methodStyle = `
.method-page h2 { margin: 2.4rem 0 .6rem; }
.method-page h2:first-child { margin-top: .4rem; }
.method-page p { font-size: 1rem; line-height: 1.68; margin-bottom: .9rem; color: var(--ink); }
.method-page li { font-size: 1rem; line-height: 1.62; margin-bottom: .55rem; color: var(--ink); }
.method-page ol, .method-page ul { padding-left: 1.4rem; margin-bottom: 1rem; }
.method-page strong { color: var(--ink); font-weight: 600; }
.method-page em { font-style: italic; }
.method-page a { color: var(--gold); }
.method-page table { border-collapse: collapse; width: 100%; font-size: .9rem; margin: .6rem 0 1.4rem; }
.method-page th, .method-page td { border: 1px solid var(--hairline); padding: .55rem .75rem; text-align: left; vertical-align: top; }
.method-page th { color: var(--gold); font-weight: 500; background: var(--panel); }
.method-page td { color: var(--ink-faint); }
.method-page .tw { overflow-x: auto; }
.fig { margin: 1.4rem 0 1.6rem; padding: 1.1rem 1.2rem; border: 1px solid var(--hairline); border-radius: 10px; background: var(--panel); }
.fig figcaption { font: .68rem var(--mono); color: var(--ink-dim); line-height: 1.5; margin-top: .8rem; }
.claim-fig { display: flex; flex-wrap: wrap; align-items: center; gap: .6rem; }
.fig-node { display: inline-block; padding: .3rem .8rem; border-radius: 999px; font-family: var(--display); font-size: 1.02rem; }
.fig-node[data-type="Symbol"] { color: var(--m-symbol); border: 1px solid var(--m-symbol); background: rgba(194, 205, 214, 0.09); }
.fig-node[data-type="Concept"] { color: var(--m-concept); border: 1px solid var(--m-concept); background: rgba(212, 175, 55, 0.09); }
.fig-rel { color: var(--gold); font-style: italic; font-size: .95rem; }
.fig-rel i { font-style: normal; color: var(--ink-dim); }
.fig-cite { font: .62rem var(--mono); color: var(--gold-dim); border: 1px solid var(--hairline); border-radius: 999px; padding: .2rem .55rem; }
.works-fig { display: flex; align-items: flex-end; gap: 2px; height: 3rem; }
.work-fig { position: relative; height: 1.4rem; background: var(--gold); border-radius: 2px 2px 0 0; min-width: 3px; }
.work-fig span { position: absolute; bottom: calc(100% + 3px); left: 50%; transform: translateX(-50%);
  font: .56rem var(--mono); color: var(--ink-faint); white-space: nowrap; }
.metals-fig { display: grid; grid-template-columns: repeat(auto-fit, minmax(10.5rem, 1fr)); gap: .6rem 1rem; list-style: none; }
.method-page .metals-fig { padding-left: 0; margin: 0; }
.method-page .metals-fig li { display: flex; align-items: baseline; gap: .5rem; margin: 0; font-size: .95rem; min-width: 0; }
.metal-dot { width: .7rem; height: .7rem; border-radius: 999px; flex: none; align-self: center; }
.metal-kind { color: var(--ink); }
.metal-name { font: .68rem var(--mono); color: var(--ink-dim); }
.cite-block { border-left: 3px solid var(--gold-dim); padding: .7rem 0 .7rem 1rem; margin: 1.4rem 0; }
.cite-title { font-family: var(--display); font-size: 1rem; color: var(--ink); line-height: 1.45; }
.cite-meta { font: .7rem var(--mono); color: var(--ink-faint); margin-top: .35rem; }
.cite-doi { font: .7rem var(--mono); color: var(--ink-dim); margin-top: .25rem; }
`
  const methodBody = `<div class="titleband"><p class="eyebrow">Evidence</p>
<h1>The method</h1>
<p class="sub">An explanation of how a citation enters the map.</p></div>
<div class="method-page">
${methodHTML}
</div>`
  registerPage({
    slug: 'method', title: 'The method', where: 'about · method',
    nav: null, changefreq: 'weekly', priority: '0.5',
    description: 'How a claim gets into The Symbolic World’s graph of Jung’s Collected Works, and what the checks do and do not cover.',
    style: methodStyle, body: methodBody
  })
  V2_COPY.push(['public/method.html (generated from docs/METHOD_COPY.md)', stripEvidence(methodBody), METHOD_CONSTANTS])
  console.log('method page: static twin of /atlas#/method written to /method')
}

// ------------------------------------------------ the pages are written ----
// The batch delta pages, listed from pipeline/state.json.
{
  const st = JSON.parse(readFileSync(here('../pipeline/state.json'), 'utf8'))
  for (const b of st.batches) registerExternalPage({ slug: batchSlug(b.id), title: `${b.id} — a batch delta`, noindex: NOINDEX_PROVENANCE })
  console.log(`batch deltas: ${st.batches.length} pages ${NOINDEX_PROVENANCE ? 'kept out of' : 'listed in'} the sitemap (written by tools/build_ledger_page.py)`)
}

function emitPages() {
  for (const p of NEW_PAGES) writeFileSync(here(`./public/${p.slug}.html`), renderPage(p))
  // B3: robots.txt, and llms.txt while the gate is on
  writeFileSync(here('./public/robots.txt'), 'User-agent: *\nAllow: /\n' +
    (EMIT_LLMS_TXT ? '\nUser-agent: Google-Extended\nDisallow: /\n\nUser-agent: Applebot-Extended\nDisallow: /\n\n' : '') +
    'Sitemap: https://symbolicworld.observer/sitemap.xml\n')
  if (EMIT_LLMS_TXT) {
    const site = 'https://symbolicworld.observer'
    writeFileSync(here('./public/llms.txt'), `# The Symbolic World

> A knowledge graph of C. G. Jung's Collected Works. Each relation between two concepts cites a volume and paragraph of the Collected Works with a short verbatim quote, and records the checks the claim passed.

## Pages

- [Method](${site}/method): how a claim gets into the graph, and what the checks do and do not cover
- [Concepts](${site}/concepts): every concept in the graph, with its relations and citations counted
- Concept pages: ${site}/concept-<id>, one per concept, for example ${site}/concept-anima

## Data

- [The dataset](${site}/graph.json): the whole graph as one JSON file
- [The RDF export](${site}/vocabulary#export): the graph as Turtle files with PROV-O provenance and no quotations, served from this site and carried by each release on the Zenodo record https://doi.org/10.5281/zenodo.21631523
- [The query service](${site}/sparql): SPARQL queries over the same data at ${SPARQL_ADDRESS}/query, with example questions

## Licence

- The structure, relations, claim typing and metadata are under CC BY 4.0. That grant does not cover the verbatim quotations from the Collected Works, which remain with their rights holders.
- Removal requests for any quotation: damian.spendel@gmail.com
`)
  }
  const listed = SITE_PAGES.filter(p => !p.noindex)
  const lastmodOf = (p) => !SITEMAP_LASTMOD ? '' : (p.lastmod || lastCommitDate(PAGE_SOURCES[p.slug] || DEFAULT_SOURCES))
  const urls = listed.map(p => { const lm = lastmodOf(p)
    return `  <url><loc>https://symbolicworld.observer/${p.slug}</loc>${lm ? `<lastmod>${lm}</lastmod>` : ''}<changefreq>${p.changefreq}</changefreq><priority>${p.priority}</priority></url>` })
  writeFileSync(here('./public/sitemap.xml'),
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`)
  console.log(`pages: ${NEW_PAGES.length} generated (${NEW_PAGES.map(p => '/' + p.slug).join(' ')}) · sitemap ${listed.length} urls (${SITE_PAGES.length - listed.length} noindex pages left out)`)
}
emitPages()

// ------------------------------------------------ the not-found page -------
// A top-level 404.html is what makes Cloudflare Pages answer an unknown path
// with a 404 status instead of the homepage (a soft 404, found 2026-10-22). It
// has no URL of its own, so it stays out of SITE_PAGES and the sitemap, and it
// carries no canonical.
{
  const notFoundBody = `<div class="titleband"><h1>Page not found</h1></div>
<p>This address does not match a page on the site. Try <a href="/">the home page</a> or <a href="/concepts">look up a concept</a>.</p>`
  writeFileSync(here('./public/404.html'), renderPage({ slug: '404', title: 'Page not found', where: 'not found', notFound: true, body: notFoundBody }))
  V2_COPY.push(['public/404.html (generated)', notFoundBody])
}

// ------------------------------------------------------- /record (v3.0.0) ---
// The RDF names every relation, claim and reference with an IRI under
// https://w3id.org/symbolicworld/ (edge/<id>, claim/<id>, reference/<id>), and
// the w3id rules send each to /record?<kind>=<id>. This page resolves the id
// against /graph.json and shows that record: the quote, its place, its voice
// and its checks. The ids are tools/query/export_rdf.py's: an edge is the first
// sixteen hex digits of sha256("subject|relation|object") over the frozen
// relation, and a claim adds its volume and paragraph, with a numeral for a
// second claim on one paragraph. record-index.json maps each edge id to its
// position in graph.json, whose edges keep seed order; tests/test_record_index.py
// checks every id against the exporter. The page carries its canonical /record
// like every page, plus noindex, and stays out of the sitemap.
{
  const recordIndex = {}
  seed.edges.forEach((e, i) => {
    recordIndex[createHash('sha256').update(`${e.subject}|${e.relation}|${e.object}`, 'utf8').digest('hex').slice(0, 16)] = i
  })
  // ids a release published that the graph no longer holds (web/retired-ids.json,
  // Damian 2026-11-26): /record says what became of each, with its replacement
  const RETIRED = JSON.parse(readFileSync(here('./retired-ids.json'), 'utf8')).retired
  const retired = {}
  const nodeIds = new Set(seed.nodes.map(n => n.id))
  for (const r of RETIRED) {
    if (r.kind === 'edge' && recordIndex[r.id] !== undefined) { console.error(`retired-ids.json: edge ${r.id} is still in the graph`); process.exit(1) }
    if (r.kind === 'node' && nodeIds.has(r.id)) { console.error(`retired-ids.json: node ${r.id} is still in the graph`); process.exit(1) }
    if (r.now && recordIndex[r.now.id.slice(0, 16)] === undefined) { console.error(`retired-ids.json: ${r.id} names ${r.now.id}, which is not in the graph`); process.exit(1) }
    retired[r.id] = { date: r.date, why: r.why, ...(r.now ? { now: r.now } : {}) }
  }
  writeFileSync(here('./public/record-index.json'), JSON.stringify({
    _about: 'Edge id (as in the RDF export) to the edge\'s position in /graph.json, and the retired ids a release published, nodes included. Read by /record.',
    _seed_sha256: seedDigest,
    edges: recordIndex,
    retired,
  }) + '\n')
  // A retired node's concept page answers 301 to its record, so the w3id node IRI
  // (303 to /concept-<id>) still says what became of it. The rule is added to the
  // redirects file once and kept; verify.py probes every rule after a deploy.
  {
    const rulesPath = here('./public/_redirects')
    const rules = readFileSync(rulesPath, 'utf8')
    const missing = RETIRED.filter(r => r.kind === 'node').map(r => `/concept-${r.id} /record?node=${r.id} 301`)
      .filter(line => !rules.split('\n').includes(line))
    if (missing.length) writeFileSync(rulesPath, rules.replace(/\n?$/, '\n') + missing.join('\n') + '\n')
  }
  const recordBody = `<div class="titleband"><p class="eyebrow">record</p><h1 id="rec-title">Record</h1>
<p class="sub">A relation, claim or reference in the graph, as the RDF export names it.</p></div>
<div id="rec"><p>Looking up the record…</p></div>
<script type="module">
const CHECKER = ${JSON.stringify(Object.fromEntries([...new Set(seed.edges.flatMap(e => (e.references || []).map(r => r.verified_by)))].map(id => [id, checkerName(id)])))}
const VOICE = { 'jung-asserts': 'Jung asserts it', 'jung-reports-parallel': 'Jung reports what others hold', 'jung-quotes-source': 'Jung quotes a named source' }
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const out = document.getElementById('rec')
const example = 'try an example: <a href="/record?claim=63b4b3d1dc9a8131-14-1">coniunctio is a union of opposites (CW 14 §1)</a>.'
const more = '<p>Or start from <a href="/concepts">the concept list</a> or <a href="/vocabulary">the vocabulary</a>.</p>'
const fail = msg => { out.innerHTML = '<p>' + msg + ' Open a claim from its address, or ' + example + '</p>' + more }
const explain = () => { out.innerHTML = '<p>Every claim, relation and reference in the graph has its own address. This page shows the one the address names. Open it from a claim&#39;s address, or ' + example + '</p>' + more }
const q = new URLSearchParams(location.search)
const kind = ['claim', 'reference', 'edge', 'node'].find(k => q.has(k))
const id = kind ? q.get(kind) : ''
const m = /^([0-9a-f]{16})(?:-([0-9a-z]+)-([0-9]+)(?:-([0-9]+))?)?$/.exec(id || '')
if (!kind) explain()
else if (kind === 'node') {
  // a concept: in the graph, its concept page; retired, the note that says why
  const [idx, g] = await Promise.all([fetch('/record-index.json').then(r => r.json()), fetch('/graph.json').then(r => r.json())])
  const gone = /^[a-z0-9-]+$/.test(id) ? (idx.retired || {})[id] : null
  document.getElementById('rec-title').textContent = 'Concept'
  if (gone) out.innerHTML = '<p>The concept <code>' + esc(id) + '</code> was retired on ' + esc(gone.date) + ', after ' + esc(gone.why) + '. Nothing replaced it.</p>' + more
  else if ((g.nodes || []).some(n => n.id === id)) out.innerHTML = '<p>This concept is in the graph: <a href="/concept-' + esc(id) + '">its concept page</a>.</p>'
  else fail('The graph has no concept with this id.')
}
else if (!m || (kind !== 'edge') !== Boolean(m[2])) fail('This address names no record.')
else {
  const [idx, g] = await Promise.all([fetch('/record-index.json').then(r => r.json()), fetch('/graph.json').then(r => r.json())])
  const ei = idx.edges[m[1]]
  const e = ei === undefined ? null : g.edges[ei]
  const gone = (idx.retired || {})[id]
  const retiredNote = r => { const next = r.now ? ' It is now <a href="/record?' + (kind === 'reference' ? 'reference' : r.now.kind) + '=' + esc(r.now.id) + '">' + esc(r.now.id) + '</a>.' : ' Nothing replaced it.'
    out.innerHTML = '<p>This record was retired on ' + esc(r.date) + ', after ' + esc(r.why) + '.' + next + '</p>' + more }
  if (gone) retiredNote(gone)
  else if (!e) fail('The graph has no record with this id.')
  else {
    let refs = e.references || []
    if (kind !== 'edge') {
      const nth = Number(m[4] || 1)
      refs = refs.filter(r => String(r.volume) === m[2] && String(r.paragraph) === m[3]).slice(nth - 1, nth)
    }
    if (!refs.length) fail('The graph has no claim with this id.')
    else {
      const fam = e.relation_family || {}
      const famLine = fam.state === 'assigned' ? 'family <a href="/family-' + esc(fam.value) + '">' + esc(fam.value) + '</a>' : 'family not settled (' + esc(fam.state || 'none') + ')'
      const iri = 'https://w3id.org/symbolicworld/' + kind + '/' + id
      document.getElementById('rec-title').textContent = kind === 'edge' ? 'Relation' : kind === 'claim' ? 'Claim' : 'Reference'
      document.title = document.getElementById('rec-title').textContent + ' · The Symbolic World'
      const item = r => '<li><blockquote class="ev">' + esc(r.quote) + '</blockquote>' +
        '<p class="meta">CW ' + esc(r.volume) + ', paragraph ' + esc(r.paragraph) + ' · ' + esc(VOICE[r.claim_type] || r.claim_type) +
        ' · confidence ' + esc(r.confidence) + '</p>' +
        '<p class="meta">Gate: checked by ' + esc(CHECKER[r.verified_by] || 'the gate model') + ' on ' + esc(r.verified_date) + '. Audit: ' +
        (r.crossvendor_checked ? esc(r.crossvendor_checked) : 'none on record') + '.</p>' +
        (r.correction_note ? '<p class="meta">Correction: ' + esc(r.correction_note) + '</p>' : '') + '</li>'
      out.innerHTML = '<p class="triple ev"><a href="/concept-' + esc(e.subject) + '">' + esc(e.subject) + '</a> <em>' + esc(e.relation) +
        '</em> <a href="/concept-' + esc(e.object) + '">' + esc(e.object) + '</a></p>' +
        '<p class="meta">' + famLine + '</p><ul class="refs">' + refs.map(item).join('') + '</ul>' +
        '<p class="meta" style="overflow-wrap: anywhere; word-break: break-word">IRI: <code>' + esc(iri) + '</code></p>' +
        '<p><a href="/concept-' + esc(e.subject) + '#r-e' + ei + '">See it on the concept page</a> · <a href="/symbolicworld-graph.ttl">the graph in Turtle</a></p>'
    }
  }
}
</script>`
  writeFileSync(here('./public/record.html'), renderPage({
    slug: 'record', title: 'Record', where: 'record', body: recordBody,
    head: '<meta name="robots" content="noindex">',
    style: '#rec .triple{font-size:1.15rem} #rec ul.refs{list-style:none;padding:0} #rec blockquote{margin:.6rem 0 .2rem} #rec .meta{font-size:.85rem;opacity:.85;margin:.15rem 0}',
  }))
  V2_COPY.push(['public/record.html (generated)', recordBody.replace(/<script[\s\S]*<\/script>/, '')])
}

// ------------------------------------ R10.0 / R10.9 · the copy assertions ---
// Two rules the build enforces rather than trusts:
//  1. Every count-like number in user-facing copy must come from atlas.json meta.
//     A hardcoded "1147" survives a merge and quietly lies; the build now fails
//     on one instead.
//  2. "load-bearing" is banned from our own copy. It is NOT stripped from the
//     rendered source document (docs/FAMILY_DEFINITIONS.md uses the phrase), as
//     paraphrasing that document is a stronger prohibition.
//
// Both rules scan INTERFACE COPY only — the templates and strings we write. The
// graph's own data is deliberately not a copy source: quotes, correction_note
// and refs in atlas.json are evidence and provenance, and rewriting them to suit
// a style rule would be falsifying the record. One gate correction (edge e904,
// CW 9ii §70) legitimately uses "load-bearing" to explain what the bare relation
// drops; it renders in that claim's receipts and must never trip the ban. So do
// not add atlas.json, seed.json, families.json or validations.json to
// `copySources` — the exemption is the absence, and it is the point.
const allowedNumbers = new Set([
  ...Object.values(meta.counts), ...Object.values(meta.frozen).filter(v => typeof v === 'number'),
  ...Object.values(methodTokens || {}).filter(v => typeof v === 'number'),
  ...Object.values(meta.familyLayer.states || {}), meta.familyLayer.families, meta.normalized,
  core.length, bridges.length, guided.length, guidedReverse.length,
  ...volumes.flatMap(v => [v.references, v.edges]), ...Object.values(meta.voices || {}),
  ...Object.values(meta.layers || {}),
  // R3.5 — every count the families page prints comes from the derived map, so
  // the map's own numbers join the allowlist. A literal on that page that the
  // map cannot produce is exactly what this check exists to catch.
  ...Object.values(famMap.totals), famMap.totals.no_family + famMap.totals.text_undecided,
  ...famMap.provenance.map(p => p.edges),
  ...famMap.families.flatMap(f => [f.edges, ...f.strings.map(s => s.edges)]),
  ...famMap.homeless.map(r => r.edges), ...famMap.text_undecided.map(r => r.edges),
  ...FAM_COPY_NUMBERS,
  // V2 — the figures the v2.0 pages interpolate, collected at the point each
  // one is computed (see `derived` above).
  ...V2_NUMBERS
].filter(n => Number.isFinite(n)))

const copySources = [
  ['docs/METHOD_COPY.md (wired verbatim)', methodHTML, METHOD_CONSTANTS],
  // The families page's own exposition (NOT the definitions document it renders
  // below the rule — that is the source, and paraphrasing it is the stronger
  // prohibition). BACKLOG item 3's checklist binds this copy, so it is scanned
  // like any other page we write.
  ['public/families.html (generated exposition)', famPageCopy],
  ['atlas.html', readFileSync(here('./atlas.html'), 'utf8')
    .replace(/<style[\s\S]*?<\/style>/g, '').replace(/<!--[\s\S]*?-->/g, '')
    .replace(/<[^>]+>/g, ' ')],
  ['src/main.js', readFileSync(here('./src/main.js'), 'utf8')],
  ['src/concordance.js', readFileSync(here('./src/concordance.js'), 'utf8')],
  ['src/assembly.js', readFileSync(here('./src/assembly.js'), 'utf8')],
  ['src/checker.js', readFileSync(here('./src/checker.js'), 'utf8')],
  // V2-R6 — a new page joins this scan in the commit that creates it. The
  // evidence it carries (quotes, relation strings, citations) is stripped
  // first, for the reason recorded above `stripEvidence`.
  ...V2_COPY
]
const copyProblems = []
for (const [name, text, extraAllowed] of copySources) {
  const scan = name.endsWith('.js')
    // only string and template literals carry copy; code and CSS numbers do not
    ? (text.match(/`[^`]*`|'[^'\n]*'|"[^"\n]*"/g) || []).join('\n')
    : text
  for (const m of scan.matchAll(/\b\d{3,4}\b/g)) {
    const n = Number(m[0])
    if (allowedNumbers.has(n)) continue
    if (extraAllowed && extraAllowed.has(n)) continue
    if (n >= 1900 && n <= 2100) continue            // years
    if (/(?:ms|px|rem|zoom|duration|width|height|top|left|z-index|opacity|\bcw\b|paragraph|§|zenodo|doi|pull\s+request)/i
      .test(scan.slice(Math.max(0, m.index - 40), m.index))) continue   // geometry, timing, citations, pull request numbers
    copyProblems.push(`${name}: literal ${n} in copy is not derived from atlas.json meta`)
  }
}
for (const [name, text] of copySources)
  if (/load-bearing/i.test(text)) copyProblems.push(`${name}: the banned phrase "load-bearing" appears in copy`)

if (copyProblems.length) {
  console.error('\nCOPY CONTRACT FAILED (R10.0/R10.9):')
  for (const p of copyProblems) console.error('  · ' + p)
  process.exit(1)
}
console.log(`copy contract: ok — ${allowedNumbers.size} meta-derived numbers allowed, no banned phrases`)
