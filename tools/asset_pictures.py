"""Write the picture links for the Asset generation page (coordinator 2026-12-30: "Two people write this file").

    python tools/asset_pictures.py list [--node lineup-path]
    python tools/asset_pictures.py add-picture --node lineup-path --picture "Props/explored/x.jpeg" --by Theo [--take 3] [--from-node sheet-log --from-take 2] [--note ...]
    python tools/asset_pictures.py pick --node lineup-path --take 2 --by coordinator [--note ...]
    python tools/asset_pictures.py verdict --node sheet-log --take 1 --check size --verdict pass --by Theo [--note ...]
    python tools/asset_pictures.py verdict --node clean-log --take 1 --check game-size|game-look --verdict pass --by Theo

The file is handover/asset-pictures.json in the engine's main checkout (or KINDLING_ASSET_PICTURES / --file). Every
command checks the step and the take against the graph the page shows, then appends one row with who and when: rows
are never edited, the latest row wins for the same step, take, check and person, and a pick by Steven always beats
anyone else's. "--by Steven" on a pick or verdict needs his own words in --note. Writes take a lock file beside the
JSON and go through a temporary file and a rename, so two writers never lose a row. Run from the KindlingDashboard
folder (it uses server/assetgraph.py for the checks)."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from datetime import date
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))

from server import assetgraph  # noqa: E402

MAKE_KINDS = ("lineup", "sheet", "model", "clean", "placed")
SOURCE = {"model": "sheet", "clean": "model", "placed": "clean"}
LOCK_WAIT_S, LOCK_STALE_S = 10.0, 60.0


class Refused(Exception):
    pass


def _path(a) -> Path:
    return Path(a.file) if a.file else assetgraph.links_path()


class _Lock:
    """One writer at a time. The lock file holds this writer's own token (pid and a random part); only the holder of
    that token removes it, and a stale lock is broken only if it still holds the token read before (Tor 2026-12-30)."""
    def __init__(self, p: Path):
        self.p = p.with_name(p.name + ".lock")
        self.token = f"{os.getpid()} {secrets.token_hex(8)}"

    def __enter__(self):
        end = time.time() + LOCK_WAIT_S
        while True:
            try:
                fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, (self.token + "\n").encode()); os.close(fd)
                return self
            except FileExistsError:
                if self._break_stale():
                    continue
                if time.time() > end:
                    raise Refused(f"another writer holds {self.p.name}; try again in a moment")
                time.sleep(0.1)

    @staticmethod
    def _held(f: Path) -> str | None:
        try:
            return f.read_text(encoding="utf-8").strip()
        except OSError:
            return None

    def _break_stale(self) -> bool:
        """A writer that died left its lock. Read its token, claim the file by renaming it (only one waiter's rename
        succeeds), and remove it only if the claimed file still holds that token and is still old. Anything else is a
        fresh lock claimed by mistake: put it back, and if that fails leave the claimed file where it is (never delete
        another writer's lock)."""
        try:
            if time.time() - self.p.stat().st_mtime <= LOCK_STALE_S:
                return False
            seen = self._held(self.p)
            claim = self.p.with_name(self.p.name + f".{os.getpid()}.{time.time_ns()}.stale")
            os.rename(self.p, claim)
        except OSError:
            return False
        try:
            if seen is not None and self._held(claim) == seen and time.time() - claim.stat().st_mtime > LOCK_STALE_S:
                claim.unlink()
            else:
                os.rename(claim, self.p)
        except OSError:
            pass                                          # a claimed fresh lock that can't go back stays as .stale
        return True

    def __exit__(self, *exc):
        if self._held(self.p) == self.token:              # never remove a lock that isn't ours
            try:
                self.p.unlink()
            except OSError:
                pass


def _read(p: Path) -> dict:
    if not p.exists():
        return {"families": [], "pictures": [], "picks": [], "verdicts": [], "making": []}
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise Refused(f"{p} is not valid JSON (line {exc.lineno}); fix it before adding rows") from exc
    if not isinstance(d, dict):
        raise Refused(f"{p} is not a JSON object")
    for k in ("pictures", "picks", "verdicts", "making"):
        d.setdefault(k, [])
    return d


def _write(p: Path, d: dict) -> None:
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for i in range(20):                                   # a reader holding it open on Windows: try again
        try:
            os.replace(tmp, p); return
        except PermissionError:
            time.sleep(0.1 * (i + 1))
    tmp.unlink(missing_ok=True)
    raise Refused(f"{p} stayed busy; nothing was written")


def _node(g: dict, nid: str) -> dict:
    for f in g["families"]:
        for n in f["nodes"]:
            if n["id"] == nid:
                return n
    raise Refused(f"no step called {nid!r} on the page (steps are like lineup-path, sheet-driftwood, model-driftwood)")


def _graph(p: Path) -> dict:
    return assetgraph.graph(links=assetgraph.read_links(p))


def _row(a, **extra) -> dict:
    by = a.by.strip()
    if not by:
        raise Refused("--by is needed: who says so")
    r = {"node": a.node, **extra, "by": by, "date": a.date or date.today().isoformat()}
    if a.note:
        r["note"] = a.note
    return r


def _steven(a) -> None:
    if a.by.strip().lower() == "steven" and not (a.note or "").strip():
        raise Refused("--by Steven needs his own words in --note")


def add_picture(a, d: dict, g: dict) -> dict:
    n = _node(g, a.node)
    if n["kind"] not in MAKE_KINDS:
        raise Refused(f"{a.node} is a {n['step'].lower()}: pictures go on a line-up, sheet, model, clean-up or placement")
    root = assetgraph.world()
    if assetgraph._plain(a.picture.replace("\\", "/")) is None:
        raise Refused(f"{a.picture!r} is not a picture name under World (forward slashes, an image file, no drive or ..)")
    f = (root / a.picture.replace("\\", "/")).resolve()
    if not assetgraph._inside(f, root) or not f.is_file():
        raise Refused(f"no file {a.picture!r} under {root}")
    rel = f.relative_to(root.resolve()).as_posix()
    mine = [r for r in d["pictures"] if r.get("node") == a.node]
    if any(r.get("picture") == rel for r in mine):
        raise Refused(f"{rel} is already a take of {a.node}")
    used = {r.get("take") for r in mine}
    take = a.take if a.take is not None else max([t for t in used if isinstance(t, int)] + [0]) + 1
    if take in used:
        raise Refused(f"take {take} of {a.node} is already another picture")
    extra = {"picture": rel, "take": take}
    if n["kind"] in SOURCE:
        if not a.from_node or a.from_take is None:
            raise Refused(f"a {n['step'].lower()} names what it was made from: --from-node and --from-take")
        src = _node(g, a.from_node)
        if src["kind"] != SOURCE[n["kind"]] or src.get("object") != n.get("object"):
            raise Refused(f"{a.from_node} is not the {SOURCE[n['kind']]} this {n['step'].lower()} is made from")
        if not any(t["take"] == a.from_take for t in src["takes"]):
            raise Refused(f"{a.from_node} has no take {a.from_take}")
        extra["from"] = {"node": a.from_node, "take": a.from_take}
    row = _row(a, **extra)
    d["pictures"].append(row)
    return row


def pick(a, d: dict, g: dict) -> dict:
    n = _node(g, a.node)
    if n["kind"] not in ("lineup", "sheet"):
        raise Refused(f"picks are on a line-up or a sheet, not on {a.node}")
    _steven(a)
    if not any(t["take"] == a.take and t["exists"] for t in n["takes"]):
        raise Refused(f"{a.node} has no take {a.take} on disk")
    row = _row(a, take=a.take)
    d["picks"].append(row)
    return row


def verdict(a, d: dict, g: dict) -> dict:
    n = _node(g, a.node)
    game = a.check.startswith("game-")
    if not game and n["kind"] != "sheet":
        raise Refused(f"size and look verdicts are on a sheet (like sheet-driftwood), not on {a.node}")
    if game and n["kind"] != "clean":
        raise Refused(f"the in-game checks are on the clean-up (like clean-driftwood), not on {a.node}")
    _steven(a)
    if not any(t["take"] == a.take and t["exists"] for t in n["takes"]):
        raise Refused(f"{a.node} has no take {a.take} on disk")
    row = _row(a, check=a.check, take=a.take, verdict=a.verdict)
    d["verdicts"].append(row)
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--file", help="the links file (default handover/asset-pictures.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list"); ls.add_argument("--node")
    for name in ("add-picture", "pick", "verdict"):
        s = sub.add_parser(name)
        s.add_argument("--node", required=True); s.add_argument("--by", required=True)
        s.add_argument("--note"); s.add_argument("--date")
        if name == "add-picture":
            s.add_argument("--picture", required=True); s.add_argument("--take", type=int)
            s.add_argument("--from-node"); s.add_argument("--from-take", type=int)
        else:
            s.add_argument("--take", type=int, required=True)
        if name == "verdict":
            s.add_argument("--check", required=True, choices=("size", "look", "game-size", "game-look"))
            s.add_argument("--verdict", required=True, choices=("pass", "fail"))
    a = ap.parse_args(argv)
    p = _path(a)
    try:
        if a.cmd == "list":
            d = _read(p)
            for k in ("pictures", "picks", "verdicts"):
                for r in d[k]:
                    if not a.node or r.get("node") == a.node:
                        print(k[:-1], json.dumps(r, ensure_ascii=False))
            return 0
        g = _graph(p)                       # the slow part (git, the World scan) before the lock, so the lock is held briefly
        with _Lock(p):
            d = _read(p)
            row = {"add-picture": add_picture, "pick": pick, "verdict": verdict}[a.cmd](a, d, g)
            _write(p, d)
        print("added", json.dumps(row, ensure_ascii=False))
        return 0
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
