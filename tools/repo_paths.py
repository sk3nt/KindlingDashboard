r"""Repo paths shown on the site: find them, send moved ones to their new place, check they exist.

Used by the builders (Sources lists and "File:" captions show the path as it is now) and by tools/check_site.py
(every such path must exist in the engine or the game repo; the check fails closed and lists the missing ones).

    import repo_paths as R
    R.setup(game_repo, engine_repo)
    R.current("game repo: Production/Design/prompts/vehicle-prompts.md (QB-CONCEPT)")   # -> text with the new path
    R.missing(text)                                                                      # -> paths that do not exist

Moves come from the game repo's Production/_restructure/map.csv (old_path,new_path,reason): a file listed there is
shown at its new path, and a folder whose files all moved to one new folder is shown at that folder. A line starts
with "game repo:" or "engine repo:" to name its repo; without it both are tried. Inside a line, items are separated
by commas, semicolons, " and " or " to "; parenthesised notes are not paths. An item that does not start at a repo's
top level (scripts/x.py after Production/World/Terrain/terrain-real/README.md) is read relative to the item before
it, then that item's parent folders, nearest first. Globs (*) must match at least one file."""
import csv, glob, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPOS = {}
MOVES, DIRMOVES = {}, {}
TOK = re.compile(r"[A-Za-z0-9_.*<>\-]+(?:/[A-Za-z0-9_.*<>\- ]*[A-Za-z0-9_.*<>\-/])*")


def setup(game=None, engine=None):
    game = Path(game or os.environ.get("KINDLING_GAME", ROOT.parent / "KindlingDiscovery"))
    engine = Path(engine or os.environ.get("KINDLING_ENGINE", ROOT.parent / "Kindling"))
    REPOS.clear()
    REPOS.update({"game": game, "engine": engine})
    MOVES.clear()
    DIRMOVES.clear()
    m = game / "Production" / "_restructure" / "map.csv"
    if m.exists():
        with m.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("old_path") and row.get("new_path"):
                    MOVES[row["old_path"].strip()] = row["new_path"].strip()
    # A folder moved when every file under it moved to the same new folder with the same relative name.
    cand = {}
    for old, new in MOVES.items():
        o, n = old.split("/"), new.split("/")
        for k in range(1, len(o)):
            suf = o[k:]
            if len(n) > len(suf) and n[-len(suf):] == suf:
                cand.setdefault("/".join(o[:k]), set()).add("/".join(n[:-len(suf)]))
    for d, targets in cand.items():
        if len(targets) == 1 and d.startswith("Production/") and d.count("/") >= 2:
            DIRMOVES[d] = next(iter(targets))


def move(p):
    """The current path of a game repo path (unchanged if it did not move)."""
    q = p.rstrip("/")
    if q in MOVES:
        return MOVES[q] + ("/" if p.endswith("/") else "")
    parts = q.split("/")
    for k in range(len(parts) - 1, 0, -1):
        d = "/".join(parts[:k])
        if d in DIRMOVES:
            return DIRMOVES[d] + "/" + "/".join(parts[k:]) + ("/" if p.endswith("/") else "")
    return p


def _exists(repo, rel):
    base = REPOS[repo]
    if "*" in rel:
        return bool(glob.glob(str(base / rel)))
    return (base / rel.rstrip("/")).exists()


def _top(repo, rel):
    first = rel.split("/")[0]
    return (REPOS[repo] / first).exists() if "/" in rel or "." in first else False


def items(line):
    """(repo or None, the text of one source line split into path items) for a Sources line or File: caption."""
    repo = None
    m = re.match(r"\s*(game|engine) repo:\s*", line)
    if m:
        repo, line = m.group(1), line[m.end():]
    body = re.sub(r"\([^()]*\)", " ", line)
    parts = re.split(r",|;| and | to ", body)
    out = []
    for p in parts:
        p = p.strip()
        p = re.sub(r"^(git log of|the git log of)\s+", "", p)
        if not p or " " in p.strip("/") or not ("/" in p or re.search(r"\.[a-z]{2,4}$", p)):
            continue
        out.append(p)
    return repo, out


def resolve(line):
    """[(shown item, repo, resolved path or None)] for every path item in the line, in order."""
    repo, its = items(line)
    res, prev = [], None
    for it in its:
        found = None
        for r in ([repo] if repo else ["game", "engine"]):
            cur = move(it) if r == "game" else it
            if _top(r, cur) and _exists(r, cur):
                found = (r, cur)
                break
            if prev and prev[0] == r:
                d = Path(prev[1].rstrip("/"))
                d = d if prev[1].endswith("/") else d.parent
                while True:
                    cand = (d / it).as_posix() if str(d) != "." else it
                    cand = move(cand) if r == "game" else cand
                    if _exists(r, cand):
                        found = (r, cand)
                        break
                    if str(d) in (".", ""):
                        break
                    d = d.parent
                if found:
                    break
        if not found and repo:
            cur = move(it) if repo == "game" else it
            if _top(repo, cur):
                res.append((it, repo, None))
                prev = (repo, cur)
                continue
        res.append((it, found[0] if found else repo, found[1] if found else None))
        if found:
            prev = found
    return res


def current(line):
    """The line with every moved game repo path replaced by its current path (top-level items only)."""
    repo, its = items(line)
    if repo == "engine":
        return line
    out = line
    for it in its:
        new = move(it)
        if new != it and (REPOS["game"] / new.rstrip("/")).exists():
            out = re.sub(r"(?<![\w/.-])" + re.escape(it) + r"(?![\w/.-])", new, out, count=1)
    return out


def missing(line):
    return [f"{r or 'either'} repo: {it}" for it, r, p in resolve(line) if p is None]
