# Reading protocol for the v3.0.0 samples

Two readings for release v3.0.0, both drawn from the graph as tagged at v2.4.0. The first checks 100 published references. The second estimates recall: how much of what 40 paragraphs state the graph holds. Backlog v3.0.0, items 5 and 6. A third, reading C, checks the pipeline's decisions on 110 proposals and has its own section below.

## The samples

`tools/review/draw_samples.py` draws both from `seed.json` at the v2.4.0 tag, read through git, and refuses to run if the file's sha256 is anything other than `42ab7afd…ac6903`. The random seed is 20261113. Each sample file records the tag, the hash, the seed, the design and the strata, and `--check` redraws in memory and compares. Later changes to `seed.json`, such as family rulings, do not touch either sample.

- References: 100 of 6,887, stratified by volume and voice. Every one of the 33 non-empty cells gets one reference and the rest go in proportion to cell size. Each item carries its cell weight.
- Recall: 40 of the 6,936 extracted paragraphs, stratified by volume in proportion. The population is every extracted paragraph, including the 2,893 that produced no claim, since all of them went through mining. 15 of the 40 have no claim in the graph.

The sample files hold ids, published quotes and locators. Paragraph text stays in `data/paragraphs.jsonl` on this machine. The reading app reads it at serve time and listens on 127.0.0.1 only.

## Starting a reading

```
python3 tools/review/server.py --mode refs
python3 tools/review/server.py --mode recall
```

Then open http://127.0.0.1:8792. A second reader adds `--annotator <name>` and gets a separate record file. Answers save on each item, so a reading can stop and resume at any point. The app records the seconds spent on each item.

The record files go into the repository with the release, notes included. Write no text from the paragraph into a note.

## Reading the 100 references

Each item shows the claim (subject, relation, object), its quote, and the full paragraph with the quote marked. The app never shows the pipeline's voice label or its confidence. Read the whole paragraph, then answer two questions.

1. Does the paragraph support this claim as stated?
   - Supported: the paragraph says this, about these two things, with this relation.
   - Partly: the paragraph says something close, and the claim needs a correction to hold. Typical cases are a hedge the claim drops, a relation stated more strongly than the text, or a node that is near the text's subject without being it. Say which in the notes.
   - Not supported: the paragraph does not say this.
2. Whose claim is it?
   - Jung asserts it: Jung states it in his own voice.
   - Jung reports others: Jung reports what an alchemist, a tradition or a text holds, without quoting a named source.
   - Jung quotes a named source: Jung quotes or closely paraphrases a named author or text.

Judge the claim against this paragraph alone. If the claim is true elsewhere in Jung and this paragraph does not say it, the answer is Not supported.

## The second reader

A second reader runs the same app under their own name and never sees the author's records. The paragraph text cannot leave this machine, so the second reader reads here, or from their own copy of the Collected Works using the volume, paragraph and page the app shows. Neither reader discusses an item with the other until both have finished. The analysis then reports raw agreement and Cohen's kappa on both questions.

## Reading the 40 paragraphs for recall

Each paragraph appears with its sentences numbered. The reading has two steps, and the order matters.

Step 1 is blind. The graph's claims stay hidden. List every relation between two things that the paragraph states, one row each: subject, relation, object, whose voice, and the number of the sentence that carries it. If the paragraph states no relation, tick the box for that. Pressing "Done listing" saves the list as it stands and locks it.

Step 2 shows the claims the graph holds on the paragraph. Match each of your rows to one of them, or mark it missing, or withdraw it if on reflection it is no relation. Then judge each graph claim as supported, partly supported or not supported, as in the reference reading.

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

Recall is the weighted sum of captured over the weighted sum of total, using the volume weights. Blind recall uses step 1 alone: rows matched to the graph over rows matched plus rows missing. It is lower when the graph holds claims the reader did not list. The analysis gives both with a 95% interval from a bootstrap that resamples paragraphs inside each volume. The second pass over CW 12, 13 and 14 added 1,469 references to the first pass's 812, so expect a low figure for the volumes mined once.

`python3 tools/review/analyze.py refs` and `python3 tools/review/analyze.py recall` produce the numbers.

## Reading C: what the pipeline removed and changed

The third reading tests the pipeline's own decisions. It shows 110 proposals as the miner wrote them, before any stage acted on them, and asks whether the paragraph supports each one. The reader does not know what the pipeline did with any of them. Damian approved the design on 2026-11-13.

### The sample

`tools/review/draw_samples.py` draws it from `tools/findings/stage_items.json`, the per-item stage table, and not from `seed.json`, because most of these proposals never reached the graph. Only the windowed and second-pass generations take part, since earlier generations do not record every stage per item. The seed is 20261113. Each proposal belongs to the first group whose rule it meets, in this order:

| Group | Rule | Population | Drawn |
|---|---|---|---|
| gate-rejected | the gate said `FALSE` | 60 | 20 |
| corrected-node-relation | the gate's correction changed the subject, relation or object | 36 | 15 |
| audit-dropped | the audit raised a finding and the merge dropped the proposal | 174 | 20 |
| kept-despite-finding | the audit raised a finding and adjudication overruled it | 138 | 20 |
| corrected-voice-confidence | the gate's correction changed only the claim type or confidence | 464 | 15 |
| control | the gate said `TRUE`, the audit said `PASS`, and it merged | 4,747 | 20 |

The audit-dropped draw follows its three labels in proportion: 6 dropped under the early fixed rule (of 49), 1 dropped as substantive (of 14) and 13 dropped on no list (of 111). The populations differ slightly from the label totals in `ablation.py` because the groups are disjoint. A proposal the gate corrected in its nodes or relation and the audit then flagged belongs to the corrected-node-relation group. 349 proposals in these generations fall in no group, for example a gate correction to a source field alone, or an audit finding kept with its claim type corrected.

The sample file holds item ids, batch names, locators and the record each proposal comes from. It holds no triple and no quote. The server reads both from the local `pipeline/work` files at serve time and checks each against the item id.

### Reading

```
python3 tools/review/server.py --mode stages
```

Each item shows the proposed claim, its quote and the paragraph, with the same two questions as the reference reading: support, and whose claim it is. For the 15 node or relation corrections, the screen shows two claims, A and B. One is the proposal and one is the gate's correction, in an order fixed at random when the sample was drawn and balanced 8 to 7. The reader answers the support question for A and for B, the voice question once, and one more question: which does the paragraph support better, A, B, both equally, or neither. The record stores which side was the proposal. The screen never shows it.

Records go to `pipeline/review/v3_stages_<reader>.json`, with the seconds spent on each item.

### The numbers

`python3 tools/review/analyze.py stages` reports three shares, each with a Wilson 95% interval:

- of the 40 claims the pipeline removed (gate-rejected and audit-dropped), the share the reader finds Not supported, beside the same share among the 20 controls;
- of the 20 claims kept despite an audit finding, the share the reader finds Partly or Not supported;
- of the 15 node or relation corrections, the share where the reader prefers the correction.

It also gives every group's answers. The first share measures how often a removal agreed with the reader. The control share is the baseline it is read against.

At the measured lengths, the 110 paragraphs come to 27,747 words, 252 on average. At three to four minutes an item, the reading takes 5.5 to 7.5 hours.

## What gets committed

The three sample files, the record file for each reader and the analysis output. A record holds answers, ids, sentence numbers, notes and seconds per item. None holds paragraph text.

## Expected reading time

These are estimates. The app records actual times, and the first ten items will show whether they hold.

- References: the 100 paragraphs come to 26,706 words, 267 on average. At three to four minutes an item, the reading takes 5 to 7 hours.
- Recall: the 40 paragraphs come to 10,755 words. One of them runs to 1,604 words. At eight to twelve minutes a paragraph, the reading takes 5.5 to 8 hours.
