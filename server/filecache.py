"""Answers that only change when their files change, kept per file version (task 107, 2026-12-31).

One /api/jobs load parsed events.jsonl 14 times and the queue 7 times. by_version(key_paths, build) runs build() once
per version of those files and hands the same answer to later calls until a file changes. A version is every file's
(size, mtime_ns), so an appended line always counts as new. Three rules keep an old or half answer out:
- a file changed in the last RACY_S seconds is never kept (two writes in one clock tick can leave size and mtime
  alike; the same rule git uses for its index): such a file is read afresh on every call until it settles;
- the files are looked at before and after build(); if anything moved meanwhile, the answer is used once, not kept;
- a build() that raises is never kept.
One lock guards the table, so requests at once never see half an entry; two may build the same version at once,
and both answers are the same. Callers get the kept object itself: they must not change it in place."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

RACY_S = 2.0
_kept: dict = {}
_lock = threading.Lock()


def version(paths) -> tuple:
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append((str(p), st.st_size, st.st_mtime_ns))
        except OSError:
            out.append((str(p), None, None))
    return tuple(out)


def _settled(ver: tuple, now: float) -> bool:
    return all(m is None or now - m / 1e9 >= RACY_S for _, _, m in ver)


def by_version(name: str, paths, build):
    paths = list(paths)
    before = version(paths)
    with _lock:
        hit = _kept.get(name)
    if hit is not None and hit[0] == before:
        return hit[1]
    value = build()
    if version(paths) == before and _settled(before, time.time()):
        with _lock:
            _kept[name] = (before, value)
    return value


def clear() -> None:
    with _lock:
        _kept.clear()
