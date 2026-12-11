"""Steven's token for the Steven-only actions (rule 10): play, score, accept or send back, reply, guidance, review
and approve spend.

The secret is the one the engine's Step 4b board already uses: a file outside every repo and every agent profile's
read paths, default %LOCALAPPDATA%\\Kindling\\stevo-token (KINDLING_STEVEN_TOKEN_FILE overrides, for tests and scratch
runs). This server never creates, prints, logs or returns it. Steven pastes it once per browser session; every
Steven-only POST carries it in X-Kindling-Steven-Token. A missing file, or one an agent profile could read, turns the
actions off with that reason (fail closed, rule 5).

Interactive Claude Code sessions run as Steven's Windows user and could read the file unless .claude/settings.json
denies it; that deny rule is Steven's open decision in config/stevo-only.toml ("settings-deny")."""
from __future__ import annotations

import hmac
import os
from pathlib import Path

from server import engine  # noqa: F401  (engine on sys.path)

HEADER = "X-Kindling-Steven-Token"


def path() -> Path:
    env = os.environ.get("KINDLING_STEVEN_TOKEN_FILE")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Kindling" / "stevo-token"


def _read(p: Path) -> str | None:
    try:
        v = p.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return v or None


def readable_by_agents(p: Path) -> list[str]:
    """Agent roles whose compiled permission profile would let them Read or Grep the token file."""
    try:
        from kindling.profiles import compiler, enforce, schema
    except ImportError:
        return ["(profiles module missing: cannot prove the token is private)"]
    root = engine.ENGINE / "config" / "profiles"
    roles = []
    for role in schema.list_roles(root):
        try:
            prof = schema.load(root, role)
        except schema.ProfileError:
            continue                       # a refused profile never dispatches
        if prof.stub:
            continue
        rules = compiler.compile_profile(prof, root)["enforcement"]
        for t in ("Read", "Grep"):
            if t in rules["tools"]:
                inp = {"file_path": str(p)} if t == "Read" else {"path": str(p.parent)}
                if enforce.decide(rules, t, inp, str(root))[0]:
                    roles.append(role)
                    break
    return roles


def state() -> dict:
    """Whether Steven-only actions are on, and if not the one reason. Never includes the value."""
    p = path()
    if not _read(p):
        return {"on": False, "reason": f"the Steven token file is missing or empty ({p})", "path": str(p)}
    readers = readable_by_agents(p)
    if readers:
        return {"on": False, "reason": f"the token file is readable by agent profiles ({', '.join(readers)})",
                "path": str(p)}
    return {"on": True, "reason": "", "path": str(p)}


def matches(supplied: str | None) -> bool:
    expected = _read(path())
    return bool(expected and supplied) and hmac.compare_digest(expected.encode(), supplied.strip().encode())
