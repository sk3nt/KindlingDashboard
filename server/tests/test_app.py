"""Dashboard server (task 108): the page token, Origin and Host guards moved from Kindling's tools/lock_view_server.py,
Steven's token on every Steven-only action, and the Jobs actions (score, accept, send back, reply, approve) on scratch
roots. Run from the KindlingDashboard checkout with the engine's venv:
    KINDLING_ENGINE=<Kindling checkout> <Kindling>/.venv/Scripts/python -m pytest server/tests
"""
import json
import os
import secrets
import shutil
import sys
import threading
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE))

from server import app, jobs, steven_token  # noqa: E402
from server.engine import ENGINE  # noqa: E402
from kindling import dashactions, events, jobview, replies  # noqa: E402

GOOD = "http://127.0.0.1:8772"
EVIL = "https://evil.example"


@pytest.fixture()
def dash(tmp_path, monkeypatch):
    root = tmp_path / "kindling"; game = tmp_path / "game"
    (root / "handover/queue/tasks").mkdir(parents=True); (root / "reports/5-2026-12-11/sub").mkdir(parents=True)
    (root / "handover/queue/tasks/5.md").write_text("### 5. Demo task\n- Status: ready\n- Claude Code notes:\n  - first note\n", encoding="utf-8")
    (root / "handover/queue/tasks/6.md").write_text("### 6. Built thing\n- Status: done, awaiting Steven's acceptance\n- Claude Code notes:\n  - built\n", encoding="utf-8")
    (root / "handover/queue/order.txt").write_text("5\n6\n", encoding="utf-8")
    (root / "handover/queue/header.md").write_text("# Kindling task queue\n\n## Steven's to-do\n\n## Tasks\n", encoding="utf-8")
    (root / "reports/5-2026-12-11/sub/a.png").write_bytes(b"\x89PNG fake")
    (root / "reports/5-2026-12-11.md").write_text("Player `Builds\\demo-1\\Demo.exe`, smoke: headless lap passed.\n", encoding="utf-8")
    (game / "Builds/demo-1").mkdir(parents=True); (game / "Builds/main-abc1234").mkdir(parents=True)
    shutil.copy(sys.executable, game / "Builds/demo-1/Demo.exe")
    (game / "Builds/main-abc1234/Main.exe").write_bytes(b"MZ")
    for f in ("budget.toml", "prices.toml"):
        if (ENGINE / "config" / f).exists():
            (root / "config").mkdir(exist_ok=True); shutil.copy(ENGINE / "config" / f, root / "config" / f)
    lockd = tmp_path / "locks"; lockd.mkdir()
    ev = tmp_path / "events.jsonl"
    tok = tmp_path / "steven-token"; tok.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    monkeypatch.setattr(jobview, "shared_root", lambda: root)
    monkeypatch.setattr(dashactions, "GAME_ROOT", game)
    monkeypatch.setenv("KINDLING_DASH_ROOT", str(root))
    monkeypatch.setenv("KINDLING_EVENTS", str(ev))
    monkeypatch.setenv("KINDLING_LOCK_DIR", str(lockd))
    monkeypatch.setenv("KINDLING_REPLIES", str(tmp_path / "steven-replies.jsonl"))
    monkeypatch.setenv("KINDLING_STEVEN_TOKEN_FILE", str(tok))
    monkeypatch.setenv("KINDLING_SESSIONS_DIR", str(tmp_path / "reg")); (tmp_path / "reg").mkdir()
    monkeypatch.setenv("KINDLING_APP_SESSIONS_DIR", str(tmp_path / "app")); (tmp_path / "app").mkdir()
    monkeypatch.setattr(dashactions, "bench_check", lambda now=None, d=None: (True, []))
    return {"root": root, "game": game, "locks": lockd, "events": ev, "steven": tok.read_text(encoding="utf-8"), "tokfile": tok}


@pytest.fixture()
def srv(dash):
    s = app.make_server(0, stream_every=0.2)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", s.server_address[1]
    s.shutdown()


def _req(base, path, method="GET", origin=None, token=None, body=None, host=None, steven=None):
    h = {}
    if origin: h["Origin"] = origin
    if token: h["X-Kindling-Token"] = token
    if steven is not None: h["X-Kindling-Steven-Token"] = steven
    if host: h["Host"] = host
    if body is not None: h["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def _events(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def test_page_token_origin_and_host(dash, srv):
    base, port = srv
    c, h, _ = _req(base, "/api/token", origin=EVIL)
    assert c == 403 and "Access-Control-Allow-Origin" not in h
    c, h, b = _req(base, "/api/token", origin=GOOD)
    tok = json.loads(b)["token"]
    assert c == 200 and h["Access-Control-Allow-Origin"] == GOOD and tok == dashactions.TOKEN
    c, h, _ = _req(base, "/api/action/reply", "OPTIONS", origin=GOOD)
    assert c == 204 and "X-Kindling-Steven-Token" in h["Access-Control-Allow-Headers"]
    assert _req(base, "/api/action/reply", "OPTIONS", origin=EVIL)[0] == 403
    body = {"target": "task:5", "text": "hi"}
    st = dash["steven"]
    assert _req(base, "/api/action/reply", "POST", origin=GOOD, body=body, steven=st)[0] == 403              # no page token
    assert _req(base, "/api/action/reply", "POST", origin=EVIL, token=tok, body=body, steven=st)[0] == 403   # other site
    assert _req(base, "/api/action/reply", "POST", token=tok, body=body, steven=st)[0] == 403                # no Origin
    assert _req(base, "/api/action/reply", "POST", origin=GOOD, token=tok, body=body, steven=st, host=f"evil.example:{port}")[0] == 403
    assert _req(base, "/api/jobs", origin=EVIL)[0] == 403
    page = _req(base, "/dev-dashboard.html")[2].decode("utf-8", "replace")
    assert dashactions.TOKEN not in page and st not in page
    for p in ("/server/app.py", "/tools/build_dev_dashboard.py", "/.git/HEAD"):
        assert _req(base, p)[0] == 404


def test_steven_token_gates_every_action(dash, srv):
    base, _ = srv
    tok = dashactions.TOKEN
    for path, body in [("/api/action/reply", {"target": "task:5", "text": "x"}), ("/api/action/accept", {"task": "6"}),
                       ("/api/action/score", {"task": "5", "fun": 5, "look": 5}), ("/api/action/approve", {"estimate_id": "x"}),
                       ("/api/action/guidance", {"task": "5", "text": "x"}),
                       ("/api/action/playtest", {"task": "5", "exe": "x", "dry_run": True})]:
        assert _req(base, path, "POST", origin=GOOD, token=tok, body=body)[0] == 401, path              # no Steven token
        assert _req(base, path, "POST", origin=GOOD, token=tok, body=body, steven="wrong")[0] == 401, path
    assert not replies.path().exists() or not replies.entries()
    refused = [e for e in _events(dash["events"]) if e["type"] == "dashboard.action"]
    assert len(refused) == 12 and all(e["payload"]["action"] == "refused" for e in refused)
    assert all(dash["steven"] not in json.dumps(e) for e in refused)               # never logged
    c, _, b = _req(base, "/api/steven/check", "POST", origin=GOOD, token=tok, body={}, steven=dash["steven"])
    assert c == 200 and json.loads(b)["ok"] is True
    c, _, b = _req(base, "/api/steven/check", "POST", origin=GOOD, token=tok, body={}, steven="no")
    assert json.loads(b)["ok"] is False


def test_no_token_file_means_actions_off(dash, srv, monkeypatch):
    base, _ = srv
    monkeypatch.setenv("KINDLING_STEVEN_TOKEN_FILE", str(dash["tokfile"]) + ".missing")
    c, _, b = _req(base, "/api/action/reply", "POST", origin=GOOD, token=dashactions.TOKEN, body={"target": "task:5", "text": "x"}, steven="anything")
    assert c == 423 and "off" in json.loads(b)["error"]
    j = json.loads(_req(base, "/api/jobs", origin=GOOD)[2])
    assert j["steven_token"]["on"] is False and "value" not in j["steven_token"] and dash["steven"] not in json.dumps(j)
    assert isinstance(j["history"]["items"], list) and "not_in_main" in j["main_play"]          # clean-up: History and Now feeds


def test_reply_thread_and_session_read(dash, srv):
    base, _ = srv
    c, _, b = _req(base, "/api/action/reply", "POST", origin=GOOD, token=dashactions.TOKEN, steven=dash["steven"],
                   body={"target": "task:5", "text": "use the r5 build"})
    rid = json.loads(b)["id"]
    assert c == 200
    un = replies.unread(task="5")
    assert [x["id"] for x in un] == [rid] and un[0]["status"] == "open"
    replies.mark(rid, "read", "session 5")
    th = json.loads(_req(base, "/api/thread?target=task%3A5", origin=GOOD)[2])["thread"]
    assert th[0]["status"] == "read" and th[0]["read_by"] == "session 5"
    assert _req(base, "/api/action/reply", "POST", origin=GOOD, token=dashactions.TOKEN, steven=dash["steven"],
                body={"target": "task:../x", "text": "x"})[0] == 400


def test_score_needs_a_playthrough(dash):
    with pytest.raises(ValueError, match="no playthrough"):
        jobs.score("5", 7, 6)
    with pytest.raises(ValueError):
        jobs.score("5", 11, 6, played_elsewhere=True)
    out = jobs.score("5", 7, 6, "fun jumps", played_elsewhere=True)
    ev = [e for e in _events(dash["events"]) if e["type"] == "score"]
    assert ev and ev[-1]["payload"]["fun"] == 7 and ev[-1]["payload"]["look"] == 6 and out["reply_id"]


def test_accept_writes_the_queue_line_only_for_review(dash):
    tf = dash["root"] / "handover/queue/tasks/6.md"
    with pytest.raises(ValueError, match="not done and awaiting acceptance"):
        jobs.accept("5", today="2026-12-11")                  # ready, not awaiting acceptance
    jobs.accept("6", today="2026-12-11")
    assert tf.read_text(encoding="utf-8").rstrip().endswith("- Accepted: Steven, 2026-12-11 (dashboard)")
    assert [e for e in _events(dash["events"]) if e["type"] == "acceptance"][-1]["payload"]["verdict"] == "accepted"
    idx = (dash["root"] / "handover/queue/kindling-task-queue.md").read_text(encoding="utf-8")
    assert "| 6 | Built thing |" in idx              # index regenerated


def test_send_back(dash):
    tf = dash["root"] / "handover/queue/tasks/6.md"
    jobs.send_back("6", "the jump feels floaty", now=datetime(2026, 12, 11, 12, 0))
    assert "Steven, sent back (dashboard, 2026-12-11 12:00): the jump feels floaty" in tf.read_text(encoding="utf-8")
    assert replies.unread(task="6")[0]["kind"] == "sent_back"


def _paid_estimate(root, usd=1.25):
    from kindling.budget.client import BudgetClient
    c = BudgetClient(root=root, events_path=Path(os.environ["KINDLING_EVENTS"]))
    return c.estimate("forager", "idea", "anthropic", "claude-sonnet-5-5", {"tokens_in": 100_000, "tokens_out": 20_000},
                      job_id="demo-job")


def test_cost_estimate_approve_and_blocked(dash):
    if not (dash["root"] / "config/budget.toml").exists():
        pytest.skip("engine has no config/budget.toml")
    try:
        est = _paid_estimate(dash["root"])
    except TypeError as exc:
        pytest.skip(f"BudgetClient.estimate signature differs: {exc}")
    eid = est["estimate_id"] if isinstance(est, dict) else est.estimate_id
    assert eid, est
    c = jobs.cost()
    row = next(e for e in c["estimates"] if e["estimate_id"] == eid)
    assert row["status"] == "needs approval" and row["estimate_usd"] > 0 and row["actual_usd"] is None
    jobs.approve(eid)
    assert (dash["root"] / "approvals" / f"{eid}.json").exists()
    with pytest.raises((PermissionError, ValueError, FileExistsError)):
        jobs.approve(eid)                                      # never overwrites
    assert next(e for e in jobs.cost()["estimates"] if e["estimate_id"] == eid)["status"].startswith("approved")
    assert [e for e in _events(dash["events"]) if e["type"] == "approval.saved"]
    est2 = _paid_estimate(dash["root"])
    (dash["root"] / "config/budget.toml").write_text("not = [toml", encoding="utf-8")
    b = jobs.cost()
    assert b.get("blocked") and "budget" in b["blocked"].lower() and not b.get("games")
    with pytest.raises(ValueError, match="spend is blocked"):
        jobs.approve(est2.estimate_id)                         # fail closed: no approval while blocked
    assert not (dash["root"] / "approvals" / f"{est2.estimate_id}.json").exists()


def test_needs_ranked_and_static(dash):
    n = jobs.needs(static=True)
    groups = [c["group"] for c in n["cards"]]
    assert groups == sorted(groups, key=lambda g: jobs.RANK[g])
    assert any(c["kind"] == "accept" and str(c["task"]) == "6" for c in n["cards"])
    assert n["count"] == len(n["cards"]) and [c["no"] for c in n["cards"]] == list(range(1, len(n["cards"]) + 1))
    assert jobs.needs(static=True) == n                       # same files, same answer


def test_playtest_cards_show_only_the_build_the_task_asks_about(dash):
    """Steven 2026-12-12: "If i'm asked to playtest, I want the version for me to play test, not the old ones."
    No ask, no card and no build; an ask shows the build it names (else the newest); older builds never launch."""
    root, game = dash["root"], dash["game"]
    tf = root / "handover/queue/tasks/5.md"
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]          # ready, asks nothing: no card
    with pytest.raises(PermissionError, match="no current playtest ask"):
        jobs.playtest("5", str((game / "Builds/demo-1/Demo.exe").resolve()), True)
    assert app.task_info("5")["builds"] == [] and app.task_info("5")["play_note"]

    (game / "Builds/demo-0").mkdir(); shutil.copy(sys.executable, game / "Builds/demo-0/Demo.exe")
    os.utime(game / "Builds/demo-0/Demo.exe", (1_700_000_000, 1_700_000_000))   # demo-0 is the older build
    (root / "reports/5-2026-12-10.md").write_text("Player `Builds/demo-0/Demo.exe`.\n", encoding="utf-8")
    old, new = (str((game / f"Builds/{d}/Demo.exe").resolve()) for d in ("demo-0", "demo-1"))
    base = "### 5. Demo task\n- Status: ready\n- Claude Code notes:\n"
    tf.write_text(base + "  - built. Waiting on: Steven's feel test.\n", encoding="utf-8")
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    assert t5["build"]["exe"] == new and [b["exe"] for b in t5["older"]] == [old] and "newest" in t5["picked"]
    assert "passed" in t5["build"]["smoke"] and "feel test" in t5["ask"]
    assert all("Main.exe" not in b["exe"] for x in jobs.playtests() for b in [x["build"], *x["older"]])
    assert [b["exe"] for b in app.task_info("5")["builds"]] == [new]
    with pytest.raises(PermissionError, match="older build"):
        jobs.playtest("5", old, True)
    assert jobs.playtest("5", new, True)["result"] == "dry run: would launch"

    tf.write_text(base + "  - Waiting on: Steven's feel test of `Builds/demo-0/`.\n", encoding="utf-8")
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    assert t5["build"]["exe"] == old and t5["picked"] == "named in the ask"

    tf.write_text(base + "  - Waiting on: Steven's feel test.\n- Accepted: Steven, 2026-12-03 (chat)\n", encoding="utf-8")
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]          # accepted since: a stale ask, no card
    tf.write_text(base + "  - Waiting on: the coordinator's commit.\n", encoding="utf-8")
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]          # waiting, but not on Steven playing


def test_playtest_ask_carries_its_look_for_list_to_the_card_and_needs_you(dash):
    """Steven 2026-12-12: "if i'm asked to playtest, notify me of what to look for specifically"."""
    root, game = dash["root"], dash["game"]
    tf = root / "handover/queue/tasks/5.md"
    base = "### 5. Demo task\n- Status: ready\n- Claude Code notes:\n"
    ask = ("  - Playtest ask (2026-12-12, Claude Code task 5): `Builds/demo-1/` - jump reworked\n"
           "    - Look for: run-jump take-off: does the planted foot stay put? Good: holds. Bad: slides.\n"
           "    - Look for: landing: any hip pop? Good: knees absorb it. Bad: a late snap.\n"
           "  - later note\n")
    tf.write_text(base + ask, encoding="utf-8")
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    assert t5["ask"].startswith("Playtest ask (2026-12-12") and t5["picked"] == "named in the ask"
    assert t5["look_for"] == ["run-jump take-off: does the planted foot stay put? Good: holds. Bad: slides.",
                              "landing: any hip pop? Good: knees absorb it. Bad: a late snap."]
    assert t5["look_for_missing"] == ""
    card = next(c for c in jobs.needs()["cards"] if c["kind"] == "play" and str(c["task"]) == "5")
    assert "Look for: run-jump take-off" in card["action"] and "landing: any hip pop" in card["action"]
    assert card["look_for"] == t5["look_for"]

    tf.write_text(base + ask + "- Accepted: Steven, 2026-12-11 (chat)\n", encoding="utf-8")
    assert [x for x in jobs.playtests() if str(x["task"]) == "5"]              # the ask is newer than the acceptance
    tf.write_text(base + ask + "- Accepted: Steven, 2026-12-12 (dashboard)\n", encoding="utf-8")
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]          # accepted the same day: answered

    tf.write_text(base + "  - built. Waiting on: Steven's feel test.\n", encoding="utf-8")   # no list written
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    assert t5["look_for"] == [] and t5["look_for_missing"] == jobs.NO_CHECKLIST
    card = next(c for c in jobs.needs()["cards"] if c["kind"] == "play" and str(c["task"]) == "5")
    assert jobs.NO_CHECKLIST in card["action"]
    assert not any(c["kind"] == "play" and str(c["task"]) == "6" for c in jobs.needs()["cards"])   # 6 has no build


JOB = "3f2a9c1e-7b44-4d0e-9a51-1c2d3e4f5a6b"


def test_view_stream_and_locks_read_only(dash, srv):
    """Moved from Kindling tests/test_lock_view.py: the view, locks and stream are read-only and change no lock."""
    from kindling import locks
    base, _ = srv
    with dash["events"].open("a", encoding="utf-8") as f:
        p = {"job_id": JOB, "rev": 1, "seq": 1, "game": "kindling", "step": "night.film", "lane": "on-demand",
             "state": "running", "step_version": "night.film 1.2.0", "worker_pid": 999999}
        f.write(json.dumps({"type": "runner.job", "stream": "runner", "job_id": JOB, "payload": p}) + "\n")
    assert locks.acquire("gpu", "runner", f"job {JOB}", pid=os.getpid(), d=dash["locks"])[0]
    with urllib.request.urlopen(base + "/api/view") as r:
        assert r.headers["Access-Control-Allow-Origin"] == "*"
        v = json.loads(r.read())
    assert next(x for x in v["resources"] if x["name"] == "gpu")["job"]["job_id"] == JOB
    with urllib.request.urlopen(base + "/api/locks") as r:
        assert json.loads(r.read())["locks"][0]["by"] == "runner"
    with urllib.request.urlopen(base + "/api/stream", timeout=5) as r:
        assert r.headers["Content-Type"].startswith("text/event-stream")
        first = r.readline().decode()
        assert first.startswith("data: ") and json.loads(first[6:])["resources"]
    with urllib.request.urlopen(base + "/locks") as r:
        assert "kmStream" in r.read().decode()
    j = json.loads(_req(base, "/api/jobs", origin=GOOD)[2])
    assert j["gpu_busy"].startswith("GPU busy: runner")
    for m, code in (("POST", 403), ("PUT", 501), ("DELETE", 501)):
        assert _req(base, "/api/view", m, body={})[0] == code
    assert locks.read("gpu", dash["locks"])["by"] == "runner"


def test_a_standing_send_back_takes_the_task_off_to_accept():
    """Steven 2026-12-11 sent T98 back from the dashboard; its Status still read "done, awaiting ...", so it stayed
    "To accept". A send-back stands until the builder writes a Status with a later date; acceptance still wins."""
    from server import queue_state as QS
    st = "done, awaiting coordinator review and merge (2026-12-02, Claude Code side session)"
    body = f"- Status: {st}\n- Claude Code notes: DONE.\n\n  - Steven, sent back (dashboard, 2026-12-11 18:41): more details please\n"
    assert QS.classify(st, body) == "ready"
    assert QS.sent_back(st, body) == "more details please"
    redone = "done (2026-12-12, Claude Code: details added)"
    assert QS.classify(redone, body.replace(st, redone)) == "review" and QS.sent_back(redone, body) is None
    assert QS.classify(st, body + "- Accepted: Steven, 2026-12-12 (dashboard)\n") == "done"
    assert QS.classify(st, f"- Status: {st}\n") == "review"


def test_open_tasks_and_queue_share_one_state():
    """Steven 2026-12-22: T99 showed blocked in the queue but ready in Open tasks ("make sure these states are pulling
    from same source"). Its Status led with "waiting on ... Steven" and only named "blocked" in older history."""
    from server import queue_state as QS
    t99 = ("waiting on the coordinator and Steven for merges (Bengt, 2026-12-14 12:30). DAILY GATE PASS ... "
           "Was (2026-12-12): blocked (Bengt), on two things.")
    assert QS.classify(t99, f"- Status: {t99}\n") == "steven"
    assert QS.classify("waiting on task 112: Alva keys batch 2", "") == "blocked"
    assert QS.classify("blocked on the Gaea licence", "") == "blocked"
    t = {"n": 99, "status": t99, "k": QS.classify(t99, "")}
    assert jobs._task_state(t, {})[0] == "waiting_steven"
    old = "ready (2026-12-20). Was (2026-12-12): blocked on the licence"
    t = {"n": 7, "status": old, "k": QS.classify(old, "")}
    assert t["k"] == "ready" and jobs._task_state(t, {})[0] == "ready"
    assert QS.classify("waiting on Stevens build", "") == "steven"                 # no apostrophe (Tor nit 2)


def test_body_rules_live_in_classify_so_every_task_agrees():
    """Tor round 1 on 0a37892: the queue still read its own body rules (Waits on Steven, the Estimate's Waits on,
    Depends on, "in progress"), so T65, T70, T84, T86, T102 and T78 read ready in Open tasks and waiting in the
    queue. They live in queue_state.state now; _task_state only maps the one state to its labels."""
    from server import queue_state as QS
    est = "- Estimate (coordinator, 2026-12-20): 2 h agent. Waits on: {}. Basis: x.\n"
    old_est = est.replace("2026-12-20", "2026-12-11")
    rows = {
        1: ("ready", "- Waits on Steven: his yes for the downloads.\n", "steven", "waiting_steven"),
        2: ("ready", "- Waits on Steven: nothing.\n", "ready", "ready"),
        3: ("ready", est.format("Alva's batch 2"), "blocked", "waiting_other"),
        4: ("ready", est.format("Steven's verdict"), "steven", "waiting_steven"),
        5: ("ready", est.format("nothing"), "ready", "ready"),                      # T78
        6: ("ready", "- Depends on: task 1 (the downloads)\n", "blocked", "waiting_other"),
        7: ("ready", "- Depends on: task 99 (closed)\n", "ready", "ready"),         # not an open task
        8: ("in progress (Ivar, chains)", "", "active", "running"),                   # T70's space
        9: ("in-progress", "", "active", "running"),
        # Coordinator 2026-12-22 (Tor nit 3): a "Waits on Steven" line wins over a waiting Status
        10: ("awaiting the coordinator's merge", "- Waits on Steven: the merge word.\n", "steven", "waiting_steven"),
        11: ("blocked on the Gaea licence", "", "blocked", "blocked"),
        12: ("parked (2026-12-01)", "- Waits on Steven: a yes.\n", "parked", "parked"),
        # Tor round 1, fix 1: an Estimate wait older than the Status's newest date is stale (T65, T70, T84)
        13: ("ready (2026-12-14): approved, not started", old_est.format("Steven's yes"), "ready", "ready"),
        14: ("ready (2026-12-10): waits for the brief", old_est.format("Steven's yes"), "steven", "waiting_steven"),
        # Tor round 1, fix 2: a done or closed Status takes no body rule (T86, T102: sent back, then closed)
        15: ("done, closed (2026-12-13 14:09, Steven)", "- Waits on Steven: his gate choice.\n"
             "  - Steven, sent back (dashboard, 2026-12-13 10:00): use Kimodo\n", "ready", "ready"),
    }
    text = "".join(f"### {n}. Task {n}\n- Status: {st}\n{body}\n" for n, (st, body, _, _) in rows.items())
    tasks, _ = QS.parse_queue(text)
    label = {"ready": {"ready"}, "active": {"running"}, "blocked": {"blocked", "waiting_other"},
             "steven": {"waiting_steven"}, "review": {"waiting_steven"}, "parked": {"parked"}}
    for t in tasks:                                       # the queue's label always matches Open tasks' state
        st, _, k, q = rows[t["n"]]
        got = jobs._task_state(t, {})
        assert (t["k"], got[0]) == (k, q), (t["n"], t["k"], got)
        assert got[0] in label[t["k"]]
    assert next(t for t in tasks if t["n"] == 1)["why"] == "his yes for the downloads."


def test_feed_is_newest_first_plain_lines_and_names_a_bad_log(dash):
    ev = Path(os.environ["KINDLING_EVENTS"])
    rows = [{"ts": "2026-12-12T08:00:00+00:00", "type": "acceptance", "payload": {"task": "6", "verdict": "accepted"}},
            {"ts": "2026-12-12T09:00:00+00:00", "type": "dashboard.action",
             "payload": {"action": "playtest", "task": "5", "result": "launched", "exe": "D:\\secret\\path\\Demo.exe",
                         "command": ["lock.py", "run", "gpu"]}},
            {"ts": "2026-12-12T07:00:00+00:00", "type": "score", "payload": {"task": "5", "fun": 7, "look": 6}}]
    ev.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    f = jobs.feed(limit=2)
    assert [i["line"] for i in f["items"]] == ["Playtest T5 launched", "T6 accepted"]
    assert [i["kind"] for i in f["items"]] == ["action", "accept"]
    assert "secret" not in json.dumps(f["items"]) and "lock.py" not in json.dumps(f["items"])   # no paths, no commands
    ev.write_text("{not json\n", encoding="utf-8")
    bad = jobs.feed()
    assert bad["items"] == [] and "unreadable" in bad["blocked"]


def test_metrics_from_locks_and_runner_events_only(dash):
    ev = Path(os.environ["KINDLING_EVENTS"])
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    def e(t, ts, job=None, **p):
        return json.dumps({"type": t, "ts": ts, "job_id": job, "step": "judge", "payload": p}) + "\n"
    ev.write_text(e("job.queued", "2026-12-12T10:00:00+00:00", "a") + e("job.started", "2026-12-12T10:00:10+00:00", "a") +
                  e("job.finished", "2026-12-12T10:01:10+00:00", "a", status="ok") +
                  e("job.started", "2026-12-12T11:00:00+00:00", "b") + e("job.finished", "2026-12-12T11:00:30+00:00", "b", status="error") +
                  e("dashboard.action", "2026-12-12T11:30:00+00:00", action="playtest", result="refused") +
                  e("dashboard.action", "2026-12-12T11:31:00+00:00", action="refused"), encoding="utf-8")
    view = {"resources": [
        {"name": "gpu", "held": True, "by": "x", "since": "2026-12-12T11:00:00+00:00", "est_min": 30,
         "queue": [{"by": "y", "enqueued": "2026-12-12T11:50:00+00:00"}, {"by": "z", "enqueued": "2026-12-12T11:00:00+00:00"}]},
        {"name": "gaea", "held": False, "queue": []}], "lanes": [{"active": [{"state": "queued"}]}]}
    m = jobs.metrics(view=view, now=now)
    gpu = m["locks"][0]
    assert gpu["held"] and gpu["over"] and gpu["waiting"] == 2 and gpu["long"] == 1         # z has waited 60 min
    assert m["tiles"]["waiting"] == 3 and m["tiles"]["running"] == 1
    assert m["tiles"]["done_today"] == 1 and m["tiles"]["failed_today"] == 2               # token refusals not counted
    assert [r["ok"] for r in m["runs"]] == [True, False]
    assert m["times"]["queue_wait_s"] == {"n": 1, "min": 10.0, "median": 10.0, "max": 10.0}
    assert m["times"]["run_s"]["n"] == 2 and m["times"]["run_s"]["max"] == 60.0
    assert m["board"] == {"ready": 1, "review": 1}


def test_forecast_follows_lock_order_and_never_guesses(dash):
    now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
    iso = lambda m: (now + timedelta(minutes=m)).isoformat()
    view = {"resources": [
        {"name": "gpu", "held": True, "by": "ivar", "why": "anim gym", "since": iso(-10), "est_min": 20,
         "queue": [{"by": "rasmus", "why": "stills", "est_min": 10, "enqueued": iso(-5)},
                   {"by": "alva", "why": "gate", "enqueued": iso(-3)},
                   {"by": "tilda", "why": "after", "est_min": 5, "enqueued": iso(-1)},
                   {"by": "old", "why": "starved", "est_min": 40, "enqueued": iso(-45)}]},
        {"name": "unity-work", "held": True, "by": "worldfix", "since": iso(-30), "est_min": 15,
         "queue": [{"by": "steven", "why": "playtest", "est_min": 15, "enqueued": iso(-2)}]},
        {"name": "gaea", "held": False, "queue": []}]}
    f = jobs.forecast(view, now=now)
    gpu = [x for x in f["items"] if x["resource"] == "gpu"]
    assert [x["agent"] for x in gpu] == ["ivar", "old", "rasmus", "alva", "tilda"]    # the starve cap puts "old" first
    assert gpu[0]["end"] == iso(10) and gpu[1]["start"] == iso(10) and gpu[1]["end"] == iso(50)
    assert gpu[3]["start"] == iso(60) and gpu[3]["end"] is None                       # no estimate: end unknown
    assert gpu[4]["start"] is None and gpu[4]["end"] is None                          # after an unknown: start unknown
    uw = [x for x in f["items"] if x["resource"] == "unity-work"][0]
    assert uw["over_min"] == 15 and uw["end"] == iso(0)                               # overrunning: ends no earlier than now
    after = [x for x in f["items"] if x["resource"] == "unity-work"][1]
    assert after["start"] == iso(0) and after["earliest"] and not gpu[1]["earliest"]  # behind an overrun: earliest possible
    assert f["items"][f["next"]]["agent"] == "ivar"                                   # the overrun one has no known end


def test_branches_from_git_and_builds_folders(dash, monkeypatch):
    import subprocess
    def git(repo, *a, date="2026-12-12T10:00:00+00:00"):
        env = dict(os.environ, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        return subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, text=True, env=env).stdout.strip()
    game = dash["game"]
    git(game, "init", "-q", "-b", "main"); (game / "a.txt").write_text("1"); git(game, "add", "a.txt"); git(game, "commit", "-qm", "one")
    first = git(game, "rev-parse", "--short=7", "HEAD")
    (game / "Builds" / f"main-{first}").mkdir(); (game / "Builds" / f"main-{first}" / "Game.exe").write_bytes(b"MZ")
    (game / "a.txt").write_text("2"); git(game, "commit", "-qam", "two")                 # main moved past its build
    copies = dash["root"] / "copies"; copies.mkdir()
    c1, c2 = copies / "c1", copies / "c2"
    git(dash["root"], "clone", "-q", str(game), str(c1)); git(dash["root"], "clone", "-q", str(game), str(c2))
    git(c1, "checkout", "-qb", "x/5-thing"); (c1 / "b.txt").write_text("b"); git(c1, "add", "b.txt"); git(c1, "commit", "-qm", "work")
    bf = c1 / "Builds" / "try-1"; bf.mkdir(parents=True); (bf / "Try.exe").write_bytes(b"MZ")
    os.utime(bf / "Try.exe", (datetime(2026, 12, 12, 11, tzinfo=timezone.utc).timestamp(),) * 2)  # built 11:00
    (c1 / "b.txt").write_text("c"); git(c1, "commit", "-qam", "more", date="2026-12-12T12:00:00+00:00")    # head 12:00
    (copies / "notgit").mkdir()
    monkeypatch.setattr(jobs, "playtests", lambda sources=None: [{"task": 5, "build": {"exe": str(bf / "Try.exe")}}])
    d = jobs.branches(force=True)
    rows = {r["repo"]: r for r in d["rows"]}
    assert "game" not in rows                                   # pinned once, as main (Steven 2026-12-12)
    g = d["main"]
    assert g["is_main"] and g["branch"] == "main" and g["same_as_checkout"] and g["head_subject"] == "two"
    assert g["origin_ahead"] is None                           # no origin in this test repo: said, not guessed
    assert g["build"]["commit"] == first and g["build"]["stale"]
    assert "this build is 1 commit older than the branch head (built " in g["build"]["why"]
    r1 = rows["copies/c1"]
    assert r1["branch"] == "x/5-thing" and r1["ahead"] == 2 and r1["behind"] == 0 and not r1["merged"] and r1["task"] == "5"
    assert r1["build"]["commit"] == "" and r1["build"]["stale"] and r1["build"]["where"].replace("\\", "/") == "copies/c1/Builds/try-1"
    assert r1["ask_task"] == 5
    assert rows["copies/c2"]["build"] is None and rows["copies/c2"]["behind"] == 0 and rows["copies/c2"]["merged"] and rows["copies/c2"]["ask_task"] is None
    assert "notgit" in d["not_git"]


def test_decide_records_word_hides_item_and_undo_brings_it_back(dash):
    from kindling import replies as R
    (dash["root"] / "config").mkdir(exist_ok=True)
    (dash["root"] / "config/stevo-only.toml").write_text(
        '[[item]]\nid = "canary"\naction = "Approve the live canary run"\nwhy = "only Steven"\ncost = "agents wait"\n\n'
        '[[item]]\nid = "pick"\naction = "Pick the beach path: (a) keep the cliff stair (Recommended), (b) a ramp"\nwhy = "design"\ncost = "x"\n\n'
        '[[item]]\nid = "vague"\naction = "Think about the sky"\nwhy = "y"\ncost = "z"\n', encoding="utf-8")
    cards = {c["key"]: c for c in jobs.needs(view={})["cards"]}
    assert [o["label"] for o in cards["stevo-only|canary"]["options"]] == ["Approve", "Reject"]
    pick = [o["label"] for o in cards["stevo-only|pick"]["options"]]
    assert pick[0].startswith("(a) keep the cliff stair") and cards["stevo-only|pick"]["options"][0]["rec"] and pick[1] == "(b) a ramp"
    assert cards["stevo-only|vague"]["options"] == []                                     # no options written: none guessed
    with pytest.raises(ValueError, match="not one of"):
        jobs.decide("stevo-only|canary", "Maybe", view={})
    with pytest.raises(ValueError, match="write what you decide"):
        jobs.decide("stevo-only|vague", "Other", view={})
    out = jobs.decide("stevo-only|canary", "Approve", view={})
    rec = next(r for r in R.entries() if r["id"] == out["reply_id"])
    assert rec["kind"] == "decision" and rec["target"] == "coordinator" and rec["text"] == "Approve" and rec["decides"] == "stevo-only|canary"
    n = jobs.needs(view={})
    assert "stevo-only|canary" not in {c["key"] for c in n["cards"]}                     # left the queue at once
    d = n["decided"][0]
    assert d["choice"] == "Approve" and d["status"] == "open" and d["undo_left_s"] > 0
    with pytest.raises(ValueError, match="no longer open"):
        jobs.decide("stevo-only|canary", "Reject", view={})
    jobs.undo(out["reply_id"])
    assert "stevo-only|canary" in {c["key"] for c in jobs.needs(view={})["cards"]}       # undone: back in the queue
    o2 = jobs.decide("stevo-only|vague", "Other", "leave it until the sky freeze lifts", view={})
    R.mark(o2["reply_id"], "read", "coordinator")
    d2 = next(x for x in jobs.needs(view={})["decided"] if x["id"] == o2["reply_id"])
    assert d2["status"] == "read" and d2["read_by"] == "coordinator" and d2["undo_left_s"] == 0
    with pytest.raises(ValueError, match="too late"):
        jobs.undo(o2["reply_id"])


def test_completed_jobs_next_step_only_from_records(dash):
    def e(t, jid, ts, **p):
        return json.dumps({"type": t, "job_id": jid, "ts": ts, "step": "s." + jid, "payload": p})
    lines = [
        e("job.started", "ok1", "2026-12-12T10:00:00+00:00", title="build.player (build)", lane="build"),
        e("job.finished", "ok1", "2026-12-12T10:02:00+00:00", status="ok", lane="build"),
        e("job.finished", "bad1", "2026-12-12T10:03:00+00:00", status="error"),
        e("job.queued", "bad1b", "2026-12-12T10:04:00+00:00", retry_of="bad1"),
        e("job.finished", "blk1", "2026-12-12T10:05:00+00:00", status="blocked", blocked_reason="no profile"),
        e("job.finished", "dec1", "2026-12-12T10:06:00+00:00", status="error"),
        e("todo.opened", "dec1", "2026-12-12T10:06:01+00:00", todo_id="t-dec1"),
        e("job.finished", "mute", "2026-12-12T10:07:00+00:00", status="error"),
    ]
    dash["events"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    c = jobs.completed()
    got = {i["job"]: (i["next"]["tag"], i["took_s"]) for i in c["items"]}
    assert [i["job"] for i in c["items"]] == ["mute", "dec1", "blk1", "bad1", "ok1"]   # newest first
    assert got["ok1"] == ("done", 120) and got["bad1"][0] == "rerun" and got["blk1"][0] == "blocked"
    assert got["dec1"][0] == "decision" and got["mute"] == ("none", None)              # nothing recorded: not guessed
    assert "task 116" in c["lock_note"]


def test_lock_runs_history_and_past_bars_from_lock_events(dash):
    now = datetime.now(timezone.utc)
    def at(m): return (now - timedelta(minutes=m)).isoformat(timespec="seconds")
    def e(t, m, **p):
        return json.dumps({"type": "lock." + t, "ts": at(m), "stream": "locks", "payload": p})
    lines = [
        e("taken", 50, lock="gpu", by="ivar", why="timing pass for task 9001", since=at(50), waited_s=120),
        e("released", 40, lock="gpu", by="ivar", why="timing pass for task 9001", since=at(50), held_s=600, waited_s=120, exit_code=0),
        e("released", 30, lock="gpu", by="rasmus", why="path tracer build", since=at(35), held_s=300, exit_code=2),
        e("reaped", 20, lock="unity-work", by="alva", why="capture", since=at(28), reaped_by="tor", reason="holder process ended", held_s=480),
        e("gave_up", 15, lock="gpu", by="tilda", why="film", waited_s=900),
        e("release_failed", 10, lock="gpu", by="rasmus", why="play", since=at(12), error="PermissionError: [WinError 32]"),
        e("released", 5, lock="gaea", by="vera", why="erosion", since=at(9), held_s=240, exit_code=0),
    ]
    dash["events"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    c = jobs.completed()
    L = [i for i in c["items"] if i["kind"] == "lock"]
    assert [i["by"] for i in L] == ["vera", "rasmus", "alva", "rasmus", "ivar"]          # newest first; gave_up is not a run
    nx = {(i["by"], i["status"]): i["next"]["tag"] for i in L}
    assert nx[("vera", "ok")] == "done" and nx[("rasmus", "exit 2")] == "none"           # failed, nothing recorded: not guessed
    assert nx[("alva", "abandoned")] == "none" and nx[("rasmus", "release failed")] == "blocked"
    assert nx[("ivar", "ok")] == "done"                                                  # task 9001 is unknown: exit 0 reads done
    assert "from lock history" in c["lock_note"] and c["history"]["since"]
    h = {r["lock"]: r for r in c["history"]["rows"]}
    assert h["gpu"]["runs"] == 2 and h["gpu"]["held_med_s"] == 450 and h["gpu"]["wait_max_s"] == 900
    assert h["gpu"]["gave_up"] == 1 and h["gpu"]["release_failed"] == 1 and h["unity-work"]["reaped"] == 1
    past = jobs.forecast(view={"resources": []})["past"]
    assert {p["agent"] for p in past} == {"ivar", "rasmus", "alva", "vera"}
    assert next(p for p in past if p["agent"] == "alva")["outcome"] == "holder ended, lock reaped"


def test_no_lock_history_says_why(dash):
    dash["events"].write_text("", encoding="utf-8")
    c = jobs.completed()
    assert "coord/116-lock-log" in c["lock_note"] and c["history"]["since"] is None


def test_latest_playtest_per_checkout_from_records(tmp_path):
    repo = tmp_path / "copies" / "anim52"; other = tmp_path / "copies" / "vfx"
    b1 = repo / "Builds" / "r4" / "Gym.exe"; b2 = repo / "Builds" / "r5" / "Gym.exe"
    launches = [{"ts": "2026-12-12T07:00:00+00:00", "exe": str(b1), "task": "52", "result": "launched"},
                {"ts": "2026-12-12T08:00:00+00:00", "exe": str(b2), "task": "52", "result": "launched"}]
    scores = {"52": {"ts": "2026-12-12T08:30:00+00:00", "fun": 7, "look": 6, "note": "jump lands well", "played": "dashboard"},
              "91": {"ts": "2026-12-12T09:00:00+00:00", "fun": 4, "look": 5, "note": "", "played": "elsewhere"}}
    t = jobs._latest_playtest(repo, "52", launches, scores, str(b2.parent))
    assert t["build"] == "r5" and t["newest"] is True and t["score"]["fun"] == 7
    old = dict(scores, **{"52": dict(scores["52"], ts="2026-12-12T07:30:00+00:00")})   # scored before the latest Play
    assert jobs._latest_playtest(repo, "52", launches, old, str(b2.parent))["score"] is None
    assert jobs._latest_playtest(repo, "52", launches[:1], {}, str(b2.parent))["newest"] is False
    e = jobs._latest_playtest(other, "91", launches, scores, None)                      # no launch: a score played elsewhere
    assert e["how"] == "scored, played elsewhere" and e["build"] == ""
    assert jobs._latest_playtest(other, "", launches, scores, None) is None              # nothing recorded: never playtested


def test_pending_work_states_from_records_only(dash, monkeypatch):
    tasks = [{"n": 1, "title": "A", "status": "ready", "k": "ready", "owner": "Ivar"},
             {"n": 2, "title": "B", "status": "awaiting acceptance", "k": "review", "owner": "Alva"},
             {"n": 3, "title": "C", "status": "in progress", "k": "ready", "owner": "Rasmus"},
             {"n": 4, "title": "D", "status": "ready", "k": "ready", "owner": ""},
             {"n": 5, "title": "E", "status": "parked", "k": "parked", "owner": ""},
             {"n": 6, "title": "F", "status": "blocked on the Gaea licence", "k": "blocked", "owner": ""},
             {"n": 7, "title": "G", "status": "something odd", "k": "other", "owner": ""},
             {"n": 8, "title": "H", "status": "done", "k": "done", "owner": ""}]
    bodies = {1: "- Estimate (coordinator, 2026-12-11): 1-2 h agent, bench none. Basis: x.",
              4: "- Depends on: task 1 in the repo.\n- Next: tonight's gate repeat, est 25 min (run-gate.sh).",
              3: "- Waits on Steven: nothing."}
    from server import queue_state as QS                  # the one state, as parse_queue gives it (Tor round 1, 0a37892)
    open_ids = {t["n"] for t in tasks if t["k"] != "done"}
    for t in tasks:
        if t["k"] in ("ready", "blocked"):
            t["k"], t["why"] = QS.state(t["status"], bodies.get(t["n"], ""), open_ids, t["n"])
    monkeypatch.setattr(jobs, "queue", lambda sources: ("", tasks, bodies))
    now = datetime.now(timezone.utc).astimezone().replace(hour=12, minute=0).astimezone(timezone.utc)
    p = jobs.pending(view={"resources": [], "lanes": []}, now=now, needs_cards=[{"action": "Pick a sky", "task": None, "source": "x"}])
    st = {(x["task"], x["state"]) for x in p["items"]}
    assert (1, "ready") in st and (3, "running") in st
    assert not any(x["state"] == "waiting_steven" for x in p["items"])          # on Decisions only (Steven 2026-12-12)
    assert p["on_decisions"] == 2 and "waiting_steven" not in p["counts"] and "waiting_steven" not in p["order"]
    assert (4, "waiting_other") in st and (5, "parked") in st and (6, "blocked") in st and (7, "unknown") in st
    assert not any(x["task"] == 8 for x in p["items"])
    one = next(x for x in p["items"] if x["task"] == 1)
    assert one["estimate"].startswith("1-2 h agent") and "Basis" not in one["estimate"]
    sch = [x for x in p["items"] if x["state"] == "scheduled"]
    assert len(sch) == 1 and sch[0]["task"] == 4 and sch[0]["est_min"] == 25 and sch[0]["start"]
    order = [x["state"] for x in p["items"]]
    assert order.index("running") < order.index("ready") < order.index("scheduled") < order.index("blocked")


def test_session_jobs_run_in_lanes_then_show_with_next_step(dash):
    now = datetime.now(timezone.utc)
    def at(m): return (now - timedelta(minutes=m)).isoformat(timespec="seconds")
    def e(t, jid, m, **p):
        return json.dumps({"type": t, "job_id": jid, "ts": at(m), "stream": "session", "payload": dict(p, session=True)})
    dash["events"].write_text("\n".join([
        e("job.started", "s-a", 30, title="remove nine dead-end worktrees", by="coordinator", task="93", est_min=45),
        e("job.started", "s-b", 20, title="audit the queue", by="coordinator"),
        e("job.finished", "s-b", 5, status="error", result="failed", next="re-run after the merge", by="coordinator"),
        e("job.started", "s-c", 15, title="report build", by="tor"),
        e("job.finished", "s-c", 10, status="ok", by="tor"),
    ]) + "\n", encoding="utf-8")
    run = [i for i in jobs.forecast(view={"resources": []})["items"] if i.get("session")]
    assert len(run) == 1 and run[0]["agent"] == "coordinator" and run[0]["resource"] == "no lock" and run[0]["est_min"] == 45
    pend = [x for x in jobs.pending(view={"resources": [], "lanes": []})["items"] if x["source"] == "tools/job.py"]
    assert len(pend) == 1 and pend[0]["state"] == "running" and pend[0]["task"] == 93
    done = {i["job"]: i for i in jobs.completed()["items"] if i["kind"] == "session"}
    assert done["s-b"]["status"] == "failed" and done["s-b"]["next"]["text"] == "next: re-run after the merge"
    assert done["s-c"]["next"]["tag"] == "done" and done["s-c"]["by"] == "tor" and done["s-c"]["resource"].startswith("no lock")



def test_controls_table_comes_from_main_first_then_the_task_branch_read_only(dash, srv, monkeypatch):
    # Steven 2026-12-22, playtesting with a controller: every Play card links the controls table, read from git
    import subprocess
    def git(*a):
        return subprocess.run(["git", "-C", str(game), "-c", "safe.directory=*", "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, text=True).stdout.strip()
    game = dash["game"]
    monkeypatch.setattr(jobs.dashactions, "GAME_ROOT", game)
    fresh = jobs._CTRL_CACHE.clear                                                     # the 60 s cache, between steps
    fresh()
    git("init", "-q", "-b", "main"); (game / "a.txt").write_text("1"); git("add", "a.txt"); git("commit", "-qm", "one")
    assert jobs.controls_doc()["missing"].startswith("Production/Design/controls.md is on none of")
    assert "Controls: not written yet" in app.controls_page()
    git("checkout", "-qb", "task/controls-gamepad")
    doc = game / "Production/Design/controls.md"; doc.parent.mkdir(parents=True)
    doc.write_text("| Jump | Space | A <b> |\n"); git("add", "."); git("commit", "-qm", "controls")
    git("checkout", "-q", "main"); assert not doc.exists()                            # not in main's checkout
    assert "missing" in jobs.controls_doc()                                           # cached for 60 s...
    fresh()
    c = jobs.controls_doc()                                                            # ...then read again
    assert c["ref"] == "task/controls-gamepad" and c["commit"] == git("rev-parse", "--short", "task/controls-gamepad")
    base, _ = srv
    with urllib.request.urlopen(base + "/doc/controls") as r:
        page = r.read().decode()
    assert "from game task/controls-gamepad" in page and "(not on main yet)" in page and "A &lt;b&gt;" in page
    assert app.jobs_payload()["controls"]["ref"] == "task/controls-gamepad"
    git("merge", "-q", "--ff-only", "task/controls-gamepad")                          # merged: main wins
    fresh()
    assert jobs.controls_doc()["ref"] == "main" and "(not on main yet)" not in app.controls_page()
    assert git("status", "--porcelain") == "" and git("branch", "--show-current") == "main"   # nothing written or checked out
    def boom(*a, **k):
        raise TimeoutError("git hung")
    monkeypatch.setattr(jobs, "_git", boom); fresh()                                   # git broken: said, not "not written"
    assert app._controls()["missing"].startswith("unreadable: TimeoutError")


def test_play_main_offers_only_mains_newest_playtest_build(dash, monkeypatch):
    import subprocess
    def git(repo, *a):
        return subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false", *a], check=True, capture_output=True, text=True).stdout.strip()
    game = dash["game"]
    git(game, "init", "-q", "-b", "main"); (game / "a.txt").write_text("1"); git(game, "add", "a.txt"); git(game, "commit", "-qm", "one")
    old = git(game, "rev-parse", "--short=7", "HEAD")
    (game / "a.txt").write_text("2"); git(game, "commit", "-qam", "two")
    head = git(game, "rev-parse", "--short=7", "HEAD")
    monkeypatch.setattr(jobs.dashactions, "GAME_ROOT", game)
    d = game / "Builds" / f"main-{old}-playtest"; d.mkdir(parents=True); (d / "Game.exe").write_bytes(b"MZ")
    m = jobs.main_play()
    assert m["build"]["commit"] == old and not m["build"]["current"]
    assert m["build"]["why"].startswith(f"this build is 1 commit older than main (built ") and m["build"]["why"].endswith(f"from {old})")
    assert m["missing"] == "No current main build: ask the coordinator" and m["building"] == "" and m["latest"] is None
    assert jobs.locks.acquire("unity-work", "coordinator", f"main playtest build main-{head}-playtest", pid=os.getpid())[0]
    m2 = jobs.main_play()
    assert m2["missing"] == "A fresh main build is being made" and m2["building"].startswith("coordinator: main playtest build")
    jobs.locks.release("unity-work", "coordinator")
    ready = [x for x in jobs.pending(view={"resources": [], "lanes": []})["items"] if x["owner"] == "coordinator" and "main playtest build" in x["what"]]
    assert len(ready) == 1 and ready[0]["state"] == "ready"
    import time as _t; _t.sleep(0.05)
    d2 = game / "Builds" / f"main-{head}-playtest"; d2.mkdir(); (d2 / "Game.exe").write_bytes(b"MZ")
    m = jobs.main_play()
    assert m["build"]["current"] and m["missing"] == "" and m["older"][0]["folder_name"] == f"main-{old}-playtest"
    calls = []
    monkeypatch.setattr(jobs.dashactions, "launch_checked", lambda task, exe, dry, confirm_lane=False, clicked_at=None, args=None: calls.append((task, exe, tuple(args or ()))) or {"result": "dry run"})
    with pytest.raises(PermissionError):
        jobs.playtest("main", str(d / "Game.exe"), True)                      # never the older build
    jobs.playtest("main", str(d2 / "Game.exe"), True)
    assert calls == [("main", str(d2 / "Game.exe"), ())]
    with pytest.raises(PermissionError):
        jobs.playtest("main", str(d2 / "Game.exe"), True, args=["-notOffered"])   # flags only when an item offers them
    from kindling import judgeq
    judgeq.ready("main-flag", "main with a flag", "Tor", "PASS", play=str(d2 / "Game.exe") + " -kindlingWaterFftEveryFrame", path=dash["events"])
    jobs.playtest("main", str(d2 / "Game.exe"), True, args=["-kindlingWaterFftEveryFrame"])
    assert calls[-1] == ("main", str(d2 / "Game.exe"), ("-kindlingWaterFftEveryFrame",))
    pb = next(x for x in jobs.to_judge()["items"] if x["id"] == "main-flag")["play_build"]
    assert pb["args"] == ["-kindlingWaterFftEveryFrame"]
    info = jobs.main_task_info()
    assert [b["exe"] for b in info["builds"]] == [str(d2 / "Game.exe")]
    with pytest.raises(ValueError):
        jobs.score("main", 7, 6, "fine")                                      # no Play of main logged yet
    dash["events"].write_text(json.dumps({"type": "dashboard.action", "ts": datetime.now(timezone.utc).isoformat(), "stream": "dashboard",
                                          "payload": {"action": "playtest", "task": "main", "exe": str(d2 / "Game.exe"), "result": "launched"}}) + "\n", encoding="utf-8")
    sc = jobs.score("main", 7, 6, "fine")
    assert sc["task"] == "main" and sc["commit"] == head
    lt = jobs.main_play()["latest"]
    assert lt["build"] == f"main-{head}-playtest" and lt["score"]["fun"] == 7
    row = next(x for x in jobs.history()["items"] if x["id"] == "score:" + sc["event_id"])   # Undo, as for task scores
    assert row["undo_left_s"] > 0
    jobs.undo(row["id"])
    assert not jobs.main_play()["latest"].get("score") and not any(x["id"] == row["id"] for x in jobs.history()["items"])
    sc = jobs.score("main", 7, 6, "fine")


def test_timeline_keeps_history_points(dash, monkeypatch):
    now = datetime.now(timezone.utc)
    ev = [{"type": "acceptance", "ts": (now - timedelta(days=2)).isoformat(), "payload": {"task": "49", "verdict": "accepted"}},
          {"type": "dashboard.action", "ts": (now - timedelta(days=1)).isoformat(), "payload": {"action": "playtest", "task": "52", "exe": "x/b/G.exe", "result": "refused"}},
          {"type": "dashboard.action", "ts": (now - timedelta(days=9)).isoformat(), "payload": {"action": "decide", "decides": "old", "choice": "a"}}]
    dash["events"].write_text("\n".join(json.dumps(e) for e in ev) + "\n", encoding="utf-8")
    f = jobs.forecast(view={"resources": []})
    pts = [p for p in f["points"] if p["lane"] == "Steven"]
    assert f["past_hours"] == 168 and len(pts) == 1 and pts[0]["kind"] == "decision"   # refused Play and 9-day-old point left out


def test_to_judge_lists_judge_passed_work_and_takes_steven_answer(dash, tmp_path):
    from kindling import judgeq
    import time as _t
    clip = tmp_path / "cap" / "1-jump.mp4"; clip.parent.mkdir(); clip.write_bytes(b"\x00" * 1000)
    sheet = tmp_path / "cap" / "b1_sheet.jpg"; sheet.write_bytes(b"\xff\xd8")
    judgeq.ready("b1-jump", "Batch 1 jump reel", "Albin", "PASS", task="120", score="stand 6", commit="9140017a",
                 media=[str(clip), str(sheet)], look_for=["one arc into the apex"], steven_said="Needs changes", path=dash["events"])
    judgeq.with_judge("water-flicker", "Water flicker package", "Tor", note="re-measure tomorrow", path=dash["events"])
    judgeq.ready("gone", "Withdrawn thing", "Tor", "PASS", media=[str(clip)], path=dash["events"])
    judgeq.withdraw("gone", path=dash["events"])
    with pytest.raises(ValueError):
        judgeq.ready("bad", "x", "Albin", "PASS", media=[str(tmp_path / "nope.mp4")], path=dash["events"])
    t = jobs.to_judge()
    assert [x["id"] for x in t["items"]] == ["b1-jump"] and t["count"] == 1
    it = t["items"][0]
    assert it["steven_said"] == "Needs changes" and it["options"] == ["Pass", "Needs changes"]
    assert [(m["kind"], m["sheet"]) for m in it["media"]] == [("video", False), ("image", True)]
    assert [w["id"] for w in t["with_judge"]] == ["water-flicker"]
    assert jobs.judge_media_file("b1-jump", 0) == clip
    for bad in (("b1-jump", 5), ("water-flicker", 0), ("gone", 0)):
        with pytest.raises(PermissionError):
            jobs.judge_media_file(*bad)
    with pytest.raises(ValueError):
        jobs.judge_answer("b1-jump", "Needs changes", "")          # notes are needed
    with pytest.raises(ValueError):
        jobs.judge_answer("water-flicker", "Pass")                 # still with its judge: no buttons, no answer
    out = jobs.judge_answer("b1-jump", "Needs changes", "elbow flick still there on the walk take-off")
    rec = next(r for r in replies.entries() if r["id"] == out["reply_id"])
    assert rec["decides"] == "judge:b1-jump" and rec["target"] == "coordinator" and rec["kind"] == "decision"
    assert "Albin PASS" in rec["ask"] and "9140017a" in rec["ask"]
    t = jobs.to_judge()
    assert t["items"] == [] and t["answered"][0]["choice"] == "Needs changes"
    _t.sleep(1.1)                                                  # the judge passes a new round: back on the list
    judgeq.ready("b1-jump", "Batch 1 jump reel, round 3", "Albin", "PASS", media=[str(clip)], path=dash["events"])
    assert [x["what"] for x in jobs.to_judge()["items"]] == ["Batch 1 jump reel, round 3"]


def test_unblock_groups_everything_waiting_on_steven_by_task(dash):
    from kindling import judgeq
    root = dash["root"]
    (root / "handover/queue/tasks/7.md").write_text("### 7. Later thing\n- Status: ready, waiting on task 5\n- Claude Code notes:\n", encoding="utf-8")
    (root / "handover/queue/order.txt").write_text("5\n6\n7\n", encoding="utf-8")
    judgeq.ask("del-batch", "Delete these 2 scratch folders (1.4 GB)?", ["Yes, delete both", "Keep them"], "delete",
               unblocks="1.4 GB back on D:", source="reports/evening.md", path=dash["events"])
    judgeq.ask("t5-merge", "Merge task 5's branch?", ["Merge now", "Wait"], "merge", task="5",
               unblocks="task 7 can start", path=dash["events"])
    judgeq.ask("gone", "Old question?", ["a", "b"], "other", path=dash["events"])
    judgeq.withdraw_ask("gone", path=dash["events"])
    with pytest.raises(ValueError):
        judgeq.ask("one", "Only one option?", ["a"], "decision", path=dash["events"])
    u = jobs.unblock()
    by = {g["task"]: g for g in u["groups"]}
    assert by[None]["items"][0]["id"] == "ask:del-batch" and by[None]["items"][0]["options"][0] == {"label": "Yes, delete both", "rec": True}
    assert by[5]["downstream"] == [7] and by[5]["items"][0]["unblocks"] == "task 7 can start"
    assert [i["kind"] for i in by[6]["items"]] == ["accept"] and by[6]["items"][0]["answer"]["via"] == "decide"
    assert u["groups"][0]["task"] is None and u["groups"][1]["task"] == 5            # not tied to a task, then most blocking
    assert [c["task"] for c in u["clear"]] == [7] and u["count"] == 3
    with pytest.raises(ValueError):
        jobs.ask_answer("del-batch", "Other", "")                                     # Other needs notes
    with pytest.raises(ValueError):
        jobs.ask_answer("del-batch", "Maybe")
    out = jobs.ask_answer("t5-merge", "Merge now", "after the smoke")
    rec = next(r for r in replies.entries() if r["id"] == out["reply_id"])
    assert rec["decides"] == "ask:t5-merge" and rec["text"] == "Merge now: after the smoke" and rec["target"] == "coordinator"
    u = jobs.unblock()
    assert 5 not in {g["task"] for g in u["groups"]} and 5 in {c["task"] for c in u["clear"]}
    assert jobs.to_judge()["answered"][0]["choice"] == "Merge now"


def test_session_cards_only_for_real_questions_never_the_coordinator(dash, monkeypatch):
    monkeypatch.setenv("KINDLING_SHARED_NOTES", str(dash["root"] / "local_coord123"))
    def s(name, needs, host="local_x", summary=""):
        return {"name": name, "needs": needs, "attention": "needs_you", "host_id": host, "summary": summary, "status_since": "2026-12-13T10:00:00+00:00"}
    view = {"sessions": [s("Rig: zero allocation", "ready for your review", summary="pick24-gym building"),
                         s("Kindling engine (fork)", "decide whether to merge 107", host="local_coord123"),
                         s("Worldfix task 114", "Confirm which branch to prepare for part B", summary="part B ready on w/114"),
                         s("VFX sheets", "pick direction (a) soft glow, (b) pin-point core")], "resources": [], "lanes": []}
    n = jobs.needs(view=view)
    sess = [c for c in n["cards"] if c["kind"] == "session"]
    assert sorted(c["session"] for c in sess) == ["VFX sheets", "Worldfix task 114"]
    assert [x["name"] for x in n["idle_sessions"]] == ["Rig: zero allocation"]
    w = next(c for c in sess if c["session"] == "Worldfix task 114")
    assert w["task"] == 114 and w["context"]["done"] == "part B ready on w/114" and w["context"]["unblocks"].startswith("the session is idle")
    v = next(c for c in sess if c["session"] == "VFX sheets")
    assert [o["label"] for o in v["options"]][:2] == ["(a) soft glow", "(b) pin-point core"]
    acc = next(c for c in n["cards"] if c["kind"] == "accept")
    assert acc["context"]["task"] == 6 and acc["context"]["task_title"] == "Built thing"


def test_a_session_ask_about_a_to_judge_item_folds_into_it_and_its_verdict_answers_both(dash, monkeypatch):
    # Steven 2026-12-22 17:02: "this "To judge" feels like it's doubling up on something": Alva's session card "Steven
    # to confirm the seed picks on the To judge page" stood beside the item kimodo-relaxstart1-picks.
    from kindling import judgeq
    import time as _t
    monkeypatch.setenv("KINDLING_SHARED_NOTES", str(dash["root"] / "local_coord123"))
    def s(name, needs, since=None):
        return {"name": name, "needs": needs, "attention": "needs_you", "host_id": "local_x", "summary": "", "status_since": since}
    png = dash["root"] / "grid.png"; png.write_bytes(b"\x89PNG\r\n")
    judgeq.ready("relax-picks", "Kimodo relaxed start", "Albin", "Both picks pass at 6", by="Albin", media=[str(png)],
                 title="Relaxed jog start turning 90: Albin's seed picks",                 # as the real item
                 unblocks="Alva retargets the picks; then gate 1", path=dash["events"])
    judgeq.ready("other-item", "Water foam", "Astrid", "PASS", task="101", by="Rasmus", media=[str(png)], path=dash["events"])
    _t.sleep(0.05)
    since = datetime.now(timezone.utc).isoformat()                                    # the sessions ask after the listing
    _t.sleep(1.1)                                                                      # replies are stamped to the second
    s = (lambda f: (lambda name, needs, since=since: f(name, needs, since)))(s)
    view = {"sessions": [s("Alva: key hero clips", "Steven to confirm the seed picks on the To judge page (before ~17:15)"),
                         s("Ivar: matcher", "confirm other-item before the gate run"),             # names the id
                         s("VFX sheets", "pick direction (a) soft glow, (b) pin-point core")],      # not about To judge
            "resources": [], "lanes": [], "at": None}
    monkeypatch.setattr(app.lockview, "payload", lambda: view)
    d = app.jobs_payload()
    sess = sorted(c["session"] for c in d["needs"]["cards"] if c["kind"] == "session")
    assert sess == ["VFX sheets"] and d["needs"]["count"] == len(d["needs"]["cards"])
    items = {x["id"]: x for x in d["to_judge"]["items"]}
    assert [z["name"] for z in items["relax-picks"]["sessions"]] == ["Alva: key hero clips"]
    assert [z["name"] for z in items["other-item"]["sessions"]] == ["Ivar: matcher"]
    ub = [i["id"] for g in d["unblock"]["groups"] for i in g["items"]]
    assert ub.count("judge:relax-picks") == 1 and not any("Alva" in i for i in ub)    # Now and the badge count it once
    jobs.judge_answer("relax-picks", "Pass", "")                                       # his verdict answers both
    d = app.jobs_payload()
    assert "relax-picks" not in [x["id"] for x in d["to_judge"]["items"]]
    assert "Alva: key hero clips" not in [c["session"] for c in d["needs"]["cards"] if c["kind"] == "session"]
    later = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()          # the session asks again later
    view["sessions"][0] = s("Alva: key hero clips", "Steven to confirm the new picks on the To judge page", since=later)
    d = app.jobs_payload()
    assert "Alva: key hero clips" in [c["session"] for c in d["needs"]["cards"] if c["kind"] == "session"]


def test_a_session_ask_is_never_hidden_by_a_loose_match(dash, monkeypatch):
    # Tor round 1 on 794d330 (fail closed: a duplicate beats a hidden question): a verdict on another item tied to the
    # same owner, a missing time, or "to judge" as a verb never hides a session's ask.
    from kindling import judgeq
    monkeypatch.setenv("KINDLING_SHARED_NOTES", str(dash["root"] / "local_coord123"))
    png = dash["root"] / "grid.png"; png.write_bytes(b"\x89PNG\r\n")
    judgeq.ready("relax-picks", "Kimodo relaxed start", "Albin", "Both picks pass at 6", by="Albin", media=[str(png)],
                 title="Relaxed start: Albin's seed picks", unblocks="Alva retargets the picks", path=dash["events"])
    import time as _t
    _t.sleep(0.05)
    before = datetime.now(timezone.utc).isoformat()                                   # asked after the listing...
    _t.sleep(1.1)
    jobs.judge_answer("relax-picks", "Pass", "")                                       # ...then his verdict on that item
    after = (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat()
    def s(name, needs, since):
        return {"name": name, "needs": needs, "attention": "needs_you", "host_id": "local_x", "summary": "", "status_since": since}
    view = {"sessions": [s("Alva: key hero clips", "pick the jump direction (a) or (b) on the To judge page", before),  # other words
                         s("Alva 2: rig", "confirm the seed picks on the To judge page", None),                  # no time
                         s("Ivar: matcher", "waiting for Albin to judge gate 1, then pick seed 3 or 7", before)],  # the verb
            "resources": [], "lanes": [], "at": None}
    monkeypatch.setattr(app.lockview, "payload", lambda: view)
    d = app.jobs_payload()
    shown = sorted(c["session"] for c in d["needs"]["cards"] if c["kind"] == "session")
    assert shown == ["Alva 2: rig", "Alva: key hero clips", "Ivar: matcher"]
    assert not any(x["name"] == "session asks answered by To judge verdicts" for x in d["needs"]["sources"])
    view["sessions"] = [s("Alva: key hero clips", "Steven to confirm the seed picks on the To judge page", before)]
    d = app.jobs_payload()                                                             # the same words: answered, and said
    assert not [c for c in d["needs"]["cards"] if c["kind"] == "session"]
    src = next(x for x in d["needs"]["sources"] if x["name"] == "session asks answered by To judge verdicts")
    assert "relax-picks" in src["reason"]
    view["sessions"] = [s("Alva: key hero clips", "Steven to confirm the seed picks on the To judge page", after)]
    d = app.jobs_payload()                                                             # asked again after the verdict
    assert [c["session"] for c in d["needs"]["cards"] if c["kind"] == "session"] == ["Alva: key hero clips"]


def _mono_build(folder: Path, t: float) -> Path:
    """A Mono player layout: the stub exe, and the files a rebuild rewrites, all stamped t."""
    exe = folder / "Game.exe"
    (folder / "Game_Data" / "Managed").mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"MZ")
    for f, b in ((folder / "Game_Data" / "Managed" / "Assembly-CSharp.dll", b"code-1"), (folder / "Game_Data" / "globalgamemanagers", b"gm"),
                 (folder / "Game_Data" / "level0", b"scene-1"), (folder / "Game_Data" / "sharedassets0.assets", b"assets-1")):
        f.write_bytes(b)
        os.utime(f, (t, t))
    os.utime(exe, (t, t))
    return exe


def _rebuild(exe: Path, t: float, code: bytes = b"code-2") -> None:
    """A code rebuild in place, as Unity's incremental build does it: the game code rewritten; the stub exe, the
    scenes and the settings left as they were (the real 2026-12-23 T110 rebuild)."""
    f = exe.with_name("Game_Data") / "Managed" / "Assembly-CSharp.dll"
    f.write_bytes(code)
    os.utime(f, (t, t))


def test_a_play_and_a_score_count_only_for_the_build_now_in_the_folder(dash, monkeypatch):
    # 2026-12-23: t110-fresh-wants-playtest was rebuilt in place; a Play and a score of the old build counted for the new
    from kindling import judgeq
    t0 = datetime.now(timezone.utc).timestamp() - 3600
    exe = _mono_build(dash["game"] / "Builds" / "t9-fresh-playtest", t0)
    judgeq.ready("fresh", "Fresh build", "Tor", "PASS", play=str(exe), path=dash["events"])
    n = {"i": 0}
    def launch(task, exe, dry_run, **k):                     # as the engine launches: playtest_run logs playtest.launched
        n["i"] += 1
        rid = f"pt-{n['i']}"
        events.emit("playtest.launched", path=dash["events"], game="kindling", project="locks", stream="playtest",
                    payload={"exe": exe, "task": task, "run_id": rid})
        return {"task": task, "exe": exe, "dry_run": False, "run_id": rid, "result": "launched"}
    monkeypatch.setattr(jobs.dashactions, "launch_checked", launch)
    # a normal Play: logged with its build id, and it counts for that build
    jobs.playtest("", str(exe), False)
    pb = [e for e in _events(dash["events"]) if e["type"] == "playtest.build"]
    assert len(pb) == 1 and pb[0]["payload"]["build_id"] == jobs.build_id(exe) and pb[0]["payload"]["run_id"] == "pt-1"
    assert jobs._played("", str(exe))
    # rebuilt into the same folder: the stub exe is unchanged, the id is not, and the old Play no longer counts
    before = jobs.build_id(exe)
    _rebuild(exe, t0 + 60)
    assert jobs.build_id(exe) != before and exe.stat().st_mtime == t0
    assert not jobs._played("", str(exe))
    with pytest.raises(ValueError, match="no playthrough"):
        jobs.judge_answer("fresh", "Pass", "", fun=7, look=6)
    jobs.playtest("", str(exe), False)                                                 # play the new build: counts
    assert jobs._played("", str(exe))
    v = jobs.judge_answer("fresh", "Pass", "", fun=7, look=6)
    assert v["score"]["build_id"] == jobs.build_id(exe)
    scores = jobs._task_scores(jobs._read_events([]))
    assert jobs._exe_score(scores, str(exe))                                           # the score is of this build...
    _rebuild(exe, t0 + 120, b"code-3")
    assert jobs._exe_score(scores, str(exe)) is None                                   # ...not of the next one
    judgeq.ready("fresh-2", "Fresh build, round 2", "Tor", "PASS", play=str(exe), path=dash["events"])  # listed again
    jobs.playtest("", str(exe), False)
    assert jobs._played("", str(exe))
    lv = exe.with_name("Game_Data") / "level0"                                         # a scene-only rebuild: only
    lv.write_bytes(b"scene-2"); os.utime(lv, (t0 + 180, t0 + 180))                     # level0 changes, not the code
    assert not jobs._played("", str(exe))


def test_old_plays_and_scores_without_a_build_id_still_count_by_time(dash):
    # entries from before build ids (and Plays launched outside the dashboard) have none: they count when they are no
    # older than the build's files, so an unchanged build keeps its old Play and score, and a rebuild does not
    now = datetime.now(timezone.utc)
    exe = _mono_build(dash["game"] / "Builds" / "t8-old-playtest", (now - timedelta(hours=2)).timestamp())
    with dash["events"].open("a", encoding="utf-8") as f:
        for typ, p in (("playtest.launched", {"exe": str(exe), "task": "8", "run_id": "pt-old"}),
                       ("score", {"exe": str(exe), "task": "8", "fun": 6, "look": 6})):
            f.write(json.dumps({"type": typ, "ts": (now - timedelta(hours=1)).isoformat(), "event_id": typ, "payload": p}) + "\n")
    scores = jobs._task_scores(jobs._read_events([]))
    assert jobs._played("8", str(exe)) and jobs._exe_score(scores, str(exe))           # unchanged since: both count
    assert jobs._played("8")                                                           # no exe: the task-wide rule
    assert jobs._task_score(scores, "8", str(exe))                                     # the task's score, this build
    _rebuild(exe, (now - timedelta(minutes=30)).timestamp())                           # rebuilt after them
    assert not jobs._played("8", str(exe)) and jobs._exe_score(scores, str(exe)) is None
    assert jobs._task_score(scores, "8", str(exe)) is None                             # not for the rebuilt build
    assert jobs._task_score(scores, "8", str(dash["game"] / "Builds" / "other" / "Game.exe"))   # another path: task rule
    gone = dash["game"] / "Builds" / "deleted" / "Game.exe"                            # a build no longer on disk: as before
    assert jobs.build_id(gone) == "" and jobs._of_this_build("", now.isoformat(), gone)


def test_a_status_that_only_reports_a_wait_on_steven_makes_no_session_card(dash, monkeypatch):
    # 2026-12-23: "Commits 13bab48 and a0e3c04 wait for Steven's merge word" (a session's status) became a Session ask
    # while the coordinator was putting that merge to him in chat: he was asked twice
    monkeypatch.setenv("KINDLING_SHARED_NOTES", str(dash["root"] / "local_coord123"))
    def s(name, needs):
        return {"name": name, "needs": needs, "attention": "needs_you", "host_id": "local_x", "summary": "", "status_since": "2026-12-23T14:00:00+00:00"}
    view = {"sessions": [s("Task 107: Locks and Jobs view", "Commits 13bab48 and a0e3c04 wait for Steven's merge word"),
                         s("Rig", "Nothing is pushed; the merge waits on Steven via the coordinator"),
                         s("Water", "merge word for commits 7f1 and 9c2"),
                         s("Gate", "Waits on Steven: decide whether to merge 108"),               # still asks
                         s("Gym", "Waiting on you: merge 108 now or after the gate run?"),        # still asks
                         s("Alva", "Steven to confirm the seed picks on the To judge page"),      # a real ask
                         s("Spend", "Waiting on Steven to approve the spend"),                    # a wait, then an ask
                         s("Accept", "Held for you: accept T112"),
                         s("Lane", "pending your go-ahead to run the gate tonight"),
                         s("Film", "waiting for you to play the gym build and score it"),
                         s("Push", "merge word for 108, then I push")],                          # a report only
            "resources": [], "lanes": []}
    sess = sorted(c["session"] for c in jobs.needs(view=view)["cards"] if c["kind"] == "session")
    assert sess == ["Accept", "Alva", "Film", "Gate", "Gym", "Lane", "Spend"]


def test_a_to_judge_card_with_no_task_plays_scores_and_shows_in_history(dash):
    # 2026-12-23, Steven on the controls-gamepad card: Play said "not a task id: ''" (the card names no task)
    from server import app as appmod
    from kindling import judgeq
    exe = dash["game"] / "Builds/controls-gamepad-3c43c597-playtest/KindlingEpisode01.exe"
    exe.parent.mkdir(parents=True); exe.write_bytes(b"MZ")
    other = dash["game"] / "Builds/stray/Other.exe"; other.parent.mkdir(parents=True); other.write_bytes(b"MZ")
    judgeq.ready("controls-gamepad", "Gamepad controls", "Tor", "PASS", play=str(exe), look_for=["D-pad down shows H"],
                 path=dash["events"])
    info = appmod.task_info("", str(exe))
    assert [b["exe"] for b in info["builds"]] == [str(exe.resolve())] and info["look_for"] == ["D-pad down shows H"]
    r = jobs.playtest("", str(exe), True)
    assert r["task"] is None and "--task" not in r["command"]
    with pytest.raises(PermissionError):
        jobs.playtest("", str(other), True)                                              # never a stray exe
    with pytest.raises(ValueError, match="no playthrough"):
        jobs.judge_answer("controls-gamepad", "Pass", "", fun=7, look=6)                  # not played yet
    with dash["events"].open("a", encoding="utf-8") as f:                                # as playtest_run logs it
        f.write(json.dumps({"type": "playtest.launched", "ts": datetime.now(timezone.utc).isoformat(), "stream": "playtest",
                            "event_id": "pl-1", "payload": {"exe": str(exe), "task": None, "run_id": "pt-1"}}) + "\n")
    v = jobs.judge_answer("controls-gamepad", "Pass", "sticks feel good", fun=7, look=6)
    sc = v["score"]
    assert sc["task"] is None and sc["item"] == "controls-gamepad" and sc["fun"] == 7
    assert not any(x["id"] == "controls-gamepad" for x in jobs.to_judge()["items"])
    h = {x["id"]: x for x in jobs.history()["items"]}
    assert h[v["reply_id"]]["choice"] == "Pass" and h[sc["reply_id"]]["choice"] == "Scored 7 · 6"
    assert h[sc["reply_id"]]["what"] == "Gamepad controls" and h[v["reply_id"]]["undo_left_s"] > 0
    assert jobs._task_scores(jobs._read_events([])).get("exe:" + jobs._exe_key(str(exe)))
    jobs.undo(v["reply_id"])                                                            # the verdict's Undo takes both
    assert not jobs._task_scores(jobs._read_events([])).get("exe:" + jobs._exe_key(str(exe)))
    assert any(x["id"] == "controls-gamepad" for x in jobs.to_judge()["items"])


def test_a_to_judge_item_offers_its_build_without_a_queue_ask(dash):
    # 2026-12-13, Steven on t114: "this one does not have a build to play" (the item named a build; the queue had no ask)
    from server import app as appmod
    from kindling import judgeq
    exe = str((dash["game"] / "Builds/demo-1/Demo.exe").resolve())
    assert appmod.task_info("5")["builds"] == []
    with pytest.raises(PermissionError):
        jobs.playtest("5", exe, True)
    judgeq.ready("t5-play", "Demo build", "Tor", "not judged yet", task="5", play=exe + " -someFlag", look_for=["x"], path=dash["events"])
    judgeq.ready("t5-main", "Not named in 5's reports", "Tor", "x", task="5",
                 play=str(dash["game"] / "Builds/main-abc1234/Main.exe"), path=dash["events"])
    info = appmod.task_info("5")
    assert [(b["exe"], b["args"]) for b in info["builds"]] == [(exe, ["-someFlag"])] and info["play_note"] == ""
    r = jobs.playtest("5", exe, True, args=["-someFlag"])
    assert r["result"].startswith("dry run: would launch")
    with pytest.raises(PermissionError):
        jobs.playtest("5", str(dash["game"] / "Builds/main-abc1234/Main.exe"), True)   # only builds 5's reports name
    jobs.judge_answer("t5-play", "Needs changes", "not now")
    assert appmod.task_info("5")["builds"] == []                                        # answered: no longer offered


def test_play_paths_look_for_and_closed_tasks(dash):
    # 2026-12-14, Steven: t70 "This playtest does not have a build" (its play path used forward slashes); 110 and 100
    # "I need a checklist/look for list to be able to judge this playtest"; 100 was discarded yet offered Play.
    from server import app as appmod
    from kindling import judgeq
    exe = str((dash["game"] / "Builds/demo-1/Demo.exe").resolve())
    (dash["root"] / "reports/5-2026-12-11.md").write_text(
        "Player `Builds\\demo-1\\Demo.exe`, smoke: headless lap passed.\n\n- **Look for:**\n  1. Sand: no stamp.\n  2. Rock: pale.\n\nAfter.\n",
        encoding="utf-8")
    assert jobs.report_look_for(dash["root"] / "reports/5-2026-12-11.md") == ["Sand: no stamp.", "Rock: pale."]
    judgeq.ready("t5-fwd", "Demo", "Astrid", "PASS", task="5", play=exe.replace("\\", "/"), path=dash["events"])
    item = next(x for x in jobs.to_judge()["items"] if x["id"] == "t5-fwd")
    assert item["play_build"]["exe"] == exe                                   # the card's exe matches the offered build
    info = appmod.task_info("5")
    assert [b["exe"] for b in info["builds"]] == [exe]
    assert info["look_for"] == ["Sand: no stamp.", "Rock: pale."] and info["look_for_from"] == "reports/5-2026-12-11.md"
    judgeq.ready("t5-fwd", "Demo", "Astrid", "PASS", task="5", play=exe.replace("\\", "/"), look_for=["From the item"], path=dash["events"])
    info = appmod.task_info("5")
    assert info["look_for"] == ["From the item"] and info["look_for_from"] == "To judge item t5-fwd"
    assert jobs.playtest("5", exe.replace("\\", "/"), True)["result"].startswith("dry run")
    jobs.judge_answer("t5-fwd", "Needs changes", "again")                       # answered: its list still names the build's checks
    assert jobs.look_for("5", exe) == (["From the item"], "To judge item t5-fwd")
    q = dash["root"] / "handover/queue/tasks/5.md"
    q.write_text(q.read_text(encoding="utf-8").replace("- Status: ready", "- Status: done, closed: discarded"), encoding="utf-8")
    info = appmod.task_info("5")
    assert info["builds"] == [] and info["main_build"] is None and "closed" in info["play_note"]
    with pytest.raises(PermissionError):
        jobs.playtest("5", exe, True)


def test_open_tasks_board_groups_now_next_later_in_queue_order(tmp_path):
    # Steven 2026-12-14: "the queued list should be prioritized to now/next/later"
    import re as _re
    import subprocess
    from server import queue_state as QS
    q = ("# Kindling task queue\n\n## Steven's to-do\n\n## Tasks\n\n"
         "### 9. Later by default\n- Status: ready\n\n"
         "### 3. Next one\n- Priority: next (Steven)\n- Status: ready\n\n"
         "### 7. Now second\n- Priority: now\n- Status: awaiting Steven: playtest\n\n"
         "### 5. Now first\n- Priority: now\n- Status: ready\n\n"
         "### 4. Tagged later\n- Priority: later\n- Status: ready\n\n"
         "### 6. Parked\n- Priority: now\n- Status: parked: waiting\n\n"
         "### 8. Closed\n- Priority: now\n- Status: done, accepted\n")
    tasks, _ = QS.parse_queue(q)
    assert {t["n"]: t["prio"] for t in tasks} == {9: "", 3: "next", 7: "now", 5: "now", 4: "later", 6: "now", 8: "now"}
    site = tmp_path / "site"
    shutil.copytree(Path(__file__).resolve().parents[2], site, ignore=shutil.ignore_patterns(".git", "*.html", "__pycache__"))
    root = tmp_path / "kindling"; (root / "handover/queue").mkdir(parents=True); (root / "reports").mkdir()
    (root / "handover/queue/kindling-task-queue.md").write_text(q, encoding="utf-8")
    (root / "docs").mkdir(); shutil.copy(ENGINE / "docs/aaa-workflow-plan.md", root / "docs/aaa-workflow-plan.md")
    env = dict(os.environ, KINDLING_VIEW_ENGINE=str(ENGINE))
    py = [shutil.which("py"), "-3"] if shutil.which("py") else [sys.executable]   # the builder needs Python 3.12+
    subprocess.run(py + [str(site / "tools/build_dev_dashboard.py"), str(root)], check=True, env=env,
                   capture_output=True, text=True, cwd=str(site))
    h = (site / "dev-dashboard.html").read_text(encoding="utf-8")
    tb = h[h.index('<table class="t" id="tasks">'):]; tb = tb[:tb.index("</table>")]
    seq = [m.group(1) or "T" + m.group(2) for m in
           _re.finditer(r'<tr class="pgrp" data-prio="([a-z]+)">|<tr class="trow[^"]*" id="T(\d+)"', tb)]
    seq = seq[:seq.index("exp")] if "exp" in seq else seq                        # the plan doc's experiments follow
    assert seq == ["now", "T7", "T5", "next", "T3", "later", "T9", "T4", "parked", "T6"]   # queue order kept; T8 closed


def test_asked_once_answers_close_for_good_questions_wait_and_cards_show_his_last_answer(dash):
    # Steven 2026-12-14, 20:18 on os-protection: "I've already answered this, make sure we don't duplicate on questions
    # like these"; 20:22 on an Accept card for T86, closed on 13 Dec: "What am I accepting?" (plan:
    # reports/108-ask-dedupe-plan-2026-12-14.md in the engine).
    from datetime import timedelta
    from kindling import judgeq
    cfg = dash["root"] / "config/stevo-only.toml"
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text('[[item]]\nid = "osp"\naction = "Choose OS-level protection"\n\n'
                   '[[item]]\nid = "sky"\naction = "Sign off the sky"\n\n'
                   '[[item]]\nid = "canary"\naction = "Approve the live canary"\n', encoding="utf-8")
    keys = lambda n: {c["key"] for c in n["cards"]}
    jobs.decide("stevo-only|osp", "Other", "I won't make a separate account for agents", view={})
    later = datetime.now(timezone.utc) + timedelta(days=3)
    assert "stevo-only|osp" not in keys(jobs.needs(view={}, now=later))             # no 24 h window any more
    cfg.write_text(cfg.read_text(encoding="utf-8").replace('action = "Choose OS-level protection"',
                                                           'action = "Choose OS-level protection"\nre_ask = "signed approvals are ready"'),
                   encoding="utf-8")
    c = next(c for c in jobs.needs(view={})["cards"] if c["key"] == "stevo-only|osp")   # re-asked: back, saying why and what he said
    assert c["re_ask"] == "signed approvals are ready" and c["last_answer"]["text"] == "I won't make a separate account for agents"
    jobs.decide("stevo-only|osp", "Other", "signed approvals, then", view={})
    assert "stevo-only|osp" not in keys(jobs.needs(view={}))
    # Not yet: back on its date, with his earlier answer
    with pytest.raises(ValueError):
        jobs.decide("stevo-only|sky", "Not yet", view={}, until="2020-01-01")
    jobs.decide("stevo-only|sky", "Not yet", view={}, until=(date.today() + timedelta(days=2)).isoformat())
    assert "stevo-only|sky" not in keys(jobs.needs(view={}))
    c = next(c for c in jobs.needs(view={}, now=later)["cards"] if c["key"] == "stevo-only|sky")
    assert c["last_answer"]["choice"] == "Not yet"
    # a question waits on the coordinator, not on him; the coordinator's answer brings the card back with it
    q = jobs.decide("stevo-only|canary", "Question", "Expand on what this means.", view={})
    n = jobs.needs(view={})
    assert "stevo-only|canary" not in keys(n) and [w["key"] for w in n["waiting"]] == ["stevo-only|canary"]
    assert n["waiting"][0]["question"] == "Expand on what this means." and n["count"] == len(n["cards"])
    replies.mark(q["reply_id"], "answered", "coordinator", answer="one paid call end to end, under $0.05")
    c = next(c for c in jobs.needs(view={})["cards"] if c["key"] == "stevo-only|canary")
    assert c["last_answer"]["question"] and c["last_answer"]["coordinator"] == "one paid call end to end, under $0.05"
    assert jobs.unblock()["groups"][0]["items"][0]["last_answer"]["coordinator"].startswith("one paid call")
    # Accept: a closed task never asks; an answer closes; a send-back reopens once the task is done again
    t6 = dash["root"] / "handover/queue/tasks/6.md"
    q6 = jobs.decide("accept|task:6", "Question", "What am I accepting?", view={})
    assert "accept|task:6" not in keys(jobs.needs(view={})) and jobs.needs(view={})["waiting"][-1]["key"] == "accept|task:6"
    t6.write_text(t6.read_text(encoding="utf-8").replace("- Status: done, awaiting Steven's acceptance",
                                                         "- Status: done, closed (Steven 2026-12-13: use Kimodo)"), encoding="utf-8")
    assert not [c for c in jobs.needs(view={})["cards"] if str(c.get("task")) == "6"]
    assert not [w for w in jobs.needs(view={})["waiting"] if w["key"] == "accept|task:6"]          # closed: nothing at all
    t6.write_text(t6.read_text(encoding="utf-8").replace("- Status: done, closed (Steven 2026-12-13: use Kimodo)",
                                                         "- Status: done, awaiting Steven's acceptance"), encoding="utf-8")
    replies.mark(q6["reply_id"], "answered", "coordinator", answer="the walk and run clips")
    jobs.decide("accept|task:6", "Send back", "the reel is too short", view={})
    assert "accept|task:6" not in keys(jobs.needs(view={}))
    t6.write_text(t6.read_text(encoding="utf-8").replace("- Status: done, awaiting Steven's acceptance",
                                                         "- Status: done (2099-01-01, round 2: longer reel)"), encoding="utf-8")
    c = next(c for c in jobs.needs(view={})["cards"] if c["key"] == "accept|task:6")
    assert "sent it back" in c["re_ask"] and c["last_answer"]["text"] == "the reel is too short"
    # To judge and asks: a question waits; Pass closes as before
    clip = dash["root"] / "reports/5-2026-12-11/sub/a.png"
    judgeq.ready("rv", "Reel", "Albin", "PASS", task="5", media=[str(clip)], path=dash["events"])
    judgeq.ask("q1", "Merge it?", ["Yes", "No"], "merge", task="5", path=dash["events"])
    jobs.judge_answer("rv", "Question", "which take is new?")
    jobs.ask_answer("q1", "Question", "what does merging change?")
    u = jobs.unblock()
    assert {w["key"] for w in u["waiting"]} >= {"judge:rv", "ask:q1"} and "judge:rv" not in {i["id"] for g in u["groups"] for i in g["items"]}
    with pytest.raises(ValueError):
        jobs.judge_answer("rv", "Question", "")


def test_a_playtest_score_answers_the_play_and_to_judge_cards_as_scored(dash, monkeypatch):
    # Steven 2026-12-15: "i scored T70 on the playtest dashboard, but the ticket did not remove itself. should it?"
    import time as _t
    from kindling import judgeq
    monkeypatch.setattr(jobs, "_played", lambda task, exe=None: True)
    (dash["root"] / "reports/6-2026-12-11.md").write_text("Player `Builds\\demo-1\\Demo.exe`, smoke: headless lap passed.\n", encoding="utf-8")
    exe = str((dash["game"] / "Builds/demo-1/Demo.exe").resolve())
    judgeq.ready("t6-build", "Built thing", "Astrid", "PASS", task="6", play=exe, look_for=["sand grain"], path=dash["events"])
    assert [p["task"] for p in jobs.playtests()] == [6] and [x["id"] for x in jobs.to_judge()["items"]] == ["t6-build"]
    _t.sleep(1.1)
    jobs.score("6", 4, 4, "Look for 1 (sand grain): path and beach need higher texel density")
    assert jobs.playtests() == [] and jobs.to_judge()["items"] == []                       # the ticket removes itself
    a = jobs.to_judge()["answered"][0]
    assert a["choice"] == "Scored" and a["item"] == "t6-build" and "texel density" in a["text"]   # "Scored", not a pass
    assert "play|task:6" not in {c["key"] for c in jobs.needs(view={})["cards"]}
    _t.sleep(1.1)                                                                          # the owner re-posts a new round
    judgeq.ready("t6-build", "Round 7: texel density", "Astrid", "PASS", task="6", play=exe, by="theo", path=dash["events"])
    pt = jobs.playtests()[0]
    assert pt["last_answer"]["choice"] == "Scored" and "fun 4, look 4" in pt["last_answer"]["text"]
    assert pt["re_ask"].startswith("new round posted") and "Round 7" in pt["re_ask"]
    it = jobs.to_judge()["items"][0]
    assert it["last_answer"]["choice"] == "Scored" and "Round 7" in it["re_ask"]
    c = next(c for c in jobs.needs(view={})["cards"] if c["key"] == "accept|task:6")      # T6 awaits acceptance: the play rides on it
    assert c["last_answer"]["choice"] == "Scored"


def test_a_missing_optional_decisions_file_is_not_a_decision(dash):
    n = jobs.needs(view={})
    assert not [s for s in n["sources"] if not s["ok"]]


def test_a_score_closes_every_request_for_its_task_and_for_the_build_it_played(dash, monkeypatch):
    # Steven 2026-12-15: "saving score on playtest should remove the playtest request". A combined build filed under
    # another task (ingrid's baseline under T110 carried T70's round) closes when that very build is scored.
    import time as _t
    from kindling import judgeq
    monkeypatch.setattr(jobs, "_played", lambda task, exe=None: True)
    (dash["root"] / "reports/6-2026-12-11.md").write_text("Player `Builds\\demo-1\\Demo.exe`, smoke: headless lap passed.\n", encoding="utf-8")
    exe = str((dash["game"] / "Builds/demo-1/Demo.exe").resolve())
    judgeq.ready("t6-own", "Own round", "Astrid", "PASS", task="6", play=exe, path=dash["events"])
    judgeq.ready("baseline", "Baseline with T6 inside", "Ingrid", "PASS", task="5", play=exe.replace("\\", "/"), path=dash["events"])
    assert {x["id"] for x in jobs.to_judge()["items"]} == {"t6-own", "baseline"}
    _t.sleep(1.1)
    events.emit("playtest.launched", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "6", "exe": exe})
    out = jobs.score("6", 4, 4, "needs even finer grain")
    assert out["exe"] == exe                                                      # the score names the build played
    assert jobs.to_judge()["items"] == [] and jobs.playtests() == []              # To judge and Playtests at once
    n = jobs.needs(view={})
    assert not [c for c in n["cards"] if c["kind"] == "play"]                      # and Decisions
    assert not [i for g in jobs.unblock(needs_view=n)["groups"] for i in g["items"] if i["kind"] == "review"]


def test_a_to_judge_item_plays_its_own_build_even_when_its_task_reports_do_not_name_it(dash):
    # 2026-12-15: ingrid's baseline-2026-12-15 (filed under T110) offered no Play for its own exe, and Play launched
    # T110's build instead; Steven: "Needs changes: No build available".
    from server import app as appmod
    from kindling import judgeq
    base = dash["game"] / "Builds/baseline-2026-12-15-playtest"; base.mkdir(parents=True)
    shutil.copy(sys.executable, base / "KindlingEpisode01.exe")
    own = str((base / "KindlingEpisode01.exe").resolve())
    task_exe = str((dash["game"] / "Builds/demo-1/Demo.exe").resolve())          # what T5's reports name
    judgeq.ready("baseline", "Baseline: main + T5 + T6", "Ingrid", "PASS", task="5", play=own.replace("\\", "/"),
                 play_args=["-kindlingGodMode"], look_for=["god mode: every step can be done"], path=dash["events"])
    it = next(x for x in jobs.to_judge()["items"] if x["id"] == "baseline")
    assert it["play_build"]["exe"] == own and it["play_build"]["args"] == ["-kindlingGodMode"]
    info = appmod.task_info("5")
    assert info["builds"][0]["exe"] == own and info["builds"][0]["args"] == ["-kindlingGodMode"]   # its own build first
    assert task_exe not in [b["exe"] for b in info["builds"]] or info["builds"][0]["exe"] == own
    assert appmod.task_info("5", own)["look_for"] == ["god mode: every step can be done"]
    assert jobs.playtest("5", own, True, args=["-kindlingGodMode"])["result"].startswith("dry run")   # Play launches it
    with pytest.raises(PermissionError):
        jobs.playtest("5", str(dash["game"] / "Builds/main-abc1234/Main.exe"), True)            # never main or strays


def test_play_main_never_offers_the_main_build_still_being_written(dash, monkeypatch):
    # 2026-12-15: Bengt builds Builds/main-<head>-playtest; until his lock releases, Play main keeps the previous build.
    import subprocess
    game = dash["game"]
    for c in (["init", "-q", "-b", "main"], ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "a"]):
        subprocess.run(["git", "-C", str(game)] + c, check=True)
    head = subprocess.run(["git", "-C", str(game), "rev-parse", "--short=7", "main"], capture_output=True, text=True).stdout.strip()
    old = game / "Builds/main-0000000-playtest"; old.mkdir(parents=True); (old / "Game.exe").write_bytes(b"MZ")
    new = game / f"Builds/main-{head}-playtest"; new.mkdir(parents=True); (new / "Game.exe").write_bytes(b"MZ")
    os.utime(old / "Game.exe", (1, 1))
    assert jobs.locks.acquire("unity-work", "bengt-99", f"main-{head}-playtest: route player build of game main", pid=os.getpid())[0]
    m = jobs.main_play()
    assert m["build"]["folder_name"] == "main-0000000-playtest" and m["missing"] == "A fresh main build is being made"
    assert jobs.main_task_info()["builds"][0]["exe"].endswith("main-0000000-playtest\\Game.exe")
    jobs.locks.release("unity-work", "bengt-99")
    m = jobs.main_play()
    assert m["build"]["folder_name"] == f"main-{head}-playtest" and m["build"]["current"] and m["missing"] == ""


def test_main_card_says_what_an_open_candidate_build_has_that_main_does_not(dash):
    # 2026-12-15: Steven played main twice expecting the baseline candidate.
    from kindling import judgeq
    game = dash["game"]
    own = game / "Builds/baseline-2026-12-15-playtest"; own.mkdir(parents=True); (own / "Game.exe").write_bytes(b"MZ")
    judgeq.ready("baseline-x", "Baseline playtest: main + slice", "Design judge", "PASS", task="5", play=str(own / "Game.exe"),
                 title="Baseline candidate: main + fishing/farming", adds=["fishing and farming", "god mode"], path=dash["events"])
    tj = jobs.to_judge()
    x = [i for i in tj["items"] if i["id"] == "baseline-x"][0]
    assert x["play_build"]["title"] == "Baseline candidate: main + fishing/farming"
    assert jobs.not_in_main(tj) == [{"id": "baseline-x", "task": "5", "title": "Baseline candidate: main + fishing/farming",
                                     "adds": ["fishing and farming", "god mode"]}]
    q = [i for g in jobs.unblock({}, tj)["groups"] for i in g["items"] if i["id"] == "judge:baseline-x"][0]
    assert q["question"].startswith("Baseline candidate") and q["detail"] == "Baseline playtest: main + slice"


def test_an_item_with_its_own_build_closes_only_on_a_score_of_that_build(dash):
    # 2026-12-15: Steven scored T110's own build (t110-fish-farm-playtest) at 12:52; the baseline candidate, filed under
    # T110 with its own build, closed on it although its build had never been launched.
    from kindling import judgeq
    game = dash["game"]
    own = game / "Builds/baseline-2026-12-15-playtest"; own.mkdir(parents=True); (own / "Game.exe").write_bytes(b"MZ")
    other = game / "Builds/t5-slice-playtest"; other.mkdir(parents=True); (other / "Game.exe").write_bytes(b"MZ")
    judgeq.ready("baseline-y", "Baseline playtest", "Design judge", "PASS", task="5", play=str(own / "Game.exe"),
                 title="Baseline candidate", path=dash["events"])
    judgeq.ready("t5-slice", "T5 slice", "Design judge", "PASS", task="5", play="main", path=dash["events"])

    def scored(exe, note):
        events.emit("score", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                    payload={"task": "5", "fun": 6, "look": 6, "note": note, "played": "dashboard", "exe": str(exe),
                             "by": "steven (dashboard)"})
        return replies.add("score", replies.task_target("5"), note, task="5", title="t")["id"]

    rid = scored(other / "Game.exe", "the task's own build")
    tj = jobs.to_judge()
    ids = [x["id"] for x in tj["items"]]
    assert "baseline-y" in ids                  # its own build was not the one scored
    assert "t5-slice" not in ids                # no build of its own: the task-wide rule still closes it
    assert [a["read_by"] for a in tj["answered"] if a["item"] == "t5-slice"] == [""]
    replies.mark(rid, "answered", "coordinator", "relayed to the 5 session")
    assert [a["read_by"] for a in jobs.to_judge()["answered"] if a["item"] == "t5-slice"] == ["coordinator"]
    scored(own / "Game.exe", "the baseline itself")
    assert "baseline-y" not in [x["id"] for x in jobs.to_judge()["items"]]


def test_a_judge_item_and_a_playtest_card_for_one_build_show_as_one_card(dash):
    # Steven 2026-12-22: "I have 2 T110 in the "To judge" section. should this be just one?" The open To judge item
    # plays the build the task's playtest card asks about: only the judge card shows, with the card's context, and
    # its scored verdict closes both. Play still finds the build.
    from kindling import judgeq
    root = dash["root"]
    (root / "handover/queue/tasks/5.md").write_text(
        "### 5. Demo task\n- Status: ready\n- Claude Code notes:\n"
        "  - Playtest ask (2026-12-22, Claude Code task 5): `Builds/demo-1/` - fresh catch and wants\n"
        "    - Look for: the task's own check\n", encoding="utf-8")
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    demo = t5["build"]["exe"]
    judgeq.ready("t5-wants", "T5 slice 2", "Greta", "PASS", task="5", play=demo.replace("\\", "/"),
                 look_for=["the task's own check"], path=dash["events"])
    d = app.jobs_payload()
    assert not [p for p in d["playtests"] if str(p["task"]) == "5"]             # folded: one card for the build
    it = next(x for x in d["to_judge"]["items"] if x["id"] == "t5-wants")
    assert it["playtest"]["task"] == 5 and "fresh catch" in it["playtest"]["ask"]
    t5_items = [i for g in d["unblock"]["groups"] if g["task"] == 5 for i in g["items"]]
    assert [i["id"] for i in t5_items] == ["judge:t5-wants"]                   # Now and the tab badge count it once
    assert jobs.play_build("5")["exe"] == demo                                  # Play is unchanged
    events.emit("playtest.launched", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "5", "exe": demo, "run_id": "pt-wants"})
    r = jobs.judge_answer("t5-wants", "Pass", "", fun=7, look=6)
    assert r["score"]["exe"] == demo
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]           # the playtest card is answered
    assert "t5-wants" not in [x["id"] for x in jobs.to_judge()["items"]]        # and so is the judge item


def test_a_repost_of_an_item_with_its_own_build_does_not_reopen_its_tasks_scored_playtest_card(dash):
    # 2026-12-15: the baseline candidate, re-posted under T110 at 14:30 with its own build, reopened the T110 card that
    # Steven's 12:52 score of t110-fish-farm-playtest had closed, and lent it the baseline's look-for list.
    import time as _t
    from kindling import judgeq
    root, game = dash["root"], dash["game"]
    (root / "handover/queue/tasks/5.md").write_text(
        "### 5. Demo task\n- Status: ready\n- Claude Code notes:\n"
        "  - Playtest ask (2026-12-12, Claude Code task 5): `Builds/demo-1/` - jump reworked\n"
        "    - Look for: the task's own check\n", encoding="utf-8")
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")
    demo = t5["build"]["exe"]
    own = game / "Builds/baseline-2026-12-15-playtest"; own.mkdir(parents=True); (own / "Game.exe").write_bytes(b"MZ")
    events.emit("score", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "5", "fun": 6, "look": 6, "note": "the task build", "played": "dashboard", "exe": demo})
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]           # scored: closed
    _t.sleep(1.1)
    judgeq.ready("baseline-z", "Baseline playtest", "Design judge", "PASS", task="5", play=str(own / "Game.exe"),
                 look_for=["the baseline's check"], re_ask="the card had no Play", path=dash["events"])
    assert not [x for x in jobs.playtests() if str(x["task"]) == "5"]           # another build's item: still closed
    assert "baseline-z" in [x["id"] for x in jobs.to_judge()["items"]]          # while the item itself is open
    assert jobs.look_for("5", demo, ask_items=[])[0] != ["the baseline's check"]
    _t.sleep(1.1)
    judgeq.ready("t5-round", "T5 round 2", "Design judge", "PASS", task="5", play=demo, look_for=["round 2 check"],
                 re_ask="round 2", path=dash["events"])
    t5 = next(x for x in jobs.playtests() if str(x["task"]) == "5")             # an item playing the task's build: reopens
    assert t5["re_ask"] == "round 2"


def test_history_lists_every_answer_and_score_with_its_pickup_newest_first(dash):
    # Clean-up 2026-12-15: History is the one home of answers and scores; cards keep only the latest answer.
    import time as _t
    rs = replies.add("score", replies.task_target("5"), "felt slow", task="5", title="Demo task", fun=6, look=7)
    replies.mark(rs["id"], "answered", "coordinator", "relayed to the 5 session")
    _t.sleep(1.1)
    events.emit("score", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "main", "fun": 5, "look": 5, "commit": "abc1234", "note": "", "played": "dashboard"})
    _t.sleep(1.1)
    rd = replies.add("decision", "coordinator", "use the r5 build", task="5", title="Which build?")
    h = jobs.history()
    ids = [x["id"] for x in h["items"]]
    assert ids[0] == rd["id"] and ids[-1] == rs["id"] and any(x["task"] == "main" for x in h["items"])   # newest first
    sc = next(x for x in h["items"] if x["id"] == rs["id"])
    assert sc["choice"] == "Scored 6 · 7" and sc["text"] == "felt slow"
    assert sc["picked_up_by"] == "coordinator" and sc["answer"] == "relayed to the 5 session" and sc["undo_left_s"] == 0
    assert next(x for x in h["items"] if x["id"] == rd["id"])["undo_left_s"] > 0      # a fresh decision: Undo still open


def test_pass_with_fun_and_look_saves_the_verdict_then_the_score(dash):
    # Clean-up 2026-12-15: Fun/Look sit on the To judge card. A score alone can close an own-build item, so the
    # verdict goes first (one action); a refused score saves nothing; a question carries no score.
    from kindling import judgeq
    judgeq.ready("cand", "Candidate: main + T5", "Ingrid", "PASS", task="5",
                 play=str(dash["game"] / "Builds/cand-playtest/Game.exe").replace("\\", "/"), path=dash["events"])
    n0 = len(replies.entries())
    with pytest.raises(ValueError, match="no playthrough"):
        jobs.judge_answer("cand", "Pass", "", fun=7, look=6)                  # not played: nothing saved
    with pytest.raises(ValueError, match="1 to 10"):
        jobs.judge_answer("cand", "Pass", "", fun=11, look=6, played_elsewhere=True)
    with pytest.raises(ValueError, match="no score"):
        jobs.judge_answer("cand", jobs.askguard.QUESTION_CHOICE, "why?", fun=7, look=6, played_elsewhere=True)
    assert len(replies.entries()) == n0 and any(x["id"] == "cand" for x in jobs.to_judge()["items"])
    r = jobs.judge_answer("cand", "Pass", "felt good", fun=7, look=6, played_elsewhere=True)
    kinds = [(e["kind"], e.get("choice"), e.get("fun")) for e in replies.entries()[n0:]]
    assert kinds == [("decision", "Pass", None), ("score", None, 7)] and r["score"]["fun"] == 7
    assert not any(x["id"] == "cand" for x in jobs.to_judge()["items"])


def test_a_play_from_a_judge_card_counts_for_its_score(dash):
    # Steven 2026-12-22: "I clicked on the link in this task section, but you think I didn't?" A Play launched from a
    # To judge card (task with no open playtest ask) is a playthrough of that card's build; another build's is not.
    from kindling import judgeq
    exe = str(dash["game"] / "Builds/gym-b/Game.exe")
    judgeq.ready("gymc", "Gym: cruise", "Tor", "PASS", task="5", play=exe.replace("\\", "/"), path=dash["events"])
    events.emit("playtest.launched", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "5", "exe": str(dash["game"] / "Builds/gym-a/Game.exe"), "run_id": "pt-old"})
    n0 = len(replies.entries())
    with pytest.raises(ValueError, match="no playthrough of this card's build"):
        jobs.judge_answer("gymc", "Pass", "", fun=8, look=5)                 # played another build: refused
    assert len(replies.entries()) == n0
    events.emit("playtest.launched", path=dash["events"], game="kindling", project="unspecified", stream="dashboard",
                payload={"task": "5", "exe": exe, "run_id": "pt-new"})     # the card's own build, Windows slashes
    r = jobs.judge_answer("gymc", "Pass", "", fun=8, look=5)
    assert r["score"]["played"] == "dashboard" and r["score"]["fun"] == 8 and r["score"]["exe"] == exe
    assert not any(x["id"] == "gymc" for x in jobs.to_judge()["items"])


def test_a_score_can_be_undone_like_a_verdict_and_then_counts_nowhere(dash):
    # Steven 2026-12-23: "I want to undo my score within a few minutes, like the other tasks" (his T110 score row had no Undo)
    s = jobs.score("5", 1, 1, "too dark", played_elsewhere=True)
    row = next(x for x in jobs.history()["items"] if x["id"] == s["reply_id"])
    assert 0 < row["undo_left_s"] <= replies.UNDO_S
    assert jobs._task_scores(jobs._read_events([])).get("5")                          # it counts...
    u = jobs.undo(s["reply_id"])
    assert u["scores_withdrawn"] == [s["event_id"]]
    assert not jobs._task_scores(jobs._read_events([])).get("5")                      # ...and after Undo it doesn't
    assert not any(x["id"] == s["reply_id"] for x in jobs.history()["items"])
    assert {x["id"]: x["status"] for x in replies.entries()}[s["reply_id"]] == "withdrawn"
    assert any(e["event_id"] == s["event_id"] for e in _events(dash["events"]))      # kept, not deleted
    with pytest.raises(ValueError):
        jobs.undo(s["reply_id"])                                                      # once only
    # an older score reply without event_id is matched to its event by task, Fun, Look and time
    s2 = jobs.score("5", 3, 4, played_elsewhere=True)
    assert jobs._score_event_of({**next(x for x in replies.entries() if x["id"] == s2["reply_id"]), "event_id": None})["event_id"] == s2["event_id"]
    # picked up, or past 5 minutes: no Undo, and the server refuses it
    replies._append({"update": s2["reply_id"], "ts": replies._now(), "status": "answered", "answered_by": "coordinator"})
    assert next(x for x in jobs.history()["items"] if x["id"] == s2["reply_id"])["undo_left_s"] == 0
    with pytest.raises(ValueError, match="picked up"):
        jobs.undo(s2["reply_id"])
    with pytest.raises(ValueError, match="from its row"):
        jobs.undo("score:" + s2["event_id"])                                          # not around the pickup check
    assert any(e.get("event_id") == s2["event_id"] for e in jobs._read_events([]))    # still counts
    later = datetime.now(timezone.utc) + timedelta(seconds=replies.UNDO_S + 1)
    s3 = jobs.score("5", 6, 6, played_elsewhere=True)
    assert next(x for x in jobs.history(now=later)["items"] if x["id"] == s3["reply_id"])["undo_left_s"] == 0
    # a score saved with a verdict is undone through the verdict
    from kindling import judgeq
    judgeq.ready("cand3", "Candidate", "Ingrid", "PASS", task="5",
                 play=str(dash["game"] / "Builds/cand-playtest/Game.exe").replace("\\", "/"), path=dash["events"])
    r = jobs.judge_answer("cand3", "Pass", "", fun=7, look=6, played_elsewhere=True)
    assert next(x for x in jobs.history()["items"] if x["id"] == r["score"]["reply_id"])["undo_left_s"] == 0
    with pytest.raises(ValueError, match="undo the verdict"):
        jobs.undo(r["score"]["reply_id"])


def test_undo_of_a_scored_verdict_withdraws_its_score_and_the_item_returns(dash):
    # Coordinator 2026-12-15: Undo of a Pass / Needs changes that carried Fun/Look also withdraws that score, so the
    # item returns to To judge exactly as before. An undo event, not a delete; a score saved on its own stays.
    from kindling import judgeq
    judgeq.ready("cand2", "Candidate: main + T5", "Ingrid", "PASS", task="5",
                 play=str(dash["game"] / "Builds/cand-playtest/Game.exe").replace("\\", "/"), path=dash["events"])
    lines0 = dash["events"].read_text(encoding="utf-8").count("\n")
    before = next(x for x in jobs.to_judge()["items"] if x["id"] == "cand2")
    r = jobs.judge_answer("cand2", "Pass", "good", fun=7, look=6, played_elsewhere=True)
    assert not any(x["id"] == "cand2" for x in jobs.to_judge()["items"])
    u = jobs.undo(r["reply_id"])
    assert u["scores_withdrawn"] == [r["score"]["event_id"]]
    after = next(x for x in jobs.to_judge()["items"] if x["id"] == "cand2")          # back, as before
    assert {k: after.get(k) for k in ("what", "play", "look_for", "score")} == {k: before.get(k) for k in ("what", "play", "look_for", "score")}
    evs = _events(dash["events"])
    assert len(evs) >= lines0 and any(e["event_id"] == r["score"]["event_id"] for e in evs)    # kept, not deleted
    assert any(e["type"] == "score.withdrawn" and e["payload"]["event_id"] == r["score"]["event_id"] for e in evs)
    st = {x["id"]: x["status"] for x in replies.entries()}
    assert st[r["reply_id"]] == "withdrawn" and st[r["score"]["reply_id"]] == "withdrawn"
    assert not any(x["id"] in (r["reply_id"], r["score"]["reply_id"]) for x in jobs.history()["items"])
    s2 = jobs.score("5", 5, 5, "own score", True)                                    # a plain score is untouched by undo
    assert any(e.get("event_id") == s2["event_id"] for e in jobs._read_events([]))
