#!/usr/bin/env python3
r"""Writes engine/characters.html through tools/site_lib.py as one table: rows are the stages of the character
pipeline, columns the characters (run 2, Steven 2026-11-28). Each stage row carries "what worked" and "learnings"
(ROWS below, from the old page, the prompt files and the queue). Styles: shared/site.css (.ctab). History:
Builds the "Characters" section of engine.html (look development) and writes it between
<!--characters:start--> and <!--characters:end--> markers.

Prompts are read from the game repo's prompt files (never copied by hand):
  python tools/build_engine_characters.py [path-to-game-repo]
Game repo path: argument, KINDLING_GAME env var, or ../KindlingDiscovery.
Images: img/characters/<character>-<step>.webp (thumb) and -full.webp (opens in a new window).
A missing image shows a "Generate" placeholder."""
import html, json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KINDLING_GAME", ROOT.parent / "KindlingDiscovery"))
PR = GAME / "Production" / "Prompts"

STEPS = [("concept", "Concept art"), ("plate", "Character plate"), ("intro", "Photoreal intro"), ("poster", "Poster"), ("closeup", "4K close-up"), ("turntable", "Turntable (PBR)"), ("clay", "Turntable (clay)"), ("rigbase", "Rig base")]
CHARS = [("tomas", "Tomas", "The hero"), ("ines", "Ines", "His twin sister"), ("king", "The King", "Episode 1 boss"), ("tally", "Tally", "The Charge-walker companion")]
CHARS_N = [(c[0], c[1]) for c in CHARS]
NOTE = {
    ("ines", "concept"): "Prompt not recorded in the repo.",
}


def read(name):
    return (PR / name).read_text(encoding="utf-8")


def line(text, prefix):
    for ln in text.splitlines():
        if ln.startswith(prefix):
            return ln[len(prefix):].strip()
    raise KeyError(prefix)


def section(text, heading_start, stop="\n## "):
    i = text.index(heading_start)
    j = text.find(stop, i + 5)
    return text[i:j if j != -1 else None]


def edit_block(sec):
    m = re.search(r"^(EDIT[^\n]*\n?.*?)(?=\n\n|\n## |\Z)", sec, re.S | re.M)
    return m.group(1).strip() if m else sec.strip()


plates = read("character-plates-prompt-pack.md")
closeup = read("closeup-prompts.md")
def cline(prefix):
    for ln in closeup.splitlines():
        if ln.startswith(prefix):
            return ln.split("): ", 1)[1].strip() if ")" in prefix or "(" in ln.split(":")[0] else ln[len(prefix):].strip()
    raise KeyError(prefix)
intro = read("character-intro-prompts.md")
poster = read("live-action-poster-prompts.md")
hero = read("hero-plate-prompt-pack.md")
turn = read("turntable-prompts.md")
TURN = line(turn, "TURNTABLE v4 (standard; Steven approved the King result 2026-11-27, \"good\"; inputs: poster, then 4K close-up; Nano Banana):")
CLAY = line(turn, "CLAY (attach the chosen PBR turntable; edit, not a new image):")

TAIL = line(plates, "TAIL:")
APOSE = line(plates, "APOSE:")
FRAME = line(intro, "COMMON FRAME:")

# --- common prompts, one per step -----------------------------------------------------
a2 = line(hero, "A2:")
concept_common = ("Cinematic portrait, original character concept art, painterly, in the style of the canon style master (ConceptTomas). "
                  + re.search(r"(Large-format cinema camera look.*)$", a2).group(1)
                  + " Rule: Ora light is green (lantern, Tally, the King's gadget); ordinary fire and village window light stay amber.")
tomas_clean = line(poster, "TOMAS:") if False else None
clean = poster[poster.index("## REALISM-FIRST CLEAN SET"):]
tomas_poster = line(clean, "TOMAS:")
poster_open = tomas_poster.split(". ")[0] + "."
poster_close = re.search(r"(Natural soft light, soft shadows.*)$", tomas_poster).group(1)
_ct = next(ln for ln in closeup.splitlines() if ln.startswith("TOMAS:")).split(":", 1)[1].strip()
COMMON = {
    "concept": concept_common,
    "plate": "APOSE: " + APOSE + "\n\nTAIL: " + TAIL,
    "intro": FRAME,
    "poster": poster_open + " [character and scene] " + poster_close,
    "turntable": "Attach the poster (body) and the 4K close-up (face). " + TURN,
    "clay": "Edit of the chosen PBR turntable. " + CLAY,
    "closeup": "Using the [character] in the reference image, create a tight, full-frame close-up of the head and shoulders, shot like a live-action feature film still. [Same character: face, hair, costume.] Calm, focused expression, eyes locked on the camera, eyes in the upper third, sharp with clear catchlights. Real skin: pores, freckles, natural uneven tone. Low golden sun as a warm rim light, soft cool fill. Background softly out of focus. Large-format cinema lens, shallow depth of field, fine film grain, true-to-life colour, no beauty retouching look. (Ines and the King also attach the Tomas close-up as a second reference: same look, framing, lens, lighting and grade.) The 4K file is then a local upscale, with no prompt.",
}

# --- per character --------------------------------------------------------------------
def p_plate(key):
    t = line(plates, key + ":") if key != "INES" else re.search(r"^INES \([^)]*\): (.*)$", plates, re.M).group(1)
    return t.replace("[APOSE]", APOSE).replace("+ TAIL", TAIL).strip(), t.replace("[APOSE]", "").replace("+ TAIL", "").replace("  ", " ").replace("Same for", "Model sheet for").strip()


def p_intro(key):
    t = line(intro, key + ":")
    return t.replace("[COMMON FRAME, machine: head and chest fill the left half]", FRAME).replace("[COMMON FRAME]", FRAME), re.sub(r"^\[[^\]]*\]\s*", "", t)


P = {}
lines_tomas_edit = edit_block(section(hero, "## Hero key art: lantern turns green"))
P[("tomas", "concept")] = (a2 + "\n\nThen, edit round: " + lines_tomas_edit, a2)
m11 = edit_block(section(hero, "## King round 11"))
P[("king", "concept")] = ("(Final of eleven rounds; base is the previous round's image.)\n" + m11, m11)
t5 = edit_block(section(hero, "## Tally round 5, simplified"))
P[("tally", "concept")] = (t5 + "\n(The canon image has no ears.)", t5)
for ch, key in (("tomas", "HERO"), ("ines", "INES"), ("king", "KING"), ("tally", "TALLY")):
    nk = {"tomas": "TOMAS", "ines": "INES", "king": "THE KING", "tally": "TALLY"}[ch]
    P[(ch, "plate")] = p_plate(key)
    if ch != "tomas":
        base = p_plate("HERO")[0]
        P[(ch, "plate")] = ("Base sheet prompt (written for Tomas):\n" + base + "\n\nAdapt it for this character:\n" + P[(ch, "plate")][0], P[(ch, "plate")][1])
    P[(ch, "intro")] = p_intro(nk)
    ck = {"tomas": "TOMAS", "ines": "INES", "king": "KING", "tally": "TALLY"}[ch]
    ct = next(ln for ln in closeup.splitlines() if ln.startswith(ck + " ") or ln.startswith(ck + ":"))
    ct = ct.split("): ", 1)[1] if "): " in ct.split(":")[0] + "):" and ct.startswith(ck + " (") else ct.split(":", 1)[1]
    ct = ct.strip()
    P[(ch, "closeup")] = (ct, ct)
    tk = {"tomas": "TOMAS", "ines": "INES", "king": "KING", "tally": "TALLY"}[ch]
    tx = next(ln for ln in turn.splitlines() if ln.startswith("- " + tk + ":")).split(":", 1)[1].strip()
    P[(ch, "turntable")] = ("TURNTABLE: " + TURN + "\n\n" + tk + ": " + tx, tx)
    P[(ch, "clay")] = (CLAY, CLAY)
    ptxt = line(clean, nk + ":")
    P[(ch, "poster")] = (ptxt, ptxt)


def snip(t, n=150):
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


E = html.escape
from PIL import Image  # noqa: E402  image sizes set each row's frame shape

face = (GAME / "Production" / "Prompts" / "face-topology-prompts.md").read_text(encoding="utf-8")
RIG = face.split("### RIG BASE EDIT", 1)[1].split("\n", 2)[1].strip()
RIGX = {ln[2:].split(":", 1)[0].strip(): ln for ln in face.split("### RIG BASE EDIT", 1)[1].split("\n## ", 1)[0].splitlines() if ln.startswith("- ")}
for ch, k in (("tomas", "Tomas"), ("ines", "Ines"), ("king", "King (Steven 2026-11-28")):
    extra = next((v for kk, v in RIGX.items() if kk.startswith(k.split(" ")[0])), "")
    extra = re.sub(r" \(Steven [0-9-]+: ([^)]*)\)", r" (\1)", extra)  # the decision stays, not its chat trail
    P[(ch, "rigbase")] = ("RIG BASE EDIT (attach the 4K close-up alone):\n" + RIG + ("\n\n" + extra[2:] if extra else ""), RIG)
COMMON["rigbase"] = "Edit of the 4K close-up, attached alone. " + RIG

IMG = {("tomas", "rigbase"): "img/faces/tomas/rig-base.webp"}
for ch in ("ines", "king"):
    IMG[(ch, "rigbase")] = f"img/characters/{ch}-rigbase.webp"

# What worked and learnings per stage, from the old page, the prompt files and the queue (sources in the row).
ROWS = {
    "concept": ("Painterly key art is the style master for every character since 21 November: the hero with the green lantern.",
                "Ora light is green (lantern, Tally, the King's gadget); ordinary fire and village windows stay amber. The King kept his own master image: restyling him toward the hero's key art lost what made him work. His concept took eleven rounds.",
                "Queue decisions 2026-11-21; hero-plate-prompt-pack.md"),
    "plate": ("A model sheet in a strict A-pose, soft even studio light, plain mid-grey background: the reference for mesh and rig. Tally's new head (egg-shaped shell, blank black visor, one green status LED) is canon since 23 November.",
              "Attach the approved sheet and the canon concept; one costume, identical in every view. Tomas, Ines and the King are barefoot.",
              "character-plates-prompt-pack.md"),
    "intro": ("One common frame: 16:9, the face and upper body fill the left half, the world behind in focus, the character caught mid-action.",
              "Image tools garble lettering: generate without text and set the calligraphy in a design tool. The King's intro was refreshed from his 4K headshot on 27 November.",
              "character-intro-prompts.md; game repo git log 2026-11-27"),
    "poster": ("One generation with the photoreal wording built in, then at most one small single-purpose edit.",
               "Stacking passes exaggerates every change (a second pass gave neon green spill and flat haze). Realism comes from light, lens, grain, pose and natural skin, not from grime words. Tally's poster stayed an upscale because the edit route stayed blocked.",
               "live-action-poster-prompts.md; ledger"),
    "closeup": ("Ines and the King also attach the Tomas close-up as a second reference: same look, framing, lens, lighting and grade.",
                "The 4K file is a local upscale, no prompt: 4K by size but soft at 100% zoom, because sources are about 843 by 1264 to 1024 by 1536. Lock identity before resolution. The Tally close-up is written but not generated.",
                "closeup-prompts.md; the queue"),
    "turntable": ("Attach the poster (body) and the 4K close-up (face): the King's v4 was approved and its prompt is the standard.",
                  "Four views are enough. The earlier attach list (plate, intro, close-up) gave a stumpy figure on the King v3.",
                  "turntable-prompts.md"),
    "clay": ("An edit of the chosen turntable: every material replaced with matte grey clay, lit like a sculpture review.",
             "The clay render is the input for 3D mesh generation, new and experimental. Only the King has one so far.",
             "turntable-prompts.md"),
    "rigbase": ("Hair tied back, flat shadow-free studio light, plain mid-grey backdrop, as professional face-capture rigs light a face. Tomas's v1 is accepted.",
                "Ines and the King need one backdrop edit (panels at the top corners); the King's has no hat. Every face sheet attaches the rig base alone: two face images make the King drift.",
                "face-topology-prompts.md (RIG BASE)"),
}


def src_of(ch, st):
    return IMG.get((ch, st), f"img/characters/{ch}-{st}.webp")


def ratio(st):
    """The row's frame shape: the widest image in the row, clamped, so a row of posters stays tall and plates stay wide."""
    rs = [Image.open(ROOT / src_of(ch, st)).size for ch, _, _ in CHARS if (ROOT / src_of(ch, st)).exists()]
    r = max((w / h for w, h in rs), default=0.75)
    r = min(max(r, 0.66), 2.4)
    return f"{r:.3f}"


def cell(ch, st, label, name):
    f = ROOT / src_of(ch, st)
    if f.exists():
        im = f'<a class="im" href="{src_of(ch, st)[:-5]}-full.webp"><img src="{src_of(ch, st)}" alt="{E(name)}, {E(label.lower())}" loading="lazy"></a>'
    else:
        im = '<div class="gen" role="img" aria-label="Not generated yet">Not generated yet</div>'
    if (ch, st) in P:
        full_p, short = P[(ch, st)]
        pr = (f'<details class="pr"><summary><span class="snip">{E(snip(short, 110))}</span><span class="more">Full prompt</span></summary>'
              f'<pre>{E(full_p)}</pre></details>')
    elif st == "rigbase" and ch == "tally":
        pr = '<p class="np">No rig base made for Tally.</p>'
    else:
        pr = f'<p class="np">{E(NOTE.get((ch, st), "Prompt not recorded in the repo."))}</p>'
    k4 = '<p class="np">4K file: local upscale, no prompt.</p>' if st in ("poster", "closeup") and f.exists() else ""
    return f'<td class="cell"><p class="who">{E(name)}</p>{im}{pr}{k4}</td>'


head_row = '<tr><th class="stg" scope="col">Stage</th>' + "".join(
    f'<th scope="col" id="c-{ch}">{E(name)}<small>{E(role)}</small></th>' for ch, name, role in CHARS) + "</tr>"
body_rows = []
for st, label in STEPS:
    worked, learn, src = ROWS[st]
    body_rows.append(f'<tr class="note-row" id="s-{st}"><td colspan="5"><div class="sn"><h3>{E(label)}</h3>'
                     f'<p><b>What worked</b>{E(worked)}</p><p><b>Learnings</b>{E(learn)}</p></div></td></tr>')
    cells = "".join(cell(ch, st, label, name) for ch, name, _ in CHARS)
    body_rows.append(f'<tr class="img-row" style="--ar:{ratio(st)}"><th class="stg" scope="row">{E(label)}</th>{cells}</tr>')

common_html = "".join(
    f'<li><details class="pr cp"><summary><b>{E(lab)}</b><span class="snip">{E(snip(COMMON[st], 210))}</span><span class="more">Full prompt</span></summary><pre>{E(COMMON[st])}</pre></details></li>'
    for st, lab in STEPS)

SECTION = f"""<section id="characters">
  <h2>Look development: characters</h2>
  <p class="lede">Every character goes through the same stages, from concept art to a 4K close-up, then a PBR turntable and its clay render (the input for 3D mesh generation, new and experimental) and a rig base for the face. One row per stage, one column per character. Click an image to open it large; arrow keys step through them. Each prompt opens under its image.</p>
  <p class="small">On a phone the table scrolls sideways; the stage stays on the left. Sources for each row: the prompt files in <code>Production/Prompts/</code> in the game repo, the ledger and the queue.</p>
  <div class="ctwrap"><table class="ctab"><thead>{head_row}</thead><tbody>{"".join(body_rows)}</tbody></table></div>
  <h3 class="ch3" id="common">Common prompts</h3>
  <p class="o" id="c-next">Each stage starts from one shared prompt; a character adds only its own description. A new character follows the same rows.</p>
  <ol class="cprompts">{common_html}</ol>
  <div class="todo"><h3 class="ch3">Next to do: sharpen the images</h3>
  <p class="o">The posters and close-ups were generated at about 843 by 1264 to 1024 by 1536 pixels. The 4K files are a local upscale: they are 4K by size but soft at 100% zoom, and cannot invent detail.</p>
  <ol class="nexts">
    <li><b>Make the Tally close-up.</b> The prompt is written and shown above. The poster prompt was blocked earlier, so it avoids the words "robot" and "visor".</li>
    <li><b>Run the quality-pass prompt.</b> Attach each poster or close-up in the image generator and ask for an IMAX-quality, HDR-look re-render that keeps the pose, face and props. Then run the 4K and HDR10 pass on the result. The prompt is in <code>Production/Prompts/closeup-prompts.md</code>.</li>
    <li><b>Test a generative upscaler on one face.</b> Magnific and Topaz can add real detail where the local pass cannot. Compare both against the local pass at 100% on Tomas's close-up. Both are paid, so the spend cap is Steven's to set.</li>
    <li><b>Test a free local upscaler.</b> Real-ESRGAN is the free option. It is not installed in the workspace yet. Same one-face comparison.</li>
    <li><b>Generate larger originals where the tool allows it.</b> More native pixels beat any upscaler. Check the maximum output size in each generator.</li>
    <li><b>Pick one method and write it down as a standard.</b> The winner becomes the 4K step for every character.</li>
  </ol></div>
  <p class="small">The story behind these images: <a href="blog/character-pipeline.html#chain">the character pipeline</a>, <a href="blog/character-pipeline.html#turntable">the turntable and clay step</a>, <a href="blog/faces-rig-base-to-harness.html#rig-base">the rig base</a>.</p>
</section>"""

import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lib  # shared page shell; styles live in shared/site.css
site_lib.write("engine/characters.html", SECTION, do_lift=True, otp=False)
# The same prompts for the blog: shared/prompts-characters.json, image path -> prompt (tools/prompts.py reads it).
PFILE = {"concept": "hero-plate-prompt-pack.md", "plate": "character-plates-prompt-pack.md", "intro": "character-intro-prompts.md",
         "poster": "live-action-poster-prompts.md", "closeup": "closeup-prompts.md", "turntable": "turntable-prompts.md",
         "clay": "turntable-prompts.md", "rigbase": "face-topology-prompts.md"}
_pm = {}
for (ch, st), (full_p, short_p) in sorted(P.items()):
    if (ROOT / src_of(ch, st)).exists():
        att = re.findall(r"\(attach ([^)]*)\)", full_p)
        _pm[src_of(ch, st)] = {"text": full_p, "short": short_p, "attach": att, "source": f"Production/Prompts/{PFILE[st]} ({dict(CHARS_N)[ch]}, {dict(STEPS)[st]})"}
(ROOT / "shared" / "prompts-characters.json").write_text(json.dumps({"_about": "Written by tools/build_engine_characters.py: the prompt behind each character image on the site.", "prompts": _pm}, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
print("wrote engine/characters.html:", sum(1 for c in CHARS for st, _ in STEPS if (c[0], st) in P), "prompts;",
      sum(1 for c in CHARS for st, _ in STEPS if (ROOT / src_of(c[0], st)).exists()), "images")
