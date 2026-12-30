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
    # Steven 2026-12-12: "combine locks and bench into one ... remove "waiting for you", "new reply", "working", "stale"
    # list from bench." The bench panel is now jobs.js's (from /api/jobs); lockview gives the actions and dialogs only.
    html_ = css
    # The page served by the dashboard server itself (any local port but the static preview's) talks to that server.
    base = ("var kmBase=(function(l){return /^(127\\.0\\.0\\.1|localhost)$/.test(l.hostname)&&l.port&&l.port!=='8772'"
            f"?l.origin:{json.dumps(LOCK_VIEW)}}})(location);")
    js = "<script>" + base + ajs + ("kmAct.init(kmBase);" if ajs else "") + "</script>"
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


# Steven 2026-12-12, "focus on the dashboard. ui like this:": his wireframe (a top bar of four tabs: Kindling, Workflow
# Engine, Discovery Game, Blog; a sidebar with Dashboard first; Open tasks in the centre; Queued and running on the
# right) in the look of his style reference (shared/wf.css). The page has its own top bar, so the site bar
# (sitenav.js) and the site band are not loaded here; the tabs link the site's existing spaces.
def _ic(d):
    return f'<svg class="wf-ic" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{d}</svg>'


SIDE = [("General", [("Now", "#/", _ic('<rect x="3" y="3" width="6" height="6" rx="1.5"/><rect x="11" y="3" width="6" height="6" rx="1.5"/><rect x="3" y="11" width="6" height="6" rx="1.5"/><rect x="11" y="11" width="6" height="6" rx="1.5"/>'), "dashboard"),
                     ("Milestones", "#/milestones", _ic('<path d="M5 18V3"/><path d="M5 4h10l-2.5 3.5L15 11H5"/>'), "milestones"),
                     ("Asset generation", "#/assets", _ic('<rect x="2" y="3" width="5" height="4" rx="1"/><rect x="13" y="3" width="5" height="4" rx="1"/><rect x="13" y="13" width="5" height="4" rx="1"/><path d="M7 5h6M15.5 7v6"/>'), "assets"),
                     ("To judge", "#/judge", _ic('<path d="M10 3v14M5 17h10M4 7h12M4 7l-2 5a2.2 2.2 0 0 0 4 0zM16 7l-2 5a2.2 2.2 0 0 0 4 0z"/>'), "judge"),
                     ("Decisions", "#/decisions", _ic('<circle cx="10" cy="10" r="7"/><path d="M7 10.2l2 2 4-4.4"/>'), "decisions"),
                     ("Builds to play", "#/playtests", _ic('<path d="M6 4.5v11l9-5.5z"/>'), "play")]),
        ("Work", [("Open tasks", "#/tasks", _ic('<path d="M7 5h10M7 10h10M7 15h10"/><circle cx="3.5" cy="5" r=".8"/><circle cx="3.5" cy="10" r=".8"/><circle cx="3.5" cy="15" r=".8"/>'), "tasks"),
                  ("Queued and running", "#/queue", _ic('<path d="M3 6h14M3 10h9M3 14h5"/><circle cx="15" cy="14" r="2.5"/>'), "queue"),
                  ("Builds", "#/builds", _ic('<path d="M10 3l7 4-7 4-7-4z"/><path d="M3 11l7 4 7-4"/><path d="M3 15l7 4 7-4"/>'), "builds"),
                  ("Branches", "#/branches", _ic('<circle cx="6" cy="4.5" r="1.8"/><circle cx="6" cy="15.5" r="1.8"/><circle cx="14" cy="7" r="1.8"/><path d="M6 6.3v7.4M14 8.8c0 3-8 2.5-8 4.9"/>'), "")]),
        ("Reference", [("History", "#/history", _ic('<circle cx="10" cy="10" r="7"/><path d="M10 6v4l3 2"/>'), "history"),
                       ("Standards", "#/standards", _ic('<path d="M4 16V4h12v12z"/><path d="M7 8h6M7 12h4"/>'), "standards"),
                       ("Archive", "#/archive", _ic('<rect x="3" y="4" width="14" height="4" rx="1"/><path d="M4.5 8v8h11V8M8 11h4"/>'), "archive"),
                       ("Builds and merges", "dev-builds.html", _ic('<path d="M10 3l7 4-7 4-7-4z"/><path d="M3 11l7 4 7-4"/>'), ""),
                       ("How this works", "#/howto", _ic('<circle cx="10" cy="10" r="7"/><path d="M8 8a2 2 0 1 1 2.6 1.9c-.4.2-.6.5-.6 1v.6M10 14h.01"/>'), "howto")])]


def wf_page(centre, right, scripts, n_need):
    sys.path.insert(0, str(SITE / "tools"))
    import site_lib as S
    side = ""
    for grp, items in SIDE:
        side += f'<p class="wf-grp">{esc(grp)}</p>'
        for name, href, ic, key in items:
            cur = ' aria-current="page"' if name == "Now" else ""
            extra = f' data-side="{key}"' if key else ""
            n = f'<span class="wf-n" data-n="{key}"></span>' if key in ("dashboard", "decisions", "judge") else ""
            side += f'<a href="{href}"{cur}{extra}{' data-page="' + key + '"' if href.startswith("#/") else ""}>{ic}<span>{esc(name)}</span>{n}</a>'
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Workflow Engine | Kindling</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{S.FONT}" rel="stylesheet">
<link rel="stylesheet" href="shared/site.css"><link rel="stylesheet" href="shared/jobs.css"><link rel="stylesheet" href="shared/wf.css">
<script src="shared/lightbox.js" defer></script>
</head>
<body class="wf">
<a class="skip" href="#main-content">Skip to content</a>
<header class="wf-top"><a class="wf-logo" href="index.html"><span class="wf-mark" aria-hidden="true">K</span>Kindling</a>
<nav class="wf-tabs" aria-label="Kindling spaces"><a href="dev-dashboard.html" aria-current="page">Workflow Engine</a><a href="discovery/index.html">Discovery Game</a><a href="blog/index.html">Blog</a></nav>
<div class="wf-topr" id="wftop"></div></header>
<div class="wf-shell" id="jobs">
<nav class="wf-side" aria-label="Dashboard">{side}<p class="wf-sidefoot">Live state and actions need the dashboard server on the bench PC (<code>python -m server</code>).</p></nav>
<main id="main-content">
{centre}
</main>
<aside class="wf-right" aria-labelledby="queued">
{right}
</aside>
</div>
{scripts}</body></html>
'''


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
    # one count (clean-up 2026-12-15): "Needs you" is only the Now list; a task's own state reads "Waiting on Steven"
    chip = lambda k: S.chip(k, "work", "Waiting on Steven" if k == "steven" else None)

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

    plan_lines = PLAN.read_text(encoding="utf-8").splitlines()
    def plan_line(code):
        return next((i for i, l in enumerate(plan_lines, 1) if l.startswith(f"| {code} |")), None)
    # Steven 2026-12-11: "absorb experiments into the epics list". Each experiment is a board card: on its open task's
    # row as a badge, or a row of its own (no task yet, or its task is done) under its task's epic, else AAA pipeline.
    exps = []
    for e, name, who, inp, done, spend in plan_table("E"):
        owner, _, judges = who.partition(";")
        t = next((t for t in tasks if re.match(rf"{e}\b", t["title"])), None)
        exps.append({"e": e, "name": name, "owner": owner.strip(), "judges": judges.strip(), "input": inp, "done": done,
                     "spend": spend, "t": t, "after": AFTER.get(e, []), "line": plan_line(e)})
    exp_of = {x["t"]["n"]: x for x in exps if x["t"]}

    # Steven 2026-12-11: "add more about standards". Per standard: what it requires, its source, the measured value
    # against its bar, its status, the last check and what it gates. No standard has a measurement source yet
    # (config/standards.toml, named by the dashboard v2 spec, does not exist), so nothing is passing or failing.
    std_src = ROOT / "config" / "standards.toml"
    std_rows = ""
    for code, name, o, w in plan_table("S"):
        sec = re.search(r"section (\d+\.\d+)", w)
        gates = [t for t in tasks if re.search(rf"\b{code}\b", t["title"] + " " + t["status"])]
        gx = [x for x in exps if re.search(rf"\b{code}\b", x["name"])]
        gate_html = ", ".join([f'<a href="#T{t["n"]}">T{t["n"]}</a> {chip(t["k"])}' for t in gates] +
                              [f'{x["e"]}' + (f' (<a href="#T{x["t"]["n"]}">T{x["t"]["n"]}</a>)' if x["t"] else " (no task yet)") for x in gx if not x["t"] or x["t"] not in gates])
        src = f'docs/aaa-workflow-plan.md line {plan_line(code)}, section 2' + (f', detail in section {sec.group(1)}' if sec else "")
        measured = ('<td class="stl"><span class="small">No measurement recorded; no numeric bar written yet</span></td>'
                    '<td><span class="stdst">Unmeasured</span></td><td class="stl"><span class="small">None recorded</span></td>'
                    if std_src.exists() else "")   # while nothing is measured these columns are all empty: hidden
        std_rows += (f'<tr><td class="num">{esc(code)}</td><td><b title="Source: {esc(src)}">{esc(name)}</b><br><span class="small">Owner: {esc(o)}'
                     f' &middot; <code>{esc(src)}</code></span></td>'
                     f'<td class="stl">{esc(w)}</td>' + measured +
                     f'<td class="stl">{gate_html or "<span class=small>no task names it</span>"}</td></tr>')
    std_note = ("" if std_src.exists() else
                f'<div class="blocked"><b>Unmeasured:</b> no standard has a measurement source. <code>config/standards.toml</code> '
                f'(named by the dashboard v2 spec) does not exist, so there are no bars or checks to read; nothing here is estimated.</div>')
    n_std = len(plan_table("S"))
    std_head = ('<th>#</th><th>Standard</th><th>Requires</th>' +
                ('<th>Measured vs bar</th><th>Status</th><th>Last check</th>' if std_src.exists() else '') + '<th>Gates</th>')
    std_line = ("" if std_src.exists() else
                f'<p class="stdline"><b>{n_std} standards, none measured:</b> no <code>config/standards.toml</code>. '
                f'Open the table for what each requires, its source and the tasks it gates.</p>')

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
    # Task 108: one ranked Needs-you list feeds the board markers, the slim line in Jobs, the counts and the tab title.
    jn = static_jobs()
    need_by = {}
    for c in jn["cards"]:
        if c.get("task") is not None:
            need_by.setdefault(c["task"], []).append(c)
    n_need = sum(1 for t in tasks if t["k"] in ("active", "steven", "review", "ready", "blocked", "parked") and t["n"] in need_by)
    filters = f'<button type="button" data-k="needyou" aria-pressed="false"><span class="jneed">Has something for you</span> <b>{n_need}</b></button>' + "".join(f'<button type="button" data-k="{k}" aria-pressed="false">{chip(k)} <b>{counts[k]}</b></button>' for k in ("active", "steven", "review", "ready", "blocked", "parked") if counts[k])
    rows = "".join(row(t) for t in open_tasks)
    # Agile board (Steven 2026-12-11): epics on the left, the selected epic's tasks on the right. Every task that is
    # not done, in state order (in progress, needs Steven, to accept, ready, waiting, parked), then priority.
    BOARD_K = ["active", "steven", "review", "ready", "blocked", "parked"]
    board_tasks = [t for t in tasks if t["k"] in BOARD_K]
    # Steven 2026-12-14: "the queued list should be prioritized to now/next/later". Open tasks under Now, Next, Later
    # (no Priority line: Later), each in order.txt order (the queue's own order); parked tasks stay last as before.
    PRIO = ["now", "next", "later"]
    qpos_of = {t["n"]: i for i, t in enumerate(tasks)}
    def prio_of(t):
        return t.get("prio") or "later"
    board_tasks.sort(key=lambda t: (t["k"] == "parked", PRIO.index(prio_of(t)) if t["k"] != "parked" else 0,
                                    qpos_of[t["n"]] if t["k"] != "parked" else (rank.get(t["n"], 999), t["n"])))
    # Items per epic: open tasks, experiments without an open task, and the needs-Steven items that are not tasks
    # (Steven 2026-12-11: "remove the "needs steven" block, instead add this to the Open tasks block, as an item"),
    # which live under "Decisions"; Jobs fills that epic from the same ranked list as the tab title.
    KO = BOARD_K + ["done"]
    epics = {}
    for t in board_tasks:
        epics.setdefault(t["epic"], []).append(t)
    for x in exps:
        if not x["t"] or x["t"]["k"] not in BOARD_K:
            epics.setdefault(x["t"]["epic"] if x["t"] else "AAA pipeline", []).append(
                {"n": -1, "k": x["t"]["k"] if x["t"] else "blocked", "proposed": False})
    n_dec = sum(1 for c in jn["cards"] if c.get("task") is None and c["kind"] != "session") + sum(1 for x in jn["sources"] if not x["ok"])
    epics["Decisions"] = epics.get("Decisions", []) + [{"n": -1, "k": "steven", "proposed": False}] * n_dec
    def epic_key(e):
        ts = epics[e] or [{"n": -1, "k": "steven"}]
        return (e == "Unsorted", e != "Decisions", min(KO.index(t["k"]) for t in ts), min(rank.get(t["n"], 999) for t in ts), e)
    epic_names = sorted(epics, key=epic_key)
    n_prop = sum(1 for t in board_tasks if t["proposed"])
    def bar(ts):
        return "".join(f'<i class="k-{k}" style="flex:{sum(1 for t in ts if t["k"] == k)}" title="{sum(1 for t in ts if t["k"] == k)} {k}"></i>' for k in KO if any(t["k"] == k for t in ts))
    epic_list = f'<li><button type="button" data-epic="" aria-pressed="false"><span class="en">All epics</span><span class="ec">{sum(len(v) for v in epics.values())}</span><span class="eb">{bar([t for v in epics.values() for t in v])}</span></button></li>' + "".join(
        f'<li><button type="button" data-epic="{esc(e)}" aria-pressed="false"><span class="en">{esc(e)}'
        f'{(" <span class=small>(proposed)</span>" if all(t["proposed"] for t in epics[e]) else " <span class=small>(partly proposed)</span>") if any(t["proposed"] for t in epics[e]) else ""}</span>'
        f'<span class="ec">{len(epics[e])}</span><span class="eb">{bar(epics[e])}</span></button></li>' for e in epic_names)
    def qpos(n):
        return (f'<br><span class="qpos" title="Position {rank[n] + 1} in the queue\'s priority order">#{rank[n] + 1}</span>' if n in rank else "")
    def xbadge(x):
        tip = f'{x["e"]}: {x["name"]}. Done when: {x["done"]} Spend: {x["spend"]}.' + (f' After {", ".join(x["after"])}.' if x["after"] else "")
        return f' <span class="xbadge" title="{esc(tip)}">Experiment {x["e"]}</span>'
    def brow(t):
        cs = need_by.get(t["n"], [])
        tip = "\n".join(c["action"] + " (why you: " + c["why"] + ")" for c in cs)
        mark = (' <span class="jneed" title="' + esc(tip) + '">Needs you</span>') if cs else ""
        if t.get("sent_back"):
            mark += f' <span class="sentback" title="{esc("Steven sent it back: " + t["sent_back"])}">Sent back</span>'
        if t["n"] in exp_of:
            mark += xbadge(exp_of[t["n"]])
        est = f'<span title="{esc(t["est"])}">{esc(clip(t["est"], 70))}</span>' if t["est"] else '<span class="small">not estimated</span>'
        return (f'<tr class="trow{" needyou" if cs else ""}" id="T{t["n"]}" data-epic="{esc(t["epic"])}" data-k="{t["k"]}" data-task="{t["n"]}" data-prio="{"parked" if t["k"] == "parked" else prio_of(t)}" aria-expanded="false"><td class="num">T{t["n"]}{qpos(t["n"])}</td>'
                f'<td><button type="button" class="xpand" aria-label="Expand task {t["n"]}">&#9656;</button><span title="{esc(clip(t["status"], 300))}">{esc(t["title"])}</span>{mark}'
                f'{"<br><span class=prop>epic proposed: " + esc(t["epic"]) + "</span>" if t["proposed"] else ""}</td>'
                f'<td>{chip(t["k"])}</td><td class="stl">{esc(clip(t["owner"], 60)) or "<span class=small>none named</span>"}</td><td class="stl">{est}</td>'
                f'<td class="acts">{play_btn(t)}'
                f'<button type="button" class="kbtn" data-act="review" data-task="{t["n"]}" data-title="{esc(t["title"])}">Review</button></td></tr>')
    def play_btn(t):   # 2026-12-14: a closed or discarded task offers no Play
        if t["k"] in ("done", "parked") or re.match(r"\s*(?:done|closed|discarded)\b[^.;]*\b(?:closed|discarded)\b", t.get("status") or "", re.I):
            return ""
        return (f'<button type="button" class="kbtn" data-act="playtest" data-task="{t["n"]}" '
                f'data-title="{esc(t["title"])}">Playtest</button>')

    def xrow(x):
        t = x["t"]
        k = t["k"] if t else "blocked"
        rep = sorted(r for r in reports if t and re.match(rf"{t['n']}-", r))
        detail = (f'{x["e"]}: {x["name"]}\nOwner: {x["owner"]}' + (f"; judged by {x['judges']}" if x["judges"] else "") +
                  f'\nInputs: {x["input"]}\nDone when: {x["done"]}\nSpend: {x["spend"]}' + (f'\nAfter: {", ".join(x["after"])}' if x["after"] else "") +
                  f'\nSource: docs/aaa-workflow-plan.md line {x["line"]}, section 4' +
                  (f"\nTask: T{t['n']}, {t['status']}" if t else "\nNo queue task yet.") + (f"\nResults: {', '.join(rep)}" if rep else ""))
        res = (f'<br><span class="small">Results: {esc(", ".join(rep[:3]))}</span>' if rep else "")
        return (f'<tr class="trow xrow" data-prio="exp" data-epic="{esc(t["epic"] if t else "AAA pipeline")}" data-k="{k}"' + (f' data-task="{t["n"]}"' if t else "") +
                f' data-detail="{esc(detail)}" aria-expanded="false"><td class="num">{x["e"]}' + (f'<br><span class="small">T{t["n"]}</span>' if t else "") + '</td>'
                f'<td><button type="button" class="xpand" aria-label="Expand experiment {x["e"]}">&#9656;</button><span title="{esc("Done when: " + x["done"])}">{esc(x["name"])}</span>'
                f' <span class="xbadge">Experiment</span>{res}</td><td>{chip(k) if t else "<span class=small>no task yet</span>"}</td>'
                f'<td class="stl">{esc(clip(x["owner"], 60))}</td><td class="stl"><span title="{esc(x["spend"])}">Spend: {esc(clip(x["spend"], 50))}</span></td><td class="acts"></td></tr>')
    x_rows = [x for x in exps if not x["t"] or x["t"]["k"] not in BOARD_K]
    def prio_head(g, n):
        return (f'<tr class="pgrp" data-prio="{g}"><td colspan="6"><b>{g.capitalize()}</b> <span class="small">{n} '
                f'task{"" if n == 1 else "s"}{", parked" if g == "parked" else ""}</span></td></tr>')
    board_rows, cur = "", None
    for t in board_tasks:
        g = "parked" if t["k"] == "parked" else prio_of(t)
        if g != cur:
            cur = g
            board_rows += prio_head(g, sum(1 for x in board_tasks if ("parked" if x["k"] == "parked" else prio_of(x)) == g))
        board_rows += brow(t)
    if x_rows:
        board_rows += (f'<tr class="pgrp" data-prio="exp"><td colspan="6"><b>Experiments</b> <span class="small">'
                       f'{len(x_rows)} without an open task</span></td></tr>')
    board_rows += "".join(xrow(x) for x in x_rows)
    first_epic = epic_names[0] if epic_names else ""
    done_tasks = [t for t in tasks if t["k"] == "done"]
    archive = "".join(row(t) for t in done_tasks)
    thead = '<thead><tr><th>ID</th><th>Epic</th><th>Task</th><th>State</th><th>Estimate (time, cost)</th><th>Status line</th></tr></thead>'
    n_est = sum(1 for t in open_tasks if t["est"])

    locks_html, locks_js = lock_panel()
    jobs_snap = {"needs": jn, "snapshot_of": f"the queue at commit {commit}", "steven_token": {},
                 "counts": {"active": counts["active"], "ready": counts["ready"],
                            "done": counts["done"] + counts["review"], "total": total}}
    jobs_html = ('<div id="kmjobs"><p class="jsnap">Loading Jobs...</p></div>'
                 '<section id="kmbuilds" class="wf-card" data-pg="builds"><p class="small">Loading...</p></section>'
                 '<section id="kmmilestones" class="wf-card ms" data-pg="milestones"><p class="small">Loading...</p></section>'
                 '<section id="kmassets" class="wf-card ag" data-pg="assets"><p class="small">Loading...</p></section>')
    jobs_js = (f'<script src="shared/jobs.js"></script><script>window.kmTitleOwner=true;'
               f'kmJobs.init(document.getElementById("kmjobs"), kmBase, {json.dumps(jobs_snap)}, document.getElementById("kmjobsR"), document.getElementById("kmjobsT"));</script>'
               '<script src="shared/builds.js"></script><script>kmBuilds.init(document.getElementById("kmbuilds"), kmBase);</script>'
               '<script src="shared/milestones.js"></script><script>kmMilestones.init(document.getElementById("kmmilestones"), kmBase);</script>'
               '<script src="shared/assetgraph.js"></script><script>kmAssets.init(document.getElementById("kmassets"), kmBase);</script>')
    centre = f"""<div class="wf-head" id="top"><div><h1>Now</h1><p class="wf-sub">What needs you, one line each.</p></div><div class="wf-status" id="wfstatus"></div></div>
{jobs_html}
<section id="alltasks" class="wf-card" data-pg="tasks decisions"><h2>Open tasks <span class="cnt">{len(board_tasks)}</span></h2>
<div class="board"><ul class="epics" role="group" aria-label="Epics">{epic_list}</ul>
<div class="bright"><div class="filters" role="group" aria-label="Filter by state">{filters}</div>
<div class="tablewrap"><table class="t" id="tasks"><thead><tr><th>ID</th><th>Task</th><th>State</th><th>Owner</th><th>Estimate (time, cost)</th><th>Actions</th></tr></thead><tbody>{board_rows}</tbody></table></div></div></div>
{f'<p class="small propnote"><b>{n_prop} tasks had no epic.</b> Their epic here is the coordinator\'s proposal (marked "epic proposed"), not a decision: confirm or move them, and the queue gets an <code>Epic:</code> line.</p>' if n_prop else ''}</section>
<section id="standards" class="wf-card" data-pg="standards"><h2>Standards <span class="cnt">{n_std}</span></h2>{std_line}
<details class="stdfold"{'' if std_line else ' open'}><summary>{'The standards table' if std_line else 'Hide the standards table'}</summary>
<p class="small">From the workflow plan (<code>docs/aaa-workflow-plan.md</code>, section 2): every later asset is judged against them, and Steven approves each. Per standard: what it requires, where it is written (under its name; hover the name), the measured value against its bar, its status (passing, failing or unmeasured), the last check, and the tasks and experiments it gates.</p>{std_note}
<div class="tablewrap"><table class="t std"><thead><tr>{std_head}</tr></thead><tbody>{std_rows}</tbody></table></div></details></section>
<section id="archive" class="wf-card" data-pg="archive"><details><summary><h2>Archive <span class="cnt">{len(done_tasks)} done</span></h2></summary>
<div class="tablewrap"><table class="t">{thead}<tbody>{archive}</tbody></table></div></details></section>
<section id="howto" class="wf-card" data-pg="howto"><h3>Open tasks</h3>
<p><span class="jneed">Needs you</span> marks every item with something for you (hover it for what and why); items that are not tasks (Steven-only items, decisions, spend, held runs, blocked sources) are under <b>Decisions</b>. <span class="qpos">#3</span> is a task's position in the queue's priority order. Experiments from the workflow plan are cards under their epic. Click a task to expand it (its whole file, session, reports and your guidance); click again to fold. Pick an epic (on the left, or in the row above the table when the page is narrower); its tasks are listed in progress first, then waiting on you, to accept, ready, waiting on other work and parked. Hover a title for its status line, an estimate for its basis ({sum(1 for t in board_tasks if t["est"])} of {len(board_tasks)} estimated). Playtest shows only on a task that is asking you to play it now, and launches only the build that ask names (else the task's newest), when the bench is free; Review opens the task's images and videos for a pass, keep or redo note. Both need the view server on the bench PC and ask before acting. Queue commit {esc(commit)}; Claude Code's own status edits stay uncommitted, so rows it is working on can lag. Builds and merges: <a href="dev-builds.html">Builds</a>.</p><h3>Where this page comes from</h3><p >Built by <code>tools/build_dev_dashboard.py</code> from KindlingEngine <code>handover/queue/</code> (header and <code>tasks/</code>), <code>docs/aaa-workflow-plan.md</code> and <code>reports/</code>.</p><div id="howtolive"></div></section>"""
    right = (f'<h2 class="wf-rh" id="queued">Queued and running</h2>{locks_html}<div id="kmjobsT"></div>'
             '<div id="kmjobsR"><p class="small">Loading...</p></div>')
    script = """<style>
#tasks tr.pgrp td{background:#f4f1ec;border-top:2px solid #d9d2c7;padding:6px 8px;text-transform:none}#tasks tr.pgrp[data-prio=now] td{background:#fde8dc}
#alltasks{padding-top:18px}#tasks tr.trow{cursor:pointer}#tasks tr.trow:hover td{background:#1d6fd608}
#tasks .xpand{border:0;background:none;cursor:pointer;padding:0 4px 0 0;font-size:12px;color:#666;transition:transform .15s}
#tasks tr[aria-expanded=true] .xpand{transform:rotate(90deg);color:#1d6fd6}#tasks tr.detrow>td{padding:0;max-width:0;white-space:normal}#alltasks h2{margin:2px 0 8px}#alltasks td.acts{white-space:nowrap}
#alltasks details.howto,#standards details.stdfold{margin:8px 0}
#alltasks details.howto>summary,#standards details.stdfold>summary{cursor:pointer;font-weight:600;font-size:14px;min-height:32px;display:flex;align-items:center}
#standards .stdline{margin:0 0 4px}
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
    rs=[],ep=null,k=null;   // rows are read on each draw: Jobs adds the Decisions rows live
function m(r,x){return x==='needyou'?r.classList.contains('needyou'):r.dataset.k===x}
function draw(){rs=[].slice.call(document.querySelectorAll('#tasks tbody tr.trow'));rs.forEach(function(r){r.hidden=(ep&&r.dataset.epic!==ep)||(k&&!m(r,k));
  var n=r.nextElementSibling; if(n&&n.classList.contains('detrow')) n.hidden=r.hidden;});
  document.querySelectorAll('#tasks tbody tr.pgrp').forEach(function(g){ var v=rs.filter(function(r){return r.dataset.prio===g.dataset.prio&&!r.hidden}).length;
    g.hidden=!v; var s=g.querySelector('.small'); if(s) s.textContent=g.dataset.prio==='exp'?v+' without an open task':v+' task'+(v===1?'':'s')+(g.dataset.prio==='parked'?', parked':''); });
  eb.forEach(function(b){b.setAttribute('aria-pressed',String((b.dataset.epic||null)===ep))});
  bs.forEach(function(b){b.setAttribute('aria-pressed',String(b.dataset.k===k));
    var c=rs.filter(function(r){return (!ep||r.dataset.epic===ep)&&m(r,b.dataset.k)}).length;
    b.querySelector('b').textContent=c; b.style.display=(!c&&b.dataset.k!==k)?'none':'';});}
eb.forEach(function(b){b.addEventListener('click',function(){ep=b.dataset.epic||null;try{localStorage.kmEpic=ep||''}catch(e){};draw()})});
bs.forEach(function(b){b.addEventListener('click',function(){k=(k===b.dataset.k)?null:b.dataset.k;draw()})});
// Task 108 (Steven 2026-12-11): Jobs marks the tasks that need Steven and jumps here with this filter on, all epics.
window.kmBoard={draw:draw,filter:function(x){k=x;ep=null;draw()}};
document.getElementById('tasks').addEventListener('click',function(ev){if(ev.target.closest('[data-j]'))return;var a=ev.target.closest('[data-act]');
  if(a){ if(window.kmAct) window.kmAct[a.dataset.act](a.dataset.task,a.dataset.title); return; }
  // Steven 2026-12-11: "let me expand each task, with more details and I can respond with my guidance."
  var r=ev.target.closest('tr.trow'); if(!r||ev.target.closest('a,textarea,.detrow')) return;
  var n=r.nextElementSibling;
  if(n&&n.classList.contains('detrow')){ n.remove(); r.setAttribute('aria-expanded','false'); return; }
  n=document.createElement('tr'); n.className='detrow'; n.innerHTML='<td colspan="6"><div class="kdet"></div></td>'; r.after(n);
  r.setAttribute('aria-expanded','true');
  if(r.dataset.detail&&!r.dataset.task){ var p=document.createElement('p'); p.className='ndet'; p.textContent=r.dataset.detail; n.querySelector('.kdet').appendChild(p); }
  else if(window.kmAct) window.kmAct.detail(r.dataset.task, n.querySelector('.kdet'));
  else n.querySelector('.kdet').textContent='Task details need the view server.';});
var saved=null;try{saved=localStorage.kmEpic}catch(e){}
// Decisions has its own page now (Steven 2026-12-12), so the board opens on all epics unless one was picked.
ep=(saved&&saved!=='Decisions'&&eb.some(function(b){return b.dataset.epic===saved}))?saved:null;draw();
// Steven 2026-12-12: "sidebar selection has own main page, not a section of the main page." Each sidebar item is a
// page of its own at #/<page> (linkable, back button works); the top bar and sidebar stay. Dashboard is the overview.
var PAGES={dashboard:'Now',milestones:'Milestones',assets:'Asset generation',tasks:'Open tasks',judge:'To judge',playtests:'Builds to play',branches:'Branches',builds:'Builds',decisions:'Decisions',queue:'Queued and running',standards:'Standards',archive:'Archive',history:'History',howto:'How this works'},
    SUB={dashboard:'What needs you, one line each.',milestones:'Which milestone we are on, what done means, and the ranked tasks that finish the vertical slice.',assets:'Where every building, structure and prop is on its way from picture to game.',tasks:'Every task that is not done, by epic.',
      judge:'Play it, then Pass or Needs changes.',playtests:'Game main and every build you can play.',branches:'Work not in game main, per checkout.',builds:'The daily gate on game main, its ledger, and the main build Play opens.',decisions:'Questions for you that are not reviews.',
      queue:'Locks, the job runner, spend and activity.',standards:'Standards from the workflow plan.',archive:'Tasks that are done.',history:'Every answer and score, newest first.',howto:'What each page shows and where it comes from.'},
    keepEp=ep, pending=null;
function route(){ var h=location.hash, pg='dashboard', target=null;
  if(/^#\\/?$/.test(h)||!h) pg='dashboard'; else if(h.slice(0,2)==='#/') pg=PAGES[h.slice(2)]?h.slice(2):'dashboard';
  else { target=document.getElementById(h.slice(1)); var c=target&&target.closest('[data-pg]'); pg=c?c.getAttribute('data-pg').split(' ').pop():(target&&target.closest('.wf-right')?'queue':'dashboard'); if(pg==='decisions') pg='tasks'; }
  var was=document.body.getAttribute('data-page'); document.body.setAttribute('data-page',pg);
  [].forEach.call(document.querySelectorAll('.wf-side a'),function(a){ if(a.dataset.page===pg) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current'); });
  var sd=document.querySelector('.wf-side'), cu=sd&&sd.querySelector('[aria-current]'); if(cu&&sd.scrollWidth>sd.clientWidth) sd.scrollLeft=Math.max(0,cu.offsetLeft-16);   // phone: the row shows the current page
  var h1=document.querySelector('.wf-head h1'); if(h1) h1.textContent=PAGES[pg]; var sb=document.querySelector('.wf-head .wf-sub'); if(sb) sb.textContent=SUB[pg];
  if(pg==='decisions'){ if(was!=='decisions') keepEp=ep; ep='Decisions'; k=null; } else if(was==='decisions'){ ep=keepEp; }
  if(pg==='tasks'){ if(pending!=null){ k=pending; ep=null; pending=null; } else if(was&&was!=='tasks') k=null; }
  if(pg==='archive'){ var d=document.querySelector('#archive>details'); if(d) d.open=true; }
  draw(); if(target) target.scrollIntoView(); else if(was&&was!==pg) window.scrollTo(0,0); }
window.addEventListener('hashchange', route); route();
// Jobs' count cards and Needs-you link open the Open tasks page with a state filter on (all epics).
window.kmGo=function(pg, filt){ pending=filt; if(location.hash==='#/'+pg) route(); else location.hash='#/'+pg; };
})();
</script>""".replace("FIRST", json.dumps(first_epic)) + locks_js + jobs_js
    (SITE / "dev-dashboard.html").write_text(wf_page(centre, right, script, n_need), encoding="utf-8")
    summary = {"commit": commit, "needs_you": jn["count"], "todo": [{"kind": k, "what": w} for k, w, _ in todo], "needs": [{"n": t["n"], "title": t["title"], "k": t["k"]} for t in needs],
               "counts": counts, "total": total}
    (SITE / "shared" / "dev-summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {total} tasks from {QUEUE}")


if __name__ == "__main__":
    main()
