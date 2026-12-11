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
