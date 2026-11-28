#!/usr/bin/env python3
r"""Builds areas/index.html, areas/faces.html and areas/terrain.html from shared/areas.json and the game repo,
inside the shared shell (tools/site_lib.py, styles in shared/site.css). Links are written site-root-relative.
  python tools/build_areas.py [path-to-game-repo]
Every image is a link that opens the full-size file in a new window (class "im")."""
import html, json, os, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lib  # noqa: E402
import blocks as B  # noqa: E402  shared with the blog articles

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
    if not (ROOT / full).exists():
        full = src  # no larger twin: open the file itself
    return (f'<a class="{cls}" href="{full}" target="_blank" rel="noopener" title="Open full size in a new window">'
            f'<img src="{src}" alt="{E(alt)}" loading="lazy"></a>')


def fig(src, alt, cap, full=None):
    return f"<figure>{im(src, alt, full)}<figcaption>{cap}</figcaption></figure>"


def pre(title, text):
    return f'<details class="pr"><summary>{E(title)}</summary><pre>{E(text)}</pre></details>'


WORDS = {"In progress": ("progress", "result"), "Frozen": ("frozen", "work"), "Queued": ("queued", "work"),
         "Open": ("open", "work"), "Done": ("done", "work"), "Next": ("next", "work"), "Parked": ("parked", "result"),
         "Archive": ("archived", "result"), "Keep": ("keep", "verdict"), "Usable": ("usable", "verdict"),
         "Redo": ("redo", "verdict"), "Check": ("check", "verdict")}
PATHS = {"": "areas/index.html", "faces": "areas/faces.html", "world": "areas/terrain.html"}


def page(title, cur, crumbs, body, otp, desc):
    """Render through the shared shell. title, crumbs and otp come from shared/site.json and the headings now."""
    body = re.sub(r"^\s*<h1>.*?</h1>\s*", "", body, flags=re.S)
    body = re.sub(r'<span class="chip [a-z]+">([^<]+)</span>', lambda m: site_lib.chip(WORDS[m.group(1)][0], WORDS[m.group(1)][1]), body)
    return site_lib.render(PATHS[cur], body, do_lift=True)


# ---------------------------------------------------------------- index
def build_index():
    groups = []
    for g in D["groups"]:
        rows = []
        for a in D["areas"]:
            if a["group"] != g["id"]:
                continue
            name = f'<a href="{a["page"]}">{E(a["name"])}</a>' if a.get("page") else E(a["name"])
            tag = (' <span class="small">Full page</span>' if a.get("page") else "") + (" " + site_lib.chip(a["state"]) if a.get("state") else "")
            rows.append(f'<li class="area{" has-page" if a.get("page") else ""}" id="{a["anchor"]}"><div><h3>{name}{tag}</h3>'
                        f'<p>{a["summary"]}</p></div>{a["facts_html"]}</li>')
        groups.append(f'<section id="g-{g["id"]}"><h2>{E(g["name"])}</h2><p class="small">{E(g["blurb"])}</p><ul class="areas">{"".join(rows)}</ul></section>')
    studies = "".join(f'<li><a href="{s["href"]}"><b>{E(s["name"])}</b><span>{E(s["scope"])}</span></a></li>' for s in D["studies"])
    news = "".join(f'<li><time>{E(n["date"])}</time><a href="{n["href"]}">{E(n["text"])}</a></li>' for n in D["news"])
    body = f'''<p class="lede">Every area of making the game, who builds it, who judges it, where it stands, and its next experiment. The target is fully photoreal AAA PBR characters and environments with a stylised post-process, PC first, scaled by Unity down to mobile.</p>
<section id="studies"><h2>Studies to review</h2><ul class="routes">{studies}</ul></section>
{"".join(groups)}
<section id="news"><h2>Recent changes</h2><ul class="news">{news}</ul></section>
<section id="how"><h2>How this section is organised</h2><p>Areas are grouped by what a person would look for: look, characters, worlds, play, production. An area gets its own page when it has images or evidence worth showing; the page uses the same order: status, how the work runs, images to review, prompts, parked work, open items. Experiments (E1 to E9) and their states are on <a data-space="dev" data-hash="#experiments">Development</a>.</p><p class="small">Structure borrowed from the Unreal Engine documentation: a landing page of grouped categories with a left tree.</p></section>'''
    return page("Game dev areas", "", "", body, [], "")


# ---------------------------------------------------------------- faces (frames and verdicts: tools/blocks.py)


def build_faces():
    img = "img/faces/tomas/"
    steps = '''<ol class="stages">
<li class="done"><b>Close-up</b>Approved 4K close-up of Tomas.<span class="chip proven">Done</span></li>
<li class="done"><b>Rig base</b>Edit: hair tied back, flat studio light, grey backdrop.<span class="chip proven">Done</span></li>
<li class="done"><b>Five sheets</b>Six frames each, 30 expressions, one rig base attached.<span class="chip proven">Done</span></li>
<li class="done"><b>Harness</b>Measure drift, normalise backdrop, scale, skin.<span class="chip proven">Done</span></li>
<li class="run"><b>Redo edits</b>Single-frame edits for the 6 redo frames, side check.<span class="chip test">Next</span></li>
<li class="run"><b>Judge</b>Iris judge pass on the whole set.<span class="chip test">Next</span></li>
<li class="parked"><b>Blend shapes</b>ARKit 52 on the clay head.<span class="chip parked">Parked</span></li></ol>'''
    body = f'''<h1>Faces and rigging</h1>
<p class="lede">Can one image generator give us a rig-ready face set, consistent enough to model from? Tomas is the full pipeline test. Ines and the King are archived as learnings. Blend shapes are parked.</p>
<section id="test"><h2>The test: Tomas</h2>
<p><span class="chip test">In progress</span> 30 expression frames in five sheets: 21 keep, 2 usable, 6 redo, 1 to check. The set is consistent in backdrop, scale and skin tone since the harness. Expressions still need the judge pass.</p>
{steps}
{B.faces_sources()}</section>
<section id="pipeline"><h2>Pipeline and learnings</h2><ul class="l">
<li><b>Attach one face image only.</b> The rig base. More images make the generator blend them.</li>
<li><b>Edit mode keeps the face.</b> Edits preserve the source almost pixel for pixel. Sheets only imitate it and drift in backdrop, light, skin and face length.</li>
<li><b>Name sides by the side of the picture.</b> The generator tends to close the left eye of the picture. Say the iris stays clearly visible on the open eye, or mirror the result.</li>
<li><b>Rig base:</b> neutral expression, hair tied back (forehead, brows, ears visible), flat shadow-free light, mid-grey backdrop, neutral white balance. Professional capture rigs do the same: ICT FlashMob uses six diffused flashes around the face, Digital Emily flat cross-polarised light.</li>
<li><b>Sheet design:</b> six square frames, three columns by two rows, margin above the hair, labels in a separate black strip. Symmetric poses on sheets 1 to 4; left-side poses on sheet 5, right side by mirroring.</li>
<li><b>Skin noise:</b> ask for "no added noise, no marks"; do not ask for pores or wrinkles. The King v3 sheet came back noisy because of that wording.</li></ul></section>
<section id="gallery"><h2>Sheets to review</h2><p class="small">Each sheet as generated beside the same sheet normalised by the harness, with the verdict per frame. Click any image to open it large; arrow keys step through them.</p>{B.faces_sheets(site_lib.chip)}<h3 class="gh" id="winks">Winks</h3>{B.faces_winks()}</section>
<section id="harness"><h2>Consistency harness</h2><p>Sheets drift between runs. <code>Production/Tools/face_sheet_harness.py</code> splits a sheet, measures each frame against the rig base, re-frames every face to the same scale and position, replaces the backdrop with the base grey and matches skin tone. It fails closed: no face found means FAIL.</p>
{B.harness_figs()}{B.HARNESS_TABLE}
<p class="note"><b>What it cannot do</b>It does not judge the expression or the likeness. The neck is cut where the generated frame ended and a small blue fringe can remain near an ear. The landmark check is blocked: the MediaPipe model returned 403 on the cloud and on the PC.</p></section>
<section id="prompts"><h2>Prompts</h2>
{pre("Rig base edit (attach the close-up alone)", RIG)}{pre("Sheet header H (sheets 2 to 5)", H)}{pre("Sheet footer F", F)}{pre("Sheet 2 poses", S2_5[0])}{pre("Sheet 3 poses", S2_5[1])}{pre("Sheet 4 poses", S2_5[2])}{pre("Sheet 5 poses (left side of the picture)", S2_5[3])}{pre("Wink, left side of the picture", WL)}{pre("Wink, right side of the picture", WR)}
<p class="small">Source: Production/Design/prompts/face-topology-prompts.md in the game repo.</p></section>
<section id="archive"><h2>Archive: Ines and the King</h2><div class="arch"><p><span class="chip archive">Archive</span> Not carried forward. Kept for what they taught.</p><ul class="l">
<li>Winks and brows worked as single edits for both; the sheet route did not.</li>
<li>The King has no hat on the rig base. His rig base still needs the backdrop fix.</li>
<li>Ines rig base needs the backdrop fix too. Both would be re-run only if Tomas passes.</li></ul></div></section>
<section id="parked"><h2>Parked</h2><ul class="l"><li><b>ARKit 52 blend shapes.</b> Spec in the engine repo: <code>docs/skills/clay-face-topology.md</code>. Open decision: neutral mouth parted or closed.</li><li><b>3D face fitting pilot.</b> Fit a face model to the sheets once the redo frames are in.</li></ul></section>
<section id="open"><h2>Open items</h2><ol class="l"><li>Run the six redo edits and the half-smile side check.</li><li>Iris judge pass on all 30 frames.</li><li>Best-of-N variance test: how many tries to get a keep.</li><li>Engine step for the harness, so this is not manual.</li><li>Another source for a landmark model.</li></ol><p class="small">The story so far, as articles: <a href="blog/face-calisthenics-tomas.html">face calisthenics on Tomas</a>, <a href="blog/rig-base-face-capture-lighting.html">the rig base and face-capture lighting</a>, <a href="blog/face-sheet-consistency-harness.html">the consistency harness</a>.</p></section>'''
    return page("Faces and rigging", "faces", " / Faces and rigging", body, [("test", "The test"), ("pipeline", "Learnings"), ("gallery", "Sheets to review"), ("harness", "Harness"), ("prompts", "Prompts"), ("archive", "Archive"), ("parked", "Parked"), ("open", "Open items")], "Tomas full facial pipeline test")


# ---------------------------------------------------------------- terrain
def build_terrain():
    views, maps, val = B.gal(B.VIEWS), B.gal(B.MAPS), B.gal(B.CRAG)
    hist, v55 = B.TERRAIN_HISTORY, B.TERRAIN_V55
    body = f'''<h1>Level and world: terrain</h1>
<p class="lede">The 8 by 8 km island terrain. The scripted pass is frozen at v5.5 and imported into Unity. What is left is looking at it, then fixing the south-west face and the textures.</p>
<section id="design"><h2>Sketches and design</h2><p>Where the island comes from: Steven's hand sketches first, then the design blueprint the terrain follows and the aerial concept.</p>{B.terrain_design()}</section>
<section id="status"><h2>Where it stands</h2>
<p><span class="chip proven">Frozen</span> v5.5 is the final scripted terrain pass (27 November). Unity import works: 64 tiles with identical edges, splat weights sum to 1.</p>
<table class="t"><tr><th>Item</th><th>State</th></tr>
<tr><td>Terrain v5.5</td><td>Frozen. Chain inputs (264 MB) stay on the PC, not in git.</td></tr>
<tr><td>Unity import (task 74)</td><td>Done in the work repo. Terrain Tools erosion runs but does not fix the south-west face, so the v5.5 heights are used.</td></tr>
<tr><td>Fly-through, player build, Git LFS (task 75)</td><td><span class="chip test">Queued</span> Aerial mp4 30 to 40 s, a free-fly Windows build, LFS for terrain assets.</td></tr>
<tr><td>Gaea A/B (task 69)</td><td>Optional. Free edition caps at 1024 and is non-commercial; Indie licence is $99, Steven's call.</td></tr>
<tr><td>Ground materials (task 70)</td><td>On hold. Textures to come from image tools later; spend needs Steven.</td></tr>
<tr><td>South-west valley face</td><td><span class="chip warn">Open</span> Needs 2 m lidar or Gaea. The v5.2 combed face stands.</td></tr></table>
<p class="note needs-steven"><b>Waiting on Steven</b>Look score on the Unity import, spend approval for any paid generation, and a choice on Gaea Indie versus lidar for the south-west face.</p></section>
<section id="review"><h2>For human review</h2><p>These are the images to judge. Click any image to open it large; arrow keys step through them. The previews are rendered in Blender from the v5.5 export; the Unity fly-through (task 75) replaces them.</p>
<h3 class="gh">Views</h3>{views}
<h3 class="gh">Maps and masks</h3>{maps}
<h3 class="gh">Castle crag, v5.4 against v5.5</h3>{val}</section>
<section id="validation"><h2>Validation history</h2><p>A separate agent that did not build the terrain checks every version on the exported EXR and tiles, with its own measurements.</p>{hist}<h3>v5.5 checks</h3>{v55}</section>
<section id="next"><h2>Next</h2><ol class="l"><li>Task 75: fly-through mp4, player build, LFS. Steven watches it and scores Look.</li><li>Decide the south-west face: lidar, Gaea Indie or keep.</li><li>Ground materials once spend is approved.</li><li>Streamed 1 km tile for Episode 01 (engine epic E7).</li></ol>
<p class="small">Source: Production/Design/world-map/terrain-pass/README.md and validation-66 in the game repo; queue tasks 66 to 75 in the engine repo. The story so far, as articles: <a href="blog/terrain-from-real-elevation-data.html">real elevation data</a>, <a href="blog/terrain-pass-validations-unity.html">the terrain pass, its validations and the Unity import</a>, <a href="blog/gaea-ab-test.html">Gaea A/B</a>.</p></section>'''
    return page("Level and world: terrain", "world", " / Level and world: terrain", body, [("status", "Where it stands"), ("review", "For human review"), ("validation", "Validation history"), ("reference", "Design reference"), ("next", "Next")], "Terrain work in progress and review images")


(ROOT / "areas").mkdir(exist_ok=True)
for name, fn in [("index", build_index), ("faces", build_faces), ("terrain", build_terrain)]:
    (ROOT / "areas" / f"{name}.html").write_text(fn(), encoding="utf-8")
    print("wrote areas/%s.html" % name)
