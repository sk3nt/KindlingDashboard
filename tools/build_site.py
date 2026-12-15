#!/usr/bin/env python3
r"""Builds the hand-written pages from content/<page>.html into the shared shell (tools/site_lib.py).
  python tools/build_site.py
Placeholders in content: {{chip:key}} (shared/status.json), {{routes:page,page}} (rows from shared/site.json),
{{moved}} (engine.html only: the old anchors and where they live now), {{today}} (Home: from shared/dev-summary.json,
written by tools/build_dev_dashboard.py, and shared/areas.json). Every image opens in the shared lightbox: site_lib.render
wraps each <img> in a link to its full-size file (the -full.webp twin when it exists, else the file itself)."""
import html, json, re, sys
from pathlib import Path
import site_lib as S

ROOT = S.ROOT
E = html.escape
PAGES = ["index.html", "engine/index.html", "engine.html", "engine/pipeline.html", "engine/team.html", "engine/ledger.html",
         "engine/look.html", "engine/previs.html", "discovery/index.html", "thought.html"]


def moved_block():
    ids = json.loads((ROOT / "shared" / "legacy-ids.json").read_text(encoding="utf-8"))["ids"]
    keep = [i for i in ids if re.match(r"^(how|areas|style|characters|environment|structures|props|vehicles|pbr|experiments|ledger|previs|look|team|lessons|e\d|x-.*|a-.*)$", i)]
    names = {"how": "How it works"}
    items = []
    for i in keep:
        t = S.moved_target(i)
        if not t or t == "engine.html":
            continue
        label = S.PAGES[t]["title"] if t in S.PAGES else t
        items.append(f'<li><a id="{i}" href="{t}#{i}">#{i}</a> is now on {E(label)}</li>')
    return ('<section id="moved"><details class="more"><summary>Old links to this page</summary><div>'
            '<p class="small">This page used to hold every section. Old links such as <code>engine.html#e3</code> forward '
            'to the new page; without scripts, follow the link here.</p>'
            f'<ul class="moved">{"".join(items)}</ul></div></details></section>')


GROUPS = [("How Kindling works", "how", "The engine, its pipeline, the team and the ledger of what we tried."),
          ("Look development", "look", "The image pages: style, characters, environment, structures, props, vehicles and previs."),
          ("Game dev areas", "areas", "One page per craft of game production: what is proven, what is not, what is next.")]


def groups():
    """The Engine page (engine/index.html): every Engine page by group, ids g-how, g-look, g-areas inside #more
    (the blog index's old "More in the blog" block moved here; its anchors forward through shared/blog.js)."""
    out = []
    for g, gid, line in GROUPS:
        paths = [p["path"] for p in S.SITE["pages"] if p.get("group") == g and not p.get("hidden")]
        out.append(f'<section id="g-{gid}"><h2>{E(g)}</h2><p class="small">{E(line)}</p>{S.routes("engine/index.html", paths)}</section>')
    return '<div id="more">' + "".join(out) + "</div>"


def today():
    p = ROOT / "shared" / "dev-summary.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"needs": [], "commit": "unknown"}
    A = json.loads((ROOT / "shared" / "areas.json").read_text(encoding="utf-8"))
    # Steven's ranked to-do from the queue first (2026-11-29), shortened to its first sentence.
    td = d.get("todo", [])
    needs = "".join(f'<li><a href="dev-dashboard.html#alltasks"><span class="n">{i}</span>'
                    f'{E(re.sub(r"`([^`]*)`", lambda m: re.split(r"[\\\\/]", m.group(1))[-1], t["what"]).split(". ")[0].replace("  ", " ").strip().rstrip(".").replace(" ,", ","))}</a></li>'
                    for i, t in enumerate(td[:6], 1))
    more = f'<li><a href="dev-dashboard.html#alltasks">All {len(td)} on Development</a></li>' if len(td) > 6 else ""
    judge = "".join(f'<li><a href="{s["href"]}">{E(s["name"])}</a></li>' for s in A.get("studies", []))
    news = "".join(f'<li><a href="{a["path"]}">{E(a["date"])}: {E(a["title"])}</a></li>' for a in S.articles()[:4])
    news += '<li><a href="blog/index.html">All posts on the Kindling Blog</a></li>'
    return (f'<section id="today"><h2>This morning</h2><p class="small">From the task queue at commit {E(d["commit"])}.</p><div class="today">'
            f'<div class="needs-steven"><h3>Needs Steven</h3><ul>{needs}{more}</ul></div>'
            f'<div><h3>To judge</h3><ul>{judge}</ul></div>'
            f'<div><h3>Latest posts</h3><ul>{news}</ul></div></div></section>')


def expand(path, body):
    def chip(m):
        k = m.group(1)
        kind = next(kd for kd in ("result", "work", "verdict") if k in S.STATUS[kd])
        return S.chip(k, kind)
    body = re.sub(r"\{\{chip:([a-z]+)\}\}", chip, body)
    body = re.sub(r"\{\{routes:([^}]+)\}\}", lambda m: S.routes(path, m.group(1).split(",")), body)
    body = body.replace("{{moved}}", moved_block() if path == "engine.html" else "")
    body = body.replace("{{today}}", today())
    body = body.replace("{{groups}}", groups())
    body = body.replace("{{purpose_short}}", E(S.SITE["purpose_short"]))
    return body


def main():
    for path in (sys.argv[1:] or PAGES):
        src = ROOT / "content" / path
        body = src.read_text(encoding="utf-8")
        body = expand(path, body)
        scripts = '<script src="shared/legacy.js"></script>' if path == "engine.html" else ""
        S.write(path, body, do_lift=True, scripts=S.fix_links(path, scripts))
        print("wrote", path)


if __name__ == "__main__":
    main()
