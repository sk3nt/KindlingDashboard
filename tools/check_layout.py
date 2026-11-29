#!/usr/bin/env python3
r"""Layout check in a real browser: nothing sticks out of its column, and at most one image per row (Steven, 2026-11-28).
  python tools/check_layout.py                 every page at 390, 1400 and 2400 px
  python tools/check_layout.py blog/x.html ... only these pages
  python tools/check_layout.py --widths 390    only these widths (comma-separated)
Exit code 1 when anything overflows or two content images share a row.

How: for each page a temporary copy (".__lc-<name>.html", beside the page so its relative links work) gets a probe
script. Headless Chrome loads it (google-chrome --headless --no-sandbox --disable-gpu --virtual-time-budget=4000
--dump-dom). 1400 and 2400 are real window widths. Headless Chrome will not make a window narrower than about 485 px,
so 390 is a wrapper page holding the copy in a 390 px iframe; the probe posts its result to the wrapper.
The probe, after every image has loaded (lazy images are switched to eager first):
  overflow  every visible element inside <main> must lie within <main>'s box; every other element within the
            viewport; the document must not scroll sideways. Elements inside a wrapper that scrolls or clips
            sideways (a table wrapper) are skipped: the wrapper itself is checked. Ignored: the off-screen skip
            link, the site bar and its scroller (.ksn), the lightbox, anything 1 px or smaller (screen-reader text).
  rows      two content images in <main> (wider than 120 px) whose boxes overlap vertically share a row. Allowed:
            the character images table (.ctab) and the blog card grid (.bgrid).
Temporary files are deleted, also when a run fails."""
import json, os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP = ("content/", "docs/", ".git/")
CHROME = shutil.which("google-chrome") or shutil.which("chromium") or "google-chrome"
TAG = "__lc"

PROBE = r"""<script>(function(){
var imgs=[].slice.call(document.images);imgs.forEach(function(i){i.loading='eager'});
function desc(e){var s=e.tagName.toLowerCase();if(e.id)s+='#'+e.id;if(typeof e.className=='string'&&e.className.trim())s+='.'+e.className.trim().split(/\s+/).join('.');
 var t=(e.getAttribute('src')||e.textContent||'').replace(/\s+/g,' ').trim().slice(0,50);return s+(t?' "'+t+'"':'')}
function skip(e){return e.closest('.skip,.ksn,.lb,[data-lc-ignore],script,style,head')}
function clipper(e,stop){for(var p=e.parentElement;p&&p!==stop&&p!==document.body;p=p.parentElement){var o=getComputedStyle(p).overflowX;if(o!='visible')return p}return null}
function run(){
 var de=document.documentElement,vw=de.clientWidth,main=document.getElementById('main-content'),mr=main?main.getBoundingClientRect():null;
 var res={vw:vw,sw:de.scrollWidth,over:[],rows:[]},seen={};
 document.body.querySelectorAll('*').forEach(function(e){
  if(skip(e))return;var r=e.getBoundingClientRect();if(r.width<=1||r.height<=1)return;
  var st=getComputedStyle(e);if(st.visibility=='hidden'||st.display=='none'||st.position=='fixed')return;
  var inMain=main&&main.contains(e)&&e!==main,lim=inMain?{l:mr.left,r:mr.right}:{l:0,r:vw};
  if(clipper(e,inMain?main:null))return;
  var dl=lim.l-r.left,dr=r.right-lim.r;
  if(dl>1||dr>1){var d=desc(e);if(!seen[d]){seen[d]=1;res.over.push({el:d,col:inMain?'main':'viewport',left:Math.round(dl),right:Math.round(dr),w:Math.round(r.width)})}}
 });
 var ci=main?[].slice.call(main.querySelectorAll('img')).filter(function(i){if(i.closest('.ctab,.bgrid'))return false;var r=i.getBoundingClientRect();return r.width>120&&r.height>20}):[];
 for(var a=0;a<ci.length;a++)for(var b=a+1;b<ci.length;b++){var A=ci[a].getBoundingClientRect(),B=ci[b].getBoundingClientRect();
  var ov=Math.min(A.bottom,B.bottom)-Math.max(A.top,B.top);if(ov>Math.min(A.height,B.height)*0.3)res.rows.push([ci[a].getAttribute('src'),ci[b].getAttribute('src')])}
 return res}
function done(){var res=run();if(window.parent!==window){window.parent.postMessage(JSON.stringify(res),'*')}
 else{var p=document.createElement('pre');p.id='__lc';p.textContent=JSON.stringify(res);document.body.appendChild(p)}}
function wait(){var n=imgs.filter(function(i){return !i.complete}).length;if(n)setTimeout(wait,100);else setTimeout(done,300)}
if(document.readyState=='complete')wait();else addEventListener('load',wait);
})();</script>"""

WRAP = """<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">
<iframe src="{src}" style="width:390px;height:844px;border:0"></iframe>
<script>addEventListener('message',function(m){{var p=document.createElement('pre');p.id='__lc';p.textContent=m.data;document.body.appendChild(p)}})</script>
</body></html>"""


def pages(args):
    if args:
        return args
    return sorted(str(p.relative_to(ROOT)) for p in ROOT.rglob("*.html")
                  if not str(p.relative_to(ROOT)).startswith(SKIP) and TAG not in p.name
                  and 'http-equiv="refresh"' not in p.read_text(encoding="utf-8"))  # forwarding pages (old blog URLs)


def chrome(url, width, prof):
    cmd = [CHROME, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--virtual-time-budget=4000",
           f"--window-size={width},1000", f"--user-data-dir={prof}", "--allow-file-access-from-files", "--dump-dom", url]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    m = re.search(r'<pre id="__lc">(.*?)</pre>', r.stdout, re.S)
    if not m:
        return {"error": "no result from the probe"}
    return json.loads(m.group(1).replace("&quot;", '"').replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"))


def check(page, width):
    src = ROOT / page
    copy = src.with_name(f".{TAG}-{src.name}")
    wrap = src.with_name(f".{TAG}-wrap-{src.name}")
    prof = tempfile.mkdtemp(prefix="lcprof-")
    try:
        copy.write_text(src.read_text(encoding="utf-8").replace("</body>", PROBE + "</body>", 1), encoding="utf-8")
        if width < 485:
            wrap.write_text(WRAP.format(src=copy.name), encoding="utf-8")
            return chrome(wrap.as_uri(), 1000, prof)
        return chrome(copy.as_uri(), width, prof)
    except Exception as e:  # noqa: BLE001  a failed run is a reported problem, not a crash
        return {"error": str(e)}
    finally:
        for f in (copy, wrap):
            f.unlink(missing_ok=True)
        shutil.rmtree(prof, ignore_errors=True)


def main():
    argv = sys.argv[1:]
    widths = [390, 1400, 2400]
    if "--widths" in argv:
        i = argv.index("--widths")
        widths = [int(w) for w in argv[i + 1].split(",")]
        del argv[i:i + 2]
    ps = pages(argv)
    jobs = [(p, w) for w in widths for p in ps]
    with ThreadPoolExecutor(max_workers=min(6, os.cpu_count() or 2)) as ex:
        results = list(ex.map(lambda j: check(*j), jobs))
    bad = 0
    for (p, w), r in zip(jobs, results):
        probs = []
        if "error" in r:
            probs.append("  error: " + r["error"])
        else:
            if r["sw"] > r["vw"] + 1:
                probs.append(f"  page scrolls sideways: {r['sw']} px wide in a {r['vw']} px viewport")
            probs += [f"  sticks out of {o['col']} by {max(o['left'], o['right'])} px: {o['el']}" for o in r["over"][:12]]
            if len(r["over"]) > 12:
                probs.append(f"  ... {len(r['over']) - 12} more")
            probs += [f"  two images in one row: {a} | {b}" for a, b in r["rows"][:6]]
            if len(r["rows"]) > 6:
                probs.append(f"  ... {len(r['rows']) - 6} more rows")
        if probs:
            bad += 1
            print(f"{p} at {w} px")
            print("\n".join(probs))
    n_over = sum(len(r.get("over", [])) for r in results)
    n_rows = sum(len(r.get("rows", [])) for r in results)
    n_err = sum(1 for r in results if "error" in r)
    print(f"layout: {len(ps)} pages x {len(widths)} widths ({', '.join(map(str, widths))} px): "
          f"{n_over} overflowing elements, {n_rows} image pairs sharing a row, {n_err} failed runs, {bad} page-widths with problems")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
