# Information architecture proposal

Ilse, 2026-11-28. Follows `docs/ia-audit.md`. Steven's brief: redesign the whole site, all tabs; Game dev areas stay a section inside Engine, not a top-level tab.

## 1. The four systems

### Organisation
One primary scheme per level, chosen by how the reader asks.

| Level | Scheme | Why |
| --- | --- | --- |
| Top (5 spaces) | Audience and purpose: the work (Engine), the state of the work (Development), the game (Discovery), the position (Thought leadership) | A reader knows whether they want to judge, decide, read the story or read an argument. |
| Engine | Task: how Kindling works, game dev areas (by craft), look development (by deliverable) | A new team member asks "how does it work", "how is my craft doing", "show me the images". |
| Game dev areas | Craft, five groups (look, characters, worlds, play, production) | Existing `areas.json` groups; people look for a craft by its name. |
| Look development | Deliverable (style guide, characters, environment, structures, props, vehicles) | The reader knows what they want to see. |
| Development | Exact (task number, E1 to E9, S1 to S9) | Steven says "E3" and "task 58". |
| Discovery | Story order (world, episode, characters, places, assets) | An outside reader wants a story, not a directory. |
| Thought leadership | Argument: position first, then the four approaches | The conclusion comes before the evidence. |

Every page has one content type and one template (Diataxis thinking):

| Type | Pages |
| --- | --- |
| Overview (what and why) | Home, Engine, Look development, Game dev areas, Discovery, Thought leadership |
| Status page (where it stands, evidence) | Development overview, Experiments, Standards, Faces and rigging, Level and world: terrain |
| Review gallery (images to judge, prompts) | Style guide, Character images, Environment images, Key structure images, Prop images, Vehicle images, Previs pipeline, Discovery Characters, Places, Assets |
| Reference (tables, roster, process) | Pipeline, Team, Tasks, Sources |
| Log (what changed, what happened) | What we tried and learned, recent changes on Home |
| Essay | Thought leadership pages |

### Labelling
One name per thing, sentence case, plain nouns. A name is the same in the global bar, page title, breadcrumb, local tree and card.

| Thing | Name (everywhere) | Replaces |
| --- | --- | --- |
| Whole site | Kindling | Home, hub |
| The workflow engine space | Engine | Kindling engine, Kindling |
| Engine's state space | Development | Engine development, dev dashboard |
| The game | Discovery | Kindling Discovery (full name kept in the page title and h1), Game bible |
| Essays | Thought leadership | Interactive entertainment thought leadership (kept as page h1) |
| Section inside Engine | Game dev areas | All area pages, Areas |
| Craft area "Characters" | Characters | (unchanged) |
| Look-development page "Characters" | Character images | Look development: characters, Characters (second meaning) |
| Same for Environment, Key structures, Props, Vehicles | Environment images, Key structure images, Prop images, Vehicle images | |
| Faces craft | Faces and rigging | Rigging and faces |
| Process page | Pipeline | The PBR workflow |
| Log | What we tried and learned | What we tried, What we learned, Ledger |
| Roster | Team | The team, Who builds it |

### Navigation
Four types, all present on every page.
- **Global** (5 tabs, `shared/sitenav.js`): Kindling, Engine, Development, Discovery, Thought leadership, plus Search. Current space marked with the ember underline. Game dev areas pages mark Engine.
- **Local** (left tree on desktop, a "In this space" disclosure on phones): the space's pages grouped; the current page marked with `aria-current` and a bar. Built from `shared/site.json`.
- **Contextual** (links in content): cards with state and one line of scope; "see also" lines at the foot of a page; cross-space links use `data-space` and become plain text when the bar is off.
- **Supplemental**: breadcrumb (Kindling / Space / Group / Page), "On this page" list for pages with more than three sections, "Recent changes" on Home, search over every page heading.

Findability: no page is more than 3 clicks from Home; the global bar is on every page, so any page is at most 2 clicks from any other space's page.

### Search
Client-side, built from the page headings at build time (`shared/search-index.js`, `tools/build_search_index.py`): page title, every h2 and h3 with an id, and the area, experiment and standard names. Type to filter, arrow keys, Enter. No external service.

## 2. Sitemap (30 pages)

```
Kindling (index.html)
├─ Engine
│  ├─ How Kindling works
│  │  ├─ Overview                      engine.html
│  │  ├─ Pipeline                      engine/pipeline.html
│  │  ├─ Team                          engine/team.html
│  │  └─ What we tried and learned     engine/ledger.html
│  ├─ Game dev areas                   areas/index.html
│  │  ├─ Faces and rigging             areas/faces.html
│  │  └─ Level and world: terrain      areas/terrain.html
│  │     (ten other areas: summaries on areas/index.html, anchors #a-*)
│  └─ Look development                 engine/look.html
│     ├─ Style guide                   engine/style.html
│     ├─ Character images              engine/characters.html
│     ├─ Environment images            engine/environment.html
│     ├─ Key structure images          engine/structures.html
│     ├─ Prop images                   engine/props.html
│     ├─ Vehicle images                engine/vehicles.html
│     └─ Previs pipeline               engine/previs.html
├─ Development
│  ├─ Overview (needs Steven first)    dev-dashboard.html
│  ├─ Experiments (E1 to E9)           development/experiments.html
│  ├─ Standards (S1 to S9)             development/standards.html
│  └─ Tasks                            development/tasks.html
├─ Discovery
│  ├─ Overview (world, Episode 01, still open)   discovery/index.html
│  ├─ Characters                       discovery/characters.html
│  ├─ Places                           discovery/places.html
│  └─ Assets and trailer               discovery/assets.html
└─ Thought leadership
   ├─ Position and four approaches     thought.html
   ├─ Vibe-coded games                 thought/vibe-coded.html
   ├─ Complex games on commercial engines   thought/commercial-engines.html
   ├─ Interactive films                thought/interactive-films.html
   ├─ Generated films                  thought/generated-films.html
   └─ Sources                          thought/sources.html
```

Why `areas/` keeps its URL: the area pages are already pushed and linked from the chat integrator's notes; the navigation marks Engine on them, so the path does not matter to the reader.

Top level: 5 items (limit 5 to 7). Engine has 3 groups and 15 pages; the largest group, Look development, has 8 (7 plus or minus 2). Depth: every page is at most 2 clicks from Home through the global bar and local tree.

## 3. What was cut, merged and moved

| Before | After |
| --- | --- |
| `engine.html`, 296 KB, 15 sections | `engine.html` overview (about 6 KB) plus 11 focused pages; the largest, Character images, is about 70 KB because it holds 27 prompts and 28 image slots. |
| Engine "AAA experiments" and the dev dashboard experiment cards | One data file (`shared/experiments.json`) with the plan, one source for the state (the queue); full page in Development, compact board on the Development overview. |
| Engine "Standards to write first" list and dev dashboard Standards table | One file (`shared/standards.json`); page in Development. |
| Engine sidebar groups "Earlier experiments" (17 links) | Cut: duplicates "What we tried and learned". |
| Engine Team and Discovery "Who builds it" | One Team page in Engine; Discovery keeps a one-paragraph credit that links to it. |
| Discovery Assets, previs frames | One Previs pipeline page in Engine; Discovery Assets keeps the images it shows and links to it. |
| Engine "How the look moved" | Section on Look development overview. |
| Engine "What we learned" | Top of "What we tried and learned" (the conclusions first, the evidence below). |
| Area cards typed in HTML (12) | Fields in `shared/areas.json`; rendered once on Game dev areas. |
| Areas "Page" and "Overview" chips | Replaced by a real state per area (see section 4). |
| Thought leadership: four columns on one page | Position first; one page per approach; one Sources page. |
| Four-plus stylesheets | `shared/site.css` only. |

Nothing is removed from the content except the duplicates listed above. Old anchors (`engine.html#e3`, `#x-hand-anim`, `#a-look`, `#characters` and the other section ids) keep working: `shared/legacy.js`, generated at build time, redirects the old hash to the page that now holds it.

## 4. Status vocabulary

State is data (`shared/status.json`), rendered as one chip component with a shape and a word, so colour is never the only signal.

| Word | Shape | Meaning | Used on |
| --- | --- | --- | --- |
| Proven | solid | Passed an end-to-end run with evidence | areas, ledger, studies |
| In test | half-filled | Being tried, result not in | areas, ledger, studies |
| Proposed | outline | Written down, not started | areas, ledger |
| Parked | dashed outline | Deliberately stopped, can restart | areas, ledger, tasks |
| Dead end | crossed | Tried, did not work, do not repeat | ledger |
| In progress / Ready / Waiting / Needs Steven / To accept / Done | work states | Tasks and experiments, taken from the queue | Development, experiments |
| Keep / Usable / Redo / Check | verdicts | A single image or frame | face sheets |

The queue's longer labels map as: "Waiting on Steven" to Needs Steven; "Waiting on another task" to Waiting; "Done, awaiting your acceptance" to To accept. Ledger words map as: Promising and In progress to In test. Area states are my reading of each area's existing text and are listed with their basis in `shared/areas.json` (`state_basis`); Steven should confirm them.

## 5. Page templates

| Template | Header | Body order |
| --- | --- | --- |
| Overview | title, one-sentence lede, state if any | routes into the space (cards with state and scope), then the explanation |
| Status page | title, lede, state, what needs Steven | verdict, evidence, history; prompts and tables in expandable blocks |
| Review gallery | title, lede that says what to judge | big images (pairs side by side), caption says what to judge, prompts in `details` |
| Reference | title, lede | table or list, filterable where long |
| Log | title, lede | newest or most important first |
| Essay | title, standfirst | claim first, evidence second, sources last |

Every template: global bar, breadcrumb, local tree, "On this page" when there are more than three headings, footer with "Last built" and the sibling pages.

## 6. Ten tree-test questions

Asked of the built navigation (`python tools/check_site.py --tree`). Clicks counted from `index.html`, using the global bar, local tree, breadcrumb and in-page links. The questions and their answer targets are in `docs/tree-test.json`.

| # | Question | Where a reader would look | Answer | Path |
| --- | --- | --- | --- | --- |
| 1 | What needs Steven today? | Development | `dev-dashboard.html#needs` | Home, Development |
| 2 | Is E3 (rig standard v2) ready to start? | Development, Experiments | `development/experiments.html#e3` | Home, Development, Experiments |
| 3 | Where do I judge Tomas's face expression sheets? | Engine, Game dev areas, Faces | `areas/faces.html#gallery` | Home, Engine, Faces and rigging (or the Home review list) |
| 4 | Where does the terrain stand? | Engine, Game dev areas | `areas/terrain.html#status` | Home, Engine, Level and world: terrain |
| 5 | Which approaches were dead ends? | Engine, What we tried | `engine/ledger.html#dead-ends` | Home, Engine, What we tried and learned |
| 6 | What is the prompt for Tally's poster? | Engine, Look development, Character images | `engine/characters.html` | Home, Engine, Character images |
| 7 | Who judges animation? | Engine, Team | `engine/team.html#judges` | Home, Engine, Team |
| 8 | What happens in Episode 01? | Discovery | `discovery/index.html#episode` | Home, Discovery |
| 9 | What is Kindling's position on AI-made games? | Thought leadership | `thought.html#position` | Home, Thought leadership |
| 10 | Which standard covers rig bones and who owns it? | Development, Standards | `development/standards.html` | Home, Development, Standards |

The measured counts are in the final report and printed by the checker.

## 7. Single source of truth

| Data | Source | Rendered by |
| --- | --- | --- |
| Sitemap, labels, local trees, breadcrumbs | `shared/site.json` | `tools/site_lib.py` |
| States and their words | `shared/status.json` | `tools/site_lib.py` |
| Areas (name, scope, builds, judges, standard, state) | `shared/areas.json` | `build_areas.py` |
| Experiments (plan) | `shared/experiments.json` | `build_dev_dashboard.py` |
| Experiments (state), tasks, decisions | engine repo queue | `build_dev_dashboard.py` |
| Standards | `shared/standards.json` | `build_dev_dashboard.py` |
| Look-development pages | game repo prompts | `build_engine_*.py` |
| Hand-written pages | `content/**/*.html` fragments | `build_site.py` |
| Recent changes | `shared/changes.json` | `build_site.py`, `build_areas.py` |
| Search index, legacy anchors | built pages | `build_search_index.py` |

`python tools/build_all.py <game repo> <engine repo>` rebuilds every page.
