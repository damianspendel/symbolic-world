# Addenda to the registration note for the v3.0.0 readings

Part 10 of the note requires a dated record here of each departure. Nobody edits the note itself.

1. 2026-11-13. The app replaced an item's reading time when the reader saved it a second time, so going back erased the first visit's time. Damian agreed to the fix that day, and it took effect at 18:26:40 (commits 6018665c and c8d1a70c). The server now adds the visits up: `seconds` is the total, beside `seconds_first`, `seconds_last_visit`, `visits` and `first_saved`. Damian had saved six items of reading A before the fix, and no answer field in them changed. Item 1 lost its first visit, which a model session saw as about 65 seconds at about 18:00. The record keeps the 4 seconds it holds, and its next save marks it `timing_incomplete`. Reading time is exploratory under part 6, so no measure changes.
2. 2026-11-13. A model session made the timing check that part 10 places after ten items after six. It read only the time taken, and no answer.
