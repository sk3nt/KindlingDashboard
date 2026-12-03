"""Section 5, Builds (engine queue task 99, Bengt; Tor judges): the gate ledger, the build queue, copies and locks, and
the next merge into the game's main with its preconditions and the commit the merge cap chooses.

Read-only on every repo and folder, like Branches (server/branches.py): git runs with --no-optional-locks and
safe.directory=* through the environment, no lock is taken, nothing is written. Generated on each request (cached
for CACHE_SECONDS); open pages redraw when the ledger, the locks or the job folders change (signature "builds").

Engine files read (all under the engine's main checkout, also when the server runs from a worktree):
  logs/gates/<commit>.json           the ledger: one row per kindling/work commit (kindling/gates.py)
  logs/gates/forced/<commit>.json    forced-failure runs (never count as green)
  logs/runner/<job>/job.json         runner jobs of the gate and build steps, result.json once finished
  logs/gate-jobs/<job>/              gate runs started by hand (tools/gate.py)
  logs/locks/*.json                  locks; logs/merges/m-*/manifest.json  merges into main
  copies/*                           Unity copies; copies/gate is the fast gate's worktree of the work repo
The merge choice mirrors kindling/gates.choose(): the newest green commit (fast gate passed) among the first `cap`
first-parent commits of kindling/work after the last merge, with a passed night gate at or after it."""
from __future__ import annotations

import json
import pathlib
import threading
import time
import tomllib
from typing import Callable

from .branches import HERE, common_root, dirty, git, is_repo, last_merge, ok, read_locks, rev
from .sources import Blocked, Engine, now_iso, tile

CACHE_SECONDS = 20.0
GATE_STEPS = ("gate.fast", "gate.night", "build.player", "smoke.player")


def settings() -> dict:
    try:
        cfg = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8")).get("builds", {})
    except (OSError, tomllib.TOMLDecodeError):
        cfg = {}
    return {"cap": int(cfg.get("cap", 20)), "ledger_rows": int(cfg.get("ledger_rows", 40)),
            "jobs": int(cfg.get("jobs", 25)), "target_seconds": float(cfg.get("target_seconds", 120))}


def _json(p: pathlib.Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _when(r: dict) -> str:
    return max((r.get(k) or {}).get("finished") or "" for k in ("fast", "night"))


def row_view(r: dict) -> dict:
    f, n = r.get("fast") or {}, r.get("night") or {}
    sm = f.get("smoke") or {}
    return {"commit": r.get("commit", ""), "short": r.get("commit", "")[:10], "subject": (r.get("subject") or "")[:140],
            "tree": (r.get("tree") or "")[:10],
            "fast": None if not f else {
                "result": f.get("result"), "reason": f.get("reason"), "seconds": f.get("seconds"),
                "build_seconds": (f.get("build") or {}).get("seconds"), "build": (f.get("build") or {}).get("result"),
                "fps": sm.get("fps"), "p95_ms": (sm.get("frame") or {}).get("p95_ms"), "screenshot": sm.get("screenshot"),
                "checks": [{"check": c.get("check"), "ok": c.get("ok"), "detail": c.get("detail")} for c in sm.get("checks") or []],
                "copy": f.get("copy"), "locks": f.get("locks"), "started": f.get("started"), "finished": f.get("finished"),
                "waited": f.get("waited_for_locks_seconds"), "forced": f.get("forced"), "source": f.get("source")},
            "night": None if not n else {
                "result": n.get("result"), "reason": n.get("reason"), "seconds": n.get("seconds"),
                "checks": [{"check": c.get("check"), "ok": c.get("ok"), "detail": c.get("detail")} for c in n.get("checks") or []],
                "route": n.get("route"), "finished": n.get("finished")},
            "runs": len(r.get("runs") or [])}


def ledger(root: pathlib.Path, limit: int) -> dict:
    d = root / "logs" / "gates"
    if not d.is_dir():
        raise Blocked("gate ledger", f"no ledger at {d} (no gate has run yet)")
    rows = [x for x in (_json(p) for p in d.glob("*.json")) if x and x.get("commit")]
    files = [x for x in (_json(p) for p in (d / "forced").glob("*.json")) if x] if (d / "forced").is_dir() else []
    forced = []      # one row per forced run: the newest is `fast`, earlier ones of the same commit are in `runs`
    for x in files:
        forced += [{**x, "fast": e, "night": None, "runs": []} for e in [x.get("fast")] + [
            r for r in x.get("runs") or [] if r.get("kind", "fast") == "fast"] if e]
    rows.sort(key=_when, reverse=True)
    forced.sort(key=_when, reverse=True)
    green = sum(1 for r in rows if (r.get("fast") or {}).get("result") == "pass")
    return {"items": [row_view(r) for r in rows[:limit]], "total": len(rows), "green": green,
            "forced": [row_view(r) for r in forced[:limit]], "dir": str(d)}


def jobs(root: pathlib.Path, limit: int) -> dict:
    """Runner jobs of the gate and build steps, and gate runs by hand, newest first."""
    out = []
    for base, kind in ((root / "logs" / "runner", "runner"), (root / "logs" / "gate-jobs", "by hand")):
        if not base.is_dir():
            continue
        for jd in base.iterdir():
            spec = _json(jd / "job.json") if kind == "runner" else None
            if kind == "runner" and (not spec or spec.get("step") not in GATE_STEPS):
                continue
            res = _json(jd / "result.json")
            try:
                mt = max(p.stat().st_mtime for p in jd.iterdir()) if any(jd.iterdir()) else jd.stat().st_mtime
            except OSError:
                continue
            step = spec.get("step") if spec else ("gate.night" if jd.name.startswith("gate-night") else "gate.fast")
            args = (spec or {}).get("args") or {}
            val = (res or {}).get("value") or res or {}
            out.append({"job": jd.name, "kind": kind, "step": step, "lane": (spec or {}).get("lane", "gate"),
                        "commit": str(args.get("commit") or val.get("commit") or "")[:10],
                        "state": ("running" if res is None else (res.get("state") or val.get("gate") or "done")),
                        "gate": val.get("gate"), "reason": (res or {}).get("reason") or val.get("reason"),
                        "updated": mt})
    out.sort(key=lambda j: j["updated"], reverse=True)
    return {"items": out[:limit], "running": sum(1 for j in out if j["state"] == "running")}


def copies(root: pathlib.Path) -> dict:
    c = root / "copies"
    if not c.is_dir():
        raise Blocked("copies", f"no copies folder at {c}")
    rows = []
    for p in sorted(c.iterdir()):
        if not p.is_dir() or p.name.startswith("."):
            continue
        r = {"name": p.name, "path": str(p), "library": (p / "Library").is_dir(), "git": (p / ".git").exists()}
        if r["git"]:
            r["head"] = (rev(p, "HEAD") or "")[:10]
            r["branch"] = ok(p, "rev-parse", "--abbrev-ref", "HEAD")
            d = dirty(p)
            r["dirty"] = len(d) if d is not None else None
        r["role"] = {"work": "the work repo (kindling/work); only the coordinator commits",
                     "gate": "fast and night gate: detached at the commit under test",
                     "pathtracer": "task 96 (Rasmus); never touched by the gate",
                     "night": "night copy", "on-demand": "on-demand copy (Build button)"}.get(p.name, "")
        rows.append(r)
    return {"items": rows}


def next_merge(root: pathlib.Path, game: pathlib.Path | None, cap: int) -> dict:
    work = root / "copies" / "work"
    if not is_repo(work):
        raise Blocked("next merge", f"no work repo at {work}")
    lm = last_merge(root / "logs" / "merges")
    tip, snap = rev(work, "kindling/work"), rev(work, "main-snapshot")
    base = lm["work"] if lm else None
    rng = f"{base}..kindling/work" if base else "main-snapshot..kindling/work"
    todo = ok(work, "rev-list", "--first-parent", "--reverse", rng).split()
    gd = root / "logs" / "gates"
    rows = {c: _json(gd / f"{c}.json") for c in todo}
    night_at = max((i for i, c in enumerate(todo) if ((rows[c] or {}).get("night") or {}).get("result") == "pass"), default=None)
    window = []
    for i, c in enumerate(todo[:cap]):
        f = (rows[c] or {}).get("fast") or {}
        window.append({"commit": c[:10], "full": c, "subject": ok(work, "log", "-1", "--format=%s", c)[:100],
                       "fast": f.get("result") or "none", "reason": f.get("reason"),
                       "night_covered": night_at is not None and night_at >= i})
    greens = [w for w in window if w["fast"] == "pass"]
    covered = [w for w in greens if w["night_covered"]]
    chosen = covered[-1] if covered else None
    if not todo:
        reason = "nothing to merge: kindling/work has no commit after the last merge"
    elif not greens:
        reason = f"no green commit among the {len(window)} oldest of {len(todo)} commits after the last merge (cap {cap})"
    elif not covered:
        reason = (f"newest green commit {greens[-1]['commit']} has no passed night gate at or after it; the merge waits "
                  f"for a night gate (none runs while the PC sleeps)")
    else:
        reason = None
    blocked_by = ok(work, "rev-parse", "--git-path", "kindling-blocked")
    bp = pathlib.Path(blocked_by) if blocked_by and pathlib.Path(blocked_by).is_absolute() else work / (blocked_by or "x")
    wd = dirty(work)
    caught_up = bool(snap and tip) and git(work, "merge-base", "--is-ancestor", snap, tip)[0] == 0
    pre = [
        {"check": "work repo caught up with main's latest snapshot", "ok": caught_up},
        {"check": "work repo clean", "ok": wd == [] if wd is not None else False,
         "detail": f"{len(wd)} uncommitted entries" if wd else None},
        {"check": "work repo not blocked", "ok": not bp.is_file(),
         "detail": bp.read_text(encoding="utf-8").strip()[:200] if bp.is_file() else None},
        {"check": f"a green commit under the cap of {cap}", "ok": bool(greens),
         "detail": greens[-1]["commit"] if greens else None},
        {"check": "a passed night gate at or after it", "ok": bool(covered)},
    ]
    if game:
        pre.append({"check": "game main has no staged changes", "ok": ok(game, "diff", "--cached", "--name-only") == ""})
    return {"last_merge": lm, "ahead": len(todo), "cap": cap, "window": window,
            "chosen": chosen, "position": (window.index(chosen) + 1) if chosen else None, "reason": reason,
            "tip": (tip or "")[:10], "preconditions": pre,
            "command": (f"python tools\\merge_into_main.py --auto" if chosen else None)}


class Builds:
    def __init__(self, eng: Engine, clock: Callable[[], float] = time.time):
        self.eng = eng
        self.root = common_root(eng.root)
        self._cache: tuple[float, dict] | None = None
        self._lock = threading.Lock()

    def watch(self) -> list[pathlib.Path]:
        """Folders whose change redraws the tab: a ledger row written, a lock taken or freed, a job folder made."""
        lg = self.root / "logs"
        return [lg / "gates", lg / "gates" / "forced", lg / "locks", lg / "gate-jobs", lg / "runner", lg / "merges"]

    def build(self, fresh: bool = False) -> dict:
        with self._lock:
            if not fresh and self._cache and time.monotonic() - self._cache[0] < CACHE_SECONDS:
                return self._cache[1]
        d = self._build()
        with self._lock:
            self._cache = (time.monotonic(), d)
        return d

    def _build(self) -> dict:
        import datetime as _dt
        import os
        cfg = settings()
        root = self.root
        locks_dir = pathlib.Path(os.environ.get("KINDLING_LOCK_DIR") or root / "logs" / "locks")
        return {"generated_at": now_iso(), "settings": cfg,
                "ledger": tile(lambda: ledger(root, cfg["ledger_rows"])),
                "jobs": tile(lambda: jobs(root, cfg["jobs"])),
                "copies": tile(lambda: copies(root)),
                "locks": {"items": read_locks(locks_dir, _dt.datetime.now(_dt.timezone.utc)), "dir": str(locks_dir)},
                "next_merge": tile(lambda: next_merge(root, self.eng.game, cfg["cap"]))}
