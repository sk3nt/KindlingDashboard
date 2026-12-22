"""The Builds page (engine task 99, step 6): GET /api/builds from scratch ledgers, configs, locks and a scratch game
repo. Run from the KindlingDashboard checkout with the engine's venv:
    KINDLING_ENGINE=<Kindling checkout> <Kindling>/.venv/Scripts/python -m pytest server/tests/test_builds.py
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE))

from server import builds, jobs  # noqa: E402
from kindling import dashactions, gates, jobview, locks  # noqa: E402

CFG = {"enabled": True, "daily_at": "17:00", "day_lane_end": "18:00", "main_branch": "main", "project": "gate",
       "route_player_name": "KindlingEpisode01.exe", "night_levels": []}


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", *a], capture_output=True, text=True,
                          check=True).stdout.strip()


def fast(result="pass", p95=16.5, at="2026-12-14T11:22:15+00:00", reason=None):
    return {"result": result, "reason": reason, "finished": at, "build": {"seconds": 80.0},
            "smoke": {"frame": {"p95_ms": p95}, "fps": 64.0}}


def night(result="pass", at="2026-12-14T11:27:20+00:00", reason=None):
    return {"result": result, "reason": reason, "finished": at,
            "checks": [{"check": "reproducibility", "ok": True, "detail": "skipped: no reconciled level", "skipped": True}],
            "route": {"completed": True, "falls": 0, "route_m": 1361.84, "frame_ms_p99": 8.5}}


def daily(result="pass", at="2026-12-14T11:27:21+00:00", reason=None):
    return {"result": result, "reason": reason, "finished": at, "seconds": 2792.5}


@pytest.fixture()
def box(tmp_path, monkeypatch):
    game = tmp_path / "game"; game.mkdir()
    git(game, "init", "-q", "-b", "main")
    (game / "a.txt").write_text("1\n"); git(game, "add", "-A")
    git(game, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "first")
    old = git(game, "rev-parse", "HEAD")
    (game / "a.txt").write_text("2\n"); git(game, "add", "-A")
    git(game, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "second: main's head")
    head = git(game, "rev-parse", "HEAD")
    led = tmp_path / "logs" / "gates"; led.mkdir(parents=True)
    root = tmp_path / "kindling"; (root / "copies").mkdir(parents=True)
    monkeypatch.setattr(dashactions, "GAME_ROOT", game)
    monkeypatch.setattr(gates, "ledger_dir", lambda: led)
    monkeypatch.setattr(gates, "gate_config", lambda: dict(CFG))
    monkeypatch.setattr(jobview, "shared_root", lambda: root)
    monkeypatch.setattr(locks, "status", lambda: [{"name": "unity-work", "by": "theo", "why": "T70 ship build",
                                                   "since": "2026-12-17T07:35:34+00:00", "stale": False, "held": True,
                                                   "queue": [{"by": "rasmus", "why": "probe bake"}]}])
    monkeypatch.setattr(jobs, "main_play", lambda: {"build": {"folder_name": "main-" + head[:7] + "-playtest",
                                                              "exe": "x.exe", "current": True, "why": "built from main's head",
                                                              "built": "2026-12-15T13:05"}, "building": "", "missing": ""})
    builds._CACHE.clear()

    class B:
        pass
    b = B(); b.game, b.led, b.old, b.head, b.root = game, led, old, head, root

    def row(commit, **kinds):
        (led / f"{commit}.json").write_text(json.dumps({"commit": commit, "tree": "", "subject": "s " + commit[:7],
                                                         "runs": [], "fast": None, "night": None, **kinds}), encoding="utf-8")
    b.row = row
    return b


NOON = datetime(2026, 12, 17, 12, 0)
EVENING = datetime(2026, 12, 17, 19, 0)


def test_main_head_not_gated_is_due_in_the_day_lane_and_waits_after_it(box):
    box.row(box.old, fast=fast(), night=night(), daily=daily())
    d = builds.builds(force=True, now_local=NOON)
    assert d["main"]["head"] == box.head[:9] and d["main"]["row"] is None
    assert d["next"]["state"] == "due" and box.head[:9] in d["next"]["why"] and "17:00" in d["next"]["why"]
    assert builds.builds(force=True, now_local=EVENING)["next"]["state"] == "waiting"


def test_off_while_gate_disabled_and_done_once_main_has_its_daily(box, monkeypatch):
    box.row(box.head, fast=fast(), night=night(), daily=daily())
    d = builds.builds(force=True, now_local=NOON)
    assert d["next"]["state"] == "done" and d["main"]["row"]["daily"]["result"] == "pass"
    monkeypatch.setattr(gates, "gate_config", lambda: {**CFG, "enabled": False})
    d = builds.builds(force=True, now_local=NOON)
    assert d["next"]["state"] == "off" and "enabled is false" in d["next"]["why"]


def test_ledger_newest_first_with_daily_and_the_numbers(box):
    box.row(box.old, fast=fast(p95=10.28, at="2026-12-14T09:30:00+00:00"),
            night=night("fail", at="2026-12-14T09:49:00+00:00", reason="reproducibility e01-beach"),
            daily=daily("fail", at="2026-12-14T09:49:03+00:00", reason="night: reproducibility e01-beach"))
    box.row(box.head, fast=fast(), night=night(), daily=daily(at="2026-12-14T14:03:25+00:00"))
    L = builds.builds(force=True, now_local=NOON)["ledger"]
    assert L["total"] == 2 and L["daily_pass"] == 1
    top, low = L["items"]
    assert top["commit"] == box.head and top["fast"]["p95_ms"] == 16.5 and top["night"]["p99_ms"] == 8.5
    assert top["night"]["falls"] == 0 and top["night"]["repro_skipped"] is True
    assert low["daily"]["result"] == "fail" and "reproducibility" in low["daily"]["reason"]


def test_locks_copy_and_play_main(box):
    d = builds.builds(force=True, now_local=NOON)
    uw, gpu = d["locks"]["items"]
    assert (uw["name"], uw["held"], uw["by"], [w["by"] for w in uw["waiting"]]) == ("unity-work", True, "theo", ["rasmus"])
    assert (gpu["name"], gpu["held"], gpu["waiting"]) == ("gpu", False, [])
    assert d["copy"]["exists"] is False and "first gate" in d["copy"]["note"]
    assert d["main"]["play"]["current"] is True and d["main"]["play"]["folder"].startswith("main-")


def test_unreadable_parts_block_with_one_reason_and_the_rest_still_shows(box, monkeypatch):
    monkeypatch.setattr(gates, "ledger_dir", lambda: box.led.parent / "nope")
    def boom():
        raise OSError("lock dir gone")
    monkeypatch.setattr(locks, "status", boom)
    d = builds.builds(force=True, now_local=NOON)
    assert d["ledger"]["blocked"] and "no ledger" in d["ledger"]["reason"]
    assert d["locks"]["blocked"] and "lock dir gone" in d["locks"]["reason"]
    assert d["main"]["head"] == box.head[:9] and d["next"]["state"] == "due"


def test_cached_until_fresh(box):
    box.row(box.old, fast=fast(), night=night(), daily=daily())
    assert builds.builds(force=True, now_local=NOON)["ledger"]["total"] == 1
    box.row(box.head, fast=fast(), night=night(), daily=daily())
    assert builds.builds(now_local=NOON)["ledger"]["total"] == 1          # cached
    assert builds.builds(force=True, now_local=NOON)["ledger"]["total"] == 2   # ?fresh=1


def test_nothing_written(box):
    box.row(box.head, fast=fast(), night=night(), daily=daily())
    before = sorted((p.name, p.stat().st_mtime_ns) for p in box.led.iterdir())
    st = git(box.game, "status", "--porcelain")
    builds.builds(force=True, now_local=NOON)
    assert sorted((p.name, p.stat().st_mtime_ns) for p in box.led.iterdir()) == before
    assert git(box.game, "status", "--porcelain") == st


def test_http_route_serves_it_and_fresh_reads_again(box):
    import threading
    import urllib.request
    from server import app
    box.row(box.old, fast=fast(), night=night(), daily=daily())
    s = app.make_server(0, stream_every=0.2)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{s.server_address[1]}/api/builds"
        get = lambda u: json.loads(urllib.request.urlopen(u, timeout=30).read())
        assert get(url)["ledger"]["total"] == 1
        box.row(box.head, fast=fast(), night=night(), daily=daily())
        assert get(url)["ledger"]["total"] == 1                 # cached
        assert get(url + "?fresh=1")["ledger"]["total"] == 2
    finally:
        s.shutdown()


def test_a_yielded_daily_on_main_runs_again(box):
    box.row(box.head, fast=fast(), night=None, daily=daily("yielded", reason="fast: the day lane closed"))
    d = builds.builds(force=True, now_local=NOON)
    assert d["next"]["state"] == "due" and "yielded" in d["next"]["why"]
    assert d["main"]["row"]["daily"]["result"] == "yielded"


def test_a_contaminated_run_says_so(box):
    box.row(box.head, fast={**fast(), "contaminated": "Steven's playtest took gpu (pt-1) at 2026-12-17T16:30:00Z"},
            night=night(), daily=daily())
    top = builds.builds(force=True, now_local=NOON)["ledger"]["items"][0]
    assert "pt-1" in top["fast"]["contaminated"] and top["night"]["contaminated"] is None


SKIP = {"check": "reproducibility", "ok": True, "skipped": True,
        "detail": "skipped: no reconciled level in [gate] night_levels (e01-beach retired 2026-12-14)"}


def test_a_skipped_check_shows_on_night_daily_and_main(box):
    """Steven 2026-12-22: "Yes, mark skipped": the gate passes, and the page says what was skipped and why."""
    sk = [{"check": "reproducibility", "why": SKIP["detail"]}]
    box.row(box.head, fast=fast(), night={**night(), "checks": [SKIP], "skipped": sk}, daily={**daily(), "skipped": sk})
    d = builds.builds(force=True, now_local=NOON)
    top = d["ledger"]["items"][0]
    assert top["night"]["skipped"] == sk and top["daily"]["skipped"] == sk and top["daily"]["result"] == "pass"
    assert d["main"]["row"]["daily"]["skipped"] == sk


def test_rows_from_before_the_skip_list_read_it_from_the_night_checks(box):
    box.row(box.old, fast=fast(), night=night(), daily=daily())       # night() carries the skipped check, no list
    top = builds.builds(force=True, now_local=NOON)["ledger"]["items"][0]
    assert [s["check"] for s in top["night"]["skipped"]] == ["reproducibility"]
    assert [s["check"] for s in top["daily"]["skipped"]] == ["reproducibility"]


def test_a_failed_check_is_never_listed_as_skipped(box):
    bad = {**SKIP, "ok": False}
    box.row(box.head, fast=fast(), night={**night("fail", reason="reproducibility: x"), "checks": [bad]},
            daily=daily("fail", reason="night: reproducibility: x"))
    top = builds.builds(force=True, now_local=NOON)["ledger"]["items"][0]
    assert top["night"]["skipped"] == [] and top["daily"]["skipped"] == [] and top["daily"]["result"] == "fail"


def test_skipped_passes_are_counted_apart_and_named_in_the_next_daily_line(box):
    sk = [{"check": "reproducibility", "why": SKIP["detail"]}]
    box.row(box.old, fast=fast(), night={**night(), "checks": []}, daily={**daily(), "skipped": []})
    box.row(box.head, fast=fast(), night={**night(), "checks": [SKIP], "skipped": sk}, daily={**daily(), "skipped": sk})
    d = builds.builds(force=True, now_local=NOON)
    assert d["ledger"]["daily_pass"] == 2 and d["ledger"]["daily_pass_skipped"] == 1
    assert d["next"]["state"] == "done" and "(pass, reproducibility skipped)" in d["next"]["why"]
