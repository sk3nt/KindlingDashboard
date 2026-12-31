"""The Asset generation page (Steven 2026-12-30: "we should make a node-graph for asset generation", "on the development
dashboard", "create a section"). Read-only: no run buttons, no outside calls, no keys, no spend.

Where every building, structure and prop is on its way from picture to game, one graph per family, left to right:
  style pictures + prompt -> line-up -> picked line-up -> one sheet per object -> size check (Theo) -> look check (Astrid)
  -> 3D model -> clean-up, textures and collider -> size and look in the game (Theo, Astrid) -> placed in the world
The in-game check repeats both checks on the finished mesh, because a model can still drift from its sheet
(coordinator 2026-12-31): verdicts game-size and game-look on the clean-up's current take.
The picked line-up AND the style pictures feed every sheet; a sheet never feeds another sheet.

State comes from files, never from hand-typed status (coordinator 2026-12-30):
  - the prompts report (reports/style-sheets-prompts-2026-12-30.md, or KINDLING_ASSET_PROMPTS): the line-ups and sheets,
    their prompts and the pictures to attach;
  - the picture links (handover/asset-pictures.json, or KINDLING_ASSET_PICTURES), kept by the coordinator and Theo:
    families and objects, which picture is which take of which node, picks and verdicts, each row with who and when;
  - the pictures themselves (KindlingDiscovery/Production/World, or KINDLING_ASSET_WORLD), read only, never written;
  - the size cards (Theo's *.sheet.json), from the game checkout or else from git at KINDLING_ASSET_CARD_REF.
A picture that exists is "made", never a pass: a pass needs a recorded verdict (or, for a pick, Steven's own pick).
Anything that does not fit is "unknown", with the reason in the node's notes and the page's problems."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path, PurePosixPath

from server import engine  # noqa: F401  (engine on sys.path)

from kindling import jobview, replies  # noqa: E402

# the states a node can be in, in the words the page shows
STATES = {
    "not-started": "Not started",
    "ready": "Ready",                       # style pictures: every picture to attach is there (an input, not a check)
    "making": "Being made",
    "made": "Made, not checked",
    "waiting": "Waiting for you",
    "recording": "Being recorded",          # you picked a take on the page; the coordinator writes it into the links file
    "checking": "Waiting for a check",     # its input is there and no verdict is recorded (nobody records "checking")
    "passed": "Passed",
    "failed": "Failed",
    "unknown": "Unknown",
}
STEPS = [  # column, kind, label
    ("style", "Style pictures and prompt"),
    ("lineup", "Line-up"),
    ("pick", "Picked line-up"),
    ("sheet", "Sheet"),
    ("size", "Size check"),
    ("look", "Look check"),
    ("model", "3D model"),
    ("clean", "Clean-up, textures, collider"),
    ("ingame", "Size and look in the game"),
    ("placed", "Placed in the world"),
]
CHECK_OWNER = {"size": "Theo", "look": "Astrid", "ingame": "Theo, Astrid"}
GAME_CHECKS = ("game-size", "game-look")   # the in-game check: size (Theo), then look (Astrid), on the clean-up
STEP_OWNER = {"lineup": "You", "pick": "You", "sheet": "You", "model": "TRELLIS.2, not set up yet"}
# the short words a box shows (the panel shows the full state); the page speaks to Steven
SHORT = {"not-started": "Not started", "ready": "Ready", "making": "Being made", "made": "Made", "waiting": "For you",
         "recording": "Your pick", "checking": "To check", "passed": "Passed", "failed": "Failed", "unknown": "Unknown"}
NEW_FOLDERS = ("Props/explored", "Structures/explored")   # where Steven saves new pictures (the prompts report)


def new_since() -> float:
    """New, not sorted yet: pictures saved after this time (coordinator 2026-12-30: 16:00 that day)."""
    env = os.environ.get("KINDLING_ASSET_NEW_SINCE") or "2026-12-30T16:00:00"
    try:
        d = datetime.fromisoformat(env)
        return (d if d.tzinfo else d.astimezone()).timestamp()
    except ValueError:
        return 0.0
VERDICTS = {"pass": "passed", "passed": "passed", "fail": "failed", "failed": "failed"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}
FAMILY_NAMES = {"path": "Beach and path", "houses": "Houses", "house-parts": "House parts", "square": "Square",
                "castle": "Castle"}
GAME = Path(os.environ.get("KINDLING_GAME") or "D:/UnityProjects/KindlingDiscovery")


def world() -> Path:
    return Path(os.environ.get("KINDLING_ASSET_WORLD") or GAME / "Production" / "World")


def prompts_path() -> Path:
    env = os.environ.get("KINDLING_ASSET_PROMPTS")
    return Path(env) if env else jobview.shared_root() / "reports" / "style-sheets-prompts-2026-12-30.md"


def links_path() -> Path:
    env = os.environ.get("KINDLING_ASSET_PICTURES")
    return Path(env) if env else jobview.shared_root() / "handover" / "asset-pictures.json"


def _saved(p: Path) -> str | None:
    try:
        return datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(timespec="seconds")
    except OSError:
        return None


def _t(v) -> str:
    return v.strip() if isinstance(v, str) else ("" if v is None else str(v))


# --- the prompts report -------------------------------------------------------------------------------------------
def _cells(line: str) -> list:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read_prompts(p: Path | None = None) -> dict:
    """{lineups: {name: {family_text, attach}}, sheets: {name: {object, attach}}, lineup_prompt, sheet_prompt, error}.
    The two tables and the two pasted prompts, as written in the report."""
    p = p or prompts_path()
    out = {"path": str(p), "saved": _saved(p), "lineups": {}, "sheets": {}, "lineup_prompt": "", "sheet_prompt": ""}
    try:
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        return dict(out, error=f"the prompts report cannot be read: {type(exc).__name__}")
    step, quote_for = None, None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("## "):
            step = "lineups" if "line-up" in s.lower() else "sheets" if "sheet" in s.lower() else None
            continue
        if s.startswith("**LINE-UP**"):
            quote_for = "lineup_prompt"; continue
        if s.startswith("**SHEET**"):
            quote_for = "sheet_prompt"; continue
        if quote_for and s.startswith(">"):
            out[quote_for] = (out[quote_for] + " " + s.lstrip("> ").strip()).strip(); continue
        if quote_for and s and not s.startswith(">"):
            quote_for = None
        if s.startswith("|") and not re.fullmatch(r"\|[\s|:-]+\|", s) and (step or _cells(s)[0].lower() == "order"):
            c = _cells(s)
            if len(c) >= 4 and c[0].lower() == "order":        # the header says which table this is
                step = "lineups" if c[2].upper() == "FAMILY" else "sheets" if c[2].upper() == "OBJECT" else step
                continue
            if len(c) < 4 or not re.fullmatch(r"[a-z0-9-]+", c[1]):
                continue
            attach = [x.strip().strip("`").strip() for x in c[3].split(",") if x.strip().strip("`").strip()]   # in order
            if step == "lineups":
                out["lineups"][c[1]] = {"family_text": c[2], "attach": attach}
            else:
                out["sheets"][c[1]] = {"object": c[2], "attach": attach}
    return out


# --- the pictures (read only) --------------------------------------------------------------------------------------
def _find(name: str, root: Path, cache: dict) -> Path | None:
    """A picture named in the report: a path under World (with or without its folders), or a bare file name found once
    anywhere under World."""
    name = name.replace("\\", "/").strip()
    if name in cache:
        return cache[name]
    hit = None
    for cand in (root / name, root / "Structures" / name):
        if cand.is_file():
            hit = cand; break
    if hit is None and "/" not in name:
        found = sorted(root.rglob(name))
        hit = found[0] if len(found) == 1 else None
    elif hit is None:
        found = sorted(root.rglob(Path(name).name))
        tail = [f for f in found if f.as_posix().endswith("/" + name)]
        hit = tail[0] if len(tail) == 1 else None
    cache[name] = hit
    return hit


def _pic(rel: str, root: Path) -> dict:
    try:
        f = (root / rel).resolve() if rel else None
        ok = bool(f) and _inside(f, root) and f.is_file()
    except (OSError, ValueError):
        f, ok = None, False
    return {"picture": rel, "exists": ok, "image": ok and f.suffix.lower() in IMAGE_EXT,
            "name": Path(rel).name if rel else ""}


def _rel(f: Path | None, root: Path, asked: str) -> str:
    """A found picture as a path under World; a name that resolves outside World is not a picture of ours."""
    try:
        return f.resolve().relative_to(root.resolve()).as_posix() if f else asked
    except ValueError:
        return asked


def _inside(f: Path, root: Path) -> bool:
    try:
        f.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# --- the size cards -----------------------------------------------------------------------------------------------
def card_ref() -> str:
    return os.environ.get("KINDLING_ASSET_CARD_REF") or "theo/e01-sheet-cards"


def card_repo() -> Path:
    return Path(os.environ.get("KINDLING_ASSET_CARD_REPO") or jobview.shared_root() / "copies" / "work")


def read_card(rel: str) -> dict:
    """A size card: from the game checkout if it is there, else from git at card_ref(), read only."""
    if not rel:
        return {"error": "no size card named"}
    if ".." in Path(rel).parts or Path(rel).is_absolute() or not rel.endswith(".sheet.json"):
        return {"error": f"not a size card path ({rel})"}
    f = GAME / rel
    src, text = None, None
    try:
        if f.is_file():
            text, src = f.read_text(encoding="utf-8-sig"), str(f)
    except (OSError, UnicodeDecodeError):
        text = None
    if text is None:
        try:
            r = subprocess.run(["git", "-C", str(card_repo()), "-c", "safe.directory=*", "show", f"{card_ref()}:{rel}"],
                               capture_output=True, text=True, encoding="utf-8", timeout=10)
            if r.returncode == 0:
                text, src = r.stdout, f"{card_ref()}:{rel} (git)"
        except (OSError, subprocess.SubprocessError):
            pass
    if text is None:
        return {"error": f"size card not found ({rel})"}
    try:
        d = json.loads(text)
    except json.JSONDecodeError:
        return {"error": f"size card is not valid JSON ({rel})", "source": src}
    size = d.get("size_m") if isinstance(d.get("size_m"), dict) else None
    sheet = d.get("sheet") if isinstance(d.get("sheet"), dict) else {}
    return {"source": src, "id": _t(d.get("id")), "name": _t(d.get("name")), "size_m": size,
            "measured_size_m": sheet.get("measured_size_m"), "accepted": sheet.get("accepted"),
            "measured_from": _t(d.get("measured_from")), "collider": _t(d.get("collider"))}


# --- the picture links ----------------------------------------------------------------------------------------------
def read_links(p: Path | None = None) -> dict:
    p = p or links_path()
    out = {"path": str(p), "saved": _saved(p), "families": None, "pictures": [], "picks": [], "verdicts": [], "making": []}
    if not p.exists():
        return dict(out, missing=True)
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        return dict(out, error=f"the picture links cannot be read: {type(exc).__name__}")
    except json.JSONDecodeError as exc:
        return dict(out, error=f"the picture links are not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})")
    if not isinstance(d, dict):
        return dict(out, error="the picture links are not a JSON object")
    for k in ("pictures", "picks", "verdicts", "making"):
        v = d.get(k)
        out[k] = [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []
    if isinstance(d.get("families"), list):
        out["families"] = [f for f in d["families"] if isinstance(f, dict)]
    return out


# --- the graph ------------------------------------------------------------------------------------------------------
def _families(pr: dict, links: dict, problems: list) -> list:
    """The families: from the links file if it lists them, else one per line-up in the report, with the report's sheets
    that attach that line-up."""
    fams = []
    if links.get("families"):
        for f in links["families"]:
            fid = _t(f.get("id"))
            lineup = _t(f.get("lineup")) or (f"lineup-{fid}" if fid else "")
            if not fid:
                problems.append("a family in the picture links has no id; left out"); continue
            objs = []
            if not isinstance(f.get("objects") or [], list):
                problems.append(f"{fid}: \"objects\" is not a list; no objects shown")
            for o in (f.get("objects") if isinstance(f.get("objects"), list) else []):
                if not isinstance(o, dict) or not _t(o.get("id")):
                    problems.append(f"{fid}: an object with no id; left out"); continue
                oid = _t(o["id"])
                objs.append({"id": oid, "name": _t(o.get("name")) or oid, "sheet": _t(o.get("sheet")) or f"sheet-{oid}",
                             "card": _t(o.get("card"))})
            fams.append({"id": fid, "name": _t(f.get("name")) or FAMILY_NAMES.get(fid, fid), "lineup": lineup,
                         "style": [_t(x) for x in (f["style"] if isinstance(f.get("style"), list) else [f.get("style")]) if _t(x)] or None,
                         "objects": objs})
        return fams
    for lineup in pr.get("lineups", {}):
        fid = lineup[len("lineup-"):] if lineup.startswith("lineup-") else lineup
        objs = [{"id": s[len("sheet-"):] if s.startswith("sheet-") else s, "name": v["object"].split(",")[0],
                 "sheet": s, "card": ""} for s, v in pr.get("sheets", {}).items() if v["attach"][:1] == [lineup]]
        fams.append({"id": fid, "name": FAMILY_NAMES.get(fid, fid.replace("-", " ").capitalize()), "lineup": lineup,
                     "style": None, "objects": objs})
    return fams


def _rows(rows: list, node: str) -> list:
    return [r for r in rows if _t(r.get("node")) == node]


def _is_steven(r: dict) -> bool:
    return _t(r.get("by")).lower() == "steven"


def _winner(rows: list, problems: list, what: str):
    """The row that counts: Steven's latest (only with his own words in "note") beats anyone else's; else the latest
    row. A row that says Steven without his words is not counted as his (coordinator 2026-12-30)."""
    for r in rows:
        if _is_steven(r) and not _t(r.get("note")):
            problems.append(f"{what}: a row says Steven but has none of his words in \"note\"; not counted")
    his = [r for r in rows if _is_steven(r) and _t(r.get("note"))]
    others = [r for r in rows if not _is_steven(r)]
    return (his or others or [None])[-1]


def _takes(links: dict, node: str, root: Path, problems: list) -> list:
    out = []
    for r in _rows(links["pictures"], node):
        t = r.get("take")
        src = r.get("from") if isinstance(r.get("from"), dict) else None
        if not isinstance(t, int) or isinstance(t, bool):
            problems.append(f"{node}: the picture {_t(r.get('picture'))!r} says no take number; it is not counted")
            continue
        out.append(dict(_pic(_t(r.get("picture")), root), take=t,
                        by=_t(r.get("by")), date=_t(r.get("date")), note=_t(r.get("note")),
                        made_from={"node": _t(src.get("node")), "take": src.get("take")} if src else None))
    return out


def _latest(rows: list):
    return rows[-1] if rows else None


def _make_state(node: dict, links: dict) -> None:
    """A make step (line-up, sheet, model, clean-up, placed): its takes decide; a picture is "made", never a pass.
    The current take is the latest one there (a pick on the step, where there is one, is applied later)."""
    takes = node["takes"]
    there = [t for t in takes if t["exists"]]
    node["current"] = there[-1]["take"] if there else None
    if takes and not there:
        node["state"] = "unknown"
        node["notes"].append("every picture listed for this step is missing on disk")
    elif there:
        node["state"] = "made"
        if len(there) < len(takes):
            node["notes"].append(f"{len(takes) - len(there)} of {len(takes)} pictures listed are missing on disk")
    elif _rows(links["making"], node["id"]):
        m = _latest(_rows(links["making"], node["id"]))
        node["state"], node["who"] = "making", _t(m.get("by")) or node["who"]
    else:
        node["state"] = "not-started"


def _pick_state(node: dict, lineup: dict, links: dict, problems: list) -> None:
    """The picked line-up: only Steven's own pick is a pick; anyone else's is a suggestion waiting for him. The line-up
    itself stays "made": one decision, counted once (coordinator 2026-12-30)."""
    pk = _winner(_rows(links["picks"], lineup["id"]), problems, f"{lineup['id']} pick")
    takes = {t["take"]: t for t in lineup["takes"]}
    node["who"] = "You"
    node["takes"] = [t for t in lineup["takes"] if t["exists"]]   # every take, each with "Use this one" (2026-12-30)
    if node["takes"]:
        node["choose"] = lineup["id"]                              # a pick on the page is recorded on the line-up
    if not pk:
        if any(t["exists"] for t in lineup["takes"]):
            node["state"] = "waiting"
            node["notes"].append("Pick one of the takes.")
        else:
            node["state"] = "not-started"
        return
    take, by = pk.get("take"), _t(pk.get("by"))
    t = takes.get(take)
    node["pick"] = {"take": take, "by": by, "date": _t(pk.get("date")), "note": _t(pk.get("note")), "yours": _is_steven(pk)}
    if t is None or not t["exists"]:
        node["state"] = "unknown"
        node["notes"].append(f"The pick names take {take}, which is not a picture on disk.")
        problems.append(f"{lineup['id']}: the pick names take {take}, which is not there")
        return
    node["picked"] = t
    lineup["current"] = take
    if _is_steven(pk):
        node["state"] = "passed"
    else:
        node["state"] = "waiting"
        node["notes"].append(f"Picked by the {by or 'someone'}, not confirmed by you." if by.lower() == "coordinator"
                             else f"Picked by {by or 'someone'}, not confirmed by you.")


ASSET_KEY = "asset:"


def asked_picks(problems: list | None = None) -> dict:
    """The takes you picked on the page ("Use this one"): decision replies for the coordinator keyed asset:<step>. The
    latest one per step that you haven't undone; the coordinator writes it into the links file with asset_pictures.py."""
    try:
        recs = replies.entries()
    except Exception as exc:  # noqa: BLE001 - the replies are shown as unknown, the graph still shows
        if problems is not None:
            problems.append(f"your replies can't be read just now ({exc}), so picks made on this page don't show")
        return {}
    out: dict = {}
    for r in recs:
        if r.get("kind") == "decision" and str(r.get("decides") or "").startswith(ASSET_KEY) and r.get("status") != "withdrawn":
            out[r["decides"][len(ASSET_KEY):]] = r          # oldest first, so the latest wins
    return out


def _pending(nodes: list, asked: dict, problems: list) -> None:
    """A take you picked on the page and nobody has recorded yet: "You picked take 2, being recorded". Done once the
    links file has your pick of that take, or once the coordinator answers the reply."""
    now = datetime.now().astimezone()
    for n in nodes:
        target = n.get("choose")
        r = asked.get(target) if target else None
        if not r or r.get("status") == "answered":
            continue
        take = r.get("asset_take")
        mine = n.get("pick") if (n.get("pick") or {}).get("yours") else None
        if mine and mine.get("take") == take:
            continue
        try:
            age = (now - datetime.fromisoformat(r["ts"])).total_seconds()
        except (KeyError, TypeError, ValueError):
            age = replies.UNDO_S
        n["pending"] = {"take": take, "reply_id": r["id"], "status": r.get("status"), "ts": r.get("ts"),
                        "undo_left_s": max(0, int(replies.UNDO_S - age)) if r.get("status") == "open" else 0}
        n["notes"].insert(0, f"You picked take {take}, being recorded.")
        if n["kind"] == "pick":
            n["state"] = "recording"
            n["notes"][:] = [x for x in n["notes"] if x not in ("Pick one of the takes.",) and "not confirmed by you" not in x]


def pick_request(node: str, take, note: str = "") -> dict:
    """"Use this one" on the page (Steven token, through the dashboard's action route): one decision reply for the
    coordinator, keyed asset:<step>, that Steven can undo for UNDO_S while nobody has read it. Nothing is written into
    the links file here: the coordinator records it with tools/asset_pictures.py pick --by Steven --note <his words>."""
    if not isinstance(take, int) or isinstance(take, bool):
        raise ValueError("say which take (a number)")
    note = " ".join(str(note or "").split())[:1000]
    g = graph()
    hit = next(((f, n) for f in g["families"] for n in f["nodes"] if n.get("choose") == node), None)
    if hit is None:
        raise ValueError(f"{node!r} is not a step with takes to pick from: reload the page")
    f, n = hit
    if take not in [t["take"] for t in n["takes"] if t["exists"]]:
        raise ValueError(f"take {take} is not a picture of this step: reload the page")
    what = "the line-up" if n["kind"] == "pick" else f"the {n['label']} sheet"
    text = f"Use take {take} of {what} ({f['name']})" + (f": {note}" if note else "")
    rec = replies.add("decision", "coordinator", text, decides=ASSET_KEY + node, choice=f"Use take {take}",
                      ask=f"Asset generation, {f['name']}: which take of {what}?", card_kind="asset-pick",
                      options=[f"Use take {t['take']}" for t in n["takes"] if t["exists"]], asset_node=node, asset_take=take)
    from kindling import dashactions
    dashactions.log("assetpick", {"reply_id": rec["id"], "node": node, "take": take, "chars": len(note)})
    return {"reply_id": rec["id"], "node": node, "take": take, "text": text, "undo_s": replies.UNDO_S}


def _sheet_pick(sheet: dict, links: dict, problems: list) -> None:
    """A sheet with more than one take: a pick on it makes that take the current one (else the latest take)."""
    pk = _winner(_rows(links["picks"], sheet["id"]), problems, f"{sheet['id']} pick")
    if sum(1 for t in sheet["takes"] if t["exists"]) > 1:
        sheet["choose"] = sheet["id"]
    if pk and any(t["take"] == pk.get("take") and t["exists"] for t in sheet["takes"]):
        sheet["current"] = pk.get("take")
        sheet["pick"] = {"take": pk.get("take"), "by": _t(pk.get("by")), "date": _t(pk.get("date")),
                         "note": _t(pk.get("note")), "yours": _is_steven(pk)}
    elif pk:
        problems.append(f"{sheet['id']}: the pick names take {pk.get('take')}, which is not there")


def _check_state(node: dict, made: dict, links: dict, check: str, problems: list, after: dict | None = None) -> None:
    """A check (size by Theo, look by Astrid): only a verdict row on the sheet's CURRENT take counts. A verdict on an
    older take does not pass a new one; a verdict that names no take is unknown (coordinator 2026-12-30)."""
    rows = [r for r in _rows(links["verdicts"], made["id"]) if _t(r.get("check")).lower() == check]
    untaken = [r for r in rows if not isinstance(r.get("take"), int)]
    for _ in untaken:
        problems.append(f"{made['id']} {check} check: a verdict names no take; it counts for none")
    cur = made.get("current")
    v = _winner([r for r in rows if isinstance(r.get("take"), int) and r.get("take") == cur], problems,
                f"{made['id']} {check} check") if cur is not None else None
    if v and after is not None and after["state"] == "failed":
        # the look was judged on a sheet whose size check failed: shown, greyed, but it counts for nothing (2026-12-30)
        node["verdict"] = {"verdict": _t(v.get("verdict")), "by": _t(v.get("by")), "date": _t(v.get("date")),
                           "note": _t(v.get("note")), "take": v.get("take"), "void": f"{after['step'].lower()} failed first"}
        node["state"] = "not-started"
        node["notes"].append(f"The {after['step'].lower()} failed first; this verdict counts once the size passes.")
        return
    if v:
        st = VERDICTS.get(_t(v.get("verdict")).lower())
        node["verdict"] = {"verdict": _t(v.get("verdict")), "by": _t(v.get("by")), "date": _t(v.get("date")),
                           "note": _t(v.get("note")), "take": v.get("take")}
        node["who"] = "You" if _is_steven(v) else (_t(v.get("by")) or node["who"])
        if st:
            node["state"] = st
        else:
            node["state"] = "unknown"
            node["notes"].append(f"The verdict \"{_t(v.get('verdict'))}\" is neither pass nor fail.")
            problems.append(f"{made['id']} {check} check: verdict \"{_t(v.get('verdict'))}\" is neither pass nor fail")
        return
    older = sorted({r["take"] for r in rows if isinstance(r.get("take"), int) and r["take"] != cur})
    if untaken and not older:
        node["state"] = "unknown"
        node["notes"].append("A verdict is recorded without saying which take it is for.")
    elif made["state"] == "made" and after is not None and after["state"] != "passed":
        node["state"] = "not-started"
        node["notes"].append(f"Comes after the {after['step'].lower()}, which hasn't passed yet.")
    elif made["state"] == "made":
        node["state"] = "checking"
        if older:
            node["notes"].append(f"Verdicts are recorded for take {', '.join(map(str, older))} only; the current take is {cur}.")
    elif made["state"] == "unknown":
        node["state"] = "unknown"
        node["notes"].append("What it would check is unknown.")
    else:
        node["state"] = "not-started"


def _ingame_state(node: dict, clean: dict, links: dict, problems: list) -> None:
    """Size and look in the game: both checks again on the clean-up's CURRENT take (the finished mesh, textures and
    collider in the game), size first, as on the sheet. Passed only when both passed; failed when either failed."""
    size = dict(node, id=node["id"] + "#size", step="Size in the game", notes=[], state="unknown")
    look = dict(node, id=node["id"] + "#look", step="Look in the game", notes=[], state="unknown")
    _check_state(size, clean, links, "game-size", problems)
    _check_state(look, clean, links, "game-look", problems, after=size)
    node["checks"] = [{"check": c, "label": x["step"], "state": x["state"], "verdict": x.get("verdict")}
                      for c, x in zip(GAME_CHECKS, (size, look))]
    for x in (size, look):
        node["notes"] += [f"{x['step']}: {t}" for t in x["notes"]]
    states = (size["state"], look["state"])
    if "failed" in states:
        node["state"] = "failed"
    elif states == ("passed", "passed"):
        node["state"] = "passed"
    elif "unknown" in states:
        node["state"] = "unknown"
    elif "checking" in states:
        node["state"] = "checking"
    else:
        node["state"] = "not-started"


def _from_state(node: dict, source: dict) -> None:
    """A 3D model, clean-up or placement names what it was made from (step and take): a newer source marks it."""
    cur = node.get("current")
    t = next((x for x in node["takes"] if x["take"] == cur), None)
    if not t:
        return
    mf = t.get("made_from")
    if not mf:
        node["notes"].append(f"It doesn't say which {source['step'].lower()} it was made from.")
    elif mf["node"] != source["id"] or mf["take"] != source.get("current"):
        node["stale"] = True
        node["notes"].append(f"Made from an older {source['step'].lower()} (take {mf['take']}; it is now take {source.get('current')}).")


def _node(nid: str, kind: str, family: str, label: str, obj: str | None = None) -> dict:
    return {"id": nid, "kind": kind, "family": family, "object": obj, "label": label, "step": dict(STEPS)[kind],
            "state": "unknown", "who": STEP_OWNER.get(kind) or CHECK_OWNER.get(kind) or "", "takes": [], "notes": [],
            "attach": [], "prompt": "", "card": None, "verdict": None, "pick": None}


_LAST_GOOD: dict = {}


def prompts_now() -> dict:
    """The report, read at every load; if it can't be read or holds no line-ups, the last good list with a note."""
    pr = read_prompts()
    if not pr.get("error") and pr["lineups"]:
        _LAST_GOOD["pr"] = pr                              # one assignment: safe across the server's threads
        return pr
    why = pr.get("error") or "the prompts report lists no line-ups just now"
    good = _LAST_GOOD.get("pr")
    if good:
        return dict(good, error=None, stale=f"{why}; showing the list from the report as saved {good.get('saved')}")
    return pr


def tray(links: dict, root: Path) -> list:
    """Pictures in Props/explored and Structures/explored that no row names and that are newer than new_since():
    Steven saves them under Gemini's names and expects to see them (coordinator 2026-12-30)."""
    named = {_t(r.get("picture")) for k in ("pictures",) for r in links.get(k, [])}
    since, out = new_since(), []
    for d in NEW_FOLDERS:
        folder = root / d
        try:
            files = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in IMAGE_EXT]
        except OSError:
            continue
        for f in files:
            rel = f"{d}/{f.name}"
            try:
                mt = f.stat().st_mtime
            except OSError:
                continue
            if rel not in named and mt > since:
                out.append({"picture": rel, "name": f.name, "saved": datetime.fromtimestamp(mt).astimezone().isoformat(timespec="seconds"), "_t": mt})
    out.sort(key=lambda x: -x.pop("_t"))
    return out


def graph(pr: dict | None = None, links: dict | None = None) -> dict:
    pr = pr if pr is not None else prompts_now()
    links = links if links is not None else read_links()
    root = world()
    problems, cache = [], {}
    if pr.get("error"):
        problems.append(pr["error"])
    if pr.get("stale"):
        problems.append(pr["stale"])
    if links.get("error"):
        problems.append(links["error"])
    known_nodes = set()
    families = []
    asked = asked_picks(problems)
    for fam in _families(pr, links, problems):
        fid, lu = fam["id"], fam["lineup"]
        lrep = pr.get("lineups", {}).get(lu)
        nodes, edges = [], []
        style = _node(f"style-{fid}", "style", fid, "Style pictures and prompt")
        names = fam["style"] or (lrep or {}).get("attach") or []
        for n in names:
            f = _find(n, root, cache)
            style["attach"].append(dict(_pic(_rel(f, root, n), root), asked=n))
        style["prompt"] = (pr.get("lineup_prompt") or "").replace("[FAMILY]", (lrep or {}).get("family_text") or "[FAMILY]")
        if not lrep:
            style["notes"].append(f"{lu} is not in the prompts report.")
        miss = [a["asked"] for a in style["attach"] if not a["exists"]]
        if not style["attach"]:
            style["state"] = "unknown"; style["notes"].append("no pictures to attach are named")
        elif miss:
            style["state"] = "unknown"; style["notes"].append("not found under Production/World: " + ", ".join(miss))
        else:
            style["state"] = "ready"
        style["who"] = ""
        lineup = _node(lu, "lineup", fid, "Line-up")
        lineup["takes"] = _takes(links, lu, root, problems)
        lineup["prompt"] = style["prompt"]
        lineup["attach"] = style["attach"]
        _make_state(lineup, links)
        pick = _node(f"pick-{fid}", "pick", fid, "Picked line-up")
        _pick_state(pick, lineup, links, problems)
        nodes += [style, lineup, pick]
        edges += [(style["id"], lineup["id"]), (lineup["id"], pick["id"])]
        for o in fam["objects"]:
            oid, srep = o["id"], pr.get("sheets", {}).get(o["sheet"])
            sheet = _node(o["sheet"], "sheet", fid, o["name"], oid)
            sheet["takes"] = _takes(links, o["sheet"], root, problems)
            if srep:
                sheet["prompt"] = (pr.get("sheet_prompt") or "").replace("[OBJECT]", srep["object"])
                pt = pick.get("picked") or {}
                sheet["attach"] = [{"node": lu, "name": "the picked line-up", "picture": pt.get("picture", ""),
                                    "exists": bool(pt.get("exists")), "image": bool(pt.get("image"))}]
                for n in srep["attach"][1:]:
                    f = _find(n, root, cache)
                    sheet["attach"].append(dict(_pic(_rel(f, root, n), root), asked=n))
            else:
                sheet["notes"].append("no sheet prompt in the report yet")
            _make_state(sheet, links)
            _sheet_pick(sheet, links, problems)
            if o["card"]:
                sheet["card"] = read_card(o["card"])
            size = _node(f"size-{oid}", "size", fid, "Size check", oid)
            size["card"] = sheet["card"]
            _check_state(size, sheet, links, "size", problems)
            look = _node(f"look-{oid}", "look", fid, "Look check", oid)
            _check_state(look, sheet, links, "look", problems, after=size)
            model = _node(f"model-{oid}", "model", fid, "3D model", oid)
            model["takes"] = _takes(links, f"model-{oid}", root, problems); _make_state(model, links); _from_state(model, sheet)
            clean = _node(f"clean-{oid}", "clean", fid, "Clean-up, textures, collider", oid)
            clean["takes"] = _takes(links, f"clean-{oid}", root, problems); _make_state(clean, links); _from_state(clean, model)
            ingame = _node(f"ingame-{oid}", "ingame", fid, "Size and look in the game", oid)
            _ingame_state(ingame, clean, links, problems)
            placed = _node(f"placed-{oid}", "placed", fid, "Placed in the world", oid)
            placed["takes"] = _takes(links, f"placed-{oid}", root, problems); _make_state(placed, links); _from_state(placed, clean)
            if placed["state"] == "not-started" and clean["state"] not in ("not-started",):
                placed["state"] = "unknown"; placed["notes"].append("The dashboard doesn't read the game's scenes yet.")
            elif placed["state"] == "made":
                placed["state"] = "passed"                     # a recorded placement is the object in the game
            if placed["state"] == "passed" and ingame["state"] != "passed":
                placed["notes"].append("Placed before its size and look were checked in the game.")
            for n in (sheet, size, look, model, clean, ingame, placed):
                n["object_name"] = o["name"]
            nodes += [sheet, size, look, model, clean, ingame, placed]
            edges += [(pick["id"], sheet["id"]), (style["id"], sheet["id"]), (sheet["id"], size["id"]),
                      (size["id"], look["id"]), (look["id"], model["id"]), (model["id"], clean["id"]),
                      (clean["id"], ingame["id"]), (ingame["id"], placed["id"])]
        known_nodes |= {n["id"] for n in nodes}
        _pending(nodes, asked, problems)
        for n in nodes:
            n["state_label"] = STATES[n["state"]]
            # the pick box: "Pick one" while it waits for you, "Your pick" once you have picked (coordinator 2026-12-30)
            n["short"] = ({"waiting": "Pick one", "passed": "Your pick"}.get(n["state"]) if n["kind"] == "pick" else None) or SHORT[n["state"]]
        counts = {}
        for n in nodes:
            counts[n["state"]] = counts.get(n["state"], 0) + 1
        families.append({"id": fid, "name": fam["name"], "lineup": lu, "objects": len(fam["objects"]), "nodes": nodes,
                         "edges": [{"from": a, "to": b} for a, b in edges], "counts": counts,
                         "for_you": counts.get("waiting", 0),
                         "in_game": sum(1 for n in nodes if n["kind"] == "placed" and n["state"] == "passed")})
    for k in ("pictures", "picks", "verdicts", "making"):
        for r in links.get(k, []):
            node = _t(r.get("node"))
            if node and node not in known_nodes:
                problems.append(f"the picture links name a step that isn't in any graph: \"{node}\" ({k})")
    return {"ok": True, "families": families, "states": STATES, "new": tray(links, root), "steps": [{"kind": k, "label": l} for k, l in STEPS],
            "problems": problems, "world": str(root),
            "sources": {"prompts": {"path": pr.get("path"), "saved": pr.get("saved")},
                        "links": {"path": links.get("path"), "saved": links.get("saved"), "missing": bool(links.get("missing"))},
                        "cards": {"repo": str(card_repo()), "ref": card_ref()}}}


_LISTED: dict = {"at": 0.0, "key": None, "set": set()}


def _listed(root: Path) -> set:
    """The pictures the graph lists, kept 10 s (each request used to rebuild the whole graph: Tor 2026-12-30)."""
    key = (str(root), _saved(links_path()), _saved(prompts_path()))
    if _LISTED["key"] != key or time.time() - _LISTED["at"] > 10:
        out = set()
        for fam in graph()["families"]:
            for n in fam["nodes"]:
                for x in n["takes"] + n["attach"]:
                    if x.get("exists") and x.get("image"):
                        out.add(x["picture"])           # names as text: compared before any disk access
        _LISTED.update(at=time.time(), key=key, set=out)
    return _LISTED["set"]


def _plain(rel: str) -> PurePosixPath | None:
    """A served picture's name, checked as text before anything touches the disk (Tor 2026-12-30): forward slashes, no
    drive, root, UNC prefix, colon (drives, NTFS streams), backslash, NUL, empty or ".." part, an image suffix."""
    if not isinstance(rel, str) or not rel or len(rel) > 400 or any(c in rel for c in ':\\\x00') or rel.startswith("/"):
        return None
    pp = PurePosixPath(rel)
    if pp.is_absolute() or any(part in ("", ".", "..") for part in rel.split("/")) or pp.suffix.lower() not in IMAGE_EXT:
        return None
    return pp


def picture_file(rel: str) -> Path:
    """A picture the graph lists (a take or a picture to attach), or an image file directly in Props/explored or
    Structures/explored (the tray). The name is checked as text first (no disk access for anything else), then
    resolved, and must stay inside World; PermissionError for anything else."""
    pp = _plain(rel)
    if pp is None:
        raise PermissionError("not a picture the asset graph lists")
    root = world()
    in_tray = str(pp.parent) in NEW_FOLDERS
    try:
        if not in_tray and rel not in _listed(root):
            raise PermissionError("not a picture the asset graph lists")
        f = (root / rel).resolve()
        ok = _inside(f, root) and f.is_file() and (not in_tray or any(f.parent == (root / d).resolve() for d in NEW_FOLDERS))
    except PermissionError:
        raise
    except Exception as exc:  # noqa: BLE001 - a malformed name or a graph error is a refusal, not a dropped request
        raise PermissionError("not a picture the asset graph lists") from exc
    if not ok:
        raise PermissionError("not a picture under Production/World")
    return f
