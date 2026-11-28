# Kindling dashboard

The local website for Kindling. Open `index.html` in a browser: Home shows what needs Steven this morning and leads to Engine (`engine.html`), Development (`dev-dashboard.html`), Discovery (`discovery/`) and Thought leadership (`thought.html`). Every link stays inside this folder.

Local path: `D:\AIGameDev\KindlingDashboard`, next to `D:\AIGameDev\Kindling` (KindlingEngine) and `D:\UnityProjects\KindlingDiscovery`.

- `tools/build_dev_dashboard.py` rebuilds `dev-dashboard.html` from the engine's task queue (`../Kindling/handover/queue/kindling-task-queue.md` by default).
- `discovery/` is a presentation copy of the game bible. The game repo stays the source of truth; agents never read lore from here.
- Dashboard v2 (queue task 59 in KindlingEngine, spec `docs/dashboard-v2-spec.md`) is built here: a small local server for track development, morning review, and track and run the engine.

## Navigation and publishing

- One bar across every space (Kindling, Engine, Development, Discovery, Thought leadership) comes from `shared/sitenav.js`. Below it every page has the same shell: breadcrumb and title band, the space's page tree (folds into "In <space>" on phones), and "On this page" for long pages.
- Links from one space to another inside page content are written as `<a data-space="engine">` and only become links while the bar is on.
- **Before publishing:** set `ENABLED = false` at the top of `shared/sitenav.js` (or delete the file). The bar, its offsets and every cross-space link go away; each space then stands alone.

## Information architecture and builds (redesign, 2026-11-28)

- Sitemap, labels and moved anchors: `shared/site.json`. One stylesheet: `shared/site.css`. One state vocabulary: `shared/status.json`. Proposal and progress: `docs/ia-proposal.md`, `docs/redesign-progress.md`.
- Engine is an overview (`engine.html`) plus `engine/*.html`; Game dev areas (`areas/`) are a group inside Engine, never a top-level tab. Old `engine.html#...` links forward through `shared/legacy.js`.
- Rebuild everything: `python tools/build_all.py <game repo> <engine repo>`. Hand-written pages live in `content/` and are built by `tools/build_site.py`; every page uses the shell in `tools/site_lib.py`. Check: `python tools/check_site.py --tree`.
