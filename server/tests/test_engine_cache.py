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
