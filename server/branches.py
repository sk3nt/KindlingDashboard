"""Section 4, Branches and merges (engine queue task 98; Steven 2026-12-02: "a view for the dev dashboard showing
branching, and visualize which AI is working where, and merge queue, and train etc.").

Read-only on every repo. Generated from git on each request (cached briefly), never hard-coded:
  - branching per repo: the engine, the game work repo (copies/work), the game's main checkout;
  - who works where: every worktree and Unity copy mapped to a branch, task and persona (branch names, the
    Kindling-Step/Kindling-Job commit trailers, the queue's Owner lines) and the live locks;
  - the merge queue: trains (membership from `git branch --merged <train>`), the merge guide's order, kindling/work
    commits not yet in the game's main, merge_into_main.py's preconditions and its dry run;
  - health flags in Tor's terms (docs/skills/tor.md): big-bang, settings drift, non-Kindling authors, stale
    branches, backup age.

Every git call runs with --no-optional-locks, GIT_OPTIONAL_LOCKS=0 and safe.directory=* through the environment (the
D: drive does not record ownership), so no index refresh or config write ever happens. No lock is taken.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Optional

from .sources import Blocked, Engine, now_iso, tile

HERE = pathlib.Path(__file__).resolve().parent
SITE = HERE.parent

GIT_ENV = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*",
           "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"}
# branch prefixes that name a role or a kind of work, not a persona
NOT_PERSONA = {"coordinator", "engine", "kindling", "task", "feature", "fix", "main", "origin", "release", "hotfix"}
TASK_IN_NAME = re.compile(r"(?:^|/)(\d{1,3}[a-z]?)(?=-|/|$)")
TASK_IN_STEP = re.compile(r"^task(\d+[a-z]?)")
CACHE_SECONDS = 20.0
US = chr(0x1F)  # the field separator git prints for %x1f


def settings() -> dict:
    """[branches] in server/config.toml: thresholds and names are data, not code."""
    try:
        cfg = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8")).get("branches", {})
    except (OSError, tomllib.TOMLDecodeError):
        cfg = {}
    return {"train_pattern": cfg.get("train_pattern", "merge-train"),
            "stale_days": float(cfg.get("stale_days", 3)),
            "big_bang_commits": int(cfg.get("big_bang_commits", 50)),
            "backup_hours": float(cfg.get("backup_hours", 24)),
            "kindling_author": cfg.get("kindling_author", "Kindling"),
            "settings_paths": list(cfg.get("settings_paths", ["ProjectSettings/", "Assets/Settings/"])),
            "window_days": int(cfg.get("window_days", 10)),
            "dry_run": bool(cfg.get("dry_run", True))}


# -- git ------------------------------------------------------------------------------------------------------------

def git(repo: pathlib.Path, *args: str, timeout: int = 90) -> tuple[int, str]:
    env = dict(os.environ, **GIT_ENV)
    try:
        p = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=env, timeout=timeout)
        return p.returncode, p.stdout.rstrip("\n")
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)


def is_repo(path: pathlib.Path) -> bool:
    return (path / ".git").exists()


def ok(repo, *args, **kw) -> str:
    code, out = git(repo, *args, **kw)
    return out if code == 0 else ""


def common_root(repo: pathlib.Path) -> pathlib.Path:
    """The main checkout of a repo, also from inside one of its worktrees (the parent of the shared git dir)."""
    c = ok(repo, "rev-parse", "--git-common-dir")
    if not c:
        return repo
    p = pathlib.Path(c)
    return (p if p.is_absolute() else repo / p).resolve().parent


def rev(repo, ref) -> Optional[str]:
    return ok(repo, "rev-parse", "--verify", "-q", ref + "^{commit}") or None


def ahead_behind(repo, base: str, ref: str) -> tuple[Optional[int], Optional[int]]:
    """(ahead, behind) of ref against base."""
    out = ok(repo, "rev-list", "--left-right", "--count", f"{base}...{ref}")
    try:
        behind, ahead = (int(x) for x in out.split())
        return ahead, behind
    except ValueError:
        return None, None


def dirty(repo: pathlib.Path, paths: list[str] | None = None) -> Optional[list[str]]:
    """Uncommitted entries (porcelain lines), None when git cannot say."""
    code, out = git(repo, "status", "--porcelain=v1", "--untracked-files=normal", *(["--"] + paths if paths else []), timeout=180)
    if code != 0:
        return None
    return [l for l in out.splitlines() if l.strip()]


def worktrees(repo: pathlib.Path) -> list[dict]:
    out = ok(repo, "worktree", "list", "--porcelain")
    res = []
    for block in out.split("\n\n"):
        d = {}
        for line in block.splitlines():
            k, _, v = line.partition(" ")
            d[k] = v
        if "worktree" in d:
            res.append({"path": str(pathlib.Path(d["worktree"])), "head": d.get("HEAD", ""),
                        "branch": d.get("branch", "").removeprefix("refs/heads/") or None,
                        "detached": "detached" in d, "exists": pathlib.Path(d["worktree"]).exists()})
    return res


def persona_of(branch: str | None) -> Optional[str]:
    if not branch or "/" not in branch:
        return None
    p = branch.split("/", 1)[0].lower()
    return None if p in NOT_PERSONA or not p.isalpha() else p.capitalize()


def task_of(branch: str | None) -> Optional[str]:
    if not branch:
        return None
    m = TASK_IN_NAME.search(branch)
    return m.group(1) if m else None


def owner_persona(owner: str) -> Optional[str]:
    """'Claude Code as Rasmus (rendering engineer ...)' -> Rasmus; 'Tilda; judged by Albin' -> Tilda."""
    m = re.search(r"\bas ([A-Z][a-z]+)", owner)
    if m:
        return m.group(1)
    for w in re.findall(r"\b[A-Z][a-z]+\b", owner.split(";")[0].split("(")[0]):
        if w not in ("Claude", "Code", "Steven", "Look", "Owner", "The"):
            return w
    return None


# -- locks (the same files tools/lock.py status reads; nothing is created) -----------------------------------------

def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def read_locks(lock_dir: pathlib.Path, now: _dt.datetime, alive: Callable[[int], bool] = pid_alive) -> list[dict]:
    out = []
    if not lock_dir.is_dir():
        return out
    for p in sorted(lock_dir.glob("*.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rec = {"name": p.stem, "by": "?", "why": "unreadable lock file"}
        rec.setdefault("name", p.stem)
        if rec.get("pid"):
            st = not alive(int(rec["pid"]))
        elif rec.get("until"):
            try:
                st = now > _dt.datetime.fromisoformat(rec["until"])
            except ValueError:
                st = True
        else:
            st = "since" not in rec
        rec["stale"] = st
        by = str(rec.get("by") or "")
        m = re.match(r"([a-z]+)[-_ ]?(\d+[a-z]?)?", by.lower())
        rec["persona"] = m.group(1).capitalize() if m and m.group(1) not in NOT_PERSONA else None
        rec["task"] = m.group(2) if m and m.group(2) else None
        try:
            rec["held_hours"] = max(0.0, round((now - _dt.datetime.fromisoformat(rec["since"])).total_seconds() / 3600, 1))
        except (KeyError, ValueError, TypeError):
            rec["held_hours"] = None
        out.append({k: rec.get(k) for k in ("name", "by", "why", "since", "until", "pid", "stale", "persona", "task", "held_hours")})
    return out


# -- branching per repo -----------------------------------------------------------------------------------------

def repo_branches(name: str, repo: pathlib.Path, main: str, now: float, cfg: dict, upstream: str | None = None) -> dict:
    """Every local branch against the repo's trunk: ahead, behind, merged, last commit, age, and the commit times the
    lane diagram draws (the trunk's first-parent commits and each branch's own commits in the window)."""
    out: dict = {"name": name, "path": str(repo), "main": main}
    if not is_repo(repo):
        raise Blocked(name, f"no git repo at {repo}")
    main_sha = rev(repo, main)
    if not main_sha:
        raise Blocked(name, f"{repo}: no branch {main}")
    out["main_sha"] = main_sha[:10]
    out["checked_out"] = ok(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if upstream and rev(repo, upstream):
        a, b = ahead_behind(repo, upstream, main)
        out["upstream"] = {"ref": upstream, "ahead": a, "behind": b, "sha": rev(repo, upstream)[:10],
                           "time": int(ok(repo, "log", "-1", "--format=%ct", upstream) or 0)}
    since = now - cfg["window_days"] * 86400
    out["window_start"] = since
    out["main_commits"] = [int(x) for x in ok(repo, "log", "--first-parent", "--format=%ct", f"--since={int(since)}", main, "-n", "400").split()]
    wts = {w["branch"]: w["path"] for w in worktrees(repo) if w["branch"]}
    refs = ok(repo, "for-each-ref", "--format=%(refname:short)%09%(objectname)%09%(committerdate:unix)%09%(authorname)%09%(subject)", "refs/heads")
    branches = []
    for line in refs.splitlines():
        parts = line.split("\t", 4)
        if len(parts) < 5:
            continue
        b, sha, ct, author, subject = parts
        ct = int(ct or 0)
        item = {"branch": b, "sha": sha[:10], "time": ct, "author": author, "subject": subject[:140],
                "age_days": round((now - ct) / 86400, 1), "persona": persona_of(b), "task": task_of(b),
                "worktree": wts.get(b), "is_main": b == main}
        if b == main:
            item.update(ahead=0, behind=0, merged=True, fork_time=None, commits=[])
        else:
            a, bh = ahead_behind(repo, main, b)
            item.update(ahead=a, behind=bh, merged=a == 0)
            base = ok(repo, "merge-base", main, b)
            item["fork_time"] = int(ok(repo, "log", "-1", "--format=%ct", base) or 0) if base else None
            item["commits"] = [int(x) for x in ok(repo, "log", "--format=%ct", f"{main}..{b}", "-n", "200").split()] if a else []
        item["stale"] = bool(not item["merged"] and item["age_days"] > cfg["stale_days"])
        branches.append(item)
    # stacking: a branch built on another open branch or train (it contains that tip) is drawn from it, with only its
    # own commits; the base is the contained branch furthest ahead of main. Trains themselves are not given a base here
    # (the page draws a train growing out of the older train it carries)
    by = {b["branch"]: b for b in branches}
    open_ = [b["branch"] for b in branches if not b["merged"]]
    for b in branches:
        b["stacked_on"] = None
        if b["merged"] or cfg["train_pattern"] in b["branch"]:
            continue
        inside = {x.strip() for x in ok(repo, "branch", "--merged", b["branch"], "--format=%(refname:short)").splitlines()}
        cands = [c for c in open_ if c in inside and c != b["branch"] and by[c]["sha"] != b["sha"]]
        if cands:
            base = max(cands, key=lambda c: by[c]["ahead"] or 0)
            b["stacked_on"] = base
            b["own"] = int(ok(repo, "rev-list", "--count", b["branch"], "--not", main, base) or 0)
            b["fork_time"] = by[base]["time"]
            b["commits"] = [int(x) for x in ok(repo, "log", "--format=%ct", b["branch"], "--not", main, base, "-n", "200").split()]
    # the window: from the oldest open fork (at least two days back), at most window_days
    forks = [b["fork_time"] for b in branches if not b["merged"] and b.get("fork_time")]
    out["window_start"] = max(since, min(forks + [now - 2 * 86400]) - 6 * 3600)
    out["main_commits"] = [t for t in out["main_commits"] if t >= out["window_start"]]
    out["branches"] = sorted(branches, key=lambda x: (not x["is_main"], -x["time"]))
    return out


def trains(repo: pathlib.Path, main: str, branches: list[dict], cfg: dict, guide: dict) -> list[dict]:
    """Stacked branches: every branch whose name matches the train pattern, with its members from
    `git branch --merged <train>`, the order they went in (the train's first-parent merge commits), and which members
    were already carried by an older train."""
    names = [b["branch"] for b in branches if cfg["train_pattern"] in b["branch"]]
    names.sort()
    by_name = {b["branch"]: b for b in branches}
    res = []
    for t in names:
        merged = [x.strip().lstrip("*+ ").strip() for x in ok(repo, "branch", "--merged", t, "--format=%(refname:short)").splitlines()]
        merged = [m for m in merged if m and m != t]
        older = [o for o in names if o < t and o in merged]
        carried = set(older)
        for o in older:
            carried |= {m.strip() for m in ok(repo, "branch", "--merged", o, "--format=%(refname:short)").splitlines()}
        # the order: first-parent merge commits on the train that main does not have
        order = []
        log = ok(repo, "log", "--first-parent", "--format=%H%x1f%P%x1f%ct%x1f%s", t, "--not", main, *older)
        for line in reversed(log.splitlines()):
            h, parents, ct, subj = line.split("\x1f", 3)
            ps = parents.split()
            m = re.match(r"Merge train(?: [\d-]+)?: (\S+)", subj)
            name = m.group(1) if m else None
            if name and name != main and name not in by_name:  # a fix-up on the train ("Merge train ...: keep ..."), not a branch
                name = None
            if len(ps) > 1 or m:
                o = {"sha": h[:10], "time": int(ct), "subject": subj[:160], "branch": name, "merge": len(ps) > 1}
                if name and name != main:  # the branch may have moved on since it went in (it then drops out of --merged)
                    o.update(persona=persona_of(name), task=task_of(name),
                             moved_since=int(ok(repo, "rev-list", "--count", f"{t}..{name}") or 0))
                order.append(o)
        # the suite result: only what the train's own merge commits record ("Merge train <date>: ..."), never a
        # number from a merged branch's message (those are that branch's partial runs)
        own = ok(repo, "log", "--first-parent", "--format=%s%x1f%b%x1e", t, "--not", main, *older)
        lines = []
        for rec in own.split("\x1e"):
            subj, _, body = rec.strip("\n").partition("\x1f")
            if subj.startswith("Merge train"):
                lines += [l.strip() for l in (subj + "\n" + body).splitlines() if re.search(r"\b\d+ (?:tests )?passed|\bsuite\b", l, re.I)]
        suite = {"lines": lines[:6], "from": "the train's merge commits"} if lines else None
        if not suite and guide.get("suite", {}).get(t):
            suite = {"lines": [guide["suite"][t]], "from": guide.get("file")}
        members = []
        for m in merged:
            if m == main:
                continue
            bi = by_name.get(m, {})
            members.append({"branch": m, "persona": persona_of(m), "task": task_of(m), "carried": m in carried,
                            "is_train": m in names, "moved_since": int(ok(repo, "rev-list", "--count", f"{t}..{m}") or 0),
                            "time": bi.get("time")})
        in_order = {o["branch"] for o in order if o["branch"]}
        main_in = main in in_order or any(o["branch"] == "main" for o in order)
        tb = by_name.get(t, {})
        res.append({"train": t, "sha": tb.get("sha"), "time": tb.get("time"), "ahead": tb.get("ahead"),
                    "behind": tb.get("behind"), "merged_into_main": tb.get("merged"), "worktree": tb.get("worktree"),
                    "members": sorted(members, key=lambda x: (x["carried"], x["branch"])),
                    "new": [x["branch"] for x in members if not x["carried"]], "carried_trains": older,
                    "order": order, "main_merged_in": main_in, "suite": suite,
                    "big_bang": bool(tb.get("ahead") and tb["ahead"] > cfg["big_bang_commits"])})
    return res


def merge_guide(root: pathlib.Path) -> dict:
    """The newest reports/merge-guide-*.md: its numbered steps are the merge order Steven follows."""
    files = sorted(root.glob("reports/merge-guide-*.md"))
    if not files:
        return {"file": None, "steps": [], "note": f"no reports/merge-guide-*.md in {root}"}
    f = files[-1]
    text = f.read_text(encoding="utf-8", errors="replace")
    steps = [re.sub(r"\s+", " ", m.group(1)).strip()[:300] for m in re.finditer(r"^\s*\d+\.\s+(.+)$", text, re.M)]
    suite = {}
    for m in re.finditer(r"(coordinator/merge-train-[\d-]+)[^\n]*?(\d+ (?:tests )?passed)", text):
        suite[m.group(1)] = m.group(2)
    return {"file": "engine:" + f.relative_to(root).as_posix(), "steps": steps[:40], "suite": suite,
            "mtime": _dt.datetime.fromtimestamp(f.stat().st_mtime).astimezone().isoformat(timespec="seconds")}


# -- the work repo against the game's main ----------------------------------------------------------------------

def last_merge(merges_dir: pathlib.Path) -> Optional[dict]:
    """The newest merge into the game's main (logs/merges/<id>/manifest.json: applied, committed or pushed)."""
    last = None
    for f in sorted(merges_dir.glob("m-*/manifest.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if d.get("state") in ("applied", "committed", "pushed") and (d.get("plan") or {}).get("work"):
            last = {"merge_id": d.get("merge_id") or f.parent.name, "work": d["plan"]["work"], "at": d.get("at"),
                    "state": d.get("state"), "files": len(d.get("files") or [])}
    return last


def work_pending(work: pathlib.Path, since_commit: str | None, kindling_author: str) -> dict:
    rng = [f"{since_commit}..kindling/work"] if since_commit else ["main-snapshot..kindling/work"]
    fmt = "%H%x1f%ct%x1f%an%x1f%s%x1f%(trailers:key=Kindling-Job,valueonly,separator=%x2C)%x1f%(trailers:key=Kindling-Step,valueonly,separator=%x2C)%x1e"
    out = ok(work, "log", "--no-merges", f"--format={fmt}", *rng, timeout=120)
    commits = []
    for rec in out.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        h, ct, an, subj, job, step = (rec.split("\x1f") + [""] * 6)[:6]
        step = step.strip()
        m = TASK_IN_STEP.match(step) or re.search(r"\b[Tt]ask ?(\d{1,3}[a-z]?)\b", subj)
        commits.append({"sha": h[:10], "time": int(ct or 0), "author": an, "subject": subj[:160], "job": job.strip(),
                        "step": step, "task": m.group(1) if m else None, "kindling": an == kindling_author})
    merges = int(ok(work, "rev-list", "--count", "--merges", *rng) or 0)
    by_task: dict[str, int] = {}
    for c in commits:
        k = c["task"] or (c["step"] or "-").split(".")[0]  # no task: the step's family (terrain, level, work)
        by_task[k] = by_task.get(k, 0) + 1
    return {"range": rng[0], "commits": commits[:400], "count": len(commits), "catch_up_merges": merges,
            "by_task": sorted(by_task.items(), key=lambda kv: -kv[1])}


def preconditions(work: pathlib.Path, game: Optional[pathlib.Path], smoke_file: pathlib.Path, work_dirty: Optional[list]) -> list[dict]:
    """merge_into_main.py --auto's checks (rule 8), each computed here read-only, so the page can say which fail."""
    head, snap = rev(work, "kindling/work"), rev(work, "main-snapshot")
    res = []
    caught = bool(head and snap) and git(work, "merge-base", "--is-ancestor", snap, head)[0] == 0
    res.append({"check": "caught up", "ok": caught,
                "detail": f"main-snapshot {snap[:10] if snap else '?'} is in kindling/work {head[:10] if head else '?'}" if caught else "kindling/work has not caught up with main's latest snapshot"})
    res.append({"check": "clean", "ok": work_dirty == [],
                "detail": "no uncommitted files in copies/work" if work_dirty == [] else
                f"{len(work_dirty) if work_dirty is not None else '?'} uncommitted entries in copies/work"})
    bl = work / ".git" / "kindling-blocked"
    reason = bl.read_text(encoding="utf-8").strip() if bl.is_file() else None
    res.append({"check": "not blocked", "ok": reason is None, "detail": reason or "no .git/kindling-blocked"})
    try:
        s = json.loads(smoke_file.read_text(encoding="utf-8"))
        good = bool(s.get("passed")) and s.get("work_commit") == head
        res.append({"check": "smoke recorded for this commit", "ok": good,
                    "detail": (f"passed build and smoke for {head[:10]} ({s.get('at')})" if good else
                               f"recorded for {str(s.get('work_commit'))[:10]} ({s.get('at')}), kindling/work is {head[:10] if head else '?'}")})
    except (OSError, ValueError):
        res.append({"check": "smoke recorded for this commit", "ok": False, "detail": f"no {smoke_file.name}"})
    if game and is_repo(game):
        staged = git(game, "diff", "--cached", "--quiet")[0] != 0
        res.append({"check": "nothing staged in main", "ok": not staged, "detail": "main has staged changes" if staged else "main's index is clean"})
    return res


class DryRun:
    """tools/merge_into_main.py with no flags (its dry run: no lock, nothing written), in a background thread because
    it takes minutes on a big plan. Rerun only when what it reads changes (kindling/work, main-snapshot, main HEAD)."""

    def __init__(self, engine_root: pathlib.Path, runner: Callable[[list, pathlib.Path], tuple[int, str]] | None = None):
        self.root = engine_root
        self.runner = runner or self._run
        self.key = None
        self.state: dict = {"state": "not run"}
        self.lock = threading.Lock()

    def _run(self, cmd, cwd) -> tuple[int, str]:
        env = dict(os.environ, **GIT_ENV)
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=1200)
        return p.returncode, (p.stdout or "") + (p.stderr or "")

    def python(self) -> str:
        v = self.root / ".venv" / "Scripts" / "python.exe"
        return str(v) if v.is_file() else sys.executable

    def ensure(self, key: tuple) -> dict:
        with self.lock:
            if key != self.key and self.state.get("state") != "running":
                self.key = key
                self.state = {"state": "running", "started": now_iso(), "for": list(key)}
                threading.Thread(target=self._work, args=(key,), daemon=True).start()
            return dict(self.state, current=self.key == key)

    def _work(self, key):
        t0 = time.monotonic()
        try:
            code, text = self.runner([self.python(), "tools/merge_into_main.py"], self.root)
        except Exception as e:  # noqa: BLE001  (shown on the page, never swallowed)
            code, text = -1, f"{type(e).__name__}: {e}"
        st = parse_dry(text)
        st.update(state="done", exit=code, finished=now_iso(), seconds=round(time.monotonic() - t0), **{"for": list(key)})
        with self.lock:
            self.state = st


def parse_dry(text: str) -> dict:
    lines = text.splitlines()
    head = next((l for l in lines if l.startswith("kindling/work ")), "")
    m = re.search(r": (\d+) files \((\d+) new, (\d+) changed, (\d+) deleted\)", head)
    problems = []
    if "cannot merge:" in lines:
        problems = [l.strip() for l in lines[lines.index("cannot merge:") + 1:] if l.startswith("  ")]
    tops = [l.strip()[2:].strip() for l in lines if l.startswith("  + ")]
    return {"summary": head, "files": int(m.group(1)) if m else None,
            "new": int(m.group(2)) if m else None, "changed": int(m.group(3)) if m else None, "deleted": int(m.group(4)) if m else None,
            "problems": problems, "top_folders": tops[:12], "last_line": lines[-1] if lines else ""}


# -- backups -----------------------------------------------------------------------------------------------------

def backups(root: pathlib.Path, now: float) -> dict:
    folder, glob = "D:/AIGameDev/KindlingBackups", "kindling-work-*.bundle"
    try:
        b = tomllib.loads((root / "config" / "branch_check.toml").read_text(encoding="utf-8")).get("backups", {})
        folder, glob = b.get("folder") or folder, b.get("work_bundle_glob", glob)
    except (OSError, tomllib.TOMLDecodeError):
        pass
    f = pathlib.Path(folder)
    files = sorted(f.glob(glob), key=lambda p: p.stat().st_mtime, reverse=True) if f.is_dir() else []
    ev = sorted(f.glob("events-*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True) if f.is_dir() else []
    return {"folder": str(f), "exists": f.is_dir(), "newest": files[0].name if files else None,
            "age_hours": round((now - files[0].stat().st_mtime) / 3600, 1) if files else None,
            "bytes": files[0].stat().st_size if files else None, "count": len(files),
            "events_age_hours": round((now - ev[0].stat().st_mtime) / 3600, 1) if ev else None}


# -- the whole view ----------------------------------------------------------------------------------------------

class Branches:
    def __init__(self, eng: Engine, dry: DryRun | None = None, clock: Callable[[], float] = time.time):
        self.eng = eng
        self.root = common_root(eng.root)       # the engine's main checkout, also when the server runs from a worktree
        self.dry = dry or DryRun(self.root)
        self.clock = clock
        self._cache: tuple[float, dict] | None = None
        self._lock = threading.Lock()

    def build(self, fresh: bool = False) -> dict:
        with self._lock:
            if not fresh and self._cache and time.monotonic() - self._cache[0] < CACHE_SECONDS:
                return self._cache[1]
        d = self._build()
        with self._lock:
            self._cache = (time.monotonic(), d)
        return d

    def _build(self) -> dict:
        cfg = settings()
        now = self.clock()
        nowdt = _dt.datetime.fromtimestamp(now, _dt.timezone.utc)
        root, game = self.root, self.eng.game
        work = root / "copies" / "work"
        guide = tile(lambda: merge_guide(root))
        repos_def = [("engine", root, "main", "origin/main"), ("work", work, "kindling/work", None)]
        if game:
            repos_def.append(("game-main", game, "main", "origin/main"))

        with ThreadPoolExecutor(max_workers=8) as pool:
            repo_f = {n: pool.submit(tile, lambda n=n, p=p, m=m, u=u: repo_branches(n, p, m, now, cfg, u)) for n, p, m, u in repos_def}
            ck_f = pool.submit(tile, lambda: self.checkouts(cfg, now))
            repos = {n: f.result() for n, f in repo_f.items()}
            checkouts = ck_f.result()

        def tasks_index():
            from . import dev
            q = self.eng.queue_text()
            return {"items": {t["id"]: {"title": t["title"], "status": t["status"][:200], "k": t["k"], "owner": t["owner"][:160],
                                        "persona": owner_persona(t["owner"])} for t in dev.parse_tasks(q.value)}, "prov": q.prov}
        tasks = tile(tasks_index)
        locks_dir = pathlib.Path(os.environ.get("KINDLING_LOCK_DIR") or root / "logs" / "locks")
        locks = read_locks(locks_dir, nowdt)

        def train_tile():
            r = repos.get("engine")
            if r.get("blocked"):
                raise Blocked("trains", r["reason"])
            return {"items": trains(root, "main", r["branches"], cfg, guide if not guide.get("blocked") else {}), "guide": guide}
        tr = tile(train_tile)

        def queue_tile():
            if not is_repo(work):
                raise Blocked("merge queue", f"no work repo at {work}")
            lm = last_merge(root / "logs" / "merges")
            pend = work_pending(work, lm["work"] if lm else None, cfg["kindling_author"])
            wd = next((c.get("dirty_list") for c in checkouts.get("items", []) if c.get("path") == str(work)), None) if not checkouts.get("blocked") else None
            if wd is None:
                wd = dirty(work)
            pre = preconditions(work, game, root / "logs" / "merges" / "smoke.json", wd)
            out = {"last_merge": lm, "pending": pend, "preconditions": pre}
            if cfg["dry_run"]:
                key = (rev(work, "kindling/work") or "", rev(work, "main-snapshot") or "", (rev(game, "HEAD") or "") if game else "")
                out["dry_run"] = self.dry.ensure(key)
            else:
                out["dry_run"] = {"state": "off", "note": "dry_run = false in server/config.toml [branches]"}
            return out
        mq = tile(queue_tile)

        flags = tile(lambda: self.flags(cfg, repos, tr, mq, checkouts, work, now))
        for c in checkouts.get("items", []) if not checkouts.get("blocked") else []:
            c.pop("dirty_list", None)
            ti = tasks.get("items", {}).get(c.get("task") or "") if not tasks.get("blocked") else None
            if ti:
                c["task_title"], c["task_status"], c["task_k"] = ti["title"], ti["status"], ti["k"]
                c["persona"] = c.get("persona") or ti["persona"]
            c["locks"] = [l["name"] for l in locks if l.get("persona") and c.get("persona") and l["persona"] == c["persona"]
                          and (not l.get("task") or not c.get("task") or l["task"] == c["task"] or c.get("kind") == "unity")]
        return {"generated_at": now_iso(), "repos": [repos[n] for n, *_ in repos_def], "checkouts": checkouts,
                "locks": {"items": locks, "dir": str(locks_dir)}, "trains": tr, "merge_queue": mq, "flags": flags,
                "tasks": tasks, "settings": cfg}

    def checkouts(self, cfg: dict, now: float) -> dict:
        """Every place work happens: engine worktrees, dashboard worktrees, the work repo and its worktrees (Unity
        copies), the synced copies, the game's main checkout. Each with branch, persona, task, last commit, dirt."""
        root, game = self.root, self.eng.game
        rows = []
        def add(kind, repo_name, w):
            rows.append({"kind": kind, "repo": repo_name, "path": w["path"], "branch": w["branch"],
                         "head": w["head"][:10], "exists": w["exists"]})
        for w in worktrees(root):
            add("engine", "engine", w)
        dash = common_root(SITE)
        if is_repo(dash):
            for w in worktrees(dash):
                add("dashboard", "dashboard", w)
        copies = root / "copies"
        work = copies / "work"
        seen = set()
        if is_repo(work):
            for w in worktrees(work):
                add("unity", "work", w)
                seen.add(pathlib.Path(w["path"]).resolve())
        if copies.is_dir():
            for c in sorted(copies.iterdir()):
                if c.is_dir() and not c.name.startswith(".") and c.resolve() not in seen:
                    rows.append({"kind": "unity", "repo": None, "path": str(c), "branch": None, "head": "", "exists": True,
                                 "note": "synced copy, not a git checkout" if not (c / ".git").exists() else "own git repo"})
        if game and is_repo(game):
            rows.append({"kind": "game", "repo": "game-main", "path": str(game), "branch": ok(game, "rev-parse", "--abbrev-ref", "HEAD"),
                         "head": (rev(game, "HEAD") or "")[:10], "exists": True})

        def fill(r):
            p = pathlib.Path(r["path"])
            if not r["exists"]:
                r["note"] = "worktree folder missing"
                return r
            if r.get("branch") is not None or (p / ".git").exists():
                d = dirty(p)
                r["dirty"] = len(d) if d is not None else None
                r["dirty_list"] = d
                mh = ok(p, "rev-parse", "--git-path", "MERGE_HEAD")
                mhp = pathlib.Path(mh) if mh and pathlib.Path(mh).is_absolute() else p / (mh or "MERGE_HEAD")
                if mh and mhp.is_file():  # a merge stopped half way (conflicts, or not yet committed)
                    r["merging"] = {"merge_head": mhp.read_text(encoding="utf-8").split()[0][:10],
                                    "conflicts": sum(1 for l in (d or []) if l[:2] in ("UU", "AA", "DU", "UD", "AU", "UA", "DD"))}
                if r["kind"] == "unity" and d:
                    r["settings_dirty"] = [l[3:] for l in d if any(l[3:].startswith(s) for s in cfg["settings_paths"])]
                lg = ok(p, "log", "-1", "--format=%ct%x1f%an%x1f%s%x1f%(trailers:key=Kindling-Step,valueonly,separator=%x2C)%x1f%(trailers:key=Kindling-Job,valueonly,separator=%x2C)")
                if lg:
                    ct, an, s, step, job = (lg.split("\x1f") + [""] * 5)[:5]
                    r.update(last_time=int(ct or 0), last_author=an, last_subject=s[:140], step=step.strip(), job=job.strip())
            else:
                try:
                    r["last_time"] = int(max((x.stat().st_mtime for x in p.iterdir()), default=p.stat().st_mtime))
                except OSError:
                    pass
            r["persona"] = persona_of(r.get("branch"))
            r["task"] = task_of(r.get("branch"))
            if not r["task"] and r.get("step") and r["kind"] == "unity" and r.get("branch") != "kindling/work":
                m = TASK_IN_STEP.match(r["step"])
                r["task"] = m.group(1) if m else None
            if r.get("branch") and "/" in (r["branch"] or "") and r["branch"].split("/")[0] == "coordinator":
                r["persona"] = "Coordinator"
            if r.get("branch") == "kindling/work" or (r["kind"] == "unity" and r.get("note")):
                r["persona"] = r["persona"] or "Kindling jobs"
            return r
        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(fill, rows))
        return {"items": rows}

    def flags(self, cfg, repos, tr, mq, checkouts, work, now) -> dict:
        """Tor's terms (docs/skills/tor.md): each flag with what it measured."""
        out = []
        bb = cfg["big_bang_commits"]
        if not mq.get("blocked"):
            n = mq["pending"]["count"]
            if n > bb:
                out.append({"flag": "big-bang", "level": "warn", "what": f"kindling/work is {n} commits ahead of the game's main since the last merge (limit {bb})",
                            "where": "work"})
            dr = mq.get("dry_run") or {}
            if dr.get("files") and dr["files"] > 500:
                out.append({"flag": "big-bang", "level": "warn", "what": f"the next merge into main writes {dr['files']} files", "where": "game-main"})
        if not tr.get("blocked"):
            for t in tr["items"]:
                if t["big_bang"] and not t["merged_into_main"]:
                    out.append({"flag": "big-bang", "level": "warn", "what": f"{t['train']} is {t['ahead']} commits ahead of main (limit {bb})", "where": "engine"})
        for r in repos.values():
            if r.get("blocked"):
                out.append({"flag": "repo unreadable", "level": "warn", "what": r["reason"], "where": r.get("source")})
                continue
            for b in r["branches"]:
                if b["stale"] and cfg["train_pattern"] not in b["branch"]:
                    out.append({"flag": "stale branch", "level": "info", "what": f"{b['branch']}: {b['ahead']} commits not in {r['main']}, last commit {b['age_days']} days ago",
                                "where": r["name"]})
                elif b["stale"]:
                    out.append({"flag": "stale branch", "level": "info", "what": f"train {b['branch']} not merged, last commit {b['age_days']} days ago", "where": r["name"]})
            up = r.get("upstream")
            if r["name"] == "game-main" and up and up.get("behind"):
                out.append({"flag": "behind origin", "level": "warn", "what": f"the game's main is {up['behind']} commits behind origin/main (pull before the next merge)", "where": "game-main"})
        if not checkouts.get("blocked"):
            for c in checkouts["items"]:
                if c.get("settings_dirty") and c.get("repo") == "work":
                    main_copy = pathlib.Path(c["path"]).resolve() == work.resolve()
                    out.append({"flag": "settings drift", "level": "warn" if main_copy else "info", "where": "work" if main_copy else c.get("branch"),
                                "what": f"{len(c['settings_dirty'])} uncommitted settings files in {c['path']}: " + ", ".join(c["settings_dirty"][:6])})
                if c.get("kind") in ("engine", "game", "dashboard") and c.get("branch") == "main" and c.get("dirty"):
                    out.append({"flag": "dirty main checkout", "level": "info", "where": c["repo"],
                                "what": f"{c['path']} has {c['dirty']} uncommitted entries"})
                if not c["exists"]:
                    out.append({"flag": "missing worktree", "level": "warn", "where": c["repo"], "what": c["path"]})
                if c.get("merging"):
                    mg = c["merging"]
                    name = next((b["branch"] for r in repos.values() for b in r.get("branches", []) if b.get("sha") == mg["merge_head"]), None)
                    out.append({"flag": "merge in progress", "level": "warn", "where": c["repo"],
                                "what": f"{c['path']} is merging {name or mg['merge_head']} into {c.get('branch')}: {mg['conflicts']} conflicted files, "
                                        f"{c.get('dirty')} entries not committed yet"})
        if is_repo(work):
            fmt = "%h%x1f%an%x1f%ct%x1f%s"
            for b in [x["branch"] for x in (repos.get("work") or {}).get("branches", []) if x["branch"] != "main-snapshot"]:
                lines = ok(work, "log", "--no-merges", f"--format={fmt}", b, "--not", "main-snapshot").splitlines()
                if b != "kindling/work":  # a side branch: only its own commits, not kindling/work's
                    lines = ok(work, "log", "--no-merges", f"--format={fmt}", b, "--not", "main-snapshot", "kindling/work").splitlines()
                other = [x for x in (l.split(US) for l in lines) if len(x) == 4 and x[1] != cfg["kindling_author"]]
                if other:
                    authors = sorted({o[1] for o in other})
                    out.append({"flag": "non-Kindling authors", "level": "warn", "where": "work",
                                "what": f"{b}: {len(other)} of {len(lines)} commits authored by {', '.join(authors)}, not {cfg['kindling_author']} "
                                        f"(newest {other[0][0]} {other[0][3][:70]})",
                                "commits": [{"sha": o[0], "author": o[1], "time": int(o[2]), "subject": o[3][:120]} for o in other[:20]]})
        bk = backups(self.root, now)
        if not bk["exists"] or bk["age_hours"] is None:
            out.append({"flag": "backup age", "level": "warn", "where": "backups", "what": f"no work-repo bundle in {bk['folder']}"})
        elif bk["age_hours"] > cfg["backup_hours"]:
            out.append({"flag": "backup age", "level": "warn", "where": "backups", "what": f"newest bundle {bk['newest']} is {bk['age_hours']} h old (limit {cfg['backup_hours']:g} h)"})
        return {"items": out, "backups": bk}
