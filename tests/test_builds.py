"""Tests for dashboard v2 section 5, Builds (server/builds.py; engine task 99).

Run from the KindlingDashboard folder:  python -m unittest discover -s tests -v
Standard library only; the engine root, work repo, ledger and locks are throwaway ones in a temp folder.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from server import builds as BU  # noqa: E402
from tests.test_branches import commit, run  # noqa: E402


def fast(result="pass", reason=None, **kw):
    return {"result": result, "reason": reason, "seconds": 61.2, "build": {"result": "ok", "seconds": 27},
            "smoke": {"fps": 400.0, "frame": {"p95_ms": 3.1}, "checks": [{"check": "level-ready marker", "ok": True, "detail": "x"}]},
            "copy": "gate", "locks": ["unity-work", "gpu"], "started": "2026-12-03T10:00:00+00:00",
            "finished": "2026-12-03T10:01:01+00:00", **kw}


class Engine:
    def __init__(self, root, game=None):
        self.root, self.game = root, game


class BuildsTab(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name) / "eng"
        work = self.root / "copies" / "work"
        work.mkdir(parents=True)
        (self.root / "copies" / "pathtracer").mkdir()
        run(work, "init", "-q", "-b", "main-snapshot")
        commit(work, "a.txt", "snapshot")
        run(work, "checkout", "-q", "-b", "kindling/work")
        self.c = []
        for i in range(5):
            commit(work, f"f{i}.txt", f"job {i}")
            self.c.append(run(work, "rev-parse", "HEAD"))
        self.gates = self.root / "logs" / "gates"
        self.gates.mkdir(parents=True)
        (self.root / "logs" / "locks").mkdir(parents=True)
        (self.root / "logs" / "merges").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, commit_, **row):
        p = self.gates / f"{commit_}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"commit": commit_, "tree": "t" * 40, "subject": "s", "fast": None, "night": None,
                                 "runs": [], **row}), encoding="utf-8")

    def test_ledger_and_the_cap_choice(self):
        nm = BU.next_merge(self.root, None, cap=3)
        self.assertIsNone(nm["chosen"])
        self.assertIn("no green commit among the 3 oldest of 5", nm["reason"])
        self.write(self.c[0], fast=fast())
        self.write(self.c[1], fast=fast())
        self.write(self.c[3], fast=fast())           # green, but past the cap of 3
        nm = BU.next_merge(self.root, None, cap=3)
        self.assertIsNone(nm["chosen"])
        self.assertIn("no passed night gate", nm["reason"])
        self.write(self.c[4], night={"result": "pass", "finished": "2026-12-03T11:00:00+00:00", "checks": []})
        nm = BU.next_merge(self.root, None, cap=3)
        self.assertEqual(nm["chosen"]["full"], self.c[1])
        self.assertEqual((nm["position"], nm["ahead"]), (2, 5))
        self.assertTrue({p["check"]: p["ok"] for p in nm["preconditions"]}["a passed night gate at or after it"])
        self.write(self.c[2], fast=fast("fail", "smoke: blank"))
        (self.gates / "forced").mkdir()
        (self.gates / "forced" / f"{self.c[2]}.json").write_text(json.dumps(
            {"commit": self.c[2], "fast": fast("fail", "smoke: blank", forced="blank", finished="2026-12-03T10:05:00+00:00"),
             "runs": [{"kind": "fast", **fast("fail", "build: forced", forced="build")}]}), encoding="utf-8")
        led = BU.ledger(self.root, 10)
        self.assertEqual((led["total"], led["green"]), (5, 3))
        self.assertEqual([r["fast"]["forced"] for r in led["forced"]], ["blank", "build"])   # every forced run, newest first
        self.assertEqual(led["items"][0]["commit"], self.c[4])       # newest gate first (the night gate at 11:00)
        self.assertEqual(next(r for r in led["items"] if r["commit"] == self.c[0])["fast"]["fps"], 400.0)

    def test_jobs_copies_locks_and_read_only(self):
        jd = self.root / "logs" / "runner" / "j1"
        jd.mkdir(parents=True)
        (jd / "job.json").write_text(json.dumps({"step": "gate.fast", "lane": "gate", "args": {"commit": self.c[4]}}))
        other = self.root / "logs" / "runner" / "j2"
        other.mkdir()
        (other / "job.json").write_text(json.dumps({"step": "level.blockout", "args": {}}))
        hand = self.root / "logs" / "gate-jobs" / "gate-fast-20261203-100000"
        hand.mkdir(parents=True)
        (hand / "result.json").write_text(json.dumps({"commit": self.c[3], "gate": "pass"}))
        (self.root / "logs" / "locks" / "gpu.json").write_text(json.dumps(
            {"name": "gpu", "by": "rasmus-96", "why": "task 96", "pid": None, "since": "2026-12-03T09:00:00+00:00",
             "until": "2099-01-01T00:00:00+00:00"}))
        before = run(self.root / "copies" / "work", "status", "--porcelain")
        d = BU.Builds(Engine(self.root)).build()
        self.assertEqual([j["step"] for j in d["jobs"]["items"]].count("level.blockout"), 0)
        self.assertEqual({j["state"] for j in d["jobs"]["items"]}, {"running", "pass"})
        self.assertEqual(d["jobs"]["running"], 1)
        self.assertEqual([l["name"] for l in d["locks"]["items"]], ["gpu"])
        names = {c["name"]: c for c in d["copies"]["items"]}
        self.assertIn("task 96", names["pathtracer"]["role"])
        self.assertEqual(names["work"]["branch"], "kindling/work")
        self.assertIn("items", d["ledger"])
        self.assertEqual(run(self.root / "copies" / "work", "status", "--porcelain"), before)

    def test_no_ledger_is_a_blocked_tile(self):
        self.gates.rmdir()
        d = BU.Builds(Engine(self.root)).build()
        self.assertTrue(d["ledger"]["blocked"])
        self.assertIn("no ledger", d["ledger"]["reason"])

    def test_api_route_and_cache(self):
        from server import app as A
        self.write(self.c[0], fast=fast())
        srv = A.make_server(self.root, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}/api/builds"
            d = json.loads(urllib.request.urlopen(url, timeout=30).read())
            self.assertEqual(d["ledger"]["green"], 1)
            self.write(self.c[1], fast=fast())
            self.assertEqual(json.loads(urllib.request.urlopen(url, timeout=30).read())["ledger"]["green"], 1)  # cached
            self.assertEqual(json.loads(urllib.request.urlopen(url + "?fresh=1", timeout=30).read())["ledger"]["green"], 2)
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
