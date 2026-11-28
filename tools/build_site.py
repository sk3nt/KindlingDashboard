#!/usr/bin/env python3
r"""Builds the hand-written pages from content/<page>.html into the shared shell (tools/site_lib.py).
  python tools/build_site.py
Placeholders in content: {{chip:key}} (shared/status.json), {{routes:page,page}} (rows from shared/site.json),
{{moved}} (engine.html only: the old anchors and where they live now), {{today}} (Home: from shared/dev-summary.json,
written by tools/build_dev_dashboard.py, and shared/areas.json). Every <img> not already in a link is wrapped in a
link to its full-size file (the -full.webp twin when it exists, else the file itself), opening in a new window."""
import html, json, re, sys
from pathlib import Path
import site_lib as S

ROOT = S.ROOT
E = html.escape
PAGES = ["index.html", "engine.html", "engine/pipeline.html", "engine/team.html", "engine/ledger.html",
         "engine/look.html", "engine/previs.html", "discovery/index.html", "thought.html"]


def link_images(path, body):
    parts = re.split(r"(<a\b[^>]*>.*?</a>)", body, flags=re.S)

    def wrap(m):
        src = re.search(r'src="([^"]+)"', m.group(0)).group(1)
        full = re.sub(r"\.(webp|png|jpg)$", r"-full.\1", src)
        target = full if (ROOT / full).exists() else src
        return f'<a class="im" href="{target}" target="_blank" rel="noopener" title="Open full size in a new window">{m.group(0)}</a>'

    return "".join(p if p.startswith("<a") else re.sub(r"<img\b[^>]*>", wrap, p) for p in parts)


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


def today():
    p = ROOT / "shared" / "dev-summary.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"needs": [], "commit": "unknown"}
    A = json.loads((ROOT / "shared" / "areas.json").read_text(encoding="utf-8"))
    needs = "".join(f'<li><a href="dev-dashboard.html#N{n["n"]}"><span class="n">T{n["n"]}</span>{E(n["title"])}</a></li>' for n in d["needs"][:6])
    more = f'<li><a href="dev-dashboard.html#needs">All {len(d["needs"])} on Development</a></li>' if len(d["needs"]) > 6 else ""
    judge = "".join(f'<li><a href="{s["href"]}">{E(s["name"])}</a></li>' for s in A.get("studies", []))
    news = "".join(f'<li><a href="{n["href"]}">{E(n["date"])}: {E(n["text"])}</a></li>' for n in A.get("news", [])[:4])
    return (f'<section id="today"><h2>This morning</h2><p class="small">From the task queue at commit {E(d["commit"])}.</p><div class="today">'
            f'<div class="needs-steven"><h3>Needs Steven</h3><ul>{needs}{more}</ul></div>'
            f'<div><h3>To judge</h3><ul>{judge}</ul></div>'
            f'<div><h3>Recent changes</h3><ul>{news}</ul></div></div></section>')


def expand(path, body):
    def chip(m):
        k = m.group(1)
        kind = next(kd for kd in ("result", "work", "verdict") if k in S.STATUS[kd])
        return S.chip(k, kind)
    body = re.sub(r"\{\{chip:([a-z]+)\}\}", chip, body)
    body = re.sub(r"\{\{routes:([^}]+)\}\}", lambda m: S.routes(path, m.group(1).split(",")), body)
    body = body.replace("{{moved}}", moved_block() if path == "engine.html" else "")
    body = body.replace("{{today}}", today())
    return body


def main():
    for path in (sys.argv[1:] or PAGES):
        src = ROOT / "content" / path
        body = src.read_text(encoding="utf-8")
        body = link_images(path, expand(path, body))
        scripts = '<script src="shared/legacy.js"></script>' if path == "engine.html" else ""
        S.write(path, body, do_lift=True, scripts=S.fix_links(path, scripts))
        print("wrote", path)


if __name__ == "__main__":
    main()
