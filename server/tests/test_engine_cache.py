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
