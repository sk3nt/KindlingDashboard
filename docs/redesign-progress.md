# Redesign progress

Run: Ilse v2, 2026-11-28. Base commit 00af25e. Read this first when resuming.

## Stage 0: read and propose (done)
- Read persona v2, attempt 1 audit, IA proposal, design plan, README, CLAUDE.md.
- Baseline: every builder ran on the current repos. Builders reproduce except dev dashboard "Built" time; engine environment region picked up newer game-repo text (expected drift, accepted as the new baseline).
- Wrote `docs/ia-proposal.md` (adopts attempt 1, nine amendments; search cut; 21 pages).
- Next: stage 1, system.

## Stage 1: system (done)
- `shared/site.css` (one stylesheet; tokens from attempt 1 kept: ash, chalk, slag, ember, night, mustard, derived inks; Archivo at three widths; the seam under every title is the one loud element).
- `shared/sitenav.js` restyled through site.css; Engine is current on `engine/` and `areas/`; new `data-path` so a cross-space link can reach a page inside a space.
- `tools/site_lib.py`: shell (band with breadcrumb, h1, lede, seam; local tree that folds into "In <space>" on phones; On this page; footer with sibling pages), `fix_links` (root-relative links rewritten per folder, moved anchors resolved, cross-space links turned into `data-space`), the state chip.
- `shared/site.json` (sitemap, labels, moved-anchor rules), `shared/status.json` (one vocabulary).
- Gate: engine.html rendered and read at 1400 px.

## Stage 2: Home and Engine (done)
- `engine.html` split: overview + `engine/pipeline|team|ledger|look|previs.html` from `content/` via `tools/build_site.py`; the five look-dev builders now write `engine/style|characters|environment|structures|props|vehicles.html` (character page: images first, common prompts after).
- Old anchors: `shared/legacy-ids.json` (all 123 ids of the old page), `tools/build_legacy.py` writes `shared/legacy.js`; engine.html keeps a visible "Old links to this page" block holding the section, e*, x-* and a-* ids. Checker: 123/123 resolve.
- Home: "This morning" (Needs Steven from `shared/dev-summary.json`, To judge and Recent changes from `shared/areas.json`), then the four spaces as rows.
- Gate: `tools/build_all.py` run twice, every output byte-identical.

## Stage 3: Game dev areas (done)
- `build_areas.py` renders through site_lib; area summaries moved from the Engine page into `shared/areas.json` (summary, facts, anchor a-*); areas/index.html lists all 14 with ids a-*. Missing `-full.webp` twins now link to the file itself (fixes attempt 1's two dead links).

## Stage 4: Development (done)
- `build_dev_dashboard.py` renders through site_lib; experiments E1 to E9 and standards S1 to S9 now read from the engine repo's `docs/aaa-workflow-plan.md` (was typed twice; E9 was missing); state chips from the queue; Needs Steven first; filter buttons 44 px; writes `shared/dev-summary.json`. Wall-clock "Built" time removed (queue commit shown) so the page reproduces.

## Stage 5 and 6: Discovery and Thought leadership (done)
- Discovery moved onto the shell with the night theme (Archivo replaces Newsreader and Bricolage, one family site-wide); every image links to full size.
- Thought leadership: position first, then the four approaches as full-width sections (ids c1 to c4 and th kept), sources last.

- Thought leadership: "column two" etc. relabelled "approach 2" because the columns are now stacked sections (wording only).

## Stage 7: checks (done)
- `tools/check_site.py --tree` (rewritten from attempt 1): 19 pages, 797 links, 135 images, 0 dead links or anchors, 0 unlinked images, every page has bar, band, breadcrumb, tree with current page; 123/123 old engine.html anchors resolve; max depth 2.
- Tree test (docs/tree-test.json): needs 1, E3 1, face sheets 1, terrain 1, dead ends 2, Tally prompt 2, animation judge 2, Episode 01 1, position 1, rig standard 1.
- `tools/build_all.py` run twice: every page and shared data file byte-identical.
- Screenshots read at 1400 and 390 px: home, engine, characters, style, look, pipeline, ledger, areas, faces, terrain, development, discovery, thought (others share these templates). Fixed: stage numbering restart on Pipeline, area facts stretching, duplicate "On this page" entries, counts in "On this page", night theme recolouring the site bar, phone padding, dev lede not in band, route names repeating their group heading.
- Contrast: every text ink 4.4 to 6.3:1 on ash and chalk (AA), band and night texts 7 to 11:1.

## Open, for Steven or the chat integrator
- Unverified: standards "Not started" is still typed in `build_dev_dashboard.py` (no source in the queue). Discovery "Who builds it" wording differs from the Engine team page; kept both, linked.
- `img/dev-thumb.webp` (Home) shows the old dashboard look.
- Not built: search; splitting Development, Discovery and Thought leadership into sub-pages (see ia-proposal amendments 1 and 2).
- Builders keep an unused CSS string each (harmless; styles are in site.css).
