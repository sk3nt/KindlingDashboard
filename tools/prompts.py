r"""Prompts shown under generated images: a one-line snippet, the full prompt behind a toggle, the attachments.

Only prompts that are in the repos are shown; an image with no known prompt shows none (never invented).
Two kinds of source:
  1. shared/prompts-*.json, written by the Look development builders for the images they already pair with their
     prompt (build_engine_characters.py: character steps; build_engine_vehicles.py: every vehicle image, the prompt as
     the file stood when the image was made). Keyed by the site image path (img/...webp).
  2. A spec in the post: {"file": "Production/Prompts/<x>.md", "id": "B1"} reads the line that starts with that id;
     {"file": ..., "section": "AERIAL"} reads the paragraph under "## AERIAL ...". Placeholders the file defines
     ([PHOTO COMMON, ...]) are filled in from the same file, and an ATTACH LINE is added when the prompt attaches
     images, as the file says to. Attachments come from the prompt's own "(attach ...)" note; REF-<NAME> names are
     resolved to the file paths the prompts file gives them.
    import prompts as PR
    PR.setup(game_repo)
    p = PR.lookup("img/x.webp", spec)   # -> {"text", "attach": [..], "source"} or None
"""
import html, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
E = html.escape
GAME = None
MAPS = {}
_TXT = {}


def setup(game):
    global GAME
    GAME = Path(game)
    MAPS.clear()
    for f in sorted((ROOT / "shared").glob("prompts-*.json")):
        MAPS.update(json.loads(f.read_text(encoding="utf-8"))["prompts"])


def _text(rel):
    if rel not in _TXT:
        _TXT[rel] = (GAME / rel).read_text(encoding="utf-8")
    return _TXT[rel]


def _refs(txt):
    """REF-NAME -> path, from every "REF-NAME: `path`" in the file."""
    return {k: v for k, v in re.findall(r"(REF-[A-Z]+): `([^`]+)`", txt)}


def _common(txt, name):
    m = re.search(rf"^{re.escape(name)}: (.*)$", txt, re.M)
    return m.group(1).strip() if m else None


def _from_spec(spec):
    rel = spec["file"]
    txt = _text(rel)
    refs = _refs(txt)
    if "id" in spec:
        m = re.search(rf"^{re.escape(spec['id'])} (.*)$", txt, re.M)
        if not m:
            return None
        line = m.group(1)
        head, _, body = line.partition("): ")
        if not body:
            head, _, body = line.partition(": ")
            note = ""
        else:
            note = head[head.find("(") + 1:] if "(" in head else ""
        title = head.split(" (")[0]
    else:
        m = re.search(rf"^## {re.escape(spec['section'])}(?: \(([^)]*)\))?\n(.*?)(?=\n## |\Z)", txt, re.S | re.M)
        if not m:
            return None
        note, body, title = m.group(1) or "", m.group(2).strip(), spec["section"]
    # attachments: "(attach A, B)", "(A, B)" with REF names, "(REF-X: `path`)", "(no vehicle; attach `path` for layout only)"
    attach = []
    for part in re.split(r"[;,]", note):
        part = part.strip()
        part = re.sub(r"^attach\s+", "", part)
        for r in re.findall(r"REF-[A-Z]+", part):
            attach.append(f"{r} ({refs[r]})" if r in refs else r)
        if not re.search(r"REF-[A-Z]+", part):
            pm = re.search(r"`([^`]+)`", part)
            if pm:
                attach.append(pm.group(1) + (" (" + part.split("`")[-1].strip() + ")" if part.split("`")[-1].strip() else ""))
            elif part and "id" not in spec:
                attach.append(part)
    attach = list(dict.fromkeys(attach))

    def fill(mm):
        name, _, extra = mm.group(1).partition(",")
        c = _common(txt, name.strip())
        return (c + (" " + extra.strip() + "." if extra.strip() else "")) if c else mm.group(0)
    short = re.sub(r"^\[[^\]]*\]\s*", "", body)  # the item's own words, for the snippet
    body = re.sub(r"\[([A-Z][A-Z ]+(?:,[^\]]*)?)\]", fill, body)
    al = _common(txt, "ATTACH LINE (add to every prompt that has attachments)")
    if attach and al and "id" in spec:
        body += " " + al
    return {"text": body, "short": short, "attach": attach, "source": f"{rel}, {spec.get('id') or spec['section']} ({title})"}


def lookup(src, spec=None):
    if spec:
        return _from_spec(spec)
    return MAPS.get(src)


def snippet(t, n=140):
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def block(p):
    """The snippet under an image: one line, "Show full prompt" opens the whole text, attachments listed under it."""
    if not p:
        return ""
    att = ""
    if p.get("attach"):
        att = '<p class="patt"><b>Attached:</b> ' + "; ".join(f"<code>{E(a)}</code>" for a in p["attach"]) + "</p>"
    return (f'<div class="pblk"><details class="psn"><summary><span class="pl">Prompt</span> <span class="pt">{E(snippet(p.get("short") or p["text"]))}</span>'
            f'<span class="more">Show full prompt</span></summary><pre>{E(p["text"])}</pre>'
            f'<p class="psrc">From <code>{E(p["source"])}</code></p></details>{att}</div>')
