"""Find the engine checkout (KindlingEngine) and make its `kindling` package importable.

KINDLING_ENGINE names it (a branch worktree, to preview a branch); default ../Kindling next to this repo. The engine's
shared state (queue, logs, locks, reports) always comes from its main checkout through kindling.jobview.shared_root(),
so a worktree's code still reads and writes the one real queue."""
from __future__ import annotations

import os
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
ENGINE = Path(os.environ.get("KINDLING_ENGINE") or SITE.parent / "Kindling").resolve()
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))


# --- the main checkout's path, once per process (task 107, 2026-12-31) -------------------------------------------
# kindling.jobview.shared_root() asks git (`rev-parse --git-common-dir`) on every call; one /api/jobs load called it 67
# times (2.5 s of about 6). The answer is fixed while the server runs, so it is kept here, without touching the engine:
# only an answer git really gave is kept (a failed call falls back to the checkout itself and is asked again next time),
# per engine checkout (locks.ROOT), under a lock so requests at once never see half a cache.
import threading  # noqa: E402

from kindling import jobview as _jobview, locks as _locks  # noqa: E402

_ask_git = _jobview.shared_root
_roots: dict = {}
_roots_lock = threading.Lock()


def _git_answered(root: Path, got: Path) -> bool:
    """True when got is git's answer, not the fallback: a worktree's answer is another folder; the main checkout's
    answer is itself, which only counts when it really holds the .git folder."""
    return got != root or (root / ".git").is_dir()


def shared_root() -> Path:
    root = Path(_locks.ROOT)
    with _roots_lock:
        got = _roots.get(str(root))
    if got is not None:
        return got
    got = _ask_git()
    if _git_answered(root, Path(got)):
        with _roots_lock:
            _roots.setdefault(str(root), Path(got))
    return got


shared_root.__doc__ = _ask_git.__doc__
_jobview.shared_root = shared_root
