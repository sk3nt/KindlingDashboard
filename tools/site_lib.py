r"""Shared page shell for every Kindling page: head, site bar hook, page band with breadcrumb and seam,
local tree, "On this page", footer. Reads shared/site.json (sitemap, labels, moved anchors) and
shared/status.json (the one state vocabulary).

Content is written with site-root-relative links ("img/x.webp", "areas/faces.html", "#e3").
render() rewrites them for the page's folder and sends anchors that moved off a page to the page
that now holds them, so builders never need to know where a section lives.

    import site_lib
    site_lib.write("engine/characters.html", body_html)
"""
import html, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = json.loads((ROOT / "shared" / "site.json").read_text(encoding="utf-8"))
STATUS = json.loads((ROOT / "shared" / "status.json").read_text(encoding="utf-8"))
STAGES = json.loads((ROOT / "shared" / "stages.json").read_text(encoding="utf-8"))["stages"]
AREAS = json.loads((ROOT / "shared" / "areas.json").read_text(encoding="utf-8"))["areas"]


def articles():
    """Blog articles from content/blog/*.json, newest first (date, then seq within a day, then slug: a stable order)."""
    out = []
    for f in sorted((ROOT / "content" / "blog").glob("*.json")):
        a = json.loads(f.read_text(encoding="utf-8"))
        a["slug"] = f.stem
        a["path"] = f"blog/{f.stem}.html"
        out.append(a)
    return sorted(out, key=lambda a: (a["date"], a.get("seq", 0), a["slug"]), reverse=True)  # seq orders one day


KINDS = [("story", "Stories", "what worked or is in progress, told from the start"),
         ("dead-end", "Dead ends", "routes we tried and stopped, with the evidence of why")]
FORWARDS = json.loads((ROOT / "shared" / "blog-forwards.json").read_text(encoding="utf-8"))["forwards"]


def tags():
    """Both tag families, in their defined order, each with its page path and the articles that carry it."""
    arts = articles()
    fam = [("area", a["id"], a["name"], a.get("scope", ""), [x for x in arts if a["id"] in x["areas"]]) for a in AREAS]
    fam += [("stage", s["id"], s["name"], s["text"], [x for x in arts if x["stage"] == s["id"]]) for s in STAGES]
    fam += [("kind", k, n, d, [x for x in arts if x.get("kind", "story") == k]) for k, n, d in KINDS]
    return [dict(kind=k, id=i, name=n, text=t, articles=xs, path=f"blog/{k}-{i}.html") for k, i, n, t, xs in fam]


# Blog articles and tag pages are pages of the Blog space, hidden from the tree: the tree marks Posts for them.
for _a in articles():
    SITE["pages"].append({"path": _a["path"], "space": "engine", "group": "Posts", "title": _a["title"], "nav": _a["title"],
                          "hidden": True, "parent": "blog/index.html", "theme": "dark", "notree": True})
for _t in tags():
    if _t["articles"]:
        SITE["pages"].append({"path": _t["path"], "space": "engine", "group": "Posts", "title": _t["name"], "nav": _t["name"],
                              "hidden": True, "parent": "blog/index.html", "theme": "dark", "treetop": True,
                              "scope": {"area": "Game dev area", "stage": "Stage", "kind": "Kind"}[_t["kind"]] + ": " + _t["text"]})
PAGES = {p["path"]: p for p in SITE["pages"]}
SPACES = {s["id"]: s for s in SITE["spaces"]}
MOVED = [(re.compile(rx), target) for rx, target in SITE["moved"]]
E = html.escape
FONT = "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,300..800&display=swap"


def chip(key, kind="result", word=None):
    """The one state chip: a shape and a word. kind is result, work or verdict (shared/status.json)."""
    s = STATUS[kind][key]
    return f'<span class="st sh-{s["shape"]} ink-{s["ink"]}">{E(word or s["word"])}</span>'


IMG = r"\.(webp|png|jpe?g|avif|gif)$"


def full_of(src):
    """The full-size twin of a site-root-relative image: -full.webp beside it when it exists, else the file itself."""
    full = re.sub(r"\.(webp|png|jpg)$", r"-full.\1", src)
    return full if (ROOT / full).exists() else src


def lightbox(body):
    """Every content image opens in the shared lightbox (shared/lightbox.js). An image link gets class "im" and
    data-lb and loses any new-window target, so without scripts it opens the full file in place. A bare image with
    alt text is wrapped in a link to its full-size file. Decorative images (alt="") inside page links stay as they are."""
    def fix_a(m):
        attrs, inner = m.group(1), m.group(2)
        href = re.search(r'href="([^"]*)"', attrs)
        if not href or not re.search(IMG, href.group(1)):
            return m.group(0)
        attrs = re.sub(r'\s(target|rel|title|data-lb)="[^"]*"', "", attrs)
        if re.search(r'class="', attrs):
            attrs = re.sub(r'class="([^"]*)"', lambda c: 'class="' + (c.group(1) if re.search(r"\bim\b", c.group(1)) else c.group(1) + " im").strip() + '"', attrs)
        else:
            attrs = ' class="im"' + attrs
        return f"<a{attrs} data-lb>{inner}"
    body = re.sub(r"<a\b([^>]*)>(\s*<img\b)", fix_a, body)
    parts = re.split(r"(<a\b[^>]*>.*?</a>)", body, flags=re.S)

    def wrap(m):
        tag = m.group(0)
        alt = re.search(r'alt="([^"]*)"', tag)
        src = re.search(r'src="([^"]+)"', tag).group(1)
        if not alt or not alt.group(1) or re.match(r"^(https?:|data:)", src):
            return tag
        return f'<a class="im" href="{full_of(src)}" data-lb>{tag}</a>'
    return "".join(p if p.startswith("<a") else re.sub(r"<img\b[^>]*>", wrap, p) for p in parts)


def moved_target(anchor):
    for rx, target in MOVED:
        if rx.search(anchor):
            return target
    return None


def rel(path, target):
    """Link from page `path` to site-root-relative `target`."""
    depth = path.count("/")
    return "../" * depth + target


def link(path, target, attr="href"):
    """href from page `path` to site-root-relative `target` (page#anchor). A link into another space becomes a
    data-space link: sitenav.js turns it into a link while the bar is on, so each space can be published alone."""
    page, _, a = target.partition("#")
    if attr == "href" and page in PAGES and PAGES[page]["space"] != PAGES[path]["space"]:
        sp = PAGES[page]["space"]
        extra = f' data-path="{page}"' if page != SPACES[sp]["path"] else ""
        return f'data-space="{sp}"{extra}' + (f' data-hash="#{a}"' if a else "")
    if page == path and a:
        return f'{attr}="#{a}"'
    return f'{attr}="{rel(path, page)}' + (f"#{a}" if a else "") + '"'


def fix_links(path, body):
    ids = set(re.findall(r'\bid="([^"]+)"', body))

    def sub(m):
        attr, url = m.group(1), m.group(2)
        if re.match(r"^(https?:|mailto:|data:|/|\.\./|javascript:)", url) or url == "":
            return m.group(0)
        if url.startswith("#"):
            a = url[1:]
            if a in ids or not a:
                return m.group(0)
            t = moved_target(a)
            if t and t != path:
                return link(path, f"{t}#{a}", attr)
            return m.group(0)
        page, _, a = url.partition("#")
        if page == "engine.html" and a:
            t = moved_target(a)
            if t and t != "engine.html":
                page = t
        return link(path, page + (f"#{a}" if a else ""), attr)

    return re.sub(r'\b(href|src)="([^"]*)"', sub, body)


def lift(body):
    """Take a leading section heading and lede out of builder output for the page band."""
    lede = ""
    m = re.match(r'\s*(<!--[a-z]+:start-->\s*)?(<section id="[^"]+"><div class="wrap">)\s*<h2>.*?</h2>\s*', body, re.S)
    if m:
        body = body[:m.start(2)] + m.group(2) + body[m.end():]
    m = re.search(r'<p class="lede[^"]*">(.*?)</p>\s*', body, re.S)
    if m and m.start() < 400:
        lede = m.group(1)
        body = body[:m.start()] + body[m.end():]
    return body, lede


def tree(path):
    page = PAGES[path]
    space = page["space"]
    items = [p for p in SITE["pages"] if p["space"] == space and not p.get("hidden")]
    here = page.get("parent", path) if page.get("hidden") else path
    if len(items) < 2:
        return ""
    out, group = [], None
    for p in items:
        if p.get("group") != group:
            if group is not None:
                out.append("</ul></div>")
            group = p.get("group")
            out.append(f'<div class="tgrp"><p class="tg">{E(group)}</p><ul>' if group else '<div class="tgrp"><ul>')
        cur = ' aria-current="page"' if p["path"] == here else ""
        out.append(f'<li><a href="{rel(path, p["path"])}"{cur}>{E(p["nav"])}</a></li>')
    out.append("</ul></div>")
    label = SPACES[space]["label"]
    op = "" if page.get("treetop") else " open"  # on the blog index and tag pages the tree starts folded above the grid
    return (f'<nav class="tree" aria-label="{E(label)} pages"><details{op}><summary>In {E(label)}: '
            f'<b>{E(PAGES[here]["nav"])}</b></summary>{"".join(out)}</details></nav>')


def crumbs(path):
    page = PAGES[path]
    space = SPACES[page["space"]]
    parts = []
    if space["id"] != "home":
        parts.append('<a data-space="home">Kindling</a>')
        if path != space["path"]:
            parts.append(f'<a href="{rel(path, space["path"])}">{E(space["label"])}</a>')
        g = page.get("group")
        if page.get("parent") and page["parent"] != space["path"]:
            parts.append(f'<a href="{rel(path, page["parent"])}">{E(PAGES[page["parent"]]["nav"])}</a>')
        elif g:
            first = next(p for p in SITE["pages"] if p.get("group") == g)
            if first["path"] not in (path, space["path"]):
                parts.append(f'<a href="{rel(path, first["path"])}">{E(g)}</a>')
    if not parts:
        return ""
    return '<nav class="crumbs" aria-label="Breadcrumb">' + '<span aria-hidden="true"> / </span>'.join(parts) + "</nav>"


def on_this_page(body):
    found = re.findall(r'<section id="([^"]+)"[^>]*>\s*(?:<div class="wrap">\s*)?<h2[^>]*>(.*?)</h2>', body, re.S)
    found += [(i, t) for i, t in re.findall(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', body, re.S)]
    order = {i: body.find(f'id="{i}"') for i, _ in found}
    found = sorted(dict(found).items(), key=lambda x: order[x[0]])
    seen = set()
    found = [(i, t) for i, t in found if not (t in seen or seen.add(t))]
    if len(found) < 3:
        found = re.findall(r'<div class="crow[^"]*" id="([^"]+)">\s*<h3[^>]*>(.*?)(?:<small>.*?</small>)?</h3>', body, re.S)
    if len(found) < 3:
        return ""
    links = "".join(f'<li><a href="#{i}">{re.sub(r"<[^>]+>", "", re.sub(r'<span class="cnt">.*?</span>', "", t)).strip()}</a></li>' for i, t in found)
    return f'<aside class="otp" aria-label="On this page"><p>On this page</p><ul>{links}</ul></aside>'


def render(path, body, lede="", do_lift=False, scripts="", foot="", crumbs_html=None, band_extra="", otp=True):
    page = PAGES[path]
    if do_lift:
        body, lifted = lift(body)
        lede = lede or lifted
    body = fix_links(path, lightbox(body))
    space = SPACES[page["space"]]
    title = page["title"] if page["space"] == "home" else (
        f'{page["title"]} | Kindling' if path == space["path"] else f'{page["title"]} | {space["label"]} | Kindling')
    theme = f' class="t-{page["theme"]}' + (' t-article"' if page.get("notree") else '"') if page.get("theme") else ""
    h1id = f' id="{page["h1id"]}"' if page.get("h1id") else ""  # old engine.html section id that now means this page
    otp = on_this_page(body) if otp else ""
    tr = "" if page.get("notree") else tree(path)
    shell = "shell" + (" has-tree" if tr and not page.get("treetop") else "") + (" tree-top" if tr and page.get("treetop") else "") + (" has-otp" if otp else "")
    lede_html = f'<p class="lede">{fix_links(path, lede)}</p>' if lede else ""
    css = rel(path, "shared/site.css")
    nav = rel(path, "shared/sitenav.js")
    lbjs = rel(path, "shared/lightbox.js")
    cr = crumbs(path) if crumbs_html is None else fix_links(path, crumbs_html)
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{FONT}" rel="stylesheet">
<link rel="stylesheet" href="{css}">
<script src="{nav}" defer></script>
<script src="{lbjs}" defer></script>
</head>
<body{theme}>
<a class="skip" href="#main-content">Skip to content</a>
<header class="band"><div class="band-in">{cr}<h1{h1id}>{E(page["title"])}</h1>{band_extra}{lede_html}</div><div class="seam" aria-hidden="true"></div></header>
<div class="{shell}">{tr}<main id="main-content">
{body}
</main>{otp}</div>
<footer class="foot"><div class="foot-in">{foot or footer(path)}</div></footer>
<script>if(matchMedia("(max-width:760px)").matches){{var t=document.querySelector(".tree details");if(t)t.removeAttribute("open")}}</script>
{scripts}</body></html>
'''


def footer(path):
    page = PAGES[path]
    space = SPACES[page["space"]]
    sib = [p for p in SITE["pages"] if p["space"] == page["space"] and p.get("group") == page.get("group") and p["path"] != path]
    links = "".join(f'<a href="{rel(path, p["path"])}">{E(p["nav"] if p["nav"] != "Overview" else p["title"])}</a>' for p in sib)
    head = f'<b>{E(page.get("group") or space["label"])}</b>'
    return head + (f'<span class="sib">{links}</span>' if links else "")


def write(path, body, **kw):
    out = render(path, body, **kw)
    (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / path).write_text(out, encoding="utf-8")
    return out


def routes(path, paths):
    """Rows that lead into pages: name, one line of scope."""
    def name(p):  # a group's own overview is named by its tree label, so it does not repeat the group heading
        g = PAGES[p].get("group")
        return PAGES[p]["nav"] if g and PAGES[p]["title"] == g else PAGES[p]["title"]
    rows = "".join(f'<li><a href="{p}"><b>{E(name(p))}</b><span>{E(PAGES[p].get("scope", ""))}</span></a></li>' for p in paths)
    return f'<ul class="routes">{rows}</ul>'
