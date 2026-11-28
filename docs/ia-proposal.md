# Information architecture proposal (v2, adopted for this run)

Ilse, 2026-11-28. Adopts `docs/attempt1/ia-proposal.md` (organisation, labels, navigation, templates) with the amendments below. The audit (`docs/attempt1/ia-audit.md`) and design plan (`docs/attempt1/design-plan.md`) stand as written.

## Amendments and reasons

| # | Attempt 1 | This run | Reason |
| --- | --- | --- | --- |
| 1 | 30 pages | 21 pages (sitemap below) | Keep to what one run can build and check. Splits that only shorten a page (Development into 4, Discovery into 4, Thought leadership into 6) are deferred; each of those pages gets an "On this page" list instead. |
| 2 | Search over every heading | Cut | Not cheap: needs an index builder, a script and a keyboard UI. Breadth-first navigation keeps every page within 2 clicks; browser find works on the shorter pages. |
| 3 | Experiments and standards on their own Development pages | Experiments E1 to E9 and standards S1 to S9 move into the one Development page, from `shared/experiments.json` (plan, typed once) and the queue (state). | One source; the engine page's hand-typed experiment states had drifted from the queue. |
| 4 | Area states read from each area's text (`state_basis`) | No invented area states. An area shows "Full page" when it has one, "Parked" only where the text says parked (Audio), otherwise its Now and Next lines. | Persona: no invented facts. Steven can add states to `shared/areas.json`. |
| 5 | Ledger "Promising" and "In progress" merged into "In test" | Kept as two words | Merging loses a distinction the ledger makes. The vocabulary is still one file (`shared/status.json`) and one chip. |
| 6 | Hand pages from `content/**/*.html` via `build_site.py` | Same, plus `tools/site_lib.py` rewrites every link for the page's folder and resolves moved anchors (`#e3`, `#x-*`, `#a-*`, section ids) from one map in `shared/site.json` | Builders keep writing site-root-relative links; nothing breaks when a section moves. |
| 7 | Breadcrumb root "Kindling" as a plain link | Cross-space breadcrumb segments are `data-space` links; links inside a space are plain | CLAUDE.md: cross-space links use `data-space`, so each space still stands alone when the bar is off. With scripts off, the in-space parent and the local tree still work. |
| 8 | Discovery "Who builds it" replaced by a link | Kept as a short list on Discovery, plus a link to the Engine team page | Its wording differs from the Engine roster; merging needs Steven's call on which wording wins. Marked unverified. |
| 9 | Dev dashboard "Built" wall-clock time | Removed; the page states the queue commit it was built from | Lets the builder reproduce its page exactly (gate in stage 2 and 4). |

## Sitemap (built this run)

```
Kindling                         index.html
Engine
  How Kindling works
    Overview                     engine.html (also holds the moved-anchor map)
    Pipeline                     engine/pipeline.html      was #pbr
    Team                         engine/team.html          was #team
    What we tried and learned    engine/ledger.html        was #ledger, #lessons, #x-*
  Game dev areas
    Overview                     areas/index.html          was #areas, #a-*
    Faces and rigging            areas/faces.html
    Level and world: terrain     areas/terrain.html
  Look development
    Overview                     engine/look.html          was #look
    Style guide                  engine/style.html         was #style
    Character images             engine/characters.html    was #characters
    Environment images           engine/environment.html   was #environment
    Key structure images         engine/structures.html    was #structures
    Prop images                  engine/props.html         was #props
    Vehicle images               engine/vehicles.html      was #vehicles
    Previs pipeline              engine/previs.html        was #previs
Development                      dev-dashboard.html        gains #experiments with #e1 to #e9
Discovery                        discovery/index.html
Thought leadership               thought.html
```

Top level 5. Engine 15 pages in 3 groups (4, 3, 8). Every page is 1 click from its space's tree and at most 2 clicks from Home.

## Status vocabulary (`shared/status.json`)
Results: Proven, Promising, In progress, Proposed, Parked, Dead end. Work: In progress, Ready, Waiting, Needs Steven, To accept, Done, Parked. Verdicts: Keep, Usable, Redo, Check. One chip: a shape plus the word, text in a derived ink that passes AA.

## Tree test
The ten questions of attempt 1 section 6 stand, retargeted to the sitemap above (Experiments and Standards answers move to `dev-dashboard.html#e3` and `#standards`; Episode 01 stays `discovery/index.html#episode`). Click counts are measured in stage 7.
