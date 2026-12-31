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
    monkeypatch.setenv("KINDLING_ASSET_NEW_SINCE", "2099-01-01T00:00:00")
    monkeypatch.setenv("KINDLING_REPLIES", str(tmp_path / "steven-replies.jsonl"))
    monkeypatch.setenv("KINDLING_EVENTS", str(tmp_path / "events.jsonl"))
    assetgraph._LAST_GOOD.clear(); assetgraph._LISTED.update(at=0.0, key=None, set=set())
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


def test_two_takes_are_made_and_only_the_pick_waits_for_steven(world):
    _links(world, _two_takes())
    g = assetgraph.graph()
    lu, pk = _n(g, "lineup-path"), _n(g, "pick-path")
    assert [t["take"] for t in lu["takes"]] == [1, 2] and all(t["exists"] for t in lu["takes"])
    assert lu["state"] == "made" and pk["state"] == "waiting" and pk["pick"] is None and pk["short"] == "Pick one"
    assert [t["take"] for t in pk["takes"]] == [1, 2] and pk["choose"] == "lineup-path"           # each take can be picked
    assert _fam(g)["for_you"] == 1                                                     # one decision, counted once
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 2, "by": "coordinator", "date": "2026-12-30"}]))
    g = assetgraph.graph()
    pk = _n(g, "pick-path")
    assert pk["state"] == "waiting" and pk["pick"]["by"] == "coordinator" and not pk["pick"]["yours"]
    assert pk["picked"]["take"] == 2 and pk["short"] == "Pick one" and "Picked by the coordinator, not confirmed by you." in pk["notes"]
    assert _n(g, "sheet-log")["attach"][0]["picture"] == "Props/explored/Gemini_Generated_Image (1).jpeg"
    # Steven's own pick (with his words) beats anyone else's, even an older row against a newer one
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 1, "by": "Steven", "note": "the first one"},
                                    {"node": "lineup-path", "take": 2, "by": "coordinator"}]))
    g = assetgraph.graph()
    assert _n(g, "pick-path")["state"] == "passed" and _n(g, "pick-path")["picked"]["take"] == 1 and _n(g, "pick-path")["short"] == "Your pick"
    assert _fam(g)["for_you"] == 0
    # "Steven" without his words is not counted as his
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 1, "by": "Steven"}]))
    g = assetgraph.graph()
    assert _n(g, "pick-path")["state"] == "waiting" and any("none of his words" in p for p in g["problems"])


def test_a_missing_picture_is_never_made_and_all_missing_is_unknown(world):
    _links(world, {"pictures": [{"node": "lineup-path", "picture": "Props/explored/gone.jpeg", "take": 1},
                                {"node": "lineup-path", "picture": "Props/explored/Gemini_Generated_Image.jpeg", "take": 2},
                                {"node": "sheet-log", "picture": "Props/explored/also-gone.png", "take": 1}],
                   "picks": [{"node": "lineup-path", "take": 1, "by": "Steven", "note": "this one"}]})
    g = assetgraph.graph()
    lu = _n(g, "lineup-path")
    assert [t["exists"] for t in lu["takes"]] == [False, True] and any("1 of 2" in x for x in lu["notes"])
    assert _n(g, "pick-path")["state"] == "unknown"                                    # Steven picked a take that is gone
    assert _n(g, "sheet-log")["state"] == "unknown" and _n(g, "size-log")["state"] == "unknown"
    assert any("take 1" in p for p in g["problems"])
    (world / "World" / "Path" / "explored" / "gate.jpg").unlink()                        # a style picture goes missing
    g = assetgraph.graph()
    assert _n(g, "style-path")["state"] == "unknown" and any("gate.jpg" in x for x in _n(g, "style-path")["notes"])


SHEET1 = {"node": "sheet-log", "picture": "Props/explored/sheet-log-a.png", "take": 1}


def test_a_sheet_is_made_not_passed_until_a_verdict_and_an_odd_verdict_is_unknown(world):
    _links(world, _two_takes(pictures=_two_takes()["pictures"] + [SHEET1]))
    g = assetgraph.graph()
    assert _n(g, "sheet-log")["state"] == "made" and _n(g, "size-log")["state"] == "checking"
    assert _n(g, "look-log")["state"] == "not-started"                                 # the look check comes after size
    assert _n(g, "size-log")["who"] == "Theo" and _n(g, "look-log")["who"] == "Astrid"
    assert _n(g, "size-log")["card"] is None                                           # no card named: no size shown
    _links(world, _two_takes(pictures=_two_takes()["pictures"] + [SHEET1],
                             verdicts=[{"node": "sheet-log", "check": "size", "take": 1, "verdict": "maybe", "by": "Theo"},
                                       {"node": "sheet-nothing", "check": "size", "take": 1, "verdict": "pass"}]))
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "unknown" and _n(g, "size-log")["state_label"] == "Unknown"
    assert any("maybe" in p for p in g["problems"]) and any("sheet-nothing" in p for p in g["problems"])


def test_a_verdict_counts_only_for_its_take_and_one_without_a_take_is_unknown(world):
    sheet2 = {"node": "sheet-log", "picture": "Props/explored/sheet-log-b.png", "take": 2}
    (world / "World" / "Props" / "explored" / "sheet-log-b.png").write_bytes(JPEG)
    _links(world, {"pictures": [SHEET1], "verdicts": [{"node": "sheet-log", "check": "size", "verdict": "pass", "by": "Theo"}]})
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "unknown" and any("names no take" in p for p in g["problems"])
    _links(world, {"pictures": [SHEET1, sheet2], "verdicts": [{"node": "sheet-log", "check": "size", "take": 1, "verdict": "pass", "by": "Theo"}]})
    g = assetgraph.graph()
    assert _n(g, "sheet-log")["current"] == 2
    assert _n(g, "size-log")["state"] == "checking" and any("take 1 only" in x for x in _n(g, "size-log")["notes"])
    # a pick on the sheet makes take 1 current again, and its pass counts
    _links(world, {"pictures": [SHEET1, sheet2], "picks": [{"node": "sheet-log", "take": 1, "by": "Theo"}],
                   "verdicts": [{"node": "sheet-log", "check": "size", "take": 1, "verdict": "pass", "by": "Theo"}]})
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "passed" and _n(g, "look-log")["state"] == "checking"


def test_a_model_from_an_older_sheet_says_so(world):
    (world / "World" / "Props" / "explored" / "sheet-log-b.png").write_bytes(JPEG)
    (world / "World" / "Props" / "explored" / "model-log.png").write_bytes(JPEG)
    model = {"node": "model-log", "picture": "Props/explored/model-log.png", "take": 1, "from": {"node": "sheet-log", "take": 1}}
    _links(world, {"pictures": [SHEET1, model]})
    g = assetgraph.graph()
    assert _n(g, "model-log")["state"] == "made" and not _n(g, "model-log").get("stale")
    _links(world, {"pictures": [SHEET1, {"node": "sheet-log", "picture": "Props/explored/sheet-log-b.png", "take": 2}, model]})
    g = assetgraph.graph()
    assert _n(g, "model-log")["stale"] and any("older sheet" in x for x in _n(g, "model-log")["notes"])


def test_a_changed_links_file_shows_at_once_and_a_broken_one_is_said(world):
    p = _links(world, _two_takes(pictures=_two_takes()["pictures"] + [SHEET1]))
    assert _n(assetgraph.graph(), "size-log")["state"] == "checking"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["verdicts"] = [{"node": "sheet-log", "check": "size", "take": 1, "verdict": "pass", "by": "Theo", "date": "2026-12-31"}]
    p.write_text(json.dumps(d), encoding="utf-8")
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "passed" and _n(g, "size-log")["verdict"]["by"] == "Theo"
    assert _n(g, "look-log")["state"] == "checking"
    d["verdicts"].append({"node": "sheet-log", "check": "size", "take": 1, "verdict": "fail", "by": "Theo", "note": "too short"})
    p.write_text(json.dumps(d), encoding="utf-8")
    g = assetgraph.graph()
    assert _n(g, "size-log")["state"] == "failed" and _n(g, "look-log")["state"] == "not-started"
    p.write_text("{not json", encoding="utf-8")
    g = assetgraph.graph()
    assert any("not valid JSON" in x for x in g["problems"]) and g["families"]       # the report's graphs still show


def test_a_broken_prompts_report_keeps_the_last_good_list(world):
    assert [f["id"] for f in assetgraph.graph()["families"]] == ["path", "houses"]
    (world / "prompts.md").write_text("# being edited\n", encoding="utf-8")
    g = assetgraph.graph()
    assert [f["id"] for f in g["families"]] == ["path", "houses"] and any("last" in p or "as saved" in p for p in g["problems"])
    (world / "prompts.md").write_text(REPORT.replace("| 2 | lineup-houses | three houses | `square.jpg` |\n", ""), encoding="utf-8")
    assert [f["id"] for f in assetgraph.graph()["families"]] == ["path"]                # an edit shows at the next load


def test_new_pictures_nobody_sorted_show_in_the_tray(world, monkeypatch):
    import os
    monkeypatch.setenv("KINDLING_ASSET_NEW_SINCE", "2026-12-30T16:00:00")
    old = world / "World" / "Structures" / "explored" / "old.jpg"; old.parent.mkdir(parents=True, exist_ok=True); old.write_bytes(JPEG)
    os.utime(old, (1767000000, 1767000000))                                              # 2025: not new
    (world / "World" / "Structures" / "explored" / "Gemini_Generated_Image (2).jpeg").write_bytes(JPEG)
    deeper = world / "World" / "Structures" / "explored" / "sub"; deeper.mkdir(); (deeper / "deep.jpg").write_bytes(JPEG)
    _links(world, _two_takes())
    names = [x["name"] for x in assetgraph.graph()["new"]]
    assert "Gemini_Generated_Image (2).jpeg" in names and "sheet-log-a.png" in names
    assert "old.jpg" not in names and "deep.jpg" not in names and "Gemini_Generated_Image.jpeg" not in names
    assert assetgraph.picture_file("Structures/explored/Gemini_Generated_Image (2).jpeg").read_bytes() == JPEG
    (world / "World" / "Path" / "explored" / "secret.jpg").write_bytes(JPEG)          # there, but listed nowhere
    for bad in ("Path/explored/secret.jpg", "Structures/explored/sub/deep.jpg", "Structures/explored/../../prompts.md", "Path/explored/../explored/beach.jpg/../../../prompts.md"):
        with pytest.raises(PermissionError):
            assetgraph.picture_file(bad)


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
    for bad in ("Path/explored/nope.jpg", "../prompts.md", "Props/explored/../../prompts.md", ""):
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


def test_anchored_and_odd_names_are_refused_before_any_disk_access(world, monkeypatch):
    # Tor 2026-12-30: resolving "//host/share/x.png" on Windows opens a network connection (and can leak credentials),
    # and any web page can ask for it with an <img>; such names are refused as text, before resolve() or is_file()
    _links(world, _two_takes())
    from pathlib import Path as P

    def no_disk(*a, **k):
        raise AssertionError("the disk was touched")
    monkeypatch.setattr(P, "resolve", no_disk)
    monkeypatch.setattr(P, "is_file", no_disk)
    monkeypatch.setattr(assetgraph, "_listed", no_disk)
    for bad in ("//evil.example/share/x.png", "\\\\evil.example\\share\\x.png", "C:x.png", "C:/Windows/x.png", "/etc/x.png",
                "Props/explored/a.png:ads.png", "Props\\explored\\a.png", "Props/explored/../../x.png", "Props//explored/x.png",
                "Props/explored/./x.png", "Props/explored/x.txt", "", "a\x00.png", "x" * 500 + ".png"):
        with pytest.raises(PermissionError):
            assetgraph.picture_file(bad)


def test_use_this_one_records_a_decision_shows_being_recorded_and_can_be_undone(world):
    from kindling import replies
    from server import jobs
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 2, "by": "coordinator"}]))
    for node, take in (("lineup-path", 3), ("lineup-path", True), ("lineup-path", "2"), ("pick-path", 2), ("size-log", 1)):
        with pytest.raises(ValueError):
            assetgraph.pick_request(node, take)
    assert not replies.path().exists()
    out = assetgraph.pick_request("lineup-path", 1, "  the  barricade reads better ")
    ev = [json.loads(x) for x in (world / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert any(e["payload"].get("action") == "assetpick" and e["payload"].get("take") == 1 for e in ev)
    r = next(x for x in replies.entries() if x["id"] == out["reply_id"])
    assert r["kind"] == "decision" and r["target"] == "coordinator" and r["decides"] == "asset:lineup-path" and r["asset_take"] == 1
    assert r["text"] == "Use take 1 of the line-up (Beach and path): the barricade reads better"
    g = assetgraph.graph()
    pk = _n(g, "pick-path")
    assert pk["state"] == "recording" and pk["short"] == "Your pick" and pk["pending"]["take"] == 1
    assert 290 <= pk["pending"]["undo_left_s"] <= 300 and pk["notes"][0] == "You picked take 1, being recorded."
    assert not any("not confirmed" in x for x in pk["notes"]) and _fam(g)["for_you"] == 0
    jobs.undo(out["reply_id"])                                                        # Undo within the window
    pk = _n(assetgraph.graph(), "pick-path")
    assert pk["state"] == "waiting" and "pending" not in pk
    out = assetgraph.pick_request("lineup-path", 1, "the barricade reads better")
    # the coordinator records it with his words: the pick passes and "being recorded" goes
    _links(world, _two_takes(picks=[{"node": "lineup-path", "take": 2, "by": "coordinator"},
                                    {"node": "lineup-path", "take": 1, "by": "Steven", "note": "the barricade reads better"}]))
    pk = _n(assetgraph.graph(), "pick-path")
    assert pk["state"] == "passed" and pk["short"] == "Your pick" and "pending" not in pk
    # a sheet with two takes can be picked too; the sheet stays "made", its panel says being recorded
    (world / "World" / "Props" / "explored" / "sheet-log-b.png").write_bytes(JPEG)
    _links(world, {"pictures": [SHEET1, {"node": "sheet-log", "picture": "Props/explored/sheet-log-b.png", "take": 2}]})
    assert _n(assetgraph.graph(), "sheet-log")["choose"] == "sheet-log"
    assetgraph.pick_request("sheet-log", 1)
    sh = _n(assetgraph.graph(), "sheet-log")
    assert sh["state"] == "made" and sh["pending"]["take"] == 1


def test_a_look_verdict_after_a_failed_size_is_shown_greyed(world):
    _links(world, {"pictures": [SHEET1], "verdicts": [
        {"node": "sheet-log", "check": "size", "take": 1, "verdict": "fail", "by": "Theo"},
        {"node": "sheet-log", "check": "look", "take": 1, "verdict": "pass", "by": "Astrid"}]})
    look = _n(assetgraph.graph(), "look-log")
    assert look["state"] == "not-started" and look["verdict"]["void"] == "size check failed first"
    assert any("failed first" in x for x in look["notes"])


def test_a_take_without_a_number_is_not_guessed(world):
    _links(world, {"pictures": [{"node": "sheet-log", "picture": "Props/explored/sheet-log-a.png"}]})
    g = assetgraph.graph()
    assert _n(g, "sheet-log")["takes"] == [] and any("no take number" in p for p in g["problems"])


def test_size_and_look_are_checked_again_on_the_finished_mesh_in_the_game(world):
    # coordinator 2026-12-31: a model can still drift from its sheet, so both checks run again between clean-up and placed
    ex = world / "World" / "Props" / "explored"
    for f in ("model-log.png", "clean-log.png", "clean-log-b.png", "placed-log.png"):
        (ex / f).write_bytes(JPEG)
    model = {"node": "model-log", "picture": "Props/explored/model-log.png", "take": 1, "from": {"node": "sheet-log", "take": 1}}
    clean = {"node": "clean-log", "picture": "Props/explored/clean-log.png", "take": 1, "from": {"node": "model-log", "take": 1}}
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model]})))
    f = _fam(g)
    assert [s["kind"] for s in g["steps"]][-3:] == ["clean", "ingame", "placed"]
    edges = {(e["from"], e["to"]) for e in f["edges"]}
    assert ("clean-log", "ingame-log") in edges and ("ingame-log", "placed-log") in edges and ("clean-log", "placed-log") not in edges
    ig = _n(g, "ingame-log")
    assert ig["state"] == "not-started" and ig["who"] == "Theo, Astrid" and [c["check"] for c in ig["checks"]] == ["game-size", "game-look"]
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean]})))
    assert _n(g, "ingame-log")["state"] == "checking"
    # a sheet's own size and look verdicts never pass the in-game check
    sheet_ok = [{"node": "sheet-log", "check": c, "take": 1, "verdict": "pass", "by": b} for c, b in (("size", "Theo"), ("look", "Astrid"))]
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean], "verdicts": sheet_ok})))
    assert _n(g, "look-log")["state"] == "passed" and _n(g, "ingame-log")["state"] == "checking"
    size_ok = {"node": "clean-log", "check": "game-size", "take": 1, "verdict": "pass", "by": "Theo"}
    look_ok = {"node": "clean-log", "check": "game-look", "take": 1, "verdict": "pass", "by": "Astrid"}
    look_bad = dict(look_ok, verdict="fail", date="2026-12-31")
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean], "verdicts": sheet_ok + [size_ok]})))
    assert _n(g, "ingame-log")["state"] == "checking"          # size passed, the look still to come
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean], "verdicts": sheet_ok + [size_ok, look_bad]})))
    assert _n(g, "ingame-log")["state"] == "failed"
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean], "verdicts": sheet_ok + [size_ok, look_ok]})))
    assert _n(g, "ingame-log")["state"] == "passed" and [c["state"] for c in _n(g, "ingame-log")["checks"]] == ["passed", "passed"]
    # a new clean-up take needs both checks again
    clean2 = {"node": "clean-log", "picture": "Props/explored/clean-log-b.png", "take": 2, "from": {"node": "model-log", "take": 1}}
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean, clean2], "verdicts": sheet_ok + [size_ok, look_ok]})))
    assert _n(g, "ingame-log")["state"] == "checking"
    # placed before the in-game check passed: still in the game, and the box says so
    placed = {"node": "placed-log", "picture": "Props/explored/placed-log.png", "take": 1, "from": {"node": "clean-log", "take": 2}}
    g = assetgraph.graph(links=assetgraph.read_links(_links(world, {"pictures": [SHEET1, model, clean, clean2, placed], "verdicts": sheet_ok})))
    pl = _n(g, "placed-log")
    assert pl["state"] == "passed" and any("before its size and look were checked in the game" in x for x in pl["notes"])
    assert not g["problems"]
