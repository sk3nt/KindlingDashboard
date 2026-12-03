#!/usr/bin/env python3
r"""Build dev-builds.html (Development > Builds): how a change becomes a build you can play and a merge into main.
Two hand-laid SVG diagrams on one grid (today, proposed) so the reader can point at what changes, a change ledger,
dated measurements, and what Steven decides. Numbers are measurements taken on 2026-12-03 (sources listed on the page).
    python tools/build_dev_builds.py"""
import html, sys
from pathlib import Path
SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE / "tools"))
import site_lib as S

E = html.escape
W, H = 1200, 586
LANES = [("Game main", "Steven's PC"), ("Work repo", "copies/work"), ("Copies", "and builds"), ("Engine repo", "Kindling")]
CX = {1: 235, 2: 445, 3: 665, 4: 885, 5: 1105}
CY = [79, 205, 331, 457]
HW, HH = 78, 36


def node(col, lane, title, subs, chg=False):
    x, y = CX[col] - HW, CY[lane] - HH
    t = f'<text class="t1" x="{CX[col]}" y="{y + 22}" text-anchor="middle">{E(title)}</text>'
    for i, s_ in enumerate(subs):
        t += f'<text class="t2" x="{CX[col]}" y="{y + 40 + i * 15}" text-anchor="middle">{E(s_)}</text>'
    return f'<g class="nd{" chg" if chg else ""}"><rect x="{x}" y="{y}" width="{2 * HW}" height="{2 * HH}" rx="7"/>{t}</g>'


def edge(pts, label=None, lx=0, ly=0, anchor="middle", chg=False):
    d = "M" + " L".join(f"{x} {y}" for x, y in pts)
    out = f'<path class="ar{" chg" if chg else ""}" d="{d}" marker-end="url(#ah{"c" if chg else "s"}%ID%)"/>'
    if label:
        out += f'<text class="al" x="{lx}" y="{ly}" text-anchor="{anchor}">{E(label)}</text>'
    return out


def note(x, y, text, kind="warn"):
    return f'<text class="nt {kind}" x="{x}" y="{y}" text-anchor="middle">{E(text)}</text>'


def svg(ident, label, body, legend):
    lanes = ""
    for i, (a, b) in enumerate(LANES):
        top = CY[i] - 59
        lanes += (f'<rect class="lane l{i % 2}" x="0" y="{top}" width="{W}" height="118" rx="6"/>'
                  f'<text class="ll" x="14" y="{CY[i] - 4}">{E(a)}</text><text class="ll2" x="14" y="{CY[i] + 14}">{E(b)}</text>')
    marks = ('<defs><marker id="ahs%ID%" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path class="mh" d="M0 0L10 5L0 10z"/></marker>'
             '<marker id="ahc%ID%" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path class="mh chg" d="M0 0L10 5L0 10z"/></marker></defs>')
    return (f'<svg class="dg" viewBox="0 0 {W} {H}" role="img" aria-label="{E(label)}" xmlns="http://www.w3.org/2000/svg">'
            + (marks + lanes + body + legend).replace("%ID%", ident) + "</svg>")


def legend(items):
    out, x = "", 150
    for kind, text in items:
        if kind == "sl":
            out += f'<rect class="lg" x="{x}" y="548" width="26" height="16" rx="4"/>'
        elif kind == "ch":
            out += f'<rect class="lg chg" x="{x}" y="548" width="26" height="16" rx="4"/>'
        else:
            out += f'<circle class="lgw" cx="{x + 8}" cy="556" r="4"/>'
        out += f'<text class="lt" x="{x + 36}" y="560">{E(text)}</text>'
        x += 60 + int(len(text) * 6.6)
    return out


def diagram_today():
    b = ""
    b += node(1, 0, "Steven's main", ["editor and playtests", "19 behind origin"])
    b += node(2, 1, "main-snapshot", ["main's files, dirty", "ones too"])
    b += node(3, 1, "kindling/work", ["254 commits; agents", "commit here"])
    b += node(5, 1, "merge_into_main", ["--auto, or Steven", "by hand"])
    b += node(3, 2, "Named copies", ["anim52, pathtracer,", "vfx, on-demand"])
    b += node(4, 2, "Build + smoke", ["27 s build, 15 s", "smoke, on demand"])
    b += node(5, 2, "smoke.json", ["one record: 0381ec6", "29 Nov"])
    b += node(2, 3, "Persona branches", ["one worktree each"])
    b += node(4, 3, "Merge train", ["coordinator, by hand"])
    b += node(5, 3, "Engine main", ["716 tests"])
    b += edge([(235, 115), (235, 205), (367, 205)], "copy files", 243, 176, "start")
    b += edge([(523, 205), (587, 205)], "merge", 555, 196)
    b += edge([(645, 241), (645, 295)], "sync", 637, 272, "end")
    b += edge([(700, 295), (700, 241)], "commit", 708, 272, "start")
    b += edge([(743, 331), (807, 331)], "build", 775, 322)
    b += edge([(963, 331), (1027, 331)], "record", 995, 322)
    b += edge([(1105, 295), (1105, 241)], "checked", 1113, 272, "start")
    b += edge([(743, 205), (1027, 205)], "56 commits, 2,685 files in one merge", 885, 196)
    b += edge([(1105, 169), (1105, 79), (313, 79)], "merge, commit, push (done twice, 29 Nov)", 710, 70)
    b += edge([(523, 457), (807, 457)], "ready branch", 665, 448)
    b += edge([(963, 457), (1027, 457)], "ff", 995, 448)
    b += note(885, 381, "someone queues it by hand")
    b += note(1105, 381, "tip has no record: refused")
    b += note(885, 505, "72 failures on a clean main")
    return svg("t", "Today: a change goes from agents' commits on kindling/work, through an on-demand build and smoke test recorded by hand for one commit, to a single large merge into Steven's main; engine branches reach engine main through a hand-run merge train.", b,
               legend([("sl", "as it works today"), ("w", "problem, with the measurement")]))


def diagram_proposed():
    b = ""
    b += node(1, 0, "main", ["Steven's checkout", "merges land daily"])
    b += node(2, 1, "main-snapshot", ["main's files, dirty", "ones too"])
    b += node(3, 1, "kindling/work", ["254 commits; agents", "commit here"])
    b += node(4, 1, "Night gate", ["clean vs incremental,", "route bot, frames"], True)
    b += node(5, 1, "Merge to green", ["newest green commit,", "≤ 20 commits, daily"], True)
    b += node(3, 2, "Named copies", ["anim52, pathtracer,", "vfx, on-demand"])
    b += node(4, 2, "Fast gate", ["compile, load level,", "5 s frames, ~2 min"], True)
    b += node(5, 2, "Gate ledger", ["result per commit:", "fps, screenshot, hash"], True)
    b += node(2, 3, "Persona branches", ["one worktree each"])
    b += node(4, 3, "Merge queue", ["rebase, suite, ff;", "one at a time, locked"], True)
    b += node(5, 3, "Engine main", ["known failures pinned;", "new ones block"], True)
    b += edge([(235, 115), (235, 205), (367, 205)], "copy files", 243, 176, "start")
    b += edge([(523, 205), (587, 205)], "merge", 555, 196)
    b += edge([(645, 241), (645, 295)], "sync", 637, 272, "end")
    b += edge([(700, 295), (700, 241)], "commit", 708, 272, "start")
    b += edge([(743, 205), (807, 205)], "tip", 775, 196, chg=True)
    b += edge([(963, 205), (1027, 205)], "green", 995, 196, chg=True)
    b += edge([(743, 331), (807, 331)], "build", 775, 322, chg=True)
    b += edge([(963, 331), (1027, 331)], "result", 995, 322, chg=True)
    b += edge([(1105, 295), (1105, 241)], "newest green", 1113, 272, "start", chg=True)
    b += edge([(1105, 169), (1105, 79), (313, 79)], "daily and small: easy to review, easy to revert", 710, 70, chg=True)
    b += edge([(523, 457), (807, 457)], "ready branch", 665, 448)
    b += edge([(963, 457), (1027, 457)], "ff", 995, 448, chg=True)
    b += note(885, 381, "waits for unity-work and gpu locks", "ok")
    b += note(1105, 381, "replaces smoke.json", "ok")
    b += note(885, 255, "gpu lock for frame times", "ok")
    return svg("p", "Proposed: every commit on kindling/work gets a fast build and smoke test whose result is kept in a ledger; a night gate adds reproducibility and a route bot run; main receives the newest green commit daily in small merges; engine branches go through a locked merge queue with a pinned test baseline.", b,
               legend([("sl", "unchanged"), ("ch", "changed or new")]))


def table(head, rows):
    th = "".join(f"<th>{E(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tablewrap"><table class="t"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def main():
    body = f'''
<section id="today"><h2>Today</h2>
<p>A change moves left to right. Agents commit to <code>kindling/work</code>. A build and smoke test runs on a copy when someone queues it, and the result is recorded by hand for one commit. The merge into Steven's main checks that record, so it refuses when the tip has none. That is the state now: the one record is 57 commits old.</p>
<figure class="sfig dgfig">{diagram_today()}<figcaption><b>The path today.</b> Rust text marks where it hurts, with the number behind it. Engine work takes a separate path through a train that a coordinator runs by hand.</figcaption></figure></section>
<section id="proposed"><h2>Proposed</h2>
<p>The same grid, so you can compare box to box. Orange boxes change. Three ideas do the work: gate every commit automatically, keep the results per commit, and merge the newest green commit in small steps instead of the tip in one.</p>
<figure class="sfig dgfig">{diagram_proposed()}<figcaption><b>The proposed path.</b> The fast gate and its ledger replace the single hand-recorded smoke test. Merges go to the newest green commit, so a red tip no longer blocks everything older.</figcaption></figure>
<h3 id="changes">What changes, and what it costs</h3>
{table(["Today", "Proposed", "Why", "Cost or risk"], [
 ["Smoke test queued and recorded by hand, for one commit", "A fast gate runs on every commit to <code>kindling/work</code> and writes a row to a ledger", "The merge refuses today because the tip has no record", "About 2 minutes of the <code>unity-work</code> lock per commit (target, not yet measured end to end); skip commits that change no game files; wait while a timed run holds <code>gpu</code>"],
 ["One merge of the tip: 56 commits, 2,685 files", "Merge the newest green commit, at most 20 commits, daily", "Smaller merges are reviewable and undoable; <code>git revert</code> of one merge stays small", "<code>merge_into_main.py</code> must merge a named commit, not only the tip"],
 ["Nightly checks exist in the rules but do not decide anything", "The night gate (clean rebuild against incremental, route bot with 0 falls, frame times under the <code>gpu</code> lock) must be green before a merge", "Rule 3 already requires the reproducibility check; this ties it to merging", "Night runs need the PC awake; if it sleeps there is no night gate, so the merge waits"],
 ["Engine train run by a coordinator, by hand", "A merge queue: oldest ready branch, rebase, suite, fast-forward, one at a time under <code>main-merge</code>", "The playbook already describes it; the queue makes it the only road", "Needs the suite baseline fixed first"],
 ["72 failures on a clean main (<code>test_gate</code>, <code>test_signoff</code>)", "Pin the known failures in a list; any new failure blocks the queue", "A red baseline hides real regressions", "Someone must decide whether to fix or retire those two files"]])}
</section>
<section id="measured"><h2>What we measured</h2>
<p class="small">Taken on 3 December 2026 from the engine and work repos on Steven's PC.</p>
{table(["Fact", "Value", "Where"], [
 ["Last recorded build and smoke test", "<code>0381ec6</code>, 29 Nov 14:41 UTC: build 27 s, 409.7 MB, 0 errors, 10 warnings; 430 FPS over 5 s after a 10 s warm-up at 1920×1080 on the RTX 3050 Ti laptop GPU", "<code>logs/merges/smoke.json</code>"],
 ["Commits on <code>kindling/work</code> since that record", "57 (tip <code>0b30a7e</code>, task 52, 2 Dec); 254 in total", "<code>copies/work</code>"],
 ["Size of the next merge into main", "56 commits ahead of game main, 2,685 files", "Dashboard v2 Branches view, queue task 98"],
 ["Merges into game main so far", "Two, both on 29 Nov (<code>m-20261129-134038</code>, <code>m-20261129-153616</code>)", "<code>logs/merges/</code>"],
 ["Game main against its remote", "19 commits behind <code>origin/main</code>", "game checkout"],
 ["Test suite on a clean engine main", "1 failed, 71 errors, all in <code>test_gate</code> and <code>test_signoff</code>, unrelated to recent work", "<code>reports/96-2026-12-02.md</code>, step 6"],
 ["Lock overlaps", "Two <code>gpu</code> overlaps on 2 Dec during task 96 (14:22 and 14:42 UTC), both disclosed in its report; every later run took the lock", "<code>reports/96-2026-12-02.md</code>"]])}
</section>
<section id="live"><h2>Live views</h2>
<p>This page is a snapshot. The live views belong in Dashboard v2, which already reads the repos and locks. Its Branches tab (queue task 98) shows lanes, who works where, locks, trains and the merge preconditions. Start it with <code>python -m server</code> in the KindlingDashboard folder and open <code>http://127.0.0.1:8751/#branches</code>. A Builds tab on top of it is queued as task 99: the gate ledger, the build queue, copies and locks, and the next merge's preconditions, refreshing as they change.</p></section>
<section id="decide"><h2>What Steven decides</h2>
<ul class="dec">
<li><b>The merge cap.</b> At most 20 commits, daily, to the newest green commit. Rule 8 stays as written; this only changes when <code>--auto</code> is run.</li>
<li><b>The fast gate on every commit.</b> It uses the GPU and the Unity editor on the work copy, never on main (rule 1), while you may be playing. It waits for the locks and skips docs-only commits.</li>
<li><b>An owner.</b> Bengt (build engineer, proposed in the playbook) runs the gate and the queue, and Tor judges them.</li></ul>
<p class="small">Built by <code>tools/build_dev_builds.py</code>. The drawing method is in <code>docs/diagrams.md</code>.</p></section>'''
    S.write("dev-builds.html", body, lede="How a change becomes a build you can play, and a merge into main. What happens today, and a proposal that is more robust and quicker to review.", do_lift=False)
    print("wrote dev-builds.html")


if __name__ == "__main__":
    main()
