"""The Asset generation page (Steven 2026-12-30: "we should make a node-graph for asset generation", "on the development
dashboard", "create a section"). Read-only: no run buttons, no outside calls, no keys, no spend.

Where every building, structure and prop is on its way from picture to game, one graph per family, left to right:
  style pictures + prompt -> line-up -> picked line-up -> one sheet per object -> size check (Theo) -> look check (Astrid)
  -> 3D model -> clean-up, textures and collider -> placed in the world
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
from datetime import datetime
from pathlib import Path

from server import engine  # noqa: F401  (engine on sys.path)

from kindling import jobview  # noqa: E402

# the states a node can be in, in the words the page shows
STATES = {
    "not-started": "Not started",
    "ready": "Ready",                       # style pictures: every picture to attach is there (an input, not a check)
    "making": "Being made",
    "made": "Made, not checked",
    "waiting": "Waiting for Steven",
    "checking": "Being checked",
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
    ("placed", "Placed in the world"),
]
CHECK_OWNER = {"size": "Theo", "look": "Astrid"}
STEP_OWNER = {"lineup": "Steven", "pick": "Steven", "sheet": "Steven", "model": "TRELLIS.2, not set up yet"}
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
    f = (root / rel).resolve() if rel else None
    ok = bool(f) and f.is_file() and _inside(f, root)
    return {"picture": rel, "exists": ok, "image": ok and f.suffix.lower() in IMAGE_EXT,
            "name": Path(rel).name if rel else ""}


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
            for o in f.get("objects") or []:
                if not isinstance(o, dict) or not _t(o.get("id")):
                    problems.append(f"{fid}: an object with no id; left out"); continue
                oid = _t(o["id"])
                objs.append({"id": oid, "name": _t(o.get("name")) or oid, "sheet": _t(o.get("sheet")) or f"sheet-{oid}",
                             "card": _t(o.get("card"))})
            fams.append({"id": fid, "name": _t(f.get("name")) or FAMILY_NAMES.get(fid, fid), "lineup": lineup,
                         "style": [_t(x) for x in f.get("style") or [] if _t(x)] or None, "objects": objs})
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


def _takes(links: dict, node: str, root: Path) -> list:
    out = []
    for i, r in enumerate(_rows(links["pictures"], node)):
        t = r.get("take")
        out.append(dict(_pic(_t(r.get("picture")), root), take=t if isinstance(t, int) else i + 1,
                        by=_t(r.get("by")), date=_t(r.get("date")), note=_t(r.get("note"))))
    return out


def _latest(rows: list):
    return rows[-1] if rows else None


def _make_state(node: dict, links: dict) -> None:
    """A make step (line-up, sheet, model, clean-up): its takes decide; a picture is "made", never a pass."""
    takes = node["takes"]
    there = [t for t in takes if t["exists"]]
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
    pk = _latest(_rows(links["picks"], lineup["id"]))
    takes = {t["take"]: t for t in lineup["takes"]}
    if not pk:
        node["state"] = "waiting" if any(t["exists"] for t in lineup["takes"]) else "not-started"
        if node["state"] == "waiting":
            node["notes"].append("no take picked yet")
            lineup["state"], lineup["who"] = "waiting", "Steven"
            lineup["notes"].append("Steven picks one of the takes")
        return
    take, by = pk.get("take"), _t(pk.get("by"))
    t = takes.get(take)
    node["pick"] = {"take": take, "by": by, "date": _t(pk.get("date")), "note": _t(pk.get("note"))}
    if t is None or not t["exists"]:
        node["state"] = "unknown"
        node["notes"].append(f"the pick names take {take}, which is not a picture on disk")
        problems.append(f"{lineup['id']}: the pick names take {take}, which is not there")
        return
    node["takes"] = [t]
    if by.lower() == "steven":
        node["state"], node["who"] = "passed", "Steven"
    else:
        node["state"], node["who"] = "waiting", "Steven"
        node["notes"].append(f"{by or 'someone'}'s pick; Steven hasn't confirmed it")
    lineup_state = node["state"]
    if lineup["state"] == "made":
        lineup["state"] = "passed" if lineup_state == "passed" else "waiting"


def _check_state(node: dict, made: dict, links: dict, check: str, problems: list) -> None:
    rows = [r for r in _rows(links["verdicts"], made["id"]) if _t(r.get("check")).lower() == check]
    v = _latest(rows)
    if v:
        st = VERDICTS.get(_t(v.get("verdict")).lower())
        node["verdict"] = {"verdict": _t(v.get("verdict")), "by": _t(v.get("by")), "date": _t(v.get("date")),
                           "note": _t(v.get("note"))}
        node["who"] = _t(v.get("by")) or node["who"]
        if st:
            node["state"] = st
        else:
            node["state"] = "unknown"
            node["notes"].append(f"the verdict \"{_t(v.get('verdict'))}\" is neither pass nor fail")
            problems.append(f"{made['id']} {check} check: verdict \"{_t(v.get('verdict'))}\" is neither pass nor fail")
    elif made["state"] in ("made",):
        node["state"] = "checking"
    elif made["state"] == "unknown":
        node["state"] = "unknown"
        node["notes"].append("what it would check is unknown")
    else:
        node["state"] = "not-started"


def _node(nid: str, kind: str, family: str, label: str, obj: str | None = None) -> dict:
    return {"id": nid, "kind": kind, "family": family, "object": obj, "label": label, "step": dict(STEPS)[kind],
            "state": "unknown", "who": STEP_OWNER.get(kind) or CHECK_OWNER.get(kind) or "", "takes": [], "notes": [],
            "attach": [], "prompt": "", "card": None, "verdict": None, "pick": None}


def graph(pr: dict | None = None, links: dict | None = None) -> dict:
    pr = pr if pr is not None else read_prompts()
    links = links if links is not None else read_links()
    root = world()
    problems, cache = [], {}
    if pr.get("error"):
        problems.append(pr["error"])
    if links.get("error"):
        problems.append(links["error"])
    known_nodes = set()
    families = []
    for fam in _families(pr, links, problems):
        fid, lu = fam["id"], fam["lineup"]
        lrep = pr.get("lineups", {}).get(lu)
        nodes, edges = [], []
        style = _node(f"style-{fid}", "style", fid, "Style pictures and prompt")
        names = fam["style"] or (lrep or {}).get("attach") or []
        for n in names:
            f = _find(n, root, cache)
            rel = f.resolve().relative_to(root.resolve()).as_posix() if f else n
            style["attach"].append(dict(_pic(rel, root), asked=n))
        style["prompt"] = (pr.get("lineup_prompt") or "").replace("[FAMILY]", (lrep or {}).get("family_text") or "[FAMILY]")
        if not lrep:
            style["notes"].append(f"{lu} is not in the prompts report")
        miss = [a["asked"] for a in style["attach"] if not a["exists"]]
        if not style["attach"]:
            style["state"] = "unknown"; style["notes"].append("no pictures to attach are named")
        elif miss:
            style["state"] = "unknown"; style["notes"].append("not found under Production/World: " + ", ".join(miss))
        else:
            style["state"] = "ready"
        style["who"] = ""
        lineup = _node(lu, "lineup", fid, "Line-up")
        lineup["takes"] = _takes(links, lu, root)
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
            sheet["takes"] = _takes(links, o["sheet"], root)
            if srep:
                sheet["prompt"] = (pr.get("sheet_prompt") or "").replace("[OBJECT]", srep["object"])
                sheet["attach"] = [{"node": lu, "name": "the picked line-up", "picture": (pick["takes"] or [{}])[0].get("picture", ""),
                                    "exists": bool(pick["takes"] and pick["takes"][0]["exists"]),
                                    "image": bool(pick["takes"] and pick["takes"][0]["image"])}]
                for n in srep["attach"][1:]:
                    f = _find(n, root, cache)
                    rel = f.resolve().relative_to(root.resolve()).as_posix() if f else n
                    sheet["attach"].append(dict(_pic(rel, root), asked=n))
            else:
                sheet["notes"].append("no sheet prompt in the report yet")
            _make_state(sheet, links)
            if o["card"]:
                sheet["card"] = read_card(o["card"])
            size = _node(f"size-{oid}", "size", fid, "Size check", oid)
            size["card"] = sheet["card"]
            _check_state(size, sheet, links, "size", problems)
            look = _node(f"look-{oid}", "look", fid, "Look check", oid)
            _check_state(look, sheet, links, "look", problems)
            model = _node(f"model-{oid}", "model", fid, "3D model", oid)
            model["takes"] = _takes(links, f"model-{oid}", root); _make_state(model, links)
            clean = _node(f"clean-{oid}", "clean", fid, "Clean-up, textures, collider", oid)
            clean["takes"] = _takes(links, f"clean-{oid}", root); _make_state(clean, links)
            placed = _node(f"placed-{oid}", "placed", fid, "Placed in the world", oid)
            placed["takes"] = _takes(links, f"placed-{oid}", root); _make_state(placed, links)
            if placed["state"] == "not-started" and clean["state"] not in ("not-started",):
                placed["state"] = "unknown"; placed["notes"].append("the dashboard doesn't read the game's scenes yet")
            for n in (sheet, size, look, model, clean, placed):
                n["object_name"] = o["name"]
            nodes += [sheet, size, look, model, clean, placed]
            edges += [(pick["id"], sheet["id"]), (style["id"], sheet["id"]), (sheet["id"], size["id"]),
                      (size["id"], look["id"]), (look["id"], model["id"]), (model["id"], clean["id"]),
                      (clean["id"], placed["id"])]
        known_nodes |= {n["id"] for n in nodes}
        for n in nodes:
            n["state_label"] = STATES[n["state"]]
        counts = {}
        for n in nodes:
            counts[n["state"]] = counts.get(n["state"], 0) + 1
        families.append({"id": fid, "name": fam["name"], "lineup": lu, "objects": len(fam["objects"]), "nodes": nodes,
                         "edges": [{"from": a, "to": b} for a, b in edges], "counts": counts})
    for k in ("pictures", "picks", "verdicts", "making"):
        for r in links.get(k, []):
            node = _t(r.get("node"))
            if node and node not in known_nodes:
                problems.append(f"the picture links name a step that isn't in any graph: \"{node}\" ({k})")
    return {"ok": True, "families": families, "states": STATES, "steps": [{"kind": k, "label": l} for k, l in STEPS],
            "problems": problems, "world": str(root),
            "sources": {"prompts": {"path": pr.get("path"), "saved": pr.get("saved")},
                        "links": {"path": links.get("path"), "saved": links.get("saved"), "missing": bool(links.get("missing"))},
                        "cards": {"repo": str(card_repo()), "ref": card_ref()}}}


def picture_file(rel: str) -> Path:
    """Only a picture the graph lists (a take or a picture to attach), under World, an image; PermissionError else."""
    root = world()
    g = graph()
    listed = set()
    for fam in g["families"]:
        for n in fam["nodes"]:
            for x in n["takes"] + n["attach"]:
                if x.get("exists") and x.get("image"):
                    listed.add(x["picture"])
    if rel not in listed:
        raise PermissionError("not a picture the asset graph lists")
    f = (root / rel).resolve()
    if not _inside(f, root) or f.suffix.lower() not in IMAGE_EXT or not f.is_file():
        raise PermissionError("not a picture under Production/World")
    return f
