#!/usr/bin/env python3
r"""Checks the built site (started from docs/attempt1/check_site.py, rewritten for the new shell).
  python tools/check_site.py            links, anchors, images, full-size links, navigation, old anchors
  python tools/check_site.py --tree     also the ten tree-test questions with click counts
Exit code 1 when anything is broken.

data-space links are resolved the way shared/sitenav.js does with the bar on. Clicks are counted from index.html
over links a reader can follow: the global bar (on every page), the local tree, breadcrumb and in-page links.
A same-page anchor costs no click."""
import html.parser, json, re, sys
from collections import deque
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
SITE = json.loads((ROOT / "shared/site.json").read_text(encoding="utf-8"))
SPACE = {s["id"]: s["path"] for s in SITE["spaces"]}
SKIP = ("content/", "docs/", ".git/")


class P(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.ids, self.imgs, self.anchor, self.scripts = [], set(), [], [], []
        self.has = {"tree": False, "crumbs": False, "current": False, "band": False}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        cls = a.get("class", "")
        if tag == "nav" and "tree" in cls:
            self.has["tree"] = True
        if tag == "nav" and "crumbs" in cls:
            self.has["crumbs"] = True
        if tag == "header" and "band" in cls:
            self.has["band"] = True
        if a.get("aria-current"):
            self.has["current"] = True
        if tag == "a":
            href = a.get("href")
            if href is None and a.get("data-space"):
                href = "/" + (a.get("data-path") or SPACE[a["data-space"]]) + (a.get("data-hash") or "")
            self.anchor.append(href)
            if href is not None:
                self.links.append(href)
        if tag == "img":
            self.imgs.append((a.get("src", ""), [x for x in self.anchor if x], a.get("alt")))
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if tag == "link" and a.get("rel") == "stylesheet" and not a["href"].startswith("http"):
            self.scripts.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor:
            self.anchor.pop()


def resolve(page, href):
    if href.startswith("/"):
        return href[1:].partition("#")[::2]
    target, _, frag = href.partition("#")
    if not target:
        return page, frag
    p = (ROOT / page).parent / unquote(target)
    try:
        return p.resolve().relative_to(ROOT).as_posix(), frag
    except ValueError:
        return "OUTSIDE:" + target, frag


pages = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*.html") if not p.relative_to(ROOT).as_posix().startswith(SKIP))
parsed = {}
for pg in pages:
    p = P()
    p.feed((ROOT / pg).read_text(encoding="utf-8"))
    parsed[pg] = p

errors, warn = [], []
ext = 0
for pg, p in parsed.items():
    for h in p.links:
        if re.match(r"^(https?:|mailto:)", h):
            ext += 1
            continue
        t, frag = resolve(pg, h)
        if t.startswith("OUTSIDE"):
            errors.append(f"{pg}: link leaves the repo: {h}")
        elif not (ROOT / t).exists():
            errors.append(f"{pg}: dead link {h}")
        elif frag and t.endswith(".html") and frag not in (parsed[t].ids if t in parsed else set()):
            errors.append(f"{pg}: dead anchor {h}")
    for src in p.scripts:
        if not (ROOT / resolve(pg, src)[0]).exists():
            errors.append(f"{pg}: missing file {src}")
    for src, anchors, alt in p.imgs:
        if not (ROOT / resolve(pg, src)[0]).exists():
            errors.append(f"{pg}: missing image {src}")
        if alt is None:
            errors.append(f"{pg}: image without alt {src}")
        if not anchors:
            errors.append(f"{pg}: image not linked to full size {src}")
    if pg not in ("index.html",):
        for k in ("band", "crumbs"):
            if not p.has[k]:
                errors.append(f"{pg}: no {k}")
    if not any("sitenav.js" in s for s in p.scripts):
        errors.append(f"{pg}: no global bar")
    spc = next((x["space"] for x in SITE["pages"] if x["path"] == pg), None)
    if spc is None:
        errors.append(f"{pg}: not in shared/site.json")
    elif sum(1 for x in SITE["pages"] if x["space"] == spc) > 1 and not (p.has["tree"] and p.has["current"]):
        errors.append(f"{pg}: no local tree with the current page marked")

# Old anchors on engine.html: each still on the page or forwarded by shared/legacy.js to a page that has it.
ids = json.loads((ROOT / "shared/legacy-ids.json").read_text(encoding="utf-8"))["ids"]
lj = (ROOT / "shared/legacy.js").read_text(encoding="utf-8")
M = json.loads(re.search(r"var M=(\{.*?\});", lj).group(1))
old_ok = 0
for i in ids:
    if i in M:
        if i in parsed[M[i]].ids:
            old_ok += 1
        else:
            errors.append(f"legacy: engine.html#{i} forwards to {M[i]}, which has no #{i}")
    elif i in parsed["engine.html"].ids:
        old_ok += 1
    else:
        errors.append(f"legacy: engine.html#{i} lost")

# Click depth from Home: global bar on every page plus the links in each page.
bar = [SPACE[s] for s in SPACE]
dist = {"index.html": 0}
q = deque(["index.html"])
while q:
    pg = q.popleft()
    nxt = set(bar)
    for h in parsed[pg].links:
        if not re.match(r"^(https?:|mailto:)", h):
            t = resolve(pg, h)[0]
            if t in parsed:
                nxt.add(t)
    for t in nxt:
        if t not in dist:
            dist[t] = dist[pg] + 1
            q.append(t)
for pg in pages:
    if pg not in dist:
        errors.append(f"{pg}: orphan, not reachable from Home")
    elif dist[pg] > 3:
        errors.append(f"{pg}: {dist[pg]} clicks from Home")

print(f"{len(pages)} pages, {sum(len(p.links) for p in parsed.values())} links ({ext} external, not checked), "
      f"{sum(len(p.imgs) for p in parsed.values())} images, {old_ok}/{len(ids)} old engine.html anchors resolve, "
      f"max depth {max(dist.values())}")

if "--tree" in sys.argv:
    Q = json.loads((ROOT / "docs/tree-test.json").read_text(encoding="utf-8"))
    print("\nTree test (clicks from Home, shortest path through bar, tree, breadcrumb and page links):")
    for n, item in enumerate(Q, 1):
        t, frag = item["answer"].partition("#")[::2]
        ok = t in parsed and (not frag or frag in parsed[t].ids)
        c = dist.get(t, 99)
        print(f"{n:>2}. {item['q']}\n    {item['answer']}: {c} click{'s' if c != 1 else ''}{'' if ok else '  BROKEN'}")
        if not ok or c > 3:
            errors.append(f"tree test {n} fails")

for e in errors:
    print("ERROR", e)
print("OK" if not errors else f"{len(errors)} problems")
sys.exit(1 if errors else 0)
