"""Tests for dashboard v2 section 4, Branches and merges (server/branches.py; engine task 98).

Run from the KindlingDashboard folder:  python -m unittest discover -s tests -v
Standard library only; every git repo is a throwaway one in a temp folder.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from server import branches as B  # noqa: E402

CFG = dict(B.settings(), stale_days=3.0, big_bang_commits=50, window_days=10)


def run(repo, *args, env=None, date=None):
    e = dict(os.environ, **B.GIT_ENV)
    e.update(GIT_AUTHOR_NAME="Kindling", GIT_AUTHOR_EMAIL="k@localhost", GIT_COMMITTER_NAME="Kindling", GIT_COMMITTER_EMAIL="k@localhost")
    e.update(env or {})
    if date:
        e["GIT_AUTHOR_DATE"] = e["GIT_COMMITTER_DATE"] = date
    return subprocess.run(["git", "-C", str(repo), *args], env=e, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, name, msg, **kw):
    p = pathlib.Path(repo) / name
    p.write_text(msg + "\n", encoding="utf-8")
    run(repo, "add", name)
    run(repo, "commit", "-q", "-m", msg, **kw)


class Repo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.r = pathlib.Path(self.tmp.name) / "repo"
        self.r.mkdir()
        run(self.r, "init", "-q", "-b", "main")
        commit(self.r, "a.txt", "base")

    def tearDown(self):
        self.tmp.cleanup()


class Names(unittest.TestCase):
    def test_persona_and_task_from_branch_names(self):
        self.assertEqual(B.persona_of("alva/86-motion-library"), "Alva")
        self.assertEqual(B.task_of("alva/86-motion-library"), "86")
        self.assertEqual(B.task_of("ingrid/90-92b-look"), "90")
        self.assertIsNone(B.persona_of("coordinator/merge-train-2026-12-02"))
        self.assertIsNone(B.task_of("coordinator/merge-train-2026-12-02"))  # a date is not a task
        self.assertIsNone(B.persona_of("engine/95-scheduler"))
        self.assertEqual(B.task_of("engine/95-scheduler"), "95")
        self.assertIsNone(B.persona_of("main"))

    def test_persona_from_queue_owner_line(self):
        self.assertEqual(B.owner_persona("Claude Code as Rasmus (rendering engineer)"), "Rasmus")
        self.assertEqual(B.owner_persona("Tilda; judged by Albin"), "Tilda")
        self.assertIsNone(B.owner_persona("Claude Code (step builder)"))


class Branching(Repo):
    def test_ahead_behind_merged_stale_and_stacking(self):
        run(self.r, "checkout", "-q", "-b", "alice/12-x")
        commit(self.r, "b.txt", "alice 1")
        commit(self.r, "c.txt", "alice 2")
        run(self.r, "checkout", "-q", "-b", "bob/13-y")
        commit(self.r, "d.txt", "bob 1")
        run(self.r, "checkout", "-q", "main")
        run(self.r, "checkout", "-q", "-b", "old/5-done")
        commit(self.r, "e.txt", "old", date="2026-01-01T10:00:00")
        run(self.r, "checkout", "-q", "main")
        run(self.r, "merge", "-q", "--no-ff", "-m", "merge old", "old/5-done")
        commit(self.r, "f.txt", "main moves on")
        run(self.r, "checkout", "-q", "-b", "carl/14-stale")
        commit(self.r, "g.txt", "stale work", date="2026-01-02T10:00:00")
        run(self.r, "checkout", "-q", "main")
        r = B.repo_branches("t", self.r, "main", time.time(), CFG)
        by = {b["branch"]: b for b in r["branches"]}
        self.assertTrue(by["main"]["is_main"])
        self.assertEqual((by["alice/12-x"]["ahead"], by["alice/12-x"]["behind"]), (2, 3))  # main: old, its merge, one more
        self.assertFalse(by["alice/12-x"]["merged"])
        self.assertTrue(by["old/5-done"]["merged"])
        self.assertEqual(by["bob/13-y"]["stacked_on"], "alice/12-x")
        self.assertEqual(by["bob/13-y"]["own"], 1)
        self.assertIsNone(by["alice/12-x"]["stacked_on"])
        self.assertTrue(by["carl/14-stale"]["stale"])
        self.assertFalse(by["alice/12-x"]["stale"])
        self.assertEqual(by["alice/12-x"]["persona"], "Alice")

    def test_reads_write_nothing_into_the_repo(self):
        run(self.r, "checkout", "-q", "-b", "alice/12-x")
        commit(self.r, "b.txt", "alice 1")
        (self.r / "a.txt").write_text("changed\n", encoding="utf-8")  # a dirty file: status must not refresh the index
        idx = self.r / ".git" / "index"
        before = (idx.stat().st_mtime_ns, idx.read_bytes())
        files_before = sorted(p.relative_to(self.r / ".git").as_posix() for p in (self.r / ".git").rglob("*"))
        B.repo_branches("t", self.r, "main", time.time(), CFG)
        self.assertEqual(len(B.dirty(self.r)), 1)
        B.worktrees(self.r)
        self.assertEqual((idx.stat().st_mtime_ns, idx.read_bytes()), before)
        self.assertEqual(sorted(p.relative_to(self.r / ".git").as_posix() for p in (self.r / ".git").rglob("*")), files_before)


class Checkouts(Repo):
    def test_a_half_done_merge_is_flagged(self):
        run(self.r, "checkout", "-q", "-b", "alice/1-a")
        commit(self.r, "a.txt", "alice's a")
        run(self.r, "checkout", "-q", "main")
        commit(self.r, "a.txt", "main's a")
        subprocess.run(["git", "-C", str(self.r), "merge", "-q", "alice/1-a"], env=dict(os.environ, **B.GIT_ENV), capture_output=True)

        class Eng:
            root, game = self.r, None
        br = B.Branches(Eng(), dry=B.DryRun(self.r, runner=lambda c, w: (0, "")))
        ck = br.checkouts(CFG, time.time())
        me = next(c for c in ck["items"] if pathlib.Path(c["path"]) == self.r.resolve() or pathlib.Path(c["path"]) == self.r)
        self.assertEqual(me["merging"]["conflicts"], 1)
        repos = {"engine": B.repo_branches("engine", self.r, "main", time.time(), CFG)}
        fl = br.flags(CFG, repos, {"items": []}, {"blocked": True}, ck, self.r / "no-work", time.time())
        self.assertIn("merge in progress", [f["flag"] for f in fl["items"]])
        self.assertIn("alice/1-a", next(f["what"] for f in fl["items"] if f["flag"] == "merge in progress"))


class Trains(Repo):
    def test_members_order_carried_and_suite_from_the_trains_own_commits(self):
        for name in ("alice/1-a", "bob/2-b", "cara/3-c"):
            run(self.r, "checkout", "-q", "main")
            run(self.r, "checkout", "-q", "-b", name)
            commit(self.r, name.replace("/", "_") + ".txt", name + " work (tests: 9 passed)")
        run(self.r, "checkout", "-q", "main")
        run(self.r, "checkout", "-q", "-b", "coordinator/merge-train-2026-01-01")
        run(self.r, "merge", "-q", "--no-ff", "-m", "Merge train: alice/1-a", "alice/1-a")
        run(self.r, "checkout", "-q", "-b", "coordinator/merge-train-2026-01-02")
        run(self.r, "merge", "-q", "--no-ff", "-m", "Merge train 2026-01-02: bob/2-b", "bob/2-b")
        run(self.r, "merge", "-q", "--no-ff", "-m", "Merge train 2026-01-02: cara/3-c\n\nFull suite: 42 passed.", "cara/3-c")
        commit(self.r, "fix.txt", "Merge train 2026-01-02: keep the boundary test green")
        run(self.r, "checkout", "-q", "cara/3-c")
        commit(self.r, "late.txt", "cara moved on")
        run(self.r, "checkout", "-q", "main")
        r = B.repo_branches("t", self.r, "main", time.time(), CFG)
        ts = B.trains(self.r, "main", r["branches"], CFG, {})
        self.assertEqual([t["train"] for t in ts], ["coordinator/merge-train-2026-01-01", "coordinator/merge-train-2026-01-02"])
        t2 = ts[1]
        self.assertEqual(t2["carried_trains"], ["coordinator/merge-train-2026-01-01"])
        self.assertEqual(sorted(t2["new"]), ["bob/2-b"])          # cara moved past the train: no longer --merged
        self.assertIn("alice/1-a", [m["branch"] for m in t2["members"] if m["carried"]])
        self.assertEqual([o["branch"] for o in t2["order"]], ["bob/2-b", "cara/3-c", None])  # the fix-up is not a branch
        cara = t2["order"][1]
        self.assertEqual((cara["persona"], cara["moved_since"]), ("Cara", 1))
        self.assertEqual(t2["suite"]["lines"], ["Full suite: 42 passed."])  # not the branches' own "9 passed"
        self.assertIsNone(ts[0]["suite"])
        self.assertEqual([o["branch"] for o in ts[0]["order"]], ["alice/1-a"])


class WorkRepo(Repo):
    def setUp(self):
        super().setUp()
        run(self.r, "branch", "-m", "main", "main-snapshot")
        run(self.r, "checkout", "-q", "-b", "kindling/work")
        commit(self.r, "w1.txt", "task52: parkour\n\nKindling-Job: job-1\nKindling-Step: task52")
        self.merged_at = run(self.r, "rev-parse", "HEAD")
        commit(self.r, "w2.txt", "terrain: Task 81: window\n\nKindling-Job: job-2\nKindling-Step: terrain")
        commit(self.r, "w3.txt", "hand fix", env={"GIT_AUTHOR_NAME": "steven"})

    def test_pending_commits_since_the_last_merge_with_trailers(self):
        p = B.work_pending(self.r, self.merged_at, "Kindling")
        self.assertEqual(p["count"], 2)
        by = {c["subject"]: c for c in p["commits"]}
        self.assertEqual((by["terrain: Task 81: window"]["task"], by["terrain: Task 81: window"]["job"]), ("81", "job-2"))
        self.assertFalse(by["hand fix"]["kindling"])
        self.assertEqual(B.work_pending(self.r, None, "Kindling")["count"], 3)  # no merge yet: since main-snapshot

    def test_last_merge_reads_the_newest_applied_manifest(self):
        d = pathlib.Path(self.tmp.name) / "merges"
        for mid, state, work in (("m-1", "applied", "aaa"), ("m-2", "undone", "bbb"), ("m-0", "pushed", "ccc")):
            (d / mid).mkdir(parents=True)
            (d / mid / "manifest.json").write_text(json.dumps({"merge_id": mid, "state": state, "plan": {"work": work}, "files": []}))
        self.assertEqual(B.last_merge(d)["merge_id"], "m-1")

    def test_preconditions(self):
        smoke = pathlib.Path(self.tmp.name) / "smoke.json"
        head = run(self.r, "rev-parse", "kindling/work")
        smoke.write_text(json.dumps({"work_commit": self.merged_at, "passed": True, "at": "x"}))
        pre = {c["check"]: c for c in B.preconditions(self.r, None, smoke, [])}
        self.assertTrue(pre["caught up"]["ok"])
        self.assertTrue(pre["clean"]["ok"])
        self.assertTrue(pre["not blocked"]["ok"])
        self.assertFalse(pre["smoke recorded for this commit"]["ok"])
        smoke.write_text(json.dumps({"work_commit": head, "passed": True, "at": "x"}))
        (self.r / ".git" / "kindling-blocked").write_text("conflict\n")
        pre = {c["check"]: c for c in B.preconditions(self.r, None, smoke, ["?? x"])}
        self.assertTrue(pre["smoke recorded for this commit"]["ok"])
        self.assertFalse(pre["not blocked"]["ok"])
        self.assertFalse(pre["clean"]["ok"])
        run(self.r, "checkout", "-q", "main-snapshot")
        commit(self.r, "m2.txt", "Kindling snapshot of main")
        self.assertFalse({c["check"]: c for c in B.preconditions(self.r, None, smoke, [])}["caught up"]["ok"])


class Locks(unittest.TestCase):
    def test_lock_files_read_with_stale_and_persona(self):
        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d)
            now = dt.datetime(2026, 12, 2, 20, 0, tzinfo=dt.timezone.utc)
            (d / "gpu.json").write_text(json.dumps({"name": "gpu", "by": "rasmus-96", "why": "leak test", "pid": 11, "since": "2026-12-02T18:00:00+00:00"}))
            (d / "gaea.json").write_text(json.dumps({"name": "gaea", "by": "tor", "why": "x", "since": "2026-12-02T10:00:00+00:00", "until": "2026-12-02T12:00:00+00:00"}))
            (d / "unity-work.json").write_text(json.dumps({"name": "unity-work", "by": "coordinator", "why": "commit", "pid": 12, "since": "2026-12-02T19:30:00+00:00"}))
            locks = {l["name"]: l for l in B.read_locks(d, now, alive=lambda pid: pid == 11)}
            self.assertEqual((locks["gpu"]["stale"], locks["gpu"]["persona"], locks["gpu"]["task"], locks["gpu"]["held_hours"]), (False, "Rasmus", "96", 2.0))
            self.assertTrue(locks["gaea"]["stale"])            # past its until
            self.assertTrue(locks["unity-work"]["stale"])      # its process is gone
            self.assertIsNone(locks["unity-work"]["persona"])  # a role, not a persona
        self.assertEqual(B.read_locks(pathlib.Path(tempfile.gettempdir()) / "no-such-lock-dir-98", now), [])


class DryRunTests(unittest.TestCase):
    TEXT = ("kindling/work 0b30a7e4f8 -> D:\\game: 2685 files (1103 new, 1579 changed, 3 deleted)\n  M .gitignore\n"
            "  +   40 Assets/Kindling/Levels\ncannot merge:\n  the Unity editor has main open (lockfile); close it first\n  nothing to merge\n")

    def test_parse(self):
        p = B.parse_dry(self.TEXT)
        self.assertEqual((p["files"], p["new"], p["changed"], p["deleted"]), (2685, 1103, 1579, 3))
        self.assertEqual(p["problems"], ["the Unity editor has main open (lockfile); close it first", "nothing to merge"])
        self.assertEqual(p["top_folders"], ["40 Assets/Kindling/Levels"])

    def test_runs_once_per_state_of_the_repos_and_without_flags(self):
        calls = []

        def fake(cmd, cwd):
            calls.append(cmd)
            return 1, self.TEXT
        d = B.DryRun(pathlib.Path("."), runner=fake)
        first = d.ensure(("w1", "s1", "m1"))
        self.assertEqual(first["state"], "running")
        for _ in range(100):
            if d.state["state"] == "done":
                break
            time.sleep(0.02)
        self.assertEqual(d.ensure(("w1", "s1", "m1"))["files"], 2685)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], ["tools/merge_into_main.py"])  # the dry run: no --apply, --auto or --undo
        d.ensure(("w2", "s1", "m1"))
        for _ in range(100):
            if d.state["state"] == "done" and d.key == ("w2", "s1", "m1"):
                break
            time.sleep(0.02)
        self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
