# Reading protocol for the v3.0.0 samples

Four readings for release v3.0.0, all drawn from the graph as tagged at v2.4.0. Reading A checks 100 published references. Reading B estimates recall: how much of what 40 paragraphs state the graph holds. Reading C checks the pipeline's decisions on 110 proposals and the four gates' flags on 75 controls of the planted-error study. Reading D is a second reading of the first 25 items of A. The registration note fixes the questions, the measures and the stopping rules; this protocol describes how the tools carry them out.

## The samples

`tools/review/draw_samples.py` draws A and B from `seed.json` at the v2.4.0 tag, read through git, and refuses to run if the file's sha256 is anything other than `42ab7afd…ac6903`. The random seed is 20261113. Each sample file records the tag, the hash, the seed, the design and the strata, and `--check` redraws in memory and compares. Later changes to `seed.json`, such as family rulings, do not touch any sample.

- References: 100 of 6,887, stratified by volume and voice. Every one of the 33 non-empty cells gets one reference and the rest go in proportion to cell size. Each item carries its cell weight.
- Recall: 40 of the 6,936 extracted paragraphs, stratified by volume in proportion. The population is every extracted paragraph, including the 2,893 that produced no claim, since all of them went through mining. 15 of the 40 have no claim in the graph.

The sample files hold ids, published quotes and locators. The paragraph text of the sampled items stays on the reader's own machine: in the corpus file, `data/paragraphs.jsonl`, and in a local copy of the sampled paragraphs. Git tracks neither.

## Starting a reading

One app serves all four readings. From the repository:

```
python3 tools/review/server.py
```

Then open http://127.0.0.1:8792. The app listens on that local address only. The page has a tab for each reading, A, B, C and D, and a reader field at the top that starts as `author`. Answers save on each item, so a reading can stop and resume at any point. The app records the seconds spent on each item.

A local copy of the same app, with only the paragraph text and claims the samples need, can serve it with no terminal open.

Damian may also read on his own phone, over a private, access-controlled route. On that route the app sends the text of one item at a time, encrypted in transit. The app sends every response with a no-store header, so no copy is kept on the way or in the phone's browser. Nobody else gets that route.

How the app keeps to this: the list of items it sends holds ids and progress and no text, and the text of an item goes out only when the reader opens that item. Every response carries `Cache-Control: no-store` and `X-Robots-Tag: noindex, nofollow`, and the page carries a robots noindex tag. The app answers four paths, the page, the list, one item and the save, and returns 404 for anything else. It serves no file from disk.

The app writes the records locally, and the build copies them into `pipeline/review/`. Each record carries a `device` field that the app sets from the request: `mobile` or `desktop` from the browser's user agent, and `tunnel` when the request came over the private route, otherwise `local`. The device changes no rule. The app keeps nothing else about the request.

The record files go into the repository with the release, notes included. Write no text from the paragraph into a note.

## The questions

The reader judges every single claim in readings A, C and D against the cited paragraph alone, with up to four questions. The app asks question 3 after a support answer of Supported or Partly, and question 4 after Partly or Not supported. On a phone each answer is a large button. At the desktop the keys are 1, 2 and 3 for question 1, q, w and e for question 2, y and n for question 3, b to go back and Enter to save.

1. Does the paragraph support this claim as stated?
   - Supported: the paragraph says this, of these two things, with this relation.
   - Partly: the paragraph says something close, and a node or the relation needs a correction for the claim to hold.
   - Not supported: the paragraph does not say this, even if Jung says it elsewhere.

   A hedge is no reason for Partly. Question 3 takes it.
2. Whose claim is it?
   - Jung asserts: he states it in his own voice somewhere in the paragraph.
   - Jung reports: he gives what a tradition, a text or other people hold, and does not state it himself.
   - Jung quotes: he quotes or closely paraphrases a source the paragraph names.

   When asserts and reports are both defensible, the answer is reports.
3. Does the paragraph hedge this claim?
   - Yes: the words that state it carry doubt or a condition, such as perhaps, seems, appears, presumably, probably, might, or an if-clause.
   - No: the paragraph states it flatly.

   A limit of scope, such as "in some texts", is not a hedge. Judge the statement of this claim and not the tone of the paragraph. The record stores the answer as `hedge`, `yes` or `no`.
4. What is the main fault? One answer, stored as `fault`. Other needs a note.

   | Answer | Meaning | Planted-error class it matches |
   |---|---|---|
   | Analogy made identity | the paragraph compares or likens, and the claim equates | analogy to identity (Study B), identity overreach (E1b) |
   | Neighbouring node | the subject or object is a thing close to the one the paragraph names | referent drift (Study B) |
   | Subject widened | the paragraph speaks of something narrower than the claim's subject | subject widening (Study B) |
   | Unrelated node | the subject or object has no footing in the paragraph | object swap (E1b) |
   | Direction reversed | the relation runs the other way in the paragraph | reversal (E1b) |
   | Relation otherwise wrong | the relation is stronger than, or different from, the one stated, and is not a case of the first row | none |
   | Other | none of these, with a note | none |

   A deleted hedge shows as question 3 against the pipeline's confidence, and a flipped voice as question 2 against the pipeline's voice, so neither has a row.

The app never shows the pipeline's voice label or its confidence, and in reading C never shows what any stage decided or what any gate flagged.

## Reading A: the 100 references

Each item shows the claim (subject, relation, object), its quote, and the full paragraph with the quote marked. Read the whole paragraph, then answer the questions above.

## The second reader

A second reader, if one appears, reads the first 50 items of reading A in reading order, under their own name, from their own copy of the Collected Works or at the machine that runs the app. The phone route is Damian's alone. Start the app with `--first 50` and the reader's name in the reader field. The app then shows reading A's first 50 items only, and their records note the scope. The second reader never sees the author's records. Neither reader discusses an item with the other until both have finished. The analysis reports raw agreement and Cohen's kappa on support, voice and hedge, and the share Supported among the items on which both agree. Damian's figures stay the primary ones. Nobody relabels an item to reach a consensus.

## Reading D: the re-read

Damian reads the first 25 items of reading A a second time, at least 14 days after he saved item 25 of the first reading. Tab D shows those 25 items and saves under the reader name `author-reread`, in `pipeline/review/v3_refs_author-reread.json`. It shows none of the earlier answers. The first reading stays the record. The analysis reports agreement of the re-read with the first reading on support, voice and hedge, raw and as Cohen's kappa.

## Reading B: the 40 paragraphs for recall

Each paragraph appears with its sentences numbered. The reading has two steps, and the order matters.

Step 1 is blind. The graph's claims stay hidden. List every relation between two things that the paragraph states, one row each: subject, relation, object, whose voice, and the number of the sentence that carries it. The voice of a row follows question 2, tie rule included. If the paragraph states no relation, tick the box for that. Pressing "Done listing" saves the list as it stands and locks it. On a phone each row is a stack of fields, with a large button to add a row.

Step 2 shows the claims the graph holds on the paragraph. Match each of your rows to one of them, or mark it missing, or withdraw it if on reflection it is no relation. Then judge each graph claim as supported, partly supported or not supported, as in reading A.

### What counts as a relation

A row counts when all four hold:

- The paragraph states that one thing stands in a relation to another. Both things are of a kind the atlas holds as a node: a concept, a figure, a symbol, a motif, an operation or a substance.
- The paragraph states it itself. A relation that needs another paragraph to establish it does not count.
- The relation fits the graph's form rule: a verb phrase of at most three hyphenated words, with condition, scope and modality outside the predicate. "Is a symbol of" counts. "Is in certain late texts given priority over" is a relation plus a scope, and counts once as the relation.
- A quote of at most 25 words from the paragraph would carry it, which is the graph's own cap. Do not copy the quote. The sentence number is the locator.

These do not count: two things named in one sentence with no stated relation; Jung's remarks about his method, his readers or the literature; editorial and bibliographic matter; the same relation stated twice in the paragraph, which counts once; and a relation together with its converse, which also counts once.

A relation Jung hedges still counts. Write the relation and note the hedge.

### Matching

A row matches a graph claim when both state the same relation between the same two things, in either direction and in any wording. Node names can differ when they name the same thing, such as "the stone" and `lapis`. When the graph has the pair under a different relation, the row is missing unless the graph's relation is a fair wording of the row's. Two rows can match one graph claim only if they were the same relation listed twice. In that case, withdraw one.

### The numbers

For each paragraph:

- captured: the graph claims a row matched, plus the graph claims judged supported or partly supported that no row matched
- total: captured plus the rows marked missing

Recall is the weighted sum of captured over the weighted sum of total, using the volume weights. Blind recall uses step 1 alone: rows matched to the graph over rows matched plus rows missing. It is lower when the graph holds claims the reader did not list. The analysis gives both with a 95% interval from a bootstrap that resamples paragraphs inside each volume, and prints beside them, as a check, the same bootstrap with no strata. Three volumes have two recall paragraphs each (CW 6, 7 and 9ii), so the bootstrap within volume understates the spread there. The second pass over CW 12, 13 and 14 added 1,469 references to the first pass's 812, so expect a low figure for the volumes mined once.

## Reading C: what the pipeline removed and changed, and what the gates flagged

Reading C tests the pipeline's own decisions and the four gates' flags. It shows 185 items in random order with the group hidden: 110 proposals as the miner wrote them, before any stage acted on them, and 75 clean controls of Study B as that study presented them. Damian approved the design on 2026-11-13.

### The sample

`tools/review/draw_samples.py` draws the 110 from `tools/findings/stage_items.json`, the per-item stage table, and not from `seed.json`, because most of these proposals never reached the graph. Only the windowed and second-pass generations take part, since earlier generations do not record every stage per item. The seed is 20261113. Each proposal belongs to the first group whose rule it meets, in this order, so the five groups are disjoint:

| Group | Rule | Population | Drawn |
|---|---|---|---|
| gate-rejected | the gate said `FALSE` | 60 | 20 |
| corrected-node-relation | the gate's correction changed the subject, relation or object | 36 | 15 |
| audit-dropped | the audit raised a finding and the merge dropped the proposal | 174 | 20 |
| kept-despite-finding | the audit raised a finding and adjudication overruled it | 138 | 20 |
| corrected-voice-confidence | the gate's correction changed only the claim type or confidence | 464 | 15 |
| control | the gate said `TRUE`, the audit said `PASS`, and it merged | 4,747 | 20 |

The audit-dropped draw follows its three labels in proportion: 6 dropped under the early fixed rule (of 49), 1 dropped as substantive (of 14) and 13 dropped on no list (of 111). The populations differ slightly from the label totals in `ablation.py` because the groups are disjoint. A proposal the gate corrected in its nodes or relation and the audit then flagged belongs to the corrected-node-relation group. 349 proposals in these generations fall in no group, for example a gate correction to a source field alone, or an audit finding kept with its claim type corrected.

The sixth group is 75 of the 100 clean controls of Study B, the realistic planted-error study. Four gates judged those controls: Fable 5 in the original study (`docs/experiments/study_b/verdicts.jsonl`), and Fable 5.2, Opus 5.5 and Gemini 3.1 Pro in the baseline runs (`fable_current.json`, `self_verification_opus.json` and `auditor_gemini_as_gate.json` in `docs/experiments/baselines/`). A control counts as flagged by a gate when that gate gave the verdict CORRECTED or FALSE. The flags come from those four first-round records alone; a later repeat run does not change the draw. Fable 5 flagged 12, Fable 5.2 23, Opus 40 and Gemini 30. 55 controls have at least one flag: 27 from one gate, 14 from two, 6 from three and 8 from all four. The reading takes all 55, and 20 drawn with the seed from the 45 that no gate flagged. Each item of the 20 carries the weight 45/20. One of the 75 is the same reference as an item of reading A (C item 111 is A item 73), and three share a paragraph with an item of A; none repeats an item of reading C's other groups.

To redraw the group with other sizes before any reading starts, change `STUDYB_READ_ALL_IF_FLAGGED_BY` and `STUDYB_UNFLAGGED_DRAWN` in the script, delete `pipeline/review/v3_stages_sample.json` and run the script. The 110 keep their selection and their A and B order, because each part has its own generator.

The sample file holds item ids, batch names, locators, the record each proposal comes from, the Study B item number, each control's gate flags, voice and confidence, and for the relabelled group the claim type and confidence before and after the gate's correction. It holds no triple and no quote. The server reads both from the local `pipeline/work` files at serve time, checks each against the item id, and reads a Study B control and its paragraph locator from `pipeline/work/study_b/items.json`.

### Reading

Tab C shows the 185 items. A single claim, proposal or control, gets the four questions above. For the 15 node or relation corrections, the screen shows two claims, A and B. One is the proposal and one is the gate's correction, in an order fixed at random when the sample was drawn and balanced 8 to 7. The reader answers question 1 for A (keys 1, 2, 3) and for B (keys 4, 5, 6), question 2 once, and then: "Which does the paragraph support better?" A, B, both equally, or neither (keys a, s, d, f). Questions 3 and 4 do not apply to these items. The record stores which side was the proposal. The screen never shows it.

Records go to `pipeline/review/v3_stages_<reader>.json`, with the seconds spent on each item.

### The numbers

`python3 tools/review/analyze.py stages` reports:

- of the 40 claims the pipeline removed, the share the reader finds Not supported, beside the same share among the 20 controls, and the 20 rejected and the 20 dropped apart, each with a Wilson 95% interval; the dropped by drop label as counts;
- of the 20 claims kept despite an audit finding, the share the reader finds Partly or Not supported, with a Wilson interval;
- of the 15 reworded corrections, the number where the reader prefers the correction, with the support answers for proposal and correction side by side; of the 15 relabelled ones, the number where the reader's voice or hedge answer matches the label after correction. Both are counts with no rate, since each group is under 20. Two of the relabelled corrections lowered medium to low, and a hedge answer of yes fits both, so for those two the hedge answer cannot tell the label after correction from the one before. The analysis counts them apart;
- for the Study B controls: a control is faulty when the reader finds support Partly or Not supported, or a voice that differs from the item's, or a hedge answer that does not match the item's confidence; otherwise it is clean. For each gate, the controls it flagged and the number faulty, with a Wilson interval. The share faulty among the 20 unflagged, with a Wilson interval, which estimates the 45. Corrected specificity of each gate, the share of the clean controls it passed, and its catch rate, the share of the faulty controls it flagged; the clean and faulty counts among the 45 come from the 20, scaled by 45/20, and the range from the Wilson interval on the 20. Faulty controls counted by the number of gates that flagged them, from none to four.

It also gives every group's answers and the fault kinds, each beside the planted-error class it matches.

## Reading A's numbers

`python3 tools/review/analyze.py refs` gives, for each reader:

- the share Supported, weighted to the population, as the headline figure, with a 95% interval from a bootstrap that resamples items inside each pipeline voice class, 10,000 draws, seed 20261113; the unweighted share with a Wilson 95% interval beside it;
- voice agreement with the pipeline, overall and for each pipeline class, with Wilson intervals and the confusion table;
- commitment agreement over items Supported or Partly: the hedge answer against the pipeline's confidence, yes with medium or low and no with high, with a Wilson interval. A confidence the pipeline lowered from high to medium counts as medium;
- the fault kinds, each beside the planted-error class it matches and that class's catch rate;
- between readers, and between a reading and its re-read, raw agreement and Cohen's kappa on support, voice and hedge.

`python3 tools/review/analyze.py recall` gives reading B's numbers.

## When the analysis runs

A reading is complete when every item has an answer. The analysis refuses to run on a reading before that. The one exception is the time taken, checked after the first ten items: `python3 tools/review/analyze.py refs --time-only` and the same for `recall` and `stages`. A reader's scope is the whole sample, or the first N items when the app ran with `--first N`, or the first 25 for a re-read.

Answers may change until Damian closes a reading. Closing means committing the record. Nothing changes after. The reader skips no item. If the app shows damaged paragraph text, the printed book at the given volume and paragraph decides. If a reading is not complete by 10 January 2027, the article reports the items read so far, in reading order, as a partial reading with its count.

## What gets committed

The three sample files, the record file for each reader and the analysis output. A record holds answers, ids, sentence numbers, notes, seconds per item and the device. None holds paragraph text. The paragraph text, reading C's proposals and the local copy of the app stay on the reader's own machine, and git tracks none of them.

## Expected reading time

These are estimates. The app records actual times, and the first ten items will show whether they hold.

- Reading A: the 100 paragraphs come to 26,706 words, 267 on average. At three to four minutes an item, the reading takes 5 to 7 hours.
- Reading B: the 40 paragraphs come to 10,755 words. One of them runs to 1,604 words. At eight to twelve minutes a paragraph, the reading takes 5.5 to 8 hours.
- Reading C: the 110 stage paragraphs come to 27,747 words and the 75 Study B paragraphs to 17,558, 245 on average across the 185. At three to four minutes an item, the reading takes about eleven hours.
- Reading D: the 25 items take about an hour and a half.

## A separate check: the Wikidata links (tab W)

The app has a fifth tab, W, for a spot check of the graph's links to Wikidata. The check is outside the registration note. It is none of readings A to D, and no registered measure uses it.

The sample is 38 links from `tools/linking/wikidata_links.json`: first the 8 links the checker accepted on thin evidence, in file order, then 30 of the other links drawn with the seed 20261113. `tools/review/draw_wikidata_check.py` writes it to `pipeline/review/v3_wikidata_check_sample.json` with the links file's sha256 and the seed, and `--check` redraws it and compares.

Each item shows the graph node: its label, its kind (figure, author or text) and, for a figure, a link to its concept page. Below it are the Wikidata item's label and description and a link that opens the entry on Wikidata in a new tab. The question is whether the link is right, that is, whether the Wikidata item names the same thing as the node. The answer is Right or Wrong, keys r and x at the desktop, and a Wrong needs a note. The screen does not say which of the two parts an item comes from, and it shows no corpus text.

The records go to `v3_wikidata_<reader>.json`, in the same folder as the reading records, with the device field and the reading time kept as in the other tabs. The installer copies the check's sample into the installed copy, and the tab appears there once the installer has run and the agent has restarted. `python3 tools/review/analyze.py wikidata` counts Right and Wrong in each part and lists every Wrong with its note. It refuses to run until all 38 items have an answer.

## A separate ruling: the audit findings (tab R)

The app has a sixth tab, R, for Damian's ruling on the nine findings of the Gemini audit of 26 November 2026 (xv-unstamped-103). The audit read the 103 references that had no cross-vendor stamp, passed 94 and held 9. Like tab W, the ruling is outside the registration note. It is none of readings A to D, and no registered measure uses it.

`tools/review/draw_audit_rulings.py` builds the sample, `pipeline/review/v3_audit_rulings_sample.json`, from the local audit record and the graph file, `seed.json`, and `--check` rebuilds it and compares. For each finding it holds the locator (subject, relation, object, volume, paragraph, and the edge and reference index in the graph file), the RDF claim id, the claim type and confidence, the kind of finding (quote punctuation, relation or referent, or claim type) and the auditor's objection restated in plain words. It holds no quote and no paragraph text. The server reads both from the graph file and the corpus when it starts, and the installed copy reads them from its bundle.

Each item shows the claim, the stored quote, the paragraph with the quote marked, the claim type and confidence, and the objection. Here the reader judges the record itself, so the labels are on screen. For the four punctuation findings a line adds that the quote passes the graph's letter-token quote test, which ignores quote marks and footnote digits, and that Damian overruled findings of this kind in the xv-trilogy-july audit.

The ruling is Uphold or Overrule, keys u and o at the desktop. Uphold asks what changes: drop the reference, or correct the claim type, the relation or object, or the quote, with the corrected value or detail, which a dropped reference may leave empty. Overrule asks for a reason, which becomes the audit note. The records go to `v3_audit_rulings_<reader>.json` with the device field and the time kept as in the other tabs. `python3 tools/review/analyze.py audit-rulings` lists the rulings once all nine have one. It changes nothing in the graph: applying the rulings is a later step, on Damian's go.
