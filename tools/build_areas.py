#!/usr/bin/env python3
r"""Builds areas/index.html, areas/faces.html and areas/terrain.html from shared/areas.json and the game repo.
  python tools/build_areas.py [path-to-game-repo]
Every image is a link that opens the full-size file in a new window (class "im")."""
import html, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KINDLING_GAME", ROOT.parent / "KindlingDiscovery"))
E = html.escape
D = json.loads((ROOT / "shared" / "areas.json").read_text(encoding="utf-8"))
PR = (GAME / "Production" / "Design" / "prompts" / "face-topology-prompts.md").read_text(encoding="utf-8")


def pline(start):
    return next(l for l in PR.splitlines() if l.startswith(start))


H = pline("Common header H:").split(': "', 1)[1].rsplit('"', 1)[0]
F = pline("Footer F:").split(': "', 1)[1].rsplit('"', 1)[0]
RIG = PR.split("### RIG BASE EDIT", 1)[1].split("\n", 2)[1].strip()
WL = pline("- WINK, LEFT SIDE OF PICTURE:").split(": ", 1)[1]
WR = pline("- WINK, RIGHT SIDE OF PICTURE:").split(": ", 1)[1]
SHEETS = {n: pline(f"H + \"1 ") for n in ()}
SH = {l.split(" ", 2)[1]: l for l in PR.splitlines() if l.startswith("### SHEET ")}
S2_5 = [l for l in PR.splitlines() if l.startswith('H + "')]


def im(src, alt, full=None, cls="im"):
    full = full or re.sub(r"\.webp$", "-full.webp", src)
    return (f'<a class="{cls}" href="../{full}" target="_blank" rel="noopener" title="Open full size in a new window">'
            f'<img src="../{src}" alt="{E(alt)}" loading="lazy"></a>')


def fig(src, alt, cap, full=None):
    return f"<figure>{im(src, alt, full)}<figcaption>{cap}</figcaption></figure>"


def pre(title, text):
    return f'<details class="pr"><summary>{E(title)}</summary><pre>{E(text)}</pre></details>'


STATUS = {"page": ("Page", "page"), "overview": ("Overview", "overview"), "parked": ("Parked", "parked")}


def tree(cur):
    out = ['<nav class="tree" aria-label="Game dev areas"><a class="home" href="../engine.html">&larr; Engine</a><a class="home" href="index.html">Game dev areas</a>']
    for g in D["groups"]:
        out.append(f'<p class="tg">{E(g["name"])}</p><ul>')
        for a in D["areas"]:
            if a["group"] != g["id"]:
                continue
            href = a["href"] if a["href"].startswith("..") or a["href"].startswith("http") else a["href"]
            cur_attr = ' aria-current="page"' if a["id"] == cur else ""
            out.append(f'<li><a href="{href}"{cur_attr}><i class="dot {a["status"]}"></i>{E(a["name"])}</a></li>')
        out.append("</ul>")
    out.append('<p class="tg">Studies</p><ul>' + "".join(f'<li><a href="{s["href"]}"><i class="dot page"></i>{E(s["name"])}</a></li>' for s in D["studies"]) + "</ul></nav>")
    return "".join(out)


def page(title, cur, crumbs, body, otp, desc):
    on = "".join(f'<a href="#{i}">{E(t)}</a>' for i, t in otp)
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)} | Kindling</title><meta name="description" content="{E(desc)}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,300..800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="../shared/areas.css"></head>
<body><script src="../shared/sitenav.js"></script>
<div class="shell">{tree(cur)}<main id="main-content"><p class="crumbs"><a href="../index.html">Kindling</a> / <a href="../engine.html">Engine</a> / <a href="index.html">Game dev areas</a>{crumbs}</p>
{body}</main><aside class="otp" aria-label="On this page"><b>On this page</b>{on}</aside></div></body></html>'''


# ---------------------------------------------------------------- index
def build_index():
    groups = []
    for g in D["groups"]:
        cards = "".join(
            f'<a class="card {a["status"]}" href="{a["href"]}"><h3>{E(a["name"])}</h3><p>{E(a["scope"])}</p>'
            f'<span><span class="chip {"proven" if a["status"] == "page" else "parked"}">{STATUS[a["status"]][0]}</span></span></a>'
            for a in D["areas"] if a["group"] == g["id"])
        groups.append(f'<div><h2>{E(g["name"])}</h2><p class="small">{E(g["blurb"])}</p><div class="cards">{cards}</div></div>')
    studies = "".join(f'<a class="card page" href="{s["href"]}"><h3>{E(s["name"])}</h3><p>{E(s["scope"])}</p></a>' for s in D["studies"])
    news = "".join(f'<li><time>{E(n["date"])}</time><a href="{n["href"]}">{E(n["text"])}</a></li>' for n in D["news"])
    body = f'''<h1>Game dev areas</h1>
<p class="lede">One page per craft: what it is for, how far along it is, the evidence, the prompts and the images to review. Pages open from the tree on the left.</p>
<div class="legend"><span><i style="background:var(--proven)"></i>Page: full write-up with images</span><span><i style="background:var(--slag-2);opacity:.5"></i>Overview: summary on the Engine page</span><span><i style="border:2px solid var(--parked);background:none"></i>Parked</span></div>
<section id="studies"><h2>Studies in progress</h2><div class="cards">{studies}</div></section>
<section id="areas"><div class="groups">{"".join(groups)}</div></section>
<section id="news"><h2>Recent changes</h2><ul class="news">{news}</ul></section>
<section id="how"><h2>How this section is organised</h2><p>Areas are grouped by what a person would look for: look, characters, worlds, play, production. Each area page uses the same order: status, how the work runs, images to review, prompts, parked work, open items. An area moves from Overview to Page when it has images or evidence worth showing.</p><p class="small">Structure borrowed from the Unreal Engine documentation: a landing page of grouped categories with a left tree.</p></section>'''
    return page("Game dev areas", "", "", body, [("studies", "Studies"), ("areas", "All areas"), ("news", "Recent changes"), ("how", "How it is organised")], "Game dev areas for Kindling Discovery")


# ---------------------------------------------------------------- faces
FRAMES = [
    ("sheet1-eyes-brows", "Sheet 1: eyes and brows", [("Calm to wide eyes, brows up and down", "keep"), ("Squint with a smile (frame 3)", "redo")], "1 redo"),
    ("sheet2-jaw-mouth", "Sheet 2: jaw and mouth", [("Jaw drop, pucker, lips pressed, O mouth", "keep"), ("Jaw pushed forward (frame 2)", "redo")], "1 redo"),
    ("sheet3-smile-cheeks", "Sheet 3: smile and cheeks", [("Smile, frown, grimace, puff, smirk", "keep"), ("Hollow cheeks (frame 5)", "usable")], "1 usable"),
    ("sheet4-lips-nose-tongue", "Sheet 4: lips, nose, tongue", [("Pout, tongue, small gap", "keep"), ("Nose sneer with brows pulled down (frame 3)", "usable"), ("Upper and lower lip raise (frames 1, 2)", "redo")], "2 redo, 1 usable"),
    ("sheet5-left-side", "Sheet 5: left side of the picture", [("Jaw and mouth slide, snarl", "keep"), ("Left brow (frame 1), left squint (frame 6)", "redo"), ("Half smile side (frame 4)", "check")], "2 redo, 1 to check"),
]
CHIP = {"keep": ("Keep", "proven"), "usable": ("Usable", "warn"), "redo": ("Redo", "redo"), "check": ("Check", "test")}


def build_faces():
    img = "img/faces/tomas/"
    rows = []
    for key, name, vs, tot in FRAMES:
        v = "".join(f'<li><span>{E(t)}</span><span class="chip {CHIP[c][1]}">{CHIP[c][0]}</span></li>' for t, c in vs)
        rows.append(f'''<div class="sheetrow" id="{key}"><div>{im(img + key + ".webp", name + ", normalised")}
<p class="small">Normalised by the harness. <a href="../{img}{key}-original-full.webp" target="_blank" rel="noopener">Open the sheet as generated</a>.</p></div>
<div><h3>{E(name)}</h3><p class="small">{E(tot)}</p><ul class="verdict">{v}</ul></div></div>''')
    steps = '''<ol class="steps">
<li class="done"><b>Close-up</b>Approved 4K close-up of Tomas.<span class="chip proven">Done</span></li>
<li class="done"><b>Rig base</b>Edit: hair tied back, flat studio light, grey backdrop.<span class="chip proven">Done</span></li>
<li class="done"><b>Five sheets</b>Six frames each, 30 expressions, one rig base attached.<span class="chip proven">Done</span></li>
<li class="done"><b>Harness</b>Measure drift, normalise backdrop, scale, skin.<span class="chip proven">Done</span></li>
<li class="run"><b>Redo edits</b>Single-frame edits for the 6 redo frames, side check.<span class="chip test">Next</span></li>
<li class="run"><b>Judge</b>Iris judge pass on the whole set.<span class="chip test">Next</span></li>
<li class="parked"><b>Blend shapes</b>ARKit 52 on the clay head.<span class="chip parked">Parked</span></li></ol>'''
    harness = f'''<table class="t"><tr><th>Sheet</th><th>Backdrop distance from base</th><th>Verdict before</th></tr>
<tr><td>1</td><td>5 to 7</td><td>Within limit</td></tr><tr><td>2</td><td>83 to 85</td><td>Pale backdrop, smaller face</td></tr>
<tr><td>3</td><td>61 to 64</td><td>Backdrop and skin drift (skin up to 25)</td></tr><tr><td>4</td><td>31 to 33</td><td>Backdrop drift</td></tr><tr><td>5</td><td>42 to 44</td><td>Backdrop drift</td></tr></table>
<p class="small">Limits: backdrop 25, skin 14, face width 25 to 62 percent of the frame. Colour distance is CIE Lab, so 25 is clearly visible.</p>'''
    body = f'''<h1>Faces and rigging</h1>
<p class="lede">Can one image generator give us a rig-ready face set, consistent enough to model from? Tomas is the full pipeline test. Ines and the King are archived as learnings. Blend shapes are parked.</p>
<section id="test"><h2>The test: Tomas</h2>
<p><span class="chip test">In progress</span> 30 expression frames in five sheets: 21 keep, 2 usable, 6 redo, 1 to check. The set is consistent in backdrop, scale and skin tone since the harness. Expressions still need the judge pass.</p>
{steps}
<div class="pair">{fig(img + "closeup-source.webp", "Tomas close-up", "Source close-up")}{fig(img + "rig-base.webp", "Tomas rig base", "Rig base: hair tied back, flat light, grey")}</div></section>
<section id="pipeline"><h2>Pipeline and learnings</h2><ul class="l">
<li><b>Attach one face image only.</b> The rig base. More images make the generator blend them.</li>
<li><b>Edit mode keeps the face.</b> Edits preserve the source almost pixel for pixel. Sheets only imitate it and drift in backdrop, light, skin and face length.</li>
<li><b>Name sides by the side of the picture.</b> The generator tends to close the left eye of the picture. Say the iris stays clearly visible on the open eye, or mirror the result.</li>
<li><b>Rig base:</b> neutral expression, hair tied back (forehead, brows, ears visible), flat shadow-free light, mid-grey backdrop, neutral white balance. Professional capture rigs do the same: ICT FlashMob uses six diffused flashes around the face, Digital Emily flat cross-polarised light.</li>
<li><b>Sheet design:</b> six square frames, three columns by two rows, margin above the hair, labels in a separate black strip. Symmetric poses on sheets 1 to 4; left-side poses on sheet 5, right side by mirroring.</li>
<li><b>Skin noise:</b> ask for "no added noise, no marks"; do not ask for pores or wrinkles. The King v3 sheet came back noisy because of that wording.</li></ul></section>
<section id="gallery"><h2>Sheets to review</h2><p class="small">Click any image to open it large in a new window. Normalised frames are 768 px, taken from the 2528 by 1696 Gemini originals.</p>{"".join(rows)}</section>
<section id="harness"><h2>Consistency harness</h2><p>Sheets drift between runs. <code>Production/Tools/face_sheet_harness.py</code> splits a sheet, measures each frame against the rig base, re-frames every face to the same scale and position, replaces the backdrop with the base grey and matches skin tone. It fails closed: no face found means FAIL.</p>
<div class="pair" style="grid-template-columns:minmax(0,1fr)">{fig(img + "harness-before-after.webp", "Harness before and after", "Before and after on one sheet")}{fig(img + "backdrop-drift.webp", "Backdrop drift between sheets", "Backdrop drift between sheets, before normalising")}</div>{harness}
<p class="note"><b>What it cannot do</b>It does not judge the expression or the likeness. The neck is cut where the generated frame ended and a small blue fringe can remain near an ear. The landmark check is blocked: the MediaPipe model returned 403 on the cloud and on the PC.</p></section>
<section id="prompts"><h2>Prompts</h2>
{pre("Rig base edit (attach the close-up alone)", RIG)}{pre("Sheet header H (sheets 2 to 5)", H)}{pre("Sheet footer F", F)}{pre("Sheet 2 poses", S2_5[0])}{pre("Sheet 3 poses", S2_5[1])}{pre("Sheet 4 poses", S2_5[2])}{pre("Sheet 5 poses (left side of the picture)", S2_5[3])}{pre("Wink, left side of the picture", WL)}{pre("Wink, right side of the picture", WR)}
<p class="small">Source: Production/Design/prompts/face-topology-prompts.md in the game repo.</p></section>
<section id="archive"><h2>Archive: Ines and the King</h2><div class="arch"><p><span class="chip archive">Archive</span> Not carried forward. Kept for what they taught.</p><ul class="l">
<li>Winks and brows worked as single edits for both; the sheet route did not.</li>
<li>The King has no hat on the rig base. His rig base still needs the backdrop fix.</li>
<li>Ines rig base needs the backdrop fix too. Both would be re-run only if Tomas passes.</li></ul></div></section>
<section id="parked"><h2>Parked</h2><ul class="l"><li><b>ARKit 52 blend shapes.</b> Spec in the engine repo: <code>docs/skills/clay-face-topology.md</code>. Open decision: neutral mouth parted or closed.</li><li><b>3D face fitting pilot.</b> Fit a face model to the sheets once the redo frames are in.</li></ul></section>
<section id="open"><h2>Open items</h2><ol class="l"><li>Run the six redo edits and the half-smile side check.</li><li>Iris judge pass on all 30 frames.</li><li>Best-of-N variance test: how many tries to get a keep.</li><li>Engine step for the harness, so this is not manual.</li><li>Another source for a landmark model.</li></ol></section>'''
    return page("Faces and rigging", "faces", " / Faces and rigging", body, [("test", "The test"), ("pipeline", "Learnings"), ("gallery", "Sheets to review"), ("harness", "Harness"), ("prompts", "Prompts"), ("archive", "Archive"), ("parked", "Parked"), ("open", "Open items")], "Tomas full facial pipeline test")


# ---------------------------------------------------------------- terrain
def build_terrain():
    t = "img/terrain/"
    def g(key, cap, alt=None):
        return fig(t + key + ".webp", alt or cap, cap)
    views = "".join(g(k, c) for k, c in [
        ("view-castle-cliff-from-sea", "Castle from the sea. Judge: does the headland read as coast or as a drum?"),
        ("view-castle-from-ne-coast", "Castle from the north-east coast"),
        ("view-castle-road-from-village", "Castle road from the village"),
        ("view-waterfall", "Waterfall and pool"),
        ("view-waterfall-from-sw", "Waterfall from the south-west"),
        ("view-sw-river", "South-west river. Judge: the cut slot is gone?"),
        ("view-mesa-from-south", "Mesa from the south"),
        ("view-village-from-south", "Village from the south"),
        ("view-west-tarns", "West tarns"),
        ("view-badland-gullies", "Badland gullies"),
        ("view-world-from-south", "Whole island from the south")])
    views = f'<div class="gal">{views}</div>'
    maps = "".join(g(k, c) for k, c in [
        ("hillshade-before", "Hillshade before the v5.5 pass"), ("hillshade-after", "Hillshade after: castle crag varied, pool one level"),
        ("paths-overview", "Routes and streams over hillshade"), ("splat-world", "Ground materials, whole map"),
        ("splat-episode01-km", "Ground materials, Episode 01 kilometre"), ("vegetation-world", "Tree and cover density, whole map"),
        ("vegetation-episode01-km", "Cover density, Episode 01 kilometre"), ("masks-strip", "Masks: curvature, cavity, sun, wetness")])
    maps = f'<div class="gal">{maps}</div>'
    val = "".join(g(k, c) for k, c in [
        ("v55-castle-change", "Castle crag, v5.4 against v5.5"), ("v55-castle-view-n", "Castle from the north, v5.5 validation render"),
        ("v55-castle-view-ne", "Castle from the north-east, v5.5 validation render")])
    val = f'<div class="gal">{val}</div>'
    ref = "".join(g(k, c) for k, c in [("blueprint-v5", "Design blueprint v5 (the layout the terrain follows)"), ("aerial-v1", "Aerial concept v1")])
    ref = f'<div class="gal">{ref}</div>'
    hist = '''<table class="t"><tr><th>Version</th><th>Date</th><th>Independent validation (task 66)</th><th>Main change</th></tr>
<tr><td>v1 to v5.2</td><td>26 Nov</td><td>FAIL each time</td><td>Waterfall lip blocked, SW river in a cut slot, pools in hollows, castle a drum, NE river and lake level wrong.</td></tr>
<tr><td>v5.3</td><td>26 Nov</td><td>FAIL</td><td>Real terrain detail pasted onto the castle headland and SW face. Lake at its spill 43.773 m.</td></tr>
<tr><td>v5.4</td><td>27 Nov</td><td>FAIL (3 issues)</td><td>Castle without full-height cliff, bridge at (701,428), SW paste withdrawn. Failed: pool lowered inside a box (2.48 m step), crag a perfect cylinder, a 2.18 m hole in the NE river.</td></tr>
<tr><td>v5.5</td><td>27 Nov</td><td>Checks run, no written verdict yet (no report-v5.5.md)</td><td>One pool level at 9.294 m, varied crag (72 to 112 m radius), NE river rebuilt from the ground, bridge ramps. Final scripted pass, frozen.</td></tr></table>'''
    v55 = '''<table class="t"><tr><th>Check</th><th>v5.5 measured</th></tr>
<tr><td>Tile seams, height, water, vegetation, masks</td><td>0 mismatched texels</td></tr>
<tr><td>Height tiles against EXR</td><td>max 0.008 m</td></tr>
<tr><td>Lake</td><td>31.2 ha at 43.78 m, spill 43.77 m, 0 rim cells below the surface</td></tr>
<tr><td>Water steps over 0.5 m</td><td>68 whole map (v5.4: 18 on the NE river alone)</td></tr>
<tr><td>Water over a lower dry bank by more than 0.3 m</td><td>412 cells, 180 over 1 m, mostly at the lake outlet to the waterfall (423,676)</td></tr>
<tr><td>Dry land below 0 m</td><td>12 cells</td></tr>
<tr><td>Trees on routes, in water, over 40 degrees</td><td>0</td></tr>
<tr><td>Castle road</td><td>12.0 percent max</td></tr></table>
<p class="small">Open from validation: water standing above a lower bank at the lake outlet (31.5 m worst), the south-west face still the v5.2 combed face.</p>'''
    body = f'''<h1>Level and world: terrain</h1>
<p class="lede">The 8 by 8 km island terrain. The scripted pass is frozen at v5.5 and imported into Unity. What is left is looking at it, then fixing the south-west face and the textures.</p>
<section id="status"><h2>Where it stands</h2>
<p><span class="chip proven">Frozen</span> v5.5 is the final scripted terrain pass (27 November). Unity import works: 64 tiles with identical edges, splat weights sum to 1.</p>
<table class="t"><tr><th>Item</th><th>State</th></tr>
<tr><td>Terrain v5.5</td><td>Frozen. Chain inputs (264 MB) stay on the PC, not in git.</td></tr>
<tr><td>Unity import (task 74)</td><td>Done in the work repo. Terrain Tools erosion runs but does not fix the south-west face, so the v5.5 heights are used.</td></tr>
<tr><td>Fly-through, player build, Git LFS (task 75)</td><td><span class="chip test">Queued</span> Aerial mp4 30 to 40 s, a free-fly Windows build, LFS for terrain assets.</td></tr>
<tr><td>Gaea A/B (task 69)</td><td>Optional. Free edition caps at 1024 and is non-commercial; Indie licence is $99, Steven's call.</td></tr>
<tr><td>Ground materials (task 70)</td><td>On hold. Textures to come from image tools later; spend needs Steven.</td></tr>
<tr><td>South-west valley face</td><td><span class="chip warn">Open</span> Needs 2 m lidar or Gaea. The v5.2 combed face stands.</td></tr></table>
<p class="note"><b>Waiting on Steven</b>Look score on the Unity import, spend approval for any paid generation, and a choice on Gaea Indie versus lidar for the south-west face.</p></section>
<section id="review"><h2>For human review</h2><p>These are the images to judge. Click any image to open it large in a new window. The previews are rendered in Blender from the v5.5 export; the Unity fly-through (task 75) replaces them.</p>
<h3 class="gh">Views</h3>{views}
<h3 class="gh">Maps and masks</h3>{maps}
<h3 class="gh">Castle crag, v5.4 against v5.5</h3>{val}</section>
<section id="validation"><h2>Validation history</h2><p>A separate agent that did not build the terrain checks every version on the exported EXR and tiles, with its own measurements.</p>{hist}<h3>v5.5 checks</h3>{v55}</section>
<section id="reference"><h2>Design reference</h2><p class="small">Generated map concepts the layout comes from. The blueprint is the design source; the terrain follows it.</p>{ref}</section>
<section id="next"><h2>Next</h2><ol class="l"><li>Task 75: fly-through mp4, player build, LFS. Steven watches it and scores Look.</li><li>Decide the south-west face: lidar, Gaea Indie or keep.</li><li>Ground materials once spend is approved.</li><li>Streamed 1 km tile for Episode 01 (engine epic E7).</li></ol>
<p class="small">Source: Production/Design/world-map/terrain-pass/README.md and validation-66 in the game repo; queue tasks 66 to 75 in the engine repo.</p></section>'''
    return page("Level and world: terrain", "world", " / Level and world: terrain", body, [("status", "Where it stands"), ("review", "For human review"), ("validation", "Validation history"), ("reference", "Design reference"), ("next", "Next")], "Terrain work in progress and review images")


(ROOT / "areas").mkdir(exist_ok=True)
for name, fn in [("index", build_index), ("faces", build_faces), ("terrain", build_terrain)]:
    (ROOT / "areas" / f"{name}.html").write_text(fn(), encoding="utf-8")
    print("wrote areas/%s.html" % name)
