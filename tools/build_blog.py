#!/usr/bin/env python3
r"""Builds the Kindling Blog from data: blog/index.html (filter chips and the card grid, newest first), one page per
post (blog/<slug>.html), one page per tag in use (blog/area-<id>.html, blog/stage-<id>.html, blog/kind-<id>.html) and
one forwarding page per old article URL (shared/blog-forwards.json).
  python tools/build_blog.py
Posts are stories, not a dev log (Steven, 2026-11-29): fewer, longer posts told in order (setting, the problem, what
we tried, the turning points, where it stands, what it means for a studio of 10 to 20), carried by large images, one
per row, with a short list of key learnings at the end. Every dead end is its own post.
Inputs (one source each, nothing typed twice):
  content/blog/<slug>.json   one post. Fields: title; date (YYYY-MM-DD) and seq (order within a day); date_source;
                             kind ("story" or "dead-end"); stage (shared/stages.json id); areas (shared/areas.json ids);
                             author (a persona on the team page); card (16:9 card cover, one image); cover, cover_alt,
                             cover_caption (the hero image); lede (the finding); body (a list: a string is a paragraph,
                             {"h": heading, "id": anchor} starts a section, {"fig": [src, alt, caption]} one large
                             image, {"block": name} a shared block from tools/blocks.py, {"chart": {...}} a small
                             line chart drawn from numbers in the post, {"flow": {...}} a sequence of steps); learnings (short list); sources; see (links).
  shared/areas.json, shared/stages.json, site_lib.KINDS     the three tag families
  shared/blog-forwards.json  old article URL -> post#section that now holds it
  content/engine/team.html   persona names and crafts for bylines     tools/blocks.py      faces and terrain blocks
Dates are written as exact dates; shared/blog.js shows them relative ("Yesterday") in the reader's browser, so a
rebuild reproduces the same bytes on any day. Files in blog/ that this builder did not write are removed."""
import html, json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_lib as S  # noqa: E402
import blocks as B  # noqa: E402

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
             "Viktor": "Vehicle artist (proposed): the makers' craft, one for each faction."}


# ---------------------------------------------------------------- people
def personas():
    """Name -> (craft, anchor on the team page), read from the team page content. Steven added."""
    t = (ROOT / "content/engine/team.html").read_text(encoding="utf-8")
    out = {n: (c.strip(), "engine/team.html#p-" + n.lower()) for n, c in re.findall(r"<dt>([^<]+)</dt><dd>([^<]+)<em>", t)}
    out["Steven"] = ("Creative director", "engine/team.html#p-steven")
    return out


P = personas()


def avatar(name):
    col = AVC[sum(map(ord, name)) % len(AVC)]
    return f'<span class="av" style="--av:{col}" aria-hidden="true">{E(name[0])}</span>'


def signed(name):
    """Every post is signed "<name> AI" (Steven, 2026-11-28)."""
    return f"{name} AI"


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
def fig(src, alt, cap):
    return (f'<figure class="sfig"><a class="im" href="{B.full(src)}"><img src="{src}" alt="{E(alt)}" loading="lazy"></a>'
            f'<figcaption>{cap}</figcaption></figure>')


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
        elif "block" in x:
            out.append(f'<div class="sblock">{block(x["block"])}</div>')
        elif "chart" in x:
            out.append(chart(x["chart"]))
        elif "flow" in x:
            out.append(flow(x["flow"]))
    return "\n".join(out) + ("</section>" if open_ else "")


def cover_fig(a):
    if not a.get("cover"):
        return ""
    return (f'<figure class="hero"><a class="im" href="{B.full(a["cover"])}"><img src="{a["cover"]}" alt="{E(a.get("cover_alt", ""))}"></a>'
            f'<figcaption>{a.get("cover_caption") or E(a.get("cover_alt", ""))}</figcaption></figure>')


def article_body(a, i):
    craft, team = P[a["author"]]
    who = "Steven, the creative director, made this call." if a["author"] == "Steven" else CARD_LINE.get(a["author"], f"{craft}, one of the team of AI persona agents.")
    link = f'<a class="team" href="{team}">Team of AI persona agents</a>'
    out = [f'<div class="author">{avatar(a["author"])}<div><b>{E(signed(a["author"]))}</b><span>{E(who)}</span></div>{link}</div>',
           cover_fig(a), f'<p class="finding">{a["lede"]}</p>', body_html(a)]
    lh = "Key learnings"
    out.append(f'<section id="learnings"><h2>{lh}</h2><ul class="l keyl">' + "".join(f"<li>{x}</li>" for x in a["learnings"]) + "</ul></section>")
    src = "".join(f"<li><code>{E(s)}</code></li>" for s in a.get("sources", []))
    see = " ".join(f'<a href="{h}">{E(t)}</a>' for t, h in a.get("see", []))
    out.append(f'<section id="sources"><h2>Sources</h2><ul class="l srcs">{src}</ul>'
               f'<p class="small">Paths are in the engine repo (KindlingEngine) or the game repo (KindlingDiscovery). {E(a.get("date_source", ""))}</p>'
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


def card(a, nimg):
    cov = f'<img src="{a["card"]}" alt="" loading="lazy">'
    areas = ", ".join(f'<a href="blog/area-{x}.html">{E(AREA[x]["name"])}</a>' for x in a["areas"])
    imgs = f'{nimg} image' + ("s" if nimg != 1 else "")
    kind = a.get("kind", "story")
    tags = " ".join(["stage-" + a["stage"], "kind-" + kind] + ["area-" + x for x in a["areas"]])
    de = '<a class="de" href="blog/kind-dead-end.html">Dead end</a>' if dead(a) else ""
    return (f'<li class="card{" is-dead" if dead(a) else ""}" data-tags="{tags}"><a class="cov" href="{a["path"]}" tabindex="-1" aria-hidden="true">{cov}</a>'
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
    groups = [("Look development", "look"), ("Game dev areas", "areas"), ("How Kindling works", "how")]
    out = []
    for g, gid in groups:
        paths = [p["path"] for p in S.SITE["pages"] if p.get("group") == g and not p.get("hidden")]
        out.append(f'<h3 class="group-h" id="g-{gid}">{E(g)}</h3>{S.routes("blog/index.html", paths)}')
    return '<section id="more" class="bmore"><h2>More in the blog</h2><p class="small">The image pages, the game dev areas and how the engine works. Look development comes first: it is what the posts point to most.</p>' + "".join(out) + "</section>"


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
        S.write(a["path"], bodies[a["slug"]], crumbs_html=cr, band_extra=band, otp=False, scripts=S.fix_links(a["path"], js), foot=foot(a["path"]))
        written.add(a["path"])
    nd = sum(1 for a in ARTS if dead(a))
    body = (f'<p class="lede">Longer stories of how Kindling and Kindling Discovery are being built: what we set out to do, what we tried in order, where it turned and where it stands. {nd} of the {len(ARTS)} posts are dead ends, each with the evidence of why it stopped.</p>'
            f'{filters(live=True)}<section id="articles"><h2 class="sr">Posts</h2>{grid(ARTS, counts)}<p class="empty" hidden>No post carries this tag yet.</p></section>'
            f'{more()}')
    S.write("blog/index.html", body, do_lift=True, otp=False, scripts=S.fix_links("blog/index.html", js), foot=foot("blog/index.html"))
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
