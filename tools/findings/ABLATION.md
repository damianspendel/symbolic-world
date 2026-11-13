# Stage table: records and rules

This note explains how `tools/findings/ablation.py` counts references through
the mining pipeline, which record feeds each stage, and where the records stop.
It states no results. Every number comes from the command below, and
`tests/test_ablation.py` requires its output to equal
`tools/findings/expected_ablation_v2.4.0.json`.

```
python3 tools/findings/ablation.py              # full output, every window
python3 tools/findings/ablation.py --summary    # overall, per volume, per generation, per era
python3 tools/findings/extract_ablation_counts.py --check   # only where pipeline/work exists
python3 tools/findings/extract_stage_items.py --check       # the per-item table, same condition
```

## Stages

The unit is the reference: one citation of one paragraph for one claim. Each
window is one row with these columns.

| Column | Meaning |
|---|---|
| `proposed` | references in the miner's candidates file |
| `after_precheck` | references in the pre-checked file |
| `gate_records` | verdicts in the Fable gate file |
| `after_gate` | references the gate kept |
| `audit_records` | verdicts in the Gemini cross-vendor file |
| `after_audit` | references the auditor passed outright (`PASS` or `SUPPORTED`) |
| `after_adjudication` | references kept once the auditor's findings went through adjudication |
| `merged` | references in `seed.json` at the tag whose audit stamp names the window |

`after_audit` is smaller than `after_adjudication` by design. A finding goes to
adjudication, and adjudication keeps some findings with a correction or an
audit note. The audit columns therefore read: the auditor passed this many, it
flagged the rest, and adjudication kept this many in all.

The output gives two summaries for each volume, for each pipeline generation
and overall. `funnel_complete_windows` sums only the windows that have a count at
every stage, so each step compares the same windows. `columns` sums each stage
over every window that has it and gives the number of windows, so coverage is
visible.

## Where each record lives

| Record | Place | In git |
|---|---|---|
| batch list, windows, result prose | `pipeline/state.json` | yes, read at the tag |
| merged references and audit stamps | `seed.json` | yes, read at the tag |
| July 2026 candidate sets and gate verdicts | `pipeline/batches/cw14_candidates*.json`, `gate*_verdicts.json`, `b-cw12-1..4`, `b-union-1..2` | yes, read at the tag |
| proposals, pre-check, gate, audit | `pipeline/work/<batch>_candidates.json`, `_prechecked.json`, `_gate.json`, `_crossvendor.json` | no |
| adjudication, trilogy second pass | `pipeline/work/<batch>_adjudication.json` | no |
| adjudication, windowed batches | constants in `pipeline/work/merge_<batch>.py` | no |
| first-pass gate stages | `pipeline/work/<batch>_stage1_verdicts.json`, `_stage2_verdicts.json`, `_corrected.json` | no |
| first-pass audit, CW 12 and CW 13 | `pipeline/work/stale_first_pass/<batch>_crossvendor_c*.json` | no |

The records in `pipeline/work` stay on the machine that ran the pipeline,
because they hold quotes and paragraph text. `extract_ablation_counts.py`
reduces them to `tools/findings/ablation_counts.json`, which git tracks. That
file holds counts, verdict labels, correction kinds and the sha256 of each file
read. It holds no quote, paragraph text, reason or note, and the test checks
this.

## Generations

The pipeline changed shape three times, and the records changed with it.

- `july-tracked`: the CW 14 candidate sets and `cw8_candidates1`. Candidates and
  gate verdicts are in git. There is no pre-check, no audit per batch and no
  stamp naming the batch, so only the first two stages have counts.
- `staged` and `staged-first-pass`: `b-union-1`, `b-union-2`, the seven Aion
  windows and the first pass over CW 12 and CW 13. A stage-1 gate gave
  `SUPPORTED`, `PARTIAL` or `WRONG`; a stage-2 gate flagged voice problems;
  `_corrected.json` held what survived.
- `windowed`: `b-cw9i-1` to `b-cw6-5`. Pre-check, a gate with `TRUE`,
  `CORRECTED` or `FALSE`, an audit with `PASS` or `FINDING`, and a merge script.
- `trilogy-second-pass`: the 26 windows over CW 14, 12 and 13 run from
  2026-11-11. The same stages, with the adjudication in a JSON file read by
  `pipeline/mining/merge_trilogy.py`.

## Eras

Generations follow the shape of the records. Eras follow the method, and the
paper reports by era. Each batch gets one label from its place in the batch list
of `pipeline/state.json` at the tag, which lists batches in the order they ran.

| Era | Batches | Rule |
|---|---|---|
| `july` | the CW 14 candidate sets and `cw8_candidates1` | every batch listed before `b-cw12-1` |
| `windowed-pre-form-rule` | `b-cw12-1` to `b-cw9ii-2`, with `b-union-1` and `b-union-2` | from `b-cw12-1` up to the batch before `b-cw9ii-3` |
| `form-rule` | `b-cw9ii-3` to `b-cw6-5` | from `b-cw9ii-3` on, first pass |
| `second-pass` | `b-cw14-*` and every `*-pass2` id | the trilogy pass begun on 2026-11-11 |

The two inner boundaries come from the working context. The clause-predicate
defect begins at `b-cw12-1`, the first windowed `b-` batch. The form rule went
into the miner's briefing on 2026-08-05, and `b-cw9ii-3` was the first batch
mined under it. The two `b-union` batches ran between `b-cw12-3` and `b-cw12-4`
and fall in the second era by the same rule.

The records show one more break inside `form-rule`: from `b-cw9i-1` on, the
pipeline adds a pre-check file and the gate's labels change from `SUPPORTED`,
`PARTIAL` and `WRONG` to `TRUE`, `CORRECTED` and `FALSE`. That break is the
`staged` to `windowed` change of generation, and the output already reports it
under `by_generation`. It does not change the miner's instructions, so the era
labels do not split there.

`ablation.py` gives each window its `era` and reports `by_era` with the same two
summaries as the other groupings. No window in `july` or
`windowed-pre-form-rule` has a count at every stage, so for those eras only
`columns` carries numbers.

## Per-item table

`tools/findings/extract_stage_items.py` writes `tools/findings/stage_items.json`:
one row for each proposed reference in each of the 134 windows, with its label
at each stage. It reads the same records as `extract_ablation_counts.py` and
follows each reference through them in the order the merge scripts do.

A row holds the batch, volume, paragraph, era, generation, the record the
proposal was read from and its position there, and these stage fields:

| Field | Values |
|---|---|
| `precheck` | `pass`, `fail`, or null where the window has no pre-check record |
| `gate` | the gate's label as written, or null |
| `gate_corrections` | the fields the gate's correction changed (rule 7), with `stage2:` flags |
| `gate_kept` | whether the reference left the gate: `FALSE` drops it; in the staged generations, presence in the post-gate file decides |
| `audit` | the auditor's label as written, or null |
| `adjudication` | for a flagged reference, the outcome the replay gives (rule 4); `kept-after-finding` or `dropped-after-finding` where only a post-audit file says what survived |
| `kept` | survived adjudication |
| `merged` | carries this window's stamp at the tag; null for windows no stamp names |
| `claim_id` | the RDF claim id (`tools/query/export_rdf.claim_ids`) of the merged reference |
| `dropped_at` | `precheck`, `gate`, `adjudication`, `not-recorded`, or null |

The row holds no node id, relation, quote, reason or note. The id is the first
16 hex digits of the sha256 of `batch|subject|relation|object|volume|paragraph`
over the proposal as the miner wrote it, with `#2`, `#3` appended for a repeat
within one window. The review app recomputes it from the local record.

Rows come from the proposals file where one belongs to the window. Where none
does, they come from the nearest earlier record, and the window's `missing`
list says which: the pre-checked file with its dropped list (`b-cw9i-3`), or the
gate's input (the first pass over CW 12 and CW 13, whose proposals the second
pass overwrote). The July rows come from the candidate sets in git; their gate
verdicts are numbered by edge and apply to every reference of the edge.

The staged generations key their audit verdicts by a number `n`, and which list
`n` counts differs by window. The table uses one rule per window, records it in
`audit_alignment`, and checks it: each merged reference's stamp at the tag
records the auditor's label, and the label the alignment gives must match it.
All aligned windows pass the check. The one mismatch, in `b-cw12-5`, is a
`WRONG` verdict whose stamp reads `SPLIT-ADJUDICATED`, which is what
adjudication made of it. Two windows cannot be checked this way. `b-cw12-4` has
no stamps, and its audit's numbers are read as the gate's own (the audit skips
the one number the gate run dropped). `b-union-2`'s stamps were rewritten
after merge and record no audit label. The plain-name audit chunks of
`b-cw12-1` to `-3` belong to the second pass, so those rows have no audit.

A merged row is matched to its stamped reference by the final triple and
locator, then by subject, object and locator, then by locator where one row and
one reference remain. `merged_unmatched` counts what is left on each side.

`tests/test_stage_items.py` requires the rows to add up to `ablation.py`'s count
for every window and stage where both give one, 893 pairs at v2.4.0. Two
exclusions apply. A gate recorded only as a tally (`b-cw9ii-3` to `-7`) has no
rows to count, and a stamped reference that matches no row (one in `b-cw11-14`,
which `ablation.py` already marks inconsistent) is subtracted from the merged
count.

## Rules

1. A stage with no record has no count. The row says why in `missing`.
2. A file named after a window counts for that window only when its own window
   field agrees. The second pass reused the names `b-cw12-1` to `b-cw12-8` and
   `b-cw13-1` to `b-cw13-7` for its working files, so those files hold the second
   pass. The first-pass rows read only the stage files, `_corrected.json` and
   `stale_first_pass/`, which the second pass did not write. The row's notes
   record one exception: the pre-checked files of `b-cw9ii-3` to `b-cw9ii-7`
   carry the window header of `b-cw9ii-2`, but every reference in them lies
   inside their own window, so the script reads them as their own record.
3. `after_gate` is the gate's records minus `FALSE` where the gate used
   `TRUE`, `CORRECTED` and `FALSE`, because the merge scripts drop the `FALSE`
   verdicts and nothing else. Where the gate used `SUPPORTED`, `PARTIAL` and `WRONG`, the
   label does not decide survival (the gate run dropped some `PARTIAL`
   claims), so `after_gate` comes only from a `_corrected.json` written after
   the gate.
4. Adjudication for the windowed and second-pass batches is a replay. The
   extractor walks each pre-checked reference through its gate verdict, its
   audit verdict and the adjudication lists, in the order the merge script
   checks them. It parses the merge scripts with `ast` and never runs them. It
   counts a finding on no list as `dropped-unlisted` where the script drops it,
   and as `unadjudicated` where the script would stop. Early scripts drop every
   finding; the extractor counts those as `dropped-by-fixed-rule`.
5. Adjudication for the staged generations has no structured record, except
   where a file written after the audit exists (`b-cw9ii-2` to `b-cw9ii-7`
   `_corrected.json`, `b-cw13-7_adjudicated.json`). Elsewhere it is null.
6. `merged` counts references at the tag whose `crossvendor_checked` stamp names
   the window, before or after merge. For the CW 12 and CW 13 names used by both
   passes, a stamp dated 2026-11-11 or later belongs to the second pass. Batches
   whose references carry no stamp naming them have no `merged` count.
7. Gate correction kinds are the fields a correction changed. For the windowed
   and second-pass gates these are the keys of the `corrections` object. For
   the July gates, whose corrections restate every field, a field counts only
   when its value differs from the candidate's. Stage-2 flags count under
   `stage2:` and their issue label. A first-pass correction written as free text
   counts as `unstructured`.
8. Each label stays as its generation wrote it. The summaries do not merge
   `PARTIAL` into `CORRECTED` or `WRONG` into `FALSE`.

## Checks

A row is `inconsistent` when two records that should agree do not. The checks:

- the gate has one verdict for each pre-checked reference;
- the audit has one verdict for each reference the gate kept;
- the replay leaves no reference without a gate or audit verdict, and no
  verdict unused;
- the audit's `PASS` count equals the `PASS` stamps at the tag;
- `after_adjudication` equals `merged`;
- the result prose in `state.json` agrees with the files, for the number mined
  and the number merged.

A row is `missing` when it has no stage count at all, `partial` when some stage
has none, and `complete` when every stage has a count and every check holds.

## The site's figure

The method page states that across the windows whose records give both counts,
some number of proposed citations became some number of merged ones.
`web/build-atlas.mjs` reads both numbers from the result prose in
`state.json`, using the patterns `Mined N candidates/M refs` and `+K refs`.
`site_figure` in the output recomputes that sum the same way at the tag, then
counts the same windows from the proposals files and the audit stamps, and lists
each window where the two disagree.
