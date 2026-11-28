r"""Content blocks shown in more than one place: the Faces and rigging area page and its blog article, the terrain area
page and its blog articles. One copy of each verdict, table and caption, so nothing is typed twice.
Sources: game repo Production/Design/prompts/face-topology-prompts.md (verdicts, 2026-11-28),
Production/Design/world-map/terrain-pass/README.md and validation-66/report*.md (terrain), engine queue tasks 66 to 75.
Links are site-root-relative; tools/site_lib.py rewrites them per page and adds the lightbox to every image link."""
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E = html.escape
F = "img/faces/tomas/"
T = "img/terrain/"


def full(src):
    f = src[:-5] + "-full.webp"
    return f if (ROOT / f).exists() else src


def fig(src, alt, cap, full_src=None):
    return (f'<figure><a class="im" href="{full_src or full(src)}"><img src="{src}" alt="{E(alt)}" loading="lazy"></a>'
            f"<figcaption>{cap}</figcaption></figure>")


# ---------------------------------------------------------------- faces
FRAMES = [
    ("sheet1-eyes-brows", "Sheet 1: eyes and brows", [("Calm to wide eyes, brows up and down", "keep"), ("Squint with a smile (frame 3)", "redo")], "1 redo"),
    ("sheet2-jaw-mouth", "Sheet 2: jaw and mouth", [("Jaw drop, pucker, lips pressed, O mouth", "keep"), ("Jaw pushed forward (frame 2)", "redo")], "1 redo"),
    ("sheet3-smile-cheeks", "Sheet 3: smile and cheeks", [("Smile, frown, grimace, puff, smirk", "keep"), ("Hollow cheeks (frame 5)", "usable")], "1 usable"),
    ("sheet4-lips-nose-tongue", "Sheet 4: lips, nose, tongue", [("Pout, tongue, small gap", "keep"), ("Nose sneer with brows pulled down (frame 3)", "usable"), ("Upper and lower lip raise (frames 1, 2)", "redo")], "2 redo, 1 usable"),
    ("sheet5-left-side", "Sheet 5: left side of the picture", [("Jaw and mouth slide, snarl", "keep"), ("Left brow (frame 1), left squint (frame 6)", "redo"), ("Half smile side (frame 4)", "check")], "2 redo, 1 to check"),
]
VERDICT = {"keep": ("keep", "verdict"), "usable": ("usable", "verdict"), "redo": ("redo", "verdict"), "check": ("check", "verdict")}


def faces_sources():
    """Source close-up and rig base, side by side."""
    return ('<div class="pair">'
            + fig(F + "closeup-source.webp", "Tomas, approved 4K close-up", "<b>Source close-up.</b> The approved 4K close-up of Tomas, golden-hour light.")
            + fig(F + "rig-base.webp", "Tomas rig base: hair tied back, flat light, grey backdrop", "<b>Rig base.</b> One edit of the close-up: hair tied back, flat studio light, plain grey. Accepted.")
            + "</div>")


def faces_sheets(chip):
    """Each sheet: as generated (Gemini original, 2528 by 1696) beside the harness-normalised sheet, then the verdicts."""
    rows = []
    for key, name, vs, tot in FRAMES:
        v = "".join(f'<li><span>{E(t)}</span>{chip(*VERDICT[c])}</li>' for t, c in vs)
        rows.append(
            f'<div class="sheetset" id="{key}"><h3>{E(name)} <small>{E(tot)}</small></h3><div class="pair">'
            + fig(F + key + "-original.webp", f"{name}, as generated", "As generated: the Gemini original, 2528 by 1696.", F + key + "-original-full.webp")
            + fig(F + key + ".webp", f"{name}, normalised", "Normalised by the harness: 768 px frames, base grey, matched scale and skin.")
            + f'</div><ul class="verdict">{v}</ul></div>')
    return "".join(rows)


def faces_winks():
    return ('<div class="pair">'
            + fig(F + "wink-left.webp", "Tomas winking, left side of the picture", "<b>Wink, left side of the picture.</b> Single edit of the close-up.")
            + fig(F + "wink-right.webp", "Tomas winking, right side of the picture", "<b>Wink, right side of the picture.</b> Single edit of the close-up.")
            + '</div><p class="small">Winks were made as single edits for Tomas, Ines and the King, because on the B sheets frames 4 and 5 closed the same eye (Iris verdicts on the v2 sheets; confirmed on Ines). No written verdict on these two frames in the repo yet.</p>')


HARNESS_TABLE = '''<div class="tablewrap"><table class="t"><tr><th>Sheet</th><th>Backdrop distance from base</th><th>Verdict before</th></tr>
<tr><td>1</td><td>5 to 7</td><td>Within limit</td></tr><tr><td>2</td><td>83 to 85</td><td>Pale backdrop, smaller face</td></tr>
<tr><td>3</td><td>61 to 64</td><td>Backdrop and skin drift (skin up to 25)</td></tr><tr><td>4</td><td>31 to 33</td><td>Backdrop drift</td></tr><tr><td>5</td><td>42 to 44</td><td>Backdrop drift</td></tr></table></div>
<p class="small">Limits: backdrop 25, skin 14, face width 25 to 62 percent of the frame. Colour distance is CIE Lab, so 25 is clearly visible.</p>'''


def harness_figs():
    return ('<div class="pair">' + fig(F + "harness-before-after.webp", "Harness before and after", "Before and after on one sheet")
            + fig(F + "backdrop-drift.webp", "Backdrop drift between sheets", "Backdrop drift between sheets, before normalising") + "</div>")


# ---------------------------------------------------------------- terrain
def terrain_design():
    """Steven's hand sketches and the design the terrain follows: first on the terrain page and article (Steven, 2026-11-28)."""
    sk = "".join(fig(s, a, c) for s, a, c in [
        ("discovery/img/sketch-village.webp", "Steven's hand sketch of the village layout", "<b>Village layout</b>, Steven's hand sketch: the layout of record (2026-10-28)."),
        ("discovery/img/sketch-beach.webp", "Steven's hand sketch of the Episode 01 beach, mirrored", "<b>Episode 01 beach</b>, Steven's sketch, mirrored, facing south (2026-11-02)."),
        ("discovery/img/sketch-area.webp", "Episode 01 area map, sketch v1", "<b>Episode 01 area map</b>, sketch v1, drawn from Steven's village and beach sketches and the canon art.")])
    ds = "".join(fig(s, a, c) for s, a, c in [
        (T + "blueprint-v5.webp", "Design blueprint v5 of the island", "<b>Design blueprint v5</b>: the layout the terrain follows, castle on the north-east cliff edge (2026-11-26)."),
        (T + "aerial-v1.webp", "Aerial concept v1 of the whole island", "<b>Aerial concept v1</b> of the whole world (GPT Image 2, 2026-11-26).")])
    return (f'<h3 class="gh">Steven\'s sketches and the area map</h3><div class="gal">{sk}</div>'
            f'<h3 class="gh">Design: blueprint and aerial concept</h3><div class="gal">{ds}</div>'
            '<p class="small">The sketches set the coast, castle and river; the blueprint is the design source; generated map concepts are reference, never height data.</p>')


TERRAIN_HISTORY = '''<div class="tablewrap"><table class="t"><tr><th>Version</th><th>Date</th><th>Independent validation (task 66)</th><th>Main change</th></tr>
<tr><td>v1 to v5.2</td><td>26 Nov</td><td>FAIL each time</td><td>Waterfall lip blocked, SW river in a cut slot, pools in hollows, castle a drum, NE river and lake level wrong.</td></tr>
<tr><td>v5.3</td><td>26 Nov</td><td>FAIL</td><td>Real terrain detail pasted onto the castle headland and SW face. Lake at its spill 43.773 m.</td></tr>
<tr><td>v5.4</td><td>27 Nov</td><td>FAIL (3 issues)</td><td>Castle without full-height cliff, bridge at (701,428), SW paste withdrawn. Failed: pool lowered inside a box (2.48 m step), crag a perfect cylinder, a 2.18 m hole in the NE river.</td></tr>
<tr><td>v5.5</td><td>27 Nov</td><td>Checks run, no written verdict yet (no report-v5.5.md)</td><td>One pool level at 9.294 m, varied crag (72 to 112 m radius), NE river rebuilt from the ground, bridge ramps. Final scripted pass, frozen.</td></tr></table></div>'''

TERRAIN_V55 = '''<div class="tablewrap"><table class="t"><tr><th>Check</th><th>v5.5 measured</th></tr>
<tr><td>Tile seams, height, water, vegetation, masks</td><td>0 mismatched texels</td></tr>
<tr><td>Height tiles against EXR</td><td>max 0.008 m</td></tr>
<tr><td>Lake</td><td>31.2 ha at 43.78 m, spill 43.77 m, 0 rim cells below the surface</td></tr>
<tr><td>Water steps over 0.5 m</td><td>68 whole map (v5.4: 18 on the NE river alone)</td></tr>
<tr><td>Water over a lower dry bank by more than 0.3 m</td><td>412 cells, 180 over 1 m, mostly at the lake outlet to the waterfall (423,676)</td></tr>
<tr><td>Dry land below 0 m</td><td>12 cells</td></tr>
<tr><td>Trees on routes, in water, over 40 degrees</td><td>0</td></tr>
<tr><td>Castle road</td><td>12.0 percent max</td></tr></table></div>
<p class="small">Open from validation: water standing above a lower bank at the lake outlet (31.5 m worst), the south-west face still the v5.2 combed face.</p>'''

VIEWS = [("view-castle-cliff-from-sea", "Castle from the sea. Judge: does the headland read as coast or as a drum?"),
         ("view-castle-from-ne-coast", "Castle from the north-east coast"),
         ("view-castle-road-from-village", "Castle road from the village"),
         ("view-waterfall", "Waterfall and pool"),
         ("view-waterfall-from-sw", "Waterfall from the south-west"),
         ("view-sw-river", "South-west river. Judge: the cut slot is gone?"),
         ("view-mesa-from-south", "Mesa from the south"),
         ("view-village-from-south", "Village from the south"),
         ("view-west-tarns", "West tarns"),
         ("view-badland-gullies", "Badland gullies"),
         ("view-world-from-south", "Whole island from the south")]
MAPS = [("hillshade-before", "Hillshade before the v5.5 pass"), ("hillshade-after", "Hillshade after: castle crag varied, pool one level"),
        ("paths-overview", "Routes and streams over hillshade"), ("splat-world", "Ground materials, whole map"),
        ("splat-episode01-km", "Ground materials, Episode 01 kilometre"), ("vegetation-world", "Tree and cover density, whole map"),
        ("vegetation-episode01-km", "Cover density, Episode 01 kilometre"), ("masks-strip", "Masks: curvature, cavity, sun, wetness")]
CRAG = [("v55-castle-change", "Castle crag, v5.4 against v5.5"), ("v55-castle-view-n", "Castle from the north, v5.5 validation render"),
        ("v55-castle-view-ne", "Castle from the north-east, v5.5 validation render")]


def gal(items):
    return '<div class="gal">' + "".join(fig(T + k + ".webp", c, c) for k, c in items) + "</div>"
