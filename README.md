# Kindling dashboard

The local website for Kindling. Open `index.html` in a browser: Home shows what needs Steven this morning and leads to the Blog (`blog/index.html`), Engine (`engine/index.html`), Development (`dev-dashboard.html`), Discovery (`discovery/`) and Thought leadership (`thought.html`). Every link stays inside this folder.

Local path: `D:\AIGameDev\KindlingDashboard`, next to `D:\AIGameDev\Kindling` (KindlingEngine) and `D:\UnityProjects\KindlingDiscovery`.

- `tools/build_dev_dashboard.py` rebuilds `dev-dashboard.html` from the engine's task queue (`../Kindling/handover/queue/kindling-task-queue.md` by default).
- `discovery/` is a presentation copy of the game bible. The game repo stays the source of truth; agents never read lore from here.
- Dashboard v2 (queue task 59 in KindlingEngine, spec `docs/dashboard-v2-spec.md`) is built here: a small local server for track development, morning review, and track and run the engine. See "Dashboard v2" below.

## Dashboard v2 (live, local)

Start it from this folder with one command, then open http://127.0.0.1:8751/ :

```
python -m server
```

- Python 3.11+ standard library only (no install). Binds 127.0.0.1 only; nothing is published.
- Reads the engine repo live (default `..\Kindling`, or `--engine <path>` / `KINDLING_ENGINE`): the LOCAL task queue (single file or the split `header.md` + `tasks/<id>.md` layout), `logs/events.jsonl`, `reports/`, `config/`. Open pages update by Server-Sent Events within about a second of a file change.
- A source that is missing or unreadable shows as a named blocked tile with its reason, never as zero. Hover a heading or number to see the file it came from, when it changed and when it was read.
- Options: `--port` (default 8751), `--game <game repo>`, `--runner` (start the engine's job runner at once; otherwise it starts on Steven's first engine action), `--token-file`, `--code` (the engine checkout whose `kindling` package is called; default `--engine`).
- Four tabs: Track development (read-only), Morning review (read-only except Steven's scores, acceptances and "Done reviewing"), Track and run the engine (jobs per lane, spend, logs; start, cancel, retry, merge dry run and merge), Branches and merges (read-only, engine task 98: branching per repo as a lane diagram, which AI works where with the live locks, merge trains, kindling/work against the game's main with `merge_into_main.py`'s preconditions and dry run, Tor's health flags; how-to in `docs/branches-view.md`). Tests: `python -m unittest discover -s tests`.
- Steven-only actions need his token, the same file as the old board (`%LOCALAPPDATA%\Kindling\stevo-token`, outside every repo). Paste it into the page once per browser session. A missing or wrong token is refused with one reason; writes switch off by themselves if any agent profile could read the token file.
- Engine actions call the engine's own code in place: its Step 4 scheduler, `kindling/runner/scheduler.py` (engine task 95; every gate: lanes, editor, project lock, profile and canary, estimate and budget guard, kill-with-owner, recovery; the dashboard never spends; nothing from the engine's retired `dashboard/` folder is imported, so `--code` must point at an engine checkout that has the module) and `kindling.workrepo` for the merge. A merge dry run writes nothing and takes about a minute (it hashes main's changed files).
- Judge names shown in the morning review are data: `server/config.toml`.

## Navigation and publishing

- One bar across every space (Kindling, Blog, Engine, Development, Discovery, Thought leadership) comes from `shared/sitenav.js`. Below it every page has the same shell: breadcrumb and title band, the space's page tree (folds into "In <space>" on phones), and "On this page" for long pages.
- Links from one space to another inside page content are written as `<a data-space="engine">` and only become links while the bar is on.
- **Before publishing:** set `ENABLED = false` at the top of `shared/sitenav.js` (or delete the file). The bar, its offsets and every cross-space link go away; each space then stands alone.

## Information architecture and builds (redesign, 2026-11-28)

- Sitemap, labels and moved anchors: `shared/site.json`. One stylesheet: `shared/site.css`. One state vocabulary: `shared/status.json`. Proposal and progress: `docs/ia-proposal.md`, `docs/redesign-progress.md`.
- Blog (`blog/`) holds the posts only. Engine (`engine/index.html`, since 2026-11-29) collects How Kindling works (`engine.html`, `engine/pipeline|team|ledger.html`), Look development (`engine/look.html` and the image pages) and Game dev areas (`areas/`). Every old path is unchanged. Old `engine.html#...` links forward through `shared/legacy.js`; the blog index's old `#more`, `#g-look`, `#g-areas`, `#g-how` stay on the index as visible links and `shared/blog.js` forwards them (`blog_moved_anchors` in `shared/site.json`).
- Rebuild everything: `python tools/build_all.py <game repo> <engine repo>`. Hand-written pages live in `content/` and are built by `tools/build_site.py`; every page uses the shell in `tools/site_lib.py`. Check: `python tools/check_site.py --tree <game repo> <engine repo>` and `python tools/check_layout.py`.

## Sources and moved files

Do the Sources update when files move on disk? Yes, for the game repo's moves, and the check catches the rest.

- **Builders show the current path.** `tools/repo_paths.py` reads the game repo's `Production/_restructure/map.csv` (`old_path,new_path`). A Sources line on a post that names an old path is shown at its new path; a folder whose files all moved to one new folder is shown at that folder. The vehicle page's "File:" captions read the path from disk, so they are always current.
- **The check fails closed.** `tools/check_site.py` resolves every path in a Sources list (`ul.srcs`) and every "File:" caption against the engine and the game repo, and lists each one that does not exist. If a repo is not where it expects (arguments, `KINDLING_GAME` / `KINDLING_ENGINE`, or `../KindlingDiscovery` and `../Kindling`), the check fails rather than passing unchecked.
- **Writing a Sources line:** start with `game repo:` or `engine repo:`; separate items with commas or semicolons; notes go in brackets. An item that does not start at the repo's top level is read relative to the item before it. One repo per line.
- A move the map does not know about shows up as a missing path in the check: fix the line in `content/blog/<post>.json`.

## Prompts under images, videos

- Generated images in posts show the prompt that made them, where the repos hold it (`tools/prompts.py`): from `shared/prompts-characters.json` and `shared/prompts-vehicles.json` (written by the character and vehicle builders) or from a spec in the post (`{"file": "Production/Prompts/<x>.md", "id": "B1"}`). No prompt is shown where none is recorded.
- Videos are small web copies in `img/video/` (H.264, faststart, at most the source size; poster frames as webp), made once with ffmpeg from the game repo's previs playblasts. They are static assets: no builder rewrites them.
