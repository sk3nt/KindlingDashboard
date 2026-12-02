"""Dashboard v2 server: Python standard library only (http.server), so it starts with one command and no install;
the page is a handful of JSON reads and one Server-Sent Events stream, which needs nothing more.

Binds 127.0.0.1 only (hard constraint, rule 10). Nothing is published.
"""
from __future__ import annotations

import json
import mimetypes
import pathlib
import time
import traceback
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import dev
from .sources import Blocked, Engine

HOST = "127.0.0.1"  # never change (spec hard constraint)
HERE = pathlib.Path(__file__).resolve().parent
SITE = HERE.parent
STATIC = HERE / "static"
POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 15.0


def _safe_file(base: pathlib.Path, rel: str) -> pathlib.Path | None:
    p = (base / rel).resolve()
    try:
        p.relative_to(base.resolve())
    except ValueError:
        return None
    return p if p.is_file() else None


class Handler(BaseHTTPRequestHandler):
    server_version = "KindlingDashboardV2"
    eng: Engine  # set by make_server

    def log_message(self, fmt, *args):  # quiet: one line per request is noise for a polling page
        pass

    # helpers ------------------------------------------------------------------------------------------------
    def send_json(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: pathlib.Path | None):
        if not path:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # routes -------------------------------------------------------------------------------------------------
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        try:
            if path in ("/", "/index.html"):
                return self.send_file(STATIC / "index.html")
            if path.startswith("/static/"):
                return self.send_file(_safe_file(STATIC, path[len("/static/"):]))
            if path.startswith("/shared/"):  # the site's one stylesheet and state vocabulary
                return self.send_file(_safe_file(SITE / "shared", path[len("/shared/"):]))
            if path == "/api/dev":
                return self.api(lambda: dev.build(self.eng))
            if path.startswith("/api/task/"):
                return self.api(lambda: dev.task_detail(self.eng, urllib.parse.unquote(path[len("/api/task/"):])))
            if path == "/api/stream":
                return self.stream()
            self.send_error(HTTPStatus.NOT_FOUND)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def api(self, fn):
        try:
            self.send_json(fn())
        except Blocked as b:
            self.send_json(b.tile())
        except Exception as e:
            traceback.print_exc()
            self.send_json({"blocked": True, "source": "server", "reason": f"{type(e).__name__}: {e}"},
                           HTTPStatus.INTERNAL_SERVER_ERROR)

    def stream(self):
        """Server-Sent Events: one 'change' event naming the sources whose files changed."""
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last = self.signatures()
        beat = time.monotonic()
        self.wfile.write(b"retry: 2000\n\n")
        self.wfile.flush()
        while True:
            time.sleep(POLL_SECONDS)
            cur = self.signatures()
            changed = [k for k in cur if cur[k] != last.get(k)]
            if changed:
                last = cur
                self.wfile.write(f"event: change\ndata: {json.dumps(changed)}\n\n".encode())
                self.wfile.flush()
                beat = time.monotonic()
            elif time.monotonic() - beat > HEARTBEAT_SECONDS:
                self.wfile.write(b": beat\n\n")
                self.wfile.flush()
                beat = time.monotonic()

    def signatures(self) -> dict:
        out = {}
        for name, paths in self.eng.watch_paths().items():
            out[name] = Engine._sig(paths)
        # the split queue's task folder: a new or removed task file is a change too
        tasks = self.eng.queue_dir / "tasks"
        if tasks.is_dir():
            out["queue"] = out["queue"] + Engine._sig(sorted(tasks.glob("*.md")))
        return out


def make_server(engine: pathlib.Path, port: int, game: pathlib.Path | None = None) -> ThreadingHTTPServer:
    eng = Engine(engine, game)
    handler = type("BoundHandler", (Handler,), {"eng": eng})
    srv = ThreadingHTTPServer((HOST, port), handler)
    srv.daemon_threads = True
    return srv
