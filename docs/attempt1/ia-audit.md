# Information architecture audit (before the redesign)

Ilse, 2026-11-28. Snapshot of `HEAD` (91e7d97) at the start of the work, checked with `tools/check_site.py` (link, anchor, image and depth checker, new) and read page by page. Numbers are counts from the files, not estimates.

## 1. Inventory

| Page | Size | h2 / h3 | Links | Images | Own CSS | How it is made |
| --- | --- | --- | --- | --- | --- | --- |
| `index.html` (hub) | 3 KB | 4 / 0 | 4 | 3 | inline | by hand |
| `engine.html` | 296 KB | 15 / 119 | 147 | 69 | 15 KB inline | 6 marked regions from 5 builders, the rest by hand |
| `dev-dashboard.html` | 37 KB | 7 / 0 | 15 | 0 | inline | `build_dev_dashboard.py` (template inside) |
| `discovery/index.html` | 26 KB | 7 / 20 | 11 | 30 | 7 KB inline | by hand |
| `thought.html` | 22 KB | 5 / 20 | 43 | 0 | inline | by hand |
| `areas/index.html`, `faces.html`, `terrain.html` | 8, 18, 14 KB | 8, 8, 5 | 45, 43, 50 | 0, 9, 24 | `shared/areas.css` | `build_areas.py` |

Eight pages, four different stylesheets (the engine page, the hub, the dev dashboard, the bible, thought leadership each carry their own copy of the palette and type rules; the area pages have a fifth, `areas.css`). Nothing shared except the Archivo link and `sitenav.js`.

## 2. What is on `engine.html` (the 296 KB page)

Fifteen sections on one scroll: How it works, Game dev areas (12 summary cards), Style guide, Characters (72 KB), Environment (25 KB), Key structures (55 KB), Props (48 KB), Vehicles (28 KB), PBR workflow, AAA experiments (E1 to E9), What we tried (17 rows), Previs, How the look moved, Team, What we learned. 157 collapsed prompt blocks hold 128 KB of prompt text. 97 "Generate" placeholders for images that do not exist yet.

The sidebar has 51 links in four groups that use four different organising schemes at once:

| Group | Scheme | Problem |
| --- | --- | --- |
| This page (13 links) | document order | Mixes a process (PBR workflow), a log (What we tried), image galleries and a roster. |
| Game dev areas (13 links) | craft | Two of the links leave the page, eleven stay on it; the reader cannot tell which. |
| AAA experiments (9 links) | task number, with a state dot | Exact scheme, good, but the states are typed by hand and already differ from the dev dashboard. |
| Earlier experiments (17 links) | result (proven, dead end, parked) | Duplicates the "What we tried" section it points into. |

## 3. Problems found

### Organisation
1. **One page does five jobs.** Overview, craft directory, five image galleries with prompts, a process reference, a log and a roster share one URL. No page type is pure; a reader looking for one prompt loads 296 KB. Prompt-heavy galleries (Characters, Key structures, Props) are 72, 55 and 48 KB each.
2. **Primary scheme mixes task, craft and system.** "AAA experiments" and "Earlier experiments" are tasks and results; "Game dev areas" is crafts; "Style guide", "Characters", "Environment" are deliverables.
3. **Game dev areas straddle two places.** Summaries on `engine.html#a-*`; full pages in `areas/`. The area index labels the difference "Page" and "Overview", which are page types, not states, so the card chip tells the reader nothing about whether the craft works.
4. **No state vocabulary.** The same idea is written Proven, Promising, In progress, Proposed, Parked, Dead end (ledger), Ready, Waiting, In progress (experiments), done, ready, blocked, parked, steven, review (dev dashboard), Keep, Usable, Redo, Check (faces), Frozen, Queued, Open (terrain), Page, Overview (areas). Six sets, no mapping.

### Duplication (no single source of truth)
| Thing | Where it is typed | Risk |
| --- | --- | --- |
| Experiments E1 to E9 | `engine.html` (hand-written, states typed) and `build_dev_dashboard.py` EXPERIMENTS (states from the queue) | Already differ: the engine page says E1 "In progress" and E9 "Ready"; the queue is the truth. |
| Standards S1 to S9 | `engine.html` (list) and `build_dev_dashboard.py` STANDARDS (table, every state hard-coded "Not started") | Two copies, one of them cannot change. |
| Team | `engine.html` Team (13 builders, 7 judges, descriptions) and `discovery/index.html` Who builds it (15 cards) | Two sets of wording for the same people. |
| Previs shot 4 | `engine.html` Previs (clay, depth, 4 keyframes) and `discovery/index.html` Assets | Same four images, two captions. |
| Character images | hub tile, engine hero strip, engine Characters, Discovery Characters, Discovery Assets | Five places; only the engine one links to full size. |
| Area list and states | `engine.html` (12 articles), `shared/areas.json` (names, scope), the sidebar (typed again) | Area names differ: "Rigging and faces" (engine) against "Faces and rigging" (areas page). |

### Labelling
- The same space has five names: hub tile "Kindling engine", nav "Engine", page `<title>` "Kindling: the AI game-dev workflow engine", page h1 "Kindling", sidebar "Engine".
- "Development" (nav), "Engine development" (hub tile and h1), `dev-dashboard.html` (file), "Kindling: engine development" (title).
- "Discovery" (nav), "Kindling Discovery" (tile and h1), "Game bible" (its own bar and the README).
- "Characters" means two things on one page: the area (`#a-characters`, a summary card) and the look-development section (`#characters`, 72 KB of images and prompts). "Environment" and "Vehicles" have the same split.
- `Look development: characters` is the h2, "Characters" the sidebar link, "Characters, step by step" a link text elsewhere.
- Titles use three patterns: "Faces and rigging | Kindling", "Kindling Discovery: game bible", "Interactive entertainment thought leadership · Kindling".
- Internal codenames in labels that a reader would not say aloud: "Page" and "Overview" (areas), "Previs", "PBR workflow", "Ledger" (the id, not the label).

### Navigation
- The global bar is injected by JavaScript; with scripts off or `ENABLED = false` a page has no way out except the browser back button. The game bible and the dev dashboard have no breadcrumb. Only the area pages have a breadcrumb.
- Every space has a different local navigation: a 270 px dark sidebar (engine), a left tree plus right "on this page" (areas), a top section bar (Discovery), a pill row (dev dashboard), nothing (hub, thought leadership).
- The area tree marks the current page; the engine sidebar does not mark the current section.
- On a phone the engine sidebar becomes a block of 51 stacked links above the first heading.
- No search. On a 296 KB page, browser find is the only way to a prompt.
- Thought leadership: four columns side by side (each column is narrow on a desktop, so long sentences wrap into short lines, then everything stacks on a phone); no way to link to one approach except by anchor.

### Dead links, orphans, depth
- Two dead links, both on `areas/faces.html`: the images `backdrop-drift.webp` and `harness-before-after.webp` are linked to `-full.webp` twins that do not exist.
- No orphan pages. Every page is reachable from the hub in at most 2 clicks, but experiments, ledger rows, area summaries and all five image galleries are anchors inside the 296 KB page, so the second click lands in the middle of a long scroll.
- Legacy anchors in use elsewhere (the dev dashboard, the queue, chat links): `engine.html#e1` to `#e9`, `#x-*` (17), `#a-*` (12), `#characters` and the other section ids. These must keep working after any split.

### Images
- 146 image references across the site. 43 content images are not wrapped in a new-window link to a file (30 on Discovery, 12 on the engine page, 3 on the hub as route thumbnails). The rule is "every image opens full size".
- No pair view: before and after (hillshade before and after, harness before and after, v5.4 and v5.5 castle) are separate frames in a grid; comparison depends on the reader's memory.
- Images use fixed 170 px frames with `object-fit: contain`, so portrait posters and wide strips are both small. The reader judging a face at a desk cannot see it without opening each file.

### Visual system
- Palette is consistent in spirit (ash, slag, ember, night, mustard) but declared separately in each page's own style block, with drift: the parked colour is `#76818A` in the stylesheets and `#8E9AA2` in the sidebar dots.
- Contrast, measured: ember `#D9622B` on ash `#E3E6E3` is 2.91:1 (on the card colour 3.2:1); it is used for the focus ring (fine, 3:1 needed) and for some text. The status colours used as text on ash fail AA: proven green `#2A8F55` 3.24:1, promising amber `#C98A12` 2.34:1, parked grey `#76818A` 3.16:1. White on ember chips is 3.66:1, below 4.5:1 for small text.
- The entire site is a stack of same-weight boxes with 2 px borders: every card, flow step, area, experiment and ledger row looks equally important.
- Motion is limited to smooth scrolling; `prefers-reduced-motion` is respected.

## 4. Card sort (what groups with what, by the reader's task)

I sorted the 15 engine sections, the 12 area cards, the dev dashboard blocks and the Discovery sections into the groups a new team member would look for them in.

| Reader's task | Items that belong together |
| --- | --- |
| Understand what Kindling is | How it works, build order, rules summary, the engine hero strip |
| Find who does what | Team (engine), Who builds it (Discovery), Builds and Judges lines on area cards |
| See where a craft stands | Area cards, Faces test, Terrain status, ledger rows, experiments |
| Judge images and read prompts | Style guide, Characters, Environment, Key structures, Props, Vehicles, Previs, face sheets, terrain views |
| Learn what worked and what did not | What we tried, What we learned, How the look moved |
| Decide, act, review | Needs Steven, tasks, experiments (state), standards, decisions |
| Read the story | World, Episode 01, Characters, Places, Assets (Discovery) |
| Understand the position | Four approaches and Our position (thought leadership) |

Result: the engine page splits into three groups (how Kindling works, game dev areas, look development), development becomes its own four pages, and the "tasks" half of the engine sidebar (experiments, standards) moves to Development.

## 5. Decisions carried into the proposal

1. One design system file; no per-page CSS.
2. Split `engine.html` by page type; keep `engine.html` as the overview; keep every old anchor reachable.
3. One state vocabulary, stored as data, rendered the same everywhere.
4. Experiments and standards move to Development and are built from one JSON file plus the queue.
5. Team lives once, in Engine; Discovery links to it.
6. Local navigation tree and breadcrumb on every page, built from one sitemap file.
7. Search, built from the page headings at build time.
8. Every content image is a link to its full-size file in a new window; pairs shown side by side.
