// The quoted share of the graph, as release-note tokens (BACKLOG item 17).
//
// tools/findings/quote_share_report.py is the reference: it computes the shares
// and gates them. This file runs its --json mode and renders three tokens for
// docs/RELEASES.md; it computes no share itself. web/build-atlas.mjs binds them
// with the other release tokens, and tests/test_quote_share.py compares them
// with the report's own figures.
//
// Integers are written without thousands separators, as every other release
// token is: the copy contract reads "138,468" as the fragments 138 and 468,
// which no derivation produces.

import { spawnSync } from 'node:child_process'

// The report's figures, or null when the script does not run or prints no JSON.
// Exit 1 is a breach, which preflight's quoted-share gate refuses; the figures
// it prints are still the figures, so they are read either way.
export function readQuoteShare (repoDir) {
  const p = spawnSync('python3', [`${repoDir}tools/findings/quote_share_report.py`, '--json'],
    { cwd: repoDir, encoding: 'utf8' })
  try { return JSON.parse(p.stdout) } catch { return null }
}

const pct = (x) => `${x.toFixed(2)}%`

// tokens: the three strings an entry can use. numbers: every integer the table
// prints, for the copy contract's allowlist.
export function quoteShareTokens (report) {
  const rows = report.volumes
  const a = report.aggregate
  // the first volume at the maximum, as Python's max() picks it
  const hi = rows.filter(r => r.pct != null).reduce((best, r) => (!best || r.pct > best.pct ? r : best), null)
  const table = [
    '| Volume | Quoted words | Volume words | Quoted share |',
    '|---|---:|---:|---:|',
    ...rows.map(r => `| CW ${r.volume} | ${r.quoted} | ${r.corpus ?? 'n/a'} | ${r.pct == null ? 'n/a' : pct(r.pct)} |`),
    `| All ${a.volumes} volumes | ${a.quoted} | ${a.corpus} | ${pct(a.pct)} |`
  ].join('\n')
  return {
    tokens: {
      quote_share_aggregate: pct(a.pct),
      quote_share_highest: hi ? `CW ${hi.volume} at ${pct(hi.pct)}` : 'n/a',
      quote_share_table: table
    },
    numbers: [...rows.flatMap(r => [r.quoted, r.corpus]), a.quoted, a.corpus, a.volumes]
      .filter(n => Number.isFinite(n))
  }
}
