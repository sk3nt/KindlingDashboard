"""The only queue writes the dashboard makes: Steven's acceptance line and his send-back, on his click (spec,
section 2). One task at a time, under a lock, with a backup of the file first and an atomic replace. The write is
refused when the task's status is not what the page showed (someone edited it since), so a click never lands on
a task Steven has not seen.

Works on both queue layouts: the single kindling-task-queue.md and the split tasks/<id>.md (engine task 94; there the
generated index is left to the engine's own tool).
"""
from __future__ import annotations

import datetime as _dt
import os
import pathlib
import re
import shutil
import time
from contextlib import contextmanager

from .sources import Blocked, Engine


class Refused(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status, self.reason = status, reason


@contextmanager
def _lock(path: pathlib.Path, wait: float = 5.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + wait
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            if time.monotonic() > end:
                raise Refused(409, f"the queue is being written by someone else ({path.name} held); try again")
            time.sleep(0.1)
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        try:
            path.unlink()
        except OSError:
            pass


def _file_for(eng: Engine, tid: str) -> pathlib.Path:
    files = eng.queue_files()
    split = [f for f in files if f.parent.name == "tasks" and f.stem == tid]
    if split:
        return split[0]
    single = eng.queue_dir / "kindling-task-queue.md"
    if single.is_file() and len(files) == 1:
        return single
    raise Refused(404, f"task {tid} has no queue file")


TASK_BLOCK = r"(^### {id}\. .+?\n)(.*?)(?=^### |^## |\Z)"


def edit_task(eng: Engine, tid: str, expect_status: str, change) -> dict:
    """Apply change(body, status) -> new body to one task, if its status is still expect_status."""
    if not re.fullmatch(r"\d+[a-z]?", tid or ""):
        raise Refused(400, "no such task id")
    path = _file_for(eng, tid)
    with _lock(eng.p("logs/queue-write.lock")):
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw  # keep the file's own line endings
        text = raw.replace("\r\n", "\n")
        m = re.search(TASK_BLOCK.format(id=re.escape(tid)), text, re.S | re.M)
        if not m:
            raise Refused(404, f"task {tid} is not in {eng.rel(path)}")
        head, body = m.group(1), m.group(2)
        st = re.search(r"^- Status: (.*)$", body, re.M)
        status = st.group(1).strip() if st else ""
        if status != (expect_status or "").strip():
            raise Refused(409, f"task {tid} changed since the page loaded it (status is now: {status[:120]}); reload and look again")
        new_body = change(body, status)
        backups = eng.p("logs/queue-backups")
        backups.mkdir(parents=True, exist_ok=True)
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = backups / f"{path.stem}-{stamp}-T{tid}{path.suffix}"
        shutil.copy2(path, backup)
        out = text[:m.start()] + head + new_body + text[m.end():]
        if crlf:
            out = out.replace("\n", "\r\n")
        tmp = path.with_name(path.name + ".dashboard-tmp")
        tmp.write_bytes(out.encode("utf-8"))
        os.replace(tmp, path)
    return {"file": eng.rel(path), "backup": eng.rel(backup)}


def today() -> str:
    return _dt.date.today().isoformat()


def accept(eng: Engine, tid: str, expect_status: str, note: str = "") -> dict:
    """Write the queue's `- Accepted: Steven, <date>` line under the Status line."""
    line = f"- Accepted: Steven, {today()}" + (f" (dashboard; {_one_line(note)})" if note.strip() else " (dashboard)")

    def change(body, status):
        if re.search(r"^\s*-?\s*Accepted:\s*Steven", body, re.M):
            raise Refused(409, f"task {tid} is already accepted")
        return re.sub(r"^(- Status: .*)$", lambda m: m.group(1) + "\n" + line, body, count=1, flags=re.M)
    r = edit_task(eng, tid, expect_status, change)
    r["line"] = line
    return r


def send_back(eng: Engine, tid: str, expect_status: str, note: str) -> dict:
    """Set the task back to ready, keeping what it was (the queue's own `; was: ...` habit)."""
    if not note.strip():
        raise Refused(400, "say what to change: a send-back needs a note")
    new = f"ready (sent back by Steven, {today()}, dashboard: {_one_line(note)}); was: "

    def change(body, status):
        return re.sub(r"^- Status: (.*)$", lambda m: "- Status: " + new + m.group(1), body, count=1, flags=re.M)
    r = edit_task(eng, tid, expect_status, change)
    r["line"] = "- Status: " + new + "…"
    return r


def _one_line(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()[:400]
