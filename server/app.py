"""Dashboard v2 server, first part (task 108; moved here from the engine's tools/lock_view_server.py, task 107).

    python -m server [--port 8771]          from the KindlingDashboard folder (README: "Live dashboard")

Binds to 127.0.0.1 only and serves this repo's pages (dev-dashboard.html and shared/) plus the live API. The engine
comes from KINDLING_ENGINE (default ../Kindling); its queue, logs, locks and reports from the engine's main checkout.

Read-only, any page may read (no secrets in them):
    /api/stream   Server-Sent Events: locks, lanes and sessions every few seconds
    /api/view     the same as one JSON reply;  /api/locks  locks only
Read-only, the dashboard's own origins only (task files, replies, spend):
    /api/jobs             the Jobs section: Needs you, playtests, lanes, cost per run, the token state
    /api/thread?target=   Steven's replies on a task or session, with their read state
    /api/task/<id>, /api/taskdetail/<id>, /report/<name>, /media/<path>
    /api/milestones       the Milestones page: the engine's handover/milestones.json, read only
    /api/assetgraph       the Asset generation page: prompts, picture links, size cards, read only
    /api/assetpic?p=      a picture the asset graph lists, from the game's Production/World, read only
    /api/token            the per-start request token (CSRF), only to the dashboard's own origins
Steven-only actions, POST, each needing the per-start token, an allowed Origin and Host, AND Steven's token
(server/steven_token.py, header X-Kindling-Steven-Token; rule 10):
    /api/action/playtest {task, exe, dry_run, confirm_lane}   /api/action/score {task, fun, look, note, played_elsewhere}
    /api/action/accept {task}       /api/action/sendback {task, reason}       /api/action/reply {target, text}   /api/action/assetpick {node, take, note}
    /api/action/guidance {task, text}   /api/action/review {task, file, verdict, note}   /api/action/approve {estimate_id}
    /api/steven/check   says whether the pasted token is right (no value is ever returned)
Nothing here deletes, pushes, merges, changes a lock's order or the queue order, or edits rules, profiles or budgets.
A playtest joins the gpu queue through the engine's lock.py run like any job."""
from __future__ import annotations

import argparse
import json
import re
import mimetypes
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from server import engine
from server import assetgraph, jobs, steven_token

from kindling import dashactions, events, lockview  # noqa: E402

SITE = engine.SITE
STATIC_DENY = ("server", "tools", ".git", ".claude", "content", "docs")
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Locks and jobs: live</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{max-width:1100px;margin:24px auto;padding:0 14px}%s</style></head>
<body><h1 style="font:600 20px system-ui">Locks and jobs</h1><div id="v" class="kmv">Loading...</div>
<script>%s%s kmStream(document.getElementById('v'), '', null);</script></body></html>"""

ACTIONS = {
    "/api/action/playtest": lambda b: jobs.playtest(str(b.get("task") or ""), str(b.get("exe") or ""),
                                                    bool(b.get("dry_run", True)), confirm_lane=b.get("confirm_lane") is True,
                                                    clicked_at=float(b["clicked_at"]) if isinstance(b.get("clicked_at"), (int, float)) else None,
                                                    args=[str(a) for a in b.get("args") or []] if isinstance(b.get("args"), list) else []),
    "/api/action/guidance": lambda b: dashactions.guidance(str(b.get("task") or ""), str(b.get("text") or "")),
    "/api/action/review": lambda b: dashactions.review(str(b.get("task") or ""), str(b.get("file") or ""),
                                                       str(b.get("verdict") or ""), str(b.get("note") or "")),
    "/api/action/score": lambda b: jobs.score(str(b.get("task") or ""), b.get("fun"), b.get("look"), str(b.get("note") or ""),
                                              b.get("played_elsewhere") is True),
    "/api/action/accept": lambda b: jobs.accept(str(b.get("task") or "")),
    "/api/action/sendback": lambda b: jobs.send_back(str(b.get("task") or ""), str(b.get("reason") or "")),
    "/api/action/reply": lambda b: jobs.reply(str(b.get("target") or ""), str(b.get("text") or "")),
    "/api/action/approve": lambda b: jobs.approve(str(b.get("estimate_id") or "")),
    "/api/action/decide": lambda b: jobs.decide(str(b.get("key") or ""), str(b.get("choice") or ""), str(b.get("note") or ""),
                                                until=str(b.get("until") or "")),
    "/api/action/undo": lambda b: jobs.undo(str(b.get("reply_id") or "")),
    "/api/action/assetpick": lambda b: assetgraph.pick_request(str(b.get("node") or ""), b.get("take"), str(b.get("note") or "")),
    "/api/action/ask": lambda b: jobs.ask_answer(str(b.get("id") or ""), str(b.get("choice") or ""), str(b.get("note") or "")),
    "/api/action/judge": lambda b: jobs.judge_answer(str(b.get("id") or ""), str(b.get("choice") or ""), str(b.get("note") or ""),
                                                     b.get("fun"), b.get("look"), b.get("played_elsewhere") is True),
}


def task_info(task: str, exe: str = "") -> dict:
    """The engine's task info, with builds cut to the one the task's current playtest ask names (none when it asks
    nothing), so the Play dialog never offers an older build."""
    if task == "main":                                   # Play main (Steven 2026-12-12): game main's newest playtest build
        return jobs.main_task_info()
    if not task.strip():                                 # a To judge card with no task (2026-12-23, controls-gamepad)
        return jobs.taskless_task_info(exe)
    j = dashactions.task_info(task)
    closed = jobs.task_closed(task)
    if closed:                                           # 2026-12-14: a closed or discarded task offers no Play,
        jb = jobs.judge_play_builds(task)                # except an open To judge card's own build (2026-12-18)
        j["builds"], j["look_for"], j["look_for_from"], j["main_build"] = jb, [], "", None
        if jb:
            b = next((x for x in jb if exe and Path(x["exe"]) == Path(exe)), jb[0])
            j["look_for"], j["look_for_from"] = jobs.look_for(task, b["exe"])
            j["play_note"] = ""
        else:
            j["play_note"] = f"T{task} is closed ({closed}), so Play offers no build."
        return j
    b = jobs.play_build(task)
    jb = jobs.judge_play_builds(task)        # a To judge item's own build first (2026-12-15: baseline under T110)
    j["builds"] = jb + ([b] if b and all(str(x["exe"]).lower() != str(b["exe"]).lower() for x in jb) else [])
    b = b or (j["builds"][0] if j["builds"] else None)
    j["play_note"] = "" if b else ("This task asks for no playtest now, so no build is offered. "
                                   "Its older builds are not offered as if they were waiting for you.")
    if exe and any(Path(x["exe"]) == Path(exe) for x in j["builds"]):
        b = next(x for x in j["builds"] if Path(x["exe"]) == Path(exe))      # the dialog's build: its own look-for list
    j["look_for"], j["look_for_from"] = jobs.look_for(task, b["exe"] if b else None) if b else ([], "")
    return j


def _controls() -> dict:
    try:
        return jobs.controls_doc()
    except Exception as exc:  # noqa: BLE001 - the card says the table can't be read, never a dead link
        return {"missing": f"unreadable: {type(exc).__name__}: {exc}"}


def controls_page() -> str:
    """The controls table as a plain page: the markdown as text, and the ref and commit it came from."""
    import html
    try:
        c = jobs.controls_doc(text=True)
    except Exception as exc:  # noqa: BLE001
        c = {"missing": f"unreadable: {type(exc).__name__}: {exc}"}
    head = ("Controls: not written yet (" + c["missing"] + ")" if c.get("missing") else
            f"{c['path']} from game {c['ref']} {c['commit']}" + ("" if c["ref"] == "main" else " (not on main yet)"))
    return ("<!DOCTYPE html><html><head><meta charset='utf-8'><title>Controls</title><style>body{font:15px system-ui;"
            "margin:1.5em;max-width:60em}pre{white-space:pre-wrap;font:14px ui-monospace,Consolas,monospace}"
            ".src{color:#666}</style></head><body><h1>Controls</h1><p class='src'>" + html.escape(head) + "</p>"
            + ("<pre>" + html.escape(c["text"]) + "</pre>" if c.get("text") else "") + "</body></html>")


def jobs_payload() -> dict:
    view = lockview.payload()
    tok = steven_token.state()
    srcs: list = []
    try:
        c = jobs.cost()
    except Exception as exc:          # fail closed (rule 5): a named blocked tile, never $0
        c = {"blocked": f"spend unreadable: {type(exc).__name__}: {exc}; paid runs hold (rule 6)"}
    nd = jobs.needs(view=view)
    try:
        tj = jobs.to_judge()
    except Exception as exc:  # noqa: BLE001 - the page says the list is unreadable, never an empty "nothing to judge"
        tj = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        pend = jobs.pending(view, needs_cards=nd.get("cards"))
    except Exception as exc:          # the rest of the page still loads; the queue card says why it is missing
        pend = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        pmain = jobs.main_play()
    except Exception as exc:  # noqa: BLE001 - shown as blocked on the card, never a fake build
        pmain = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        hist = jobs.history()
    except Exception as exc:  # noqa: BLE001 - the History page says why it is empty, never "no answers"
        hist = {"error": f"{type(exc).__name__}: {exc}"}
    if "error" not in pmain and "error" not in tj:
        pmain["not_in_main"] = jobs.not_in_main(tj)
    # One card per build (Steven 2026-12-22, two T110 cards): a playtest card whose build an open To judge item plays
    # folds into that item before the Needs-you groups and counts are made.
    pts = jobs.fold_playtests(jobs.playtests(srcs), tj if "error" not in tj else {})
    try:
        ub = jobs.unblock(nd, tj if "error" not in tj else {})
    except Exception as exc:  # noqa: BLE001 - said on the page, never an empty "nothing blocks"
        ub = {"error": f"{type(exc).__name__}: {exc}"}
    return {"to_judge": tj, "unblock": ub, "at": view.get("at"), "live": True, "needs": nd, "pending": pend, "main_play": pmain, "history": hist, "playtests": pts,
            "controls": _controls(),
            "gpu_busy": jobs.gpu_busy(), "lanes": view.get("lanes", []), "resources": view.get("resources", []),
            "blocked": view.get("blocked", []), "cost": c, "feed": jobs.feed(), "metrics": jobs.metrics(view), "forecast": jobs.forecast(view), "completed": jobs.completed(),
            "steven_token": {"on": tok["on"], "reason": tok["reason"], "path": tok["path"]},
            "replies_note": "Replies are saved to logs/steven-replies.jsonl. Claude Code sessions read them at their "
                            "next step boundary and mark them read; nothing is typed live into a session."}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _origin_ok(self) -> str | None:
        o = self.headers.get("Origin")
        return o if o in dashactions.allowed_origins(self.server.server_port) else None

    def _host_ok(self) -> bool:   # a DNS-rebinding page would send its own host name
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

    def _foreign(self) -> bool:
        """A cross-site request for a private reply: it carries an Origin that is not the dashboard's."""
        return bool(self.headers.get("Origin")) and not self._origin_ok()

    def _head(self, code: int, ctype: str, length: int | None = None, private: bool = False) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if not private:
            self.send_header("Access-Control-Allow-Origin", "*")   # read-only views: the dashboard reads them cross-origin
        elif self._origin_ok():
            self.send_header("Access-Control-Allow-Origin", self._origin_ok())
            self.send_header("Vary", "Origin")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def _send(self, code: int, body: bytes, ctype: str, private: bool = False) -> None:
        self._head(code, ctype, len(body), private)
        self.wfile.write(body)

    def _send_file(self, f) -> None:
        """A media file, with byte ranges so a video can seek."""
        size, ctype = f.stat().st_size, mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        a, b = 0, size - 1
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                a, b = int(m.group(1)), min(int(m.group(2)) if m.group(2) else size - 1, size - 1)
            else:
                a = max(0, size - int(m.group(2)))
            if a > b:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(a)
            body = fh.read(b - a + 1)
        self.send_response(206 if m and (m.group(1) or m.group(2)) else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        if m and (m.group(1) or m.group(2)):
            self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "private, max-age=300")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj, private: bool = True) -> None:
        self._send(code, json.dumps(obj, indent=1, default=str).encode(), "application/json; charset=utf-8", private)

    def do_OPTIONS(self):   # noqa: N802  preflight: only the dashboard's own origins may POST
        o = self._origin_ok()
        self.send_response(204 if o else 403)
        if o:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", f"Content-Type, X-Kindling-Token, {steven_token.HEADER}")
            self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _refuse(self, code: int, reason: str, path: str) -> None:
        dashactions.log("refused", {"path": path, "reason": reason, "origin": self.headers.get("Origin") or ""})
        self._json(code, {"error": reason})

    def _not_implemented(self):
        """PUT, DELETE, PATCH: 501, after reading the body. The base class answers without reading it, and on Windows
        closing a socket with unread data resets the connection: the client saw ConnectionAbortedError about every
        other run (test_view_stream_and_locks_read_only)."""
        try:
            n = max(0, min(int(self.headers.get("Content-Length") or 0), 65536))
        except ValueError:
            n = 0
        if n:
            self.rfile.read(n)
        self.close_connection = True
        self._json(501, {"error": f"{self.command} is not supported"})

    do_PUT = do_DELETE = do_PATCH = _not_implemented

    def do_POST(self):   # noqa: N802
        path = self.path.split("?", 1)[0]
        try:   # read the body first even when refusing: closing on an unread body aborts the client's connection
            n = max(0, min(int(self.headers.get("Content-Length") or 0), 65536))
        except ValueError:
            n = 0
        raw = self.rfile.read(n) if n else b""
        if not self._host_ok() or not self._origin_ok():
            return self._json(403, {"error": "only the dashboard on this PC may do this"})
        if self.headers.get("X-Kindling-Token") != dashactions.TOKEN:
            return self._json(403, {"error": "missing or wrong page token (reload the dashboard after a server restart)"})
        if path == "/api/steven/check":
            return self._json(200, {"ok": steven_token.matches(self.headers.get(steven_token.HEADER)),
                                    "on": steven_token.state()["on"]})
        if path not in ACTIONS:
            return self._json(404, {"error": "no such action"})
        st = steven_token.state()
        if not st["on"]:
            return self._refuse(423, f"Steven-only actions are off: {st['reason']}", path)
        if not steven_token.matches(self.headers.get(steven_token.HEADER)):
            return self._refuse(401, "missing or wrong Steven token: this action is Steven's (rule 10)", path)
        try:
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("the body must be a JSON object")
            out = ACTIONS[path](body)
        except (PermissionError, ValueError, FileNotFoundError) as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:   # never a dropped connection: say what failed (nothing is retried)
            return self._json(500, {"error": f"{type(exc).__name__}: {exc}"})
        return self._json(200, out)

    def do_GET(self):   # noqa: N802
        path, _, query = self.path.partition("?")
        q = urllib.parse.parse_qs(query)
        if path == "/api/stream":
            self._head(200, "text/event-stream; charset=utf-8")
            self.close_connection = True
            try:
                while True:
                    data = json.dumps(lockview.payload())
                    self.wfile.write(f"data: {data}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(self.server.stream_every)   # type: ignore[attr-defined]
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return
        elif path == "/api/view":
            self._send(200, json.dumps(lockview.payload(), indent=1).encode(), "application/json; charset=utf-8")
        elif path == "/api/locks":
            self._send(200, json.dumps(lockview.locks_payload(), indent=1).encode(), "application/json; charset=utf-8")
        elif self._foreign() and (path.startswith("/api/") or path.startswith("/report/") or path.startswith("/doc/")):
            self._json(403, {"error": "origin not allowed"})
        elif path == "/api/token":
            self._json(200, {"token": dashactions.TOKEN})
        elif path == "/api/jobs":
            self._json(200, jobs_payload())
        elif path == "/api/branches":
            self._json(200, jobs.branches())
        elif path == "/api/builds":      # the Builds page (engine task 99): the gate, its ledger, Play main's build
            from server import builds
            self._json(200, builds.builds(force=bool(q.get("fresh"))))
        elif path == "/api/milestones":  # the Milestones page (Steven 2026-12-30): handover/milestones.json, read only
            from server import milestones
            self._json(200, milestones.read())
        elif path == "/api/assetgraph":  # the Asset generation page (Steven 2026-12-30); picks go through /api/action/assetpick
            from server import assetgraph
            try:
                self._json(200, assetgraph.graph())
            except Exception as exc:  # noqa: BLE001 - the page says so instead of a dropped connection
                self._json(200, {"error": f"the asset graph could not be built: {type(exc).__name__}: {exc}"})
        elif path == "/api/assetpic":    # only a picture the asset graph lists, under Production/World
            from server import assetgraph
            try:
                f = assetgraph.picture_file((urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("p") or [""])[0])
            except PermissionError as exc:
                return self._send(404, str(exc).encode(), "text/plain")
            self._send_file(f)
        elif path == "/api/playtest/status":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            try:
                self._json(200, jobs.playtest_status((q.get("id") or [""])[0]))
            except ValueError as exc:
                self._json(404, {"error": str(exc)})
        elif path == "/api/thread":
            try:
                self._json(200, {"thread": jobs.thread((q.get("target") or [""])[0])})
            except ValueError as exc:
                self._json(400, {"error": str(exc)})
        elif path.startswith("/api/task/"):
            try:
                self._json(200, task_info(urllib.parse.unquote(path[len("/api/task/"):]), (q.get("exe") or [""])[0]))
            except (ValueError, FileNotFoundError) as exc:
                self._json(404, {"error": str(exc)})
        elif path.startswith("/api/taskdetail/"):
            try:
                self._json(200, dashactions.task_detail(urllib.parse.unquote(path[len("/api/taskdetail/"):])))
            except (ValueError, FileNotFoundError) as exc:
                self._json(404, {"error": str(exc)})
        elif path == "/doc/controls":     # the controls table, read-only from git, with the ref it came from
            self._send(200, controls_page().encode(), "text/html; charset=utf-8", private=True)
        elif path.startswith("/report/"):
            try:
                f = dashactions.report_path(urllib.parse.unquote(path[len("/report/"):]))
            except PermissionError as exc:
                return self._send(404, str(exc).encode(), "text/plain")
            self._send(200, f.read_bytes(), "text/plain; charset=utf-8", private=True)
        elif path.startswith("/media/"):
            try:
                f = dashactions.media_path(urllib.parse.unquote(path[len("/media/"):]))
            except PermissionError as exc:
                return self._send(404, str(exc).encode(), "text/plain")
            self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        elif path.startswith("/judgemedia/"):
            try:
                item, n = urllib.parse.unquote(path[len("/judgemedia/"):]).rsplit("/", 1)
                f = jobs.judge_media_file(item, int(n))
            except (PermissionError, ValueError) as exc:
                return self._send(404, str(exc).encode(), "text/plain")
            self._send_file(f)
        elif path == "/locks":
            page = PAGE % (lockview.CSS + lockview.ACTIONS_CSS, lockview.ACTIONS_JS + "kmAct.init('');" + lockview.RENDER_JS, lockview.STREAM_JS)
            self._send(200, page.encode(), "text/html; charset=utf-8")
        else:
            self._static(path)

    def _static(self, path: str) -> None:
        """This repo's pages and assets, read-only. Not the server, tools, docs or dot folders."""
        rel = urllib.parse.unquote(path).lstrip("/") or "dev-dashboard.html"
        f = (SITE / rel).resolve()
        top = Path(rel).parts[0] if Path(rel).parts else ""
        if (not f.is_relative_to(SITE) or top in STATIC_DENY or top.startswith(".") or not f.is_file()):
            return self._send(404, b"not found", "text/plain")
        self._send(200, f.read_bytes(), (mimetypes.guess_type(f.name)[0] or "application/octet-stream")
                   + ("; charset=utf-8" if f.suffix in (".html", ".js", ".css", ".json") else ""), private=True)

    def log_message(self, *a):   # quiet
        pass


def make_server(port: int, stream_every: float = lockview.STREAM_EVERY_S) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    srv.stream_every = stream_every   # type: ignore[attr-defined]
    return srv


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=lockview.PORT)
    a = ap.parse_args(argv)
    srv = make_server(a.port)
    print(f"Kindling dashboard on http://127.0.0.1:{a.port}/dev-dashboard.html (engine {engine.ENGINE}; Ctrl+C to stop)",
          flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
