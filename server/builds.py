"""The Builds page (engine task 99, step 6; Bengt): the build gate as it is since 2026-12-14 (Steven: "daily main
only makes sense"). Read-only, like Branches.

GET /api/builds gives:
  gate    [gate] in the engine's config/runner.toml: on or off, the daily time, the day lane's end, the copy
  next    the next daily gate: off, done for main's head, due, or waiting for the day lane, with the one reason
  main    game main's head and its gate row (fast, night, daily), and the Play main build (jobs.main_play)
  ledger  the newest gate rows (logs/gates/<commit>.json), each with its fast, night and daily results and the
          numbers Steven asks about: build seconds, smoke p95, route bot falls and metres, route p99
  locks   unity-work and gpu: who holds them and who waits (the gate takes both)
  copy    the gate copy (copies/gate): its commit and whether it is clean
Everything comes from the engine's shared logs and git; nothing is written. A source that cannot be read stays in
the answer as a blocked part with its one reason (rule 5), and the rest still shows. Cached BUILDS_CACHE_S seconds,
like /api/branches; ?fresh=1 reads again."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from server import engine  # noqa: F401  (engine on sys.path)

from kindling import dashactions, gates, jobview, locks  # noqa: E402

BUILDS_CACHE_S = 60
LEDGER_ROWS = 12
_CACHE: dict = {}


def _git(repo: Path, *args) -> str:
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", *args], capture_output=True, text=True,
                           timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def _blocked(reason: str) -> dict:
    return {"blocked": True, "reason": reason}


def _check(entry: dict | None, name: str) -> dict | None:
    for c in (entry or {}).get("checks") or (((entry or {}).get("smoke") or {}).get("checks")) or []:
        if c.get("check") == name:
            return c
    return None


def _fast(e: dict | None) -> dict | None:
    if not e:
        return None
    sm, b = e.get("smoke") or {}, e.get("build") or {}
    fr = sm.get("frame") or {}
    return {"result": e.get("result"), "reason": e.get("reason"), "finished": e.get("finished"),
            "build_s": b.get("seconds"), "p95_ms": fr.get("p95_ms"), "fps": sm.get("fps"),
            "forced": e.get("forced"), "waited_s": e.get("waited_for_locks_seconds"), "contaminated": e.get("contaminated")}


def _skipped(checks: list | None) -> list[dict]:
    """Checks that passed by being skipped (engine gates.skipped_checks; rows written before 2026-12-22 have no
    "skipped" list, so it is read from their checks). Steven 2026-12-22: "Yes, mark skipped"."""
    return [{"check": c.get("check"), "why": c.get("detail")} for c in checks or [] if c.get("skipped") and c.get("ok")]


def _night(e: dict | None) -> dict | None:
    if not e:
        return None
    r = e.get("route") or {}
    rep = _check(e, "reproducibility")
    return {"result": e.get("result"), "reason": e.get("reason"), "finished": e.get("finished"),
            "route_done": r.get("completed"), "falls": r.get("falls"), "route_m": r.get("route_m"),
            "p99_ms": r.get("frame_ms_p99"), "repro": (rep or {}).get("detail"),
            "repro_skipped": bool((rep or {}).get("skipped")), "contaminated": e.get("contaminated"),
            "skipped": list(e["skipped"] or []) if "skipped" in e else _skipped(e.get("checks"))}


def _daily(e: dict | None, night: dict | None) -> dict | None:
    if not e:
        return None
    sk = list(e["skipped"] or []) if "skipped" in e else _skipped((night or {}).get("checks"))
    return {"result": e.get("result"), "reason": e.get("reason"), "finished": e.get("finished"),
            "seconds": e.get("seconds"), "on_main": e.get("on_main"), "skipped": sk}


def _row(r: dict) -> dict:
    ends = [((r.get(k) or {}).get("finished") or "") for k in ("fast", "night", "daily")]
    return {"commit": r.get("commit", ""), "short": (r.get("commit") or "")[:9], "subject": (r.get("subject") or "")[:140],
            "fast": _fast(r.get("fast")), "night": _night(r.get("night")), "daily": _daily(r.get("daily"), r.get("night")),
            "last": max(ends), "earlier_runs": len(r.get("runs") or [])}


def next_daily(cfg: dict, head: str, row: dict | None, now_local: datetime) -> dict:
    """The next daily gate and the one reason it will or will not run (the engine's scheduler decides; this mirrors
    its rules: [gate] enabled, daily_at, the day lane, and main having moved since its last daily gate)."""
    if not cfg.get("enabled"):
        return {"state": "off", "why": "[gate] enabled is false in config/runner.toml: the daily gate does not run "
                                       "on its own (Steven turns it on). Bengt runs it by hand: tools/gate.py daily."}
    if not cfg.get("daily_at"):
        return {"state": "off", "why": "[gate] daily_at is empty: no daily time is set."}
    if not head:
        return {"state": "blocked", "why": "game main's head is unreadable"}
    if row and (row.get("daily") or {}).get("result") == "yielded":
        why = f"the last daily gate on {head[:9]} yielded ({row['daily'].get('reason')}): it runs again"
    elif row and row.get("daily"):
        sk = _daily(row["daily"], row.get("night"))["skipped"]
        return {"state": "done", "why": f"game main {head[:9]} already has its daily gate "
                                        f"({row['daily'].get('result')}"
                                        + (", " + ", ".join(f"{s.get('check')} skipped" for s in sk) if sk else "")
                                        + "); the next one runs when main moves."}
    else:
        why = f"game main moved to {head[:9]}"
    if not gates.in_day_lane(now_local, cfg.get("day_lane_end") or "18:00"):
        return {"state": "waiting", "why": f"the day lane is closed (Unity and GPU work ends by "
                                           f"{cfg.get('day_lane_end') or '18:00'}); game main {head[:9]} is gated in "
                                           f"tomorrow's lane, at {cfg['daily_at']}."}
    return {"state": "due", "why": f"{why}: the daily gate runs at {cfg['daily_at']} once "
                                   f"unity-work and gpu are free, and yields to Play."}


def _locks() -> dict:
    try:
        st = locks.status()
    except Exception as exc:  # noqa: BLE001 - the page still shows the rest
        return _blocked(f"lock state unreadable: {type(exc).__name__}: {exc}")
    by_name = {r.get("name"): r for r in st if isinstance(r, dict)}     # locks.status(): held locks, then waiters only
    items = []
    for name in gates.GATE_LOCKS:
        r = by_name.get(name) or {}
        held = bool(r.get("held"))
        items.append({"name": name, "held": held, "by": r.get("by") if held else None,
                      "why": r.get("why") if held else None, "since": r.get("since") if held else None,
                      "stale": bool(r.get("stale")) if held else False,
                      "waiting": [{"by": w.get("by"), "why": w.get("why")} for w in (r.get("queue") or [])
                                  if isinstance(w, dict)]})
    return {"items": items}


def _copy() -> dict:
    p = jobview.shared_root() / "copies" / "gate"
    if not (p / ".git").exists():
        return {"path": str(p), "exists": False, "note": "no gate copy yet: the first gate makes it"}
    head = _git(p, "rev-parse", "HEAD")
    if not head:
        return {"path": str(p), "exists": True, "blocked": True, "reason": "git cannot read the gate copy"}
    dirty = [l for l in _git(p, "status", "--porcelain", "--untracked-files=no").splitlines() if l.strip()]
    return {"path": str(p), "exists": True, "commit": head[:9], "clean": not dirty, "changed": len(dirty)}


def builds(now: float | None = None, force: bool = False, *, now_local: datetime | None = None) -> dict:
    now = now or time.time()
    if not force and _CACHE.get("at") and now - _CACHE["at"] < BUILDS_CACHE_S:
        return _CACHE["data"]
    out: dict = {"at": datetime.now().astimezone().isoformat(timespec="seconds")}
    cfg = gates.gate_config()
    out["gate"] = {k: cfg.get(k) for k in ("enabled", "daily_at", "day_lane_end", "main_branch", "project",
                                           "route_player_name", "night_levels")}
    game = Path(dashactions.GAME_ROOT)
    head = _git(game, "rev-parse", cfg.get("main_branch") or "main")
    ldir = gates.ledger_dir()
    if not ldir.is_dir():
        out["ledger"] = _blocked(f"no ledger at {ldir}: no gate has run on this PC")
        rows = []
    else:
        rows = gates.rows(ldir)
        rows.sort(key=lambda r: _row(r)["last"], reverse=True)   # daily entries count too
        items = [_row(r) for r in rows[:LEDGER_ROWS]]
        out["ledger"] = {"dir": str(ldir), "total": len(rows), "items": items,
                         "daily_pass": sum(1 for r in rows if (r.get("daily") or {}).get("result") == "pass"),
                         # Tor 2026-12-22: a pass with a skipped check is counted apart, never as a plain pass
                         "daily_pass_skipped": sum(1 for r in rows if (r.get("daily") or {}).get("result") == "pass"
                                                   and _daily(r.get("daily"), r.get("night"))["skipped"])}
    row = next((r for r in rows if head and r.get("commit") == head), None)
    out["main"] = {"head": head[:9], "subject": _git(game, "log", "-1", "--format=%s", head)[:140] if head else "",
                   "row": _row(row) if row else None}
    if not head:
        out["main"]["blocked"] = True
        out["main"]["reason"] = f"git cannot read game main in {game}"
    try:
        from server import jobs
        mp = jobs.main_play()
        b = mp.get("build") or {}
        out["main"]["play"] = {"folder": b.get("folder_name"), "exe": b.get("exe"), "current": b.get("current"),
                               "why": b.get("why"), "built": b.get("built"), "building": mp.get("building"),
                               "missing": mp.get("missing")}
    except Exception as exc:  # noqa: BLE001
        out["main"]["play"] = _blocked(f"Play main build unreadable: {type(exc).__name__}: {exc}")
    out["next"] = next_daily(cfg, head, row, now_local or datetime.now())
    out["locks"] = _locks()
    out["copy"] = _copy()
    _CACHE.update(at=now, data=out)
    return out
