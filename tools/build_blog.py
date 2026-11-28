#!/usr/bin/env python3
r"""Builds the Kindling Blog from data: blog/index.html (card grid, newest first, filters, archive by month, how the tags
work), one page per article (blog/<slug>.html) and one page per tag in use (blog/area-<id>.html, blog/stage-<id>.html).
  python tools/build_blog.py
Inputs (one source each, nothing typed twice):
  content/blog/<slug>.json   one article. Fields: title; date (YYYY-MM-DD) and seq (order within a day); date_source
                             (where the date comes from, shown under Sources); stage (shared/stages.json id); areas (ids
                             from shared/areas.json); author (a persona on the team page, "Steven" or "Kindling");
                             cover, cover_alt (card image; hero false keeps it off the article); lede (the finding);
                             did (paragraphs), worked, didnt, learnings (list items); figures ({after, title, layout,
                             items [src, alt, caption]} or {block} from tools/blocks.py); extra ({after, h, html} where
                             html names a block); blocks_top, blocks_after_did; sources (plain repo paths); see (links).
  shared/areas.json          the game dev areas (first tag family)    shared/stages.json   stages (second tag family)
  content/engine/team.html   persona names and crafts for bylines     tools/blocks.py      faces and terrain blocks
Dates are written as exact dates; shared/blog.js shows them relative ("Yesterday") in the reader's browser, so a
rebuild reproduces the same bytes on any day."""
import html, json, re, sys
from datetime import date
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
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SECTIONS = [("did", "What we did"), ("worked", "What worked"), ("didnt", "What did not work"), ("learnings", "Learnings")]
AVC = ["#F08A4B", "#E6B54A", "#8FC6A2", "#9DB9D6", "#D6A6C9", "#C9D0CC", "#E9A68A", "#B9C98A"]


# ---------------------------------------------------------------- people
def personas():
    """Name -> (craft, anchor on the team page), read from the team page content. Steven and Kindling added."""
    t = (ROOT / "content/engine/team.html").read_text(encoding="utf-8")
    out = {n: (c.strip(), "engine/team.html#p-" + n.lower()) for n, c in re.findall(r"<dt>([^<]+)</dt><dd>([^<]+)<em>", t)}
    out["Steven"] = ("Creative director", "engine/team.html#p-steven")
    out["Kindling"] = ("Team of AI persona agents", "engine/team.html")
    return out


P = personas()


def avatar(name, big=False):
    col = AVC[sum(map(ord, name)) % len(AVC)]
    return f'<span class="av" style="--av:{col}" aria-hidden="true">{E(name[0])}</span>'


def signed(name):
    """Every article is signed "<name> AI" (Steven, 2026-11-28)."""
    return f"{name} AI"


def byline(a):
    craft = P[a["author"]][0]
    return f'<p class="by">{avatar(a["author"])}<span>by <b>{E(signed(a["author"]))}</b></span><span class="role">{E(craft)}</span></p>'


# ---------------------------------------------------------------- dates
def nice(d):
    y, m, dd = map(int, d.split("-"))
    return f"{dd} {MONTHS[m - 1]} {y}"


def short(d):
    y, m, dd = map(int, d.split("-"))
    return f"{dd} {MONTHS[m - 1][:3]} {y}"


def tdate(d, fmt=short):
    return f'<time datetime="{d}" title="{nice(d)}" data-rel>{fmt(d)}</time>'


# ---------------------------------------------------------------- article body
def figblock(f):
    if "block" in f:
        b = f["block"]
        if b in ("VIEWS", "CRAG", "MAPS"):
            inner = B.gal(getattr(B, b))
        else:
            inner = getattr(B, b)()
    else:
        figs = "".join(B.fig(s, alt, cap) for s, alt, cap in f["items"])
        inner = f'<div class="{f.get("layout", "gal")}">{figs}</div>'
    head = f'<h3>{E(f["title"])}</h3>' if f.get("title") else ""
    return f'<div class="wfig">{head}{inner}</div>'


def extra_html(name):
    return {"TERRAIN_HISTORY": B.TERRAIN_HISTORY, "TERRAIN_V55": B.TERRAIN_V55, "HARNESS_TABLE": B.HARNESS_TABLE,
            "FACES_SHEETS": B.faces_sheets(S.chip), "FACES_WINKS": B.faces_winks()}.get(name, name)


def after(a, key):
    figs = [f for f in a.get("figures", []) if f["after"] == key]
    if key == "top":
        figs = [{"block": b} for b in a.get("blocks_top", [])] + figs
    if key == "did":
        figs = [{"block": b} for b in a.get("blocks_after_did", [])] + figs
    out = "".join(figblock(f) for f in figs)
    for x in a.get("extra", []):
        if x["after"] == key:
            out += f'<h3 class="xh3">{E(x["h"])}</h3>{extra_html(x["html"])}'
    return out


def cover_fig(a):
    if not a.get("cover") or a.get("hero") is False:  # hero false: the cover is for the card only
        return ""
    cap = a.get("cover_caption") or a.get("cover_alt", "")
    return (f'<figure class="hero"><a class="im" href="{B.full(a["cover"])}"><img src="{a["cover"]}" alt="{E(a.get("cover_alt", ""))}"></a>'
            f'<figcaption>{cap}</figcaption></figure>')


def worked_table(a):
    """"What worked" and "What did not work" as one two-column table, the two lists side by side (Steven, 2026-11-28).
    On a phone the columns stack, each under its own heading. The old anchors #worked and #did-not stay."""
    w, d = a.get("worked", []), a.get("didnt", [])
    if not w and not d:
        return ""
    def cell(items, h, cid):
        li = "".join(f"<li>{x}</li>" for x in items) or "<li>Nothing recorded.</li>"
        return f'<td id="{cid}" data-h="{h}"><ul class="l">{li}</ul></td>'
    t = (f'<div class="tablewrap wd"><table class="wdt"><thead><tr><th scope="col">What worked</th><th scope="col">What did not work</th></tr></thead>'
         f'<tbody><tr>{cell(w, "What worked", "worked-list")}{cell(d, "What did not work", "did-not")}</tr></tbody></table></div>')
    return f'<section id="worked"><h2>What worked and what did not</h2>{t}{after(a, "worked")}{after(a, "didnt")}</section>'


def article_body(a, i):
    craft, team = P[a["author"]]
    who = "Steven, the creative director, made this call." if a["author"] == "Steven" else (
        "Written for the whole team." if a["author"] == "Kindling" else f"{craft}, one of the team of AI persona agents.")
    link = f'<a class="team" href="{team}">Team of AI persona agents</a>'
    out = [f'<div class="author">{avatar(a["author"])}<div><b>{E(signed(a["author"]))}</b><span>{E(who)}</span></div>{link}</div>',
           cover_fig(a), f'<p class="finding">{a["lede"]}</p>', after(a, "top")]
    for key, label in SECTIONS:
        items = a.get(key, [])
        if key == "didnt":
            continue  # shares one table with "worked"
        if key == "worked":
            out.append(worked_table(a))
            continue
        if not items:
            continue
        sid = {"did": "did", "worked": "worked", "didnt": "did-not", "learnings": "learnings"}[key]
        body = "".join(f"<p>{x}</p>" for x in items) if key == "did" else '<ul class="l">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
        out.append(f'<section id="{sid}"><h2>{label}</h2>{body}{after(a, key)}</section>')
    src = "".join(f"<li><code>{E(s)}</code></li>" for s in a.get("sources", []))
    see = " ".join(f'<a href="{h}">{E(t)}</a>' for t, h in a.get("see", []))
    out.append(f'<section id="sources"><h2>Sources</h2><ul class="l srcs">{src}</ul>'
               f'<p class="small">Paths are in the engine repo (KindlingEngine) or the game repo (KindlingDiscovery). {E(a.get("date_source", ""))}</p>'
               + (f'<p>On this site: {see}</p>' if see else "") + "</section>")
    tags = [(t["path"], t["name"]) for t in TAGS if t["articles"] and a in t["articles"]]
    out.append('<section id="tags"><h2>Tags</h2><ul class="art-tags">' + "".join(f'<li><a href="{p}">{E(n)}</a></li>' for p, n in tags) + "</ul></section>")
    older = ARTS[i + 1] if i + 1 < len(ARTS) else None
    newer = ARTS[i - 1] if i > 0 else None
    pn = '<nav class="pn" aria-label="More articles">'
    pn += f'<a href="{older["path"]}"><span>Previous article</span><b>{E(older["title"])}</b></a>' if older else "<span></span>"
    pn += f'<a class="nx" href="{newer["path"]}"><span>Next article</span><b>{E(newer["title"])}</b></a>' if newer else "<span></span>"
    out.append(pn + "</nav>")
    return "\n".join(x for x in out if x)


# ---------------------------------------------------------------- cards and grids
ICON_IMG = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1.5" y="2.5" width="13" height="11" rx="1.5"/><circle cx="5.5" cy="6.5" r="1.3"/><path d="M2 12l4-4 3 3 2-2 3 3"/></svg>'
ICON_TAG = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M1.8 8.6V2.2h6.4l6 6-6.4 6.4z"/><circle cx="5" cy="5.4" r="1.1"/></svg>'


def card(a, nimg):
    st = STAGE[a["stage"]]
    if a.get("card") or a.get("cover"):
        cov = f'<img src="{a.get("card") or a["cover"]}" alt="" loading="lazy">'
    else:
        cov = f'<span class="typo"><b>{E(AREA[a["areas"][0]]["name"])}</b><span>{E(st["name"])}, no image</span></span>'
    areas = ", ".join(f'<a href="blog/area-{x}.html">{E(AREA[x]["name"])}</a>' for x in a["areas"])
    imgs = f'{nimg} image' + ("s" if nimg != 1 else "")
    tags = " ".join(["stage-" + a["stage"]] + ["area-" + x for x in a["areas"]])
    return (f'<li class="card" data-tags="{tags}"><a class="cov" href="{a["path"]}" tabindex="-1" aria-hidden="true">{cov}</a>'
            f'<p class="line"><a href="blog/stage-{a["stage"]}.html">{E(st["name"])}</a>{tdate(a["date"])}</p>'
            f'<h3><a href="{a["path"]}">{E(a["title"])}</a></h3>{byline(a)}'
            f'<p class="meta"><span>{ICON_IMG}{imgs}</span><span>{ICON_TAG}<span>{areas}</span></span></p></li>')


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
    return (f'<nav class="bfilt" aria-label="Filter articles by tag"{live_attr}>'
            f'<div class="bfilters"><p>Stage</p><a href="blog/index.html" data-tag=""{allcur}>All articles<small>{len(ARTS)}</small></a>{chips("stage")}</div>'
            f'<div class="bfilters"><p>Game dev area</p>{chips("area")}</div></nav>')


def archive():
    out, month = [], None
    for a in ARTS:
        m = a["date"][:7]
        if m != month:
            if month:
                out.append("</ol></div>")
            month = m
            y, mm = m.split("-")
            out.append(f'<div><h3>{MONTHS[int(mm) - 1]} {y}</h3><ol>')
        out.append(f'<li>{tdate(a["date"])}<a href="{a["path"]}">{E(a["title"])}</a></li>')
    out.append("</ol></div>")
    return '<section id="archive" class="bmonth"><h2>Archive by month</h2>' + "".join(out) + "</section>"


def tag_help():
    st = "".join(f'<p><b>{E(s["name"])}.</b> {E(s["text"])}</p>' for s in S.STAGES)
    return (f'<section id="tags-explained"><h2>How the tags work</h2>'
            f'<p>Every article carries two kinds of tag. <b>Game dev area</b> says which craft it is about, from the same list as <a href="areas/index.html">Game dev areas</a>; an article can have several. <b>Stage</b> says where in development the work sits; each article has exactly one. Both lists are defined once (<code>shared/areas.json</code>, <code>shared/stages.json</code>).</p>'
            f'<div class="tagdefs">{st}</div></section>')


def more():
    groups = [("Look development", "look"), ("Game dev areas", "areas"), ("How Kindling works", "how")]
    out = []
    for g, gid in groups:
        paths = [p["path"] for p in S.SITE["pages"] if p.get("group") == g and not p.get("hidden")]
        out.append(f'<h3 class="group-h" id="g-{gid}">{E(g)}</h3>{S.routes("blog/index.html", paths)}')
    return '<section id="more" class="bmore"><h2>More in the blog</h2><p class="small">The image pages, the game dev areas and how the engine works. Look development comes first: it is what the articles point to most.</p>' + "".join(out) + "</section>"


def main():
    counts, bodies = {}, {}
    for i, a in enumerate(ARTS):
        b = article_body(a, i)
        counts[a["slug"]] = len(re.findall(r"<img\b", b))
        bodies[a["slug"]] = b
    js = '<script src="shared/blog.js" defer></script>'
    for i, a in enumerate(ARTS):
        st = STAGE[a["stage"]]
        cr = (f'<nav class="crumbs" aria-label="Breadcrumb"><a href="blog/index.html">Blog</a><span aria-hidden="true"> / </span>'
              f'<a href="blog/stage-{a["stage"]}.html">{E(st["name"])}</a><span aria-hidden="true"> / </span>'
              f'<a aria-current="page">{E(a["title"])}</a></nav>')
        band = f'<p class="art-date">{tdate(a["date"], nice)}</p>'
        S.write(a["path"], bodies[a["slug"]], crumbs_html=cr, band_extra=band, otp=False, scripts=S.fix_links(a["path"], js))
    newest = ARTS[0]["date"]
    body = (f'<p class="lede">One article for each piece of research, result and finding, newest first. Each says what we found, what we did, what worked, what did not and what we learned, with the images and the source files in the repos.</p>'
            f'{filters(live=True)}<section id="articles"><h2 class="sr">Articles</h2>{grid(ARTS, counts)}<p class="empty" hidden>No article carries this tag yet.</p></section>'
            f'{archive()}{tag_help()}{more()}')
    S.write("blog/index.html", body, do_lift=True, otp=False, scripts=S.fix_links("blog/index.html", js))
    for t in TAGS:
        if not t["articles"]:
            continue
        fam = "Game dev area" if t["kind"] == "area" else "Stage"
        extra = f' See the <a href="{AREA[t["id"]]["page"]}">{E(t["name"])}</a> page.' if t["kind"] == "area" and AREA[t["id"]].get("page") else ""
        n = len(t["articles"])
        body = (f'<p class="lede">{fam}: {E(t["text"].rstrip(".")) if t["text"] else E(t["name"])}. {n} article{"s" if n != 1 else ""}, newest first.{extra}</p>'
                f'{filters(current=t["path"])}<section id="articles"><h2 class="sr">Articles</h2>{grid(t["articles"], counts)}</section>')
        S.write(t["path"], body, do_lift=True, otp=False, scripts=S.fix_links(t["path"], js))
    print(f"wrote blog: {len(ARTS)} articles, {sum(1 for t in TAGS if t['articles'])} tag pages, newest {newest}")


if __name__ == "__main__":
    main()
