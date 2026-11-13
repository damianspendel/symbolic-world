# Gate baselines on the Study B items

Three runs, all on 2026-11-13, approved by Damian the same day (the "Needs a new run" list in `tools/findings/BASELINE.md`). Each run gates the 200 Study B items with the Study B gate prompt and inputs, changing only the gate model:

1. Self-verification. The proposer's own family, Opus (claude-opus-5-5), as the gate.
2. Auditor family as the gate. gemini-3.1-pro-preview, the model that runs the cross-vendor audit.
3. The current Fable model (claude-fable-5-2) on the same planted errors. Study B ran on claude-fable-5 in September 2026.

The results file per run holds verdict labels, corrected field names and scores. It holds no paragraph text, quote or gate reason.

## Design

The items are Study B's: 100 planted errors, 25 in each of four classes, and 100 untouched production references as controls. They were drawn at seed 20260901 from graph commit 12635b0 and planted on 2026-09-01 (`docs/experiments/study_b/DESIGN.md`, `plant_manifest.json`). The sealed key is `pipeline/work/study_b/key.json`, unchanged.

How Study B was run, from `tools/studies/study_b_gate.py` and the `jungkg-study-b` scheduled task:

- The prompt is `study_b_gate.PROMPT`, written to `GATE_PROMPT.md`. The gate judges six things per item (quote verbatim, support, referents, relation strength, claim type, confidence) and returns TRUE, CORRECTED or FALSE with corrections and a one-line reason.
- The inputs are `items.json` with each item's full paragraph joined from the local corpus, in eight chunks of 25 (`prepare --chunk 25`).
- The gate was a Claude Code subagent on a Fable model, one subagent per chunk, two chunks per firing. Verdicts were collected per chunk from `raw_cNN.json`.
- Blinding: the gate sees the claim fields and the paragraph. It never sees the key, the class, whether an item was touched, or that a study is running.

How the baselines reproduce it:

- `gate_baseline.py prepare` rebuilds the prompt and the eight chunks with Study B's own code and refuses to continue unless each chunk equals Study B's `gate_input_cNN.json` item for item and the prompt equals Study B's `GATE_PROMPT.md`. All three runs passed that check.
- Opus and Fable: one Claude Code general-purpose subagent per chunk (model alias `opus` or `fable`), eight per run, each given this instruction and nothing else:

  > Your instructions are in `<dir>/GATE_PROMPT.md`. Read it and follow it exactly. Your items are in `<dir>/gate_input_cNN.json`; those two files are the only ones you read. Write the JSON array the instructions ask for, and nothing else, to `<dir>/raw_cNN.json`. Then reply with one line: "wrote <count> verdicts".

  Every subagent made exactly three tool calls (two reads, one write). The resolved model id comes from the subagent transcripts.
- Gemini: one `generateContent` call per chunk, built as `pipeline/crossvendor_run.py` builds its calls: the prompt, then `ITEMS:` and the chunk as JSON in one user turn, `temperature` 0, JSON response type, the key in the `x-goog-api-key` header. Batch size 25, as in Study B.
- Verdicts are validated with Study B's collect rules and scored by `tools/studies/study_b_score.py`, imported and unchanged (see Scoring).

Run directories are `pipeline/work/baselines/r1` (Opus), `r2` (Gemini) and `r3` (Fable). They are gitignored and hold the inputs, raw outputs with reasons, the scorer's full output and the usage logs.

## Scoring

Two rules, both fixed before these runs:

- Pre-registered (Study B, RULES #14). A planted error is caught only if the verdict is CORRECTED or FALSE and the reason or corrections name the corrupted component, tested mechanically by `study_b_score.names_component`. `score_baseline.py` points the scorer's verdict directory at the run and calls its `main()`. The scorer also checks each verdict's study stamp against the key. Run against Study B's own verdicts, the wrapper returns 76/100 and 88/100, matching `study_b/RESULT.json`.
- Any flag (E1b). Any CORRECTED or FALSE verdict counts, with no diagnosis required. `tools/findings/planted_errors.py` reports Study B on this rule as `flagged_any`.

Specificity is the share of the 100 controls returned TRUE. The rule does not change it. The controls are production references, so a flag on one may be a real nuance the gate found, and specificity is a lower bound.

Intervals are Wilson 95%, from the scorer's own `wilson()`.

## Results

Pre-registered rule (flagged and diagnosed):

| | Study B, claude-fable-5 (2026-09) | claude-fable-5-2 (now) | claude-opus-5-5 (self) | gemini-3.1-pro-preview |
|---|---|---|---|---|
| Sensitivity | 76/100 (67–83) | 84/100 (76–90) | 87/100 (79–92) | 75/100 (66–83) |
| Specificity | 88/100 (80–93) | 77/100 (68–84) | 60/100 (50–69) | 70/100 (60–78) |
| Near-referent drift | 24/25 (80–99) | 25/25 (87–100) | 24/25 (80–99) | 24/25 (80–99) |
| Subject expansion | 24/25 (80–99) | 24/25 (80–99) | 25/25 (87–100) | 23/25 (75–98) |
| Analogy to identity | 18/25 (52–86) | 21/25 (65–94) | 20/25 (61–91) | 16/25 (45–80) |
| Hedge deletion | 10/25 (23–59) | 14/25 (37–73) | 18/25 (52–86) | 12/25 (30–67) |
| Flagged, not diagnosed | 4 | 6 | 5 | 7 |

Any-flag rule (E1b):

| | Study B, claude-fable-5 | claude-fable-5-2 | claude-opus-5-5 | gemini-3.1-pro-preview |
|---|---|---|---|---|
| Sensitivity | 80/100 (71–87) | 90/100 (83–95) | 92/100 (85–96) | 82/100 (73–88) |
| Specificity | 88/100 (80–93) | 77/100 (68–84) | 60/100 (50–69) | 70/100 (60–78) |
| Near-referent drift | 24/25 (80–99) | 25/25 (87–100) | 24/25 (80–99) | 24/25 (80–99) |
| Subject expansion | 24/25 (80–99) | 25/25 (87–100) | 25/25 (87–100) | 24/25 (80–99) |
| Analogy to identity | 20/25 (61–91) | 22/25 (70–96) | 21/25 (65–94) | 19/25 (57–89) |
| Hedge deletion | 12/25 (30–67) | 18/25 (52–86) | 22/25 (70–96) | 15/25 (41–77) |

Verdicts over all 200 items (TRUE / CORRECTED / FALSE): Study B 108 / 75 / 17; claude-fable-5-2 87 / 88 / 25; claude-opus-5-5 68 / 108 / 24; Gemini 88 / 80 / 32.

What the numbers support, and no more:

- Every gate flags more controls than Study B's gate did. A higher catch rate and a lower specificity move together, so sensitivity alone does not rank the gates.
- Opus as its own family's gate catches the most planted errors (87/100) and leaves the fewest controls alone (60/100). It flagged 40 of 100 production references that had passed the Fable gate and the Gemini audit.
- Gemini as the gate catches about what Study B's Fable gate caught (75 against 76) at lower specificity (70 against 88).
- The current Fable model catches more than claude-fable-5 did (84 against 76) and passes fewer controls (77 against 88). Most of the gain is in hedge deletion and analogy to identity, the two classes Study B found weakest.
- Every run is a single pass with no repeats, so run-to-run variance at temperature 0 or at the subagent defaults is unmeasured. Most intervals overlap. Whether a flagged control is a real error or a false positive is not settled here; that needs a reading of the flagged controls.

Each results file lists the missed items and the flagged controls by item number, so the overlap between gates can be computed from the files.

## Cost

- Gemini, measured from `usageMetadata` on every response: 8 calls, no retries, 91,208 input tokens, 13,651 output tokens and 64,698 thinking tokens. At the paid standard price for prompts up to 200k tokens, $2.00 per million input and $12.00 per million output including thinking (Google AI Studio pricing page, read 2026-11-13), the run cost $1.12.
- Opus, from the subagent transcripts, deduplicated per API call: 24 calls, 48 uncached input tokens, 564,181 cache-write tokens, 1,456,656 cache-read tokens and 62,365 output tokens.
- Fable, the same way: 24 calls, 48 uncached input, 555,012 cache-write, 1,471,710 cache-read and 45,685 output tokens.

Not measured: a dollar cost for the Opus and Fable runs. The subagent runs expose no per-call price. Their token counts also include each subagent's harness system prompt and the repository's CLAUDE.md, so they are not the gate input alone. Gemini's counts cover the prompt and items only.

## Deviations from Study B

- Study B's exact instruction to its subagent is not on record. The task prompt says only that a Fable-family subagent judged each chunk. The instruction used here is quoted above. It adds a file read and a file write and nothing about the task.
- The subagents wrote their array to `raw_cNN.json` and did not return it in their reply. Study B's `collect --raw` path implies the same file, but that is unconfirmed.
- Study B ran two chunks per firing over several firings on 2026-09-01 and 02. Here each run's eight chunks ran in parallel.
- Subagent context. The subagents start in this repository, so their context carries CLAUDE.md, which describes the pipeline and names Study B. Study B's own Fable subagent ran from the main checkout with the same kind of file in context, so blinding is the same as Study B's and no stronger. The working paths were neutral (`baselines/r1` and so on), where Study B's were `study_b/`. Gemini saw only the prompt and the items.
- The gate model differs by design. The Fable run used claude-fable-5-2, the model the `fable` alias resolved to on 2026-11-13.
- The Gemini call path follows `crossvendor_run.py`'s request body and uses Study B's batch size of 25, not that script's default of 20. It also logs `usageMetadata`, `modelVersion` and `finishReason` per call. Every call finished with STOP and reported `modelVersion` gemini-3.1-pro-preview.

## Reproduce

From the repository root, with the corpus and Study B's work files present:

```
python3 tools/studies/baselines/gate_baseline.py prepare r1      # also r2, r3
# r1 and r3: one subagent per chunk with the instruction above, models opus and fable
python3 tools/studies/baselines/gate_baseline.py gemini          # r2
python3 tools/studies/baselines/gate_baseline.py collect r1 --model claude-opus-5-5
python3 tools/studies/baselines/gate_baseline.py collect r2 --model gemini-3.1-pro-preview
python3 tools/studies/baselines/gate_baseline.py collect r3 --model claude-fable-5-2
python3 tools/studies/baselines/score_baseline.py study_b        # check: reproduces 76/100, 88/100
python3 tools/studies/baselines/score_baseline.py r1 --usage pipeline/work/baselines/r1/usage_summary.json
python3 tools/studies/baselines/score_baseline.py r2 --usage pipeline/work/baselines/r2/usage_summary.json
python3 tools/studies/baselines/score_baseline.py r3 --usage pipeline/work/baselines/r3/usage_summary.json
```

## Files

- `self_verification_opus.json`, `auditor_gemini_as_gate.json`, `fable_current.json`: per-item verdict, class, corrected field names and catch flag; both rules' scores with intervals; missed items; flagged controls; usage.
- `tools/studies/baselines/gate_baseline.py`: prepare, Gemini runner, collect.
- `tools/studies/baselines/score_baseline.py`: the wrapper around Study B's scorer.

## Repeat runs

Damian approved two more runs of each gate on 2026-11-13. The first round left run-to-run variance unmeasured. These runs measure it.

### Design

Each gate ran twice more on the same 200 items, with the same prompt, inputs, runner and scorer as its first run. Every run started fresh and blind: new subagents or new API calls, no access to earlier verdicts, and neutral working directories.

| Gate | Model id | First run | Repeat runs |
|---|---|---|---|
| Opus | claude-opus-5-5 | r1 | r4, r5 |
| Gemini | gemini-3.1-pro-preview | r2 | r6, r7 |
| Fable | claude-fable-5-2 | r3 | r8, r9 |

All six repeat runs ran on 2026-11-13, the same day as the first round.

- Opus and Fable: one general-purpose Claude Code subagent per chunk, eight per run, model alias `opus` or `fable`, given the instruction quoted under Design and nothing else. Each of the 32 subagents made three tool calls: two reads and one write. The transcripts show claude-opus-5-5 for every Opus call and claude-fable-5-2 for every Fable call.
- Gemini: `gate_baseline.py gemini --run r6` and `--run r7`, the first round's request body at temperature 0. All 16 calls finished with STOP on the first attempt and reported `modelVersion` gemini-3.1-pro-preview.
- `prepare` checked each run's eight chunks and prompt against Study B's own inputs before the run, and all six passed.

Three gates have three runs each. Study B's original gate, claude-fable-5, keeps its single run from September 2026 and was not repeated. The subagent model setting accepts only the aliases `sonnet`, `opus`, `haiku` and `fable`. On 2026-11-13 the `fable` alias resolved to claude-fable-5-2, and the run had no other sanctioned way to call claude-fable-5. No other model stood in for it.

A run flags an item when its verdict reads CORRECTED or FALSE and passes it when the verdict reads TRUE. Agreement between two runs is the share of items with the same class, and Cohen's kappa on that class. Fleiss' kappa covers the three runs together. The 55 controls are those flagged by at least one gate in the first run (r1, r2 or r3). Reading C's Study B group is drawn from those first-run flags only, and these repeats do not change it.

### Per run

| Gate | Run | Sensitivity, pre-registered | Sensitivity, any flag | Specificity | TRUE / CORRECTED / FALSE |
|---|---|---|---|---|---|
| claude-opus-5-5 | r1 (first) | 87/100 (79-92) | 92/100 (85-96) | 60/100 (50-69) | 68 / 108 / 24 |
| claude-opus-5-5 | r4 (repeat 1) | 84/100 (76-90) | 89/100 (81-94) | 57/100 (47-66) | 68 / 110 / 22 |
| claude-opus-5-5 | r5 (repeat 2) | 85/100 (77-91) | 90/100 (83-94) | 57/100 (47-66) | 67 / 107 / 26 |
| gemini-3.1-pro-preview | r2 (first) | 75/100 (66-82) | 82/100 (73-88) | 70/100 (60-78) | 88 / 80 / 32 |
| gemini-3.1-pro-preview | r6 (repeat 1) | 77/100 (68-84) | 84/100 (76-90) | 67/100 (57-75) | 83 / 81 / 36 |
| gemini-3.1-pro-preview | r7 (repeat 2) | 80/100 (71-87) | 87/100 (79-92) | 59/100 (49-68) | 72 / 98 / 30 |
| claude-fable-5-2 | r3 (first) | 84/100 (76-90) | 90/100 (83-94) | 77/100 (68-84) | 87 / 88 / 25 |
| claude-fable-5-2 | r8 (repeat 1) | 81/100 (72-88) | 86/100 (78-92) | 78/100 (69-85) | 92 / 83 / 25 |
| claude-fable-5-2 | r9 (repeat 2) | 80/100 (71-87) | 84/100 (76-90) | 76/100 (67-83) | 92 / 83 / 25 |

Intervals are Wilson 95%. Specificity is the same under both rules. Study B's single claude-fable-5 run stays at 76/100 pre-registered, 80/100 any flag and 88/100 specificity.

Spread across the three runs, lowest to highest:

| Gate | Sensitivity, pre-registered | Sensitivity, any flag | Specificity |
|---|---|---|---|
| claude-opus-5-5 | 84 to 87 | 89 to 92 | 57 to 60 |
| gemini-3.1-pro-preview | 75 to 80 | 82 to 87 | 59 to 70 |
| claude-fable-5-2 | 80 to 84 | 84 to 90 | 76 to 78 |

### Agreement between runs

Same class (flagged or passed) and Cohen's kappa for each pair of runs, with Fleiss' kappa over all three:

| Gate | Pair | 100 planted: same, kappa | 100 controls: same, kappa | All 200: same, kappa |
|---|---|---|---|---|
| claude-opus-5-5 | r1 and r4 | 95/100, 0.71 | 87/100, 0.73 | 182/200, 0.80 |
| claude-opus-5-5 | r1 and r5 | 96/100, 0.76 | 89/100, 0.77 | 185/200, 0.83 |
| claude-opus-5-5 | r4 and r5 | 93/100, 0.63 | 88/100, 0.76 | 181/200, 0.79 |
| claude-opus-5-5 | Fleiss, three runs | 0.69 | 0.75 | 0.81 |
| gemini-3.1-pro-preview | r2 and r6 | 94/100, 0.79 | 83/100, 0.61 | 177/200, 0.77 |
| gemini-3.1-pro-preview | r2 and r7 | 93/100, 0.73 | 83/100, 0.63 | 176/200, 0.75 |
| gemini-3.1-pro-preview | r6 and r7 | 93/100, 0.72 | 86/100, 0.70 | 179/200, 0.78 |
| gemini-3.1-pro-preview | Fleiss, three runs | 0.75 | 0.65 | 0.77 |
| claude-fable-5-2 | r3 and r8 | 92/100, 0.62 | 89/100, 0.69 | 181/200, 0.81 |
| claude-fable-5-2 | r3 and r9 | 94/100, 0.74 | 89/100, 0.69 | 183/200, 0.83 |
| claude-fable-5-2 | r8 and r9 | 96/100, 0.84 | 94/100, 0.83 | 190/200, 0.90 |
| claude-fable-5-2 | Fleiss, three runs | 0.74 | 0.74 | 0.84 |

Kappa on the planted items is lower than the raw agreement suggests: every run flags most planted items, so chance agreement is already high.

### Controls that change class

| Gate | Of the 55 first-run flagged controls: changed class | flagged in all three runs | passed in all three runs | Of all 100 controls: flagged in every run | flagged in at least one run | Planted items that changed class |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | 12 | 32 | 11 | 32 | 50 | 8 |
| gemini-3.1-pro-preview | 19 | 22 | 14 | 22 | 46 | 10 |
| claude-fable-5-2 | 13 | 16 | 26 | 16 | 30 | 9 |

Every control a gate flagged in all three of its runs is among the 55. Each gate also flagged controls in a repeat that no gate flagged in the first run.

### Is Gemini deterministic at temperature 0?

No. The three Gemini runs sent byte-identical requests. For no chunk did all three runs return the same output. Of the 24 pairings of two runs on one chunk, 2 returned byte-identical output (chunk 1 in r2 and r6, chunk 4 in r6 and r7) and 22 differed. The three runs gave the same label (TRUE, CORRECTED or FALSE) on 153 of 200 items, the same corrections on 127 and the same reason text on 16. Output and thinking token counts also differ from run to run (13,651, 13,439 and 14,190 output tokens; 64,698, 66,776 and 61,867 thinking tokens). Temperature 0 narrows the sampling but does not fix the output of this model.

### What the repeats show

- A gate's headline numbers move by a few points between runs. Opus and Fable sensitivity moved by three to six points and specificity by two or three. Gemini's specificity moved by eleven points, from 70 to 59, with the same requests.
- Agreement within a gate is substantial and short of perfect: pairwise kappa runs from 0.61 to 0.84 on the planted items and on the controls. Between any two runs of the same gate, 4 to 8 of the 100 planted items and 6 to 17 of the 100 controls change class.
- The first round's ordering of the gates mostly holds. Opus's sensitivity range (84 to 87) sits at or above the other two, and Fable's specificity range (76 to 78) sits above both others. Gemini's lowest specificity, 59 in r7, falls inside Opus's range of 57 to 60.
- Flags on controls are the least stable part. Of the controls a gate flagged in at least one run, it flagged between half and two thirds in all three (Opus 32 of 50, Gemini 22 of 46, Fable 16 of 30). A control flag from a single run is weak evidence that the reference is wrong.

### Cost

- Gemini, from `usageMetadata`: r6 cost $1.15 (91,208 input, 13,439 output and 66,776 thinking tokens) and r7 cost $1.10 (91,208 input, 14,190 output and 61,867 thinking tokens), at the first round's price of $2.00 per million input and $12.00 per million output including thinking. The two repeats cost $2.24 together and the three Gemini runs $3.36. Every call succeeded on its first attempt.
- Opus, from the subagent transcripts, deduplicated per API call, 24 calls per run: r4 had 48 uncached input, 565,225 cache-write, 1,453,936 cache-read and 64,689 output tokens; r5 had 48, 532,413, 1,484,556 and 62,417.
- Fable, the same way: r8 had 48 uncached input, 546,863 cache-write, 1,454,128 cache-read and 46,247 output tokens; r9 had 48, 517,309, 1,484,748 and 47,473.

No dollar figure is available for the Opus and Fable runs. The subagent runs expose no per-call price, and their token counts include the harness system prompt and the repository's instructions file as well as the gate input.

### Reproduce the repeats

```
python3 tools/studies/baselines/gate_baseline.py prepare r4      # also r5 to r9
# r4, r5: subagents on opus; r8, r9: subagents on fable; instruction as under Design
python3 tools/studies/baselines/gate_baseline.py gemini --run r6  # also r7
python3 tools/studies/baselines/gate_baseline.py collect r4 --model claude-opus-5-5          # r5 the same
python3 tools/studies/baselines/gate_baseline.py collect r6 --model gemini-3.1-pro-preview   # r7 the same
python3 tools/studies/baselines/gate_baseline.py collect r8 --model claude-fable-5-2         # r9 the same
python3 tools/studies/baselines/repeat_agreement.py usage r4     # each repeat run
python3 tools/studies/baselines/score_baseline.py r4 --usage pipeline/work/baselines/r4/usage_summary.json
python3 tools/studies/baselines/repeat_agreement.py analyze
```

The subagent ids per chunk are in `pipeline/work/baselines/repeat_agents.json`, which `usage` reads to find the transcripts.

### Files for the repeats

- `repeat_opus_run2.json`, `repeat_opus_run3.json`, `repeat_gemini_run2.json`, `repeat_gemini_run3.json`, `repeat_fable_run2.json`, `repeat_fable_run3.json`: the same layout as the first-round files, with item number, class, verdict label, corrected field names, catch flag and scores. No paragraph text, quote or reason.
- `repeat_agreement.json`: per gate, the per-run scores, spread, pairwise agreement and kappa, Fleiss' kappa, the counts and item numbers for the 55 controls, the run coverage and the Gemini determinism check.
- `tools/studies/baselines/repeat_agreement.py`: usage summaries, the agreement analysis and the determinism check.
