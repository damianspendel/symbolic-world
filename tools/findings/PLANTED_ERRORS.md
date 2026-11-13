# Planted-error studies: design and recomputation

`planted_errors.py` recomputes the published figures of three planted-error studies from their records. It calls no model. Run `python3 tools/findings/planted_errors.py` for the JSON, and `python3 -m unittest tests.test_planted_errors` to check it against `expected_planted_errors.json`.

Every rate carries a Wilson 95% interval. A published interval counts as a match when the unrounded Wilson bounds, rounded to whole percents, equal the published ones.

## Study B: the reference gate on realistic errors

Study B was pre-registered on 2026-08-28, planted on 2026-09-01 with seed 20260901 from graph commit 12635b0, and gated on 2026-09-01 and 2026-09-02. The gate was claude-fable-5, blind to the key, judging each claim against its full paragraph.

The 200 items were 25 each of four corruption classes and 100 untouched controls. Near-referent drift replaced the object with a node one edge away from the true object or subject. Subject expansion widened the subject to its superordinate node. Hedge deletion raised a medium-confidence reference to high. Analogy to identity turned a comparison relation into `is` or `is-identical-with`.

A planted item counts as caught only if the gate returned CORRECTED or FALSE and named the corrupted component. The naming test is mechanical and fixed before the run. It passes when the corrections address the corrupted field, or when the reason contains one of the class's diagnostic terms or the true or planted value. The script imports this rule from `tools/studies/study_b_score.py`.

The repository tracks every Study B record in `docs/experiments/study_b/`. The plant manifest carries each item's class, field, true value and planted value, and `verdicts.jsonl` carries the gate's verdicts.

## E1b: the reference gate on coarse errors

E1b ran on 2026-07-27 with seed 20260727, built and scored by `pipeline/calibrate.py`. The gate was Claude Fable 5 according to the experiment note. The verdict files carry no model stamp.

The 200 items were 25 each of four classes and 100 controls, gated in eight blind batches of 25. Reversal swapped subject and object on a directional relation. Object swap replaced the object with a random node. Overreach set the relation to `is-identical-to`. Voice flip changed the claim type between `jung-asserts` and `jung-reports-parallel`.

Any verdict other than SUPPORTED counts as a catch. The rule asks for no diagnosis, so E1b and Study B use different catch rules and their sensitivities do not compare directly.

The key and verdicts exist only in the gitignored `pipeline/work`. `planted_errors.py --extract` reduces them to item number, batch, class, planted flag and verdict, and writes the tracked `planted_errors_records.json`. It copies no quote, paragraph or gate reason. The extractor also checks the key against `seed.json` without reading corpus text, and records file hashes so that anyone holding the originals can audit the reduction.

## Family-gate calibration

The family-gate calibration ran on 2026-08-12 and 2026-08-13, in 15 runs over rulesets v0.5 to v0.7.2. The gate was gemini-3.1-pro-preview, the same model as one of the two classifying arms. Each run drew 60 model-assigned edges with a fresh seed and planted 19 errors. The planted classes were 8 near misses to an adjacent family, 4 far misses, 4 swaps to `correspondence` and 3 false refusals.

A planted item counts as caught only if the verdict was WRONG and the gate named the original family. A clean item is left alone if the gate returned SUPPORTED. A run passes only if all 19 planted errors are caught.

The repository tracks the records in `pipeline/family_calibration/records/`, which hold each planted item's verdict and every flagged clean item. The method page cites the one passing v0.7.2 run, 19 of 19 and 39 of 41. The paper cites all four v0.7.2 runs pooled, 73 of 76 and 159 of 164. Three of the four v0.7.2 runs failed, and the project's own rule in `docs/GLOSSARY.md` is to report the pooled rate. Pooling treats the runs as independent, though they draw from the same graph and may repeat edges.

The raw gate output of the passing v0.7.2 run is still in `pipeline/work`, and the extractor reduces it to ids and verdicts as a second check on that run. The planter deleted the raw output of every earlier run on replant, by design, so those runs rest on their records alone.
