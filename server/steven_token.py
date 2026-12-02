r"""The Steven-only token (rule 10). Same file and header as the engine's Step 4b board, so Steven's existing
token keeps working: a secret in %LOCALAPPDATA%\Kindling\stevo-token, outside every repo. The server compares it on
every write and never logs or returns it. A missing or wrong token refuses with one reason.

Writes are switched off (with the reason shown) when the engine's own permission check says an agent profile could
read the token file: a token an agent can read proves nothing.
"""
from __future__ import annotations

import hmac
import os
import pathlib
import secrets
from typing import Optional

HEADER = "X-Kindling-Steven-Token"


def default_path() -> pathlib.Path:
    base = os.environ.get("LOCALAPPDATA") or str(pathlib.Path.home() / "AppData" / "Local")
    return pathlib.Path(base) / "Kindling" / "stevo-token"


def ensure(path: pathlib.Path) -> None:
    """Create the token file on first run if missing. Never prints the value."""
    if path.is_file():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(secrets.token_urlsafe(32) + "\n")


class Gate:
    def __init__(self, path: pathlib.Path, inside: list[pathlib.Path], profiles_root: Optional[pathlib.Path]):
        self.path = path
        self.off_reason: Optional[str] = None
        rp = path.resolve()
        for repo in inside:  # outside the repo (spec)
            try:
                rp.relative_to(repo.resolve())
                self.off_reason = f"the token file is inside {repo}; it must live outside every repo"
            except ValueError:
                pass
        if not self.off_reason:
            ensure(path)
            if profiles_root is not None:
                self.off_reason = _readable_check(path, profiles_root)

    def check(self, supplied: Optional[str]) -> Optional[str]:
        """None when the request may write, else the one reason it is refused."""
        if self.off_reason:
            return f"Steven-only writes are off: {self.off_reason}"
        if not supplied:
            return f"refused: no Steven token on this request (header {HEADER}); only Steven can do this (rule 10)"
        try:
            expected = self.path.read_text(encoding="utf-8").strip()
        except OSError as e:
            return f"refused: the token file cannot be read ({type(e).__name__})"
        if not expected or not hmac.compare_digest(expected.encode(), supplied.strip().encode()):
            return "refused: wrong Steven token"
        return None


def _readable_check(path: pathlib.Path, profiles_root: pathlib.Path) -> Optional[str]:
    """Ask the engine's Step 5 enforcement whether any agent profile could Read the token file."""
    try:
        from kindling.profiles import compiler, enforce, schema
    except Exception as e:  # fail closed: without the check, writes stay off
        return f"cannot run the engine's profile check ({type(e).__name__}: {e})"
    roles = []
    try:
        for role in schema.list_roles(profiles_root):
            try:
                p = schema.load(profiles_root, role)
            except schema.ProfileError:
                continue
            if p.stub:
                continue
            rules = compiler.compile_profile(p, profiles_root)["enforcement"]
            for t in ("Read", "Grep"):
                if t in rules["tools"]:
                    arg = {"file_path": str(path)} if t == "Read" else {"path": str(path.parent)}
                    if enforce.decide(rules, t, arg, str(profiles_root))[0]:
                        roles.append(role)
                        break
    except Exception as e:
        return f"the engine's profile check failed ({type(e).__name__}: {e})"
    return f"agent profiles that could read the token file: {', '.join(roles)}" if roles else None
