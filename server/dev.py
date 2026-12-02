"""Section 1, Track development: built live from the LOCAL engine queue (so Claude Code's uncommitted status edits
show at once), the engine's events, reports and config. Every part is its own tile; a source that cannot be read
blocks only its own tile, with its reason.

State words come from the static builder (tools/build_dev_dashboard.py: classify, ORDER), so the live page and the
snapshot page agree on what every queue status means.
"""
from __future__ import annotations

import re
import sys
import pathlib

from .sources import Blocked, Engine, tile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "tools"))
import build_dev_dashboard as bdd  # noqa: E402  (classify, ORDER: one state vocabulary)

ORDER = bdd.ORDER  # active, ready, blocked, steven, review, done, parked
TASK_RE = re.compile(r"^### (\d+[a-z]?)\. (.+?)\n(.*?)(?=^### |^## |\Z)", re.S | re.M)


def parse_tasks(text: str) -> list[dict]:
    tasks = []
    for m in TASK_RE.finditer(text):
        raw, title, body = m.group(1), m.group(2).strip(), m.group(3).rstrip()
        st = re.search(r"^- Status: (.*)$", body, re.M)
        status = st.group(1).strip() if st else ""
        owner = re.search(r"^- Owner: (.*)$", body, re.M)
        notes = re.search(r"^- Claude Code notes.*", body, re.S | re.M)
        tasks.append({
            "id": raw, "num": int(re.match(r"\d+", raw).group(0)), "title": title, "status": status,
            "owner": owner.group(1).strip() if owner else "",
            "k": bdd.classify(status, body),
            "notes": notes.group(0).strip() if notes else "",
            "body": body.strip(),
        })
    return tasks


def todo_list(text: str) -> list[dict]:
    m = re.search(r"^## Steven's to-do.*?\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    out = []
    if m:
        for line in m.group(1).splitlines():
            mm = re.match(r"- \[(\w+)\] (.+)", line.strip())
            if mm:
                kind, rest = mm.groups()
                what, why = (rest.split(" Why only Steven: ", 1) + [""])[:2]
                out.append({"kind": kind, "what": what.strip(), "why": why.strip()})
    return out


def decisions(text: str) -> list[str]:
    dec = re.findall(r"^- (?:\*\*)?(?:2026-\d\d-\d\d|[A-Z][^.]*\(Steven, chat 2026-\d\d-\d\d\)).*$", text, re.M)
    return [re.sub(r"[*`]", "", d)[2:] for d in reversed(dec[-8:])]


def watcher_todos(events: list[dict]) -> list[dict]:
    """Open to-dos: todo.opened events without a later todo.closed for the same todo_id."""
    open_: dict[str, dict] = {}
    for e in events:
        p = e.get("payload") or {}
        tid = p.get("todo_id")
        if not tid:
            continue
        if e.get("type") == "todo.opened":
            open_[tid] = {"id": tid, "action": p.get("action", ""), "why": p.get("why_only_stevo", ""),
                          "cost": p.get("cost_of_waiting", ""), "ts": e.get("ts", ""), "game": e.get("game", "")}
        elif e.get("type") == "todo.closed":
            open_.pop(tid, None)
    return sorted(open_.values(), key=lambda t: t["ts"], reverse=True)


def build(eng: Engine) -> dict:
    try:
        q = eng.queue_text()
        text, tasks, qprov, qblock = q.value, parse_tasks(q.value), q.prov, None
    except Blocked as b:  # every queue-based tile shows this reason; the tiles with other sources still show
        text, tasks, qprov, qblock = "", [], [], b

    def need_queue():
        if qblock:
            raise qblock

    def counts():
        need_queue()
        c = {k: sum(1 for t in tasks if t["k"] == k) for k in ORDER}
        return {"counts": c, "total": len(tasks), "prov": qprov}

    def experiments():
        need_queue()
        xs = []
        for t in tasks:
            m = re.match(r"(E\d+)\b\s*(.*)", t["title"])
            if not m:
                continue
            waits = t["status"] if t["k"] in ("blocked", "steven") else ""
            xs.append({"e": m.group(1), "name": m.group(2), "task": t["id"], "k": t["k"], "owner": t["owner"],
                       "waits": waits, "status": t["status"]})
        xs.sort(key=lambda x: int(x["e"][1:]))
        return {"items": xs, "prov": qprov}

    def needs():
        need_queue()
        out = {"tasks": [{"id": t["id"], "title": t["title"], "k": t["k"], "status": t["status"]}
                         for t in tasks if t["k"] in ("steven", "review")],
               "todo": todo_list(text), "prov": list(qprov)}
        # open decisions: a list the integrator keeps (spec); a missing file is its own blocked sub-tile
        try:
            d = eng.toml("config/decisions-open.toml", "open decisions")
            out["decisions"] = d.value.get("decisions", [])
            out["prov"] += d.prov
        except Blocked as b:
            out["decisions"] = b.tile()
        try:
            ev = eng.events()
            out["watcher"] = watcher_todos(ev.value["events"])
            out["prov"] += ev.prov
        except Blocked as b:
            out["watcher"] = b.tile()
        return out

    def steps():
        cfg = eng.toml("config/dashboard.toml", "engine steps")
        defs = cfg.value.get("steps") or []
        if not defs:
            raise Blocked("engine steps", "config/dashboard.toml has no [[steps]]")
        reps = eng.reports()
        ev = eng.events()
        latest = {}
        for e in ev.value["events"]:
            if e.get("type") == "step.status":
                p = e.get("payload") or {}
                latest[str(p.get("step_no"))] = {"state": p.get("state"), "evidence": p.get("evidence_path"), "ts": e.get("ts")}
        ids = [str(s["id"]) for s in defs]
        out = []
        for s in defs:
            sid = str(s["id"])
            # step<id>-*.md; a bare number also owns its lettered parts (4b) unless that letter is its own step (4a)
            pat = re.compile(rf"^step{re.escape(sid)}([a-z]?)-")
            files = [r for r in reps.value if (m := pat.match(r)) and (not m.group(1) or sid + m.group(1) not in ids)]
            ev_state = latest.get(sid)
            state = ev_state["state"] if ev_state else ("report_filed" if files else "not_started")
            out.append({"id": sid, "name": s.get("name", ""), "state": state, "reports": files,
                        "evidence": ev_state["evidence"] if ev_state else None, "event_ts": ev_state["ts"] if ev_state else None})
        return {"items": out, "prov": cfg.prov + reps.prov + ev.prov}

    def standards():
        st = eng.toml("config/standards.toml", "standards")
        items = st.value.get("standards", [])
        return {"items": items, "prov": st.prov}

    def all_tasks():
        need_queue()
        return {"items": [{k: t[k] for k in ("id", "num", "title", "status", "owner", "k")} for t in tasks], "prov": qprov}

    def latest_decisions():
        need_queue()
        return {"items": decisions(text), "prov": qprov}

    return {
        "counts": tile(counts), "experiments": tile(experiments), "needs": tile(needs), "steps": tile(steps),
        "standards": tile(standards), "tasks": tile(all_tasks), "decisions": tile(latest_decisions),
        "order": ORDER,
    }


def task_detail(eng: Engine, tid: str) -> dict:
    q = eng.queue_text()
    for t in parse_tasks(q.value):
        if t["id"] == tid:
            return {"task": t, "prov": q.prov}
    raise Blocked("task", f"task {tid} not in the queue")
