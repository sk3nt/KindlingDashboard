#!/usr/bin/env python3
r"""Checks the built site (started from docs/attempt1/check_site.py, rewritten for the new shell).
  python tools/check_site.py            links, anchors, images, lightbox and full-size files, navigation, old anchors
  python tools/check_site.py --tree     also the ten tree-test questions with click counts
  python tools/check_site.py [--tree] [game repo] [engine repo]
Exit code 1 when anything is broken.

Repo paths: every path shown in a Sources list (ul.srcs) or a "File:" caption must exist in the engine or the game
repo (tools/repo_paths.py; repos from the arguments, KINDLING_GAME / KINDLING_ENGINE, or ../KindlingDiscovery and
../Kindling). A missing one fails the check and is listed; if a repo is not there, the check fails closed.

data-space links are resolved the way shared/sitenav.js does with the bar on. Clicks are counted from index.html
over links a reader can follow: the global bar (on every page), the local tree, breadcrumb and in-page links.
A same-page anchor costs no click."""
import html.parser, json, re, sys
from collections import deque
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import site_lib  # noqa: E402  the sitemap including the blog articles and tag pages it registers
import repo_paths  # noqa: E402
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
repo_paths.setup(*(_args + [None, None])[:2])
SITE = site_lib.SITE
IMGX = re.compile(r"\.(webp|png|jpe?g|avif|gif)(#.*)?$", re.I)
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
            self.astack = getattr(self, "astack", []) + [a]
            if href is not None:
                self.links.append(href)
        if tag == "img":
            self.imgs.append((a.get("src", ""), [x for x in self.anchor if x], a.get("alt")))
            self.imgas = getattr(self, "imgas", []) + [(a.get("src", ""), a.get("alt"), dict(self.astack[-1]) if getattr(self, "astack", []) else None)]
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
        if tag == "link" and a.get("rel") == "stylesheet" and not a["href"].startswith("http"):
            self.scripts.append(a["href"])

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor:
            self.anchor.pop()
            self.astack.pop()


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
# Old blog article URLs forward to the post that now holds the story (shared/blog-forwards.json): checked on their own
# below, not as pages (no bar, tree or breadcrumb; not reachable from Home on purpose).
FWD = {f"blog/{k}.html": v for k, v in site_lib.FORWARDS.items()}
pages = [p for p in pages if p not in FWD]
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
        if not anchors and "/img/personas/" not in "/" + src.lstrip("./"):  # persona avatars are icons, not content
            errors.append(f"{pg}: image not linked to full size {src}")
    # Lightbox: every content image (alt text set) sits in a link with data-lb and class "im" whose target is an
    # image file that exists; decorative images (alt="") sit in a link to a page. The page loads shared/lightbox.js.
    lb = 0
    for src, alt, a in getattr(p, "imgas", []):
        if a is None:
            continue
        href = a.get("href") or ""
        if alt:
            if "data-lb" not in a or "im" not in (a.get("class") or "").split():
                errors.append(f"{pg}: content image not lightbox-enabled {src}")
            elif not IMGX.search(href):
                errors.append(f"{pg}: lightbox link is not an image file {href}")
            elif not (ROOT / resolve(pg, href)[0]).exists():
                errors.append(f"{pg}: full-size file missing {href}")
            else:
                lb += 1
            if a.get("target"):
                errors.append(f"{pg}: image link still opens a new window {href}")
        elif IMGX.search(href):
            errors.append(f"{pg}: image without alt text opens in the lightbox {src}")
    p.lb = lb
    if lb and not any("lightbox.js" in x for x in p.scripts):
        errors.append(f"{pg}: lightbox images but no shared/lightbox.js")
    if pg not in ("index.html",):
        for k in ("band", "crumbs"):
            if not p.has[k]:
                errors.append(f"{pg}: no {k}")
    if not any("sitenav.js" in s for s in p.scripts):
        errors.append(f"{pg}: no global bar")
    spc = next((x["space"] for x in SITE["pages"] if x["path"] == pg), None)
    if spc is None:
        errors.append(f"{pg}: not in shared/site.json")
    elif next(x for x in SITE["pages"] if x["path"] == pg).get("notree"):
        if not p.has["crumbs"]:
            errors.append(f"{pg}: article without breadcrumb")
    elif sum(1 for x in SITE["pages"] if x["space"] == spc and not x.get("hidden")) > 1 and not (p.has["tree"] and p.has["current"]):
        errors.append(f"{pg}: no local tree with the current page marked")

# Old blog URLs: each file exists, refreshes at once to its post and section, links there too, and the target holds the id.
fwd_ok = 0
for pg, target in FWD.items():
    slug, _, frag = target.partition("#")
    want = f"{slug}.html" + (f"#{frag}" if frag else "")
    f = ROOT / pg
    if not f.exists():
        errors.append(f"forward: {pg} missing")
        continue
    src = f.read_text(encoding="utf-8")
    m = re.search(r'<meta http-equiv="refresh" content="0; url=([^"]+)">', src)
    if not m or m.group(1) != want:
        errors.append(f"forward: {pg} does not refresh to {want}")
    elif f'href="{want}"' not in src.split("<body", 1)[1]:
        errors.append(f"forward: {pg} has no visible link to {want}")
    elif f"blog/{slug}.html" not in parsed or (frag and frag not in parsed[f"blog/{slug}.html"].ids):
        errors.append(f"forward: {pg} points at a missing post or section {want}")
    else:
        fwd_ok += 1

# Repo paths in Sources lists and "File:" captions exist in the engine or the game repo (fails closed).
src_n, src_missing = 0, []
for r, d in repo_paths.REPOS.items():
    if not d.exists():
        errors.append(f"sources: the {r} repo is not at {d}; cannot check source paths")
if all(d.exists() for d in repo_paths.REPOS.values()):
    import html as _h
    for pg in pages:
        txt = (ROOT / pg).read_text(encoding="utf-8")
        lines = []
        for ul in re.findall(r'<ul class="l srcs">(.*?)</ul>', txt, re.S):
            lines += [_h.unescape(re.sub(r"<[^>]+>", "", x)) for x in re.findall(r"<li>(.*?)</li>", ul, re.S)]
        lines += ["game repo: " + _h.unescape(x) for x in re.findall(r'File: <code>([^<]+)</code>', txt)]
        for ln in lines:
            for it, rp, found in repo_paths.resolve(ln):
                src_n += 1
                if found is None:
                    src_missing.append(f"{pg}: {rp or 'either'} repo: {it}")
for m in sorted(set(src_missing)):
    errors.append(f"source path missing: {m}")

# Old anchors of the blog index moved to the Engine page: each id is still on the index as a link, its target exists.
bm = {k: v for k, v in SITE.get("blog_moved_anchors", {}).items() if not k.startswith("_")}
bm_ok = 0
for k, v in bm.items():
    tp, _, fr = v.partition("#")
    if k not in parsed["blog/index.html"].ids:
        errors.append(f"blog index lost its old anchor #{k}")
    elif tp not in parsed or fr not in parsed[tp].ids:
        errors.append(f"blog index #{k} forwards to {v}, which does not exist")
    else:
        bm_ok += 1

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
      f"{sum(len(p.imgs) for p in parsed.values())} images ({sum(getattr(p, 'lb', 0) for p in parsed.values())} in the lightbox), {old_ok}/{len(ids)} old engine.html anchors resolve, "
      f"max depth {max(dist.values())}, {fwd_ok}/{len(FWD)} old blog URLs forward, {bm_ok}/{len(bm)} old blog index anchors forward, "
      f"{src_n} source paths checked ({len(set(src_missing))} missing)")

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
