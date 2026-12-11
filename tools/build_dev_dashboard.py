r"""Build dev-dashboard.html (Development): a static snapshot of Kindling engine development, in the shared shell
(tools/site_lib.py). Also writes shared/dev-summary.json, which Home reads for "Needs Steven".

Reads the task queue (handover/queue/kindling-task-queue.md) and reports/ from the KindlingEngine repo and
writes dev-dashboard.html in this repo. Engine path: first argument, else the KINDLING_ENGINE environment
variable, else ../Kindling next to this repo (D:\AIGameDev\Kindling).
Run from anywhere:  python tools/build_dev_dashboard.py [path-to-KindlingEngine]
The chat integrator rebuilds it whenever it pushes queue changes. The old local dashboard is retired (2026-11-25).
"""
import html, re, subprocess, datetime, pathlib, json

import os, sys
SITE = pathlib.Path(__file__).resolve().parent.parent
ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("KINDLING_ENGINE", SITE.parent / "Kindling")).resolve()
QUEUE = ROOT / "handover/queue/kindling-task-queue.md"
OUT = SITE / "dev-dashboard.html"

STEPS = [
    (1, "Project root abstraction and headless copy sync", "step1"),
    (2, "Pipeline package: Unity wrapper, typed CLI results", "step2"),
    (3, "Budget client", "step3"),
    (4, "Dashboard job runner (4b board, 4c review pane)", "step4"),
    (5, "Permission profiles and two-way canary", "step5"),
    (6, "Build and player smoke test", "step6"),
    (7, "Stub morning report", "step7"),
    (8, "Reconciler and five layer scenes", "step8"),
    (9, "Work repo and one-click merge into main", "step9"),
    (10, "Production agents, then judges, then the watcher", "step10"),
]
LOCK_VIEW = "http://127.0.0.1:8771"   # Kindling tools/lock_view_server.py on the bench PC (task 107)
# The view code (kindling/lockview.py) normally comes from the same engine checkout as the queue. KINDLING_VIEW_ENGINE
# names another checkout for it, to preview a branch's view against main's queue.
VIEW_ROOT = pathlib.Path(os.environ.get("KINDLING_VIEW_ENGINE") or ROOT).resolve()


def _load_lockview():
    if VIEW_ROOT == ROOT:
        sys.path.insert(0, str(ROOT))
        from kindling import lockview
        return lockview
    saved = {k: v for k, v in sys.modules.items() if k == "kindling" or k.startswith("kindling.")}
    for k in saved:
        del sys.modules[k]
    sys.path.insert(0, str(VIEW_ROOT))
    try:
        from kindling import lockview
        return lockview
    finally:
        sys.path.remove(str(VIEW_ROOT))
        for k in [k for k in sys.modules if k == "kindling" or k.startswith("kindling.")]:
            del sys.modules[k]
        sys.modules.update(saved)


def static_jobs():
    """The Jobs section's build-time snapshot (task 108): Needs you from files only (queue, Steven-only items, events),
    so the static page stays reproducible; live parts (playtests, lanes, cost, sessions) need the server. Uses the view
    engine's code (KINDLING_VIEW_ENGINE) against this build's queue (ROOT)."""
    saved = {k: v for k, v in sys.modules.items() if k == "kindling" or k.startswith("kindling.") or k.startswith("server.")}
    for k in saved:
        del sys.modules[k]
    old_env = {k: os.environ.get(k) for k in ("KINDLING_ENGINE", "KINDLING_DASH_ROOT")}
    os.environ["KINDLING_ENGINE"], os.environ["KINDLING_DASH_ROOT"] = str(VIEW_ROOT), str(ROOT)
    sys.path.insert(0, str(VIEW_ROOT))
    try:
        from server import jobs
        return jobs.needs(static=True)
    finally:
        sys.path.remove(str(VIEW_ROOT))
        for k in [k for k in sys.modules if k == "kindling" or k.startswith("kindling.") or k.startswith("server.")]:
            del sys.modules[k]
        sys.modules.update(saved)
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def lock_panel():
    """Locks and jobs panel (task 107): the job runner's lanes beside the shared locks and their queues, joined. Live from
    the bench PC's view server (Server-Sent Events) when it runs; otherwise the snapshot taken here at build time,
    labelled as not live. Built away from the bench PC (no lock dir), there is no snapshot. Read-only."""
    try:
        lockview = _load_lockview()
    except Exception as exc:   # engine without task 107: say so rather than show nothing
        return (f'<section id="locks"><h2>Locks and jobs</h2><div class="blocked"><b>Blocked:</b> no view, the engine at '
                f'{esc(str(VIEW_ROOT))} has no kindling/lockview.py ({esc(type(exc).__name__)}).</div></section>'), ""
    snap = None   # task 108: no build-time lock or session snapshot (wall-clock state); the static page stays reproducible
    # Steven 2026-12-11: "the top part is still wasted": a compact strip (counts, a one-line bench, the sessions waiting
    # on him), with everything else folded, above the board. Actions (reply, playtest, review) come from the view server.
    acss, ajs = getattr(lockview, "ACTIONS_CSS", ""), getattr(lockview, "ACTIONS_JS", "")
    css = "<style>" + lockview.CSS + acss + "</style>"
    html_ = (f'{css}<section id="locks" class="strip" aria-label="Bench and sessions"><div id="kmlocks" class="kmv" data-compact="1">Loading...</div></section>')
    # The page served by the dashboard server itself (any local port but the static preview's) talks to that server.
    base = ("var kmBase=(function(l){return /^(127\\.0\\.0\\.1|localhost)$/.test(l.hostname)&&l.port&&l.port!=='8772'"
            f"?l.origin:{json.dumps(LOCK_VIEW)}}})(location);")
    js = ("<script>" + base + ajs + ("kmAct.init(kmBase);" if ajs else "") + lockview.RENDER_JS + lockview.STREAM_JS +
          f"kmStream(document.getElementById('kmlocks'), kmBase, {json.dumps(snap)});</script>")
    return html_, js


# Standards S1 to S9 and experiments E1 to E9 come from the engine repo's docs/aaa-workflow-plan.md tables (one source).
# Experiment state comes from the queue task whose title starts with the experiment number.
PLAN = ROOT / "docs/aaa-workflow-plan.md"
AFTER = {"E2": ["E1"], "E3": ["E2"], "E5": ["E3"], "E6": ["E3"], "E8": ["E5", "E7"]}  # order, as drawn on engine/pipeline.html


def plan_table(first_col):
    rows = []
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        if re.match(rf"^\| {first_col}\d \|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not any(r[0] == cells[0] for r in rows):
                rows.append(cells)
    return rows


sys.path.insert(0, str(SITE))
from server.queue_state import (OPEN_DECISIONS, EPICS, EPIC_OF, EPICS_PROPOSED, EPIC_PROPOSED_OF, classify,  # noqa: E402
                                ORDER, parse_queue)
from server import queue_state as QS  # noqa: E402


def read_queue():
    return QS.read_queue(ROOT)


def clip(s, n):
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def esc(s):
    return html.escape(s, quote=True)


def main():
    sys.path.insert(0, str(SITE / "tools"))
    import site_lib as S
    text = read_queue()
    tasks, decisions = parse_queue(text)
    if not tasks:   # fail closed: an empty queue would read as "nothing to do"
        raise SystemExit(f"no tasks parsed from {QUEUE}; the queue format changed? Not writing an empty dashboard.")
    by_n = {t["n"]: t for t in tasks}
    try:
        commit = subprocess.check_output(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cd", "--date=format:%Y-%m-%d %H:%M"], text=True).strip()
    except Exception:
        commit = "unknown"
    reports = {p.name for p in (ROOT / "reports").glob("*.md")}
    chip = lambda k: S.chip(k, "work")

    counts = {k: sum(1 for t in tasks if t["k"] == k) for k in ORDER}
    total = len(tasks)
    needs = [t for t in tasks if t["k"] in ("steven", "review")]
    # Steven's ranked to-do: the "## Steven's to-do" section the chat integrator keeps in the queue (2026-11-29).
    todo = QS.parse_todo(text)
    KIND = {"play": "Play", "score": "Score", "rule": "Rule", "create": "Create", "accept": "Accept", "decide": "Decide"}
    def md(x):
        x = esc(x)
        return re.sub(r"`([^`]+)`", r"<code>\1</code>", x)
    todo_html = "".join(f'<li class="todo"><span class="n">{i}</span><span><b class="tk">{KIND.get(k, k.title())}</b> {md(w)}</span>'
                        f'<em>Why you: {md(y[:1].upper() + y[1:])}</em></li>' for i, (k, w, y) in enumerate(todo, 1))
    needs_html = "".join(f'<li id="N{t["n"]}"><span class="n">T{t["n"]}</span><span>{esc(t["title"])} {chip(t["k"])}</span><em>{esc(clip(t["status"], 160))}</em></li>' for t in needs)

    exp_html = ""
    for e, name, who, inp, done, spend in plan_table("E"):
        owner, _, judges = who.partition(";")
        t = next((t for t in tasks if re.match(rf"{e}\b", t["title"])), None)
        k = t["k"] if t else "blocked"
        after = AFTER.get(e)
        exp_html += (f'<li class="xp" id="{e.lower()}"><div class="xh"><b>{e}</b>{chip(k)}</div><h3>{esc(name)}</h3>'
                     f'<p class="o">{esc(owner.strip())}' + (f"; judged by {esc(judges.strip())}" if judges.strip() else "") +
                     (f'; after {", ".join(after)}' if after else "") + (f'; <a href="#T{t["n"]}">task {t["n"]}</a>' if t else "") + '</p>'
                     f'<p class="done-when"><b>Done when:</b> {esc(done)}</p><p class="o">Spend: {esc(spend)}</p></li>')

    steps_html = ""
    for i, name, key in STEPS:
        rep = sorted(r for r in reports if re.match(key + r"[a-z]?-\d", r))
        ok = bool(rep) and i < 10
        part = i == 10 and any(r.startswith("step10") for r in reports)
        cls = "done" if ok else ("active" if part else "ready")
        note = (", ".join(rep[:3])) if rep else "not started"
        steps_html += f'<li><span><b>{esc(name)}</b><span class="small">{esc(note)}</span></span>{chip(cls)}</li>'

    std_html = "".join(f'<tr><td class="num">{esc(n)}</td><td>{esc(name)}</td><td>{esc(o)}</td><td class="stl">{esc(w)}</td><td><span class="small">Not started</span></td></tr>' for n, name, o, w in plan_table("S"))

    def row(t):
        if t["est"]:  # the time and cost lead the line; the full line (who waits, basis) is the hover text
            est = f'<span title="{esc(t["est"])}">{esc(clip(t["est"], 90))}</span>'
        else:
            est = "" if t["k"] == "done" else '<span class="small">not estimated</span>'
        return (f'<tr id="T{t["n"]}" data-k="{t["k"]}"><td class="num">T{t["n"]}</td><td class="ep">{esc(t["epic"])}</td><td>{esc(t["title"])}</td>'
                f'<td>{chip(t["k"])}</td><td class="stl">{est}</td><td class="stl">{esc(clip(t["status"], 160))}</td></tr>')
    open_tasks = [t for t in tasks if t["k"] in ("active", "ready", "blocked", "parked")]
    pm = re.search(r"^Priority order[^:\n]*: ([\d, ]+)$", text, re.M)
    prio = [int(x) for x in re.findall(r"\d+", pm.group(1))] if pm else []
    rank = {n: i for i, n in enumerate(prio)}
    open_tasks.sort(key=lambda t: (rank.get(t["n"], 999), ["active", "ready", "blocked", "parked"].index(t["k"]), t["n"]))
    filters = "".join(f'<button type="button" data-k="{k}" aria-pressed="false">{chip(k)} <b>{counts[k]}</b></button>' for k in ("active", "steven", "review", "ready", "blocked", "parked") if counts[k])
    rows = "".join(row(t) for t in open_tasks)
    # Agile board (Steven 2026-12-11): epics on the left, the selected epic's tasks on the right. Every task that is
    # not done, in state order (in progress, needs Steven, to accept, ready, waiting, parked), then priority.
    BOARD_K = ["active", "steven", "review", "ready", "blocked", "parked"]
    board_tasks = [t for t in tasks if t["k"] in BOARD_K]
    board_tasks.sort(key=lambda t: (BOARD_K.index(t["k"]), rank.get(t["n"], 999), t["n"]))
    epics = {}
    for t in board_tasks:
        epics.setdefault(t["epic"], []).append(t)
    def epic_key(e):
        ts = epics[e]
        return (e == "Unsorted", min(BOARD_K.index(t["k"]) for t in ts), min(rank.get(t["n"], 999) for t in ts), e)
    epic_names = sorted(epics, key=epic_key)
    n_prop = sum(1 for t in board_tasks if t["proposed"])
    def bar(ts):
        return "".join(f'<i class="k-{k}" style="flex:{sum(1 for t in ts if t["k"] == k)}" title="{sum(1 for t in ts if t["k"] == k)} {k}"></i>' for k in BOARD_K if any(t["k"] == k for t in ts))
    epic_list = f'<li><button type="button" data-epic="" aria-pressed="false"><span class="en">All epics</span><span class="ec">{len(board_tasks)}</span><span class="eb">{bar(board_tasks)}</span></button></li>' + "".join(
        f'<li><button type="button" data-epic="{esc(e)}" aria-pressed="false"><span class="en">{esc(e)}'
        f'{(" <span class=small>(proposed)</span>" if all(t["proposed"] for t in epics[e]) else " <span class=small>(partly proposed)</span>") if any(t["proposed"] for t in epics[e]) else ""}</span>'
        f'<span class="ec">{len(epics[e])}</span><span class="eb">{bar(epics[e])}</span></button></li>' for e in epic_names)
    def brow(t):
        est = f'<span title="{esc(t["est"])}">{esc(clip(t["est"], 70))}</span>' if t["est"] else '<span class="small">not estimated</span>'
        return (f'<tr class="trow" data-epic="{esc(t["epic"])}" data-k="{t["k"]}" data-task="{t["n"]}" aria-expanded="false"><td class="num">T{t["n"]}</td>'
                f'<td><button type="button" class="xpand" aria-label="Expand task {t["n"]}">&#9656;</button><span title="{esc(clip(t["status"], 300))}">{esc(t["title"])}</span>'
                f'{"<br><span class=prop>epic proposed: " + esc(t["epic"]) + "</span>" if t["proposed"] else ""}</td>'
                f'<td>{chip(t["k"])}</td><td class="stl">{esc(clip(t["owner"], 60)) or "<span class=small>none named</span>"}</td><td class="stl">{est}</td>'
                f'<td class="acts"><button type="button" class="kbtn" data-act="playtest" data-task="{t["n"]}" data-title="{esc(t["title"])}">Playtest</button>'
                f'<button type="button" class="kbtn" data-act="review" data-task="{t["n"]}" data-title="{esc(t["title"])}">Review</button></td></tr>')
    board_rows = "".join(brow(t) for t in board_tasks)
    first_epic = epic_names[0] if epic_names else ""
    done_tasks = [t for t in tasks if t["k"] == "done"]
    archive = "".join(row(t) for t in done_tasks)
    dec_html = "".join(f"<li>{esc(re.sub(r'[*`]', '', d))[:420]}</li>" for d in reversed(decisions))
    thead = '<thead><tr><th>ID</th><th>Epic</th><th>Task</th><th>State</th><th>Estimate (time, cost)</th><th>Status line</th></tr></thead>'
    n_est = sum(1 for t in open_tasks if t["est"])

    locks_html, locks_js = lock_panel()
    # Task 108: one ranked Needs-you list feeds the Jobs section, Needs Steven, the counts and the tab title.
    jn = static_jobs()
    GT = jn["group_titles"]
    needs_html = "".join(f'<li class="todo"><span class="n">{c["no"]}</span><span><b class="tk">{esc(GT[c["group"]])}</b> {md(c["action"])}</span>'
                         f'<em>Why you: {md(c["why"])}. Waiting costs: {md(c["cost"])}</em></li>' for c in jn["cards"])
    needs_blocked = "".join(f'<div class="blocked"><b>Blocked: {esc(x["name"])}</b> {esc(x["reason"])}</div>' for x in jn["sources"] if not x["ok"])
    jobs_snap = {"needs": jn, "snapshot_of": f"the queue at commit {commit}", "steven_token": {}}
    jobs_html = ('<link rel="stylesheet" href="shared/jobs.css"><section id="jobs" aria-label="Jobs"><div id="kmjobs">'
                 '<p class="jsnap">Loading Jobs...</p></div></section>')
    jobs_js = (f'<script src="shared/jobs.js"></script><script>window.kmTitleOwner=true;'
               f'kmJobs.init(document.getElementById("kmjobs"), kmBase, {json.dumps(jobs_snap)});</script>')
    body = f"""{jobs_html}
{locks_html}
<section id="alltasks"><h2>Open tasks <span class="cnt">{len(board_tasks)}</span></h2>
<div class="board"><ul class="epics" role="group" aria-label="Epics">{epic_list}</ul>
<div class="bright"><div class="filters" role="group" aria-label="Filter by state">{filters}</div>
<div class="tablewrap"><table class="t" id="tasks"><thead><tr><th>ID</th><th>Task</th><th>State</th><th>Owner</th><th>Estimate (time, cost)</th><th>Actions</th></tr></thead><tbody>{board_rows}</tbody></table></div></div></div>
<p class="small">Click a task to expand it (its whole file, session, reports and your guidance); click again to fold. Pick an epic on the left; its tasks are on the right, in progress first, then waiting on you, to accept, ready, waiting on other work and parked. Hover a title for its status line, an estimate for its basis ({sum(1 for t in board_tasks if t["est"])} of {len(board_tasks)} estimated). Playtest launches a build named in the task's reports (or the latest main build) when the bench is free; Review opens the task's images and videos for a pass, keep or redo note. Both need the view server on the bench PC and ask before acting. Queue commit {esc(commit)}; Claude Code's own status edits stay uncommitted, so rows it is working on can lag. Builds and merges: <a href="dev-builds.html">Builds</a>.</p>
{f'<p class="small propnote"><b>{n_prop} tasks had no epic.</b> Their epic here is the coordinator\'s proposal (marked "epic proposed"), not a decision: confirm or move them, and the queue gets an <code>Epic:</code> line.</p>' if n_prop else ''}</section>
<div class="counts"><div><b>{counts["active"]}</b><span>In progress</span></div><div><b>{counts["ready"]}</b><span>Ready to start</span></div><div class="steven"><b>{jn["count"]}</b><span>Need Steven</span></div><div><b>{counts["done"] + counts["review"]}</b><span>Done (of {total} tasks)</span></div></div>
<section id="needs"><h2>Needs Steven <span class="cnt">{jn["count"]}</span></h2><p class="small">The same ranked list as Jobs, Needs you, from files only (the queue's tasks and Steven's to-do, config/stevo-only.toml, watcher to-dos and blocked steps in logs/events.jsonl): blocking work first, then spend approvals, then acceptance and scores, then other decisions. Live sessions waiting on you and spend awaiting approval are added when the server runs.</p><ul class="needs ntodo">{needs_html}</ul>{needs_blocked}</section>
<section id="experiments"><h2>Experiments</h2><p class="small">The AAA PBR experiments from the engine's workflow plan (<code>docs/aaa-workflow-plan.md</code>), each with a done test and a spend cap Steven approves. State from the queue. Order: <a href="engine/pipeline.html#order">Pipeline</a>.</p><ul class="exps">{exp_html}</ul></section>
<section id="build"><h2>Engine build order</h2><p class="small">A step counts as done when its report is in the engine repo's <code>reports/</code>.</p><ol class="steps">{steps_html}</ol></section>
<section id="standards"><h2>Standards</h2><p class="small">From the workflow plan. Every later asset is judged against them; Steven approves each.</p><div class="tablewrap"><table class="t"><thead><tr><th>#</th><th>Standard</th><th>Owner</th><th>What it fixes</th><th>State</th></tr></thead><tbody>{std_html}</tbody></table></div></section>
<section id="archive"><details><summary><h2>Archive <span class="cnt">{len(done_tasks)} done</span></h2></summary>
<div class="tablewrap"><table class="t">{thead}<tbody>{archive}</tbody></table></div></details></section>
<section id="decisions"><h2>Latest decisions</h2><ul class="dec">{dec_html}</ul></section>
<p class="small">Built by <code>tools/build_dev_dashboard.py</code> from KindlingEngine <code>handover/queue/</code> (header and <code>tasks/</code>), <code>docs/aaa-workflow-plan.md</code> and <code>reports/</code>.</p>"""
    script = """<style>
.band-in{padding:8px 28px 10px}.band h1{font-size:30px;max-width:none}.seam{height:8px}
.shell.has-tree{grid-template-columns:1fr;padding-top:8px}.shell>.tree{display:none}.shell:not(:has(main)){display:none}
#locks.strip{margin:0 0 6px;padding:0;border:0}.strip .kmv .attn{margin:0 0 4px}.strip .kmv .state{margin:0 0 2px}
#alltasks{padding-top:6px}#tasks tr.trow{cursor:pointer}#tasks tr.trow:hover td{background:#1d6fd608}
#tasks .xpand{border:0;background:none;cursor:pointer;padding:0 4px 0 0;font-size:12px;color:#666;transition:transform .15s}
#tasks tr[aria-expanded=true] .xpand{transform:rotate(90deg);color:#1d6fd6}#tasks tr.detrow>td{padding:0;max-width:0;white-space:normal}#alltasks h2{margin:2px 0 8px;font-size:26px}#alltasks td.acts{white-space:nowrap}
main#main-content{padding-top:10px}
#alltasks .board{display:grid;grid-template-columns:minmax(200px,260px) 1fr;gap:16px;align-items:start}
@media(max-width:760px){#alltasks .board{grid-template-columns:1fr}}
#alltasks ul.epics{list-style:none;margin:0;padding:0;position:sticky;top:8px}
#alltasks ul.epics button{display:grid;grid-template-columns:1fr auto;gap:2px 8px;width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:8px;padding:6px 9px;margin:0 0 3px;cursor:pointer;font:inherit;color:inherit}
#alltasks ul.epics button:hover{border-color:#8885}
#alltasks ul.epics button[aria-pressed=true]{border-color:#8889;background:#8881;font-weight:600}
#alltasks .ec{color:#888;font-size:12.5px}#alltasks .eb{grid-column:1/3;display:flex;height:5px;border-radius:3px;overflow:hidden;background:#8882}
#alltasks .eb i{display:block}.k-active{background:#2a7}.k-steven{background:#f08a00}.k-review{background:#7a5cc7}.k-ready{background:#3b82f6}.k-blocked{background:#b0a060}.k-parked{background:#aaa}
#alltasks .prop{font-size:12px;color:#8a6d00;border:1px dashed #b9952c;border-radius:6px;padding:0 5px}
#alltasks .propnote{border-left:3px solid #b9952c;padding-left:8px}
@media (max-width:600px){nav.ksn{max-width:100vw;overflow-x:auto}
 .kmv table.slist,.kmv table.slist tbody,.kmv table.slist tr{display:block;width:100%}
 .kmv table.slist td{display:inline-block;padding:2px 6px 2px 0;border:0}.kmv table.slist tr{border-bottom:1px solid #8883;padding:4px 0}
 .kmv .kbtn{min-height:44px;padding:0 14px;margin-left:0}.kmv table.slist td.kla{display:block;text-align:left}
 #alltasks .board{display:block!important}#alltasks .board .epics{position:static;width:auto;min-width:0;max-width:100%;margin-bottom:10px}#alltasks .epics button{width:100%;min-width:0}#alltasks .epics .en{white-space:normal;min-width:0}#alltasks .tablewrap{max-width:100%;overflow-x:auto}}
</style><script>
(function(){
var eb=[].slice.call(document.querySelectorAll('#alltasks ul.epics button')),bs=[].slice.call(document.querySelectorAll('#alltasks .filters button')),
    rs=[].slice.call(document.querySelectorAll('#tasks tbody tr')),ep=null,k=null;
function draw(){rs.forEach(function(r){r.hidden=(ep&&r.dataset.epic!==ep)||(k&&r.dataset.k!==k);
  var n=r.nextElementSibling; if(n&&n.classList.contains('detrow')) n.hidden=r.hidden;});
  eb.forEach(function(b){b.setAttribute('aria-pressed',String((b.dataset.epic||null)===ep))});
  bs.forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.k===k));
    var c=rs.filter(function(r){return (!ep||r.dataset.epic===ep)&&r.dataset.k===b.dataset.k}).length;
    b.querySelector('b').textContent=c; b.style.display=(!c&&b.dataset.k!==k)?'none':'';});}
eb.forEach(function(b){b.addEventListener('click',function(){ep=b.dataset.epic||null;try{localStorage.kmEpic=ep||''}catch(e){};draw()})});
bs.forEach(function(b){b.addEventListener('click',function(){k=(k===b.dataset.k)?null:b.dataset.k;draw()})});
document.getElementById('tasks').addEventListener('click',function(ev){var a=ev.target.closest('[data-act]');
  if(a){ if(window.kmAct) window.kmAct[a.dataset.act](a.dataset.task,a.dataset.title); return; }
  // Steven 2026-12-11: "let me expand each task, with more details and I can respond with my guidance."
  var r=ev.target.closest('tr.trow'); if(!r||ev.target.closest('a,textarea,.detrow')) return;
  var n=r.nextElementSibling;
  if(n&&n.classList.contains('detrow')){ n.remove(); r.setAttribute('aria-expanded','false'); return; }
  n=document.createElement('tr'); n.className='detrow'; n.innerHTML='<td colspan="6"><div class="kdet"></div></td>'; r.after(n);
  r.setAttribute('aria-expanded','true');
  if(window.kmAct) window.kmAct.detail(r.dataset.task, n.querySelector('.kdet'));
  else n.querySelector('.kdet').textContent='Task details need the view server.';});
var saved=null;try{saved=localStorage.kmEpic}catch(e){}
ep=(saved!=null&&(saved===''||eb.some(function(b){return b.dataset.epic===saved})))?(saved||null):(FIRST||null);draw();
})();
</script>""".replace("FIRST", json.dumps(first_epic)) + locks_js + jobs_js
    S.write("dev-dashboard.html", body, scripts=script, otp=False)
    summary = {"commit": commit, "needs_you": jn["count"], "todo": [{"kind": k, "what": w} for k, w, _ in todo], "needs": [{"n": t["n"], "title": t["title"], "k": t["k"]} for t in needs],
               "counts": counts, "total": total}
    (SITE / "shared" / "dev-summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {total} tasks from {QUEUE}")


if __name__ == "__main__":
    main()
