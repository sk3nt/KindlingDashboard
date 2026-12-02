r"""Start dashboard v2:  python -m server  (from the KindlingDashboard folder)

Options: --engine <KindlingEngine path> (default: KINDLING_ENGINE, else ..\Kindling next to this repo),
--game <game repo> (default: KINDLING_GAME, else D:\UnityProjects\KindlingDiscovery), --port (default 8751).
Binds 127.0.0.1 only.
"""
import argparse
import os
import pathlib

from .app import HOST, make_server

SITE = pathlib.Path(__file__).resolve().parent.parent


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m server", description="Kindling dashboard v2 (local only)")
    # next to this repo; from a worktree (KindlingDashboard-wt\<name>) one level further up
    near = next((p for p in (SITE.parent / "Kindling", SITE.parent.parent / "Kindling") if p.is_dir()), SITE.parent / "Kindling")
    ap.add_argument("--engine", default=os.environ.get("KINDLING_ENGINE", str(near)))
    ap.add_argument("--game", default=os.environ.get("KINDLING_GAME", r"D:\UnityProjects\KindlingDiscovery"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("KINDLING_DASHBOARD_PORT", "8751")))
    ap.add_argument("--code", default=None, help="engine checkout whose kindling package to call (default: --engine)")
    ap.add_argument("--token-file", default=None, help=r"Steven's token file (default %%LOCALAPPDATA%%\Kindling\stevo-token)")
    ap.add_argument("--runner", action="store_true", help="start the engine's job runner now (default: on Steven's first action)")
    a = ap.parse_args()
    srv = make_server(pathlib.Path(a.engine), a.port, pathlib.Path(a.game), pathlib.Path(a.code) if a.code else None,
                      pathlib.Path(a.token_file) if a.token_file else None, runner=a.runner)
    print("Steven-only writes:", "ON" if not srv.RequestHandlerClass.gate.off_reason else "OFF (" + srv.RequestHandlerClass.gate.off_reason + ")", flush=True)
    print(f"Kindling dashboard v2 on http://{HOST}:{a.port}/  (engine {pathlib.Path(a.engine).resolve()})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
