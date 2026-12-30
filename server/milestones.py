"""The Milestones page (Steven 2026-12-30: "the workflow engine dashboard should have a milestones section, so it's
clear what the milestones are, and what tasks are prioritized to complete the vertical slice"). Read-only.

One source: handover/milestones.json in the engine's shared main checkout, kept by the coordinator. The page never
copies it, writes it, or turns anything in it into an ask or a To judge card.

GET /api/milestones gives:
  ok, path, saved (the file's own save time), updated, goal, sample
  milestones  in "order": id, name, status (done | active | next | later), done_when [{text, done}], and the counts
              the page shows ("3 of 7 done"): only from done_when, never a guessed percentage
  active      the id of the milestone we are on (the one marked active; else the first not done)
  tasks       in "rank" (1 first): rank, id, title, why, milestone, owner, status (now | next | blocked | done),
              effort (S | M | L), depends_on [ids], evidence
  problems    plain-words notes on entries that do not fit the shape (shown on the page; the rest still shows)
A missing or unreadable file, or one that is not this shape at all, gives {"error": why, "path", "saved"}: the page
says so and when the file was last saved, never an empty page (rule 5)."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

from server import engine  # noqa: F401  (engine on sys.path)

from kindling import jobview  # noqa: E402

M_STATUS = ("done", "active", "next", "later")
T_STATUS = ("now", "next", "blocked", "done")
EFFORT = ("S", "M", "L")


def path() -> Path:
    env = os.environ.get("KINDLING_MILESTONES")
    return Path(env) if env else jobview.shared_root() / "handover" / "milestones.json"


def _saved(p: Path) -> str | None:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    except OSError:
        return None


def _text(v) -> str:
    return v.strip() if isinstance(v, str) else ("" if v is None else str(v))


def _ids(v) -> list:
    if v is None or v == "":
        return []
    return [_text(x) for x in (v if isinstance(v, list) else [v]) if _text(x)]


def _rank(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read(p: Path | None = None) -> dict:
    p = p or path()
    out = {"path": str(p), "saved": _saved(p)}
    if not p.exists():
        return dict(out, error="the milestones file is not there yet (the coordinator writes it)")
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        return dict(out, error=f"the milestones file cannot be read: {type(exc).__name__}: {exc}")
    except json.JSONDecodeError as exc:
        return dict(out, error=f"the milestones file is not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})")
    if not isinstance(d, dict):
        return dict(out, error="the milestones file is not a JSON object with milestones and tasks")
    ms_in, ts_in = d.get("milestones"), d.get("tasks")
    if not isinstance(ms_in, list) or not ms_in:
        return dict(out, error="the milestones file lists no milestones (\"milestones\" must be a non-empty list)")
    problems: list = []
    ms = []
    for i, m in enumerate(ms_in):
        if not isinstance(m, dict):
            problems.append(f"milestone {i + 1} is not an object; left out")
            continue
        mid = _text(m.get("id")) or f"m{i + 1}"
        st = _text(m.get("status")).lower()
        if st not in M_STATUS:
            problems.append(f"milestone {mid}: status \"{_text(m.get('status'))}\" is not one of {', '.join(M_STATUS)}; shown as later")
            st = "later"
        dw = []
        for x in m.get("done_when") or []:
            if isinstance(x, dict) and _text(x.get("text")):
                dw.append({"text": _text(x["text"]), "done": x.get("done") is True})
            elif isinstance(x, str) and x.strip():
                dw.append({"text": x.strip(), "done": False})
            else:
                problems.append(f"milestone {mid}: a done-when entry has no text; left out")
        ms.append({"id": mid, "order": _rank(m.get("order")), "name": _text(m.get("name")) or mid, "status": st,
                   "done_when": dw, "done": sum(1 for x in dw if x["done"]), "total": len(dw), "_i": i})
    ms.sort(key=lambda m: (m["order"] is None, m["order"] if m["order"] is not None else 0, m["_i"]))
    for m in ms:
        m.pop("_i")
    seen: dict = {}
    for m in ms:
        if m["id"] in seen:
            problems.append(f"milestone id {m['id']} is used twice")
        seen[m["id"]] = m
    act = [m for m in ms if m["status"] == "active"]
    if len(act) > 1:
        problems.append("more than one milestone is marked active: " + ", ".join(m["name"] for m in act))
    active = (act[0] if act else next((m for m in ms if m["status"] != "done"), None))
    if not act and active:
        problems.append(f"no milestone is marked active; showing the first not done ({active['name']})")

    tasks = []
    if ts_in is None:
        problems.append("the file lists no tasks yet")
        ts_in = []
    elif not isinstance(ts_in, list):
        problems.append("\"tasks\" is not a list; no tasks shown")
        ts_in = []
    for i, t in enumerate(ts_in):
        if not isinstance(t, dict):
            problems.append(f"task {i + 1} is not an object; left out")
            continue
        tid = _text(t.get("id"))
        title = _text(t.get("title")) or tid or f"task {i + 1}"
        st = _text(t.get("status")).lower()
        if st not in T_STATUS:
            problems.append(f"task {title}: status \"{_text(t.get('status'))}\" is not one of {', '.join(T_STATUS)}; shown as next")
            st = "next"
        rk = _rank(t.get("rank"))
        if rk is None:
            problems.append(f"task {title} has no rank; listed last")
        mid = _text(t.get("milestone"))
        if mid and mid not in seen:
            problems.append(f"task {title}: milestone {mid} is not in the milestones list")
        eff = _text(t.get("effort")).upper()
        tasks.append({"rank": rk, "id": tid, "title": title, "why": _text(t.get("why")), "milestone": mid,
                      "milestone_name": seen[mid]["name"] if mid in seen else mid, "owner": _text(t.get("owner")),
                      "status": st, "effort": eff if eff in EFFORT else "", "depends_on": _ids(t.get("depends_on")),
                      "evidence": _text(t.get("evidence")) if not isinstance(t.get("evidence"), list)
                      else "; ".join(_text(x) for x in t["evidence"] if _text(x)), "_i": i})
    tasks.sort(key=lambda t: (t["rank"] is None, t["rank"] if t["rank"] is not None else 0, t["_i"]))
    ranks = [t["rank"] for t in tasks if t["rank"] is not None]
    if len(ranks) != len(set(ranks)):
        problems.append("two or more tasks share a rank; they show in file order")
    byid = {t["id"]: t for t in tasks if t["id"]}
    for t in tasks:
        t.pop("_i")
        t["depends_open"] = [x for x in t["depends_on"] if x in byid and byid[x]["status"] != "done"]
        t["depends_on_titles"] = [byid[x]["title"] if x in byid else x for x in t["depends_on"]]
    for m in ms:
        mt = [t for t in tasks if t["milestone"] == m["id"]]
        m["tasks_total"], m["tasks_done"] = len(mt), sum(1 for t in mt if t["status"] == "done")
    return dict(out, ok=True, updated=_text(d.get("updated")), goal=_text(d.get("goal")), sample=d.get("sample") is True,
                milestones=ms, active=active["id"] if active else None, tasks=tasks, problems=problems)
