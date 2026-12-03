#!/usr/bin/env python3
r"""Builds the Kindling Blog from data: blog/index.html (filter chips and the card grid, newest first), one page per
post (blog/<slug>.html), one page per tag in use (blog/area-<id>.html, blog/stage-<id>.html, blog/kind-<id>.html) and
one forwarding page per old article URL (shared/blog-forwards.json).
  python tools/build_blog.py [game repo] [engine repo]
Posts are stories, not a dev log (Steven, 2026-11-29): fewer, longer posts told in order (setting, the problem, what
we tried, the turning points, where it stands, what it means for a studio of 10 to 20), carried by large images, one
per row, with a short list of key learnings at the end. Every dead end is its own post.
Inputs (one source each, nothing typed twice):
  content/blog/<slug>.json   one post. Fields: title; date (YYYY-MM-DD) and seq (order within a day); date_source;
                             kind ("story" or "dead-end"); stage (shared/stages.json id); areas (shared/areas.json ids);
                             author (a persona on the team page); card (16:9 card cover, one image); cover, cover_alt,
                             cover_caption (the hero image); lede (the finding); body (a list: a string is a paragraph,
                             {"h": heading, "id": anchor} starts a section, {"fig": [src, alt, caption]} one large
                             image ({"fig": [src, alt, caption, prompt spec]}: the optional fourth item names the
                             prompt, see tools/prompts.py; without it the prompt maps are looked up by src),
                             {"block": name} a shared block from tools/blocks.py, {"chart": {...}} a small
                             line chart drawn from numbers in the post, {"flow": {...}} a sequence of steps,
                             {"video": [mp4, poster, alt, caption]} a muted inline video, {"callout": {...}} a marked box, {"rounds": {...}} the
                             step-by-step experiment log, see rounds() below); learnings (short list); licences (item, text; the licence or terms each tool, data set or generated asset in the post comes under); sources; see (links).
                             asked: what Steven asked for, in the author's own voice, paraphrased (never a quoted chat
                             line, never a time); objective: why the task matters to the project's question. Both open
                             the post, before the cover. video (optional): {"src", "poster"} plays on the card cover.
  shared/areas.json, shared/stages.json, site_lib.KINDS     the three tag families
  shared/blog-forwards.json  old article URL -> post#section that now holds it
  content/engine/team.html   persona names, roles and scope (bylines and the persona strip on the index)
  engine repo docs/crafts.md, docs/skills/*.md   craft names and skill notes for the persona cards; the persona
                             groups from crafts.md's "## Groups" table (every persona in one group, or the build fails)
  shared/site.json "purpose" the project's purpose: the blog index subtext (Home uses "purpose_short")
  tools/blocks.py            faces and terrain blocks          tools/prompts.py      prompts under generated images
  tools/repo_paths.py        Sources lines show moved game repo files at their current path
Dates are written as exact dates; shared/blog.js shows them relative ("Yesterday") in the reader's browser, so a
rebuild reproduces the same bytes on any day. Files in blog/ that this builder did not write are removed."""
import html, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lib as S  # noqa: E402
import blocks as B  # noqa: E402
import prompts as PR  # noqa: E402
import repo_paths as R  # noqa: E402

GAME = Path(sys.argv[1]) if len(sys.argv) > 1 else S.ROOT.parent / "KindlingDiscovery"
ENGINE = Path(sys.argv[2]) if len(sys.argv) > 2 else S.ROOT.parent / "Kindling"
R.setup(GAME, ENGINE)
PR.setup(GAME)

ROOT = S.ROOT
E = html.escape
ARTS = S.articles()
TAGS = S.tags()
AREA = {a["id"]: a for a in S.AREAS}
STAGE = {s["id"]: s for s in S.STAGES}
BYSLUG = {a["slug"]: a for a in ARTS}
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
AVC = ["#F08A4B", "#E6B54A", "#8FC6A2", "#9DB9D6", "#D6A6C9", "#C9D0CC", "#E9A68A", "#B9C98A"]
FAMILY = {"area": "Game dev area", "stage": "Stage", "kind": "Kind"}
# Author card lines that say more than the craft name. Posts with no other persona owner are Ingrid's.
CARD_LINE = {"Ingrid": "Integrator: core rules, contracts between agent streams, dashboard, budgets, reconciler; coordinates the other agents.",
             "Viktor": "Vehicle artist: the makers' craft, one for each faction."}


# ---------------------------------------------------------------- people
def personas():
    """Name -> (craft, anchor on the team page), read from the team page content. Steven added."""
    t = (ROOT / "content/engine/team.html").read_text(encoding="utf-8")
    out = {n: (c.strip(), "engine/team.html#p-" + n.lower()) for n, c in re.findall(r"<dt>([^<]+)</dt><dd>([^<]+)<em>", t)}
    out["Steven"] = ("Orchestrator", "engine/team.html#p-steven")
    return out


P = personas()


def team():
    """Every persona on the team page, in its order: name, role, scope line, state (proposed, new, later), with the
    craft name from the engine's docs/crafts.md and the skill notes in docs/skills/*.md that are about that craft."""
    t = (ROOT / "content/engine/team.html").read_text(encoding="utf-8")
    crafts = []
    cm = ENGINE / "docs" / "crafts.md"
    if cm.exists():
        for name, craft, kind, owns in re.findall(r"^\| \*\*(\w+)\*\* \| ([^|]+) \| ([^|]+) \| ([^|]+) \|", cm.read_text(encoding="utf-8"), re.M):
            crafts.append((name, craft.strip(), owns.strip()))
    skills = []
    for f in sorted((ENGINE / "docs" / "skills").glob("*.md")) if (ENGINE / "docs" / "skills").exists() else []:
        title = f.read_text(encoding="utf-8").split("\n", 1)[0].lstrip("# ").strip()
        skills.append((f.stem, title))

    def words(s):
        return set(re.findall(r"[a-z]+", s.lower()))
    out = []
    for cls, pid, name, role, scope in re.findall(r'<div class="m([^"]*)" id="(p-[a-z]+)"><dt>([^<]+)</dt><dd>([^<]+)<em>([^<]*)</em>', t):
        state = "later" if "later" in cls else next((w.lower() for w in ("Proposed", "New") if scope.startswith(w + ".")), "")
        scope = re.sub(r"^(Proposed|New|Later)\.\s*", "", scope)
        cand = [(len(words(c) - words(role)), n, c, o) for n, c, o in crafts if words(role) <= words(c)]
        craft = min(cand)[1:] if cand else None
        notes = []
        for stem, title in skills:
            h = craft[0] if craft else None
            if stem == name.lower() or (h and (stem.startswith(h.lower()) or re.search(rf"\b{h}\b", title))):
                n = re.sub(r"^[A-Z][a-z]+ \([^)]*\):\s*", "", title)
                notes.append(n[:1].upper() + n[1:])
        out.append(dict(id=pid, name=name, role=role.strip(), scope=scope.strip(), state=state,
                        craft=craft[0] if craft else "", owns=craft[2] if craft else "", skills=notes))
    return out


def groups():
    """The persona groups from the engine's docs/crafts.md "## Groups" table (one source; Steven, 2026-11-29: by area,
    the area's judges above its builders; 2026-12-03: Engineering replaces Build health, no "Other" group).
    [(group, [judge ids], [builder ids])]. Fails if the table is missing."""
    cm = ENGINE / "docs" / "crafts.md"
    text = cm.read_text(encoding="utf-8") if cm.exists() else ""
    sec = text.split("\n## Groups", 1)
    if len(sec) < 2:
        raise SystemExit(f"build_blog: no '## Groups' table in {cm}; the persona strip reads its groups from there")
    body = sec[1].split("\n## ", 1)[0]
    ids = lambda cell: [n.strip().lower() for n in cell.split(",") if n.strip()]  # noqa: E731
    out = [(g.strip(), ids(j), ids(b)) for g, j, b in re.findall(r"^\| ([^|*-][^|]*) \| ([^|]*) \| ([^|]*) \|$", body, re.M)
           if g.strip() != "Group"]
    if not out:
        raise SystemExit(f"build_blog: the '## Groups' table in {cm} has no rows")
    return out


GROUPS = groups()
STEVEN_CARD = ("Directs the whole team: sets the creative direction, and plays the latest build every morning to score how fun it is and how good it looks.",
               ["Merges the agents' work into the game", "Approves every spend", "Changes the rules and permission profiles",
                "Creative direction: briefs, sketches, scores, feedback"])


STATS_P = ROOT / "shared" / "persona-stats.json"
STATS = json.loads(STATS_P.read_text(encoding="utf-8")) if STATS_P.exists() else {}


def scoreboard(name):
    """Hover-card scoreboard from shared/persona-stats.json (tools/persona_stats.py): lines of code and plans credited
    to the persona's area, commits touching it, and, for judges, verdicts given. A zero stays a visible zero."""
    r = STATS.get(name.lower())
    if not r:
        return ""
    cells = [(r["lines"], "lines of code"), (r["plans"], "plans written"), (r["commits"], "commits")]
    if "verdicts" in r:
        cells.insert(2, (r["verdicts"], "verdicts given"))
    li = "".join(f'<li{" class=z" if not n else ""}><b>{n:,}</b><span>{E(t)}</span></li>' for n, t in cells)
    return (f'<p class="pr5">Scoreboard</p><ul class="score" aria-label="{E(name)} AI contributions">{li}</ul>'
            '<p class="scnote">Credited by area owned, counted from git and the judges\' result files.</p>')


REPOS = {"E": "https://github.com/sk3nt/KindlingEngine/commits/main/", "G": "https://github.com/sk3nt/KindlingDiscovery/commits/main/"}
OWNS = json.loads((ROOT / "shared" / "persona-owns.json").read_text(encoding="utf-8"))


def commit_links(name):
    """Links to each area's commit history on GitHub (shared/persona-owns.json "links": [repo, path])."""
    ls = OWNS.get(name.lower(), {}).get("links", [])
    if not ls:
        return ""
    li = "".join(f'<li><a href="{REPOS[r]}{E(path)}" rel="noopener" target="_blank">{E(path)}</a></li>' for r, path in ls)
    return f'<p class="pr5">Commits on GitHub</p><ul class="clinks">{li}</ul>'


def _pitem(p):
    st = {"proposed": "Proposed", "new": "New", "later": "Later"}.get(p["state"], "")
    tag = f'<i class="pst">{st}</i>' if st else ""
    does = OWNS.get(p["name"].lower(), {}).get("does") or p["scope"]
    lines = [f'<p class="pr1"><b>{E(p["name"])} AI</b>{tag}</p><p class="pr2">{E(p["role"])}</p>']
    if does:
        lines.append(f'<p class="pr3">{E(does)}</p>')
    lines.append(scoreboard(p["name"]))
    lines.append(commit_links(p["name"]))
    label = f'{p["name"]} AI, {p["role"]}' + (f", {st.lower()}" if st else "")
    return (f'<li class="pp{" is-" + p["state"] if p["state"] else ""}"><button type="button" class="pbtn" aria-label="{E(label)}" aria-expanded="false" aria-controls="pc-{p["id"][2:]}">'
            f'{avatar(p["name"])}</button><div class="pcard" id="pc-{p["id"][2:]}" role="tooltip">{"".join(lines)}'
            f'<a href="engine/team.html#{p["id"]}">On the team page</a></div></li>')


def persona_strip():
    """Top right of the blog header: Steven directs Ingrid (integrator), Ingrid directs the AI persona agents. Agents in
    columns by area, each area's judges above its builders. Hover, focus or tap shows a card; Esc closes (shared/blog.js)."""
    by = {p["id"][2:]: p for p in team()}
    used = {"ingrid"} | {k for _, j, bl in GROUPS for k in j + bl}
    left = [k for k in by if k not in used]
    if left:  # Steven, 2026-12-03: no "Other" group; every persona belongs to a group in docs/crafts.md
        raise SystemExit("build_blog: personas on the team page in no group of the engine's docs/crafts.md: " + ", ".join(left))
    groups = GROUPS
    line, levers = STEVEN_CARD
    lv = "".join(f"<li>{E(x)}</li>" for x in levers)
    steven = (f'<li class="pp pp-dir"><button type="button" class="pbtn" aria-label="Steven, creative director" aria-expanded="false" '
              f'aria-controls="pc-steven">{avatar("Steven")}</button><div class="pcard" id="pc-steven" role="tooltip"><p class="pr1"><b>Steven</b></p>'
              f'<p class="pr2">Orchestrator</p><p class="pr3">{E(line)}</p><p class="pr5">Only Steven</p><ul>{lv}</ul>{author_link("Steven Kent on LinkedIn")}</div></li>')
    ing = _pitem(by["ingrid"]).replace('<li class="pp', '<li class="pp pp-int', 1) if "ingrid" in by else ""
    chain = (f'<div class="pchain"><div class="pnode pn-s"><ul>{steven}</ul><p class="pnl"><b>Steven</b><span>Orchestrator</span></p></div>'
             f'<div class="pnode"><ul>{ing}</ul><p class="pnl"><b>Ingrid AI</b><span>Integrator</span></p></div></div>')
    cols = "".join(
        f'<div class="pgrp"><p class="pglab">{E(n)}</p>'
        + (f'<p class="psub">Judges</p><ul class="pj">{"".join(_pitem(by[k]) for k in j if k in by)}</ul>' if j else "")
        + f'<p class="psub">Builders</p><ul>{"".join(_pitem(by[k]) for k in bl if k in by)}</ul></div>'
        for n, j, bl in groups)
    mini = avatar("Steven") + avatar("Ingrid") + "".join(avatar(by[k]["name"]) for _, j, bl in groups for k in j + bl if k in by)
    return (f'<div class="personas"><details class="pteam" open><summary><span class="pslab" id="pslab">Steven and the team of AI persona agents</span>'
            f'<span class="pmini" aria-hidden="true">{mini}</span><span class="pmore"></span></summary>'
            f'{chain}<div class="pgroups" aria-labelledby="pslab">{cols}</div></details></div>')


def licence_note():
    """Collapsible footnote under the blog index: every licence named in any post, once each (first wording wins)."""
    seen = {}
    for a in ARTS:
        for t, x in a.get("licences", []):
            seen.setdefault(t, x)
    items = "".join(f"<li><b>{E(t)}.</b> {x}</li>" for t, x in sorted(seen.items(), key=lambda kv: kv[0].lower()))
    return (f'<details class="licnote"><summary>Licences and credits</summary>'
            f'<p class="small">What each tool, data set and generated asset in these posts is used under. The same list sits at the end of each post it applies to. '
            f'The team\'s rule: a generator\'s terms on commercial use and training are checked, and the record saved, before its output is used in the game.</p>'
            f'<ul class="l lics">{items}</ul></details>')


def avatar(name):
    """A portrait from img/personas/<name>.webp when it exists (prompts: engine docs/persona-avatar-prompts.md),
    else the coloured letter."""
    col = AVC[sum(map(ord, name)) % len(AVC)]
    if (ROOT / "img" / "personas" / f"{name.lower()}.webp").exists():
        return (f'<span class="av av-img" style="--av:{col}" aria-hidden="true"><img src="../img/personas/{name.lower()}.webp" '
                f'alt="" loading="lazy"></span>')  # every page with avatars is in blog/
    return f'<span class="av" style="--av:{col}" aria-hidden="true">{E(name[0])}</span>'


def signed(name):
    """Every post is signed "<name> AI" (Steven, 2026-11-28)."""
    return f"{name} AI"


AUTHOR = json.loads((ROOT / "shared" / "author.json").read_text(encoding="utf-8"))


def author_link(text="LinkedIn"):
    """Steven's LinkedIn link, where it is relevant (the intro under the blog title, his card in the team strip)."""
    u = AUTHOR.get("linkedin", "").strip()
    if not u:
        return ""
    assert u.startswith("https://") and "linkedin.com/" in u, f"shared/author.json linkedin must be a LinkedIn https URL: {u}"
    return f'<a class="in-link" href="{E(u)}" rel="noopener" target="_blank">{E(text)}</a>'


def author_intro():
    """Under the blog title: who is behind the blog, with his portrait (img/personas/steven.webp) and LinkedIn."""
    ln = author_link("Steven Kent on LinkedIn")
    return (f'<span class="whoami">{avatar("Steven")}<span class="who-t"><b>{E(AUTHOR["name"])}</b>, {E(AUTHOR["line"])}'
            + (f" {ln}" if ln else "") + "</span></span>")


def byline(a):
    return f'<p class="by">{avatar(a["author"])}<span>by <b>{E(signed(a["author"]))}</b></span><span class="role">{E(P[a["author"]][0])}</span></p>'


# ---------------------------------------------------------------- dates
def nice(d):
    y, m, dd = map(int, d.split("-"))
    return f"{dd} {MONTHS[m - 1]} {y}"


def short(d):
    y, m, dd = map(int, d.split("-"))
    return f"{dd} {MONTHS[m - 1][:3]} {y}"


def tdate(d, fmt=short):
    return f'<time datetime="{d}" title="{nice(d)}" data-rel>{fmt(d)}</time>'


def dead(a):
    return a.get("kind") == "dead-end"


# ---------------------------------------------------------------- post body
def fig(src, alt, cap, spec=None):
    """One large image; the prompt that made it, where the repos hold it, as a one-line snippet under the caption."""
    return (f'<figure class="sfig"><a class="im" href="{B.full(src)}"><img src="{src}" alt="{E(alt)}" loading="lazy"></a>'
            f'<figcaption>{cap}</figcaption>{PR.block(PR.lookup(src, spec))}</figure>')


def video(src, poster, alt, cap):
    """A short clip, muted, with controls; nothing loads until the reader plays it."""
    return (f'<figure class="sfig vid"><video controls muted playsinline preload="none" poster="{poster}" aria-label="{E(alt)}">'
            f'<source src="{src}" type="video/mp4"></video><figcaption>{cap}</figcaption></figure>')


END = {"dead-end": ("Dead end", "de"), "continue": ("Promising, continue", "go")}


def rounds(r):
    """The experiment log: numbered rounds, each the input or instruction, what happened, the result (an image with
    its prompt, where there is one) and how the next round changed; it ends in a verdict, dead end or continue.
    {"label": ..., "items": [{"t": title, "in": ..., "out": ..., "img": [src, alt, spec?], "next": ...}], "end": key, "note": ...}"""
    lis = []
    for it in r["items"]:
        parts = [f'<h3 class="rt">{E(it["t"])}</h3>']
        for k, lab in (("in", "Input"), ("out", "What happened"), ("res", "Result")):
            if it.get(k):
                parts.append(f'<p class="r-{k}"><b>{lab}</b> {it[k]}</p>')
        if it.get("img"):
            src, alt = it["img"][0], it["img"][1]
            spec = it["img"][2] if len(it["img"]) > 2 else None
            parts.append(f'<figure class="sfig rfig"><a class="im" href="{B.full(src)}"><img src="{src}" alt="{E(alt)}" loading="lazy"></a>'
                         + (f'<figcaption>{it["cap"]}</figcaption>' if it.get("cap") else "") + f'{PR.block(PR.lookup(src, spec))}</figure>')
        if it.get("next"):
            parts.append(f'<p class="r-next"><b>Next</b> {it["next"]}</p>')
        lis.append(f'<li>{"".join(parts)}</li>')
    word, cls = END[r["end"]]
    return (f'<div class="rounds" role="group" aria-label="{E(r["label"])}"><ol>{"".join(lis)}</ol>'
            f'<p class="rend {cls}"><b>{word}.</b> {r.get("note", "")}</p></div>')


def block(name):
    return {"FACES_SHEETS": lambda: B.faces_sheets(S.chip), "FACES_WINKS": B.faces_winks, "HARNESS": B.harness_figs,
            "FACES_SOURCES": B.faces_sources}[name]()


def chart(c):
    """A small line chart of numbers quoted in the post: x = rounds (or steps), y = a score on a fixed scale.
    Marks are the points; notes are short labels at an x position (what changed there). Drawn as inline SVG."""
    W, H, l, r, t, b = 900, 330, 46, 16, 26, 52
    xs = sorted({p[0] for _, ps in c["series"] for p in ps})
    x0, x1 = c.get("xmin", min(xs)), c.get("xmax", max(xs))
    y0, y1 = c.get("ymin", 0), c.get("ymax", 10)
    X = lambda v: l + (v - x0) / (x1 - x0) * (W - l - r)
    Y = lambda v: t + (y1 - v) / (y1 - y0) * (H - t - b)
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{E(c["label"])}" class="chartsvg">']
    for v in range(y0, y1 + 1, c.get("ystep", 2)):
        out.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="gl"/><text x="{l - 10}" y="{Y(v) + 5:.1f}" class="ax" text-anchor="end">{v}</text>')
    if "target" in c:
        out.append(f'<line x1="{l}" x2="{W - r}" y1="{Y(c["target"][0]):.1f}" y2="{Y(c["target"][0]):.1f}" class="tg"/>'
                   f'<text x="{W - r}" y="{Y(c["target"][0]) - 8:.1f}" class="tgl" text-anchor="end">{E(c["target"][1])}</text>')
    for n, (xv, txt) in enumerate(c.get("notes", [])):
        out.append(f'<line x1="{X(xv):.1f}" x2="{X(xv):.1f}" y1="{t}" y2="{H - b}" class="nl"/>'
                   + (f'<text x="{X(xv) - 6:.1f}" y="{t + 14 + 18 * (n % 2)}" class="nt" text-anchor="end">{E(txt)}</text>' if xv >= x1 else
                    f'<text x="{X(xv) + 6:.1f}" y="{t + 14 + 18 * (n % 2)}" class="nt">{E(txt)}</text>'))
    for k, (name, ps) in enumerate(c["series"]):
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in ps)
        out.append(f'<polyline points="{pts}" class="ln s{k}"/>')
        out += [f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="5" class="pt s{k}"/>' for x, y in ps]
        if name:  # legend, top left inside the plot
            ly = t + 16 + 22 * k
            out.append(f'<line x1="{l + 14}" x2="{l + 40}" y1="{ly - 5}" y2="{ly - 5}" class="ln s{k}"/><text x="{l + 48}" y="{ly}" class="sl s{k}">{E(name)}</text>')
    for v in c.get("xticks", xs):
        out.append(f'<text x="{X(v):.1f}" y="{H - b + 22}" class="ax" text-anchor="middle">{v}</text>')
    out.append(f'<text x="{(l + W - r) / 2:.0f}" y="{H - 8}" class="ax" text-anchor="middle">{E(c["xlabel"])}</text></svg>')
    return f'<figure class="sfig chart"><div class="chartscroll">{"".join(out)}</div><figcaption>{c["caption"]}</figcaption></figure>'


def flow(f):
    """A sequence drawn as steps with arrows (only for content that is a real sequence): [[title, line], ...].
    A step may add a third item (tools, run time: a short line under it) and a fourth, "planned", for a stage that has
    not run (drawn dashed, labelled). "rows": true draws one stage per row at every width (a pipeline diagram)."""
    def li(st):
        s, d = st[0], st[1]
        meta = f'<em class="fm">{st[2]}</em>' if len(st) > 2 and st[2] else ""
        pl = len(st) > 3 and st[3] == "planned"
        tag = '<i class="fpl">Planned, not run yet</i>' if pl else ""
        return f'<li{" class=\"planned\"" if pl else ""}><b>{E(s)}{tag}</b><span>{d}</span>{meta}</li>'
    items = "".join(li(st) for st in f["steps"])
    cls = "sfig flow rows" if f.get("rows") else "sfig flow"
    return f'<figure class="{cls}"><ol aria-label="{E(f["label"])}">{items}</ol><figcaption>{f["caption"]}</figcaption></figure>'


def body_html(a):
    out, open_ = [], False
    for x in a["body"]:
        if isinstance(x, str):
            out.append(f"<p>{x}</p>")
        elif "h" in x:
            out.append(("</section>" if open_ else "") + f'<section id="{x["id"]}"><h2>{E(x["h"])}</h2>')
            open_ = True
        elif "fig" in x:
            out.append(fig(*x["fig"]))
        elif "video" in x:
            out.append(video(*x["video"]))
        elif "rounds" in x:
            out.append(rounds(x["rounds"]))
        elif "callout" in x:  # a clearly marked box, e.g. a workflow pain point: {"id", "title", "body": [paragraphs]}
            c = x["callout"]
            out.append(f'<aside class="callout" id="{c["id"]}" aria-labelledby="{c["id"]}-h"><h3 id="{c["id"]}-h">{E(c["title"])}</h3>'
                       + "".join(f"<p>{q}</p>" for q in c["body"]) + "</aside>")
        elif "block" in x:
            out.append(f'<div class="sblock">{block(x["block"])}</div>')
        elif "chart" in x:
            out.append(chart(x["chart"]))
        elif "flow" in x:
            out.append(flow(x["flow"]))
    return "\n".join(out) + ("</section>" if open_ else "")


def _hero(src, alt, cap):
    return (f'<figure class="hero"><a class="im" href="{B.full(src)}"><img src="{src}" alt="{E(alt)}"></a>'
            + (f"<figcaption>{cap}</figcaption>" if cap else "") + "</figure>")


def _same_picture(x, y):
    """True when the card is just the cover cropped to 16:9 (so showing both would repeat the picture)."""
    from PIL import Image
    import numpy as np

    def v(path):
        im = Image.open(ROOT / path).convert("L")
        w, h = im.size
        if w / h < 16 / 9:
            nh = int(w * 9 / 16); im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        else:
            nw = int(h * 16 / 9); im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        return np.asarray(im.resize((32, 18)), float).ravel()
    return float(np.corrcoef(v(x), v(y))[0, 1]) > 0.95


def cover_fig(a):
    """The post's title image is always the first picture: the card when there is no separate cover or the cover is
    another picture (the cover then follows the lede), else the cover with its caption."""
    cover, card = a.get("cover"), a.get("card")
    if cover and (cover == card or not card or _same_picture(card, cover)):
        return _hero(cover, a.get("cover_alt", ""), a.get("cover_caption") or E(a.get("cover_alt", "")))
    return _hero(card, a["title"], "") if card else ""


def cover_after_lede(a):
    cover, card = a.get("cover"), a.get("card")
    if cover and card and cover != card and not _same_picture(card, cover):
        return _hero(cover, a.get("cover_alt", ""), a.get("cover_caption") or E(a.get("cover_alt", "")))
    return ""


def article_body(a, i):
    craft, team = P[a["author"]]
    who = "Steven, the creative director, made this call." if a["author"] == "Steven" else CARD_LINE.get(a["author"], f"{craft}, one of the team of AI persona agents.")
    link = f'<a class="team" href="{team}">Team of AI persona agents</a>'
    assert a.get("asked") and a.get("objective"), f'{a["slug"]}: every post opens with "asked" and "objective"'
    opener = f'<div class="opener" id="opener"><p class="asked">{a["asked"]}</p><p class="why">{a["objective"]}</p></div>'
    out = [f'<div class="author">{avatar(a["author"])}<div><b>{E(signed(a["author"]))}</b><span>{E(who)}</span></div>{link}</div>',
           opener, cover_fig(a), f'<p class="finding">{a["lede"]}</p>', cover_after_lede(a), body_html(a)]
    lh = "Key learnings"
    out.append(f'<section id="learnings"><h2>{lh}</h2><ul class="l keyl">' + "".join(f"<li>{x}</li>" for x in a["learnings"]) + "</ul></section>")
    lic = a.get("licences", [])
    if lic:
        out.append('<section id="licences"><h2>Licences and credits</h2><ul class="l lics">'
                   + "".join(f"<li><b>{E(t)}.</b> {x}</li>" for t, x in lic) + "</ul></section>")
    src = "".join(f"<li><code>{E(R.current(s))}</code></li>" for s in a.get("sources", []))
    see = " ".join(f'<a href="{h}">{E(t)}</a>' for t, h in a.get("see", []))
    out.append(f'<section id="sources"><h2>Sources</h2><ul class="l srcs">{src}</ul>'
               f'<p class="small">Paths are in the engine repo (KindlingEngine) or the game repo (KindlingDiscovery), shown where the file is now. {E(a.get("date_source", ""))}</p>'
               + (f'<p class="small">On this site: {see}</p>' if see else "") + "</section>")
    tags = [(t["path"], t["name"]) for t in TAGS if t["articles"] and a in t["articles"]]
    out.append('<section id="tags"><h2>Tags</h2><ul class="art-tags">' + "".join(f'<li><a href="{p}">{E(n)}</a></li>' for p, n in tags) + "</ul></section>")
    older = ARTS[i + 1] if i + 1 < len(ARTS) else None
    newer = ARTS[i - 1] if i > 0 else None
    pn = '<nav class="pn" aria-label="More posts">'
    pn += f'<a href="{older["path"]}"><span>Previous post</span><b>{E(older["title"])}</b></a>' if older else "<span></span>"
    pn += f'<a class="nx" href="{newer["path"]}"><span>Next post</span><b>{E(newer["title"])}</b></a>' if newer else "<span></span>"
    out.append(pn + "</nav>")
    return "\n".join(x for x in out if x)


# ---------------------------------------------------------------- cards and grids
ICON_IMG = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="2.5" width="13" height="11" rx="1.5"/><circle cx="5.5" cy="6.5" r="1.3"/><path d="M2 12l4-4 3 3 2-2 3 3"/></svg>'
ICON_TAG = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1.8 8.6V2.2h6.4l6 6-6.4 6.4z"/><circle cx="5" cy="5.4" r="1.1"/></svg>'


ICON_PLAY = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 3.2v9.6L13 8z"/></svg>'


def card(a, nimg):
    cov = f'<img src="{a["card"]}" alt="" loading="lazy">'
    if a.get("video"):  # plays muted on hover (shared/blog.js); preload none, so nothing loads until then
        v = a["video"]
        cov += f'<video muted loop playsinline preload="none" poster="{v["poster"]}" data-src="{v["src"]}" aria-hidden="true"></video><span class="play">{ICON_PLAY}<span>Video</span></span>'
    areas = ", ".join(f'<a href="blog/area-{x}.html">{E(AREA[x]["name"])}</a>' for x in a["areas"])
    imgs = f'{nimg} image' + ("s" if nimg != 1 else "")
    kind = a.get("kind", "story")
    tags = " ".join(["stage-" + a["stage"], "kind-" + kind] + ["area-" + x for x in a["areas"]])
    de = '<a class="de" href="blog/kind-dead-end.html">Dead end</a>' if dead(a) else ""
    return (f'<li class="card{" is-dead" if dead(a) else ""}{" has-video" if a.get("video") else ""}" data-tags="{tags}"><a class="cov" href="{a["path"]}" tabindex="-1" aria-hidden="true">{cov}</a>'
            f'<p class="line"><span>{de}<a href="blog/stage-{a["stage"]}.html">{E(STAGE[a["stage"]]["name"])}</a></span>{tdate(a["date"])}</p>'
            f'<h3><a href="{a["path"]}">{E(a["title"])}</a></h3>{byline(a)}'
            f'<p class="meta">{f"<span>{ICON_IMG}{imgs}</span>" if nimg else ""}<span>{ICON_TAG}<span>{areas}</span></span></p></li>')


def grid(arts, counts):
    return '<ul class="bgrid">' + "".join(card(a, counts[a["slug"]]) for a in arts) + "</ul>"


def filters(current=None, live=False):
    def chips(kind):
        out = []
        for t in TAGS:
            if t["kind"] != kind or not t["articles"]:
                continue
            cur = ' aria-current="page"' if current == t["path"] else ""
            out.append(f'<a href="{t["path"]}" data-tag="{kind}-{t["id"]}"{cur}>{E(t["name"])}<small>{len(t["articles"])}</small></a>')
        return "".join(out)
    allcur = ' aria-current="page"' if current is None else ""
    live_attr = " data-live" if live else ""
    return (f'<nav class="bfilt" aria-label="Filter posts by tag"{live_attr}>'
            f'<div class="bfilters"><p>Kind</p><a href="blog/index.html" data-tag=""{allcur}>All posts<small>{len(ARTS)}</small></a>{chips("kind")}</div>'
            f'<div class="bfilters"><p>Stage</p>{chips("stage")}</div>'
            f'<div class="bfilters"><p>Game dev area</p>{chips("area")}</div></nav>')


def more():
    """The old "More in the blog" block moved to the Engine tab (engine/index.html). Its anchors stay here as visible
    links for readers without scripts; shared/blog.js forwards the hash (shared/site.json blog_moved_anchors)."""
    names = {"more": "Engine pages", "g-look": "Look development", "g-areas": "Game dev areas", "g-how": "How Kindling works"}
    mv = {k: v for k, v in S.SITE["blog_moved_anchors"].items() if not k.startswith("_")}
    links = "".join(f'<a id="{k}" href="{v}">{E(names[k])}</a>' for k, v in mv.items())
    return f'<p class="bmoved small">Look development, the game dev areas and how Kindling works are on the Engine tab: {links}</p>'


def foot(path):
    """Blog pages end with one link back to the posts, not a list of every post (Steven, 2026-11-29)."""
    return f'<b>Kindling Blog</b><span class="sib"><a href="{S.rel(path, "blog/index.html")}">All posts</a></span>'


# ---------------------------------------------------------------- forwarding pages for old article URLs
def forwarder(old, target):
    slug, _, frag = target.partition("#")
    a = BYSLUG[slug]
    href = f"{slug}.html" + (f"#{frag}" if frag else "")
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moved: {E(a["title"])} | Kindling Blog | Kindling</title>
<meta http-equiv="refresh" content="0; url={href}">
<link rel="canonical" href="{href}">
<link rel="stylesheet" href="../shared/site.css">
</head>
<body class="t-dark">
<main id="main-content" class="fwd"><p>This story is now part of a longer post: <a href="{href}">{E(a["title"])}</a>.</p></main>
</body></html>
'''


def main():
    written = set()
    counts, bodies = {}, {}
    for i, a in enumerate(ARTS):
        b = article_body(a, i)
        counts[a["slug"]] = len(re.findall(r"<img\b", b)) + b.count('class="sfig chart"')
        bodies[a["slug"]] = b
    js = '<script src="shared/blog.js" defer></script>'
    for i, a in enumerate(ARTS):
        st = STAGE[a["stage"]]
        cr = (f'<nav class="crumbs" aria-label="Breadcrumb"><a href="blog/index.html">Blog</a><span aria-hidden="true"> / </span>'
              f'<a href="blog/stage-{a["stage"]}.html">{E(st["name"])}</a><span aria-hidden="true"> / </span>'
              f'<a aria-current="page">{E(a["title"])}</a></nav>')
        kind = '<a class="de" href="blog/kind-dead-end.html">Dead end</a>' if dead(a) else '<a class="st-k" href="blog/kind-story.html">Story</a>'
        band = S.fix_links(a["path"], f'<p class="art-date">{kind}{tdate(a["date"], nice)}</p>')
        # the condensed header: shown by shared/blog.js once the title has scrolled away (post title, current section, back to top)
        stick = (f'<div class="psticky" hidden><div class="psi"><div class="pst-x"><p class="pst-t">{E(a["title"])}</p><p class="pst-s"></p></div>'
                 f'<a class="pst-top" href="#">Back to top</a></div></div>')
        S.write(a["path"], stick + bodies[a["slug"]], crumbs_html=cr, band_extra=band, otp=False, scripts=S.fix_links(a["path"], js), foot=foot(a["path"]))
        written.add(a["path"])
    if not AUTHOR.get("linkedin", "").strip():
        print("NOTE: shared/author.json has no linkedin URL; the blog intro shows no link")
    if not (ROOT / AUTHOR["photo"]).exists():
        print(f"NOTE: {AUTHOR['photo']} is missing; Steven's avatar is the letter S")
    nd = sum(1 for a in ARTS if dead(a))
    lede = author_intro() + S.SITE["purpose"]  # who is behind it, then the project's purpose for a reader new to Kindling
    body = (f'<p class="lede">{lede}</p>'
            f'{filters(live=True)}<section id="articles"><h2 class="sr">Posts</h2>{grid(ARTS, counts)}<p class="empty" hidden>No post carries this tag yet.</p></section>'
            f'{more()}{licence_note()}')
    S.write("blog/index.html", body, do_lift=True, otp=False, band_extra=S.fix_links("blog/index.html", persona_strip()),
            scripts=S.fix_links("blog/index.html", js), foot=foot("blog/index.html"))
    written.add("blog/index.html")
    for t in TAGS:
        if not t["articles"]:
            continue
        extra = f' See the <a href="{AREA[t["id"]]["page"]}">{E(t["name"])}</a> page.' if t["kind"] == "area" and AREA[t["id"]].get("page") else ""
        n = len(t["articles"])
        text = E(t["text"].rstrip(".")) if t["text"] else E(t["name"])
        body = (f'<p class="lede">{FAMILY[t["kind"]]}: {text}. {n} post{"s" if n != 1 else ""}, newest first.{extra}</p>'
                f'{filters(current=t["path"])}<section id="articles"><h2 class="sr">Posts</h2>{grid(t["articles"], counts)}</section>')
        S.write(t["path"], body, do_lift=True, otp=False, scripts=S.fix_links(t["path"], js), foot=foot(t["path"]))
        written.add(t["path"])
    for old, target in S.FORWARDS.items():
        assert old not in BYSLUG, f"{old} is still a post; it cannot also forward"
        (ROOT / "blog" / f"{old}.html").write_text(forwarder(old, target), encoding="utf-8")
        written.add(f"blog/{old}.html")
    gone = [p for p in (ROOT / "blog").glob("*.html") if f"blog/{p.name}" not in written]
    for p in gone:
        p.unlink()
    print(f"wrote blog: {len(ARTS)} posts ({nd} dead ends), {sum(1 for t in TAGS if t['articles'])} tag pages, "
          f"{len(S.FORWARDS)} forwards, removed {len(gone)} stale, newest {ARTS[0]['date']}")


if __name__ == "__main__":
    main()
