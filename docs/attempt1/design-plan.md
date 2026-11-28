# Design plan

Ilse, 2026-11-28. Written before any code, reviewed against the generic-default list, then built as `shared/site.css`.

## Subject and readers
Kindling is a workshop that makes a game with a small team of named AI agents and one creative director. The site is a tool: Steven on a phone in the morning (what changed, what needs me), Steven at a desk judging images, a new team member finding where things live, an outside reader following the story and the argument. The visual world is a forge workshop: slag, ash, ember. Handmade and warm, but working, not rustic.

## Tokens

### Colour (six base values, named for materials)
| Token | Hex | Role, and why it earns its place |
| --- | --- | --- |
| ash | `#E3E6E3` | Page ground. Cool grey-green rather than cream, so images (warm, painterly) glow against it. Kept from the old site: the one value that was working. |
| chalk | `#F3F4F1` | Raised surface for panels and the active tree item. Lighter ash, so there is one step of depth and no shadows. New (old cards were `#EEF0EE`, too close to ash to read). |
| slag | `#22292E` | Text, global bar, page band. 11.7:1 on ash. Kept. |
| ember | `#D9622B` | The fire. Fills, rules, the seam, the focus ring (3:1 on ash is enough for non-text). Never used for small text. Kept. |
| night | `#24223F` | Discovery's ground (the game's dusk). Kept. |
| mustard | `#E6B54A` | "Look here": Needs Steven, Discovery accent. 8:1 on night, 9:1 under slag text. Kept, given one job. |

Derived inks (so text passes AA, 4.5:1 or better, checked with the script below): `ember-ink #A03F14` on ash 5.19, `slag-soft #4A545B` 6.16, `moss #1B6B3E`, `steel #2F5F80` 5.44, `rust #9A3A2E` 5.53, `slate #5A646C` 4.81, `amber-ink #7A5200`. The old status colours failed AA as text (green 3.24, amber 2.34, grey 3.16); the new ones are darker, and chips carry a word and a shape, never colour alone.

### Type
One family, used at two widths, because Archivo is variable on weight and width and a single family keeps the site calm.
- Display and headings: Archivo at `wdth 125`, weight 800, tight tracking. Wide letters read as stencilled crate lettering: the workshop. Used for the wordmark, h1, h2 and numbers.
- Body: Archivo `wdth 100`, 17 px on a 1.6 line height, 68 characters measure.
- Data (tables, chips, captions): Archivo `wdth 88` (semi-condensed), 14 to 15 px, tabular figures, so tables stay dense without a monospace face.
- Scale (ratio about 1.25): 13.5, 15, 17, 21, 27, 34, 46, hero 56 to 112 (fluid). Headings in sentence case. No all-caps labels, no eyebrows.
- Fallback: `system-ui`. No second font, no external scripts; the existing Google Fonts link stays.

### Layout
- Page shell: global bar (48 px, slag) over a page band (slag, with the seam), then three columns on a wide screen: local tree 260 px, content, "On this page" 180 px. Content max 1120 px; reading text 68ch; images may run to the full content width.
- Below 980 px the right column folds into a disclosure under the title; below 760 px the tree folds into "In this space" disclosure. Single column at 380 px, minimum tap target 44 px.
- Spacing: 4 px base; section gap 56 px (40 px on phones).
- Alignment: left everywhere. No centred text, no justified text.

### Principles
1. Answer first. Every page opens with a verdict line or a lede, then evidence, then raw detail in expandable blocks.
2. State is a sign, not a decoration: the same chip, the same word, in every place a state appears.
3. Images are the product. Judging images get the width: two across for pairs, one across for hero comparisons, always a link to the file.
4. Quiet system, one loud thing: the seam.

### The memorable element: the seam
The page band is slag with a rough, hand-cut lower edge, and under the edge a thin line of ember glows through, as through a crust of cooled slag. It appears once per page (under the title), nowhere else, and does not animate. It is the only place gradient is used. Discovery's band swaps slag for night and ember for mustard.

## Wireframes (ASCII), four templates

### 1. Overview (Home, Engine, Look development, Game dev areas)
```
[ Kindling | Engine | Development | Discovery | Thought leadership        (search) ]  slag 48px
+---------------------------------------------------------------------------------+
| Kindling / Engine                                                               |  slag band
| Engine                                                                          |
| One-sentence lede, 56ch, left.                                                  |
\/\_/\/\_/\_/\/\/\_/\/\__/\_/\/\_/\/\_/\_/ (the seam, ember beneath)               |
+----------------+-----------------------------------------------+---------------+
| LOCAL TREE     | Routes: rows, not cards                       | ON THIS PAGE  |
| group          |  [state] Page name ........ one line of scope |  heading      |
|  > current     |  [state] Page name ........ one line of scope |  heading      |
|  page          |                                               |               |
|  page          | Explanation: 68ch text, figure at full width  |               |
+----------------+-----------------------------------------------+---------------+
```
### 2. Status page (Development, Experiments, Faces, Terrain)
```
band: title + state chip + "needs Steven" line (mustard)
+----------------+-----------------------------------------------+
| tree           | VERDICT (one paragraph, bold lead)            |
|                | what is proven | what is open | what Steven does |  3 columns on desktop
|                | ---------------------------------------------- |
|                | Evidence: table / images (pairs)              |
|                | > Prompts (details)   > History (details)     |
+----------------+-----------------------------------------------+
```
### 3. Review gallery (Character images, Style guide, face sheets)
```
band: title, lede = what to judge
+----------------+-----------------------------------------------+
| tree           | Tomas ................................ [state] |
|                | [concept][plate][intro][poster][4K]  (tap = full size)
|                |   caption: what to judge                      |
|                |   > Full prompt                               |
|                | Before | After  (pair: two across, same height)|
+----------------+-----------------------------------------------+
```
### 4. Reference or log (Team, Pipeline, Tasks, What we tried)
```
band
+----------------+-----------------------------------------------+
| tree           | [filter chips: All  Proven  In test  Dead end] |
|                | | rail | Title ........................ chip   |
|                | |      | one line, evidence                      |
+----------------+-----------------------------------------------+
```
Phone (380 px): band, then "In this space" disclosure, then content in one column; rails and chips stay; tables scroll sideways inside a wrapper.

## Review against the generic-default list

| Default | Does the first plan do it? | Decision |
| --- | --- | --- |
| Warm cream ground, high-contrast serif, terracotta accent | Ground is cool ash, type is a wide grotesque, ember is orange but used for lines and fills, not text | Kept. Ember never carries text; the ink variant is darker and browner. |
| Near-black ground with one acid accent | Only the band and the bar are dark; the page is light | Kept. |
| Broadsheet: hairlines, zero radius, dense columns | First plan used 1 px rules and square corners everywhere | Changed: panels are chalk fills (no borders), a 4 px rail marks state, rules only where a table needs them; corners 3 px. |
| SaaS card kit: identical rounded cards, same shadow, gradient wash | First plan had cards for routes | Changed: routes are rows with a state chip and a scope line; cards only where an image leads. No shadows. The only gradient is the seam. |
| Tracked all-caps eyebrow above every heading | None | Kept. Breadcrumb is sentence case and sits above the title as navigation, not decoration. |
| Meta strings joined with middle dots; "WORD — fragment" labels; arrows on links | First plan used a middle dot between meta items | Changed: meta items are separate words with spacing; no arrows on links. |
| Monospace for small data labels | First plan used mono for ids | Changed: ids (E3, T58) are semi-condensed Archivo, bold. Mono only inside prompt blocks, where it is real code and prompt text. |
| Numbered 01 / 02 / 03 markers | Not used except where the content is a sequence (build order, stages, steps), which uses numbers |  Kept. |
| One word of a headline accented | Old Discovery h1 had "Discovery" in a different colour | Dropped. |
| Fade-in on each section | None | Kept. The only motion: the search panel opens, details expand, anchor scroll; all off under `prefers-reduced-motion`. |
| Identical type on every space | Possible | Kept on purpose: one system. Discovery changes ground and accent only. |

Result of the review: no card grid as the main device, no hairline broadsheet look, no mono labels, no dots-joined meta. The one loud element is the seam.

## Build notes
- `shared/site.css`: tokens, base, shell, band and seam, bar, tree, breadcrumb, on-this-page, chips, rows, figures and pairs, details and prompts, tables, forms and filters, the existing look-development component classes (restyled), Discovery theme, print.
- `shared/sitenav.js`: the bar and search, `ENABLED` flag, `data-space` links, restyled by `site.css` classes (it still injects a small fallback style so a page without `site.css` is usable).
- `tools/site_lib.py`: page shell, nav, breadcrumb, chips, figures, from `shared/site.json`.
