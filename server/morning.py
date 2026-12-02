"""Section 2, Morning review: what the night produced, what the judges said, and Steven's scores and acceptances.

"Last night" is everything since Steven's last "Done reviewing" (a report.seen event), or the last 24 hours when
there is none. Every part reads an existing source; nothing here is a new source of truth:
  - commits: the game repo (main), the work repo's main-snapshot and kindling/work (read-only git, no locks)
  - builds/<id>/build.json (latest player build and its smoke test)
  - reports/**.md (judge verdict lines: "<judge> ... N/10"; judge names are config, server/config.toml)
  - logs/events.jsonl (blocked jobs, escalations, holds, Steven's scores, spend)
  - the queue (finished tasks awaiting Steven's acceptance) and step.status events (steps awaiting acceptance)
Writes happen only on Steven's click with his token (app.py): score.recorded, acceptance.recorded, report.seen
events and the queue's Accepted / sent-back line.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import pathlib
import re
import subprocess
import tomllib
from collections import defaultdict

from . import dev
from .sources import Blocked, Engine, iso, now_iso, tile

HERE = pathlib.Path(__file__).resolve().parent
REPORT_SCAN_LIMIT = 5000  # markdown files looked at per request, newest first
JUDGE_LINE = r"\b({names})\b[^\n]{{0,80}}?(\d+(?:\.\d+)?)\s*/\s*10"


def config() -> dict:
    p = HERE / "config.toml"
    return tomllib.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def parse_ts(s: str) -> _dt.datetime:
    d = _dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return d if d.tzinfo else d.astimezone()


def window(events: list[dict]) -> dict:
    seen = [e for e in events if e.get("type") == "report.seen"]
    now = _dt.datetime.now().astimezone()
    if seen:
        last = max(seen, key=lambda e: e["ts"])
        return {"start": parse_ts(last["ts"]), "end": now, "why": f"since you marked the review done ({last['ts'][:16].replace('T', ' ')} UTC)"}
    return {"start": now - _dt.timedelta(hours=24), "end": now, "why": "the last 24 hours (no review marked done yet)"}


def _git(repo: pathlib.Path, *args: str) -> str:
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0="*")
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", env=env, timeout=20)
    if r.returncode != 0:
        raise Blocked("git", f"git {' '.join(args[:2])} in {repo} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def work_repo(eng: Engine) -> pathlib.Path:
    y = eng.p("config/kindling.yaml")
    if not y.is_file():
        raise Blocked("work repo", "config/kindling.yaml missing")
    m = re.search(r"^\s*work:\s*['\"]?([^'\"\n#]+?)['\"]?\s*(?:#.*)?$", y.read_text(encoding="utf-8"), re.M)
    if not m:
        raise Blocked("work repo", "config/kindling.yaml names no work destination")
    p = pathlib.Path(m.group(1))
    p = p if p.is_absolute() else eng.root / p
    if not (p / ".git").exists():
        raise Blocked("work repo", f"{p} is not a git repo")
    return p


def build(eng: Engine) -> dict:
    ev = eng.events()
    events = ev.value["events"]
    win = window(events)
    start, end = win["start"], win["end"]

    def in_win(e) -> bool:
        try:
            return start <= parse_ts(e["ts"]) <= end
        except Exception:
            return False

    def night():
        out = {"prov": []}
        # commits
        commits = {}
        if eng.game and (eng.game / ".git").exists():
            commits["main"] = _git(eng.game, "log", "-1", "--format=%h %cI %s").strip()
        else:
            commits["main"] = {"blocked": True, "reason": f"game repo not found at {eng.game}"}
        try:
            w = work_repo(eng)
            for ref in ("main-snapshot", "kindling/work"):
                commits[ref] = _git(w, "log", "-1", "--format=%h %cI %s", ref).strip()
            out["prov"].append({"file": f"git {w}", "read_at": now_iso(), "mtime": None})
        except Blocked as b:
            commits["main-snapshot"] = commits["kindling/work"] = b.tile()
        out["commits"] = commits
        # latest player build
        bdir = eng.p("builds")
        recs = []
        if bdir.is_dir():
            for d in bdir.iterdir():
                f = d / "build.json"
                if f.is_file():
                    try:
                        recs.append((json.loads(f.read_text(encoding="utf-8")), f))
                    except (OSError, json.JSONDecodeError):
                        continue
        if not recs:
            out["build"] = {"blocked": True, "reason": "no build record in builds/*/build.json"}
        else:
            b, f = max(recs, key=lambda r: str(r[0].get("started_at", "")))
            player = pathlib.Path(b.get("player") or "")
            started = b.get("started_at")
            fresh = bool(started) and parse_ts(started) >= start
            out["build"] = {"id": b.get("build_id"), "status": b.get("status"), "smoke": b.get("smoke"), "reason": b.get("reason"),
                            "started_at": started, "fresh": fresh, "work_commit": (b.get("work_commit") or "")[:7],
                            "playable": b.get("playable"), "folder": str(player.parent) if b.get("player") else None,
                            "checks": [c.get("check") + (": ok" if c.get("ok") else ": FAILED") for c in b.get("checks", [])]}
            out["prov"].append(eng.prov(f))
        return out

    def changes():
        w = work_repo(eng)
        since = start.isoformat()
        raw = _git(w, "log", "kindling/work", "--first-parent", f"--since={since}", "--max-count=100",
                   "--format=%x1e%h%x1f%cI%x1f%s%x1f%b")
        items = []
        reports = sorted(x.name for x in eng.p("reports").glob("*.md")) if eng.p("reports").is_dir() else []
        for chunk in raw.split("\x1e")[1:]:
            sha, at, subject, body = (chunk.split("\x1f") + [""] * 4)[:4]
            tr = dict(l.split(": ", 1) for l in body.splitlines() if l.startswith("Kindling-") and ": " in l)
            job = tr.get("Kindling-Job", "").strip()
            evidence = []
            if job and eng.p(f"logs/runner/{job}").is_dir():
                evidence.append(f"logs/runner/{job}/")
            m = re.search(r"\bTask (\d+[a-z]?)\b", subject) or re.search(r"-(\d+[a-z]?)$", job)
            if m:
                evidence += [f"reports/{r}" for r in reports if r.startswith(m.group(1) + "-")][-1:]
            items.append({"commit": sha, "at": at, "subject": subject, "job": job or None, "step": tr.get("Kindling-Step"),
                          "evidence": evidence})
        return {"items": items, "repo": str(w), "prov": [{"file": f"git {w} kindling/work", "read_at": now_iso(), "mtime": None}]}

    def judges():
        names = config().get("morning", {}).get("judges") or []
        if not names:
            raise Blocked("judges", "server/config.toml names no judges ([morning] judges)")
        rx = re.compile(JUDGE_LINE.format(names="|".join(map(re.escape, names))))
        root = eng.p("reports")
        if not root.is_dir():
            raise Blocked("judges", "reports/ missing")
        t0 = start.timestamp()
        files = []
        for dirpath, dirnames, filenames in os.walk(root):
            for fn in filenames:
                if fn.endswith(".md"):
                    p = pathlib.Path(dirpath) / fn
                    try:
                        mt = p.stat().st_mtime
                    except OSError:
                        continue
                    if mt >= t0:
                        files.append((mt, p))
        files.sort(reverse=True)
        verdicts = defaultdict(list)
        for mt, p in files[:REPORT_SCAN_LIMIT]:
            try:
                head = p.read_text(encoding="utf-8", errors="replace")[:4000]
            except OSError:
                continue
            first = head.splitlines()[0] if head else ""
            # a judge's own verdict file: its first line names the judge and the score
            m = rx.search(first)
            if m:
                verdicts[m.group(1)].append({"score": float(m.group(2)), "line": first.lstrip("# ").strip(),
                                             "report": eng.rel(p).split(":", 1)[1], "mtime": iso(mt)})
        out = []
        for n in names:
            vs = verdicts.get(n, [])
            out.append({"judge": n, "latest": vs[0] if vs else None, "earlier": [v["score"] for v in vs[1:6]], "count": len(vs)})
        return {"items": out, "scanned": min(len(files), REPORT_SCAN_LIMIT),
                "prov": [{"file": "engine:reports/**/*.md changed since " + start.isoformat(timespec="minutes"), "read_at": now_iso(), "mtime": None}]}

    def blocked_steps():
        items = []
        for e in events:
            if not in_win(e):
                continue
            p = e.get("payload") or {}
            t = e.get("type")
            if t == "job.finished" and p.get("status") in ("error", "blocked"):
                items.append({"kind": f"job {p.get('status')}", "what": e.get("step") or e.get("job_id"), "reason": p.get("blocked_reason") or "no reason recorded", "ts": e["ts"]})
            elif t == "gate.failed":
                items.append({"kind": "gate failed", "what": e.get("step") or p.get("gate"), "reason": p.get("reason") or json.dumps(p)[:200], "ts": e["ts"]})
            elif t == "budget.hold":
                items.append({"kind": "spend held", "what": e.get("job_id"), "reason": p.get("reason") or "no reason recorded", "ts": e["ts"]})
        esc = {}
        for e in events:  # escalations stay until closed, whenever they opened
            p = e.get("payload") or {}
            if e.get("type") == "escalation.opened":
                esc[p.get("id")] = {"kind": "escalation", "what": p.get("id"), "reason": p.get("reason") or p.get("why") or p.get("summary") or "no reason recorded", "ts": e["ts"]}
            elif e.get("type") == "escalation.closed":
                esc.pop(p.get("id"), None)
        items += list(esc.values())
        items.sort(key=lambda x: x["ts"], reverse=True)
        return {"items": items, "prov": ev.prov}

    def scores():
        mine = [e for e in events if e.get("type") == "score.recorded" and (e.get("payload") or {}).get("source") == "steven"]
        spend = [e for e in events if e.get("type") == "spend.recorded"]
        trend = []
        for e in mine:
            p = e["payload"]
            night_end = parse_ts(e["ts"])
            ns = parse_ts(p["night_start"]) if p.get("night_start") else night_end - _dt.timedelta(hours=24)
            cost = sum(float((s.get("payload") or {}).get("cost_usd") or 0) for s in spend if ns <= parse_ts(s["ts"]) <= night_end)
            trend.append({"ts": e["ts"], "night": ns.date().isoformat(), "fun": p.get("fun"), "look": p.get("look"), "note": p.get("note", ""),
                          "cost_usd": round(cost, 2),
                          "fun_per_usd": round(p["fun"] / cost, 2) if cost and p.get("fun") else None,
                          "look_per_usd": round(p["look"] / cost, 2) if cost and p.get("look") else None})
        this_night = [t for t in trend if parse_ts(t["ts"]) >= start]
        return {"trend": trend[-30:], "this_night": this_night[-1] if this_night else None, "prov": ev.prov}

    def to_accept():
        items = []
        try:
            q = eng.queue_text()
            for t in dev.parse_tasks(q.value):
                if t["k"] == "review":
                    items.append({"kind": "task", "id": t["id"], "title": t["title"], "status": t["status"]})
            prov = list(q.prov)
        except Blocked as b:
            items.append({"kind": "blocked", **b.tile()})
            prov = []
        latest = {}
        for e in events:
            if e.get("type") == "step.status":
                p = e.get("payload") or {}
                latest[str(p.get("step_no"))] = (p, e)
        for sid, (p, e) in latest.items():
            if p.get("state") == "awaiting_acceptance":
                items.append({"kind": "step", "id": sid, "title": p.get("name") or f"Engine step {sid}", "status": "awaiting acceptance",
                              "evidence": p.get("evidence_path")})
        return {"items": items, "prov": prov + ev.prov}

    return {"window": {"start": start.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"), "why": win["why"]},
            "night": tile(night), "changes": tile(changes), "judges": tile(judges), "stuck": tile(blocked_steps),
            "scores": tile(scores), "accept": tile(to_accept)}
