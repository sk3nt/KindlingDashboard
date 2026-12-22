"""The engine's task queue as the dashboard sees it: tasks, their state (work words), epics, estimates, decisions.

Shared by the static builder (tools/build_dev_dashboard.py) and the v2 server (server/jobs.py), so the page's
Needs Steven section, the Jobs section's Needs you list and the tab-title counts read the same data (task 108).
Moved here from the builder unchanged, except read_queue() now takes the engine root."""
import pathlib
import re
import sys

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
# Proposed by the coordinator 2026-12-11 for tasks that had no epic (Steven: "make the open tasks like the jira agile
# board, with epics listed to the left"). Shown as proposed on the board until Steven confirms: a task's own "- Epic:"
# line or a move into EPICS above makes it final.
EPICS_PROPOSED = {
    "Engine core": [82, 83, 93],
    "Animation": [86, 87],
    "Story and design": [89, 102],
    "Rendering": [96, 100, 101],
    "World and terrain": [103],
    "Dashboard": [107],
}
EPIC_PROPOSED_OF = {n: e for e, ns in EPICS_PROPOSED.items() for n in ns}


SENT_BACK = re.compile(r"Steven, sent back \(dashboard, (\d{4}-\d\d-\d\d)[^)]*\): (.*)")


def sent_back(status, body):
    """The reason of Steven's latest send-back, while it still stands: the task's Status line carries no later date
    (a builder who redoes the work writes a new dated Status). None when nothing was sent back, or it was redone."""
    sb = SENT_BACK.findall(body)
    if not sb:
        return None
    when, why = sb[-1]
    dates = re.findall(r"\d{4}-\d\d-\d\d", status)
    return None if dates and max(dates) > when else why.strip()


_STEVEN = re.compile(r"\bstevens?\b", re.I)            # "Steven", "Steven's", "Stevens" (no apostrophe)
_WSTEVEN = re.compile(r"^- Waits on Steven:\s*(.+)$", re.M)
_EST_COORD = re.compile(r"^\s*- Estimate \(coordinator([^)]*)\):\s*(.+)$", re.M)
_DATE = re.compile(r"\d{4}-\d\d-\d\d")
_CLOSED = re.compile(r"^\s*(?:done|closed|discarded)\b", re.I)
_WAITS = re.compile(r"Waits on:\s*([^.]+(?:\.[^ A-Z][^.]*)*)")
_DEP = re.compile(r"^- Depends on:\s*(.+)$", re.M)


def classify(status, body, open_ids=None, n=None):
    """The task's one state (Open tasks, the queue, the counts): see state()."""
    return state(status, body, open_ids, n)[0]


def state(status, body, open_ids=None, n=None):
    """(state, why). The Status line's lead decides first; for a task that is ready, in progress or waiting by its
    Status, the body's waits then refine it, in this order: a "- Waits on Steven:" line (it wins over a waiting
    Status, coordinator 2026-12-22), a waiting Status, the coordinator Estimate's "Waits on:", a "- Depends on:" an
    open task (open_ids, when known). why is the waited-on text, '' when the Status itself says it.
    Tor round 1 (coordinator 2026-12-22): a done or closed Status takes no body rule (T86, T102 read "steven"), and the
    Estimate's wait counts only while it is not older than the newest date in the Status, the test sent_back uses (T65,
    T70, T84: waits written 2026-12-11 under Statuses of 12-12 to 12-14 would put stale asks before Steven).
    Steven 2026-12-22: "make sure these states are pulling from same source": the queue (server/jobs._task_state)
    only maps this state to its labels, so Open tasks and the queue cannot disagree."""
    k = _status_state(status, body)
    if k not in ("ready", "active", "blocked") or _CLOSED.match(status or ""):
        return k, ""
    ws = _WSTEVEN.search(body or "")
    if ws and not re.match(r"\s*nothing\b", ws.group(1), re.I):
        return "steven", ws.group(1).strip()
    if k == "blocked":
        return k, ""
    est = _EST_COORD.search(body or "")
    wo = _WAITS.search(est.group(2)) if est and not _older(est.group(1), status) else None
    if wo and not re.match(r"\s*(nothing|none|no one|nobody)\b", wo.group(1), re.I):   # T78: "Waits on: nothing."
        w = wo.group(1).strip()
        return ("steven" if _STEVEN.search(w) else "blocked"), w
    dep = _DEP.search(body or "")
    if dep and open_ids is not None:
        nums = re.findall(r"\btasks?\s+(\d+)", dep.group(1)) and re.findall(r"\b(\d{1,3})\b", dep.group(1))
        open_deps = [int(x) for x in nums if int(x) in open_ids and int(x) != n]
        if open_deps:
            return "blocked", "task " + ", ".join(str(x) for x in open_deps)
    return k, ""


def _older(written, status):
    """True when a line written on its dates is older than the newest date in the Status (no dates: not older)."""
    w, st = _DATE.findall(written or ""), _DATE.findall(status or "")
    return bool(w and st and max(w) < max(st))


def _status_state(status, body):
    s = status.lower()
    accepted = bool(re.search(r"^\s*-?\s*Accepted:\s*Steven", body, re.M))
    if s.startswith("done") and not accepted and sent_back(status, body) is not None:
        return "ready"   # sent back by Steven (dashboard): back with its builder, no longer awaiting acceptance
    if s.startswith("done"):
        if "superseded" in s or "by integrator" in s:
            return "done"
        return "done" if accepted or "accepted" in s else "review"
    if s.startswith(("superseded", "folded", "dropped", "converted", "rewritten")):
        return "done"
    if s.startswith("parked"):
        return "parked"
    if s.startswith(("in-progress", "in progress")):
        return "active"
    if s.startswith("awaiting-approval") or s.startswith("awaiting steven"):
        return "steven"
    if s.startswith("awaiting"):
        return "blocked"
    # Steven 2026-12-22: the queue said T99 was blocked while Open tasks said ready ("make sure these states are pulling
    # from same source"). A status that leads with "waiting on ..." or "blocked" fell through to ready here. Only the
    # status's lead clause counts, never older history further along the line.
    if s.startswith(("waiting", "blocked")):
        lead = re.split(r"[.;(]", s, 1)[0]
        return "steven" if _STEVEN.search(lead) else "blocked"
    if s.startswith("ready") or s.startswith("approved"):
        notes = " ".join(re.findall(r"Claude Code notes:?(.*)", body))
        return "active" if re.search(r"\bstarted\b", notes) else "ready"
    return "ready"


# Queue states map to the work words in shared/status.json: active In progress, ready Ready, blocked Waiting
# (on another task), steven Needs Steven, review To accept (done, awaiting Steven's acceptance), done Done, parked Parked.
ORDER = ["active", "ready", "blocked", "steven", "review", "done", "parked"]


def parse_queue(text):
    """Tasks with their one state "k" and its "why"; a "- Depends on:" counts only while that task is open, so the
    states are worked out twice: first from each task alone, then with the open set."""
    tasks = _parse_tasks(text)
    open_ids = {t["n"] for t in tasks if t["k"] != "done"}
    for t in tasks:
        t["k"], t["why"] = state(t["status"], t.pop("_body"), open_ids, t["n"])
    dec = re.findall(r"^- (?:\*\*)?(?:2026-\d\d-\d\d|[A-Z][^.]*\(Steven, chat 2026-\d\d-\d\d\)).*$", text, re.M)
    return tasks, dec[-6:]


def _parse_tasks(text):
    tasks = []
    for m in re.finditer(r"^### (\d+)\. (.+?)\n(.*?)(?=^### |\Z)", text, re.S | re.M):
        n, title, body = int(m.group(1)), m.group(2).strip(), m.group(3)
        st = re.search(r"^- Status: (.*)$", body, re.M)
        status = st.group(1).strip() if st else ""
        ep = re.search(r"^- Epic: (.*)$", body, re.M)
        epic = ep.group(1).strip() if ep else EPIC_OF.get(n) or EPIC_PROPOSED_OF.get(n, "Unsorted")
        proposed = not ep and n not in EPIC_OF and n in EPIC_PROPOSED_OF
        ow = re.search(r"^- Owner: (.*)$", body, re.M)
        # A task's own "- Estimate:" line, or the latest "  - Estimate (who, date):" line in its notes.
        es = re.findall(r"^\s*- Estimate(?: \([^)]*\))?: (.*)$", body, re.M)
        # Steven 2026-12-14: "the queued list should be prioritized to now/next/later" (task files' "- Priority:" line)
        pr = re.search(r"^- Priority: (now|next|later)\b", body, re.M | re.I)
        tasks.append({"n": n, "title": title, "status": status, "epic": epic, "k": _status_state(status, body),
                      "est": es[-1].strip() if es else "", "proposed": proposed, "owner": ow.group(1).strip() if ow else "",
                      "sent_back": sent_back(status, body), "prio": pr.group(1).lower() if pr else "", "_body": body})
    return tasks


def read_queue(root):
    """The whole queue as one text. The queue is split (handover/queue/tasks/<id>.md, the generated file holds only an
    index), so read it through the engine's own reader; an older, unsplit queue is the file itself."""
    queue = pathlib.Path(root) / "handover/queue/kindling-task-queue.md"
    try:
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from kindling import queue as kq
        return kq.read_full(queue)
    except ImportError:
        return queue.read_text(encoding="utf-8")


def parse_todo(text):
    """Steven's ranked to-do: the "## Steven's to-do" section the chat integrator keeps in the queue (2026-11-29).
    Each line "- [kind] what. Why only Steven: why" gives (kind, what, why)."""
    todo = []
    m = re.search(r"^## Steven's to-do.*?\n(.*?)(?=^## )", text, re.S | re.M)
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"- \[(\w+)\] (.+)", line.strip())
            if mm:
                kind, rest = mm.groups()
                what, why = (rest.split(" Why only Steven: ", 1) + [""])[:2]
                todo.append((kind, what.strip(), why.strip()))
    return todo


def task_bodies(text):
    """{task number: its text}, for who-waits-on-whom."""
    return {int(m.group(1)): m.group(3) for m in re.finditer(r"^### (\d+)\. (.+?)\n(.*?)(?=^### |\Z)", text, re.S | re.M)}


def dependants(n, tasks, bodies):
    """Open tasks whose text says they wait on task n (Waits on / waiting on / after / blocked by ... task n)."""
    pat = re.compile(rf"(?:waits? on|waiting on|waiting for|blocked by|after)[^.\n]{{0,80}}?\b(?:tasks? |T)(?:\d+[a-z]?, )*{n}\b", re.I)
    return [t["n"] for t in tasks if t["n"] != n and t["k"] in ("active", "ready", "blocked") and pat.search(bodies.get(t["n"], ""))]


def clip_status(s, n=200):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"
