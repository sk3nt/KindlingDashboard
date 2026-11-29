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

# Run 2: Kindling Blog (Ilse v2, 2026-11-28, base 5f4f802)

Brief (Steven): Engine space becomes "Kindling Blog"; one article per major finding, data-driven from `content/blog/*.json`;
tags in two families (areas from `shared/areas.json`, stages from `shared/stages.json`); a site-wide lightbox; faces
article with every Tomas image; terrain sketches and design first; "Team of AI persona agents"; Look development above
Game dev areas; the character page as a stage-by-character table. Coordinator added: ArtStation-style dark card grid for
the blog index, and a dark centred reading layout for articles (author card, wide hero, no side tree).

Plan, in stages (each leaves the site working):
1. System: site.json (space label, blog pages registered from content/blog), site_lib (hidden pages, no-tree layout,
   lightbox normalisation of every image link), shared/lightbox.js, sitenav label "Blog", dark theme in site.css.
2. Articles: content/blog/*.json, tools/build_blog.py (index, articles, tag pages), shared blocks for faces and terrain.
3. Faces and terrain area pages, character table builder, team rename, Home row.
4. Checks: check_site.py (lightbox and full files), build_all twice, screenshots.

## Run 2 result (done)
- Engine space is the Kindling Blog: bar tab "Blog", space home `blog/index.html`; `engine.html` (now "How Kindling works") and
  every `engine/*` and `areas/*` path stay where they were; 123/123 old engine.html anchors still resolve.
- 22 articles in `content/blog/*.json`, built by `tools/build_blog.py` (index card grid, articles, 18 tag pages). Stages in
  `shared/stages.json`; areas from `shared/areas.json`. Faces and terrain blocks shared with the area pages (`tools/blocks.py`).
- Lightbox `shared/lightbox.js` on every page; `site_lib.lightbox()` normalises every image link; checker verifies it.
- Character page is a stage-by-character table; team renamed "Team of AI persona agents"; Home "Latest articles".
- Checks: check_site 0 problems (60 pages, 228 lightbox images), tree test 10/10 within 2 clicks, build_all twice
  byte-identical (71 files), lightbox keyboard test (open, arrows, Tab trap, Esc, focus return, no-JS href) passed,
  screenshots read at 1400 and 390 px.

Notes on dates and facts (for Steven or the chat integrator):
- Dates from git log or the queue, not a single source: character pipeline 2026-11-24 (game repo git log, close-up
  prompts "recovered from the 2026-11-24 chat"); greybox judges 2026-11-05 (last task 42 update); vehicles 2026-11-28
  (work ran 25 to 28 Nov); terrain Unity import 2026-11-27 (queue task 74; the Discovery page says 28 November).
- Bylines: "Kindling" where no persona owns the work in the queue (input gate, previs, PBR plan, vehicles, turntable,
  generated heightmaps). Face articles name Clara: the prompt file says "Clay" (old name; Clara since 2026-11-25); its
  "Iris" verdicts are the Art Director judge (Astrid since the rename).
- Harness table: the faces page says skin drift "up to 25"; the prompt file says 23 (sheet 3). Kept the page's table.
- Team page: Nora's line read "Nils, dialogue" (a rename slip); restored to "Lore, dialogue" per docs/crafts.md.
- Terrain "Area map" sketch is a drawn area map built from Steven's sketches, not his hand sketch; captions fixed.

# Run 3: one image per row, all vehicles, worked/did-not table, margins (Ilse v2, 2026-11-28, base dcd6ce0)
Kept from dcd6ce0: the 16:9 card covers in img/blog/ and the "<name> AI" bylines.
- **One image per row, every page** (Steven): `shared/site.css` end block turns every gallery, strip, pair and grid
  (.pair, .gal, ol.cstrip/astrip/vstrip/envref/lookdirs, .journey, .chain, .guides, .previs, .gallery, .sketches,
  .wide, .char .pics, Home .hub) into one column of large images (max 85vh, centred), caption under each (.cc label
  moved under its image). Exceptions as Steven confirmed: the character table (.ctab) and the blog card grid (.bgrid).
  This overrides the persona's "pairs sit side by side". Before and after: faces sheets now say "Before: as
  generated" above "After: normalised"; terrain hillshades say Before/After (`tools/blocks.py`).
- **Vehicles** (`tools/build_engine_vehicles.py` rewritten): all 28 images in the game repo's Production/Vehicles
  (a913c44e-image.png skipped: byte-identical to HoverQuad v4-style3; the builder stops if that changes or if a new
  file is not listed). Faction craft 19 (Hollow ribbon 3, Deepwood crystal 3, Lampwrights ring 6, crown flower 2,
  Snowline stone-shard 5, v3 Kept), exploration 2, before the fresh start 7 (hover quad 4, v1 Rejected; hover bike 2;
  skimmer 1, Rejected). Times and prompts from game repo git: the prompt is the file as it stood at the commit that
  added the image (its parent when that commit also rewrote the prompts). Webp in img/vehicles/ (1100 px box, -full at
  original size, at most 1672 px; nothing is larger than 2400). Old five *-concept images removed. "Generate"
  placeholders gone; "Not generated yet" lines instead. Blog article updated (27 Nov exploration, 28 Nov real batches,
  times from git log; the file times match).
- **What worked / What did not**: one two-column table per article (`worked_table` in `tools/build_blog.py`), the two
  lists side by side, stacked with their headings under 760 px; #worked and #did-not anchors kept.
- **Margins**: hero and wide figures now stay inside the reading column; the phone filter strip no longer bleeds;
  code, links and pre wrap. New `tools/check_layout.py` (headless Chrome; 1400 and 2400 are window widths, 390 is a
  390 px iframe): overflow against `<main>` and the viewport, and two content images sharing a row.
- Also: terrain page heading "Sketches and design" read "Steven's hand sketches first" after the sketches were
  removed; now "Design".
- Checks: check_site OK (60 pages, 336 images, 123/123 old anchors); check_layout 0 overflows and 0 shared rows at
  390, 1400, 2400 and also 360, 760, 1100, 2560; build_all twice byte-identical; screenshots read at 1400 and 390
  (blog index, face calisthenics, vehicles article, vehicles page, terrain, Discovery).
- Unverified: Snowline v3's prompt (the commit names none; the page shows EDIT-SNOWLINE-v2b, the edit filed with v2b,
  and says so). Hover bike v1 and v2 share one commit, so one prompt is shown for both.

# Run 4: stories, not a dev log (Ilse v2, 2026-11-29, base d446e0c)
Steven: fewer, longer posts with context; images carry the story; every dead end its own post; no worked/did-not table;
no archive, tag explanation or article list on the index; "Ingrid AI" signs posts with no other persona owner (Steven,
09:15, replacing the "Orchestrator" proposal: the string appears nowhere; "Kindling AI" is no byline).
- **22 articles -> 13 posts** (`content/blog/*.json`, new schema: `kind` story/dead-end, `body` list of paragraphs,
  section headings, one-per-row figures, shared blocks, inline-SVG charts and step flows; `learnings` as a short list).
  Stories (7): engine-and-team (core steps, input gate, voice-to-git handover, greybox judges), character-pipeline (chain
  to 4K, turntable and clay, AAA PBR plan), faces-rig-base-to-harness, island-terrain (real DEM, pass and validations,
  Unity import, Gaea A/B), world-building-blocks (structures, props), vehicles-makers-craft, previs-pipeline-shot-4.
  Dead ends (6): stylised-looks-dead-end, terrain-dead-ends (generated heightmaps; the south-west face: v4 combing,
  v5.3 paste withdrawn, Unity erosion 1.37 -> 1.27), vehicles-dead-end (hover quad, bike, skimmer), rigging-dead-end
  (topology drawn by a generator, first calisthenics sheets and Iris verdicts, MediaPipe 403, task 48 never run, Ines and
  the King archived, blend shapes parked), hand-keyed-animation-dead-end (33 rounds, seven methods; the prompted route
  folded in as "What replaced it"), live-ai-dialogue-parked (kept short and separate).
- **Old URLs**: `shared/blog-forwards.json` maps 17 old slugs to post#section; build_blog writes each as a tiny page
  (meta refresh 0 plus a visible link); check_site verifies refresh, link and target id (17/17); check_layout skips them.
  build_blog removes files in blog/ it did not write.
- **Index**: card grid and chips only (new "Kind" row: Stories / Dead ends, with tag pages kind-story, kind-dead-end).
  Archive by month, "How the tags work" and the footer list of every article removed from index, posts and tag pages
  (footer is one "All posts" link). "Articles" group label is now "Posts". Cards with no body images omit the count.
- **Visuals**: new webp (1100 px plus -full at original size): faces/tomas/topology-guide-v1-coloured, topology-guide-v3,
  clay-sheet-v1, calisthenics-a-v1, faces/king-calisthenics-b-v2, terrain/height-generated-v1,
  terrain/waterfall-img2img-v1-rejected. New covers (one image, 960x540): terrain-dead-ends, vehicles-dead-end,
  rigging-dead-end; merged posts reuse the old covers (renamed); 17 unused covers deleted. Charts drawn from repo numbers:
  greybox judge scores (report), Animation Director score per round (reports/task44/director-r*.json, saved rounds only).
- Links updated: areas/faces and areas/terrain "story so far", engine/characters story links, Home "Latest posts";
  site.json vehicles scope line ("Hover vehicles in Tally's design language" was stale).
- Checks: check_site OK (53 pages, 17/17 old blog URLs forward, 123/123 engine anchors, tree test 10/10); check_layout 0
  overflows, 0 shared rows at 390/1400/2400; build_all twice byte-identical (81 files); screenshots read at 1400 and 390:
  index, engine-and-team, rigging-dead-end, hand-keyed-animation-dead-end, faces (fixed: chart legend collision, a
  clipped last chart note, phone chart unreadable -> scrolls at 620 px, flow captions, "six" -> "seven" methods).
- Unverified or judgement calls: bylines (Ingrid for engine, vehicles, previs, live dialogue; Theo for terrain dead ends;
  Clara for rigging) are by the work's owner in the queue where stated, else Ingrid. The greybox card image's source is
  not traced (reused cover). The v5.5 terrain has no written validation verdict (said in the post).

# Run 5: Viktor, no chat trail, no time stamps, no task numbers, one reading axis, terrain pipeline (Ilse v2, 2026-11-29, base f011a80)
- **Viktor** (engine repo docs/skills/viktor.md): on the team page under Builders after Vera, marked Proposed; both vehicle
  posts signed "Viktor AI", card line "Vehicle artist (proposed): the makers' craft, one for each faction." (`CARD_LINE`
  in build_blog). Vehicles story, vehicles dead end and the vehicles page say the work so far was the integrator's and
  now passes to Viktor.
- **No chat trail**: every quoted chat line and "(Steven, <date>...)" attribution removed from posts, Look development,
  areas and How Kindling works; the decision stays, stated plainly. Text read from game repo files is cleaned in the
  builders: `plain()` in build_engine_vehicles (prompt notes) and build_engine_environment (layout notes); King rig base
  note in build_engine_characters.
- **No time stamps**: clock times gone (vehicle version captions no longer show "27 Nov, 19:49"; `when()` removed);
  per-image and version-list dates removed (terrain validation table lost its Date column; captions on look.html, posts).
  Durations added where sources give them: terrain pass about 3 minutes on 2 cores, nine versions in two days;
  vehicles seven concepts in an hour and a half, sheet to five faction concepts in half an hour, real batch six images
  in about ten minutes, fresh start to first kept craft about 20 hours; face topology about four hours, five sheet
  prompts in five minutes; hand-keyed animation 33 rounds in four days. Prose day dates ("On 21 November") kept as
  story context; each post keeps its one publish date.
- **No task numbers**: task, experiment (E1-E9) and standard (S1-S9) codes replaced by names in posts, areas.json,
  build_areas, pipeline (diagram boxes now named: Sheets, Mesh, Rig...), engine.html, ledger, style ("Signature: Ora
  optics test"), props ("(props experiment)"), environment. Asset ids (S-V1, P3) dropped from blog captions; kept on
  the structures and props reference pages. Kept: three Tally ear-option codes (E1, E3, E5) inside a verbatim prompt
  on engine/characters.html; report file paths like reports/task44-...md in Sources; anchors #e1..#e9.
  Thought leadership (content/thought.html, outside the Blog space) still names E1, E2, E9.
- **Reading layout** (`shared/site.css`, end block): articles have --media 1100 px for images and --read 760 px for
  text, headings, captions, lists, author card, finding; both centred on one axis; title band on the reading column.
  Fixed a class clash: `.team` (team page grid) made the author card link a 2-column grid and pinched the byline.
- **Terrain post**: opens with "How the terrain is made": six-stage pipeline diagram (flow with `rows`: numbered, one
  stage per row at every width, tools and run time per stage, Gaea dashed "Planned, not run yet"), masks image, and the
  Gaea plan (headless command-line build step wrapped as a Kindling step; not run, waits on Gaea 2 Community being
  installed). New image img/terrain/gaea-keep-mask.webp (800 px, from gaea-ab/input-full-map/full-map-keep-overlay.jpg).
- Checks: check_site OK (53 pages, 123/123 anchors, 17/17 forwards); check_layout 0 overflows at 390/1400/2400 and at
  1920/2560 for the terrain, vehicles and team pages; build_all twice byte-identical; visible-text grep (blog/,
  engine/, areas/, engine.html): Steven quotes 0, clock times 0, task refs 3 (the ear options above). Screenshots read:
  terrain 1400 and 1920, vehicles 1400 and 390.
- Unverified: that Gaea 2 Community supports a headless command-line build (written as the plan only).

# Run 6: purpose, voice, Engine tab, prompts, logs, references, terrain, sources (Ilse v2, 2026-11-29, base 8366013)
- **Openers** (1): every post has `asked` (Steven's request, in the author persona's voice, paraphrased) and `objective` (why, framed by the project's question); rendered first, before the cover; `build_blog.py` asserts both.
- **Purpose** (2): `purpose` and `purpose_short` in `shared/site.json`; the blog header subtext and the Home lede (`{{purpose_short}}` in content/index.html).
- **Prompt snippets** (6): `tools/prompts.py`. Sources: `shared/prompts-characters.json` (written by build_engine_characters), `shared/prompts-vehicles.json` (build_engine_vehicles, the prompt as the file stood at the image's commit), and per-figure specs (`{"file","id"}` or `{"file","section"}`) for the environment references and the terrain aerial. PHOTO COMMON and the ATTACH LINE are filled in from the prompts file; attachments from the prompt's own "(attach ...)" note, REF names resolved to paths. Snippet = the item's own words. Not shown where unknown: K0, F2 v2, V12 v2, structure and prop crops, face sheets.
- **Grid** (3): max 3 columns (`minmax(340px)` in a 1480 px shell; the band matches). Video: previs post (Tomas shot 4 on the card; Tomas and Ines playblasts in the post). Web copies in img/video/ kept at the source's 640 px (no upscale), 1.9 MB and 0.8 MB. The Task 75 fly-through is not in git (report names it; `git ls-files` has no mp4), so no terrain video.
- **New post** (9): `environment-references` (Lena), 27 images in img/environment/refs/ (1100 px + -full at 2400), log of 7 rounds, a marked pain-point box (#pain) and the redo list. Ledger: new "Workflow pain points" section, row `x-genroundtrip`.
- **Terrain** (10): island-terrain rewritten around the Gaea route (pipeline, five review scores as a chart, v54 into Unity, fly-through, player build, LFS, merged into the game), the scripted route kept as history; terrain-dead-ends now holds three routes as a 7-round log. areas/terrain, areas.json and the ledger (x-realdem, x-terrainpass moved to dead ends; new x-gaea) updated. How each Gaea build was started is not in git: said so in the post.
- **Logs** (8): `rounds` in vehicles-dead-end, vehicles-makers-craft, stylised-looks-dead-end, terrain-dead-ends (sections converted), hand-keyed animation, character-pipeline, faces (added "Step by step"), environment references, island terrain. Removed two quoted chat lines found on the way (faces, stylised looks).
- **Engine tab** (4): new space `works` ("Engine", engine/index.html, content/engine/index.html, `{{groups}}`); Look development, Game dev areas and How Kindling works moved to it in site.json (paths unchanged); sitenav has six tabs. The blog index's "More in the blog" block is gone; its four anchors stay as visible links and blog.js forwards them; check_site verifies (4/4). The blog space has one visible page, so its pages have no tree (check counts visible pages only).
- **Personas** (5): strip in the blog header from content/engine/team.html, craft names from the engine's docs/crafts.md, skill notes from docs/skills/*.md; buttons with labels, hover/focus/tap card, Esc closes. Proposed dashed, new ringed, later outlined. Fixed a class clash (`.open` is the areas "Open items" list): the card state is `is-open`.
- **Sticky header** (7): `.psticky` under the site bar on posts; IntersectionObserver on the h1, section from the last h2 above 35% of the viewport; back to top.
- **Sources** (11): `tools/repo_paths.py`, check_site source check (fails closed without repos), README section. Fixed stale: paper-ink-3d-transfer.md (game repo Design, not engine), props-list.md, prop-refs/ (now World/Props/refs/), vehicle-prompts.md path.
- Checks: check_site OK (55 pages, 0 dead links, 123/123 engine anchors, 17/17 old blog URLs, 4/4 old index anchors, 118 source paths, 0 missing; fails with a missing repo); check_layout 0 overflows and 0 shared rows at 390, 1400, 2400; build_all twice byte-identical (85 files). Screenshots read: blog index 1400 and 2400, persona card 1400 and 390, post with sticky header and open prompt 1400 and 390, terrain chart, Engine page, card video playing (Playwright).
- Unverified: whether the Gaea builds were started by computer use or by script (git has only the plan and the reviews' script names); the K0 prompt (not in the prompts file).
