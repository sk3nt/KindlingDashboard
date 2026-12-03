# Drawing process diagrams for the site

How `tools/build_dev_builds.py` draws, and the rules it follows. Written 2026-12-03 after reading the usual swimlane and CI/CD
guidance and the artifact server's diagram rules. Reuse these for any new process picture.

## Method
1. Start from the reader's question ("why does the merge refuse, and what would fix it?"), not from the system. One figure, one claim; the claim is the caption and the `aria-label`.
2. Swimlanes for who or where, left to right for time. A lane is a place work lives (a repo, a machine), not a persona.
3. Compare options on one grid: the proposed drawing keeps every box in the same place as today's, so the eye finds what moved. Changed things get one signal (orange outline and arrows); unchanged things stay grey.
4. Put evidence on the mark: the number sits next to the arrow it explains, in rust. A legend only for encodings that repeat (outline, dot).
5. Label every arrow with a verb or a quantity, at most four words in the narrow gaps. A label that does not fit means the gap is wrong: widen it or shorten the word.
6. Split rather than squeeze: if a picture needs more than about a dozen boxes, draw an overview and a detail.

## Mechanics (inline SVG, no library)
- One `viewBox` (1200 wide), scaled by CSS; on phones it scrolls sideways at a minimum width, since shrinking it makes 12 px text unreadable.
- Grid: five column centres and four lane centres, fixed box size, so edges are straight lines with integer coordinates. Edges are orthogonal paths with a marker arrowhead (two markers: grey and orange).
- Text 12 to 13.5 px, bold titles, grey sub-lines of at most two lines of 22 characters; edge labels get a white outline (`paint-order: stroke`) so they stay readable over lines.
- Colours come from the site tokens (slate, ember, rust), so contrast matches the page. Colour never carries meaning alone: changed boxes also have a heavier outline.
- Styles are classes in `shared/site.css` (`.dg …`); the SVG has no `<style>` or script.

## Checks
Screenshot at 1400 and 390 px; read every label; check that no label touches a box edge; `tools/check_layout.py` for overflow.
