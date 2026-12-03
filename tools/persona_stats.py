#!/usr/bin/env python3
"""Scoreboard numbers for the AI persona cards -> shared/persona-stats.json (read by build_blog.py).

    python tools/persona_stats.py <game repo> <engine repo>

Counts come from git history and the judges' own result files, credited by area (shared/persona-owns.json):
  lines    lines added in files the persona owns that are still present (git numstat, added minus removed, files today)
  added    lines added over time in those files, deletions ignored
  commits  commits that touched the persona's files as they exist today (git log --follow per file, so moved files keep their
           history and deleted or moved-out paths are not credited)
  plans    plan files (proposals, specs, skill notes) the persona owns that exist today
  verdicts judge scores given, from the greybox judge rounds in the engine repo (judges only)
Nothing is estimated: a number that cannot be read is left out, and the card shows a dash.
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = {"G": Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "KindlingDiscovery",
       "E": Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT.parent / "Kindling"}
CODE_EXT = {".py", ".cs", ".toml", ".json", ".shader", ".hlsl", ".md", ".js", ".html", ".blend", ".png", ".webp", ".jpg", ".jpeg", ".fbx", ".glb"}
TEXT_EXT = {".py", ".cs", ".toml", ".shader", ".hlsl", ".js", ".html"}   # lines of code means text source files only
PLAN_EXT = {".md"}


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout


def owned(spec, path):
    return any(path.startswith(s) for s in spec)


def main():
    own = json.loads((ROOT / "shared" / "persona-owns.json").read_text(encoding="utf-8"))
    own.pop("_about", None)
    files, hist = {}, {}
    for k, repo in SRC.items():
        files[k] = [f for f in git(repo, "ls-files").splitlines()]
        hist[k] = git(repo, "log", "--numstat", "--format=@@%H", "--no-renames", "--", *[f"*{e}" for e in sorted(TEXT_EXT | PLAN_EXT)]).split("@@")[1:]
    out = {}
    for name, o in own.items():
        code = [s[2:] for s in o["code"] if s[:2] in ("E:", "G:")]
        row = {"lines": 0, "added": 0, "commits": 0, "plans": 0, "files": 0}
        commit_ids = set()
        for k in ("E", "G"):
            pre = [s[2:] for s in o["code"] if s.startswith(k + ":")]
            live = [f for f in files[k] if owned(pre, f) and Path(f).suffix in TEXT_EXT]
            row["files"] += len(live)
            for f in live:
                try:
                    row["lines"] += sum(1 for _ in (SRC[k] / f).open(encoding="utf-8", errors="ignore"))
                except OSError:
                    pass
            pp = [s[2:] for s in o["plans"] if s.startswith(k + ":")]
            row["plans"] += sum(1 for f in files[k] if owned(pp, f) and Path(f).suffix in PLAN_EXT)
            for c in hist[k]:
                lines = c.splitlines()[1:]
                for ln in lines:
                    p = ln.split("\t")
                    if len(p) == 3 and owned(pre, p[2]) and p[0].isdigit() and Path(p[2]).suffix in TEXT_EXT:
                        row["added"] += int(p[0])
            plans_live = [f for f in files[k] if owned(pp, f) and Path(f).suffix in PLAN_EXT]
            for f in live + plans_live:
                commit_ids.update((k, h) for h in git(SRC[k], "log", "--format=%H", "--follow", "--", f).split())
        row["commits"] = len(commit_ids)
        if o.get("verdicts"):
            n = 0
            for f in (SRC["E"] / "reports" / "greybox-judges").glob("gl-*/round-*/judgements.json"):
                try:
                    n += sum(1 for j in json.loads(f.read_text(encoding="utf-8")).get("judgements", []) if j.get("role") == o["verdicts"])
                except (OSError, ValueError):
                    pass
            row["verdicts"] = n
        out[name] = row
    (ROOT / "shared" / "persona-stats.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for k, v in out.items():
        print(k, v)


main()
