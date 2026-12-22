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


def classify(status, body):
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
    if s.startswith("in-progress"):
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
        return "steven" if re.search(r"\bsteven\b", lead) else "blocked"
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
        epic = ep.group(1).strip() if ep else EPIC_OF.get(n) or EPIC_PROPOSED_OF.get(n, "Unsorted")
        proposed = not ep and n not in EPIC_OF and n in EPIC_PROPOSED_OF
        ow = re.search(r"^- Owner: (.*)$", body, re.M)
        # A task's own "- Estimate:" line, or the latest "  - Estimate (who, date):" line in its notes.
        es = re.findall(r"^\s*- Estimate(?: \([^)]*\))?: (.*)$", body, re.M)
        # Steven 2026-12-14: "the queued list should be prioritized to now/next/later" (task files' "- Priority:" line)
        pr = re.search(r"^- Priority: (now|next|later)\b", body, re.M | re.I)
        tasks.append({"n": n, "title": title, "status": status, "epic": epic, "k": classify(status, body),
                      "est": es[-1].strip() if es else "", "proposed": proposed, "owner": ow.group(1).strip() if ow else "",
                      "sent_back": sent_back(status, body), "prio": pr.group(1).lower() if pr else ""})
    dec = re.findall(r"^- (?:\*\*)?(?:2026-\d\d-\d\d|[A-Z][^.]*\(Steven, chat 2026-\d\d-\d\d\)).*$", text, re.M)
    return tasks, dec[-6:]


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
