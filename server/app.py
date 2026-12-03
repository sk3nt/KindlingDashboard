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

from . import branches, builds, dev, engine_ops, morning, queuewrite
from .sources import Blocked, Engine
from .steven_token import HEADER, Gate, default_path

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
            if path == "/api/morning":
                return self.api(lambda: morning.build(self.eng))
            if path == "/api/engine":
                q = urllib.parse.parse_qs(url.query)
                return self.api(lambda: self.ops.build((q.get("job") or [""])[0].strip()))
            if path == "/api/branches":  # read-only on every repo (engine task 98)
                q = urllib.parse.parse_qs(url.query)
                return self.api(lambda: self.br.build(fresh=(q.get("fresh") or [""])[0] == "1"))
            if path == "/api/builds":  # read-only: gate ledger, build queue, copies, locks, next merge (engine task 99)
                q = urllib.parse.parse_qs(url.query)
                return self.api(lambda: self.bu.build(fresh=(q.get("fresh") or [""])[0] == "1"))
            if path == "/api/levers":  # whether Steven-only writes are on (never the token itself)
                return self.send_json({"on": not self.gate.off_reason, "reason": self.gate.off_reason, "header": HEADER})
            if path == "/api/stream":
                return self.stream()
            self.send_error(HTTPStatus.NOT_FOUND)
        except ConnectionError:  # the page went away (closed tab, reload)
            pass

    # Steven-only writes -------------------------------------------------------------------------------------
    def do_POST(self):
        path = urllib.parse.urlsplit(self.path).path
        routes = {"/api/morning/score": self.w_score, "/api/morning/accept": self.w_accept, "/api/morning/seen": self.w_seen,
                  "/api/engine/start": self.ops.start, "/api/engine/cancel": self.ops.cancel, "/api/engine/retry": self.ops.retry,
                  "/api/engine/merge-dry-run": lambda b: self.ops.merge_dry_run(), "/api/engine/merge": self.ops.merge_apply}
        fn = routes.get(path)
        if not fn:
            return self.send_json({"refused": "no such action"}, HTTPStatus.NOT_FOUND)
        if self.headers.get("Origin") not in (None, f"http://{HOST}:{self.server.server_port}"):
            return self.send_json({"refused": "refused: request from another site"}, HTTPStatus.FORBIDDEN)
        why = self.gate.check(self.headers.get(HEADER))
        if why:
            return self.send_json({"refused": why}, HTTPStatus.FORBIDDEN)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n <= 65536 else None
            if not isinstance(body, dict):
                raise ValueError("body must be a JSON object")
        except ValueError as e:
            return self.send_json({"refused": f"bad request: {e}"}, HTTPStatus.BAD_REQUEST)
        try:
            self.send_json(fn(body))
        except queuewrite.Refused as r:
            self.send_json({"refused": r.reason}, r.status)
        except Blocked as b:
            self.send_json({"refused": f"{b.source}: {b.reason}"}, HTTPStatus.CONFLICT)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"refused": f"{type(e).__name__}: {e}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def emit(self, type_, payload, **kw):
        from kindling import events  # the engine's one event envelope (validates, refuses secrets, locks the file)
        game = morning.config().get("morning", {}).get("game", "kindling")
        return events.emit(type_, path=self.eng.p("logs/events.jsonl"), game=kw.pop("game", game), project="main",
                           stream="dashboard", payload=payload, **kw)

    def w_score(self, b):
        vals = {}
        for k in ("fun", "look"):
            v = b.get(k)
            if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 10:
                raise queuewrite.Refused(400, f"{k} must be a whole number from 1 to 10")
            vals[k] = v
        note = str(b.get("note") or "").strip()[:1000]
        ev = self.eng.events()
        win = morning.window(ev.value["events"])
        e = self.emit("score.recorded", {"source": "steven", **vals, "note": note, "night_start": win["start"].isoformat()})
        return {"ok": True, "event_id": e["event_id"], "written": "logs/events.jsonl score.recorded"}

    def w_accept(self, b):
        kind, iid, decision = b.get("kind"), str(b.get("id") or ""), b.get("decision")
        note = str(b.get("note") or "")
        if decision not in ("accept", "send_back"):
            raise queuewrite.Refused(400, "decision must be accept or send_back")
        out = {"ok": True}
        if kind == "task":
            fn = queuewrite.accept if decision == "accept" else queuewrite.send_back
            out["queue"] = fn(self.eng, iid, str(b.get("expect_status") or ""), note)
            game = "kindling"
        elif kind == "step":
            if decision == "send_back" and not note.strip():
                raise queuewrite.Refused(400, "say what to change: a send-back needs a note")
            prev = [e for e in self.eng.events().value["events"] if e.get("type") == "step.status" and str((e.get("payload") or {}).get("step_no")) == iid]
            if not prev or prev[-1]["payload"].get("state") != "awaiting_acceptance":
                raise queuewrite.Refused(409, f"step {iid} is not awaiting acceptance")
            p = prev[-1]["payload"]
            st = self.emit("step.status", {"step_no": iid, "name": p.get("name"), "evidence_path": p.get("evidence_path"),
                                           "state": "accepted" if decision == "accept" else "in_progress"}, game="kindling")
            out["step_event"] = st["event_id"]
            game = "kindling"
        else:
            raise queuewrite.Refused(400, "kind must be task or step")
        e = self.emit("acceptance.recorded", {"item": f"{kind} {iid}", "decision": decision, "note": note.strip()[:1000], "by": "steven"}, game=game)
        out["event_id"] = e["event_id"]
        return out

    def w_seen(self, b):
        e = self.emit("report.seen", {"seen_at": __import__("datetime").datetime.now().astimezone().isoformat()})
        return {"ok": True, "event_id": e["event_id"]}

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
        bu = getattr(self, "bu", None)
        if bu is not None:  # task 99: a ledger row, a lock, a gate job or a merge appearing or going redraws Builds
            out["builds"] = Engine._sig(bu.watch())
        return out


def make_server(engine: pathlib.Path, port: int, game: pathlib.Path | None = None, code: pathlib.Path | None = None,
                token_file: pathlib.Path | None = None, runner: bool = False) -> ThreadingHTTPServer:
    """engine: where the data is read and written; code: the engine checkout whose kindling package the server calls
    (events, profiles, runner, work repo), normally the same folder."""
    import sys
    eng = Engine(engine, game)
    code = (code or engine).resolve()
    if str(code) not in sys.path:
        sys.path.insert(0, str(code))
    gate = Gate(token_file or default_path(), [eng.root, SITE] + ([eng.game] if eng.game else []), code)
    ops = engine_ops.Ops(eng, code, autostart=runner)
    br = branches.Branches(eng)
    bu = builds.Builds(eng)
    handler = type("BoundHandler", (Handler,), {"eng": eng, "gate": gate, "ops": ops, "br": br, "bu": bu})
    srv = ThreadingHTTPServer((HOST, port), handler)
    srv.daemon_threads = True
    return srv
