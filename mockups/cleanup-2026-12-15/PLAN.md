# Dashboard cleanup: audit and plan (2026-12-15)

Steven, 2026-12-15: "the whole dashboard needs a clean up, it's still a wall of text and information is duplicated
in many places. it should be easier to scan etc."

This is a plan only; nothing has been rebuilt. Mocks: `dashboard-after.html` and `judge-after.html` (static, today's
real data). Before and after screenshots are in this folder.

## 1. Audit (live 8771, 14:35 today)

Word counts are the visible text of the page's main area.

| Page | Words | What it shows | What Steven acts on |
|---|---|---|---|
| Dashboard | 1,367 | To judge summary, 4 count tiles, a "Needs you" sentence, the full T110 Playtests card, Tasks and runs charts, the Open tasks table (28 rows, 94 buttons), a right rail | Play, score, Reply on one card |
| Open tasks | 896 | The same 28-row table, Recent activity, the right rail | Review per task (rare) |
| To judge | 1,213 | One item (about 450 words), 4 answered, 2 with a judge, **27 "not blocked on you" lines**, 2 footers | Play, Pass, Needs changes |
| Playtests | 604 | Main card, the T110 card again, the right rail | Play, score |
| Branches | ~1,000 | One 90-word intro, a table of 11 branches | Nothing (read only) |
| Decisions | 527 | Decided today (3), the T110 playtest again as a table row, the Open tasks filter | Decide (none open today) |
| Queued and running | 2,063 | Queue, timeline, 30 activity rows, lock history, the right rail | Nothing |
| Archive | 3,071 | 85 done tasks | Nothing |

**Right rail on every page:** Queue, Bench, Job runner, Runner job times and Spend, about 400 words. It is the same on
all 9 pages, and it is the full content of Queued and running.

### Facts shown in more than one place

| Fact | Where it appears today |
|---|---|
| The T110 look-for list (7 checks, about 140 words) | Dashboard twice (card and score form), Playtests twice, To judge, Decisions row. **6 copies** |
| Steven's answers today | To judge "Answered today", Decisions "Decided today", each card's "You said", the Branches "Latest playtest" column |
| Scores | Playtests card, To judge answered, Branches column, Main card "latest playtest" |
| "Needs you" count | To judge badge 1, Dashboard tile 1, "Needs you 1: 1 items", Tasks by state **Needs Steven 4**, filter **Needs you 2 / Needs Steven 5**, Bench tile **Needs Steven 1**. Five numbers for one question |
| Tasks not blocked on you | 27 lines on To judge; the same tasks are in Open tasks |
| How-it-works text | "Replies are saved to…", "From the Decisions cards…" (60 words of CLI syntax), "Built by tools/…", "How this board works", the Branches intro, "Through the usual Play: your token…" on every Play button |
| Re-ask and coordinator answer | Card, Playtests card, Decisions row |

### Bug found during the audit (separate from the cleanup)

The T110 **Playtests** card plays `t110-fish-farm-playtest`, but shows the baseline item's look-for list and its
"asked again" line. The 14:30 baseline re-post counted as a new T110 round, so it reopened the T110 playtest card that
Steven's 12:52 score had closed. That card is one more reason main, T110 and the baseline are easy to mix up. The fix:
a task card takes rounds, look-for and re-ask only from items that play **its** build. About 1 h with a test; it can
land before the cleanup.

## 2. Proposed structure: one home for each fact

**Principle:** a page shows what you act on, as one line each with chips and a button. Details fold. Explanation lives
on one page.

1. **Top bar health chips (every page, replaces the right rail):** `GPU free` `0 of 5 locks` `runner idle`
   `8 queued` `$0.00 today` `live 14:35`. Each chip links to Queued and running, the only home of the rail's detail.
2. **Now (replaces Dashboard):**
   - *Needs you*: at most 5 one-line rows, each with a kind (Judge, Play, Decide), the title, 2 to 4 chips and its
     buttons. "Open" goes to the full card. More than 5 rows becomes "and N more".
   - *Always playable*: game main, one row.
   - One row of count tiles that link to filtered Open tasks.
   - Folded: Answered today, With a judge, Sessions idle.
   - Gone from this page: the Open tasks table, the charts, the full Playtest card.
3. **To judge (the one home of a verdict, and of playing what you judge):**
   - Each item is one card: title, chips (task, judge verdicts, flags, listed time), at most one "asked again" line,
     the Play button, a **Look for checklist (its only home)**, Details folded, then Notes and Pass / Needs changes.
     Fun and Look sit on the same card, so a review that is also a playtest has a single place.
   - Task playtest asks that have no review item become the same card shape (Play, look-for, score), so the Playtests
     section merges in here.
   - The 27 "not blocked" lines become one link.
4. **Decisions:** only asks that are not reviews: spend, deletes, merges, pushes, sessions waiting. No history.
5. **Builds (replaces Playtests):** game main, then each candidate build and each branch's newest build, as one table
   row with chips. Play lives here for builds nobody asked about. The Branches page detail folds per row.
6. **History (new; the one home of answers and scores):** every reply, score and pickup, newest first, filterable by
   task. Cards keep only the latest answer, as one line.
7. **How this works (new):** every explanatory paragraph and footer, the judge.py syntax, where data comes from, the
   undo rule, the Play rules. Pages keep a short "How this works" link.
8. **One count:** "Needs you" means the rows under Now. Every badge and tile uses that same number. "Needs Steven" as a
   task state is renamed "Waiting on Steven (task)" and shows only on Open tasks.

### Chips instead of sentences

| Today | Proposed |
|---|---|
| "Design judge PASS; Tor (tech) build health PASS, sky G3 0 ulp; Astrid (art) terrain look PASS…" | `design PASS` `tech PASS` `art PASS`, with the full text under Details |
| "this build is 2 commits older than main (built 14 Dec from 99410e1)" | `stale · 2 behind` (full text on hover) |
| "picked up by coordinator at 12:33" | `picked up` (time on hover) |
| "Through the usual Play: your token, the GPU lock, full screen." | dropped (How this works) |

## 3. What stays exactly as it is

Play (token, GPU lock, priority, full screen, the dialog), Save score, Pass / Needs changes / Ask a question, replies
and undo, the askguard rules, the own-build rules, Play main. The rebuild changes the render (`shared/jobs.js`,
`shared/wf.css`, the page map) and adds two pages. Server endpoints are unchanged, except one helper that serves
History. The existing 40 server tests still apply; each new page gets a render test.

## 4. Order of work after Steven's yes (estimates)

1. Fix the T110 card bug above (about 1 h).
2. Top bar chips and the removal of the right rail; the How this works page (about 2 h).
3. Now page (about 2 to 3 h).
4. To judge cards and the Playtests merge (about 3 h).
5. History page; Decisions trimmed; Builds page (about 3 h).
6. Screenshots, a real-data check, restart only when no Play is running.

Total about 11 to 12 h of agent time, $0, no bench time.

## Questions for Steven

1. Is "Now" right as the first page's name, or keep "Dashboard"?
2. Should Fun and Look be on the To judge card (one place), or stay a separate step?
3. Is a separate History page fine, so cards show only your latest answer?
