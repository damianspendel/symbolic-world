# Registration note for the v3.0.0 readings

Registered on: 2026-11-13. On that date no item of any reading had an answer.

Reader: Damian Spendel, who also built the pipeline. Graph: `seed.json` at tag v2.4.0, sha256 `42ab7afd…ac6903`. Sampling seed: 20261113. Nobody redraws a sample or replaces an item.

### 1. What gets read

| Reading | Items | Drawn from |
|---|---|---|
| A. Published references | 100 of 6,887, stratified by volume and voice | `pipeline/review/v3_reference_sample.json` |
| B. Recall | 40 of 6,936 extracted paragraphs, stratified by volume | `pipeline/review/v3_recall_sample.json` |
| C. Stage decisions and study controls | 185 references: 110 from the per-item stage records of the windowed and second-pass generations, and 75 of the 100 controls of the realistic planted-error study (Study B) | to draw, same seed |
| D. Re-read | the first 25 items of reading A, in reading order | reading A |

Reading C has six groups, mixed in random order with the group hidden. The first five are disjoint. A claim the gate reworded and the audit then flagged sits with the reworded corrections, so the dropped and kept groups show the claim as the auditor read it.

- 20 the gate rejected (of 60)
- 20 dropped after an audit finding (of 174, in proportion to the three drop labels: 6 by a fixed rule, 1 substantive, 13 on no list)
- 20 kept although the audit raised a finding (of 138)
- 20 controls that the gate passed unchanged and the audit passed (of 4,747)
- 30 the gate corrected: 15 where it changed a node or the relation (of 36), and 15 where it changed voice or confidence (of 464)
- 75 Study B controls: all 55 that at least one of four gates flagged in its first run, and 20 drawn from the 45 that none flagged in a first run. The four gates are Fable 5 in the original study (12 flags), Fable 5.2 (23), Opus 5.5 (40) and Gemini 3.1 Pro (30). The app shows the same claim and paragraph Study B used, in the same form as every other item.

### 2. Questions and categories

For every single claim in readings A, C and D, judged against the cited paragraph alone:

Question 1, support. "Does the paragraph support this claim as stated?"

- Supported: the paragraph says this, of these two things, with this relation.
- Partly: the paragraph says something close, and a node or the relation needs a correction for the claim to hold.
- Not supported: the paragraph does not say this, even if Jung says it elsewhere.

A hedge is no reason for Partly. Question 3 takes it.

Question 2, voice. "Whose claim is it?"

- Jung asserts: he states it in his own voice somewhere in the paragraph.
- Jung reports: he gives what a tradition, a text or other people hold, and does not state it himself.
- Jung quotes: he quotes or closely paraphrases a source the paragraph names.

When asserts and reports are both defensible, the answer is reports.

Question 3, hedge. The app asks it after a support answer of Supported or Partly. "Does the paragraph hedge this claim?"

- Yes: the words that state it carry doubt or a condition, such as perhaps, seems, appears, presumably, probably, might, or an if-clause.
- No: the paragraph states it flatly.

A limit of scope, such as "in some texts", is not a hedge. Judge the statement of this claim and not the tone of the paragraph.

Question 4, kind of fault. The app asks it after a support answer of Partly or Not supported. "What is the main fault?" One answer:

| Answer | Meaning | Planted-error class it matches |
|---|---|---|
| Analogy made identity | the paragraph compares or likens, and the claim equates | analogy to identity (Study B), identity overreach (E1b) |
| Neighbouring node | the subject or object is a thing close to the one the paragraph names | referent drift (Study B) |
| Subject widened | the paragraph speaks of something narrower than the claim's subject | subject widening (Study B) |
| Unrelated node | the subject or object has no footing in the paragraph | object swap (E1b) |
| Direction reversed | the relation runs the other way in the paragraph | reversal (E1b) |
| Relation otherwise wrong | the relation is stronger than, or different from, the one stated, and is not a case of the first row | none |
| Other | none of these, with a note | none |

Two planted classes have no row because other questions capture them: a deleted hedge shows as question 3 against the pipeline's confidence, and a flipped voice shows as question 2 against the pipeline's voice.

The app hides the pipeline's voice, its confidence, any source the pipeline names for the claim and, in reading C, what any stage decided and what any gate flagged.

For the 15 corrected claims whose wording changed, the app shows the proposal and the correction as A and B and hides which is which. The sampler balances the order, 8 with the proposal first and 7 with the correction first, and assigns it at random. The reader answers question 1 for A and for B, question 2 once, and then: "Which does the paragraph support better?" A, B, both equally, or neither. Questions 3 and 4 do not apply to these items.

### 3. What counts as correct

- Correct: Supported.
- Partly correct: Partly. The article reports it beside the strict figure and keeps the two apart.
- Wrong: Not supported.
- Voice is correct when the reader's class equals the pipeline's.
- Commitment is correct when the hedge answer matches the pipeline's confidence: yes with medium or low, no with high. A confidence the pipeline lowered from high to medium counts as medium.
- A Study B control is faulty when the reader finds any of the three wrong: support is Partly or Not supported, the voice differs from the item's, or the hedge answer does not match the item's confidence. Otherwise it is clean. The gates judged all three parts, so the reader's verdict covers all three.

### 4. Recall and what counts as missing

Step 1 is blind. The reader lists every relation the paragraph states and locks the list before the app shows the graph. A row counts when the paragraph itself states a relation between two things of a kind the atlas holds, the relation fits a verb phrase of at most three words, and a quote of at most 25 words would carry it. A hedged relation counts. A relation and its converse count once. The voice of a row follows question 2, tie rule included.

Step 2. A row matches a graph claim when both state the same relation between the same two things, in either direction and any wording. A row with no match is missing. A row the reader no longer holds is withdrawn and counts nowhere.

The captured count is the graph claims matched, plus graph claims the reader judges Supported or Partly without having listed them. The total is that count plus the missing rows.

### 5. Primary measures

| Measure | Reading | Interval |
|---|---|---|
| Share of published references Supported, weighted to the population. This is the headline figure | A | 95%, bootstrap within voice class, 10,000 draws |
| The same, unweighted, reported beside it | A | Wilson 95% |
| Voice agreement with the pipeline, overall and for each pipeline class, with the confusion table | A | Wilson 95% |
| Commitment agreement with the pipeline, over items Supported or Partly | A | Wilson 95% |
| Recall, weighted by volume, and blind recall from step 1 alone | B | 95%, bootstrap within volume, 10,000 draws |
| Share of removed claims (rejected or dropped, 40) the reader finds Not supported, beside the same share among the 20 controls. The 20 rejected and the 20 dropped also appear separately, and the dropped by drop label as counts | C | Wilson 95% |
| Share of the 20 kept-despite-finding claims the reader finds Partly or Not supported | C | Wilson 95% |
| Of the 15 reworded corrections, the number where the reader prefers the correction, and the support answers for proposal and correction side by side. Of the 15 relabelled ones, the number where the reader's answers match the labels after correction: the voice answer where the gate changed voice, the hedge answer where it changed confidence, and both where it changed both. Two corrections lowered medium to low, and a hedge answer cannot tell those labels apart, so the analysis counts them apart. It also counts apart any item the reader finds Not supported, which has no hedge answer | C | none: counts, since each group is under 20 |
| Of the 40 controls Opus flagged, the number faulty. The same for each other gate's flags: Fable 5 (12), Fable 5.2 (23), Gemini (30) | C | Wilson 95% |
| Share faulty among the 20 controls no gate flagged in a first run, which estimates the 45 | C | Wilson 95% |
| Corrected specificity of each of the four gates: of the controls the reader finds clean, the share the gate passed. Clean controls among the 45 unflagged come from the sample of 20 | C | the range given by the interval on the sample of 20 |
| Catch rate of each gate on real faults: of the controls the reader finds faulty, the share the gate flagged | C | the same range |
| Agreement of the re-read with the first reading on support, voice and hedge, raw and Cohen's kappa | D | none |

### 6. Decided in advance, and exploratory

Decided in advance: the measures above, and three breakdowns. Reading A by pipeline voice class. Reading B for the three volumes mined twice against the eight mined once. Fault kinds from readings A and C set beside the catch rates of the planted-error classes they match. Faulty controls counted by the number of gates that flagged them, from none to four.

Everything else is exploratory and the article labels it so: results for single volumes, by family, by pipeline generation, by reading time or device, an estimate of accuracy before the checks, and anything suggested by the notes. A group of fewer than 20 items appears as counts, with no rate.

Four expectations, written before reading. They are not thresholds, and no result changes what gets reported:

- Strict support in reading A is at least 80%.
- Voice agreement is lower for claims the pipeline labels reports than for those it labels asserts.
- Recall is below 50%, and lower in the volumes mined once.
- Between 10 and 20 of the 40 controls Opus flagged are faulty, and controls flagged by more gates are faulty more often.

### 7. The re-read

Damian reads the first 25 items of reading A a second time under the reader name `author-reread`, at least 14 days after he saved item 25. The re-read runs under its own reader name, and the app loads only that reader's records, so it shows him none of his first answers. The first reading stays the record.

### 8. A second reader

If one appears, they read the first 50 items of reading A in reading order, under their own name, from their own copy of the Collected Works or at the Mac. Neither reader discusses an item until both have finished. The article reports raw agreement and Cohen's kappa on support, voice and hedge. Damian's figures stay the primary ones, with one added figure: the share Supported among the items where both readers gave the same support answer. Nobody relabels an item to reach a consensus.

### 9. Comparisons scored against these readings

- Extractors. Damian matches each extractor's output for the 40 paragraphs to his locked listing by the rule in part 4, without seeing which extractor produced a row.
- Judges on planted errors. A planted error counts as caught only if the judge flags the item and its reason names the planted part, as in Study B.
- Repeat runs of the judges. Each gate that can still run judges the 200 Study B items three times in all: its first run and two repeats. For each gate the article reports, for every pair of runs, the share of items that get the same verdict, pass or flag, with Cohen's kappa, and Fleiss's kappa over the three, for planted items and controls separately. A difference between two gates that is no larger than a gate's own difference between runs is not read as a difference. The flags used in reading C and in part 5 are those of the first runs, and a repeat run changes neither the controls drawn nor those measures. This rule was written on 2026-11-13 before any repeat run returned. The repeats finished before the note's commit, and no reader's answer existed at either time.

### 10. Stopping rules

- A reading is complete when every item has an answer. No analysis runs on a reading before that. The one exception is the time taken, checked after the first ten items.
- Answers may change until Damian closes a reading. Closing means committing the record. Nothing changes after.
- The reader skips no item. If the app shows damaged paragraph text, the printed book at the given volume and paragraph decides.
- If a reading is not complete by 10 January 2027, the article reports the items read so far, in reading order, as a partial reading with its count.
- Faults found by reading get corrected in v3.0.0. The figures describe v2.4.0 as drawn.
- Any departure from this note goes into a dated addendum. Nobody edits the note after the commit.

### 11. Where the text is and how it reaches the reader

- The paragraph text of the sampled items sits on Damian's Mac only: in the corpus file, and in an installed copy of the sampled paragraphs under `~/Library/Application Support/sw-reading/`. Git tracks neither.
- The app runs on that Mac and listens on 127.0.0.1:8792.
- Damian may also read on his own phone. A Cloudflare tunnel he already runs serves the app at a private address on his own domain, behind Cloudflare Access limited to his email address with a one-time PIN. On that route the app sends the text of one item at a time. It travels encrypted from the Mac to Cloudflare and from Cloudflare to the phone, and Cloudflare's servers handle it in passing. The app sends every response with a no-store header, so neither Cloudflare nor the phone's browser keeps a copy.
- Nobody else gets that route. A second reader reads from their own books or at the Mac, as part 8 says.
- The app writes the records on the Mac, and the build copies them into `pipeline/review/`.
- The device changes no rule in this note. The app records for each saved item whether the answer came from the Mac or the phone.

