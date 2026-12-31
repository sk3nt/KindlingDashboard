"""Which task each job belongs to, and who did it: one table for every place the dashboard names jobs (task 128).

Steven, 2026-12-31, on "Timeline and forecast": "swimlanes description look inconsistent. all jobs should map to a
task, with the agent responsible should be listed in brackets." The lanes used to be the raw lock.py / job.py --by
names (agents, a branch, sessions, a sha). Now:
- a job's task comes, in this order, from its own task field (tools/job.py --task), then from the rules below
  (holder plus its why text, named by the coordinator on 2026-12-31 from that day's jobs), then from a "task NNN"
  written in its why. Nothing else: a job no rule places sits under "No task yet (Agent)", and unplaced() lists it.
- task names come from the milestones' tasks (handover/milestones.json), with the queue's own tasks as the fallback
  (those carry their number: "Task 118: ...").
- the agent is the person, never a branch or session: AGENTS turns a --by into a name.
A lane is one task; its label lists every agent who ran a job in it: "The new jump in the gym, ready for Steven
(Ivar, Alva)". One agent on two tasks gets two lanes."""
from __future__ import annotations

import re

# --by (lowercase, first word) -> the agent's name. A branch or session that ran jobs gets the name of who it is.
AGENTS = {
    "alva": "Alva", "bengt": "Bengt", "daniel": "Daniel", "ivar": "Ivar", "theo": "Theo", "tilda": "Tilda",
    "albin": "Albin", "astrid": "Astrid", "greta": "Greta", "tor": "Tor", "leo": "Leo", "lena": "Lena",
    "rasmus": "Rasmus", "vera": "Vera", "ingrid": "Ingrid", "pia": "Pia", "clara": "Clara", "per": "Per",
    "clean-start": "Controls", "controls": "Controls",
    "design-110": "Run end", "task-110": "Run end", "task 110 session": "Run end", "controls session": "Controls",
    "textures session": "Theo",
    "task-107": "Dashboard", "dashboard": "Dashboard",
    "coordinator": "Coordinator", "steven": "Steven",
    "job runner": "Job runner",
}

# (holder, why, task): holder is a regex on the --by, why a regex on the reason (case ignored). First match wins.
# Task is a milestone task id ("jump-gym") or a queue number ("118"). Named by the coordinator, 2026-12-31.
RULES = [
    (r"^(design-110|task-110|task-107)$", r"run.end|rehearsal", "run-end"),
    (r"^daniel$", r"route player line on task 110", "run-end"),
    (r"^theo$", r"\btask 70\b|ground|path", "ground-textures"),
    (r"^clean-start$", r"timescale ControlsTest", "green-tests"),
    (r"^clean-start$", r"fullscreen-native", None),                     # a small fix with no task yet
    (r"^clean-start$", r"clean-start|first.picture|stills|compile check", "clean-start"),
    (r"^bengt\b", r"build health|TimingTest", "health-check"),
    (r"^ivar$", r"\bij\d|instant.jump|gym|take-off|old.jump|\bjump\b|walk-00 feet film", "jump-gym"),
    (r"^alva$", r"alva-wu-|wake-up", "wake-up"),
    (r"^alva$", r"vault|alva-start-|tr-idle-(run|walk)|alva-stop-|tr-(sprint|run)-idle|turn-180|alva-[jt]180|launch", "118"),
    (r"^alva$", r"jump-(stand|leap|land|block|mantle)|land-high|landhigh|alva-climb|alva-stand-|alva-jump-|settle", "jump-gym"),
    (r"^daniel$", r"daniel-(turn|timing|small)|gym timing baseline", "steer-out"),
    (r"^daniel$", r"gymfilm|\bwell\b|parapet|\bwall\b|FarmTest", "stuck-bot"),
    (r"^tilda$", r"Kimodo walk-180", "118"),
]
NO_TASK = "No task yet"
JOB_SOURCES = ("the shared locks", "tools/job.py", "the job runner")   # pending items that are jobs, not tasks
_TASK_IN_WHY = re.compile(r"\btask (\d{1,4}[a-z]?)\b", re.I)


def agent(by: str | None) -> str:
    b = (by or "").strip()
    if not b:
        return "Unknown"
    low = b.lower()
    m = re.search(r"\bas ([A-Z][a-z]+)", b)                 # a queue owner: "Claude Code as Daniel (design)"
    if m and m.group(1).lower() in AGENTS:
        return AGENTS[m.group(1).lower()]
    if low in AGENTS:
        return AGENTS[low]
    first = re.split(r"[\s:/]", low, 1)[0]
    return AGENTS.get(first) or b[:1].upper() + b[1:]


class Table:
    """The task names (milestones first, the queue as fallback) and the rules, built once per /api/jobs load."""

    def __init__(self, milestone_tasks: list | None, queue_tasks: list | None):
        self.names, self.owners = {}, {}
        for t in milestone_tasks or []:
            if t.get("id") and t.get("title"):
                self.names[str(t["id"])] = str(t["title"])
                if t.get("owner"):
                    self.owners["task:" + str(t["id"])] = agent(str(t["owner"]))
        self.queue = {}
        for t in queue_tasks or []:
            n = str(t.get("n") or "").strip()
            if n and t.get("title"):
                self.queue[n] = str(t["title"])

    def name(self, key: str | None) -> str | None:
        if key is None:
            return None
        if key in self.names:
            return self.names[key]
        if key in self.queue:
            return f"Task {key}: {self.queue[key]}"
        return None

    def place(self, by: str | None, why: str | None, task=None) -> dict:
        """{key, task, agent, why_placed}: key is the lane's key, task its name (None: no task yet)."""
        who, w, b = agent(by), why or "", (by or "").strip().lower()
        key, how = None, ""
        if task not in (None, ""):
            key, how = str(task).strip().lstrip("#"), "the job's own task"
        else:
            for br, wr, k in RULES:
                if re.search(br, b) and re.search(wr, w, re.I):
                    key, how = k, "rule"
                    break
            else:
                m = _TASK_IN_WHY.search(w)
                if m and m.group(1) in self.queue:
                    key, how = m.group(1), "task number in the why"
        name = self.name(key)
        if name is None:
            return {"key": "none:" + who, "task": None, "agent": who, "how": ""}
        return {"key": "task:" + key, "task": name, "agent": who, "how": how}


def label(task: str | None, agents, first: str | None = None) -> str:
    """"Task (Agent, Agent)": the task's owner first when they ran a job in it, then the rest as first met."""
    seen = []
    agents = list(agents)
    if first in agents:
        agents = [first] + agents
    for a in agents:
        if a and a not in seen:
            seen.append(a)
    return f"{task or NO_TASK} ({', '.join(seen) or 'Unknown'})"


def annotate(table: Table, rows: list, by_key: str = "by", why_key: str = "what", task_key: str = "task") -> None:
    """Add lane_key, lane_task and lane_agent to each row (dicts made by this server for this load)."""
    for r in rows:
        p = table.place(r.get(by_key), r.get(why_key), r.get(task_key))
        r["lane_key"], r["lane_task"], r["lane_agent"] = p["key"], p["task"], p["agent"]


def lanes(rows_lists, owners: dict | None = None) -> dict:
    """lane key -> label with every agent who ran a job in it (in the order first met)."""
    agents: dict = {}
    tasks: dict = {}
    for rows in rows_lists:
        for r in rows:
            k = r.get("lane_key")
            if not k:
                continue
            agents.setdefault(k, []).append(r.get("lane_agent"))
            tasks[k] = r.get("lane_task")
    return {k: label(tasks[k], a, (owners or {}).get(k)) for k, a in agents.items()}


def unplaced(rows_lists) -> list:
    out, seen = [], set()
    for rows in rows_lists:
        for r in rows:
            if r.get("lane_key", "").startswith("none:"):
                k = (r.get("lane_agent"), r.get("what") or r.get("why") or "")
                if k not in seen:
                    seen.add(k)
                    out.append({"agent": k[0], "what": k[1][:200], "start": r.get("start")})
    return out


def apply(payload: dict, milestone_tasks: list | None, queue_tasks: list | None) -> None:
    """Name every job on the page from one table: the timeline's runs and finished runs, the locks' holders and
    waiters, the finished jobs, and the scheduled runs. Adds lane_key / lane_task / lane_agent to each row, and to
    the forecast the lane labels and the jobs no rule places (the page lists them)."""
    t = Table(milestone_tasks, queue_tasks)
    f = payload.get("forecast") or {}
    lists = []
    for rows in (f.get("items") or [], f.get("past") or []):
        annotate(t, rows, by_key="agent"); lists.append(rows)
    for r in payload.get("resources") or []:
        if r.get("held"):
            p = t.place(r.get("by"), r.get("why"), r.get("task"))
            r["lane_key"], r["lane_task"], r["lane_agent"] = p["key"], p["task"], p["agent"]
        annotate(t, r.get("queue") or r.get("waiters") or [], why_key="why")
    comp = (payload.get("completed") or {}).get("items") or []
    annotate(t, comp); lists.append(comp)
    pall = (payload.get("pending") or {}).get("items") or []
    pend = [x for x in pall if x.get("state") == "scheduled" or x.get("source") in JOB_SOURCES]
    for x in pend:                                   # a job's task number came from its why: the rules come first
        p = t.place(x.get("owner"), x.get("what"), None if x.get("source") in JOB_SOURCES else x.get("task"))
        x["lane_key"], x["lane_task"], x["lane_agent"] = p["key"], p["task"], p["agent"]
    lists.append(pend)
    for x in pall:
        if "lane_key" not in x:                      # a queue task: its own card names the task; the owner, as a name
            x["lane_agent"] = agent(x.get("owner")) if x.get("owner") not in (None, "", "not recorded") else None
    labels = lanes(lists + [[r for r in payload.get("resources") or [] if r.get("lane_key")]], t.owners)
    for r in payload.get("resources") or []:
        for w in r.get("queue") or r.get("waiters") or []:
            labels.setdefault(w["lane_key"], label(w["lane_task"], [w["lane_agent"]]))
    for rows in lists + [payload.get("resources") or []]:
        for x in rows:
            if x.get("lane_key"):
                x["lane"] = labels.get(x["lane_key"]) or label(x.get("lane_task"), [x.get("lane_agent")])
    for r in payload.get("resources") or []:
        for w in r.get("queue") or r.get("waiters") or []:
            w["lane"] = labels[w["lane_key"]]
    if isinstance(f, dict):
        f["lanes"] = labels
        f["unplaced"] = unplaced([f.get("items") or [], f.get("past") or []])
