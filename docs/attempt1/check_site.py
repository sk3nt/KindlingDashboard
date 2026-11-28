#!/usr/bin/env python3
r"""Checks the built site: internal links, anchors, image sources, full-size image links, orphans, click depth,
and the ten tree-test questions.
  python tools/check_site.py [site-root]          (default: the repo root)
  python tools/check_site.py --tree [site-root]   also run the tree test and print click counts
Exit code 1 when anything is broken.

Click depth is measured from index.html over the links a reader can follow: links in the page, plus the global
bar (shared/sitenav.js) which is injected on every page. A same-page anchor costs no click."""
import html.parser, json, re, sys
from collections import deque
from pathlib import Path
from urllib.parse import urldefrag, urlparse, unquote

args = [a for a in sys.argv[1:] if not a.startswith("--")]
ROOT = Path(args[0] if args else Path(__file__).resolve().parent.parent).resolve()
TREE = "--tree" in sys.argv
IMG_EXT = (".webp", ".png", ".jpg", ".jpeg", ".gif", ".avif", ".svg")


class P(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.ids, self.imgs, self.stack, self.title, self._t = [], set(), [], [], "", False
        self.h = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.add(a["id"])
        if tag == "title":
            self._t = True
        if tag == "a" and a.get("href") is not None:
            self.links.append((a["href"], a.get("target"), a.get("data-space")))
        if tag in ("a", "button", "details", "nav", "figure"):
            self.stack.append((tag, a))
        if tag == "img":
            self.imgs.append((a.get("src", ""), a.get("alt"), [(t, x) for t, x in self.stack], a))
        if tag == "script" and a.get("src"):
            self.imgs.append((a["src"], "__script__", [], a))
        if tag == "link" and a.get("href") and a.get("rel") == "stylesheet" and not a["href"].startswith("http"):
            self.imgs.append((a["href"], "__css__", [], a))

    def handle_endtag(self, tag):
        if tag == "title":
            self._t = False
        if tag in ("a", "button", "details", "nav", "figure"):
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    break

    def handle_data(self, d):
        if self._t:
            self.title += d


def parse(path):
    p = P()
    p.feed(path.read_text(encoding="utf-8"))
    return p


pages = {}
for f in sorted(ROOT.rglob("*.html")):
    rel = f.relative_to(ROOT).as_posix()
    if rel.startswith(("docs/", "node_modules/", ".git/", "server/")):
        continue
    pages[rel] = parse(f)

errors, warns = [], []


def resolve(frm, href):
    u = urlparse(href)
    if u.scheme or href.startswith(("mailto:", "tel:", "javascript:")):
        return None
    path, frag = urldefrag(href)
    if not path:
        return frm, frag
    t = (Path(frm).parent / unquote(path)).as_posix()
    parts = []
    for seg in t.split("/"):
        if seg == "..":
            parts and parts.pop()
        elif seg not in (".", ""):
            parts.append(seg)
    t = "/".join(parts)
    if (ROOT / t).is_dir():
        t = (t + "/index.html") if t else "index.html"
    return t, frag


# global bar edges (injected by shared/sitenav.js)
bar = []
js = ROOT / "shared" / "sitenav.js"
if js.exists():
    bar = re.findall(r'path:\s*"([^"]+)"', js.read_text(encoding="utf-8"))

graph = {k: set() for k in pages}
for rel, p in pages.items():
    for href, target, _sp in p.links:
        r = resolve(rel, href)
        if r is None:
            continue
        t, frag = r
        if not (ROOT / t).exists():
            errors.append(f"{rel}: dead link {href}")
            continue
        if t.endswith(".html"):
            if t != rel:
                graph[rel].add(t)
            if frag and t in pages and frag not in pages[t].ids:
                errors.append(f"{rel}: missing anchor {href}")
    for src, alt, anc, attrs in p.imgs:
        if alt in ("__script__", "__css__"):
            r = resolve(rel, src)
            if r and not (ROOT / r[0]).exists():
                errors.append(f"{rel}: missing file {src}")
            continue
        if src.startswith(("http", "data:")):
            continue
        r = resolve(rel, src)
        if not r or not (ROOT / r[0]).exists():
            errors.append(f"{rel}: missing image {src}")
            continue
        if alt is None:
            errors.append(f"{rel}: image without alt {src}")
        # content images open full size in a new window; thumbnails inside a route link are exempt
        links = [a for t, a in anc if t == "a"]
        if "data-route" in attrs or any("route" in (a.get("class") or "") for a in links):
            continue
        if any(a.get("data-decor") is not None for t, a in anc) or "data-decor" in attrs:
            continue
        ok = [a for a in links if a.get("target") == "_blank" and (a.get("href") or "").lower().split("#")[0].endswith(IMG_EXT)]
        if not ok:
            errors.append(f"{rel}: image not wrapped in a new-window link to a file: {src}")
            continue
        tgt = resolve(rel, ok[-1]["href"])
        if not tgt or not (ROOT / tgt[0]).exists():
            errors.append(f"{rel}: image link target missing {ok[-1]['href']}")
        twin = re.sub(r"\.(webp|png|jpg)$", r"-full.\1", r[0])
        if twin != r[0] and (ROOT / twin).exists() and tgt and tgt[0] != twin:
            warns.append(f"{rel}: a -full twin exists but is not linked for {src}")
    if not p.title.strip():
        errors.append(f"{rel}: no title")

# depth from home
dist = {"index.html": 0}
q = deque(["index.html"])
barset = {b for b in bar if b in pages}
while q:
    cur = q.popleft()
    for n in graph.get(cur, set()) | barset:
        if n not in dist:
            dist[n] = dist[cur] + 1
            q.append(n)
for rel in pages:
    if rel not in dist:
        errors.append(f"{rel}: orphan, not reachable from index.html")
    elif dist[rel] > 3:
        errors.append(f"{rel}: {dist[rel]} clicks from home (limit 3)")

if TREE:
    tq = ROOT / "docs" / "tree-test.json"
    qs = json.loads(tq.read_text(encoding="utf-8")) if tq.exists() else []
    print("Tree test: clicks from the home page to the page that answers each question")
    for i, q_ in enumerate(qs, 1):
        t = q_["answer"]
        page, _, frag = t.partition("#")
        if page not in pages:
            errors.append(f"tree test {i}: answer page missing {page}")
            continue
        if frag and frag not in pages[page].ids:
            errors.append(f"tree test {i}: answer anchor missing {t}")
        d = dist.get(page)
        # path
        prev = {"index.html": None}
        qq = deque(["index.html"])
        while qq:
            c = qq.popleft()
            for n in graph.get(c, set()) | barset:
                if n not in prev:
                    prev[n] = c
                    qq.append(n)
        path, c = [], page
        while c:
            path.append(c)
            c = prev.get(c)
        mark = "ok " if d is not None and d <= 3 else "BAD"
        print(f"{mark} {i:2d}. {q_['q']}  ->  {t}  [{d} clicks]  via {' > '.join(reversed(path))}")
        if d is None or d > 3:
            errors.append(f"tree test {i}: {d} clicks")

print(f"{len(pages)} pages, {sum(len(p.links) for p in pages.values())} links, {sum(len(p.imgs) for p in pages.values())} images/assets checked")
for w in warns:
    print("warn:", w)
for e in errors:
    print("ERROR:", e)
print("PASS" if not errors else f"FAIL: {len(errors)} problems")
sys.exit(1 if errors else 0)
