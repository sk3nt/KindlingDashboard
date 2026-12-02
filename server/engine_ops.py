"""Section 3, Track and run the engine.

Tracking is read-only, from existing sources: runner.job and spend.recorded events (jobs per lane with step version,
model, tokens and cost: the rule 12 fields), the budget ledger through the engine's BudgetClient (spend against
each game's ceiling, warn level and per-run caps; held runs and why) and a tail of logs/events.jsonl.

Actions are Steven-only (his token, checked in app.py) and call the engine's own code, never a copy of it:
  - start / cancel / retry a job: the Step 4 runner (Runner in the engine repo's dashboard/server/runner.py, run
    in place). Its dispatch keeps every gate: lane, editor check (rule 1), profile check and canary (Step 5),
    estimate and budget guard (rule 6: no spend without its approval). The runner starts only on Steven's first
    action, or with --runner; nothing runs because the page was opened.
  - merge kindling/work into main: kindling.workrepo.merge_plan (a dry run, writes nothing) and apply_merge (the
    Step 9 operation: uncommitted writes into main's working tree with a restore point), the latter only when the
    click names the exact commits the dry run showed.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import pathlib
import threading
from collections import defaultdict

from . import morning
from .queuewrite import Refused
from .sources import Blocked, Engine, now_iso, tile

TAIL = 200
TERMINAL = ("ok", "error", "cancelled")


def _jobs_from_events(events: list[dict]) -> dict[str, dict]:
    jobs: dict[str, dict] = {}
    spend: dict[str, dict] = defaultdict(lambda: {"tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "models": set()})
    for e in events:
        jid = e.get("job_id")
        if not jid:
            continue
        p = e.get("payload") or {}
        if e.get("type") == "runner.job":
            j = jobs.setdefault(jid, {"job_id": jid})
            j.update({k: p.get(k) for k in ("state", "lane", "step", "step_version", "estimate_usd", "estimate_kind",
                                             "hold_reason", "hold_kind", "reason", "started_at", "finished_at",
                                             "created_at", "updated_at", "args", "game", "project")})
            j["step_version"] = p.get("step_version") or e.get("step_version")
            j["ts"] = e.get("ts")
        elif e.get("type") == "spend.recorded":
            s = spend[jid]
            s["tokens_in"] += int(p.get("tokens_in") or 0)
            s["tokens_out"] += int(p.get("tokens_out") or 0)
            s["cost_usd"] += float(p.get("cost_usd") or 0)
            if p.get("model"):
                s["models"].add(str(p["model"]))
    for jid, j in jobs.items():
        s = spend.get(jid)
        j["tokens_in"] = s["tokens_in"] if s else None
        j["tokens_out"] = s["tokens_out"] if s else None
        j["cost_usd"] = round(s["cost_usd"], 4) if s else None
        j["model"] = ", ".join(sorted(s["models"])) if s and s["models"] else None
    return jobs


class Ops:
    """Holds the engine runner once Steven starts it. One per server."""

    def __init__(self, eng: Engine, code: pathlib.Path, autostart: bool = False):
        self.eng, self.code = eng, code
        self._runner = None
        self._lock = threading.Lock()
        self.runner_error = None
        if autostart:
            try:
                self.runner()
            except Exception as e:
                self.runner_error = f"{type(e).__name__}: {e}"

    # -- the engine's runner -----------------------------------------------------------------------------------
    def runner(self):
        with self._lock:
            if self._runner is None:
                from kindling.runner import config as rconfig
                from dashboard.server import runner as engine_runner
                from dashboard.server.config import DashboardConfig
                rcfg = rconfig.load(self.eng.p("config/runner.toml"), self.eng.root)
                cfg = DashboardConfig(host="127.0.0.1", port=0, events_path=self.eng.p("logs/events.jsonl"),
                                      db_path=self.eng.p("data/dashboard-v2-runner.db"), queue_path=self.eng.queue_files()[-1],
                                      sample=False, tail_interval=1, queue_interval=5)
                cfg.db_path.parent.mkdir(parents=True, exist_ok=True)
                r = engine_runner.Runner(cfg, rcfg)
                r.start()
                self._runner = r
            return self._runner

    def runner_state(self) -> dict:
        if self._runner is None:
            return {"running": False, "note": self.runner_error or "the runner starts on your first action (or start the server with --runner)"}
        r = self._runner
        return {"running": True, "lanes": r.lanes(), "last_error": r.last_error}

    # -- tracking ------------------------------------------------------------------------------------------------
    def build(self, job_filter: str = "") -> dict:
        ev = self.eng.events()
        events = ev.value["events"]

        def jobs():
            js = _jobs_from_events(events)
            rcfg = self.eng.toml("config/runner.toml", "runner config").value
            lanes = list((rcfg.get("lanes") or {}).keys())
            by_lane = {l: {"active": [], "recent": []} for l in lanes}
            for j in sorted(js.values(), key=lambda j: j.get("ts") or "", reverse=True):
                lane = by_lane.setdefault(j.get("lane") or "?", {"active": [], "recent": []})
                (lane["recent"] if j.get("state") in TERMINAL else lane["active"]).append(j)
            for l in by_lane.values():
                l["recent"] = l["recent"][:8]
            return {"lanes": by_lane, "runner": self.runner_state(), "prov": ev.prov}

        def spend():
            from kindling.budget.client import BudgetClient
            from kindling.budget.ledger import LedgerError
            b = self.eng.toml("config/budget.toml", "budget config")
            ledger = self.eng.p("logs/spend.jsonl")
            client = BudgetClient(self.eng.root)
            games = []
            for g in (b.value.get("games") or {}):
                try:
                    lines = client.ledger.read()
                    tot = client._totals(lines, g, _dt.datetime.now(_dt.timezone.utc).date())
                except LedgerError as e:
                    games.append({"game": g, "blocked": True, "reason": f"ledger unreadable: {e}"})
                    continue
                lim = b.value["games"][g]
                games.append({"game": g, "spent_today_usd": round(tot["spent_today_usd"], 4), "spent_total_usd": round(tot["spent_total_usd"], 4),
                              "reserved_usd": round(tot["reserved_usd"], 4), "ceiling_usd": lim.get("ceiling_usd"), "warn_usd": lim.get("warn_usd"),
                              "per_run_cap_usd": lim.get("per_run_cap_usd")})
            held = [{"job_id": j["job_id"], "step": j.get("step"), "lane": j.get("lane"), "reason": j.get("hold_reason"), "kind": j.get("hold_kind")}
                    for j in _jobs_from_events(events).values() if j.get("state") == "held"]
            holds = [{"ts": e["ts"], "job_id": e.get("job_id"), "reason": (e.get("payload") or {}).get("reason")}
                     for e in events if e.get("type") == "budget.hold"][-5:]
            return {"games": games, "held_jobs": held, "budget_holds": holds,
                    "prov": b.prov + ([self.eng.prov(ledger)] if ledger.exists() else []) + ev.prov}

        def logs():
            sel = [e for e in events if not job_filter or (e.get("job_id") or "").startswith(job_filter)]
            tail = sel[-TAIL:]
            return {"lines": [{"ts": e.get("ts"), "type": e.get("type"), "job_id": e.get("job_id"), "step": e.get("step"),
                               "game": e.get("game"), "payload": json.dumps(e.get("payload"), ensure_ascii=False)[:400]} for e in reversed(tail)],
                    "filter": job_filter, "bad_lines": ev.value["bad_lines"], "prov": ev.prov}

        def steps():
            from kindling.runner import loader
            return {"items": [{"name": s["name"], "label": s.get("label"), "error": s.get("error")} for s in loader.list_steps()],
                    "lanes": list((self.eng.toml("config/runner.toml", "runner config").value.get("lanes") or {}).keys()),
                    "prov": [{"file": "engine:kindling/steps/*.py", "read_at": now_iso(), "mtime": None}]}

        return {"jobs": tile(jobs), "spend": tile(spend), "logs": tile(logs), "steps": tile(steps)}

    # -- Steven's actions ----------------------------------------------------------------------------------------
    def start(self, body: dict) -> dict:
        from dashboard.server.runner import ActionError
        step = str(body.get("step") or "")
        args = body.get("args") or {}
        if not isinstance(args, dict):
            raise Refused(400, "args must be a JSON object")
        try:
            job = self.runner().enqueue(step, args, lane=body.get("lane") or None, source="dashboard-v2")
        except ActionError as e:
            raise Refused(e.status, e.reason)
        return {"ok": True, "job_id": job["job_id"], "lane": job["lane"], "state": job["state"]}

    def cancel(self, body: dict) -> dict:
        from dashboard.server.runner import ActionError
        try:
            job = self.runner().cancel(str(body.get("job_id") or ""), source="dashboard-v2")
        except ActionError as e:
            raise Refused(e.status, e.reason)
        return {"ok": True, "job_id": job["job_id"], "state": job["state"]}

    def retry(self, body: dict) -> dict:
        from dashboard.server.runner import ActionError
        try:
            job = self.runner().retry(str(body.get("job_id") or ""), source="dashboard-v2")
        except ActionError as e:
            raise Refused(e.status, e.reason)
        return {"ok": True, "job_id": job["job_id"], "retry_of": body.get("job_id")}

    def _main(self):
        from kindling.config import resolve_project_root
        return resolve_project_root("main")

    def merge_dry_run(self) -> dict:
        """What a merge would write and every reason it cannot run now. Writes nothing (workrepo.merge_plan)."""
        from kindling import workrepo
        os.environ["GIT_OPTIONAL_LOCKS"] = "0"  # reads only: no index refresh in the work repo
        work = morning.work_repo(self.eng)
        main = self._main()
        plan = workrepo.merge_plan(work, main.path)
        self._plan = plan  # the merge on Steven's click applies exactly the plan this check produced
        problems = list(plan["problems"])
        is_open, why = main.editor_check()
        if is_open:
            problems.insert(0, f"the Unity editor has main open ({why}); close it first")
        if workrepo.blocked(work):
            problems.append(f"work repo blocked: {workrepo.blocked(work)}")
        if workrepo.dirty(work):
            problems.append("work repo has uncommitted changes (a job is running or failed)")
        if not plan["files"]:
            problems.append("nothing to merge: kindling/work has no changes against main's latest snapshot")
        # the same gates the Step 9 merge had: a passed build of this exact commit, no failed reproducibility
        # check and no open reconciler conflict (from builds/*/build.json and the events)
        passed = None
        bdir = self.eng.p("builds")
        if bdir.is_dir():
            for d in sorted(bdir.iterdir(), reverse=True):
                try:
                    rec = json.loads((d / "build.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if rec.get("status") == "passed" and rec.get("work_commit") == plan["work"]:
                    passed = rec.get("build_id")
                    break
        if plan["files"] and not passed:
            problems.append(f"no passed build of kindling/work {plan['work'][:10]} yet; build and smoke-test it first")
        evs = self.eng.events().value["events"]
        checks, conflicts = {}, {}
        for e in evs:
            p = e.get("payload") or {}
            if e.get("type") == "reconcile.check" and e.get("project") == "work":
                checks[p.get("level")] = p
            elif e.get("type") == "reconcile.conflict":
                conflicts[p.get("conflict_id")] = p
            elif e.get("type") == "reconcile.resolved":
                conflicts.pop(p.get("conflict_id"), None)
        for level, p in checks.items():
            if p.get("result") == "fail":
                problems.append(f"reproducibility check failed for level {level}: {p.get('reason')}")
        if conflicts:
            problems.append(f"{len(conflicts)} open reconciler conflict(s); decide them first")
        counts = defaultdict(int)
        for f in plan["files"]:
            counts[f["status"]] += 1
        top = defaultdict(int)
        for f in plan["files"]:
            top["/".join(f["path"].split("/")[:2])] += 1
        return {"dry_run": True, "work": plan["work"], "snapshot": plan["snapshot"], "main": str(main.path),
                "files_total": len(plan["files"]), "by_status": dict(counts),
                "by_folder": sorted(top.items(), key=lambda kv: -kv[1])[:15],
                "files": [{"path": f["path"], "status": f["status"]} for f in plan["files"][:300]],
                "problems": problems, "can_merge": not problems, "build": passed, "checked_at": now_iso()}

    def merge_apply(self, body: dict) -> dict:
        """The Step 9 merge on Steven's click: only if the dry run he saw is still exactly true."""
        from kindling import workrepo
        dry = self.merge_dry_run()
        if body.get("work") != dry["work"] or body.get("snapshot") != dry["snapshot"]:
            raise Refused(409, "kindling/work or main's snapshot moved since your dry run; run the dry run again and look")
        if dry["problems"]:
            raise Refused(409, "cannot merge now: " + "; ".join(dry["problems"]))
        work, main, plan = morning.work_repo(self.eng), self._main(), self._plan
        merge_id = _dt.datetime.now().strftime("m-%Y%m%d-%H%M%S")
        return {"ok": True, **workrepo.apply_merge(work, main.path, self.eng.p("logs/merges"), plan, merge_id)}
