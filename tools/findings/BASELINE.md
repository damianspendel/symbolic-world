# Baselines for the verification method: what the records give and what needs new runs

Backlog v3.0.0, item E. This note compares the checked pipeline with weaker ones. It lists the comparisons the existing records support without any new model call, and those that would need one. Nothing in the second list runs without Damian's word.

## From the records, no new run

1. Unchecked proposals as the baseline. `tools/findings/ablation.py` gives the funnel per volume and overall. In the 91 windows with a count at every stage, 5,835 proposals became 5,699 after the pre-check, 5,640 after the gate and 5,474 after adjudication. The newer gates returned 5,066 TRUE, 633 CORRECTED and 60 FALSE, with the kinds of correction counted. So the records show what an unchecked pipeline would have published, and how much each stage changed. They give no independent measure of whether the dropped or corrected proposals were wrong: the gate judged them, and the gate is the stage under test.
2. Single-vendor against cross-vendor. The gate (Fable family) and the audit (Gemini) judged the same references. The records give 5,247 passed outright and 409 findings among the audited references, and the adjudication outcome of each finding. A per-reference table of gate verdict against audit verdict needs a small extension of `extract_ablation_counts.py`. The records hold the reference ids, so that table needs no model call.
3. The gate's sensitivity on known errors. `tools/findings/planted_errors.py` recomputes Study B (n=200, sensitivity 76 of 100, specificity 88 of 100) and E1b (86 of 100, 93 of 100) from their records.
4. Selection against recall. `one_pass_share` in `tools/findings/findings.py` gives the first pass's share of the two-pass trilogy (35.6%). The July blind re-mine (E4, 37.5% pair overlap) is on record.
5. People against the pipeline. `tools/review/analyze.py` gives support accuracy, voice agreement and kappa once Damian reads the 100 references, and recall once he reads the 40 paragraphs.

## Needs a new run

- Self-verification against cross-family verification. The paper's central rule is that the model that proposes never signs off. The direct test gates a sample of proposals with a model from the proposer's own family, and scores both gates against Damian's labels or the planted-error key. A sample of 200 references would cost a few dollars at the measured rates.
- A different auditor family as the gate. The same sample, gated by Gemini, shows whether the order of the two checking families matters.
- The planted errors on the current models. Study B ran on claude-fable-5 in September 2026, and the later batches used later Fable versions.
- A human reading of dropped and corrected proposals. This needs no model call, only Damian's time. It would give the gate's precision: how often a FALSE or CORRECTED verdict was right. The candidates files are local, so the sample can be drawn without new mining.

## Cautions the records raise

- The site's "5,968 proposed became 5,582 merged" comes from the batch prose. Counted from the record files, the same windows give 5,905 proposals plus 63 that exist only in prose, and 5,583 merged, because the build deferred one reference in `b-cw11-14` and merged it later.
- The second pass reused the first pass's batch names for CW 12 and 13 and overwrote its working files. The first pass's proposals for those windows are gone. Its gate and audit counts survive.
- 666 references at v2.4.0 carry no stamp that names a window, so no window-level table can place them.
