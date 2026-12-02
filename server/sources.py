"""Source files for dashboard v2, read on request with a short cache, each read stamped with where it came from.

Every value the page shows carries a provenance record {file, read_at, mtime} (spec: "every number says where it
came from"). A source that is missing or unreadable is a Blocked record with one reason (rule 5: fail closed),
never an empty value that would read as zero.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import pathlib
import re
import threading
import tomllib
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

CACHE_SECONDS = 1.0  # short: the page must show a queue edit within 5 seconds


def iso(ts: float) -> str:
    return _dt.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Blocked(Exception):
    """A source the page cannot read. Shown as a named blocked tile with this reason."""
    source: str
    reason: str

    def tile(self) -> dict:
        return {"blocked": True, "source": self.source, "reason": self.reason}


@dataclass
class Read:
    value: Any
    prov: list = field(default_factory=list)  # [{file, read_at, mtime}]


class Engine:
    """Paths into the KindlingEngine repo (and the game repo) plus a tiny mtime-keyed cache."""

    def __init__(self, engine: pathlib.Path, game: Optional[pathlib.Path] = None):
        self.root = engine.resolve()
        self.game = game.resolve() if game else None
        self._cache: dict[str, tuple[float, tuple, Read]] = {}
        self._lock = threading.Lock()

    # paths ---------------------------------------------------------------------------------------------------
    def p(self, rel: str) -> pathlib.Path:
        return self.root / rel

    def rel(self, path: pathlib.Path) -> str:
        try:
            return "engine:" + path.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return str(path)

    @property
    def queue_dir(self) -> pathlib.Path:
        return self.p("handover/queue")

    def queue_files(self) -> list[pathlib.Path]:
        """The files that make up the queue: the split layout (engine task 94: header.md + tasks/<id>.md in
        order.txt order) when present, else the single kindling-task-queue.md."""
        q = self.queue_dir
        order = q / "order.txt"
        if order.is_file() and (q / "header.md").is_file():
            ids = [x.strip() for x in order.read_text(encoding="utf-8").splitlines() if x.strip()]
            return [order, q / "header.md"] + [q / "tasks" / f"{i}.md" for i in ids]
        return [q / "kindling-task-queue.md"]

    # cache ---------------------------------------------------------------------------------------------------
    @staticmethod
    def _sig(paths: list[pathlib.Path]) -> tuple:
        out = []
        for p in paths:
            try:
                st = p.stat()
                out.append((str(p), st.st_mtime_ns, st.st_size))
            except OSError:
                out.append((str(p), None, None))
        return tuple(out)

    def cached(self, key: str, paths: list[pathlib.Path], load: Callable[[], Any]) -> Read:
        sig = self._sig(paths)
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[1] == sig:  # same mtimes and sizes: the cached read is still current
                return hit[2]
        value = load()
        r = Read(value, [self.prov(p) for p in paths if p.exists()])
        with self._lock:
            self._cache[key] = (_now(), sig, r)
        return r

    def prov(self, path: pathlib.Path) -> dict:
        try:
            m = iso(path.stat().st_mtime)
        except OSError:
            m = None
        return {"file": self.rel(path), "read_at": now_iso(), "mtime": m}

    # readers -------------------------------------------------------------------------------------------------
    def queue_text(self) -> Read:
        files = self.queue_files()
        missing = [f for f in files if not f.is_file()]
        if missing:
            raise Blocked("queue", f"queue file missing: {self.rel(missing[0])}")

        def load():
            try:
                return "".join(f.read_text(encoding="utf-8") for f in files if f.name != "order.txt")
            except (OSError, UnicodeDecodeError) as e:
                raise Blocked("queue", f"queue unreadable: {e}")
        return self.cached("queue", files, load)

    def toml(self, rel: str, source: str) -> Read:
        path = self.p(rel)
        if not path.is_file():
            raise Blocked(source, f"{rel} missing")

        def load():
            try:
                return tomllib.loads(path.read_text(encoding="utf-8"))
            except (OSError, tomllib.TOMLDecodeError) as e:
                raise Blocked(source, f"{rel} unreadable: {e}")
        return self.cached("toml:" + rel, [path], load)

    def text(self, rel: str, source: str) -> Read:
        path = self.p(rel)
        if not path.is_file():
            raise Blocked(source, f"{rel} missing")
        return self.cached("text:" + rel, [path], lambda: path.read_text(encoding="utf-8"))

    def events(self) -> Read:
        """logs/events.jsonl as a list of dicts. Bad lines are counted, not dropped silently."""
        path = self.p("logs/events.jsonl")
        if not path.is_file():
            raise Blocked("events", "logs/events.jsonl missing")

        def load():
            evs, bad = [], 0
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        e = json.loads(line)
                        if isinstance(e, dict):
                            evs.append(e)
                        else:
                            bad += 1
                    except json.JSONDecodeError:
                        bad += 1
            return {"events": evs, "bad_lines": bad}
        return self.cached("events", [path], load)

    def reports(self) -> Read:
        d = self.p("reports")
        if not d.is_dir():
            raise Blocked("reports", "reports/ missing")
        return Read(sorted(x.name for x in d.glob("*.md")), [self.prov(d)])

    def watch_paths(self) -> dict[str, list[pathlib.Path]]:
        """Files whose change is pushed to open pages (Server-Sent Events)."""
        return {
            "queue": self.queue_files() + [self.queue_dir / "kindling-task-queue.md", self.queue_dir / "order.txt"],
            "events": [self.p("logs/events.jsonl")],
            "config": [self.p("config/dashboard.toml"), self.p("config/standards.toml"), self.p("config/decisions-open.toml")],
            "reports": [self.p("reports")],
            "spend": [self.p("logs/spend.jsonl")],
        }


def _now() -> float:
    import time
    return time.monotonic()


def tile(fn: Callable[[], dict]) -> dict:
    """Run one section builder; a Blocked source becomes the section's blocked tile."""
    try:
        return fn()
    except Blocked as b:
        return b.tile()
    except Exception as e:  # a bug is shown as blocked too, never as an empty panel
        return {"blocked": True, "source": "server", "reason": f"{type(e).__name__}: {e}"}


def md_inline(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()
