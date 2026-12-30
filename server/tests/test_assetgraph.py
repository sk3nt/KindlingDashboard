"""The Asset generation page (Steven 2026-12-30): server/assetgraph.py builds the graphs from the prompts report, the
picture links and the pictures, read only. A picture is "made", a pass needs a recorded verdict, and anything that does
not fit is "unknown"."""
import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE))

from server import app, assetgraph  # noqa: E402

REPORT = """# Style sheets

**LINE-UP** (paste, and fill in the family)
> Make one line-up of [FAMILY]. No text.

| Order | File name | FAMILY | Attach |
|---|---|---|---|
| 1 | lineup-path | two things on a path: a log; a barricade | `Path\\explored\\beach.jpg`, `gate.jpg` |
| 2 | lineup-houses | three houses | `square.jpg` |

## Step 2: sheets

**SHEET** (paste, and fill in the object)
> Make one sheet of exactly this object: [OBJECT]. Five views.

| Order | File name | OBJECT | Attach |
|---|---|---|---|
| 1 | sheet-log | the log, 2.5 m long | lineup-path, `beach.jpg` |
| 2 | sheet-barricade | the barricade, 7 m wide | lineup-path, `gate.jpg` |
"""
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = tmp_path / "World"
    for rel in ("Path/explored/beach.jpg", "Path/explored/gate.jpg", "Village/explored/square.jpg",
                "Props/explored/Gemini_Generated_Image.jpeg", "Props/explored/Gemini_Generated_Image (1).jpeg",
                "Props/explored/sheet-log-a.png"):
        (w / rel).parent.mkdir(parents=True, exist_ok=True)
        (w / rel).write_bytes(JPEG)
    rep = tmp_path / "prompts.md"
    rep.write_text(REPORT, encoding="utf-8")
    monkeypatch.setenv("KINDLING_ASSET_WORLD", str(w))
    monkeypatch.setenv("KINDLING_ASSET_PROMPTS", str(rep))
    monkeypatch.setenv("KINDLING_ASSET_PICTURES", str(tmp_path / "asset-pictures.json"))
    monkeypatch.setenv("KINDLING_ASSET_CARD_REPO", str(tmp_path / "no-repo"))
    return tmp_path


def _links(tmp, d) -> Path:
    p = tmp / "asset-pictures.json"
    p.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")
    return p


def _two_takes(**extra):
    d = {"pictures": [{"node": "lineup-path", "picture": "Props/explored/Gemini_Generated_Image.jpeg", "take": 1, "by": "Steven", "date": "2026-12-30"},
                      {"node": "lineup-path", "picture": "Props/explored/Gemini_Generated_Image (1).jpeg", "take": 2, "by": "Steven", "date": "2026-12-30"}]}
    d.update(extra)
    return d


def _fam(g, fid="path"):
    return next(f for f in g["families"] if f["id"] == fid)


def _n(g, nid, fid="path"):
    return next(n for n in _fam(g, fid)["nodes"] if n["id"] == nid)


def test_without_a_links_file_the_report_gives_the_graphs_and_nothing_is_started(world):
    g = assetgraph.graph()
    assert g["sources"]["links"]["missing"] and not g["problems"]
    assert [f["name"] for f in g["families"]] == ["Beach and path", "Houses"]
    f = _fam(g)
    assert [n["id"] for n in f["nodes"] if n["kind"] == "sheet"] == ["sheet-log", "sheet-barricade"]
    assert _n(g, "style-path")["state"] == "ready" and [a["exists"] for a in _n(g, "style-path")["attach"]] == [True, True]
    assert {n["state"] for n in f["nodes"] if n["kind"] != "style"} == {"not-started"}
    # the picked line-up AND the style pictures feed every sheet; a sheet never feeds another sheet
    edges = {(e["from"], e["to"]) for e in f["edges"]}
    assert {("pick-path", "sheet-log"), ("style-path", "sheet-log"), ("pick-path", "sheet-barricade"), ("style-path", "sheet-barricade")} <= edges
    assert not any(a.startswith("sheet-") and b.startswith("sheet-") for a, b in edges)
    assert "[OBJECT]" not in _n(g, "sheet-log")["prompt"] and "the log, 2.5 m long" in _n(g, "sheet-log")["prompt"]
    assert "two things on a path" in _n(g, "style-path")["prompt"]


def test_two_takes_wait_for_steven_until_he_picks_and_another_pick_is_only_a_pick(world):
    _links(world, _two_takes())
    g = assetgraph.graph()
    lu, pk = _n(g, "lineup-path"), _n(g, "pick-path")
    assert [t["take"] for t in lu["takes"]] == [1, 2] and all(t["exists"] for t in lu["takes"])
    assert lu["state"] == "waiting" and pk["state"] == "waiting" and pk["pick"] is None
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 2, "by": "coordinator", "date": "2026-12-30"}]))
    g = assetgraph.graph()
    pk = _n(g, "pick-path")
    assert pk["state"] == "waiting" and pk["pick"]["by"] == "coordinator" and [t["take"] for t in pk["takes"]] == [2]
    assert any("coordinator's pick" in x for x in pk["notes"])
    assert _n(g, "sheet-log")["attach"][0]["picture"] == "Props/explored/Gemini_Generated_Image (1).jpeg"
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 2, "by": "coordinator"}, {"node": "lineup-path", "take": 1, "by": "Steven"}]))
    g = assetgraph.graph()
    assert _n(g, "pick-path")["state"] == "passed" and _n(g, "lineup-path")["state"] == "passed"
    assert [t["take"] for t in _n(g, "pick-path")["takes"]] == [1]                     # the latest row wins


def test_a_missing_picture_is_never_made_and_all_missing_is_unknown(world):
    _links(world, {"pictures": [{"node": "lineup-path", "picture": "Props/explored/gone.jpeg", "take": 1},
                                {"node": "lineup-path", "picture": "Props/explored/Gemini_Generated_Image.jpeg", "take": 2},
                                {"node": "sheet-log", "picture": "Props/explored/also-gone.png", "take": 1}],
                   "picks": [{"node": "lineup-path", "take": 1, "by": "Steven"}]})
    g = assetgraph.graph()
    lu = _n(g, "lineup-path")
    assert [t["exists"] for t in lu["takes"]] == [False, True] and any("1 of 2" in x for x in lu["notes"])
    assert _n(g, "pick-path")["state"] == "unknown"                                    # Steven picked a take that is gone
    assert _n(g, "sheet-log")["state"] == "unknown" and _n(g, "size-log")["state"] == "unknown"
    assert any("take 1" in p for p in g["problems"])
    (world / "World" / "Path" / "explored" / "gate.jpg").unlink()                        # a style picture goes missing
    g = assetgraph.graph()
    assert _n(g, "style-path")["state"] == "unknown" and any("gate.jpg" in x for x in _n(g, "style-path")["notes"])


def test_a_sheet_is_made_not_passed_until_a_verdict_and_an_odd_verdict_is_unknown(world):
    _links(world, _two_takes(pictures=_two_takes()["pictures"] + [{"node": "sheet-log", "picture": "Props/explored/sheet-log-a.png", "take": 1}]))
    g = assetgraph.graph()
    assert _n(g, "sheet-log")["state"] == "made" and _n(g, "size-log")["state"] == "checking"
    assert _n(g, "size-log")["who"] == "Theo" and _n(g, "look-log")["who"] == "Astrid"
    assert _n(g, "size-log")["card"] is None                                           # no card named: no size shown
    d = _two_takes(pictures=_two_takes()["pictures"] + [{"node": "sheet-log", "picture": "Props/explored/sheet-log-a.png"}],
                   verdicts=[{"node": "sheet-log", "check": "size", "verdict": "maybe", "by": "Theo"},
                             {"node": "sheet-nothing", "check": "size", "verdict": "pass"}])
    _links(world, d)
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "unknown" and _n(g, "size-log")["state_label"] == "Unknown"
    assert any("maybe" in p for p in g["problems"]) and any("sheet-nothing" in p for p in g["problems"])


def test_a_changed_links_file_shows_at_once_and_a_broken_one_is_said(world):
    p = _links(world, _two_takes(pictures=_two_takes()["pictures"] + [{"node": "sheet-log", "picture": "Props/explored/sheet-log-a.png"}]))
    assert _n(assetgraph.graph(), "size-log")["state"] == "checking"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["verdicts"] = [{"node": "sheet-log", "check": "size", "verdict": "pass", "by": "Theo", "date": "2026-12-31"}]
    p.write_text(json.dumps(d), encoding="utf-8")
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "passed" and _n(g, "size-log")["verdict"]["by"] == "Theo"
    assert _n(g, "look-log")["state"] == "checking"
    d["verdicts"].append({"node": "sheet-log", "check": "size", "verdict": "fail", "by": "Theo", "note": "too short"})
    p.write_text(json.dumps(d), encoding="utf-8")
    assert _n(assetgraph.graph(), "size-log")["state"] == "failed"
    p.write_text("{not json", encoding="utf-8")
    g = assetgraph.graph()
    assert any("not valid JSON" in x for x in g["problems"]) and g["families"]       # the report's graphs still show


def test_families_and_size_cards_from_the_links_file(world):
    _links(world, {"families": [{"id": "path", "name": "Beach and path", "lineup": "lineup-path",
                                 "objects": [{"id": "log", "name": "Driftwood log", "sheet": "sheet-log", "card": "Production/World/Props/X/X.sheet.json"},
                                             {"id": "rope", "name": "Coil of rope"}]}]})
    g = assetgraph.graph()
    assert [f["id"] for f in g["families"]] == ["path"]
    sheets = [n for n in _fam(g)["nodes"] if n["kind"] == "sheet"]
    assert [n["label"] for n in sheets] == ["Driftwood log", "Coil of rope"]
    assert "size card not found" in _n(g, "size-log")["card"]["error"]                 # shown as unknown, not guessed
    assert any("no sheet prompt" in x for x in _n(g, "sheet-rope")["notes"])


def test_only_pictures_the_graph_lists_are_served(world):
    _links(world, _two_takes())
    f = assetgraph.picture_file("Props/explored/Gemini_Generated_Image (1).jpeg")
    assert f.read_bytes() == JPEG
    for bad in ("Props/explored/sheet-log-a.png", "../prompts.md", "Props/explored/../../prompts.md", ""):
        with pytest.raises(PermissionError):
            assetgraph.picture_file(bad)
    srv = app.make_server(0, stream_every=0.2)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    try:
        port = srv.server_address[1]
        r = urllib.request.urlopen(f"http://127.0.0.1:{port}/api/assetgraph")
        assert json.loads(r.read())["families"][0]["id"] == "path"
        r = urllib.request.urlopen(f"http://127.0.0.1:{port}/api/assetpic?p=" + urllib.parse.quote("Props/explored/Gemini_Generated_Image.jpeg"))
        assert r.read() == JPEG and r.headers["Content-Type"] == "image/jpeg"
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/assetpic?p=" + urllib.parse.quote("../prompts.md"))
        assert e.value.code == 404
    finally:
        srv.shutdown()
