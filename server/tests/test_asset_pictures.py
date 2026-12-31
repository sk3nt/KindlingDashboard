"""tools/asset_pictures.py (coordinator 2026-12-30: "Two people write this file"): checks the step and take, appends one
row through a lock, a temporary file and a rename, and keeps Steven's name for his own words."""
import json
import sys
import threading
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE)); sys.path.insert(0, str(SITE / "tools")); sys.path.insert(0, str(Path(__file__).parent))

import asset_pictures as ap  # noqa: E402
from test_assetgraph import JPEG, world  # noqa: E402,F401  (the same small World and report)

from server import assetgraph  # noqa: E402


def _run(tmp, *args):
    return ap.main(["--file", str(tmp / "asset-pictures.json"), *args])


def _rows(tmp):
    return json.loads((tmp / "asset-pictures.json").read_text(encoding="utf-8"))


def test_add_pick_verdict_and_what_is_refused(world, capsys):
    assert _run(world, "add-picture", "--node", "lineup-path", "--picture", "Props/explored/Gemini_Generated_Image.jpeg", "--by", "Theo") == 0
    assert _run(world, "add-picture", "--node", "lineup-path", "--picture", "Props/explored/Gemini_Generated_Image (1).jpeg", "--by", "Theo") == 0
    d = _rows(world)
    assert [(r["take"], r["picture"]) for r in d["pictures"]] == [(1, "Props/explored/Gemini_Generated_Image.jpeg"), (2, "Props/explored/Gemini_Generated_Image (1).jpeg")]
    assert not list(world.glob("asset-pictures.json*.tmp")) and not (world / "asset-pictures.json.lock").exists()
    refused = [
        ("add-picture", "--node", "lineup-path", "--picture", "Props/explored/Gemini_Generated_Image.jpeg", "--by", "Theo"),   # same picture twice
        ("add-picture", "--node", "lineup-path", "--picture", "Props/explored/nope.jpeg", "--by", "Theo"),                     # no such file
        ("add-picture", "--node", "lineup-path", "--picture", "../prompts.md", "--by", "Theo"),                               # outside World
        ("add-picture", "--node", "size-log", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo"),                  # a check takes no picture
        ("add-picture", "--node", "lineup-nowhere", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo"),            # no such step
        ("pick", "--node", "lineup-path", "--take", "3", "--by", "coordinator"),                                               # no take 3
        ("pick", "--node", "lineup-path", "--take", "1", "--by", "Steven"),                                                    # Steven without his words
        ("verdict", "--node", "sheet-log", "--take", "1", "--check", "size", "--verdict", "pass", "--by", "Theo"),              # sheet has no take 1
    ]
    for args in refused:
        assert _run(world, *args) == 2, args
    assert "refused:" in capsys.readouterr().err
    assert len(_rows(world)["pictures"]) == 2 and _rows(world)["picks"] == []
    assert _run(world, "pick", "--node", "lineup-path", "--take", "2", "--by", "coordinator", "--note", "Steven hasn't confirmed it") == 0
    assert _run(world, "pick", "--node", "lineup-path", "--take", "1", "--by", "Steven", "--note", "the first one, the barricade is better") == 0
    assert _run(world, "add-picture", "--node", "sheet-log", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo") == 0
    assert _run(world, "verdict", "--node", "sheet-log", "--take", "1", "--check", "size", "--verdict", "pass", "--by", "Theo") == 0
    assert _rows(world)["verdicts"][0]["take"] == 1
    g = assetgraph.graph(links=assetgraph.read_links(world / "asset-pictures.json"))
    pk = next(n for f in g["families"] for n in f["nodes"] if n["id"] == "pick-path")
    size = next(n for f in g["families"] for n in f["nodes"] if n["id"] == "size-log")
    assert pk["state"] == "passed" and pk["pick"]["take"] == 1 and size["state"] == "passed"


def test_a_model_names_the_sheet_it_was_made_from(world):
    (world / "World" / "Props" / "explored" / "model-log.png").write_bytes(JPEG)
    assert _run(world, "add-picture", "--node", "sheet-log", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo") == 0
    assert _run(world, "add-picture", "--node", "model-log", "--picture", "Props/explored/model-log.png", "--by", "Theo") == 2
    assert _run(world, "add-picture", "--node", "model-log", "--picture", "Props/explored/model-log.png", "--by", "Theo",
                "--from-node", "sheet-barricade", "--from-take", "1") == 2                          # another object's sheet
    assert _run(world, "add-picture", "--node", "model-log", "--picture", "Props/explored/model-log.png", "--by", "Theo",
                "--from-node", "sheet-log", "--from-take", "1") == 0
    assert _rows(world)["pictures"][-1]["from"] == {"node": "sheet-log", "take": 1}


def test_two_writers_at_once_lose_no_row(world):
    for i in range(6):
        (world / "World" / "Props" / "explored" / f"t{i}.png").write_bytes(JPEG)
    errs = []

    def add(i):
        try:
            assert _run(world, "add-picture", "--node", "sheet-log", "--picture", f"Props/explored/t{i}.png", "--by", "Theo", "--take", str(10 + i)) == 0
        except AssertionError as exc:   # noqa: PERF203
            errs.append(exc)
    ts = [threading.Thread(target=add, args=(i,)) for i in range(6)]
    [t.start() for t in ts]; [t.join(60) for t in ts]
    assert not errs and sorted(r["take"] for r in _rows(world)["pictures"]) == [10, 11, 12, 13, 14, 15]


def test_a_stale_lock_is_broken_and_a_fresh_one_is_waited_for(world, monkeypatch, capsys):
    import os
    import time
    lock = world / "asset-pictures.json.lock"
    lock.write_text("4242\n"); old = time.time() - 600; os.utime(lock, (old, old))      # a writer that died
    assert _run(world, "add-picture", "--node", "sheet-log", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo") == 0
    assert not lock.exists() and not list(world.glob("*.stale"))
    lock.write_text("4243\n")                                                               # someone is writing now
    monkeypatch.setattr(ap, "LOCK_WAIT_S", 0.5)
    (world / "World" / "Props" / "explored" / "t9.png").write_bytes(JPEG)
    assert _run(world, "add-picture", "--node", "sheet-log", "--picture", "Props/explored/t9.png", "--by", "Theo") == 2
    assert lock.read_text() == "4243\n" and len(_rows(world)["pictures"]) == 1             # the fresh lock is left alone
    lock.unlink()
    assert _run(world, "add-picture", "--node", "lineup-path", "--picture", "C:/Windows/win.ini", "--by", "Theo") == 2
    assert "not a picture name" in capsys.readouterr().err


def test_a_writer_never_removes_a_lock_that_is_not_its_own(world):
    lk = ap._Lock(world / "asset-pictures.json")
    with lk:
        lk.p.write_text("someone else\n")                                               # broken and retaken meanwhile
    assert lk.p.read_text() == "someone else\n"
    lk.p.unlink()


def test_the_in_game_checks_are_recorded_on_the_clean_up(world, capsys):
    ex = world / "World" / "Props" / "explored"
    for f in ("model-log.png", "clean-log.png"):
        (ex / f).write_bytes(JPEG)
    assert _run(world, "add-picture", "--node", "sheet-log", "--picture", "Props/explored/sheet-log-a.png", "--by", "Theo") == 0
    assert _run(world, "add-picture", "--node", "model-log", "--picture", "Props/explored/model-log.png", "--by", "Theo",
                "--from-node", "sheet-log", "--from-take", "1") == 0
    assert _run(world, "add-picture", "--node", "clean-log", "--picture", "Props/explored/clean-log.png", "--by", "Theo",
                "--from-node", "model-log", "--from-take", "1") == 0
    assert _run(world, "verdict", "--node", "sheet-log", "--take", "1", "--check", "game-size", "--verdict", "pass", "--by", "Theo") == 2
    assert _run(world, "verdict", "--node", "clean-log", "--take", "1", "--check", "size", "--verdict", "pass", "--by", "Theo") == 2
    assert _run(world, "verdict", "--node", "ingame-log", "--take", "1", "--check", "game-size", "--verdict", "pass", "--by", "Theo") == 2
    assert _run(world, "verdict", "--node", "clean-log", "--take", "1", "--check", "game-size", "--verdict", "pass", "--by", "Theo") == 0
    assert _run(world, "verdict", "--node", "clean-log", "--take", "1", "--check", "game-look", "--verdict", "pass", "--by", "Astrid") == 0
    g = assetgraph.graph(links=assetgraph.read_links(world / "asset-pictures.json"))
    ig = next(n for f in g["families"] for n in f["nodes"] if n["id"] == "ingame-log")
    assert ig["state"] == "passed"
