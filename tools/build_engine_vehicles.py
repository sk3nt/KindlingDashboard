#!/usr/bin/env python3
r"""Writes the Look development page for vehicles (engine/vehicles.html) through tools/site_lib.py.
  python tools/build_engine_vehicles.py [path-to-game-repo]
Every generated vehicle image in the game repo's Production/Vehicles/ is listed, each craft with all its
versions in order, one image per row, each with a caption, the prompt where one exists and a
"Kept" or "Rejected" marker where the file name says so.

Sources, nothing typed twice:
  images    Production/Vehicles/<file>.png -> img/vehicles/<file lower-case>.webp (1100 px box) and -full.webp
            (the original size). Converted once by this script when the webp is missing (Pillow).
  order     the git commit that added each file (game repo git log). No times are shown on the page.
  prompts   Production/Prompts/vehicle-prompts.md as it stood when the image was made: at the commit that
            added the image, or at its parent when that commit also rewrote the prompts (the new prompt is for the
            next image). [DESIGN LANGUAGE], [FOUND SETTING] and [REAL COMMON] are filled in from the same version; a
            faction concept made after the SEAT LINE was written gets the SEAT LINE appended, as the file says.
  captions  the version, from the file name suffix, and what changed, from the prompts file and the commit messages
            (written once, in VERSIONS below).
a913c44e-image.png is skipped: it is byte-identical to HoverQuad_Concept_v4-style3.png."""
import hashlib, html, json, os, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KINDLING_GAME", ROOT.parent / "KindlingDiscovery"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lib as S  # noqa: E402

E = html.escape
SRC = GAME / "Production" / "Vehicles"
PATHS = {p.name: p for p in SRC.rglob("*.png")}
PF = "Production/Prompts/vehicle-prompts.md"
OLD_PF = "Production/Design/prompts/vehicle-prompts.md"  # path before the 2026-11-29 restructure
OLD_DIR = "Production/Ideas/Vehicles/"
TXT = (GAME / PF).read_text(encoding="utf-8")
IMG = ROOT / "img" / "vehicles"
FS = "in a woodland clearing south of the river, the village terraces and the castle cliff far behind"
SKIP = {"HoverQuad_Concept_v4-style3__copy-a913c44e.png": "HoverQuad_Concept_v4-style3.png"}

# (file, version label, prompt key, caption, marker). Marker: "kept" or "rejected", only where the file name says so.
FACTION = [
    ("v-walker", "Ribbon craft", "The Hollow: desert mesa and crater", [
        ("Hollow_RibbonCraft_Concept_v1.png", "Concept v1", "CW-CONCEPT", "The top-row ribbon craft of the five-craft sheet, adapted for heat, sand and hauling: the ribbon widens into a shade canopy over the rider, mesh vents, a wide low stance.", None),
        ("Hollow_RealBatch_v1.png", "Real batch v1", "REAL-HOLLOW", "First of the real batch, written to look as real as the posters. It reads as the crown's flower craft (commit message), so the next prompt attached the five-craft sheet, top row only.", None),
        ("Hollow_RealBatch_v2.png", "Real batch v2", "REAL-HOLLOW-REF", "Made with the five-craft sheet attached, top row only. The seat is sculpted from the same pale metal, no cushion.", None)],
     None),
    ("v-quad", "Crystal craft", "The Deepwood: east forest", [
        ("Deepwood_CrystalCraft_Concept_v1.png", "Concept v1", "QB-CONCEPT", "The second-row crystal craft adapted for close woods: narrower and lower, short crystal points swept back, amber resin-like crystal, bark-brown leather seat.", None),
        ("Deepwood_CrystalCraft_Concept_v2-seat.png", "Concept v2, seat", "QB-CONCEPT", "The makers' seat, the same upright shape on every craft: the rider sits upright rather than lying down. Filed with the next change for all craft: no tools or gear, one flush control panel on one side.", None),
        ("Deepwood_RealBatch_v1.png", "Real batch v1", "REAL-DEEPWOOD", "Real batch: a practical prop shot on location at dawn, hovering over ferns beside a mossy stream.", None)],
     None),
    ("v-glider", "Ring craft", "The Lampwrights: sea cliffs and coves", [
        ("Lampwrights_RingCraft_Concept_v1-too-rusty.png", "Concept v1, too rusty", "GL-CONCEPT", "The centre orbiting-rings craft adapted for rough sea water. Too rusty and old, with too much obvious boat gear attached.", None),
        ("Lampwrights_RingCraft_Concept_v2.png", "Concept v2", "GL-CONCEPT", "Clean and well kept: the sea needs come from the design itself, not from boat gear. Polished pale silver, pearly white, sea-teal glass, no rust.", None),
        ("Lampwrights_RealBatch_v1.png", "Real batch v1", "REAL-LAMPWRIGHTS", "Real batch: a sealed float ring, two rings sweeping over the seat as a spray guard, glass lamp orbs, the ruined lighthouse above.", None),
        ("Lampwrights_RealBatch_v2.png", "Real batch v2, nested hoops", "REAL-LAMPWRIGHTS-v2", "A new full prompt, no reference image: a deep pearl-shell hull with three tilted rings around the seat like an armillary sphere, matte and salt-worn.", None),
        ("Lampwrights_RealBatch_v1b-sharp-seat.png", "Real batch v1b, sharp seat", "EDIT-LAMPWRIGHTS-SEAT", "An edit of v1: the soft, blobby bean-shaped seat becomes a crisp sculpted seat with a tall swept backrest.", None),
        ("Lampwrights_RealBatch_v1c-boat-hull.png", "Real batch v1c, boat hull", "EDIT-LAMPWRIGHTS-BOAT", "An edit of v1b: the round saucer float ring becomes a sleek boat hull with a pointed bow, so it reads as a boat that hovers.", None)],
     "Prompts written, no image yet: EDIT-LAMPWRIGHTS-SEAT2 (v1c with the seat lower in the hull and more sweeping) and REAL-LAMPWRIGHTS-v3 (a sleek craft built to skim fast over water)."),
    ("v-scout", "Flower craft", "The crown: parked at the castle gate", [
        ("Royal_FlowerCraft_Concept_v1.png", "Concept v1", "SB-CONCEPT", "The fourth-row flower craft as the King's craft: petals in the royal colours edged in polished gold, a red velvet seat, parked before the castle gate.", None),
        ("Crown_RealBatch_v1.png", "Real batch v1", "REAL-CROWN", "Real batch: enamel petals with gold veins, hovering low on the flagstones before the castle gate.", None)],
     None),
    ("v-boat", "Stone-shard craft", "The Snowline: mountains and pass", [
        ("Snowline_ShardCraft_Concept_v1-frost.png", "Concept v1, frost", "BT-CONCEPT", "The bottom-row stone-shards craft adapted for cold and wind: the shards close in as a shield around the rider, frost on the stone, seams glowing through ice.", None),
        ("Snowline_RealBatch_v1.png", "Real batch v1", "REAL-SNOWLINE", "Real batch: a low base of dark split stone with separate shards floating in a loose ring around the seat; no frost, no ice.", None),
        ("Snowline_RealBatch_v2.png", "Real batch v2", "REAL-SNOWLINE-v2", "A full rewrite: one boulder-like mass of stone with the seat carved into its top, seven to nine shards floating in an uneven cluster.", None),
        ("Snowline_RealBatch_v2b-sweep-seat.png", "Real batch v2b, sweep seat", "EDIT-SNOWLINE-v2", "An edit of v2 asking for a seat of floating stone shards; it came back as a smooth grey sweeping seat.", None),
        ("Snowline_RealBatch_v3-keep.png", "Real batch v3", "EDIT-SNOWLINE-v2b", "Kept: a rock seat carved from the base (commit message). The same picture as v2b except the seat. The commit names no prompt; shown is the edit filed with v2b (remove the sweeping seat and the screen panel).", "kept")],
     "Prompt written, no image under its name: REAL-SNOWLINE-v3 (a seat of floating shards above the base)."),
]
EXPLORE = [
    ("Explore1_one-rider_3x3.png", "Exploration sheet 1", "EXPLORE-1", "The fresh start: nine different one-rider craft on one sheet. Steven picked five: top left, top middle, middle middle, bottom middle (for royalty) and bottom right, with one rule added: no human body parts make up the vehicle.", None),
    ("Refine1_five-craft.png", "Refine sheet 1", "REFINE-1", "The five picks developed, one row each in front, side and three-quarter view: ribbon, crystal, orbiting rings, the royal flower craft, floating stone shards. Steven then gave each to a faction.", None),
]
EARLY = [
    ("v-hoverquad", "Hover quad", "Zone 1, the first vehicle", [
        ("HoverQuad_Concept_v1-bug-pads-rejected.png", "Concept v1, bug pads", "QB-CONCEPT", "First concept, in Tally's design language on hover pads. Rejected: it looked too much like a bug, and the pads had to become downward-facing jets.", "rejected"),
        ("HoverQuad_Concept_v2-jets-blobby.png", "Concept v2, jets", "QB-CONCEPT", "Downward-facing jets replace the hover pads, a compact body. Closer, but too blobby.", None),
        ("HoverQuad_Concept_v3-atv-jetwheels.png", "Concept v3, ATV with jet wheels", "QB-CONCEPT", "Tauter shells and crisp feature lines. The next call: more like a motorbike, with jets as wheels; the choice made then kept the quad in zone 1 as a four-jet ATV.", None),
        ("HoverQuad_Concept_v4-style3.png", "Concept v4, style v3", "QB-CONCEPT", "Style v3: its own streamlined style with Tally's materials, polished chrome and small Ora jets, shown hovering. Next came alien forms: the craft are alien technology and must not resemble human vehicles.", None)]),
    ("v-hoverbike", "Hover bike", "Zone 2", [
        ("HoverBike_Concept_v1-jetwheels.png", "Concept v1, jet wheels", "SB-CONCEPT", "The motorbike with jets as wheels, moved to zone 2.", None),
        ("HoverBike_Concept_v2-jetwheels-discs.png", "Concept v2, jet-wheel discs", "SB-CONCEPT", "A second image from the same prompt (both filed in one commit): the jet wheels as discs.", None)]),
    ("v-skimmer", "Skimmer", "Alien forms: the hover quad renamed", [
        ("Skimmer_Concept_v1-alien-rejected.png", "Concept v1, alien form", "QB-CONCEPT", "Alien forms (v4): a broad flat arrowhead hull like a polished seed, the rider astride a low ridge. Rejected; the design then started from scratch.", "rejected")]),
]


# ---------------------------------------------------------------- git and prompts
def git(*args):
    try:
        return subprocess.run(["git", "-C", str(GAME), *args], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return ""


_AT = {}


def prompts_at(rev):
    if rev not in _AT:
        _AT[rev] = git("show", f"{rev}:{PF}") or git("show", f"{rev}:{OLD_PF}") or TXT
    return _AT[rev]


def added(name):
    """(commit, 'YYYY-MM-DD HH:MM', touched the prompts file) for the commit that added the image."""
    # History: images were added under Production/Ideas/Vehicles/ before the 2026-11-29 restructure.
    out = git("log", "--diff-filter=A", "--format=%h|%ad", "--date=format:%Y-%m-%d %H:%M", "--", f"{OLD_DIR}{name}").strip().splitlines()
    if not out:
        return None, None, False
    c, d = out[-1].split("|")
    files = git("show", "--name-only", "--format=", c)
    return c, d, (PF in files or OLD_PF in files)


def entry(txt, key):
    """The text of `KEY (optional note): text` in the prompts file, trying OLD-KEY too (renamed later)."""
    for k in (key, "OLD-" + key):
        for line in txt.splitlines():
            if not line.startswith(k):
                continue
            rest = line[len(k):]
            if rest.startswith(" ("):  # skip a balanced parenthesised note
                depth, i = 0, 1
                for i, ch in enumerate(rest[1:], 1):
                    depth += ch == "("
                    depth -= ch == ")"
                    if depth == 0:
                        break
                rest = rest[i + 1:]
            if rest.startswith(": "):
                return rest[2:].strip()
    return None


def plain(t):
    """Prompt text without the chat trail: "(Steven, <date>: "...")" notes go; the instruction itself stays."""
    return re.sub(r'\s*\(Steven(?:, [0-9-]+)?(?:, [^:()"]*)?(?::\s*"[^"]*")?\)', "", t) if t else t


def prompt_for(name, key):
    c, d, touched = added(name)
    rev = (c + "^") if c and touched else (c or "HEAD")
    txt = prompts_at(rev)
    p = entry(txt, key)
    if not p:
        return None, rev, d
    dl, rc, seat = entry(txt, "DESIGN LANGUAGE"), entry(txt, "REAL COMMON"), entry(txt, "SEAT LINE")
    p = p.replace("[DESIGN LANGUAGE]", dl or "[DESIGN LANGUAGE]").replace("[FOUND SETTING]", FS).replace("[REAL COMMON]", rc or "[REAL COMMON]")
    if seat and re.match(r"^(CW|QB|GL|SB|BT)-CONCEPT$", key) and "makers' seat" not in p:
        p += " " + seat
    shown = git("rev-parse", "--short", rev).strip() if c and touched else c
    return plain(p), shown or rev, d


# ---------------------------------------------------------------- images
def ensure(name):
    """img/vehicles/<stem>.webp (fits 1100 px) and -full.webp (original size, at most 2400 px wide)."""
    k = Path(name).stem.lower()
    if not (IMG / f"{k}.webp").exists() or not (IMG / f"{k}-full.webp").exists():
        from PIL import Image
        IMG.mkdir(parents=True, exist_ok=True)
        im = Image.open(PATHS[name]).convert("RGB")
        full = im.copy()
        if full.width > 2400:
            full.thumbnail((2400, 2400), Image.LANCZOS)
        full.save(IMG / f"{k}-full.webp", "WEBP", quality=84, method=5)
        im.thumbnail((1100, 1100), Image.LANCZOS)
        im.save(IMG / f"{k}.webp", "WEBP", quality=80, method=5)
    return k


PM = {}  # site image -> prompt, written to shared/prompts-vehicles.json for the blog (tools/prompts.py)


def version(name, label, key, cap, mark):
    k = ensure(name)
    p, rev, d = prompt_for(name, key)
    if p:
        PM[f"img/vehicles/{k}.webp"] = {"text": p, "attach": re.findall(r"\(attach ([^)]*)\)", p),
                                        "source": f"{PF}, {key}, as the file stood at game repo commit {rev}"}
    chip = ""
    if mark == "kept":
        chip = S.chip("keep", "verdict", "Kept")
    elif mark == "rejected":
        chip = S.chip("redo", "verdict", "Rejected")
    pr = ""
    if p:
        pr = (f'<details class="pr vpr"><summary><span class="more">Prompt</span> <code>{E(key)}</code>'
              f'<span class="snip">as the prompts file stood at game repo commit {E(rev)}</span></summary><pre>{E(p)}</pre></details>')
    cls = "ver" + (" kept" if mark == "kept" else "") + (" rej" if mark == "rejected" else "")
    return (f'<li class="{cls}" id="i-{k}"><figure><a class="im" href="img/vehicles/{k}-full.webp"><img src="img/vehicles/{k}.webp" alt="{E(label)}: {E(name)}" loading="lazy"></a>'
            f'<figcaption><span class="vh"><b>{E(label)}</b>{chip}</span>{E(cap)}'
            f'<span class="vf">File: <code>{E(PATHS[name].relative_to(GAME).as_posix())}</code></span></figcaption></figure>{pr}</li>')


def craft(cid, name, sub, vers, not_yet=None):
    items = "".join(version(*v) for v in vers)
    ny = f'<p class="ny"><b>Not generated yet:</b> {E(not_yet)}</p>' if not_yet else ""
    return (f'<div class="crow vcraft" id="{cid}"><h3>{E(name)} <small>{E(sub)}, {len(vers)} image{"s" if len(vers) != 1 else ""}</small></h3>'
            f'<ol class="vlist">{items}</ol>{ny}</div>')


def main():
    files = sorted(PATHS)
    listed = [v[0] for c in FACTION for v in c[3]] + [v[0] for v in EXPLORE] + [v[0] for c in EARLY for v in c[3]]
    missing = [f for f in files if f not in listed and f not in SKIP]
    if missing:
        sys.exit("vehicle images not listed in VERSIONS: " + ", ".join(missing))
    for f, same in SKIP.items():
        if f in PATHS and hashlib.md5(PATHS[f].read_bytes()).digest() != hashlib.md5(PATHS[same].read_bytes()).digest():
            sys.exit(f"{f} is no longer a copy of {same}: look at it and list it")
    n_fac = sum(len(c[3]) for c in FACTION)
    n_early = sum(len(c[3]) for c in EARLY)
    total = n_fac + len(EXPLORE) + n_early
    dl = plain(entry(TXT, "DESIGN LANGUAGE"))
    rc = plain(entry(TXT, "REAL COMMON"))
    seat = plain(entry(TXT, "SEAT LINE"))
    summary = "".join(
        f'<li><a href="#{c[0]}">{E(c[1])}</a> <span>{E(c[2])}: {len(c[3])} image{"s" if len(c[3]) != 1 else ""}'
        + ("; v3 kept" if any(v[4] == "kept" for v in c[3]) else "") + "</span></li>" for c in FACTION)
    summary += f'<li><a href="#explore">Exploration sheets</a> <span>{len(EXPLORE)} images</span></li>'
    summary += "".join(f'<li><a href="#{c[0]}">{E(c[1])}</a> <span>before the fresh start: {len(c[3])} image{"s" if len(c[3]) != 1 else ""}</span></li>' for c in EARLY)
    refs = "".join(f'<li class="cc"><div class="cl">{E(l)}</div><a class="im" href="img/characters/{k}-full.webp"><img src="img/characters/{k}.webp" alt="{E(l)}" loading="lazy"></a></li>'
                   for k, l in [("tally-plate", "Tally plate: design language"), ("tally-poster", "Tally poster: photoreal look"), ("tally-concept", "Tally concept")])

    def common(title, text):
        return f'<li><details class="pr cp"><summary><b>{E(title)}</b><span class="snip">{E(text[:200].rsplit(" ", 1)[0])}…</span><span class="more">Full text</span></summary><pre>{E(text)}</pre></details></li>'

    body = f'''<!--vehicles:start-->
<section id="vehicles"><div class="wrap">
  <h2>Look development: vehicles</h2>
  <p class="lede">The makers' craft: alien vehicles from the makers of Tally, hovering on Ora. Each belongs to a faction: the Hollow, the Deepwood, the Lampwrights, the crown and the Snowline; how the heroes come to ride them is open. The vehicle work so far was done by the integrator; it now passes to Viktor, the proposed vehicle artist. Every generated image is here, {total} in all, each craft with its versions in order. Images in the game repo, <code>Production/Vehicles/</code>; prompts in <code>Production/Prompts/vehicle-prompts.md</code>.</p>
  <ul class="vsum">{summary}</ul>
  <p class="small">Order is from the game repo git log (the commit that added each file). The first seven concepts took an hour and a half; from the fresh start to the first kept craft took about 20 hours. A copy of the hover quad v4 image (<code>a913c44e-image.png</code>) is not shown twice.</p>
</div></section>
<section id="faction-craft"><h2>The five faction craft</h2>
  <p class="small">Each craft from the refine sheet went to a faction: the top row to the desert, the second to the woodland, the third to the boat people (adapted to their needs), the fourth to royalty, parked outside the castle, and the bottom row to the mountains.</p>
  {"".join(craft(*c) for c in FACTION)}
  <p class="ny"><b>Not generated yet for any craft:</b> sheet, in action, details. Their prompts in the file still describe the older human-vehicle forms and are rewritten once each concept is approved.</p>
</section>
<section id="explore"><h2>Exploration sheets</h2>
  <ol class="vlist">{"".join(version(*v) for v in EXPLORE)}</ol>
</section>
<section id="earlier"><h2>Before the fresh start</h2>
  <p class="small">Seven images in an hour and a half: the first vehicles, from a quad in Tally's design language to alien forms. Then the design started again from an exploration sheet.</p>
  {"".join(craft(*c) for c in EARLY)}
</section>
<section id="common"><h2>Common prompt text and references</h2>
  <ol class="cprompts">{common("Real common: appended to every real batch prompt", rc)}{common("Seat line: carried by every faction craft prompt", seat)}{common("Design language v4 (alien forms), used before the fresh start", dl)}</ol>
  <h3 class="ch3">Design references: Tally</h3>
  <ol class="cstrip envref">{refs}</ol>
  <p class="o"><b>Lore:</b> alien craft from the makers of Tally, powered by Ora and hovering, no wheels or legs. No part of a craft is or looks like a human body part. Each craft belongs to its faction; the King's flower craft is the crown's.</p>
</section>
<!--vehicles:end-->'''
    S.write("engine/vehicles.html", body, do_lift=True)
    (ROOT / "shared" / "prompts-vehicles.json").write_text(json.dumps({"_about": "Written by tools/build_engine_vehicles.py: the prompt behind each vehicle image, as the prompts file stood when it was made.", "prompts": PM}, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote engine/vehicles.html: {total} images ({n_fac} faction craft, {len(EXPLORE)} exploration, {n_early} earlier)")


if __name__ == "__main__":
    main()
