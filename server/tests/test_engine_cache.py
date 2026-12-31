"""The dashboard keeps answers that are fixed or only change with a file, so one /api/jobs load doesn't ask git 67
times or parse the same log 14 times (task 107, 2026-12-31). Each cached answer must equal the uncached one."""
import threading
from pathlib import Path

from server import engine
from kindling import jobview, locks


def _count(monkeypatch, answer):
    calls = []
    def ask():
        calls.append(1)
        return answer(Path(locks.ROOT))
    monkeypatch.setattr(engine, "_ask_git", ask)
    monkeypatch.setattr(engine, "_roots", {})
    return calls


def test_the_main_checkout_is_asked_of_git_once_per_engine_checkout(tmp_path, monkeypatch):
    main, wt = tmp_path / "main", tmp_path / "wt"
    (main / ".git").mkdir(parents=True); wt.mkdir()
    calls = _count(monkeypatch, lambda root: main)
    monkeypatch.setattr(locks, "ROOT", wt)
    assert [jobview.shared_root() for _ in range(5)] == [main] * 5
    assert len(calls) == 1
    monkeypatch.setattr(locks, "ROOT", main)      # another checkout is asked again, then kept too
    assert jobview.shared_root() == main and jobview.shared_root() == main
    assert len(calls) == 2


def test_a_failed_git_call_is_not_kept(tmp_path, monkeypatch):
    """shared_root falls back to the checkout itself when git fails; that guess is asked again next time."""
    calls = _count(monkeypatch, lambda root: root)
    monkeypatch.setattr(locks, "ROOT", tmp_path)   # no .git here: the answer is the fallback
    assert jobview.shared_root() == tmp_path and jobview.shared_root() == tmp_path
    assert len(calls) == 2


def test_requests_at_once_all_get_the_same_answer(tmp_path, monkeypatch):
    main = tmp_path / "main"; (main / ".git").mkdir(parents=True)
    _count(monkeypatch, lambda root: main)
    monkeypatch.setattr(locks, "ROOT", tmp_path / "wt")
    got = []
    ts = [threading.Thread(target=lambda: got.append(jobview.shared_root())) for _ in range(16)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert got == [main] * 16


# --- files kept per version (server/filecache.py) ----------------------------------------------------------------
import json, os, time

from server import filecache, jobs


def _settle(p, age=10):
    t = time.time() - age
    os.utime(p, (t, t))


def _events(tmp_path, monkeypatch, rows):
    p = tmp_path / "events.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setenv("KINDLING_EVENTS", str(p))
    monkeypatch.setattr(jobs, "_events_path", lambda: p)
    filecache.clear()
    return p


def _counting_parse(monkeypatch):
    calls = []
    real = jobs._parse_events
    monkeypatch.setattr(jobs, "_parse_events", lambda p: (calls.append(1), real(p))[1])
    return calls


def test_events_are_parsed_once_per_file_version(tmp_path, monkeypatch):
    p = _events(tmp_path, monkeypatch, [{"type": "a", "event_id": "1"}]); _settle(p)
    calls = _counting_parse(monkeypatch)
    assert [e["event_id"] for e in jobs._read_events([])] == ["1"]
    assert [e["event_id"] for e in jobs._read_events([])] == ["1"]
    assert len(calls) == 1
    with open(p, "a", encoding="utf-8") as f: f.write(json.dumps({"type": "b", "event_id": "2"}) + "\n")
    _settle(p, 5)
    assert [e["event_id"] for e in jobs._read_events([])] == ["1", "2"]   # an appended line is a new version
    assert len(calls) == 2


def test_a_file_written_just_now_is_read_afresh_every_time(tmp_path, monkeypatch):
    """Two writes in one clock tick can leave size and mtime alike: a file younger than RACY_S is never kept."""
    p = _events(tmp_path, monkeypatch, [{"type": "a", "event_id": "1"}])
    calls = _counting_parse(monkeypatch)
    jobs._read_events([]); jobs._read_events([])
    assert len(calls) == 2


def test_a_same_size_rewrite_in_the_same_tick_is_not_missed(tmp_path, monkeypatch):
    p = _events(tmp_path, monkeypatch, [{"type": "a", "event_id": "1"}])
    st = os.stat(p)
    assert [e["event_id"] for e in jobs._read_events([])] == ["1"]
    p.write_text(json.dumps({"type": "a", "event_id": "9"}) + "\n", encoding="utf-8")   # same size
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))                                     # same mtime
    assert [e["event_id"] for e in jobs._read_events([])] == ["9"]


def test_a_half_written_line_is_never_kept(tmp_path, monkeypatch):
    p = _events(tmp_path, monkeypatch, [{"type": "a", "event_id": "1"}])
    with open(p, "a", encoding="utf-8") as f: f.write('{"type": "b", "event_')
    _settle(p)
    src = []
    assert jobs._read_events(src) == [] and not src[0]["ok"]          # as before: unreadable for this load
    with open(p, "a", encoding="utf-8") as f: f.write('id": "2"}\n')
    _settle(p, 5)
    assert [e["event_id"] for e in jobs._read_events([])] == ["1", "2"]


def test_a_file_that_moves_while_it_is_read_is_used_once_not_kept(tmp_path, monkeypatch):
    p = tmp_path / "f.txt"; p.write_text("one", encoding="utf-8"); _settle(p)
    filecache.clear()
    def build():
        v = p.read_text(encoding="utf-8")
        p.write_text("two!", encoding="utf-8"); _settle(p, 5)          # changes during the read
        return v
    assert filecache.by_version("t", [p], build) == "one"
    assert filecache.by_version("t", [p], lambda: p.read_text(encoding="utf-8")) == "two!"


def test_callers_get_their_own_list(tmp_path, monkeypatch):
    p = _events(tmp_path, monkeypatch, [{"type": "a", "event_id": "1"}]); _settle(p)
    jobs._read_events([]).append({"type": "x"})
    assert len(jobs._read_events([])) == 1


def test_requests_at_once_get_whole_answers(tmp_path, monkeypatch):
    rows = [{"type": "a", "event_id": str(i)} for i in range(500)]
    p = _events(tmp_path, monkeypatch, rows); _settle(p)
    got, errs = [], []
    def load():
        try: got.append(len(jobs._read_events([])))
        except Exception as exc: errs.append(exc)
    ts = [threading.Thread(target=load) for _ in range(16)]
    for t in ts: t.start()
    for t in ts: t.join()
    assert not errs and got == [500] * 16


# --- the queue, kept per version of its files --------------------------------------------------------------------

def _split_queue(r, tasks):
    d = r / "handover" / "queue"; (d / "tasks").mkdir(parents=True)
    (d / "header.md").write_text("# Queue\n\n", encoding="utf-8")
    for n, title in tasks:
        (d / "tasks" / f"{n}.md").write_text(f"### {n}. {title}\n\n- Status: todo\n\n", encoding="utf-8")
    (d / "order.txt").write_text("".join(f"{n}\n" for n, _ in tasks), encoding="utf-8")
    (d / "kindling-task-queue.md").write_text("index\n", encoding="utf-8")
    for p in [*d.rglob("*")]:
        if p.is_file(): _settle(p)
    return d


def _queue_root(tmp_path, monkeypatch, tasks):
    d = _split_queue(tmp_path, tasks)
    monkeypatch.setattr(jobs, "root", lambda: tmp_path)
    filecache.clear()
    calls = []
    real = jobs._parse_queue_files
    monkeypatch.setattr(jobs, "_parse_queue_files", lambda r: (calls.append(1), real(r))[1])
    return d, calls


def test_the_queue_is_parsed_once_per_version_of_its_files(tmp_path, monkeypatch):
    d, calls = _queue_root(tmp_path, monkeypatch, [(1, "One"), (2, "Two")])
    a = jobs.queue([]); b = jobs.queue([])
    assert a == b and len(a[1]) == 2 and len(calls) == 1
    p = d / "tasks" / "2.md"                                              # a task file edited
    p.write_text(p.read_text(encoding="utf-8").replace("Two", "Two, renamed"), encoding="utf-8"); _settle(p, 5)
    assert "Two, renamed" in jobs.queue([])[0] and len(calls) == 2
    (d / "tasks" / "3.md").write_text("### 3. Three\n\n- Status: todo\n\n", encoding="utf-8")   # a task file added
    with open(d / "order.txt", "a", encoding="utf-8") as f: f.write("3\n")
    _settle(d / "tasks" / "3.md", 5); _settle(d / "order.txt", 5)
    assert len(jobs.queue([])[1]) == 3 and len(calls) == 3


def test_a_queue_written_just_now_is_read_afresh(tmp_path, monkeypatch):
    d, calls = _queue_root(tmp_path, monkeypatch, [(1, "One")])
    (d / "tasks" / "1.md").write_text("### 1. One again\n\n- Status: todo\n\n", encoding="utf-8")
    jobs.queue([]); jobs.queue([])
    assert len(calls) == 2


def test_an_empty_queue_is_shown_as_before_and_not_kept(tmp_path, monkeypatch):
    d, calls = _queue_root(tmp_path, monkeypatch, [])
    src = []
    assert jobs.queue(src)[1:] == ([], {}) and src[0]["reason"] == "no tasks parsed"
    jobs.queue([])
    assert len(calls) == 2


def test_callers_get_their_own_task_list_and_bodies(tmp_path, monkeypatch):
    _queue_root(tmp_path, monkeypatch, [(1, "One")])
    _, tasks, bodies = jobs.queue([])
    tasks.append({"x": 1}); bodies["x"] = "y"
    _, tasks2, bodies2 = jobs.queue([])
    assert len(tasks2) == 1 and "x" not in bodies2
