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
