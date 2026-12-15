# Clean-up, built: before and after on the same live data (15 Dec 2026, about 15:03)

Before: commit 3cae88a (the last commit before the clean-up), served read-only on a second port against the same
engine and logs. After: coord/108-jobs at bfed28b on 8771. Same window (1400 x 1300), same script.
(The "Actions off: token file missing" line in the before shots comes from the read-only copy, not the old page.)

Words = visible text of the main area; rail = the right-hand column when it shows; actions = visible buttons.

| Page | Words before | Rail before | Words after | Rail after | Actions before | Actions after |
|---|---|---|---|---|---|---|
| Now (was Dashboard) | 1,011 | 420 | 116 | 0 | 82 | 5 |
| To judge | 1,221 | 420 | 267 | 0 | 4 | 5 |
| Builds to play (was Playtests) | 335 | 420 | 208 | 0 | 2 | 3 |
| Decisions | 287 | 420 | 35 | 0 | 0 | 1 |
| Open tasks | 899 | 420 | 1,048 | 0 | 77 | 78 |
| Branches | 992 | 420 | 889 | 0 | 1 | 2 |
| Queued and running | 2,072 | 273 | 1,884 | 273 | 3 | 9 |
| Archive | 3,079 | 420 | 3,059 | 0 | 0 | 1 |
| History (new) | n/a | n/a | 3,216 | 0 | n/a | 1 |
| How this works (new) | n/a | n/a | 698 | 0 | n/a | 1 |

What a reader faces on the three pages Steven acts on (main area plus rail):
Now 1,431 -> 116; To judge 1,641 -> 267; Decisions 707 -> 35.

Open tasks is the same table (no change planned); its +149 words are the per-task "Waiting on Steven" label
and the filter wording. History is a log, read on demand; it holds what "Decided today" and "Answered today"
used to repeat on three pages. How this works holds the source and help text that was on every page.

After the game-design judge pass (verdict PASS, 5 defects, all fixed in the same round):
1. the Answered today / With a judge / Sessions idle strip was on Now and To judge: now on To judge only;
2. the Needs-you tile repeated the heading count: removed;
3. the long "You said ..." sentence on the card: now "Last answer <time>: <choice chip> <picked up chip> History",
   full text on hover;
4. History rows: outcome chip coloured (pass green, needs changes red, score accent), quotes clamped to one line
   (the word count still includes the clamped text, so it reads the same);
5. Builds to play: the intro prose cut to one line, the branch summary as three chips.

Screenshots: before-now, before-judge, before-decisions; after-now, after-judge, after-decisions,
after-history, after-builds.
