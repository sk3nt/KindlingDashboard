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


def lock_panel():
    """Locks and jobs panel (task 107): the job runner's lanes beside the shared locks and their queues, joined. Live from
    the bench PC's view server (Server-Sent Events) when it runs; otherwise the snapshot taken here at build time,
    labelled as not live. Built away from the bench PC (no lock dir), there is no snapshot. Read-only."""
    try:
        sys.path.insert(0, str(ROOT))
        from kindling import lockview
    except Exception as exc:   # engine without task 107: say so rather than show nothing
        return (f'<section id="locks"><h2>Locks and jobs</h2><div class="blocked"><b>Blocked:</b> no view, the engine at '
                f'{esc(str(ROOT))} has no kindling/lockview.py ({esc(type(exc).__name__)}).</div></section>'), ""
    try:
        snap = lockview.snapshot()   # None away from the bench PC (no lock dir there)
    except Exception:
        snap = None
    css = "<style>" + lockview.CSS + "</style>"
    html_ = (f'<section id="locks"><h2>Locks and jobs</h2><p class="small">Left: the job runner\'s lanes. Right: each shared resource '
             f'(gpu, unity-work, gaea, main-merge, generators), who holds it and who is waiting, with their own time estimates; '
             f'a holder or waiter that is a runner job shows its job fields, anything else shows as a session. Click either side to '
             f'highlight the other. Below them, the Claude Code sessions: orange waiting for you, blue new reply, green working, grey stale (archive it). Read-only. Live while <code>tools/lock_view_server.py</code> runs on the bench PC; otherwise the '
             f'snapshot from this build.</p>{css}<div id="kmlocks" class="kmv">Loading...</div></section>')
    js = ("<script>" + lockview.RENDER_JS + lockview.STREAM_JS +
          f"kmStream(document.getElementById('kmlocks'), {json.dumps(LOCK_VIEW)}, {json.dumps(snap)});</script>")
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


OPEN_DECISIONS = []
# Epics: group of queue task numbers. A task can also carry "- Epic: name" in the queue, which wins.
EPICS = {
    "Engine core": [0, 5, 6, 9, 10, 11, 12, 15, 18, 19, 20, 22, 25, 26, 27, 29, 33, 49, 58, 60],
    "Dashboard": [8, 21, 23, 30, 34, 59],
    "AAA pipeline": [50, 51, 52, 53, 54, 55, 56, 57, 61],
    "Animation": [43, 44, 45],
    "Characters": [46, 48],
    "Look and art": [1, 2, 3, 4, 13, 14, 24, 47],
    "Story and design": [7, 16, 17, 41],
    "Level and greybox": [31, 32, 42],
    "Research": [28],
}
EPIC_OF = {n: e for e, ns in EPICS.items() for n in ns}


def classify(status, body):
    s = status.lower()
    accepted = bool(re.search(r"^\s*-?\s*Accepted:\s*Steven", body, re.M))
    if s.startswith("done"):
        if "superseded" in s or "by integrator" in s:
            return "done"
        return "done" if accepted or "accepted" in s else "review"
    if s.startswith(("superseded", "folded", "dropped", "converted", "rewritten")):
        return "done"
    if s.startswith("parked"):
        return "parked"
    if s.startswith("in-progress"):
        return "active"
    if s.startswith("awaiting-approval") or s.startswith("awaiting steven"):
        return "steven"
    if s.startswith("awaiting"):
        return "blocked"
    if s.startswith("ready") or s.startswith("approved"):
        notes = " ".join(re.findall(r"Claude Code notes:?(.*)", body))
        return "active" if re.search(r"\bstarted\b", notes) else "ready"
    return "ready"


# Queue states map to the work words in shared/status.json: active In progress, ready Ready, blocked Waiting
# (on another task), steven Needs Steven, review To accept (done, awaiting Steven's acceptance), done Done, parked Parked.
ORDER = ["active", "ready", "blocked", "steven", "review", "done", "parked"]


def parse_queue(text):
    tasks = []
    for m in re.finditer(r"^### (\d+)\. (.+?)\n(.*?)(?=^### |\Z)", text, re.S | re.M):
        n, title, body = int(m.group(1)), m.group(2).strip(), m.group(3)
        st = re.search(r"^- Status: (.*)$", body, re.M)
        status = st.group(1).strip() if st else ""
        ep = re.search(r"^- Epic: (.*)$", body, re.M)
        epic = ep.group(1).strip() if ep else EPIC_OF.get(n, "Unsorted")
        # A task's own "- Estimate:" line, or the latest "  - Estimate (who, date):" line in its notes.
        es = re.findall(r"^\s*- Estimate(?: \([^)]*\))?: (.*)$", body, re.M)
        tasks.append({"n": n, "title": title, "status": status, "epic": epic, "k": classify(status, body),
                      "est": es[-1].strip() if es else ""})
    dec = re.findall(r"^- (?:\*\*)?(?:2026-\d\d-\d\d|[A-Z][^.]*\(Steven, chat 2026-\d\d-\d\d\)).*$", text, re.M)
    return tasks, dec[-6:]


def read_queue():
    """The whole queue as one text. The queue is split (handover/queue/tasks/<id>.md, the generated file holds only an
    index), so read it through the engine's own reader; an older, unsplit queue is the file itself."""
    try:
        sys.path.insert(0, str(ROOT))
        from kindling import queue as kq
        return kq.read_full(QUEUE)
    except ImportError:
        return QUEUE.read_text(encoding="utf-8")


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
    todo = []
    m = re.search(r"^## Steven's to-do.*?\n(.*?)(?=^## )", text, re.S | re.M)
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"- \[(\w+)\] (.+)", line.strip())
            if mm:
                kind, rest = mm.groups()
                what, why = (rest.split(" Why only Steven: ", 1) + [""])[:2]
                todo.append((kind, what.strip(), why.strip()))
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
    filters = "".join(f'<button type="button" data-k="{k}" aria-pressed="false">{chip(k)} <b>{counts[k]}</b></button>' for k in ("active", "ready", "blocked", "parked") if counts[k])
    rows = "".join(row(t) for t in open_tasks)
    done_tasks = [t for t in tasks if t["k"] == "done"]
    archive = "".join(row(t) for t in done_tasks)
    dec_html = "".join(f"<li>{esc(re.sub(r'[*`]', '', d))[:420]}</li>" for d in reversed(decisions))
    thead = '<thead><tr><th>ID</th><th>Epic</th><th>Task</th><th>State</th><th>Estimate (time, cost)</th><th>Status line</th></tr></thead>'
    n_est = sum(1 for t in open_tasks if t["est"])

    locks_html, locks_js = lock_panel()
    body = f"""<p class="lede">Snapshot of the Kindling task queue in git, built from queue commit {esc(commit)}. Claude Code's own status edits stay uncommitted on the PC, so rows it is working on can lag here.</p>
<p class="small" style="margin:0 0 14px">How a change becomes a build and a merge into main, today and proposed: <a href="dev-builds.html">Builds</a>.</p>
{locks_html}
<section id="alltasks"><h2>Open tasks <span class="cnt">{len(open_tasks)}</span></h2><p class="small">In priority order: pipeline work first, automation after (Steven, 2026-11-25). Tasks waiting on Steven are in Needs Steven; done tasks are in the archive. Estimates come from each task's <code>Estimate</code> line (the latest one, in the task or its notes) ({n_est} of {len(open_tasks)} have one); a task without one says so rather than guessing. Filter by state:</p><div class="filters" role="group" aria-label="Filter by state">{filters}</div>
<div class="tablewrap"><table class="t" id="tasks">{thead}<tbody>{rows}</tbody></table></div></section>
<div class="counts"><div><b>{counts["active"]}</b><span>In progress</span></div><div><b>{counts["ready"]}</b><span>Ready to start</span></div><div class="steven"><b>{len(todo) + len(needs)}</b><span>Need Steven</span></div><div><b>{counts["done"] + counts["review"]}</b><span>Done (of {total} tasks)</span></div></div>
<section id="needs"><h2>Needs Steven <span class="cnt">{len(todo) + len(needs)}</span></h2><p class="small">Ranked, from the queue's "Steven's to-do" list. Each line says what to do and why only you can.</p><ul class="needs ntodo">{todo_html}</ul>
<h3 class="nsub">Queue tasks waiting on you <span class="cnt">{len(needs)}</span></h3><ul class="needs">{needs_html}</ul></section>
<section id="experiments"><h2>Experiments</h2><p class="small">The AAA PBR experiments from the engine's workflow plan (<code>docs/aaa-workflow-plan.md</code>), each with a done test and a spend cap Steven approves. State from the queue. Order: <a href="engine/pipeline.html#order">Pipeline</a>.</p><ul class="exps">{exp_html}</ul></section>
<section id="build"><h2>Engine build order</h2><p class="small">A step counts as done when its report is in the engine repo's <code>reports/</code>.</p><ol class="steps">{steps_html}</ol></section>
<section id="standards"><h2>Standards</h2><p class="small">From the workflow plan. Every later asset is judged against them; Steven approves each.</p><div class="tablewrap"><table class="t"><thead><tr><th>#</th><th>Standard</th><th>Owner</th><th>What it fixes</th><th>State</th></tr></thead><tbody>{std_html}</tbody></table></div></section>
<section id="archive"><details><summary><h2>Archive <span class="cnt">{len(done_tasks)} done</span></h2></summary>
<div class="tablewrap"><table class="t">{thead}<tbody>{archive}</tbody></table></div></details></section>
<section id="decisions"><h2>Latest decisions</h2><ul class="dec">{dec_html}</ul></section>
<p class="small">Built by <code>tools/build_dev_dashboard.py</code> from KindlingEngine <code>handover/queue/</code> (header and <code>tasks/</code>), <code>docs/aaa-workflow-plan.md</code> and <code>reports/</code>.</p>"""
    script = """<script>
var bs=[].slice.call(document.querySelectorAll('.filters button')),rs=[].slice.call(document.querySelectorAll('#tasks tbody tr'));
bs.forEach(function(b){b.addEventListener('click',function(){var on=b.getAttribute('aria-pressed')!=='true';bs.forEach(function(x){x.setAttribute('aria-pressed','false')});b.setAttribute('aria-pressed',on?'true':'false');rs.forEach(function(r){r.hidden=on&&r.dataset.k!==b.dataset.k})})});
</script>""" + locks_js
    S.write("dev-dashboard.html", body, scripts=script, do_lift=True)
    summary = {"commit": commit, "todo": [{"kind": k, "what": w} for k, w, _ in todo], "needs": [{"n": t["n"], "title": t["title"], "k": t["k"]} for t in needs],
               "counts": counts, "total": total}
    (SITE / "shared" / "dev-summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {total} tasks from {QUEUE}")


if __name__ == "__main__":
    main()
