# Stage table: records and rules

This note explains how `tools/findings/ablation.py` counts references through
the mining pipeline, which record feeds each stage, and where the records stop.
It states no results. Every number comes from the command below, and
`tests/test_ablation.py` requires its output to equal
`tools/findings/expected_ablation_v2.4.0.json`.

```
python3 tools/findings/ablation.py              # full output, every window
python3 tools/findings/ablation.py --summary    # overall, per volume, per generation
python3 tools/findings/extract_ablation_counts.py --check   # only where pipeline/work exists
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
