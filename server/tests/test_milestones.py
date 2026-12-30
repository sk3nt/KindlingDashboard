"""The Milestones page (Steven 2026-12-30): server/milestones.py reads handover/milestones.json and never writes it."""
import json
import sys
import threading
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SITE))

from server import app, milestones  # noqa: E402

SAMPLE = SITE / "server" / "sample" / "milestones.sample.json"


def _write(tmp_path, d) -> Path:
    p = tmp_path / "milestones.json"
    p.write_text(d if isinstance(d, str) else json.dumps(d), encoding="utf-8")
    return p


def test_the_sample_reads_in_order_with_counts_from_done_when_only():
    d = milestones.read(SAMPLE)
    assert d["ok"] and d["sample"] and not d["problems"] and d["saved"]
    assert [m["id"] for m in d["milestones"]] == ["m1", "m2", "m3", "m4"] and d["active"] == "m2"
    m2 = d["milestones"][1]
    assert (m2["done"], m2["total"], m2["tasks_done"], m2["tasks_total"]) == (3, 7, 1, 5)
    assert [t["rank"] for t in d["tasks"]] == [1, 2, 3, 4, 5, 6]
    film = next(t for t in d["tasks"] if t["id"] == "T132")
    assert film["depends_open"] == ["T125", "T130"] and film["milestone_name"] == "SAMPLE One playable valley"
    assert not any("%" in json.dumps(m) for m in d["milestones"])          # no percentages, only "n of m"


def test_rank_order_is_the_file_rank_not_file_order_and_odd_entries_are_named(tmp_path):
    p = _write(tmp_path, {"updated": "2026-12-30", "goal": "slice", "milestones": [
        {"id": "b", "order": 2, "name": "Two", "status": "active", "done_when": [{"text": "x", "done": True}, "y", {}]},
        {"id": "a", "order": 1, "name": "One", "status": "finished", "done_when": []},
        {"id": "c", "order": 3, "name": "Three", "status": "active"}],
        "tasks": [{"rank": 3, "id": "t3", "title": "Third", "milestone": "b", "status": "now", "effort": "m"},
                  {"rank": 1, "id": "t1", "title": "First", "milestone": "zz", "status": "doing"},
                  {"rank": 1, "id": "t1b", "title": "Also first", "milestone": "b", "status": "next"},
                  {"id": "t9", "title": "No rank", "milestone": "b", "status": "next", "depends_on": "t3"}]})
    d = milestones.read(p)
    assert d["ok"] and [m["id"] for m in d["milestones"]] == ["a", "b", "c"] and d["active"] == "b"
    assert d["milestones"][0]["status"] == "later"                         # an unknown status never reads as done
    b = d["milestones"][1]
    assert (b["done"], b["total"]) == (1, 2) and b["done_when"][1] == {"text": "y", "done": False}
    assert [t["id"] for t in d["tasks"]] == ["t1", "t1b", "t3", "t9"]
    assert d["tasks"][0]["status"] == "next" and d["tasks"][2]["effort"] == "M"
    assert d["tasks"][3]["depends_on"] == ["t3"] and d["tasks"][3]["depends_open"] == ["t3"]
    text = " | ".join(d["problems"])
    for bit in ("status \"finished\"", "status \"doing\"", "milestone zz is not in", "share a rank", "No rank has no rank",
                "more than one milestone is marked active", "done-when entry has no text"):
        assert bit in text, bit


def test_a_missing_broken_or_wrong_shape_file_says_why_and_when_it_was_saved(tmp_path):
    gone = milestones.read(tmp_path / "nope.json")
    assert "not there yet" in gone["error"] and gone["saved"] is None and gone["path"].endswith("nope.json")
    bad = milestones.read(_write(tmp_path, '{"milestones": [\n  {"id": "m1",,}\n]}'))
    assert "not valid JSON (line 2" in bad["error"] and bad["saved"]
    for d, why in (([1, 2], "not a JSON object"), ({"milestones": []}, "lists no milestones"),
                   ({"milestones": "m1"}, "lists no milestones")):
        assert why in milestones.read(_write(tmp_path, d))["error"]
    none = milestones.read(_write(tmp_path, {"milestones": [{"id": "m1", "name": "One", "status": "done"}]}))
    assert none["ok"] and none["active"] is None and none["tasks"] == [] and "lists no tasks" in " ".join(none["problems"])


def test_the_route_serves_the_file_read_only_and_makes_no_ask(tmp_path, monkeypatch):
    p = _write(tmp_path, SAMPLE.read_text(encoding="utf-8"))
    before = p.read_bytes()
    monkeypatch.setenv("KINDLING_MILESTONES", str(p))
    s = app.make_server(0, stream_every=0.2)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{s.server_address[1]}/api/milestones", timeout=15) as r:
            d = json.loads(r.read())
    finally:
        s.shutdown()
    assert d["ok"] and d["path"] == str(p) and d["active"] == "m2" and p.read_bytes() == before
    src = (SITE / "shared" / "milestones.js").read_text(encoding="utf-8")
    assert "/api/action/" not in src and "method:'POST'" not in src and "milestones" not in (SITE / "server" / "jobs.py").read_text(encoding="utf-8")
