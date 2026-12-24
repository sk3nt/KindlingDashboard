"""The Jobs section (task 108; Steven 2026-12-11: "make dev-dashboard.html interactive. 'Jobs' view that shows what
needs Steven, runs playtests, takes replies to Claude Code, shows the queue and the cost of each run.").

Five parts, every number read from a file on request and every unreadable source a named blocked tile (rule 5):
  needs()      Needs you, ranked: blocking running work, then spend approvals, then acceptance and scores, then other
               decisions. Each card: the one action, why only Steven, the cost of waiting (rule 11). The page's
               tab-title count and its Needs Steven section read this same list.
  playtests()  tasks done and awaiting Steven with a built player named in their reports (never the editor, never
               main), with the build's commit, time and smoke line, and Steven's last score and acceptance.
  lanes        the runner's queued and running jobs per lane joined to the lock holders and waiters (task 107 view).
  cost()       per estimate: the pre-dispatch estimate, the per-run cap, today's spend against the ceiling and warn
               level, the approval and the actual after (rule 6).
Steven-only actions (his token, checked by server/app.py): play, score, accept, send back, reply, approve.
static=True gives the build-time subset: only what follows from files alone, so the static page stays reproducible
(no wall-clock time, no live sessions, no spend for "today")."""
from __future__ import annotations

import json
import os
import re
import time
import tomllib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from server import engine  # noqa: F401  (engine on sys.path)
from server import queue_state as QS

from kindling import askguard, dashactions, events, jobview, locks, replies  # noqa: E402

RANK = {"blocking": 1, "spend": 2, "accept": 3, "decide": 4}
GROUP_TITLE = {"blocking": "Blocking work", "spend": "Spend approvals", "accept": "Accept and score",
               "decide": "Decisions"}
FUN_LOOK = range(1, 11)
HOLD_WINDOW = timedelta(hours=24)


def root() -> Path:
    return dashactions._root()


def _events_path() -> Path:
    return dashactions._events_path()


def _src(name: str, path, ok: bool = True, reason: str = "") -> dict:
    return {"name": name, "path": str(path), "ok": ok, "reason": reason}


def _without_withdrawn_scores(evs: list[dict]) -> list[dict]:
    """Undo of a Pass / Needs changes that carried Fun and Look also withdraws that score (coordinator 2026-12-15):
    a score.withdrawn event names it, and every reader here then acts as if it was never saved. Nothing is deleted."""
    gone = {(e.get("payload") or {}).get("event_id") for e in evs if e.get("type") == "score.withdrawn"}
    return [e for e in evs if not (e.get("type") == "score" and e.get("event_id") in gone)] if gone else evs


def _read_events(sources: list) -> list[dict]:
    p = _events_path()
    try:
        out = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
        sources.append(_src("events", p))
        return _without_withdrawn_scores(out)
    except FileNotFoundError:
        sources.append(_src("events", p))
        return []
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        sources.append(_src("events", p, False, f"unreadable: {exc}"))
        return []


def queue(sources: list):
    r = root()
    try:
        text = QS.read_queue(r)
    except (OSError, UnicodeDecodeError) as exc:
        sources.append(_src("queue", r / "handover/queue", False, f"unreadable: {exc}"))
        return "", [], {}
    tasks, _ = QS.parse_queue(text)
    if not tasks:
        sources.append(_src("queue", r / "handover/queue", False, "no tasks parsed"))
        return text, [], {}
    sources.append(_src("queue", r / "handover/queue"))
    return text, tasks, QS.task_bodies(text)


# --- Needs you ---------------------------------------------------------------------------------------------------

def _card(group, kind, action, why, cost, source, task=None, target=None, **extra) -> dict:
    return {"group": group, "rank": RANK[group], "kind": kind, "action": action, "why": why,
            "cost": cost or "the cost of waiting is not written in the source", "source": source,
            "task": task, "target": target or (f"task:{task}" if task else None), **extra}


def _waiters(n, tasks, bodies) -> str:
    d = QS.dependants(n, tasks, bodies)
    return ("tasks " + ", ".join(str(x) for x in d) + " wait on it") if d else ""


def _stevo_only(r: Path, sources: list) -> list[dict]:
    p = r / "config" / "stevo-only.toml"
    try:
        data = tomllib.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        sources.append(_src("Steven-only items", p))
        return []
    except (OSError, tomllib.TOMLDecodeError) as exc:
        sources.append(_src("Steven-only items", p, False, f"unreadable: {exc}"))
        return []
    sources.append(_src("Steven-only items", p))
    out = []
    for it in data.get("item", []):
        dw = it.get("done_when") or {}
        if "file_exists" in dw and (r / dw["file_exists"]).exists():
            continue
        out.append(_card("blocking" if it.get("critical_path") else "decide", "stevo-only", it.get("action", ""),
                         it.get("why", ""), it.get("cost", ""), "config/stevo-only.toml", id=it.get("id"),
                         version=(it.get("re_ask") or "").strip(), re_ask=(it.get("re_ask") or "").strip()))
    return out


def needs(static: bool = False, view: dict | None = None, now: datetime | None = None) -> dict:
    """{"cards": ranked list, "groups": counts, "sources": [...]}. view: the live lock/session payload."""
    sources: list = []
    r = root()
    text, tasks, bodies = queue(sources)
    cards = []
    idle: list = []
    # Steven's to-do, kept by the chat integrator in the queue header
    for kind, what, why in QS.parse_todo(text):
        group = "accept" if kind in ("accept", "score", "play") else (
            "blocking" if re.search(r"\b(block|blocks|blocked|waits|waiting)\b", what, re.I) else "decide")
        m = re.search(r"\b(?:task|T)\s?(\d+)\b", what)
        cards.append(_card(group, f"to-do: {kind}", what, why, "", "queue: Steven's to-do",
                           task=int(m.group(1)) if m else None))
    # Queue tasks waiting on Steven, and finished work awaiting his acceptance
    for t in tasks:
        n = t["n"]
        if _closed_kind(t):
            continue                    # Steven 2026-12-14 on T86 (closed 13 Dec): "What am I accepting?"
        if t["k"] == "steven":
            w = _waiters(n, tasks, bodies)
            cards.append(_card("blocking" if w else "decide", "task", f"Decide on T{n}: {t['title']}",
                               "the task waits on your decision or approval (rule 10)",
                               w or f"T{n} stays waiting; it cannot start or finish", "queue: " + f"tasks/{n}.md",
                               task=n, status=QS.clip_status(t["status"])))
        elif t["k"] == "review":
            w = _waiters(n, tasks, bodies)
            cards.append(_card("accept", "accept", f"Accept or send back T{n}: {t['title']}",
                               "accepting finished work is yours: only you write \"Accepted: Steven\"",
                               ((w + "; ") if w else "") + "the work stays unaccepted, so it is not merged into main",
                               f"queue: tasks/{n}.md", task=n, status=QS.clip_status(t["status"])))
    # Playtests waiting on Steven carry their Look for list in the item itself, so the board marker, its hover
    # and the Needs-you count say what to check, not just "please play" (Steven 2026-12-12)
    for pt in playtests([]):          # its sources are the queue and events, already listed above
        acc = next((c for c in cards if c["kind"] == "accept" and str(c["task"]) == str(pt["task"])), None)
        extra = dict(look_for=pt["look_for"], look_for_missing=pt["look_for_missing"], play_last=pt.get("last_answer"),
                     re_ask=pt.get("re_ask") or "")
        if acc:
            acc.update(action=acc["action"] + ". Play it first. " + _look_text(pt), **extra)
        else:
            cards.append(_card("accept", "play", f"Playtest T{pt['task']}: {pt['title']}. " + _look_text(pt),
                               "only you judge how the build plays and looks (rule 10)",
                               "the build waits untested; the task cannot be accepted", f"queue: tasks/{pt['task']}.md",
                               task=pt["task"], **extra))
    cards += _stevo_only(r, sources)
    dp = r / "config" / "decisions-open.toml"
    if dp.exists():
        try:
            for d in tomllib.loads(dp.read_text(encoding="utf-8")).get("decision", []):
                cards.append(_card("decide", "decision", d.get("action") or d.get("question", ""), d.get("why", ""),
                                   d.get("cost", ""), "config/decisions-open.toml"))
            sources.append(_src("open decisions", dp))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            sources.append(_src("open decisions", dp, False, f"unreadable: {exc}"))
    else:
        # optional: no file means no open decisions, not a blocked source (Steven's badge counted it, 2026-12-15)
        sources.append(_src("open decisions", dp, True, "config/decisions-open.toml does not exist: none open"))
    ev = _read_events(sources)
    todos, closed, steps = {}, set(), {}
    for e in ev:
        p = e.get("payload") or {}
        if e.get("type") == "todo.opened" and p.get("todo_id"):
            todos[p["todo_id"]] = e
        elif e.get("type") == "todo.closed" and p.get("todo_id"):
            closed.add(p["todo_id"])
        elif e.get("type") == "step.status" and p.get("step_no") is not None:
            steps[str(p["step_no"])] = e
    for tid, e in todos.items():
        if tid in closed:
            continue
        p = e["payload"]
        group = "spend" if re.search(r"\bapprov", p.get("action", ""), re.I) and "$" in p.get("action", "") else "blocking"
        cards.append(_card(group, "watcher to-do", p.get("action", ""), p.get("why_only_stevo", ""),
                           p.get("cost_of_waiting", ""), f"logs/events.jsonl todo {tid} ({e.get('ts', '')[:10]})",
                           id=tid))
    for no, e in steps.items():
        p = e["payload"]
        if p.get("state") == "blocked":
            cards.append(_card("blocking", "blocked step", f"Unblock step {no}: {p.get('name', '')}",
                               p.get("reason") or "the step is blocked and says why in its report",
                               "the engine build order stops at this step", f"logs/events.jsonl step {no}"))
    if not static:
        now = now or datetime.now(timezone.utc)
        # Steven 2026-12-13 ("what should i review", "I need more context here", "show me the plans first"): a session
        # shows as a card only when it carries a real question; a bare "ready for your review" or "waiting" goes to a
        # folded "sessions idle" line, and the coordinator's own session never shows (it relays his answers itself).
        coord = _coordinator_ids()
        for s in (view or {}).get("sessions", []):
            if s.get("attention") != "needs_you":
                continue
            if s.get("host_id") in coord or s.get("name") in coord:
                continue
            q = (s.get("needs") or "").strip()
            if not _real_question(q):
                idle.append({"name": s.get("name"), "needs": q or "nothing written", "summary": s.get("summary") or "",
                             "since": s.get("status_since")})
                continue
            m = _TASK_REF.search(f"{s.get('name') or ''} {q}")
            cards.append(_card("blocking", "session", f"{s.get('name')}: {q}",
                               "the session takes input only from you, in the Claude app",
                               f"the session is idle until you answer (waiting since {s.get('status_since') or '?'})",
                               "live sessions", target=f"session:{s.get('name')}", session=s.get("name"),
                               since=s.get("status_since"), done=s.get("summary") or "",
                               task=int(m.group(1)) if m else None))
        for e in ev:
            if e.get("type") == "budget.hold":
                try:
                    ts = datetime.fromisoformat(e["ts"])
                except (KeyError, ValueError):
                    continue
                if now - ts <= HOLD_WINDOW:
                    p = e.get("payload") or {}
                    cards.append(_card("spend", "held run", f"Held run {e.get('job_id') or ''}: {p.get('reason')}",
                                       "spend and budget limits are yours (rule 6, rule 10)",
                                       "the run stays held", f"logs/events.jsonl budget.hold {e['ts'][:16]}"))
        c = cost(now=now)
        for x in c.get("estimates", []):
            if x["status"] == "needs approval":
                cards.append(_card("spend", "approve", f"Approve ${x['estimate_usd']:.2f} for {x['what']}",
                                   "spending money is yours (rule 10); no approval means no spend",
                                   f"the job holds at dispatch; the estimate expires {x['expires_at'][:16]}",
                                   "logs/spend.jsonl", estimate_id=x["estimate_id"]))
    for c in cards:
        c["key"] = _key(c)
        c["options"], c["options_from"] = _options(c, bodies)
    cards, decided, waiting = _drop_decided(cards, sources, now)
    cards.sort(key=lambda c: c["rank"])
    for i, c in enumerate(cards, 1):
        c["no"] = i
    groups = {g: sum(1 for c in cards if c["group"] == g) for g in RANK}
    titles = {t["n"]: t for t in tasks}
    for c in cards:                       # two lines of context: the task and what was done, then what answering unblocks
        t = titles.get(int(c["task"])) if str(c.get("task") or "").isdigit() else None
        c["context"] = {"task": c.get("task"), "task_title": _plain((t or {}).get("title") or "")[:140],
                        "done": c.get("done") or _plain((t or {}).get("status") or "")[:220],
                        "unblocks": c.get("cost") or ""}
    return {"cards": cards, "groups": groups, "group_titles": GROUP_TITLE, "sources": sources, "count": len(cards),
            "decided": decided, "undo_s": replies.UNDO_S, "idle_sessions": idle, "waiting": waiting}


_BARE = re.compile(r"^(?:ready for (?:your )?review|waiting(?: for you| on you| for input| for your (?:input|answer|review))?|"
                   r"(?:it )?waits for you|needs? (?:you|your input|your review)|idle|done|finished|awaiting\b.*|review(?: please)?|"
                   r"over to you|your turn)[.!]?$", re.I)
_ASKS = re.compile(r"\?|\([a-e]\)|\b(?:decide|choose|pick|confirm|approve|sign[- ]off|merge|ask me to|run the|accept|which|whether|yes or no|"
                   r"go ahead|ok to|play|score)\b", re.I)


# A status that only reports a wait on Steven, not a question (2026-12-23: "Commits 13bab48 and a0e3c04 wait for
# Steven's merge word" became a Session card while the coordinator was already putting that merge to him in chat)
_WAIT_REPORT = re.compile(r"\b(?:wait(?:s|ing)?|held|holds?|pending)\s+(?:on|for)\s+(?:steven|you)\b|"
                          r"\b(?:steven'?s|your)\s+(?:merge|push|go)[- ]?(?:word|ahead|ok)\b|\b(?:merge|push)\s+word\b", re.I)


# Every ask word but "merge" (Tor round 1: "Waiting on Steven to approve the spend" lost its card): only a wait on a
# merge or a push, which the coordinator puts to him in chat, is dropped; a "go-ahead to run the gate" stays a card.
_STILL_ASKS = re.compile(r"\?|\([a-e]\)|\b(?:decide|choose|pick|confirm|approve|sign[- ]off|ask me to|run the|accept|which|"
                         r"whether|yes or no|go ahead|ok to|play|score)\b", re.I)


def _real_question(q: str) -> bool:
    """A session's needs line is a question Steven can answer from the card: not a bare 'ready for your review', and
    not a status that only reports a merge or push waiting on him. A wait line that asks anything else (a "?",
    options (a)/(b), or any ask word but "merge") stays a question: a hidden ask is worse than a doubled one."""
    q = (q or "").strip()
    if not q or _BARE.match(q) or not _ASKS.search(q):
        return False
    return not (_WAIT_REPORT.search(q) and not _STILL_ASKS.search(q))


def _coordinator_ids() -> set:
    """The coordinator's own session (never a card for Steven): its id is the shared notes folder's name, plus any
    KINDLING_COORDINATOR_SESSIONS (comma-separated ids or names)."""
    out = {x.strip() for x in (os.environ.get("KINDLING_COORDINATOR_SESSIONS") or "").split(",") if x.strip()}
    nd = os.environ.get("KINDLING_SHARED_NOTES")
    if nd and Path(nd).name.startswith("local_"):
        out.add(Path(nd).name)
    return out


# --- Deciding from the page (Steven 2026-12-12: "On the dashboard I should be able to action each decision, so it
# unblocks and is removed from the decisions queue") ----------------------------------------------------------------
# Options are only what the decision itself offers: its kind (accept or send back; approve or reject spend, a held run
# or a merge), options written in its source as (a)/(b)/(c) or "Option A:", or a "yes or no" question. Nothing is
# guessed: a decision with none shows Reply only and says "no options written". One click records Steven's word in
# logs/steven-replies.jsonl (kind decision, his choice verbatim, "decides" = the decision's key); accept, send back
# and approve spend also do what those buttons always did. Merges, deletes and pushes are only recorded: the
# coordinator carries them out. A decided item leaves the queue for good (kindling/askguard.py, Steven 2026-12-14: "I've
# already answered this, make sure we don't duplicate on questions like these"): it comes back only when the ask is
# posted again with a re-ask reason, a session asks again later, a sent-back task is done again, or a "Not yet" reaches
# its date. A question he asks instead of answering waits on the coordinator. Today's decisions are listed with their
# pickup state.
def _waiting_item(c: dict, r: dict) -> dict:
    return {"key": c.get("key") or "", "kind": c.get("kind") or "", "label": c.get("label") or "", "task": c.get("task"),
            "ask": c.get("action") or c.get("question") or "", "question": r.get("text") or "", "at": r.get("ts"),
            "status": r.get("status"), "read_by": r.get("read_by") or ""}


def _key(c: dict) -> str:
    ref = c.get("target") or c.get("id") or c.get("estimate_id") or re.sub(r"\W+", "-", (c.get("action") or "").lower())[:60]
    return f"{c['kind']}|{ref}"


def _opt(label: str, rec: bool = False, mech: str | None = None, note: bool = False) -> dict:
    return {"label": label, "rec": rec, "mech": mech, "note": note}


def _lettered(text: str) -> list[dict]:
    """The last run of written options (a) (b) ... or Option A / Option B in the text, in order, at least two."""
    fixed = []
    for m in re.finditer(r"\(([a-eA-E])\)\s*|\bOption ([A-E])\b[:.)]?\s*", text):
        fixed.append((m.start(), m.end(), (m.group(1) or m.group(2)).lower()))
    runs, cur = [], []
    for mk in fixed:
        if mk[2] == "a":
            if len(cur) >= 2:
                runs.append(cur)
            cur = [mk]
        elif cur and ord(mk[2]) == ord(cur[-1][2]) + 1:
            cur.append(mk)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    if not runs:
        return []
    run, out = runs[-1], []
    for i, (a, b, l) in enumerate(run):
        end = run[i + 1][0] if i + 1 < len(run) else len(text)
        body = re.split(r"\n\s*\n|\n\s*[-*#]", text[b:end])[0]
        body = re.sub(r"\s+", " ", body).strip().rstrip(",;").strip()
        body = re.sub(r"(?:,|;)?\s*(?:or|and)$", "", body).strip()
        if len(body) > 140:
            body = body[:137].rsplit(" ", 1)[0] + "..."
        out.append(_opt(f"({l}) {body}", rec=bool(re.search(r"recommend", body, re.I))))
    return sorted(out, key=lambda o: not o["rec"])


def _options(c: dict, bodies: dict) -> tuple[list[dict], str | None]:
    k, action = c["kind"], c.get("action") or ""
    if k == "accept":
        return [_opt("Accept", mech="accept"), _opt("Send back", mech="sendback", note=True)], "an accept decision"
    if k == "approve":
        return [_opt("Approve", mech="approve"), _opt("Reject")], "a spend estimate"
    if k == "held run":
        return [_opt("Approve"), _opt("Reject")], "a held run"
    if k == "play":
        return [], "play"
    if k == "task" and c.get("task") is not None:
        text, where = bodies.get(c["task"], "") or bodies.get(str(c["task"]), ""), f"tasks/{c['task']}.md"
    else:
        text, where = action, c.get("source") or "the item"
    lett = _lettered(text)
    if lett:
        return lett, f"written in {where}"
    yn = re.search(r"\byes or no\b(?: to)?:?\s*(.*)", action, re.I)
    if yn and not re.search(r",|;|\band\b", yn.group(1)):     # one question; a list of several is not one yes or no
        return [_opt("Yes"), _opt("No")], "a yes-or-no question"
    if re.search(r"\bmerge\b", action, re.I) and not re.search(r"\bwhen to merge\b", action, re.I):
        return [_opt("Approve the merge"), _opt("Reject")], "a merge (the coordinator carries it out)"
    m = re.match(r"(Approve|Sign off)\b", action)
    if m:
        return [_opt(m.group(1)), _opt("Reject" if m.group(1) == "Approve" else "Not yet")], "an approval"
    return [], None


def _drop_decided(cards: list, sources: list, now: datetime | None) -> tuple[list, list, list]:
    now = now or datetime.now(timezone.utc)
    try:
        all_recs = replies.entries()
        recs = [r for r in all_recs if r.get("decides")]
    except (replies.RepliesError, OSError) as exc:
        sources.append(_src("decisions made", replies.path(), False, f"unreadable: {exc}"))
        return cards, [], []
    keep, waiting = [], []
    for c in cards:
        st = askguard.state(c["key"], c.get("version") or "", recs, now, any_version=c["kind"] in ("session", "accept"))
        r, s = st["reply"], st["state"]
        if r and c["kind"] == "session" and s == "closed":
            since = _ts(c.get("since"))
            if since and since > (_ts(r.get("ts")) or now):
                s = "open"                     # the session asked again after his answer
        if r and c["kind"] == "accept" and s == "closed" and r.get("choice") == "Send back":
            # a send-back stands until the builder writes a later dated Status (queue_state.sent_back), so an Accept
            # card after his send-back means the work was done again: ask, saying so
            s, c["re_ask"] = "open", "you sent it back on " + (r.get("ts") or "")[:10] + "; it is done again"
        c["last_answer"] = askguard.last_answer(st["last"]) or c.get("play_last")
        if s == "waiting":
            waiting.append(_waiting_item(c, r))
        elif s in ("open", "asking"):
            keep.append(c)
    today = now.astimezone().date()
    decided = []
    for r in sorted(recs, key=lambda r: r.get("ts") or "", reverse=True):
        ts = _ts(r.get("ts"))
        if not ts or ts.astimezone().date() != today or r["status"] == "withdrawn":
            continue
        age = (now - ts).total_seconds()
        decided.append({"id": r["id"], "key": r["decides"], "ask": r.get("ask") or r.get("title") or "", "choice": r.get("choice") or r.get("text"),
                        "text": r.get("text"), "ts": r.get("ts"), "target": r.get("target"), "status": r["status"],
                        "read_by": r.get("read_by") or r.get("answered_by"), "read_at": r.get("read_at") or r.get("answered_at"),
                        "mechanical": r.get("mechanical") or ("sent back: notes line and reply" if r.get("kind") == "sent_back" else None),
                        "undo_left_s": max(0, int(replies.UNDO_S - age)) if (r["status"] == "open" and r.get("kind") == "decision" and not r.get("mechanical")) else 0})
    return keep, decided, waiting


def _reopen(until: str, now: datetime | None = None) -> str:
    """A "Not yet" date: YYYY-MM-DD from the page, else askguard's default (7 days)."""
    now = now or datetime.now(timezone.utc)
    if until:
        try:
            d = date.fromisoformat(until[:10])
        except ValueError as exc:
            raise ValueError("the reopen date must be YYYY-MM-DD") from exc
        if d <= now.astimezone().date():
            raise ValueError("the reopen date must be after today")
        return datetime(d.year, d.month, d.day, 8, tzinfo=now.astimezone().tzinfo).isoformat()
    return (now + askguard.SNOOZE_DEFAULT).astimezone().isoformat(timespec="seconds")


def decide(key: str, choice: str, note: str = "", view: dict | None = None, until: str = "") -> dict:
    """Record Steven's choice on one open decision; for accept, send back and approve spend, also do the action."""
    n = needs(view=view if view is not None else jobview.payload())
    c = next((x for x in n["cards"] if x["key"] == key), None)
    if c is None:
        raise ValueError("this decision is no longer open (decided already, or its source changed): reload the page")
    note = dashactions._one_line(note or "", 2000)
    if choice == askguard.QUESTION_CHOICE:
        if not note:
            raise ValueError("write your question")
        opt = _opt(askguard.QUESTION_CHOICE)
    elif choice == "Other":
        if not note:
            raise ValueError("write what you decide")
        opt = _opt("Other")
    else:
        opt = next((o for o in c["options"] if o["label"] == choice), None)
        if opt is None:
            raise ValueError(f"{choice!r} is not one of this decision's options")
        if opt["note"] and not note:
            raise ValueError("say what to change (it goes to the session)")
    text = note if choice in ("Other", askguard.QUESTION_CHOICE) else choice + (f": {note}" if note else "")
    task = str(c["task"]) if c.get("task") is not None else None
    target = "coordinator" if choice == askguard.QUESTION_CHOICE else (c.get("target") or "coordinator")
    extra = {"decides": key, "choice": choice, "ask": (c.get("action") or "")[:600], "card_kind": c["kind"],
             "options": [o["label"] for o in c["options"]],
             "ask_version": c.get("version") or None}
    if choice in askguard.SNOOZE_CHOICES:
        extra["reopen_at"] = _reopen(until)
    mech = None
    if opt["mech"] == "sendback":
        out = send_back(task, note, **extra)
        rid, mech = out["reply_id"], "sent back: a notes line and a reply for the session"
    else:
        if opt["mech"] == "accept":
            mech = accept(task)["line"] + " written to the task file"
        elif opt["mech"] == "approve":
            mech = "approval file " + approve(c["estimate_id"])["file"]
        rid = replies.add("decision", target, text, task=task, title=dashactions.task_title(task) if task else "",
                          mechanical=mech, **extra)["id"]
    dashactions.log("decide", {"reply_id": rid, "decides": key, "choice": choice, "target": target, "mechanical": mech})
    return {"reply_id": rid, "key": key, "choice": choice, "text": text, "target": target, "mechanical": mech}


def undo(reply_id: str) -> dict:
    """Withdraw a decision Steven just made, while nobody has picked it up. Actions that wrote files are not undone here."""
    if str(reply_id).startswith("score:"):
        return _undo_score_event(reply_id[6:])
    r = next((x for x in replies.entries() if x["id"] == reply_id), None)
    if r is None:
        raise ValueError(f"no decision {reply_id!r}")
    if r.get("kind") == "score":
        return _undo_score(r)
    if r.get("mechanical") or r.get("kind") != "decision":
        raise ValueError("this decision already did its action (" + (r.get("mechanical") or r.get("kind")) +
                         "), so the page cannot undo it: tell the coordinator")
    try:
        replies.withdraw(reply_id)
    except replies.RepliesError as exc:
        raise ValueError(str(exc)) from exc
    gone = _withdraw_scores_of(reply_id)
    dashactions.log("undo", {"reply_id": reply_id, "decides": r.get("decides"), "scores_withdrawn": gone})
    return {"reply_id": reply_id, "withdrawn": True, "key": r.get("decides"), "scores_withdrawn": gone}


def _score_undo_left(ts, now: datetime | None = None) -> int:
    t = _ts(ts)
    return max(0, int(replies.UNDO_S - ((now or datetime.now(timezone.utc)) - t).total_seconds())) if t else 0


def _score_event_of(r: dict) -> dict | None:
    """The score event a score reply records: by its event_id (saved since 2026-12-23), else the same task, Fun and
    Look saved within 5 s of the reply (the two are written in one click)."""
    evs = [e for e in _read_events([]) if e.get("type") == "score"]
    if r.get("event_id"):
        return next((e for e in evs if e.get("event_id") == r["event_id"]), None)
    rt = _ts(r.get("ts"))
    near = [e for e in evs if str((e.get("payload") or {}).get("task")) == str(r.get("task"))
            and not (e.get("payload") or {}).get("with_verdict")
            and (e.get("payload") or {}).get("fun") == r.get("fun") and (e.get("payload") or {}).get("look") == r.get("look")
            and rt and _ts(e.get("ts")) and abs((_ts(e.get("ts")) - rt).total_seconds()) <= 5]
    return near[0] if len(near) == 1 else None


def _undo_score(r: dict) -> dict:
    """Undo a score as a verdict is undone (Steven 2026-12-23: "I want to undo my score within a few minutes, like the
    other tasks"): within 5 min, only while nobody has picked it up. A score.withdrawn event and the reply marked
    withdrawn: the score and its notes no longer count anywhere. Append-only, nothing deleted."""
    if r.get("with_verdict"):
        raise ValueError("this score was saved with a verdict: undo the verdict, which withdraws both")
    if r.get("status") != "open":
        raise ValueError("already picked up by " + str(r.get("answered_by") or r.get("read_by") or "the coordinator") +
                         ": tell the coordinator instead")
    if _score_undo_left(r.get("ts")) <= 0:
        raise ValueError("the 5 minutes to undo this score are over: tell the coordinator instead")
    e = _score_event_of(r)
    if e is None:
        raise ValueError("the score event for this reply was not found, so it cannot be withdrawn safely: tell the coordinator")
    events.emit("score.withdrawn", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                payload={"event_id": e["event_id"], "task": str(r.get("task") or ""), "reply_id": r["id"], "by": "steven (dashboard)"})
    replies._append({"update": r["id"], "ts": replies._now(), "status": "withdrawn", "by": "steven (dashboard)"})
    dashactions.log("undo", {"reply_id": r["id"], "decides": "score:" + str(r.get("task") or ""), "scores_withdrawn": [e["event_id"]]})
    return {"reply_id": r["id"], "withdrawn": True, "key": "score:" + str(r.get("task") or ""), "scores_withdrawn": [e["event_id"]]}


def _undo_score_event(event_id: str) -> dict:
    """Undo a score of game main, by its event: within 5 min of saving it. Main scores have no reply, so there is no
    pickup to check; only the window applies. A task's score is undone from its reply, which checks the pickup."""
    e = next((x for x in _read_events([]) if x.get("type") == "score" and x.get("event_id") == event_id), None)
    if e is None:
        raise ValueError("no such score (withdrawn already?): reload the page")
    p = e.get("payload") or {}
    if str(p.get("task") or "") != "main":
        raise ValueError("a task's score is undone from its row in History, which checks it was not picked up yet")
    if p.get("with_verdict"):
        raise ValueError("this score was saved with a verdict: undo the verdict, which withdraws both")
    if _score_undo_left(e.get("ts")) <= 0:
        raise ValueError("the 5 minutes to undo this score are over: tell the coordinator instead")
    events.emit("score.withdrawn", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                payload={"event_id": event_id, "task": str(p.get("task") or ""), "by": "steven (dashboard)"})
    dashactions.log("undo", {"reply_id": "score:" + event_id, "decides": "score:" + str(p.get("task") or ""), "scores_withdrawn": [event_id]})
    return {"reply_id": "score:" + event_id, "withdrawn": True, "key": "score:" + str(p.get("task") or ""), "scores_withdrawn": [event_id]}


def _withdraw_scores_of(verdict_id: str) -> list[str]:
    """The score saved with this verdict (same click): a score.withdrawn event naming it, and its score reply marked
    withdrawn, so the item returns to To judge exactly as before. Append-only: nothing is deleted."""
    gone = []
    for e in _read_events([]):
        p = e.get("payload") or {}
        if e.get("type") == "score" and p.get("with_verdict") == verdict_id:
            events.emit("score.withdrawn", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                        payload={"event_id": e["event_id"], "task": str(p.get("task") or ""), "with_verdict": verdict_id,
                                 "by": "steven (dashboard)"})
            gone.append(e["event_id"])
    for r in replies.entries():
        if r.get("kind") == "score" and r.get("with_verdict") == verdict_id and r.get("status") == "open":
            replies._append({"update": r["id"], "ts": replies._now(), "status": "withdrawn", "by": "steven (dashboard)"})
    return gone


# --- Playtests ---------------------------------------------------------------------------------------------------

def _plain(line: str) -> str:
    """A report line as plain text: no list bullet, bold or heading marks."""
    return re.sub(r"^[-*#>\s]+", "", line.replace("**", "")).strip()[:240]


def _smoke_line(report: Path, exe: str) -> str:
    """The report's line about this build's smoke test, if it has one."""
    try:
        text = report.read_text(encoding="utf-8")
    except OSError:
        return ""
    folder = Path(exe).parent.name
    for line in text.splitlines():
        if folder in line and re.search(r"smoke|gameplay tests?|passed|failed", line, re.I):
            return _plain(line)
    for line in text.splitlines():
        if re.search(r"\bsmoke\b", line, re.I):
            return _plain(line)
    return ""


_ACCEPTED = re.compile(r"^\s*-?\s*Accepted:\s*Steven\b[^\n]*", re.M)
_PLAY_ASK = re.compile(r"feel test|play ?test|\bplay(?:ing)? (?:it|the|this)\b|\bplay through\b", re.I)
_ASK_BLOCK = re.compile(r"^(\s*)- Playtest ask\b[^\n]*", re.M)
_LOOK_FOR = re.compile(r"^\s*- Look for:\s*(.+?)\s*$")
_DATE = re.compile(r"20\d\d-\d\d-\d\d")

PLAYTEST_ASK_FORMAT = """- Playtest ask (YYYY-MM-DD, who): `Builds/<folder>/` - one line on what changed
  - Look for: <place or action>: <the change being tested>. Good: <what right looks like>. Bad: <what wrong looks like>.
  - Look for: ... (2 to 5 items)"""


def _ask_block(body: str) -> tuple[str, list[str]]:
    """The latest "- Playtest ask" line in the entry and its "- Look for:" items (the playtest-request format,
    docs/playtest-ask.md in Kindling; Steven 2026-12-12: "if i'm asked to playtest, notify me of what to look for
    specifically")."""
    ms = list(_ASK_BLOCK.finditer(body))
    if not ms:
        return "", []
    m = ms[-1]
    items = []
    for ln in body[m.end():].splitlines()[1:]:
        lf = _LOOK_FOR.match(ln)
        if lf:
            items.append(_plain(lf.group(1)))
        elif ln.strip():
            break
    return m.group(0).strip(), items


def _look_for(body: str) -> list[str]:
    """For an ask written before the format: its last run of "- Look for:" lines anywhere in the entry."""
    runs, cur = [], []
    for ln in body.splitlines():
        lf = _LOOK_FOR.match(ln)
        if lf:
            cur.append(_plain(lf.group(1)))
        elif cur:
            runs.append(cur); cur = []
    if cur:
        runs.append(cur)
    return runs[-1] if runs else []


# Steven 2026-12-15: "i scored T70 on the playtest dashboard, but the ticket did not remove itself. should it?" A saved
# score answers the task's playtest card and its open To judge card, like a verdict, recorded as "Scored" (not a pass):
# the owner reads the notes and re-posts if there is more to judge.
_ASK_WHEN = re.compile(r"(20\d\d-\d\d-\d\d)(?:[ T](\d\d:\d\d))?")


def _score_answer(e: dict) -> dict:
    """A score event as a card's last answer (askguard.last_answer's shape)."""
    p = e.get("payload") or {}
    return {"choice": "Scored", "text": f"Scored: fun {p.get('fun')}, look {p.get('look')}" + (f": {p['note']}" if p.get("note") else ""),
            "at": e.get("ts"), "by": p.get("by") or "steven", "question": False, "coordinator": "", "answered_by": "",
            "reopen_at": ""}


def _exe_key(exe) -> str:
    return str(exe or "").replace("/", "\\").lower()


# A build's identity beyond its path (2026-12-23: t110-fresh-wants-playtest was rebuilt in place, and a Play or a score
# of the old build counted for the new one). Unity's incremental build leaves the stub exe, and every output file that
# did not change, as they were (that rebuild rewrote only Managed/Assembly-CSharp.dll and boot.config; level0 and
# sharedassets0.assets kept 22 Dec). So the id covers what any rebuild rewrites: every top-level file of <name>_Data
# (scenes, assets, settings) and the game code (GameAssembly.dll for IL2CPP, else Managed/Assembly-CSharp.dll): their
# count, total size and newest time. The exe alone when there is no _Data folder. One directory read, not recursive.
def _build_stat(exe) -> tuple[str, datetime | None]:
    """(id, newest file time UTC) of the build at this path now; ('', None) when it is not on disk."""
    p = Path(str(exe or ""))
    data = p.with_name(p.stem + "_Data")
    sts = []
    try:
        with os.scandir(data) as it:
            sts = [e.stat() for e in it if e.is_file()]
    except OSError:
        pass
    for f in (p.with_name("GameAssembly.dll"), data / "Managed" / "Assembly-CSharp.dll"):
        if f.is_file():
            sts.append(f.stat())
            break
    if not sts and p.is_file():
        sts = [p.stat()]
    if not sts:
        return "", None
    newest = max(x.st_mtime for x in sts)
    return f"n{len(sts)}:s{sum(x.st_size for x in sts)}:t{int(newest)}", datetime.fromtimestamp(newest, timezone.utc)


def build_id(exe) -> str:
    return _build_stat(exe)[0]


def _of_this_build(rec_id: str, ts, exe, cur: tuple | None = None) -> bool:
    """Whether a Play or a score of this path was of the build there now: by its build id when it has one; an old
    entry without one counts when it is no older than the build's newest file (whole seconds). True when the build
    is gone (as before). cur: _build_stat(exe), read once by a caller checking many entries."""
    cid, bt = cur if cur is not None else _build_stat(exe)
    if not cid:
        return True
    if rec_id:
        return rec_id == cid
    t = _ts(ts)
    return bool(bt and t and t >= bt.replace(microsecond=0))


def _play_build_ids(ev: list) -> dict:
    """run_id -> the build id the dashboard logged at Play (playtest.build)."""
    return {(e.get("payload") or {}).get("run_id"): (e.get("payload") or {}).get("build_id") or ""
            for e in ev if e.get("type") == "playtest.build"}


def _played_exe(task, ev: list, before=None) -> str:
    """The build he last launched for a task (dashboard Play), before a time if given; '' if none."""
    b, exe = _ts(before) if before else None, ""
    for e in ev:
        p = e.get("payload") or {}
        if e.get("type") == "playtest.launched" and str(p.get("task") or "") == str(task) and p.get("exe"):
            t = _ts(e.get("ts"))
            if b is None or (t and t <= b):
                exe = p["exe"]
    return exe


def _task_scores(ev: list) -> dict:
    """Latest score per task, and per build played for it ("exe:<path>"): a score answers every request for that
    task and every request that plays that very build, whatever task it is filed under (Steven 2026-12-15:
    "saving score on playtest should remove the playtest request")."""
    out = {}
    for e in ev:
        p = e.get("payload") or {}
        if e.get("type") == "score" and not p.get("task") and p.get("exe"):
            out["exe:" + _exe_key(p["exe"])] = e          # a taskless card's score: by its build only (2026-12-23)
        if e.get("type") == "score" and p.get("task") and str(p["task"]) != "main":
            out[str(p["task"])] = e
            exe = p.get("exe") or _played_exe(p["task"], ev, e.get("ts"))
            if exe:
                out["exe:" + _exe_key(exe)] = e
            else:
                out["nobuild:" + str(p["task"])] = e     # no build known: it may have been any of the task's builds
    return out


def _score_pickup(sc: dict) -> str:
    """Who picked up a score: the coordinator's mark on the matching score reply in steven-replies.jsonl (same task,
    saved within 2 minutes of the score event), or "" when nobody has."""
    p, t = sc.get("payload") or {}, _ts(sc.get("ts"))
    try:
        rs = [r for r in replies.entries() if r.get("kind") == "score" and str(r.get("task")) == str(p.get("task"))]
    except (replies.RepliesError, OSError):
        return ""
    for r in rs:
        rt = _ts(r.get("ts"))
        if t and rt and abs((rt - t).total_seconds()) <= 120 and r.get("status") in ("read", "answered"):
            return r.get("read_by") or r.get("answered_by") or "the coordinator"
    return ""


def _task_score(scores: dict, task, exe) -> dict | None:
    """The task's latest score, unless it was of an older build at this very path (rebuilt in place since)."""
    sc = scores.get(str(task)) if task else None
    if sc and exe and _same_exe((sc.get("payload") or {}).get("exe"), exe) and \
            not _of_this_build((sc.get("payload") or {}).get("build_id") or "", sc.get("ts"), exe):
        return None
    return sc


def _exe_score(scores: dict, exe) -> dict | None:
    """The latest score of this build path, only when it was of the build there now (not one since rebuilt)."""
    sc = scores.get("exe:" + _exe_key(exe)) if exe else None
    return sc if sc and _of_this_build((sc.get("payload") or {}).get("build_id") or "", sc.get("ts"), exe) else None


def _score_for(scores: dict, task, exe) -> dict | None:
    cands = [_task_score(scores, task, exe), _exe_score(scores, exe)]
    cands = [c for c in cands if c]
    return max(cands, key=lambda e: e.get("ts") or "") if cands else None


def _round_of(p: dict, exe) -> bool:
    """Whether a review.ready counts as a round of its task's playtest card that plays exe: items without a build of
    their own do, and so do items playing that very build; an item with another build of its own does not (2026-12-15:
    the baseline candidate re-posted under T110 reopened the T110 card his 12:52 score had closed)."""
    play = p.get("play") or ""
    return play in ("", "main") or not exe or _same_exe(play, exe)


def _ask_posted(ask: str, task: str, ev: list, exe=None) -> datetime | None:
    """When the playtest ask was last posted: the latest dated stamp in the ask line (a date alone is that day's start,
    local) or the task's latest review.ready, whichever is later."""
    stamps = []
    for d, hm in _ASK_WHEN.findall(ask or ""):
        try:
            stamps.append(datetime.fromisoformat(f"{d}T{hm or '00:00'}").astimezone())
        except ValueError:
            pass
    for e in ev:
        p = e.get("payload") or {}
        if e.get("type") == "review.ready" and str(p.get("task") or "") == str(task) and _ts(e.get("ts")) and _round_of(p, exe):
            stamps.append(_ts(e.get("ts")))
    return max(stamps) if stamps else None


def _latest_ready(task, ev: list, exe=None) -> tuple[dict, str | None]:
    rs = [e for e in ev if e.get("type") == "review.ready" and str((e.get("payload") or {}).get("task") or "") == str(task)
          and _round_of(e.get("payload") or {}, exe)]
    e = max(rs, key=lambda e: e.get("ts") or "") if rs else {}
    return (e.get("payload") or {}), e.get("ts")


def _task_last_answer(task: str, ev: list, recs: list, skip: set | frozenset = frozenset()) -> dict | None:
    """His latest word on a task's playtest: a score, or a verdict on one of its To judge items (not those in skip:
    items playing another build of their own)."""
    cands = []
    sc = _task_scores(ev).get(str(task))
    if sc:
        cands.append((_ts(sc.get("ts")), _score_answer(sc)))
    for r in recs:
        if str(r.get("task") or "") == str(task) and str(r.get("decides") or "").startswith("judge:") and r.get("status") != "withdrawn" \
                and r["decides"][6:] not in skip:
            cands.append((_ts(r.get("ts")), askguard.last_answer(r)))
    cands = [c for c in cands if c[0]]
    return max(cands, key=lambda c: c[0])[1] if cands else None


def _new_round(p: dict, ts, last: dict | None) -> str:
    """Why an item he answered asks again: its re-ask reason, else "new round posted <when> by <who>: <what>"."""
    if p.get("re_ask"):
        return p["re_ask"]
    t, la = _ts(ts), _ts((last or {}).get("at"))
    if not (t and la and t > la):
        return ""
    return f"new round posted {t.astimezone().strftime('%d %b %H:%M')} by {p.get('by') or '?'}: {p.get('what') or ''}".strip(": ")


def playtest_ask(t: dict, body: str) -> tuple[str, list[str]]:
    """(the line in the task's queue entry that asks Steven to play its build now, its Look for items), or ('', [])
    when no ask stands (Steven 2026-12-12: "If i'm asked to playtest, I want the version for me to play test, not
    the old ones"). A "- Playtest ask (date, who)" block asks unless an "Accepted: Steven" line is dated later or
    the same day. Without one: an accepted task asks nothing; a task done and awaiting acceptance asks with its
    status line; otherwise the status line, or the latest note's "Waiting on:", asks when it names Steven and a
    feel test or playtest."""
    if t["k"] in ("done", "parked"):
        return "", []
    acc = [_DATE.search(a.group(0)) for a in _ACCEPTED.finditer(body)]
    acc_on = max((d.group(0) for d in acc if d), default="")
    line, items = _ask_block(body)
    if line:
        d = _DATE.search(line)
        if not acc or (d and d.group(0) > acc_on):
            return line, items
        return "", []
    if acc:
        return "", []
    if t["k"] == "review":
        return t["status"], _look_for(body)
    if "steven" in t["status"].lower() and _PLAY_ASK.search(t["status"]):
        return t["status"], _look_for(body)
    waits = [ln for ln in body.splitlines() if "Waiting on:" in ln]
    if waits:
        w = waits[-1].split("Waiting on:", 1)[1]
        if "steven" in w.lower() and _PLAY_ASK.search(w):
            return waits[-1].strip(), _look_for(body)
    return "", []


def _ask_build(ask: str, builds: list[dict]) -> tuple[dict, str]:
    """(the build the ask names, how it was picked): the ask's own build folder, else the newest of the task."""
    named = [b for b in builds if Path(b["exe"]).parent.name in ask]
    if named:
        return named[0], "named in the ask"
    return builds[0], "the newest build of the task; the ask names none"


def playtests(sources: list | None = None) -> list[dict]:
    """One card per task that asks Steven to playtest now, with only the build it asks about. Older builds of the
    task ride along as 'older', for reference only: Play never launches them."""
    sources = sources if sources is not None else []
    _, tasks, bodies = queue(sources)
    ev = _read_events(sources)
    last: dict = {}
    for e in ev:
        p = e.get("payload") or {}
        if e.get("type") in ("score", "acceptance") and p.get("task"):
            last.setdefault(str(p["task"]), {})[e["type"]] = {"ts": e.get("ts"), **p}
        if e.get("type") == "dashboard.action" and p.get("action") == "playtest" and _launched(p.get("result")):
            last.setdefault(str(p.get("task")), {})["played"] = {"ts": e.get("ts"), "exe": p.get("exe")}
    out = []
    scores = _task_scores(ev)
    try:
        recs = replies.entries()
    except (replies.RepliesError, OSError):
        recs = []
    for t in tasks:
        if _closed_kind(t):
            continue
        ask, look = playtest_ask(t, bodies.get(t["n"], ""))
        if not ask:
            continue
        builds = dashactions.task_builds(str(t["n"]))
        if not builds:
            continue
        rep = root() / "reports"
        for b in builds:
            m = re.search(r"\b([0-9a-f]{7,10})\b", Path(b["exe"]).parent.name)
            b["commit"] = m.group(1) if m else ""
            b["smoke"] = _smoke_line(rep / b["report"], b["exe"]) or "no smoke result found in the report"
            b["built"] = datetime.fromtimestamp(b["mtime"]).isoformat(timespec="minutes")
        cur, picked = _ask_build(ask, builds)
        sc, posted = _task_score(scores, t["n"], cur["exe"]), _ask_posted(ask, t["n"], ev, cur["exe"])
        if sc and _ts(sc.get("ts")) and (posted is None or _ts(sc["ts"]) >= posted):
            continue                    # scored since the ask was posted: answered until the owner re-posts
        sc = _exe_score(scores, cur["exe"])
        if sc and _ts(sc.get("ts")) and (posted is None or _ts(sc["ts"]) >= posted):
            continue                    # this very build was scored (filed under another task): answered too
        look_from = "the playtest ask" if look else ""
        if not look:
            look, look_from = look_for(str(t["n"]), cur["exe"], ask_items=[])
        out.append({"task": t["n"], "title": t["title"], "k": t["k"], "ask": _plain(ask)[:400], "build": cur,
                    "picked": picked, "older": [b for b in builds if b is not cur],
                    "look_for": look[:8], "look_for_from": look_from, "look_for_missing": "" if look else NO_CHECKLIST,
                    "last_answer": (la := _task_last_answer(t["n"], ev, recs, _own_build_items(t["n"], ev, cur["exe"]))),
                    "re_ask": _new_round(*_latest_ready(t["n"], ev, cur["exe"]), la) if la else "", **last.get(str(t["n"]), {})})
    return out


def fold_playtests(pts: list, tj: dict | None) -> list:
    """The playtest cards to show: a card whose build an open To judge item plays (_same_exe) folds into that item,
    since its scored verdict already answers the playtest (Steven 2026-12-22: "I have 2 T110 in the "To judge"
    section. should this be just one?"). The item keeps the card's context: its ask, look-for list, "asked again"
    and last answer (as "playtest", and as its own re_ask / last_answer when it has none). Play still finds the
    build through playtests(), unfolded."""
    items = (tj or {}).get("items") or []
    out = []
    for p in pts:
        it = next((x for x in items if x.get("play") and x.get("play") != "main" and _same_exe(x["play"], p["build"]["exe"])), None)
        if it is None:
            out.append(p)
            continue
        it["playtest"] = {"task": p["task"], "title": p["title"], "ask": p.get("ask") or "", "look_for": p.get("look_for") or [],
                          "re_ask": p.get("re_ask") or "", "last_answer": p.get("last_answer")}
        if not it.get("re_ask") and p.get("re_ask"):
            it["re_ask"] = p["re_ask"]
        if not it.get("last_answer") and p.get("last_answer"):
            it["last_answer"] = p["last_answer"]
    return out


# The page, not the verb: "on the To judge page", never "waiting for Albin to judge gate 1" (Tor round 1 on 794d330)
_TJ_PAGE = re.compile(r"\bTo [Jj]udge\b")
_PLAIN_WORDS = {"steven", "judge", "page", "list", "item", "card", "confirm", "please", "before", "after", "today",
                "todays", "lane", "check", "your", "with", "from", "that", "this", "them", "then", "they", "what", "when",
                "which", "there", "their", "here", "have", "will", "would", "could", "should", "about", "into", "for"}


def _words(text: str, drop: str = "") -> set:
    """Content words of a line (4+ letters, not the plain words above, nor the session owner's name)."""
    out = {w.replace("'", "") for w in re.findall(r"[a-z][a-z']{3,}", (text or "").lower())}
    own = {drop.lower(), drop.lower() + "s"} if drop else set()       # "Alva", "Alva's"
    return {w for w in out if w not in _PLAIN_WORDS and w not in own}


def _session_target(card: dict, items: list, strict: bool = False) -> dict | None:
    """The To judge item a session's ask is about: one whose id the ask names; else, only when the ask points at the
    To judge page and its time is known, the item tied to that session (its owner's name, as "Alva" in "Alva: key
    hero clips", in the item's by / judge / owner / unblocks / title / what, or the same task) that was listed at or
    before the ask; of several, the newest. strict (an item already answered, Tor round 1): besides the tie, the
    item's title or what shares a content word with the ask, beyond the owner's name; else no match."""
    q = card.get("action") or ""
    low = q.lower()
    named = [x for x in items if x.get("id") and re.search(r"(?<![\w-])" + re.escape(str(x["id"]).lower()) + r"(?![\w-])", low)]
    if named:
        return named[0]
    since = _ts(card.get("since"))
    if not _TJ_PAGE.search(q) or since is None:
        return None                                  # no time: only an id match folds (fail closed: both show)
    owner = (card.get("session") or "").split(":", 1)[0].strip()
    name = str(card.get("session") or "")
    ask = q[len(name) + 1:] if name and q.startswith(name + ":") else q    # the ask itself, not the session's title

    def tied(x):
        if card.get("task") is not None and str(x.get("task") or "") == str(card["task"]):
            return True
        blob = " ".join(str(x.get(k) or "") for k in ("by", "judge", "owner", "unblocks", "title", "what"))
        return bool(owner) and bool(re.search(r"\b" + re.escape(owner) + r"\b", blob, re.I))
    cands = [x for x in items if tied(x) and _ts(x.get("ts")) and _ts(x.get("ts")) <= since]
    if strict:
        aw = _words(ask, owner)
        cands = [x for x in cands if aw & _words(f"{x.get('title') or ''} {x.get('what') or ''}", owner)]
    cands.sort(key=lambda x: _ts(x.get("ts")))
    return cands[-1] if cands else None


def fold_sessions(nd: dict, tj: dict | None) -> dict:
    """A session's ask that is about an open To judge item folds into that item, so the decision shows (and counts)
    once (Steven 2026-12-22 17:02: "this "To judge" feels like it's doubling up on something": Alva's "Steven to
    confirm the seed picks on the To judge page" beside the item kimodo-relaxstart1-picks). The item shows the
    session's line as "sessions". After his verdict on that item, the ask is answered: it leaves Needs you until the
    session asks again (a later "since"); only a strict match counts as answered, and every dropped ask is named in
    the sources (fail closed: a duplicate beats a hidden question, Tor round 1). Changes nd in place."""
    if not tj or tj.get("error"):
        return nd
    items = tj.get("items") or []
    verdicts = {}                                   # item id -> time of his latest Pass / Needs changes today
    for a in tj.get("answered") or []:
        t = _ts(a.get("ts"))
        if a.get("choice") in JUDGE_OPTIONS and a.get("item") and t:
            verdicts[a["item"]] = max(verdicts.get(a["item"]) or t, t)
    gone_items = []
    if verdicts:
        from kindling import judgeq
        allit = judgeq.items(_read_events([]))
        gone_items = [dict(allit[i], id=i) for i in verdicts if i in allit]
    drop, answered = set(), []
    for c in nd.get("cards") or []:
        if c.get("kind") != "session":
            continue
        it = _session_target(c, items)
        if it is not None:
            it.setdefault("sessions", []).append({"name": c.get("session"), "needs": c.get("action"), "since": c.get("since")})
            drop.add(id(c))
            continue
        done = _session_target(c, gone_items, strict=True)
        since = _ts(c.get("since"))
        if done is not None and since is not None and since <= verdicts[done["id"]]:
            drop.add(id(c))                         # his verdict on that item answered it
            answered.append(f"{c.get('session')} (by your verdict on {done['id']})")
    if drop:
        nd["cards"] = [c for c in nd["cards"] if id(c) not in drop]
        nd["groups"] = {g: sum(1 for c in nd["cards"] if c["group"] == g) for g in (nd.get("groups") or RANK)}
        nd["count"] = len(nd["cards"])
    if answered:
        nd.setdefault("sources", []).append(_src("session asks answered by To judge verdicts", "live sessions", True,
                                                 f"{len(answered)}: " + "; ".join(answered)))
    return nd


NO_CHECKLIST = "No checklist — ask the task session"


def _look_text(p: dict) -> str:
    return ("Look for: " + "; ".join(p["look_for"])) if p["look_for"] else p["look_for_missing"]


def play_build(task: str) -> dict | None:
    """The one build Play may launch for this task, or None when the task asks for no playtest now."""
    return next((p["build"] for p in playtests() if str(p["task"]) == str(task)), None)


CLOSED_KINDS = ("done", "parked")


_CLOSED_STATUS = re.compile(r"^\s*(?:done|closed|discarded)\b[^.;]*\b(?:closed|discarded)\b", re.I)


def _closed_kind(t: dict) -> str:
    """'done'/'parked' for a closed task, or 'closed' for a done one whose status says closed or discarded but has no
    acceptance line (the queue lists that as awaiting review). '' while open."""
    if t["k"] in CLOSED_KINDS:
        return t["k"]
    return "closed" if _CLOSED_STATUS.match(t.get("status") or "") else ""


def task_closed(task: str) -> str:
    """Why Play offers nothing for a closed task (2026-12-14: T100 was discarded yet offered Play), else ''."""
    _, tasks, _ = queue([])
    t = next((t for t in tasks if str(t["n"]) == str(task)), None)
    return _closed_kind(t) if t else ""


_LOOK_HEAD = re.compile(r"^\s*(?:[-*]\s+)?(?:#+\s*)?(?:\*\*)?look[ -]for\b[^\n]*$", re.I)
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*])\s+(.+)$")


def report_look_for(report: Path) -> list[str]:
    """The items under a report's "Look for" line (a bold bullet or heading followed by a numbered or bulleted list)."""
    try:
        lines = report.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    for i, ln in enumerate(lines):
        if _LOOK_HEAD.match(ln):
            items = []
            for nx in lines[i + 1:]:
                m = _LIST_ITEM.match(nx)
                if m and (nx[:1].isspace() or re.match(r"\s*\d", nx)):
                    items.append(_plain(m.group(1)))
                elif nx.strip() or items:
                    break
            if items:
                return items
    return []


def _own_build_items(task, ev: list, exe) -> set:
    """Ids of the task's review items that play another build of their own (not exe)."""
    return {(e.get("payload") or {}).get("id") for e in ev if e.get("type") == "review.ready"
            and str((e.get("payload") or {}).get("task") or "") == str(task) and not _round_of(e.get("payload") or {}, exe)}


def _same_exe(a, b) -> bool:
    return bool(a) and bool(b) and str(Path(str(a))).lower() == str(Path(str(b))).lower()


def look_for(task: str, exe: str | None = None, ask_items: list | None = None) -> tuple[list[str], str]:
    """What Steven checks when he plays this task's build (2026-12-14, Steven: "I need a checklist to be able to judge
    this playtest"): the open To judge item's list (the one playing this exe first), else the queue ask's, else the
    build report's "Look for" section; else the latest item, answered or not, that plays this very exe. ([], '') when
    none is written: never a made-up list."""
    items = [it for it in to_judge().get("items", []) if str(it.get("task")) == str(task) and it.get("look_for")
             and _round_of(it, exe)]           # never another build's list (2026-12-15: T110 card showed the baseline's)
    items.sort(key=lambda it: not _same_exe(it.get("play"), exe))
    if items:
        return list(items[0]["look_for"]), f"To judge item {items[0]['id']}"
    if ask_items is None:
        ask_items = next((p["look_for"] for p in playtests() if str(p["task"]) == str(task) and p.get("look_for_from") == "the playtest ask"), [])
    if ask_items:
        return list(ask_items), "the playtest ask"
    if exe:                                    # the latest To judge item that plays this very build, even if answered
        from kindling import judgeq
        past = [it for it in judgeq.items(_read_events([])).values()
                if str(it.get("task")) == str(task) and it.get("look_for") and _same_exe(it.get("play"), exe)]
        if past:
            it = max(past, key=lambda it: it.get("ts") or "")
            return list(it["look_for"]), f"To judge item {it['id']}"
    for b in dashactions.task_builds(str(task)):
        if exe is None or _same_exe(b["exe"], exe):
            got = report_look_for(root() / "reports" / b["report"])
            if got:
                return got, f"reports/{b['report']}"
    return [], ""


def judge_play_builds(task: str) -> list[dict]:
    """Builds an open To judge item asks Steven to play for this task (2026-12-13: the t114 card had a build but its
    task's queue entry had no playtest ask, so Play offered nothing). Only exes the task's own reports name and that
    exist (dashactions.task_builds), with the item's launch flags; never main, never an answered item."""
    # 2026-12-18, Steven on gym-start2: "I'm trying to playtest, but ... T113 is closed (done), so Play offers no build".
    # An open To judge card is a live ask even when its task is closed, so its own build stays playable.
    named = {str(Path(b["exe"])).lower(): b for b in dashactions.task_builds(str(task))}
    out = []
    for it in to_judge().get("items", []):
        pb = it.get("play_build") or {}
        if str(it.get("task")) != str(task) or it.get("play") in (None, "", "main") or not pb.get("exe"):
            continue
        b = named.get(str(Path(pb["exe"])).lower()) or _own_build(pb["exe"])
        if b and all(str(Path(o["exe"])).lower() != str(Path(b["exe"])).lower() for o in out):
            out.append(dict(b, args=list(pb.get("args") or []), report=f'{b["report"]} (To judge: {it["id"]})'))
    return out


def _own_build(exe: str) -> dict | None:
    """The item's own build when the task's reports do not name it (2026-12-15: ingrid's baseline-2026-12-15, filed
    under T110, offered no Play for its own exe and Play launched T110's build instead; Steven: "No build available").
    Only a player .exe that exists inside a Builds folder of the game or a Kindling copy; never main."""
    p = Path(exe)
    try:
        p = p.resolve()
    except OSError:
        return None
    if p.suffix.lower() != ".exe" or not p.is_file() or "crash" in p.name.lower() or p.parent.name.startswith(("main-", "master-")):
        return None
    for r in dashactions._build_roots():
        try:
            rel = p.relative_to((r / "Builds").resolve())
        except (ValueError, OSError):
            continue
        if len(rel.parts) == 2:
            return {"exe": str(p), "report": f"its own build {p.parent.name}", "mtime": p.stat().st_mtime, "args": []}
    return None


_LAUNCH_S: dict = {}


def _launched(result) -> bool:
    """A Play that started the game: launched, launching (taking the bench, Steven 2026-12-13) or the older queued."""
    return isinstance(result, str) and (result in ("launched", "queued for the gpu lock") or result.startswith("launching"))


def playtest_status(run_id: str) -> dict:
    from kindling import preempt
    st = preempt.read_status(run_id)
    if st is None:
        raise ValueError("no such playtest run (yet)")
    return st


def offered_args(exe: str, report_args=None) -> list[tuple]:
    """The launch-flag sets Play may add for this exe: none, the report line's, and each open To judge item's that
    plays this exe (2026-12-13, task 100's -kindlingWaterFftEveryFrame)."""
    from kindling import judgeq
    sets = [(), tuple(report_args or ())]
    for it in judgeq.items(_read_events([])).values():
        if it.get("state") != "with_judge" and it.get("play") and Path(it["play"]) == Path(exe):
            sets.append(tuple(it.get("play_args") or ()))
    return sets


def _check_args(exe: str, args, report_args=None) -> list[str]:
    args = dashactions.play_args(args)
    if tuple(args) not in offered_args(exe, report_args):
        raise PermissionError("those launch flags are not offered for this build (a report line or a To judge item names them)")
    return args


def playtest(task: str, exe: str, dry_run: bool, confirm_lane: bool = False, clicked_at: float | None = None,
             args=None) -> dict:
    """Play, then the build id of what was launched (playtest.build, by run_id): a Play counts only for that build."""
    bid = build_id(exe)                                  # read before launch: the build he is about to play
    out = _playtest(task, exe, dry_run, confirm_lane, clicked_at, args)
    if not out.get("dry_run") and out.get("run_id") and out.get("exe"):
        if not _same_exe(out["exe"], exe):
            bid = build_id(out["exe"])
        events.emit("playtest.build", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                    payload={"run_id": out["run_id"], "task": out.get("task"), "exe": out["exe"], "build_id": bid})
    return out


def _playtest(task: str, exe: str, dry_run: bool, confirm_lane: bool = False, clicked_at: float | None = None,
              args=None) -> dict:
    """Launch only the build the task's current ask names; never an older one, never a task that asks nothing.
    Task "main": only game main's newest playtest build (Steven 2026-12-12, main's exception to the asks-only rule)."""
    if task == "main":
        m = main_play()
        if not m.get("build"):
            raise PermissionError("there is no main playtest build (Builds/main-<sha>-playtest) to play")
        if exe != m["build"]["exe"]:
            raise PermissionError("that is not game main's newest playtest build; Play never launches an older build")
        return dashactions.launch_checked("main", exe, dry_run, confirm_lane=confirm_lane, clicked_at=clicked_at,
                                          args=_check_args(exe, args))
    if not str(task or "").strip():                      # a To judge card with no task: only its own build, task null
        b = next((x for x in taskless_play_builds() if Path(x["exe"]) == Path(exe)), None)
        if b is None:
            raise PermissionError("that build is not on an open To judge card, so Play does not launch it")
        return dashactions.launch_checked(None, b["exe"], dry_run, confirm_lane=confirm_lane, clicked_at=clicked_at,
                                          args=_check_args(b["exe"], args, b.get("args")))
    closed = task_closed(task)
    if closed:                                           # only an open To judge card's own build (judge_play_builds)
        b = next((x for x in judge_play_builds(task) if Path(x["exe"]) == Path(exe)), None)
        if b is None:
            raise PermissionError(f"T{task} is closed ({closed}), so Play offers no build")
        return dashactions.launch_checked(task, b["exe"], dry_run, confirm_lane=confirm_lane, clicked_at=clicked_at,
                                          args=_check_args(b["exe"], args, b.get("args")))
    b = play_build(task)
    if b is None or Path(exe) != Path(b["exe"]):
        jb = next((x for x in judge_play_builds(task) if Path(x["exe"]) == Path(exe)), None)
        if jb is None:
            raise PermissionError(f"T{task} has no current playtest ask, so Play offers no build" if b is None else
                                  "that is not the build this task asks you to test; Play never launches an older build")
        b = jb
    exe = b["exe"]                                       # the offered build's own path (D:/x and D:\\x are one build)
    if exe not in {x["exe"] for x in dashactions.task_builds(str(task))}:
        # a To judge item's own build, checked by judge_play_builds/_own_build above (the engine's offer list is the
        # task's reports only): launch it the same way, never main or a stray exe
        return dashactions.launch_checked(task, exe, dry_run, confirm_lane=confirm_lane, clicked_at=clicked_at,
                                          args=_check_args(exe, args, b.get("args")))
    return dashactions.playtest(task, exe, dry_run, confirm_lane=confirm_lane, clicked_at=clicked_at,
                                args=_check_args(exe, args, b.get("args")))


def gpu_busy() -> str:
    """'GPU busy: <holder>, about N min' when gpu is held, else ''."""
    try:
        rows = {r["name"]: r for r in locks.status(None)}
    except Exception as exc:     # fail closed: an unreadable lock dir is busy
        return f"GPU state unreadable: {exc}"
    g = rows.get("gpu")
    if not g or not g.get("held") or g.get("stale"):
        return ""
    left = ""
    if g.get("est_min") is not None and g.get("since"):
        try:
            gone = (datetime.now(timezone.utc) - datetime.fromisoformat(g["since"])).total_seconds() / 60
            left = f", about {max(0, round(g['est_min'] - gone))} min"
        except ValueError:
            pass
    return f"GPU busy: {g.get('by')}{left}"


# --- Cost per run --------------------------------------------------------------------------------------------------

def _client():
    from kindling.budget.client import BudgetClient
    return BudgetClient(root=root(), events_path=_events_path())


def cost(now: datetime | None = None) -> dict:
    """Spend per game against its limits and each estimate's state. Unreadable spend or limits: blocked, never $0."""
    from kindling.budget import approvals as ap, limits as lm
    from kindling.budget.client import _state
    from kindling.budget.ledger import LedgerError
    c = _client()
    now = now or c.now()
    try:
        lines = c.ledger.read()
    except LedgerError as exc:
        return {"blocked": f"spend ledger unreadable ({c.ledger.path}): {exc}; paid runs hold (rule 6)",
                "source": str(c.ledger.path)}
    try:
        lims = lm.load(c.limits_path)
    except lm.LimitsError as exc:
        return {"blocked": f"budget limits unreadable: {exc}; paid runs hold (rule 6)", "source": str(c.limits_path)}
    games = []
    for g, L in sorted(lims.items()):
        tot = c._totals(lines, g, now.date())
        games.append({"game": g, "ceiling_usd": L.ceiling_usd, "warn_usd": L.warn_usd,
                      "spent_today_usd": tot["spent_today_usd"], "spent_total_usd": tot["spent_total_usd"],
                      "reserved_usd": tot["reserved_usd"], "per_run_cap_usd": dict(L.per_run_cap_usd),
                      "points_today": tot["points_today"], "points_cap": L.generator_points_per_day})
    ests = []
    for ln in lines:
        if ln.get("kind") != "estimate":
            continue
        st = _state(lines, ln["estimate_id"])
        exp = datetime.fromisoformat(ln["expires_at"])
        approved = None
        try:
            ap.load(c.approvals_dir, ln, now)
            approved = "valid"
        except ap.ApprovalError as exc:
            approved = str(exc)
        if st["n_actuals"]:
            status = "ran"
        elif st["closed"]:
            status = "stopped at its cap"
        elif st["approval_used"]:
            status = "approved, running"
        elif approved == "valid":
            status = "approved, not run yet"
        elif now >= exp:
            status = "expired"
        elif not ln.get("paid") or not ln.get("estimate_usd"):
            status = "free (no approval needed)"
        else:
            status = "needs approval"
        L = lims.get(ln["game"])
        cap = (L.per_run_cap_usd or {}).get(ln["run_kind"]) if L else None
        ests.append({"estimate_id": ln["estimate_id"], "game": ln["game"], "run_kind": ln["run_kind"],
                     "what": f"{ln['run_kind']} run {ln.get('job_id') or ''} ({ln['provider']}/{ln['model']})".replace("  ", " "),
                     "job_id": ln.get("job_id"), "model": ln["model"], "estimate_usd": ln["estimate_usd"],
                     "per_run_cap_usd": cap, "paid": ln.get("paid"), "created_at": ln["created_at"],
                     "expires_at": ln["expires_at"], "status": status, "approval": approved,
                     "actual_usd": st["actual_usd"] if st["n_actuals"] else None})
    order = {"needs approval": 0, "approved, not run yet": 1, "approved, running": 2}
    ests.sort(key=lambda x: x["created_at"], reverse=True)          # newest first within each state
    ests.sort(key=lambda x: order.get(x["status"], 9))               # stable: waiting on Steven first
    return {"games": games, "estimates": ests[:40], "source": str(c.ledger.path), "limits": str(c.limits_path),
            "read_at": now.isoformat(timespec="seconds")}


# --- Steven-only actions (the server checks his token first) -----------------------------------------------------

def approve(estimate_id: str, hours: float = 2.0) -> dict:
    """Write approvals/<estimate_id>.json for one estimate, as Steven's click (rule 10), and log it. Never overwrites."""
    from kindling.budget import approvals as ap
    c = _client()
    now = c.now()
    est = next((l for l in c.ledger.read() if l.get("kind") == "estimate" and l.get("estimate_id") == estimate_id), None)
    if est is None:
        raise ValueError("no such estimate")
    cs = cost(now)
    if cs.get("blocked"):   # fail closed: no approval while spend or limits cannot be read (rule 6)
        raise ValueError(f"spend is blocked, so nothing can be approved: {cs['blocked']}")
    x = next(e for e in cs["estimates"] + [{"estimate_id": None}] if e["estimate_id"] in (estimate_id, None))
    if x.get("status") != "needs approval":
        raise ValueError(f"this estimate does not need an approval ({x.get('status', 'not listed')})")
    p = ap.path_for(c.approvals_dir, estimate_id)
    if p.exists():
        raise ValueError("an approval file already exists for this estimate")
    expires = min(datetime.fromisoformat(est["expires_at"]), now + timedelta(hours=hours))
    rec = ap.template(est, expires.isoformat(timespec="seconds"))
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    os.replace(tmp, p)
    events.emit("approval.saved", path=_events_path(), game=est["game"], project=est.get("project", "unspecified"),
                stream="dashboard", payload={"estimate_id": estimate_id, "max_usd": rec["max_usd"],
                                             "expires_at": rec["expires_at"], "by": "steven (dashboard)",
                                             "file": f"approvals/{p.name}"})
    return {"estimate_id": estimate_id, "max_usd": rec["max_usd"], "expires_at": rec["expires_at"],
            "file": f"approvals/{p.name}"}


def _played(task: str, exe=None) -> bool:
    """A dashboard Play of this task's build is logged: playtest.launched, or a launched dashboard.action playtest.
    Read from the events, not the playtest cards: a Play from a To judge card, or for a task with no open ask, counts
    too (Steven 2026-12-22: "I clicked on the link in this task section, but you think I didn't?"). With exe, only a
    Play of that very build counts: the build there now, by build id, not a build since rebuilt into the same folder."""
    ev = _read_events([])
    ids, cur = _play_build_ids(ev), (_build_stat(exe) if exe is not None else None)
    for e in ev:
        p = e.get("payload") or {}
        if str(p.get("task") or "") != str(task):
            continue
        if e.get("type") == "playtest.launched" or (e.get("type") == "dashboard.action" and p.get("action") == "playtest"
                                                    and _launched(p.get("result"))):
            if exe is None:
                return True
            if _same_exe(p.get("exe"), exe) and _of_this_build(ids.get(p.get("run_id")) or "", e.get("ts"), exe, cur):
                return True
    return False


def _score_check(task: str, fun, look, played_elsewhere: bool, exe=None) -> None:
    """The score's own refusals, without saving: used before a To judge verdict that carries a score."""
    try:
        fun, look = int(fun), int(look)
    except (TypeError, ValueError):
        raise ValueError("Fun and Look are whole numbers from 1 to 10") from None
    if fun not in FUN_LOOK or look not in FUN_LOOK:
        raise ValueError("Fun and Look are whole numbers from 1 to 10")
    if played_elsewhere:
        return
    if task == "main":
        if not ((main_play().get("latest") or {}).get("how") or "").startswith("Play"):
            raise ValueError("no Play of a main build is logged; play it first (or say you played it elsewhere)")
    elif not _played(task, exe):
        raise ValueError("no playthrough of this " + ("card's" if exe else "task's") +
                         " build is logged; play it first (or say you played it elsewhere)")


def score(task: str, fun, look, note: str = "", played_elsewhere: bool = False, with_verdict: str = "") -> dict:
    """Steven's Fun and Look (1-10) for a task's playtest, as a score event. No playthrough, no score (rule 5).
    Task "main": saved against "main" plus the commit of the build last played (Steven 2026-12-12)."""
    if task == "main":
        return _score_main(fun, look, note, played_elsewhere, with_verdict)
    tf = dashactions._task_file(task)
    try:
        fun, look = int(fun), int(look)
    except (TypeError, ValueError):
        raise ValueError("Fun and Look are whole numbers from 1 to 10") from None
    if fun not in FUN_LOOK or look not in FUN_LOOK:
        raise ValueError("Fun and Look are whole numbers from 1 to 10")
    if not played_elsewhere and not _played(task):
        raise ValueError("no playthrough of this task's build is logged; play it first (or say you played it elsewhere)")
    note = dashactions._one_line(note)
    payload = {"task": str(task), "fun": fun, "look": look, "note": note,
               "played": "elsewhere" if played_elsewhere else "dashboard", "by": "steven (dashboard)"}
    exe = "" if played_elsewhere else _played_exe(task, _read_events([]))
    if exe and not _played(task, exe):
        raise ValueError("this build was rebuilt since your last Play of it; play the new build first (or say you played it elsewhere)")
    if exe:
        payload["exe"] = exe                 # the build scored: it answers every request that plays this build
        payload["build_id"] = build_id(exe)
    if with_verdict:
        payload["with_verdict"] = with_verdict   # Undo of that verdict withdraws this score too
    ev = events.emit("score", path=_events_path(), game="kindling", project="unspecified", stream="dashboard", payload=payload)
    rec = replies.add("score", replies.task_target(task), note, task=str(task), title=dashactions.task_title(task),
                      fun=fun, look=look, with_verdict=with_verdict or None, event_id=ev["event_id"])
    return {**payload, "reply_id": rec["id"], "event_id": ev["event_id"], "file": str(tf)}


def _score_main(fun, look, note: str, played_elsewhere: bool, with_verdict: str = "") -> dict:
    try:
        fun, look = int(fun), int(look)
    except (TypeError, ValueError):
        raise ValueError("Fun and Look are whole numbers from 1 to 10") from None
    if fun not in FUN_LOOK or look not in FUN_LOOK:
        raise ValueError("Fun and Look are whole numbers from 1 to 10")
    m = main_play()
    last = m.get("latest") or {}
    if not played_elsewhere and not (last.get("how") or "").startswith("Play"):
        raise ValueError("no Play of a main build is logged; play it first (or say you played it elsewhere)")
    commit = last.get("commit") or ((m.get("build") or {}).get("commit") if played_elsewhere else "") or ""
    payload = {"task": "main", "commit": commit, "build": last.get("build") or (m.get("build") or {}).get("folder_name") or "",
               "fun": fun, "look": look, "note": dashactions._one_line(note),
               "played": "elsewhere" if played_elsewhere else "dashboard", "by": "steven (dashboard)"}
    if with_verdict:
        payload["with_verdict"] = with_verdict
    ev = events.emit("score", path=_events_path(), game="kindling", project="unspecified", stream="dashboard", payload=payload)
    return {**payload, "event_id": ev["event_id"]}


POINT_ACTIONS = ("decide", "accept", "approve", "sendback", "playtest")
MAIN_PT_RE = re.compile(r"^main-([0-9a-f]{7,40})-playtest$", re.I)


def _main_builds(game: Path) -> list:
    """Game main's playtest builds: Builds/main-<sha>-playtest folders holding a player, newest first."""
    out, b = [], game / "Builds"
    if not b.is_dir():
        return out
    for d in b.iterdir():
        m = MAIN_PT_RE.match(d.name)
        if not (m and d.is_dir()):
            continue
        exes = [e for e in d.glob("*.exe") if "crash" not in e.name.lower() and "unitycrashhandler" not in e.name.lower()]
        if exes:
            e = max(exes, key=lambda p: p.stat().st_mtime)
            out.append({"exe": str(e), "folder": str(d), "folder_name": d.name, "commit": m.group(1), "mtime": e.stat().st_mtime,
                        "built": datetime.fromtimestamp(e.stat().st_mtime).isoformat(timespec="minutes"),
                        "report": "Builds/" + d.name})
    out.sort(key=lambda x: -x["mtime"])
    return out


_MAIN_BUILD_JOB = re.compile(r"\bmain-[0-9a-f]{7,40}(?:-playtest)?\b|\bmain\b[^.;]{0,40}\bbuild\b|\bbuild\b[^.;]{0,40}\b(?:of|from|at) main\b", re.I)


def main_build_job() -> str:
    """A lock holder or waiter whose reason names a main build ('<by>: <why>'), or ''. Steven 2026-12-14 wanted the
    red box to say what to do: a fresh build already coming, or ask the coordinator. Runner lanes are not read here."""
    try:
        rows = locks.status(None)
    except Exception:  # noqa: BLE001 - unreadable locks: say nothing is coming, the coordinator is asked
        return ""
    for r in rows:
        for j in ([r] if r.get("held") and not r.get("stale") else []) + list(r.get("queue") or []):
            why = str(j.get("why") or "")
            if _MAIN_BUILD_JOB.search(why):
                return f"{j.get('by') or '?'}: {why}"
    return ""


def _older(n: int, what: str, built: str, commit: str) -> str:
    """'this build is N commits older than <what> (built 12 Dec from 56daf81)' (Steven 2026-12-14: "this feels
    ambiguous, 2 ahead of origin, or 252 past this build?")."""
    d = _ts(built) if built else None
    when = f"built {d.day} {d.strftime('%b')} from {commit}" if d else f"built from {commit}"
    return f"this build is {n} commit{'s' if n != 1 else ''} older than {what} ({when})"


def not_in_main(tj: dict) -> list:
    """What open To judge builds have that game main does not yet (2026-12-15, Steven played main twice expecting the
    baseline): each item playing its own build, with its title and its adds (or its title alone when none were
    written). Shown on the Play main card so the two cannot be confused."""
    out = []
    for x in tj.get("items") or []:
        pb = x.get("play_build") or {}
        if x.get("play") in ("", "main", None) or not pb or MAIN_PT_RE.match(Path(pb.get("exe") or "").parent.name or ""):
            continue
        out.append({"id": x["id"], "task": x.get("task"), "title": x.get("title") or x.get("what") or x["id"],
                    "adds": list(x.get("adds") or [])})
    return out


def main_play() -> dict:
    """The Play main card (Steven 2026-12-12: "playtests should have a section to play main, main should always have a
    latest playtest"): main's head, its newest playtest build (current when built from the head), and main's latest
    playtest: the newest Play of any build in game Builds/main-*, with a "main" score given after it."""
    game = Path(dashactions.GAME_ROOT)
    head = _git(game, "rev-parse", "main")
    job = main_build_job()
    # a build still being written (its folder named by the running build's lock reason) is never offered: Play would
    # launch a half-written player (2026-12-15, Bengt's main-9385e09-playtest)
    builds = [x for x in _main_builds(game) if not (job and x["folder_name"].lower() in job.lower())]
    b = builds[0] if builds else None
    if b:
        b["current"] = bool(head) and head.lower().startswith(b["commit"].lower())
        if not b["current"]:
            n = _git(game, "rev-list", "--count", f"{b['commit']}..main")
            b["why"] = _older(int(n), "main", b.get("built") or "", b["commit"]) if n else "built from a commit not on main"
        else:
            b["why"] = "built from main's head"
    launches, scores = _playtest_records([])
    mine = [l for l in launches if re.search(r"[\\/]builds[\\/]main-[0-9a-f]{7,40}", str(l["exe"]).lower())
            and str(l["exe"]).lower().replace("/", "\\").startswith(str(game).lower().rstrip("\\/") + "\\")]
    sc = scores.get("main")
    latest = None
    if mine:
        l = mine[-1]
        folder = Path(l["exe"]).parent.name
        m = re.match(r"main-([0-9a-f]{7,40})", folder, re.I)
        s2 = sc if sc and (_ts(sc["ts"]) or datetime.min.replace(tzinfo=timezone.utc)) >= (_ts(l["ts"]) or datetime.max.replace(tzinfo=timezone.utc)) else None
        latest = {"played": l["ts"], "how": "Play on the dashboard" + (" (queued for the gpu)" if l["result"] == "queued for the gpu lock" else ""),
                  "click_to_launch_s": _LAUNCH_S.get(l.get("run_id")),
                  "task": l["task"] or "", "build": folder, "commit": m.group(1) if m else "", "score": s2}
    elif sc:
        latest = {"played": sc["ts"], "how": "scored, played elsewhere" if sc.get("played") == "elsewhere" else "scored",
                  "task": "main", "build": sc.get("build") or "", "commit": sc.get("commit") or "", "score": sc}
    return {"head": head[:9], "head_subject": _git(game, "log", "-1", "--format=%s", "main")[:120] if head else "",
            "build": b, "older": [{"folder_name": x["folder_name"], "built": x["built"]} for x in builds[1:4]],
            "latest": latest, "builds_dir": str(game / "Builds"),
            "building": job if not (b and b["current"]) else "",
            "missing": ("" if b and b["current"] else
                        "A fresh main build is being made" if job else "No current main build: ask the coordinator")}


def taskless_play_builds() -> list[dict]:
    """Builds of open To judge items that name no task (2026-12-23: the controls-gamepad card's Play said "not a task
    id: ''"): only the item's own existing player exe (_own_build), with its flags; never main, never a stray exe."""
    out = []
    for it in to_judge().get("items", []):
        pb = it.get("play_build") or {}
        if it.get("task") or it.get("play") in (None, "", "main") or not pb.get("exe"):
            continue
        b = _own_build(pb["exe"])
        if b and all(str(Path(o["exe"])).lower() != str(Path(b["exe"])).lower() for o in out):
            out.append(dict(b, args=list(pb.get("args") or []), report=f'{b["report"]} (To judge: {it["id"]})',
                            item=it["id"], look_for=list(it.get("look_for") or [])))
    return out


def taskless_task_info(exe: str = "") -> dict:
    """/api/task/ (no task) for the Play dialog: a taskless To judge card's own build and its look-for list."""
    jb = taskless_play_builds()
    free, why = dashactions.bench_check()
    lane = dashactions.in_lane()
    b = next((x for x in jb if exe and Path(x["exe"]) == Path(exe)), jb[0] if jb else None)
    return {"task": None, "builds": jb, "main_build": None, "media": [],
            "play_note": "" if jb else "No open To judge card without a task has a build to play.",
            "look_for": (b or {}).get("look_for") or [], "look_for_from": f"To judge: {b['item']}" if b else "",
            "bench_free": free, "bench_why": why, "late_evening_lane": lane, "lane_warning": dashactions.LANE_WARNING if lane else ""}


def main_task_info() -> dict:
    """/api/task/main for the Play dialog: only main's newest playtest build, with the same bench state as a task."""
    m = main_play()
    free, why = dashactions.bench_check()
    lane = dashactions.in_lane()
    b = m.get("build")
    return {"task": "main", "builds": [{"exe": b["exe"], "report": b["folder_name"] + (" (current)" if b["current"] else " (stale: " + b["why"] + ")"),
                                         "mtime": b["mtime"]}] if b else [],
            "main_build": None, "media": [], "play_note": "" if b else "No main playtest build in Builds/ (main-<sha>-playtest).",
            "bench_free": free, "bench_why": why, "late_evening_lane": lane, "lane_warning": dashactions.LANE_WARNING if lane else ""}


def accept(task: str, today: str | None = None) -> dict:
    """Write 'Accepted: Steven, <date>' on a task that is done and awaiting acceptance, and an acceptance event."""
    tf = dashactions._task_file(task)
    raw = tf.read_bytes().decode("utf-8")
    st = re.search(r"^- Status: (.*)$", raw, re.M)
    if QS.classify(st.group(1).strip() if st else "", raw) != "review":
        raise ValueError(f"task {task} is not done and awaiting acceptance")
    today = today or date.today().isoformat()
    line = f"- Accepted: Steven, {today} (dashboard)\n"
    tmp = tf.with_suffix(".md.tmp")
    tmp.write_bytes((raw.rstrip("\n") + "\n" + line).encode("utf-8"))
    os.replace(tmp, tf)
    dashactions._reindex(tf)
    events.emit("acceptance", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                payload={"task": str(task), "verdict": "accepted", "by": "steven (dashboard)", "line": line.strip()})
    return {"task": str(task), "verdict": "accepted", "line": line.strip(), "file": str(tf)}


def send_back(task: str, reason: str, now: datetime | None = None, **extra) -> dict:
    """Send a task's work back: a signed notes line, a reply for its session, and an acceptance event."""
    tf = dashactions._task_file(task)
    reason = dashactions._one_line(reason, 2000)
    if not reason:
        raise ValueError("say what to change (the reason goes to the session)")
    stamp = (now or datetime.now()).strftime("%Y-%m-%d %H:%M")
    dashactions._append_note(tf, f"  - Steven, sent back (dashboard, {stamp}): {reason}\n")
    rec = replies.add("sent_back", replies.task_target(task), reason, task=str(task), title=dashactions.task_title(task), **extra)
    events.emit("acceptance", path=_events_path(), game="kindling", project="unspecified", stream="dashboard",
                payload={"task": str(task), "verdict": "sent_back", "reason": reason, "by": "steven (dashboard)"})
    return {"task": str(task), "verdict": "sent_back", "reason": reason, "reply_id": rec["id"]}


def reply(target: str, text: str) -> dict:
    """Steven's reply to Claude Code on a task or a session: one open line in logs/steven-replies.jsonl."""
    m = re.fullmatch(r"task:(\d{1,4}[a-z]?)", target or "")
    task, title = (m.group(1), dashactions.task_title(m.group(1))) if m else (None, "")
    rec = replies.add("reply", target, text, task=task, title=title)
    dashactions.log("reply", {"reply_id": rec["id"], "target": target, "chars": len(rec["text"])})
    return rec


def thread(target: str) -> list[dict]:
    m = re.fullmatch(r"task:(\d{1,4}[a-z]?)", target or "")
    if m:
        return replies.for_task(m.group(1))
    return [r for r in replies.entries() if r.get("target") == target]


# The page's right column (Steven 2026-12-12, "Queued and running"): the latest events as a feed, one plain line each.
# Paths and command lines stay out of it: the line names the task, step or estimate, never a file or an argument list.
_FEED_KIND = {"job": "job", "runner": "job", "spend": "spend", "budget": "spend", "approval": "spend", "acceptance": "accept",
              "score": "play", "dashboard": "action", "todo": "todo", "gate": "gate", "step": "step", "build": "build",
              "reconcile": "check"}


def _feed_line(e: dict) -> str:
    t, p = e.get("type", ""), e.get("payload") or {}
    if t == "dashboard.action":
        a = p.get("action", "action")
        if a == "playtest":
            return (f"Playtest T{p.get('task')} " + ("launched" if p.get("result") == "launched" else
                    "refused: " + "; ".join(p.get("refused_because") or [])[:120] if p.get("result") == "refused" else str(p.get("result", ""))))
        return f"{a.capitalize()}" + (f" T{p['task']}" if p.get("task") else "") + (f": {p['result']}" if p.get("result") else "")
    if t == "acceptance":
        return f"T{p.get('task')} " + ("accepted" if p.get("verdict") == "accepted" else "sent back") + (f": {p['reason'][:100]}" if p.get("reason") else "")
    if t == "score":
        return f"Score T{p.get('task')}: fun {p.get('fun')}, look {p.get('look')}"
    if t.startswith("job."):
        what = p.get("title") or e.get("step") or p.get("step") or "job"
        return f"Job {t[4:]}: {what}" + (f" ({p['status']})" if p.get("status") else "")
    if t == "runner.job":
        return f"Runner job {p.get('state') or p.get('status') or 'recorded'}" + (f": {p['step']}" if p.get("step") else "")
    if t == "runner.action":
        return f"Runner {p.get('action', 'action')}" + (f" from {p['source']}" if p.get("source") else "")
    if t == "spend.recorded":
        return f"Spend recorded: {p.get('run_kind', 'run')} ${float(p.get('cost_usd') or 0):.2f}"
    if t == "approval.saved":
        return f"Spend approved up to ${float(p.get('max_usd') or 0):.2f}"
    if t == "budget.hold":
        return f"Run held: {p.get('reason', '')[:100]}"
    if t.startswith("todo."):
        return ("To-do opened: " + str(p.get("action", ""))[:100]) if t == "todo.opened" else f"To-do closed: {p.get('todo_id', '')}"
    if t == "gate.failed":
        return f"Gate failed: {p.get('request_id', '')}"
    if t == "step.status":
        return f"Step {p.get('step_no')}: {str(p.get('state', '')).replace('_', ' ')}"
    if t == "build.recorded":
        return f"Build {p.get('build_id', '')}: smoke {p.get('smoke', '')}"
    if t == "reconcile.check":
        return f"Reconcile {p.get('level', '')}: {p.get('result', '')}"
    return t


def feed(limit: int = 12) -> dict:
    """The latest `limit` events, newest first: {"items": [{ts, type, kind, line}], "source": path} or a named block."""
    srcs: list = []
    ev = _read_events(srcs)
    if srcs and not srcs[0]["ok"]:
        return {"items": [], "source": srcs[0]["path"], "blocked": srcs[0]["reason"]}
    ev = sorted((e for e in ev if e.get("ts")), key=lambda e: e["ts"])[-limit:][::-1]
    return {"items": [{"ts": e["ts"], "type": e.get("type", ""), "kind": _FEED_KIND.get(e.get("type", "").split(".")[0], "event"),
                       "line": _feed_line(e)} for e in ev], "source": str(_events_path())}


# --- Metrics (Steven 2026-12-12, "more ideas for widgets on the dashboard:") --------------------------------------
# Real sources only. Locks: the live view (holders, waiters, how long each has waited). Runs: the job runner's
# job.queued / job.started / job.finished events in logs/events.jsonl. There is no lock history log, so lock wait and
# hold durations over time are not offered; the timings are the runner's jobs.
def _ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def _spread(xs: list[float]) -> dict | None:
    if not xs:
        return None
    xs = sorted(xs)
    m = len(xs) // 2
    med = xs[m] if len(xs) % 2 else (xs[m - 1] + xs[m]) / 2
    return {"n": len(xs), "min": xs[0], "median": med, "max": xs[-1]}


def metrics(view: dict | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    view = view if view is not None else jobview.payload()
    srcs: list = []
    long_min = jobview.LONG_WAIT_MIN
    locks_out = []
    for r in view.get("resources", []):
        q = r.get("queue") or []
        waited = [(now - t).total_seconds() / 60 for t in (_ts(w.get("enqueued")) for w in q) if t]
        since = _ts(r.get("since")) if r.get("held") else None
        over = bool(since and r.get("est_min") is not None and now > since + timedelta(minutes=r["est_min"]))
        locks_out.append({"name": r["name"], "held": bool(r.get("held")), "by": r.get("by") if r.get("held") else None,
                          "over": over, "waiting": len(q), "long": sum(1 for m in waited if m > long_min)})
    active = [j for l in view.get("lanes", []) for j in (l.get("active") or [])]
    ev = _read_events(srcs)
    today = now.astimezone().date()
    q_at, s_at, runs = {}, {}, []
    done_today = failed_today = 0
    for e in ev:
        t, ts, p = e.get("type"), _ts(e.get("ts")), e.get("payload") or {}
        if not ts:
            continue
        local_today = ts.astimezone().date() == today
        jid = e.get("job_id")
        if t == "job.queued" and jid:
            q_at[jid] = ts
        elif t == "job.started" and jid:
            s_at[jid] = ts
        elif t == "job.finished":
            ok = p.get("status") == "ok"
            runs.append({"ts": e["ts"], "ok": ok, "status": p.get("status") or "unknown", "step": e.get("step") or ""})
            if jid in s_at:
                runs[-1]["run_s"] = (ts - s_at[jid]).total_seconds()
            if local_today:
                done_today += ok
                failed_today += not ok
        elif t == "acceptance" and local_today and p.get("verdict") == "accepted":
            done_today += 1
        elif t == "dashboard.action" and local_today and p.get("result") == "refused" and p.get("action") != "refused":
            failed_today += 1
    waits = [(s_at[j] - q_at[j]).total_seconds() for j in s_at if j in q_at and s_at[j] >= q_at[j]]
    run_s = [r["run_s"] for r in runs if "run_s" in r and r["run_s"] >= 0]
    _, tasks, _ = queue(srcs)
    board = {}
    for t in tasks:
        board[t["k"]] = board.get(t["k"], 0) + 1
    dated = sorted(r["ts"] for r in runs)
    return {"at": now.isoformat(timespec="seconds"), "locks": locks_out, "long_min": long_min,
            "tiles": {"waiting": sum(l["waiting"] for l in locks_out) + sum(1 for j in active if j.get("state") == "queued"),
                      "running": sum(l["held"] for l in locks_out) + sum(1 for j in active if j.get("state") == "running"),
                      "done_today": done_today, "failed_today": failed_today,
                      "sent_back": sum(1 for t in tasks if t.get("sent_back") and t["k"] != "done")},
            "board": board, "runs": runs[-500:],
            "times": {"queue_wait_s": _spread(waits), "run_s": _spread(run_s),
                      "first": dated[0] if dated else None, "last": dated[-1] if dated else None},
            "sources": srcs}


# --- Forecast (Steven 2026-12-12: "show timeline and forecast of when which job will be done next, make swimlanes for
# each agent", then "above the swimlanes the queue") ----------------------------------------------------------------
# Each lock is a line: the holder ends at its start + --est-min (now, if it is already over: it ends no earlier than
# now, and nobody knows how much later); then the waiters take it one after another, in the order lock.py would give
# it at that moment (kindling.locks.order: starve cap, priority, join order), each for its own --est-min. A run with no
# estimate ends at an unknown time, and everything after it on that lock starts at an unknown time: nothing is guessed.
# Past bars are the job runner's jobs (job.started / job.finished) and, once task 116's lock history is logging,
# finished lock runs (lock.released / lock.reaped), each in its holder's lane.
LANE_DAY_END, LANE_HARD_STOP = 18, 22      # the day lane ends at 18:00; the late-evening lane stops hard at 22:00


def _iso(t):
    return t.isoformat(timespec="seconds") if t else None


def forecast(view: dict | None = None, now: datetime | None = None, past_hours: float = 168.0) -> dict:
    from kindling import locks as L
    now = now or datetime.now(timezone.utc)
    view = view if view is not None else jobview.payload()
    items = []
    for r in view.get("resources", []):
        name, t, known, floor = r["name"], now, True, False     # floor: the holder is over its estimate, so later times are earliest-possible
        if r.get("held"):
            since = _ts(r.get("since")) or now
            est = r.get("est_min")
            end = since + timedelta(minutes=est) if est is not None else None
            over = end is not None and end < now
            items.append({"agent": r.get("by") or "unknown", "resource": name, "what": r.get("why") or "", "state": "running",
                          "start": _iso(since), "end": _iso(max(end, now) if end else None), "est_end": _iso(end),
                          "est_min": est, "over_min": round((now - end).total_seconds() / 60) if over else 0,
                          "job": bool(r.get("job")), "place": 0})
            if end is None:
                known = False
            else:
                t, floor = max(end, now), over
        rest = [dict(w, _k=i) for i, w in enumerate(sorted((r.get("queue") or r.get("waiters") or []), key=lambda w: str(w.get("enqueued") or "")))]
        place = 0
        while rest:
            place += 1
            nxt = L.order(rest, now=t if known else now)[0]
            rest = [w for w in rest if w["_k"] != nxt["_k"]]
            est = nxt.get("est_min")
            start = t if known else None
            end = start + timedelta(minutes=est) if (start is not None and est is not None) else None
            items.append({"agent": nxt.get("by") or "unknown", "resource": name, "what": nxt.get("why") or "", "state": "queued",
                          "start": _iso(start), "end": _iso(end), "est_end": _iso(end), "est_min": est, "over_min": 0,
                          "enqueued": nxt.get("enqueued"), "priority": bool(nxt.get("priority")), "order_why": nxt.get("order_why", ""),
                          "job": bool(nxt.get("job")), "place": place, "earliest": floor})
            if end is None:
                known = False
            else:
                t = end
    srcs: list = []
    past, started = [], {}
    cut = now - timedelta(hours=past_hours)
    points = []                                                 # Steven 2026-12-12: history stays on the timeline
    for e in _read_events(srcs):
        ts, jid = _ts(e.get("ts")), e.get("job_id")
        pl0 = e.get("payload") or {}
        if ts and ts >= cut and (e.get("type") in ("acceptance", "score") or
                                 (e.get("type") == "dashboard.action" and pl0.get("action") in POINT_ACTIONS
                                  and (pl0.get("action") != "playtest" or _launched(pl0.get("result"))))):
            t0_ = e.get("type")
            act = pl0.get("action") if t0_ == "dashboard.action" else t0_
            what = {"decide": f"decision: {pl0.get('decides') or ''} = {pl0.get('choice') or ''}",
                    "accept": f"accepted task {pl0.get('task') or ''}", "acceptance": f"{(pl0.get('verdict') or 'acceptance').replace('_', ' ')}: task {pl0.get('task') or ''}",
                    "approve": f"spend approved {pl0.get('estimate_id') or ''}", "sendback": f"sent back task {pl0.get('task') or ''}",
                    "score": f"score task {pl0.get('task') or ''}: fun {pl0.get('fun')}, look {pl0.get('look')}",
                    "playtest": f"playtest {pl0.get('task') or ''}: {Path(str(pl0.get('exe') or '')).parent.name} ({pl0.get('result') or ''})"}.get(act, act)
            points.append({"lane": "Steven", "at": _iso(ts), "kind": "decision" if act in ("decide", "accept", "acceptance", "approve", "sendback") else act,
                           "what": _plain(what)[:200]})
        if ts and ts >= cut and e.get("type") in ("lock.released", "lock.reaped") and not (e.get("payload") or {}).get("waiter"):
            pl = e.get("payload") or {}; st = _ts(pl.get("since"))     # task 116: finished lock runs
            if st:
                code = pl.get("exit_code")
                past.append({"agent": pl.get("by") or "unknown", "resource": pl.get("lock") or "lock", "what": _plain(pl.get("why") or "")[:200],
                             "start": _iso(st), "end": _iso(ts), "ok": e["type"] == "lock.released" and code in (0, None),
                             "outcome": "holder ended, lock reaped" if e["type"] == "lock.reaped" else
                             ("finished ok" if code == 0 else f"exit {code}" if code is not None else "released")})
            continue
        if not ts or not jid:
            continue
        if e.get("type") == "job.started":
            started[jid] = (ts, e.get("payload") or {}, e.get("step"))
        elif e.get("type") == "job.finished" and jid in started and ts >= cut:
            st, sp, step = started[jid]
            fp = e.get("payload") or {}
            if sp.get("session"):                              # tools/job.py: the owner's lane, no lock
                past.append({"agent": sp.get("by") or "unknown", "resource": "no lock", "what": _plain(sp.get("title") or "")[:200],
                             "start": _iso(st), "end": _iso(ts), "ok": fp.get("status") == "ok",
                             "outcome": {"ok": "finished ok", "blocked": "blocked"}.get(fp.get("status"), "failed")})
                continue
            past.append({"agent": "job runner", "resource": f"runner: {sp.get('lane') or 'runner'}", "what": step or "job",
                         "start": _iso(st), "end": _iso(ts), "ok": fp.get("status") == "ok"})
    for sj in open_session_jobs():                              # tools/job.py jobs: running in their owner's lane, no lock
        since = _ts(sj["start"]) or now
        est = sj.get("est_min")
        end = since + timedelta(minutes=est) if est is not None else None
        over = end is not None and end < now
        items.append({"agent": sj["by"], "resource": "no lock", "what": sj["what"], "state": "running",
                      "start": _iso(since), "end": _iso(max(end, now) if end else None), "est_end": _iso(end), "est_min": est,
                      "over_min": round((now - end).total_seconds() / 60) if over else 0, "job": False, "session": True, "place": 0})
    ends = [(i, _ts(x["end"])) for i, x in enumerate(items) if x["end"] and x["over_min"] == 0]
    nxt = min(ends, key=lambda p: p[1])[0] if ends else None
    local = now.astimezone()
    day_end = local.replace(hour=LANE_DAY_END, minute=0, second=0, microsecond=0)
    stop = local.replace(hour=LANE_HARD_STOP, minute=0, second=0, microsecond=0)
    for x in items:
        e = _ts(x["end"])
        x["past_stop"] = bool(e and e > stop)
        x["end_unknown"] = x["end"] is None
    try:                                                        # main's commits as merge markers (first parent)
        game = Path(dashactions.GAME_ROOT)
        for line in _git(game, "log", "main", "--first-parent", f"--since={cut.isoformat()}", "--format=%h%x09%cI%x09%s").splitlines():
            h_, t_, s_ = (line.split("\t", 2) + ["", ""])[:3]
            points.append({"lane": "game main", "at": _iso(_ts(t_) or now), "kind": "merge", "what": f"{h_} {s_[:160]}"})
    except Exception:  # noqa: BLE001 - no git: no merge markers, and the key says where they come from
        pass
    return {"at": _iso(now), "items": items, "past": past, "points": points, "next": nxt, "past_hours": past_hours,
            "day_end": _iso(day_end), "hard_stop": _iso(stop), "sources": srcs}


# --- Branches and their builds (Steven 2026-12-12: "the playtests main page, show branches and where current playtest
# builds exist, below the top section asking for feedback on a specific playtest") ------------------------------------
# One row per checkout: the game itself (its main) and each Kindling copy that is a git checkout. Everything comes from
# git (branch, head, ahead/behind game main) and the checkout's own Builds folder (newest player .exe). Builds carry no
# commit stamp; a folder name that names a commit of that repo (main-d5b4fc1) counts as one, otherwise the commit is
# "not recorded" and staleness is judged by time: the branch head committed after the build was made.
_BR_CACHE: dict = {}
BRANCH_CACHE_S = 120


def _git(repo: Path, *args, timeout: int = 20) -> str:
    import subprocess
    r = subprocess.run(["git", "-C", str(repo), "-c", "safe.directory=*", *args], capture_output=True, text=True,
                       timeout=timeout)
    return r.stdout.strip() if r.returncode == 0 else ""


# The game's controls table, for every Play card (Steven 2026-12-22, playtesting with a controller). Read-only from git:
# game main first, the task branch until it is merged; never a checkout, never a write.
CONTROLS_PATH = "Production/Design/controls.md"
CONTROLS_REFS = ("main", "refs/heads/task/controls-gamepad")


_CTRL_CACHE: dict = {}
CONTROLS_CACHE_S = 60


def controls_doc(text: bool = False) -> dict:
    """{"ref", "commit"} (and "text" when asked) of the first ref holding the controls table, else {"missing": ...}.
    An empty file counts as missing on that ref. /api/jobs reads it through a 60 s cache; git gets 5 s a call."""
    game = Path(dashactions.GAME_ROOT)
    hit = _CTRL_CACHE.get(str(game))
    if not text and hit and time.monotonic() - hit[0] < CONTROLS_CACHE_S:
        return dict(hit[1])
    for ref in CONTROLS_REFS:
        body = _git(game, "show", f"{ref}:{CONTROLS_PATH}", timeout=5)
        if body:
            out = {"ref": ref.removeprefix("refs/heads/"), "commit": _git(game, "rev-parse", "--short", ref, timeout=5),
                   "path": CONTROLS_PATH}
            _CTRL_CACHE[str(game)] = (time.monotonic(), dict(out))
            return dict(out, text=body) if text else out
    out = {"missing": f"{CONTROLS_PATH} is on none of: " + ", ".join(r.removeprefix("refs/heads/") for r in CONTROLS_REFS)}
    _CTRL_CACHE[str(game)] = (time.monotonic(), dict(out))
    return out


def _newest_build(repo: Path) -> tuple[dict | None, int]:
    b, best, n = repo / "Builds", None, 0
    if not b.is_dir():
        return None, 0
    for d in b.iterdir():
        if not d.is_dir():
            continue
        exes = [e for e in d.glob("*.exe") if "crash" not in e.name.lower()]
        if not exes:
            continue
        n += 1
        e = max(exes, key=lambda p: p.stat().st_mtime)
        c = {"folder": str(d), "exe": str(e), "mtime": e.stat().st_mtime}
        if best is None or c["mtime"] > best["mtime"]:
            best = c
    return best, n


def _branch_task(branch: str, copy: str, tasks: list, bodies: dict) -> str | None:
    """The task a checkout belongs to: the number in the branch name (rasmus/96-urt) if that task exists, else the
    newest task naming the branch, else the newest naming the copy folder (copies/animmain). None when nothing says."""
    have = {str(t["n"]) for t in tasks}
    newest = lambda ns: str(max(ns, key=lambda n: int(re.sub(r"\D", "", str(n)) or 0)))
    m = re.search(r"(?:^|/)(\d{1,3})-", branch or "")
    if m and m.group(1) in have:
        return m.group(1)
    if branch and branch not in ("main", "master"):
        hits = [t["n"] for t in tasks if branch in bodies.get(t["n"], "")]
        if hits:
            return newest(hits)
    if copy:
        pat = re.compile(r"copies[\\/]" + re.escape(copy) + r"\b")
        hits = [t["n"] for t in tasks if pat.search(bodies.get(t["n"], ""))]
        if hits:
            return newest(hits)
    return None


def _playtest_records(sources: list) -> tuple[list, dict]:
    """Play launches from the dashboard (dashboard.action playtest, launched or queued) in time order, and the latest
    score per task (score events, with the time)."""
    launches, scores = [], {}
    for e in _read_events(sources):
        p = e.get("payload") or {}
        if e.get("type") == "dashboard.action" and p.get("action") == "playtest" and _launched(p.get("result")) and p.get("exe"):
            launches.append({"ts": e.get("ts"), "exe": p["exe"], "task": str(p.get("task") or ""), "result": p.get("result"),
                             "run_id": p.get("run_id")})
        elif e.get("type") == "playtest.launched" and p.get("run_id"):
            _LAUNCH_S[p["run_id"]] = p.get("click_to_launch_s")
        elif e.get("type") == "score" and p.get("task"):
            scores[str(p["task"])] = {"ts": e.get("ts"), "fun": p.get("fun"), "look": p.get("look"), "note": p.get("note") or "",
                                      "played": p.get("played") or ""}
    return launches, scores


def _latest_playtest(repo: Path, task: str, launches: list, scores: dict, newest_folder: str | None) -> dict | None:
    """This checkout's latest playtest from the records (Steven 2026-12-12: "list latest playtests, even if there's no
    ask"): the newest Play launch of a build inside it, with that task's score if given after the launch; or, with no
    launch, a score for the branch's task played elsewhere. None when nothing records one."""
    root_s = str(repo).lower().rstrip("\\/") + "\\"
    mine = [l for l in launches if str(l["exe"]).lower().replace("/", "\\").startswith(root_s)]
    if mine:
        l = mine[-1]; sc = scores.get(l["task"])
        if sc and (_ts(sc["ts"]) or datetime.min.replace(tzinfo=timezone.utc)) < (_ts(l["ts"]) or datetime.min.replace(tzinfo=timezone.utc)):
            sc = None
        folder = str(Path(l["exe"]).parent)
        return {"played": l["ts"], "how": "Play on the dashboard" + (" (queued for the gpu)" if l["result"] == "queued for the gpu lock" else ""),
                  "click_to_launch_s": _LAUNCH_S.get(l.get("run_id")),
                "task": l["task"], "build": Path(folder).name, "exe": Path(l["exe"]).name,
                "newest": bool(newest_folder) and folder.lower() == str(newest_folder).lower(), "score": sc}
    sc = scores.get(task) if task else None
    if sc:
        return {"played": sc["ts"], "how": "scored, played elsewhere" if sc.get("played") == "elsewhere" else "scored",
                "task": task, "build": "", "exe": "", "newest": None, "score": sc}
    return None


def _main_row(game: Path, gm: str, rows: list) -> dict | None:
    """Game main, pinned first on the Branches page (Steven 2026-12-12: "list main at the very top"): its head commit,
    subject and age, ahead and behind origin/main, and the game checkout's newest build, latest playtest and ask."""
    if not gm:
        return None
    g = next((r for r in rows if r["repo"] == "game"), None)
    row = {"repo": "game", "branch": "main", "is_main": True, "head": gm[:9],
           "head_time": _git(game, "log", "-1", "--format=%cI", gm), "head_subject": _git(game, "log", "-1", "--format=%s", gm)[:120],
           "path": str(game)}
    ob = _git(game, "rev-list", "--left-right", "--count", "main...origin/main")
    if ob:
        a, b = (int(x) for x in ob.split())
        row.update(origin_ahead=a, origin_behind=b)
    else:
        row.update(origin_ahead=None, origin_behind=None)
    row["same_as_checkout"] = bool(g and g["branch"] == "main")
    row["checkout_on"] = g["branch"] if g else ""
    for k in ("build", "builds", "playtest", "ask_task", "ask_task_other_build", "task"):
        row[k] = g.get(k) if g else None
    try:                    # Steven 2026-12-12: "branches main section should always have its latest playtest"
        mp = main_play()
        row["main_play"] = mp
        lt = mp.get("latest")
        if lt:
            row["playtest"] = {"played": lt["played"], "how": lt["how"], "task": "main", "build": lt["build"],
                               "exe": "", "newest": bool(mp.get("build")) and lt["build"] == mp["build"]["folder_name"], "score": lt["score"]}
        elif row.get("playtest") and not re.match(r"main-", row["playtest"].get("build") or ""):
            row["playtest"] = None          # a task branch's Play in the game checkout is not a playtest of main
    except Exception as exc:  # noqa: BLE001
        row["main_play"] = {"error": f"{type(exc).__name__}: {exc}"}
    return row


def branches(now: float | None = None, force: bool = False) -> dict:
    import time
    now = now or time.time()
    if not force and _BR_CACHE.get("at") and now - _BR_CACHE["at"] < BRANCH_CACHE_S:
        return _BR_CACHE["data"]
    sources: list = []
    _, tasks, bodies = queue(sources)
    game = dashactions.GAME_ROOT
    gm = _git(game, "rev-parse", "main")
    asks = {}
    try:
        for p in playtests(sources):
            asks[str(Path(p["build"]["exe"]).parent).lower()] = p["task"]
            asks.setdefault("task:" + str(p["task"]), p["task"])
    except Exception as exc:                                   # the rows still show; the ask link is what is lost
        sources.append(_src("playtest asks", root() / "handover/queue", False, f"unreadable: {exc}"))
    launches, scores = _playtest_records(sources)
    repos = [("game", game)]
    copies = jobview.shared_root() / "copies"
    skipped = []
    if copies.is_dir():
        for d in sorted(p for p in copies.iterdir() if p.is_dir()):
            if (d / ".git").exists():
                repos.append((f"copies/{d.name}", d))
            else:
                skipped.append(d.name)
    def one(label, repo):
            head = _git(repo, "rev-parse", "HEAD")
            if not head:
                skipped.append(label)
                return None
            br = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
            row = {"repo": label, "path": str(repo), "branch": br if br and br != "HEAD" else "", "head": head[:9],
                   "head_time": _git(repo, "log", "-1", "--format=%cI", "HEAD"), "head_subject": _git(repo, "log", "-1", "--format=%s", "HEAD")[:120]}
            ab = _git(repo, "rev-list", "--left-right", "--count", f"HEAD...{gm}") if gm else ""
            if ab:
                a, b = (int(x) for x in ab.split())
                row.update(ahead=a, behind=b, merged=(a == 0))
            else:
                row.update(ahead=None, behind=None, merged=None)
            row["task"] = _branch_task(row["branch"], label.split("/", 1)[1] if label.startswith("copies/") else "", tasks, bodies)
            bld, nb = _newest_build(repo)
            row["builds"] = nb
            if bld:
                name = Path(bld["folder"]).name
                m = re.search(r"\b([0-9a-f]{7,10})\b", name)
                commit = m.group(1) if m and _git(repo, "rev-parse", "--verify", "--quiet", m.group(1) + "^{commit}") else ""
                built = datetime.fromtimestamp(bld["mtime"]).astimezone()
                ht = _ts(row["head_time"])
                if commit:
                    full = _git(repo, "rev-parse", commit)
                    moved = int(_git(repo, "rev-list", "--count", f"{full}..HEAD") or 0) if full != head else 0
                    stale, why = moved > 0, (_older(moved, "the branch head", built.isoformat(), commit[:9]) if moved else "built from the branch head")
                else:
                    stale = bool(ht and ht > built)
                    why = ("the branch head was committed after this build" if stale else
                           "built after the branch head was committed (commit not recorded)")
                try:
                    rel = str(Path(bld["folder"]).relative_to(repo if label == "game" else jobview.shared_root()))
                except ValueError:
                    rel = str(Path(bld["folder"]))
                row["build"] = {"folder": str(bld["folder"]), "where": rel, "exe": Path(bld["exe"]).name, "built": built.isoformat(timespec="minutes"),
                                "commit": commit, "stale": stale, "why": why}
                row["ask_task"] = asks.get(str(bld["folder"]).lower())
            else:
                row["build"], row["ask_task"] = None, None
            if not row["ask_task"] and row["task"] and ("task:" + row["task"]) in asks:
                row["ask_task_other_build"] = row["task"]
            row["playtest"] = _latest_playtest(repo, row["task"] or "", launches, scores, row["build"]["folder"] if row["build"] else None)
            return row

    rows = []
    for label, repo in repos:
        try:
            row = one(label, repo)
        except (OSError, ValueError) as exc:                # removed while being read (worktree clean-up): skip it
            sources.append(_src(label, repo, False, f"skipped, unreadable mid-scan: {type(exc).__name__}"))
            continue
        if row:
            rows.append(row)
    rows.sort(key=lambda r: (r["repo"] != "game", -(datetime.fromisoformat(r["build"]["built"]).timestamp() if r["build"] else 0)))
    data_main = _main_row(game, gm, rows)
    if data_main and data_main.get("same_as_checkout"):
        rows = [r for r in rows if r["repo"] != "game"]          # shown once, pinned as main
    data = {"rows": rows, "main": data_main, "game_main": gm[:9], "not_git": skipped, "sources": sources,
            "at": datetime.now().astimezone().isoformat(timespec="seconds")}
    _BR_CACHE.update(at=now, data=data)
    return data


# --- Completed jobs (Steven 2026-12-12: "under the timeline and forecast, add list of completed jobs as "recent
# activity", with their status and next steps for the job (done, needs review, ... )") ------------------------------
# From logs/events.jsonl only. The next step is what a record says: a later job queued with retry_of = this job
# (failed, re-run queued); an open watcher to-do naming the job (needs Steven's decision); status blocked with its
# reason; status ok (done). Anything else is "next step not recorded". Lock runs are not logged (task 116), so
# finished lock runs cannot be listed yet; the card says so.
LOCK_HISTORY_NOTE = ("Finished lock runs are not listed yet: lock history logging (task 116) is on branch "
                     "coord/116-lock-log and logs nothing until it is merged, so only the job runner's jobs have a record of finishing.")
_TASK_RE = re.compile(r"\b(?:task\s*|T)(\d{1,4})\b", re.I)


def _task_next(n: int, tasks: list) -> dict | None:
    """A lock run's next step from its task's queue record (status kind, sent back), or None when the task is unknown."""
    t = next((x for x in tasks if x.get("n") == n), None)
    if not t:
        return None
    st = _plain(t.get("status") or "")
    st = st if len(st) <= 70 else st[:69].rsplit(" ", 1)[0] + "…"
    if t.get("sent_back"):
        return {"tag": "sentback", "text": f"sent back (task {n})", "link": f"#T{n}"}
    k = t.get("k")
    if k == "review":
        return {"tag": "review", "text": f"needs review: Steven accepts task {n}", "link": f"#T{n}"}
    if k == "steven":
        return {"tag": "decision", "text": f"needs Steven's decision (task {n})", "link": "#/decisions"}
    if k == "done":
        return {"tag": "done", "text": f"done (task {n} accepted)"}
    if k == "parked":
        return {"tag": "none", "text": f"task {n} parked: {st}"}
    return {"tag": "task", "text": f"task {n} open: {st}", "link": f"#T{n}"}


def _lock_runs(ev: list, tasks: list) -> list:
    out = []
    for e in ev:
        t = e.get("type")
        if t not in ("lock.released", "lock.reaped", "lock.release_failed") or (e.get("payload") or {}).get("waiter"):
            continue
        p = e.get("payload") or {}
        code, why = p.get("exit_code"), p.get("why") or ""
        if t == "lock.reaped":
            status = "abandoned"; reason = f"{p.get('reason') or 'stale'}; taken over by {p.get('reaped_by') or 'someone'}"
        elif t == "lock.release_failed":
            status = "release failed"; reason = p.get("error") or ""
        else:
            status = "ok" if code == 0 else (f"exit {code}" if code is not None else "released")
            reason = ""
        m = _TASK_RE.search(why)
        nxt = _task_next(int(m.group(1)), tasks) if m else None
        if t == "lock.release_failed":
            nxt = {"tag": "blocked", "text": "blocked on: the lock stays held until its process ends; release it by hand"}
        elif nxt is None:
            nxt = {"tag": "done", "text": "done"} if code == 0 else {"tag": "none", "text": "next step not recorded"}
        out.append({"kind": "lock", "job": "", "what": _plain(why)[:200] or "no reason given", "by": p.get("by") or "unknown",
                    "resource": f"{p.get('lock')} lock", "ended": e.get("ts"), "took_s": p.get("held_s"),
                    "waited_s": p.get("waited_s"), "status": status, "reason": _plain(reason)[:200], "evidence": "", "next": nxt})
    return out


HIST_DAYS = 7


def lock_history(ev: list | None = None, now: datetime | None = None, days: int = HIST_DAYS) -> dict:
    """Per lock over the last `days` days, from the lock history events: runs, hold and wait times, give-ups, reaps."""
    if ev is None:
        ev = _read_events([])
    now = now or datetime.now(timezone.utc); cut = now - timedelta(days=days)
    first = next((e.get("ts") for e in ev if str(e.get("type", "")).startswith("lock.")), None)
    rows: dict = {}
    for e in ev:
        t = str(e.get("type", ""))
        ts = _ts(e.get("ts"))
        if not t.startswith("lock.") or not ts or ts < cut:
            continue
        p = e.get("payload") or {}
        r = rows.setdefault(p.get("lock") or "?", {"lock": p.get("lock") or "?", "runs": 0, "held": [], "waited": [],
                                                   "gave_up": 0, "reaped": 0, "release_failed": 0, "waits": 0})
        if t == "lock.released":
            r["runs"] += 1
            if p.get("held_s") is not None: r["held"].append(p["held_s"])
        elif t == "lock.taken" and p.get("waited_s") is not None:
            r["waited"].append(p["waited_s"])
        elif t == "lock.waiting":
            r["waits"] += 1
        elif t == "lock.gave_up":
            r["gave_up"] += 1
            if p.get("waited_s") is not None: r["waited"].append(p["waited_s"])
        elif t == "lock.reaped":
            r["reaped"] += 1
        elif t == "lock.release_failed":
            r["release_failed"] += 1

    def med(v):
        v = sorted(v); n = len(v)
        return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)
    out = []
    for r in sorted(rows.values(), key=lambda r: r["lock"]):
        out.append({"lock": r["lock"], "runs": r["runs"], "held_med_s": med(r["held"]), "held_max_s": max(r["held"], default=None),
                    "held_total_s": round(sum(r["held"]), 1), "waits": r["waits"], "wait_med_s": med(r["waited"]),
                    "wait_max_s": max(r["waited"], default=None), "gave_up": r["gave_up"], "reaped": r["reaped"],
                    "release_failed": r["release_failed"]})
    return {"rows": out, "days": days, "since": first}


def completed(limit: int = 30) -> dict:
    sources: list = []
    ev = _read_events(sources)
    _, tasks, _ = queue(sources)
    started, retried, todo_open, closed = {}, {}, {}, set()
    for e in ev:
        t, jid, p = e.get("type"), e.get("job_id"), e.get("payload") or {}
        if t == "job.started" and jid:
            started[jid] = e
        elif t == "job.queued" and p.get("retry_of"):
            retried[p["retry_of"]] = jid
        elif t == "todo.opened" and jid:
            todo_open[jid] = p.get("todo_id") or jid
        elif t == "todo.closed" and p.get("todo_id"):
            closed.add(p["todo_id"])
    items = []
    for e in reversed(ev):
        t, jid, p = e.get("type"), e.get("job_id"), e.get("payload") or {}
        if t not in ("job.finished", "job.cancelled") or not jid:
            continue
        st = started.get(jid) or {}
        sp = st.get("payload") or {}
        a, z = _ts(st.get("ts")), _ts(e.get("ts"))
        status = p.get("status") or ("cancelled" if t == "job.cancelled" else "unknown")
        reason = p.get("blocked_reason") or p.get("reason") or ""
        sess = bool(p.get("session") or sp.get("session"))
        if sess and p.get("next"):
            nxt = {"tag": "task", "text": "next: " + _plain(p["next"])[:200]}
        elif jid in retried:
            nxt = {"tag": "rerun", "text": f"failed, re-run queued (job {str(retried[jid])[:8]})"}
        elif jid in todo_open and todo_open[jid] not in closed:
            nxt = {"tag": "decision", "text": "needs Steven's decision", "link": "#/decisions"}
        elif status == "ok":
            nxt = {"tag": "done", "text": "done"}
        elif status == "blocked":
            nxt = {"tag": "blocked", "text": "blocked on: " + (_plain(reason)[:160] or "the reason is not recorded")}
        else:
            nxt = {"tag": "none", "text": "next step not recorded"}
        if sess and p.get("result") == "failed":
            status = "failed"
        items.append({"kind": "session" if sess else "job", "job": jid[:10] if sess else jid[:8],
                      "what": sp.get("title") or p.get("title") or e.get("step") or "job", "step": e.get("step") or "",
                      "task": sp.get("task") or p.get("task"),
                      "by": (sp.get("by") or p.get("by") or "unknown") if sess else "job runner",
                      "resource": "no lock (session job)" if sess else f"{p.get('lane') or sp.get('lane') or e.get('project') or 'runner'} lane",
                      "ended": e.get("ts"), "took_s": round((z - a).total_seconds()) if a and z else None,
                      "status": status, "reason": _plain(reason)[:200], "evidence": p.get("evidence_path") or "", "next": nxt})
        if len(items) >= limit:
            break
    items = sorted(items + _lock_runs(ev, tasks), key=lambda x: _ts(x["ended"]) or datetime.min.replace(tzinfo=timezone.utc),
                   reverse=True)[:limit]
    hist = lock_history(ev)
    note = (LOCK_HISTORY_NOTE if not hist["since"] else
            "Lock runs are listed from lock history (task 116).")
    return {"items": items, "lock_note": note, "history": hist, "sources": sources}


# --- All pending work as a queue (Steven 2026-12-12: "there's nothing queued and nothing running. I should see tonnes
# of stuff in the queue, even it's blocked/waiting") -----------------------------------------------------------------
# Every open task with its state from its record, planned runs written as "tonight" / "late-evening lane" lines in
# open task files, today's reports and the shared notes (KINDLING_SHARED_NOTES), lock waiters and runner jobs, and
# decisions waiting on Steven. States: running, ready, scheduled, waiting_steven, waiting_other, blocked, parked,
# unknown ("state not recorded"). Nothing is inferred beyond what a line says.
PENDING_ORDER = ("running", "ready", "scheduled", "waiting_steven", "waiting_other", "blocked", "unknown", "parked")
STATE_LABEL = {"running": "running", "ready": "ready", "scheduled": "scheduled", "waiting_steven": "waiting on Steven",
               "waiting_other": "waiting on another task or agent", "blocked": "blocked", "unknown": "state not recorded",
               "parked": "parked"}
_EST_RE = re.compile(r"^\s*- Estimate \(coordinator[^)]*\):\s*(.+)$", re.M)
_DEP_RE = re.compile(r"^- Depends on:\s*(.+)$", re.M)
_PLAN_RE = re.compile(r"\b(tonight|late[- ]evening lane)\b", re.I)
_PLAN_WHAT = re.compile(r"\b[\w-]+\.(?:sh|ps1|py)\b|\b(?:est(?:imate)?\.?|about)\s*\d|\bqueued\b|\b(run|gate|gates|record|batch|sitting|repeats?)\b", re.I)
_PLAN_NOT = re.compile(r"\b(should|if tonight|before tonight|after tonight|tonight'?s figure|tonight now|ran|stalled|was|were|results)\b", re.I)
_MIN_RE = re.compile(r"\b(?:est(?:imate)?\.?|about)\s*(\d+(?:\.\d+)?)\s*(min|minutes|h|hours?)\b", re.I)
LANE_EVE = 18


def _est_minutes(text: str) -> float | None:
    m = _MIN_RE.search(text or "")
    if not m:
        return None
    v = float(m.group(1))
    return v * 60 if m.group(2).lower().startswith("h") else v


def _task_state(t: dict, holders: dict) -> tuple[str, str]:
    """The queue's label for the task's one state (queue_state.state, the same "k" Open tasks shows; Steven
    2026-12-22: "make sure these states are pulling from same source"). Only a lock held adds to it: running.
    The body's waits and the open set are already in "k" (queue_state.parse_queue)."""
    st = (t.get("status") or "").strip(); k = t.get("k")
    why = _plain(t.get("why") or "").strip()[:160] or _plain(st)[:160]
    if k == "parked":
        return "parked", _plain(st)[:160]
    if t["n"] in holders:
        return "running", "holds the " + holders[t["n"]] + " lock"
    if k == "review":
        return "waiting_steven", "his acceptance"
    if k == "steven":
        return "waiting_steven", why
    if k == "blocked":
        return ("blocked" if not t.get("why") and st.lower().startswith("blocked") else "waiting_other"), why
    if k == "active":
        return "running", "in progress (agent at work; no bench lock held)"
    if k == "ready":
        return "ready", ""
    return "unknown", _plain(st)[:160]


def _plan_sources(tasks: list, bodies: dict, now: datetime) -> list:
    """(owner, task, path, text) for each line that names a planned run tonight (module comment)."""
    today = now.astimezone().date()
    out = []
    for t in tasks:
        if t.get("k") in ("done", "parked"):
            continue
        for line in (bodies.get(t["n"]) or "").splitlines():
            out.append((t.get("owner") or "", t["n"], f"handover/queue/tasks/{t['n']}.md", line))
    files = []
    rep = root() / "reports"
    if rep.is_dir():
        files += [(p, "") for p in rep.glob(f"*{today.isoformat()}*.md")]
    nd = os.environ.get("KINDLING_SHARED_NOTES")
    if nd and Path(nd).is_dir():
        for p in Path(nd).glob("*.md"):
            try:
                if datetime.fromtimestamp(p.stat().st_mtime).date() == today:
                    files.append((p, p.stem.split("-")[0]))
            except OSError:
                pass
    for p, owner in files:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            out.append((owner, None, str(p), line))
    return out


def _src_name(src: str) -> str:
    s = src.replace("\\", "/")
    return "shared notes: " + s.rsplit("/", 1)[-1] if "side-session-notes" in s else s.split("/Kindling/")[-1]


def _planned_runs(tasks: list, bodies: dict, now: datetime) -> list:
    today = now.astimezone().date()
    items, seen = [], {}
    for owner, task, src, line in _plan_sources(tasks, bodies, now):
        s = line.strip()
        if (not s or not _PLAN_RE.search(s) or not _PLAN_WHAT.search(s) or _PLAN_NOT.search(s) or "?" in s
                or s.startswith("#") or re.match(r"[-*\d. ]*\**decided", s, re.I)):
            continue
        dates = re.findall(r"\b(?:20\d\d-)?(\d\d)-(\d\d)\b", s)
        if any((int(a), int(b)) != (today.month, today.day) for a, b in dates if 1 <= int(a) <= 12):
            continue                                            # a line about another day
        txt = _plain(re.sub(r"[*`]", "", s.lstrip("-* ")))
        sc = re.search(r"\b[\w-]+\.(?:sh|ps1|py)\b", txt)
        key = (sc.group(0) if sc else txt[:60]).lower()
        m = re.search(r"\b(?:task|T)\s?(\d{1,3})\b", txt)
        if key in seen:                                         # the same run named again: keep one, add what it adds
            it = seen[key]
            if it["est_min"] is None and _est_minutes(txt) is not None:
                it["est_min"], it["what"] = _est_minutes(txt), txt[:240]
            if it["owner"] == "not recorded" and owner:
                it["owner"] = owner
            it["also"].append(_src_name(src))
            continue
        if task and any(x["task"] == task for x in items):
            continue                                            # one planned run per task file
        start = now.astimezone().replace(hour=LANE_EVE, minute=0, second=0, microsecond=0)
        items.append({"what": txt[:240], "task": task or (int(m.group(1)) if m else None), "owner": owner or "not recorded",
                      "state": "scheduled", "detail": "late-evening lane, from 18:00 (order within the lane not recorded)",
                      "lane": "late evening", "start": _iso(start) if start > now else None,
                      "est_min": _est_minutes(txt), "source": _src_name(src), "also": []})
        seen[key] = items[-1]
    return items


def open_session_jobs(ev: list | None = None) -> list:
    """Session jobs (tools/job.py) started and not finished: by, what, task, start, est_min."""
    ev = ev if ev is not None else _read_events([])
    started, done = {}, set()
    for e in ev:
        p = e.get("payload") or {}
        if p.get("session") is not True or not e.get("job_id"):
            continue
        if e.get("type") == "job.started":
            started[e["job_id"]] = e
        elif e.get("type") == "job.finished":
            done.add(e["job_id"])
    out = []
    for j, e in started.items():
        if j in done:
            continue
        p = e.get("payload") or {}
        out.append({"job": j, "by": p.get("by") or "unknown", "what": _plain(p.get("title") or "")[:240],
                    "task": p.get("task"), "start": e.get("ts"), "est_min": p.get("est_min")})
    return out


def pending(view: dict | None = None, now: datetime | None = None, needs_cards: list | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    sources: list = []
    view = view if view is not None else jobview.payload()
    _, tasks, bodies = queue(sources)
    holders = {}
    items = []
    for r in view.get("resources", []):
        if r.get("held"):
            m = re.search(r"\b(?:task|T)\s?(\d{1,3})\b", r.get("why") or "")
            if m:
                holders[int(m.group(1))] = r["name"]
            items.append({"what": _plain(r.get("why") or "no reason given")[:240], "task": int(m.group(1)) if m else None,
                          "owner": r.get("by") or "unknown", "state": "running", "detail": f"holds the {r['name']} lock",
                          "est_min": r.get("est_min"), "start": r.get("since"), "source": "the shared locks"})
        for i, w in enumerate(r.get("queue") or r.get("waiters") or []):
            m = re.search(r"\b(?:task|T)\s?(\d{1,3})\b", w.get("why") or "")
            items.append({"what": _plain(w.get("why") or "no reason given")[:240], "task": int(m.group(1)) if m else None,
                          "owner": w.get("by") or "unknown", "state": "ready",
                          "detail": f"waiting for the {r['name']} lock, {i + 1} in line", "est_min": w.get("est_min"),
                          "source": "the shared locks"})
    for sj in open_session_jobs():
        st0 = _ts(sj["start"])
        old = st0 and (now - st0) > timedelta(hours=12)
        items.append({"what": sj["what"] or "no description", "task": int(sj["task"]) if str(sj.get("task") or "").isdigit() else None,
                      "owner": sj["by"], "state": "running",
                      "detail": "session job, no lock" + (f"; started {round((now - st0).total_seconds() / 3600)} h ago and no finish recorded" if old else ""),
                      "est_min": sj["est_min"], "start": sj["start"], "source": "tools/job.py"})
    for l in view.get("lanes", []) or []:
        for j in l.get("active") or []:
            st = "running" if j.get("state") == "running" else "ready"
            items.append({"what": f"{j.get('step')}" + (f": {_plain(j.get('reason'))}" if j.get("reason") else ""), "task": None,
                          "owner": "job runner", "state": st,
                          "detail": f"{l.get('name')} lane" + ("" if st == "running" else ", queued"), "source": "the job runner"})
    for t in tasks:
        if t.get("k") == "done":
            continue
        body = bodies.get(t["n"], "")
        state, detail = _task_state(t, holders)
        if state == "running" and t["n"] in holders:
            continue                                            # already listed as the lock holder
        est = _EST_RE.search(body)
        items.append({"what": _plain(t.get("title") or "")[:240], "task": t["n"], "owner": t.get("owner") or "not recorded",
                      "state": state, "detail": detail, "status": _plain(t.get("status") or "")[:200],
                      "estimate": _plain(est.group(1).split(" Basis:")[0])[:220] if est else "",
                      "link": "#/decisions" if state == "waiting_steven" else f"#T{t['n']}", "source": f"handover/queue/tasks/{t['n']}.md"})
    items += _planned_runs(tasks, bodies, now)
    for c in needs_cards or []:
        if c.get("task"):
            continue
        items.append({"what": _plain(c.get("action") or "")[:240], "task": None, "owner": "Steven",
                      "state": "waiting_steven", "detail": "a decision on the Decisions page", "link": "#/decisions",
                      "source": c.get("source") or ""})
    try:                                                       # Play main (Steven 2026-12-12): a stale or missing build is work
        mp = main_play()
        if mp.get("missing"):
            b = mp.get("build")
            items.append({"what": f"Build a main playtest build at {mp['head'][:7]} (Builds/main-{mp['head'][:7]}-playtest, borderless full screen)",
                          "task": None, "owner": "coordinator", "state": "ready",
                          "detail": mp["missing"] + (f": newest is {b['folder_name']}, {b['why']}" if b else ": none in Builds"),
                          "source": "Builds/ (main-<sha>-playtest folders)"})
    except Exception:  # noqa: BLE001 - the Play main card says what is unreadable
        pass
    # Steven 2026-12-12: "remove "waiting on steven" items" - they live on the Decisions page and its counts only.
    steven_n = sum(1 for x in items if x["state"] == "waiting_steven")
    items = [x for x in items if x["state"] != "waiting_steven"]
    rank = {s: i for i, s in enumerate(PENDING_ORDER)}
    items.sort(key=lambda x: (rank.get(x["state"], 99), str(x.get("start") or "~"), x.get("task") or 9999))
    counts = {s: sum(1 for x in items if x["state"] == s) for s in PENDING_ORDER if s != "waiting_steven"}
    return {"items": items, "counts": counts, "labels": STATE_LABEL, "order": [s for s in PENDING_ORDER if s != "waiting_steven"],
            "sources": sources, "notes_dir": bool(os.environ.get("KINDLING_SHARED_NOTES")), "on_decisions": steven_n}


# --- To judge (Steven 2026-12-12: "on the dashboard, show me what I need to judge") -----------------------------------
# His rule: nothing reaches him until its judge passed it (Albin for animation, Tor for water and sky). Judges feed the
# page with tools/judge.py in the engine (review.ready / review.with_judge / review.withdrawn events, kindling/judgeq.py).
# His Pass / Needs changes is a decision reply (decides "judge:<id>") on the same path as the Decisions buttons, so the
# coordinator's replies check picks it up and the item leaves the list; a later review.ready of the same id brings it back.
JUDGE_OPTIONS = ("Pass", "Needs changes")


def _title(task) -> str:
    try:
        return dashactions.task_title(str(task)) if task else ""
    except (OSError, ValueError):
        return ""


def _judge_media(m: str) -> dict:
    p = Path(m)
    kind = "video" if p.suffix.lower() in (".mp4", ".webm", ".mov") else "image"
    ok = p.is_file()
    return {"name": p.name, "kind": kind, "ok": ok, "bytes": p.stat().st_size if ok else None,
            "sheet": kind == "image" and "sheet" in p.stem.lower()}


def to_judge(now: datetime | None = None) -> dict:
    from kindling import judgeq
    now = now or datetime.now(timezone.utc)
    sources: list = []
    evs = _read_events(sources)
    folded = judgeq.items(evs)
    scores = _task_scores(evs)
    try:
        answers = [r for r in replies.entries() if str(r.get("decides") or "").startswith(("judge:", "ask:"))]
    except (replies.RepliesError, OSError) as exc:
        sources.append(_src("Steven's answers", replies.path(), False, f"unreadable: {exc}"))
        answers = []
    last = {}
    for r in sorted(answers, key=lambda r: r.get("ts") or ""):
        if r["status"] != "withdrawn" and r["decides"].startswith("judge:"):
            last[r["decides"][6:]] = r
    ready, with_judge, answered, waiting = [], [], [], []
    mp = None
    for i, it in sorted(folded.items(), key=lambda kv: kv[1].get("ts") or ""):
        r = last.get(i)
        its = _ts(it.get("ts"))
        title = _title(it.get("task"))
        if r and (_ts(r.get("ts")) or now) >= (its.replace(microsecond=0) if its else now):   # replies are stamped to the second
            if not askguard.is_question(r):
                continue                          # answered after the judge last passed it: off the list
            if r.get("status") != "answered":     # he asked: the coordinator answers first
                waiting.append(_waiting_item({"key": "judge:" + i, "kind": "judge", "label": "Review", "task": it.get("task"),
                                              "question": it.get("what")}, r))
                continue
        own = it.get("play") if it.get("play") not in ("", "main", None) else ""
        # an item with its own build closes only on a score of that build; the task-wide rule is for items without one
        # (2026-12-15: a T110 score of t110-fish-farm-playtest closed the baseline candidate filed under T110)
        sc = _score_for(scores, None if own else it.get("task"), own)
        if own and scores.get("nobuild:" + str(it.get("task"))):
            sc = max([c for c in (sc, scores["nobuild:" + str(it.get("task"))]) if c], key=lambda e: e.get("ts") or "")
        sts = _ts(sc.get("ts")) if sc else None
        if sts and sts >= (its or sts) and not (r and (_ts(r.get("ts")) or sts) > sts):
            if it["state"] == "ready" and sts.astimezone().date() == now.astimezone().date():
                a = _score_answer(sc)
                answered.append({"id": "score:" + (sc.get("event_id") or ""), "item": i, "what": it.get("what") or "",
                                 "choice": "Scored", "text": a["text"], "ts": sc.get("ts"), "status": "scored",
                                 "read_by": _score_pickup(sc), "undo_left_s": 0})
            continue                              # a playtest score answers it, recorded as "Scored", not a pass
        la = askguard.last_answer(r)
        if sc and (not la or (sts and sts > (_ts(la["at"]) or sts))):
            la = _score_answer(sc)
        x = dict(it, task_title=title, last_answer=la, re_ask=_new_round(it, it.get("ts"), la) if la else "")
        if it["state"] == "with_judge":
            with_judge.append({k: x.get(k) for k in ("id", "what", "judge", "task", "task_title", "note", "ts")})
            continue
        x["media"] = [dict(_judge_media(m), n=n) for n, m in enumerate(it.get("media") or [])]
        if it.get("play") == "main":
            if mp is None:
                try:
                    mp = main_play()
                except Exception as exc:  # noqa: BLE001 - said on the card, never a made-up build
                    mp = {"error": f"{type(exc).__name__}: {exc}"}
            b = mp.get("build")
            x["play_build"] = ({"task": "main", "exe": b["exe"], "folder": b["folder_name"], "current": b.get("current"),
                                "title": "game main " + str(b.get("commit"))} if b and not mp.get("missing") else None)
            x["play_note"] = mp.get("error") or mp.get("missing") or ""
            x["latest"] = mp.get("latest")
        elif it.get("play"):
            x["play_build"] = {"task": it.get("task"), "exe": str(Path(it["play"])), "folder": Path(it["play"]).parent.name,
                               "title": it.get("title") or it["what"], "args": it.get("play_args") or []}
        x["options"] = list(JUDGE_OPTIONS)
        ready.append(x)
    today = now.astimezone().date()
    for r in sorted(answers, key=lambda r: r.get("ts") or "", reverse=True):
        ts = _ts(r.get("ts"))
        if not ts or ts.astimezone().date() != today or r["status"] == "withdrawn":
            continue
        answered.append({"id": r["id"], "item": r["decides"].split(":", 1)[1], "what": r.get("ask") or "", "choice": r.get("choice"),
                         "text": r.get("text"), "ts": r.get("ts"), "status": r["status"],
                         "read_by": r.get("read_by") or r.get("answered_by"),
                         "undo_left_s": max(0, int(replies.UNDO_S - (now - ts).total_seconds())) if r["status"] == "open" else 0})
    sources.append(_src("Steven's answers", replies.path()))
    return {"items": ready, "with_judge": with_judge, "answered": answered, "count": len(ready), "sources": sources,
            "waiting": waiting}


def judge_answer(item_id: str, choice: str, note: str = "", fun=None, look=None, played_elsewhere: bool = False) -> dict:
    """Steven's Pass / Needs changes on one To judge item: a decision reply for the coordinator, logged.
    With Fun and Look (clean-up 2026-12-15, the To judge card) the score is checked first, then the verdict is saved,
    then the score: a score can close an own-build item, so saving it first would refuse the verdict."""
    tj = to_judge()
    it = next((x for x in tj["items"] if x["id"] == item_id), None)
    if it is None:
        raise ValueError("this item is no longer waiting for you (answered already, withdrawn, or still with its judge): reload the page")
    if choice not in JUDGE_OPTIONS + (askguard.QUESTION_CHOICE,):
        raise ValueError(f"{choice!r} is not one of {list(JUDGE_OPTIONS)}")
    note = dashactions._one_line(note or "", 2000)
    if choice == "Needs changes" and not note:
        raise ValueError("say what needs to change (it goes to the coordinator for the judge and the owner)")
    if choice == askguard.QUESTION_CHOICE and not note:
        raise ValueError("write your question")
    text = note if choice == askguard.QUESTION_CHOICE else choice + (f": {note}" if note else "")
    task = str(it["task"]) if it.get("task") else None
    scored = fun not in (None, "") or look not in (None, "")
    score_task = "main" if it.get("play") == "main" else task
    own = it.get("play") if it.get("play") not in (None, "", "main") else ""
    if scored:
        if choice == askguard.QUESTION_CHOICE:
            raise ValueError("a question carries no score: clear Fun and Look, or Pass / Needs changes")
        if not score_task and not own:
            raise ValueError("this item names no task, build or game main to score")
        play = it.get("play")                  # the card's own build: a Play of that build counts (2026-12-22)
        _score_check(score_task or "", fun, look, played_elsewhere,
                     exe=play if score_task != "main" and play and play != "main" else None)
    ask = f"To judge: {it['what']} ({it['judge']} {it['verdict']}" + (f", {it['score']}" if it.get("score") else "") + \
          (f", verdict {it['commit']}" if it.get("commit") else "") + ")"
    rec = replies.add("decision", "coordinator", text, task=task, title=_title(task),
                      decides="judge:" + item_id, choice=choice, ask=ask[:600], card_kind="judge", options=list(JUDGE_OPTIONS),
                      judge=it["judge"], verdict_commit=it.get("commit") or "")
    dashactions.log("judge", {"reply_id": rec["id"], "item": item_id, "choice": choice, "task": task, "judge": it["judge"]})
    out = {"reply_id": rec["id"], "item": item_id, "choice": choice, "text": text}
    if scored:
        out["score"] = (score(score_task, fun, look, note, played_elsewhere, with_verdict=rec["id"]) if score_task else
                        _score_build(it, own, fun, look, note, played_elsewhere, rec["id"]))
    return out


def _score_build(it: dict, exe: str, fun, look, note: str, played_elsewhere: bool, with_verdict: str) -> dict:
    """A taskless To judge card's Fun and Look (2026-12-23, controls-gamepad): task null, keyed by the card's own
    build; a score reply for the coordinator, shown in History like any score. _score_check ran first."""
    fun, look = int(fun), int(look)
    payload = {"task": None, "item": it["id"], "exe": str(Path(exe)), "build_id": build_id(exe), "fun": fun, "look": look,
               "note": dashactions._one_line(note or ""), "played": "elsewhere" if played_elsewhere else "dashboard",
               "by": "steven (dashboard)", "with_verdict": with_verdict}
    ev = events.emit("score", path=_events_path(), game="kindling", project="unspecified", stream="dashboard", payload=payload)
    rec = replies.add("score", "coordinator", payload["note"], task=None, title=it.get("title") or it.get("what") or "",
                      fun=fun, look=look, with_verdict=with_verdict, event_id=ev["event_id"], item=it["id"])
    return {**payload, "reply_id": rec["id"], "event_id": ev["event_id"]}


def judge_media_file(item_id: str, n: int) -> Path:
    """Only a file a To judge item lists, by its index; PermissionError for anything else."""
    from kindling import judgeq
    it = judgeq.items(_read_events([])).get(item_id)
    media = (it or {}).get("media") or []
    if not it or not (0 <= n < len(media)):
        raise PermissionError("no such To judge media")
    p = Path(media[n])
    if p.suffix.lower() not in judgeq.MEDIA_EXT or not p.is_file():
        raise PermissionError("To judge media missing or not media")
    return p


# --- To unblock progress (Steven 2026-12-12: "to unblock progress" / "for all open tasks") ---------------------------
# The To judge page widened into the one-stop list: for every open task, whatever waits on Steven, grouped by task and
# ordered by how much it blocks (tasks that other open tasks wait on first). Sources, all records: the Decisions cards
# (jobs.needs, answered through jobs.decide), judge-passed reviews (to_judge), and steven.ask events (tools/judge.py
# ask, answered through ask_answer). Tasks with nothing waiting on him are one "not blocked on you" line each.
_TASK_REF = re.compile(r"\b(?:task|T)\s?(\d{1,3})\b", re.I)
_WAITS_ON = re.compile(r"\b(?:waiting on|waits on|after|depends on|blocked on|blocked by|until|once)\s+(?:the\s+)?(?:tasks?\s+|T)(\d{1,3})\b", re.I)
ASK_KIND_LABEL = {"decision": "Decision", "delete": "Delete", "merge": "Merge", "push": "Push", "accept": "Accept",
                  "review": "Review", "other": "Question"}


def _downstream(tasks: list, bodies: dict) -> dict:
    """Task number -> open tasks that wait on it (status 'waiting on task N' or a Depends on line)."""
    open_t = [t for t in tasks if t.get("k") not in ("done", "parked")]
    ids = {t["n"] for t in open_t}
    down: dict = {}
    for u in open_t:
        refs = {int(x) for x in _WAITS_ON.findall(u.get("status") or "")}
        dep = _DEP_RE.search(bodies.get(u["n"]) or "")
        if dep:
            refs |= {int(x) for x in re.findall(r"\b(\d{1,3})\b", dep.group(1))}
        for n in refs:
            if n in ids and n != u["n"]:
                down.setdefault(n, set()).add(u["n"])
    return {k: sorted(v) for k, v in down.items()}


def _answered_ids(prefix: str) -> dict:
    out = {}
    for r in replies.entries():
        d = str(r.get("decides") or "")
        if d.startswith(prefix) and r["status"] != "withdrawn":
            out[d[len(prefix):]] = r
    return out


def _open_asks(evs: list, now: datetime, waiting: list | None = None) -> list:
    from kindling import judgeq
    done = _answered_ids("ask:")
    out = []
    for i, a in judgeq.asks(evs).items():
        r, ats = done.get(i), _ts(a.get("ts"))
        if r and (_ts(r.get("ts")) or now) >= (ats.replace(microsecond=0) if ats else now):
            if not askguard.is_question(r):
                continue
            if r.get("status") != "answered":
                if waiting is not None:
                    waiting.append(_waiting_item({"key": "ask:" + i, "kind": a.get("kind"), "label": "Question",
                                                  "task": a.get("task"), "question": a.get("question")}, r))
                continue
        out.append(dict(a, last_answer=askguard.last_answer(r)))
    return out


def unblock(needs_view: dict | None = None, tj: dict | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    sources: list = []
    _, tasks, bodies = queue(sources)
    evs = _read_events(sources)
    n = needs_view if needs_view is not None else needs()
    tj = tj if tj is not None else to_judge(now)
    down = _downstream(tasks, bodies)
    groups: dict = {}

    def put(task, item):
        key = int(task) if str(task or "").isdigit() else None
        groups.setdefault(key, []).append(item)

    waiting = list(n.get("waiting") or []) + list(tj.get("waiting") or [])
    for x in tj.get("items") or []:
        put(x.get("task"), {"kind": "review", "label": "Review", "id": "judge:" + x["id"],
                            "last_answer": x.get("last_answer"), "re_ask": x.get("re_ask") or "",
                            "question": f"{x.get('title') or x['what']}: does it pass?",
                            "detail": x["what"] if x.get("title") else "",
                            "options": [{"label": "Pass", "rec": True}, {"label": "Needs changes", "rec": False, "note": True}],
                            "answer": {"via": "judge", "id": x["id"]},
                            "unblocks": x.get("unblocks") or ("your pass lets the work go on to its next step; with notes it goes back to the owner and the judge"),
                            "source": f"{x['judge']} {x['verdict']}" + (f", verdict {x['commit']}" if x.get("commit") else ""),
                            "review": x})
    for a in _open_asks(evs, now, waiting):
        put(a.get("task"), {"kind": a["kind"], "label": ASK_KIND_LABEL.get(a["kind"], "Question"), "id": "ask:" + a["id"],
                            "last_answer": a.get("last_answer"), "re_ask": a.get("re_ask") or "",
                            "question": a["question"], "options": [{"label": o, "rec": i == 0} for i, o in enumerate(a["options"])],
                            "answer": {"via": "ask", "id": a["id"]}, "unblocks": a.get("unblocks") or "",
                            "source": a.get("source") or ("asked by " + str(a.get("by") or "the coordinator")),
                            "note": a.get("note") or "", "ts": a.get("ts")})
    for c in n.get("cards") or []:
        if c["kind"] == "play":
            continue                                   # playtest asks are on Playtests (and main is a review here)
        task = c.get("task")
        if task is None:
            m = _TASK_REF.search((c.get("session") or "") + " " + (c.get("action") or ""))
            task = m.group(1) if m else None
        put(task, {"kind": c["kind"], "label": {"stevo-only": "Steven only", "session": "Session", "task": "Decision",
                                                 "accept": "Accept", "approve": "Spend", "held run": "Held run"}.get(c["kind"], "Decision"),
                   "id": c["key"], "question": c["action"],
                   "options": [{"label": o["label"], "rec": bool(o.get("rec")), "note": bool(o.get("note")), "mech": o.get("mech") or ""}
                               for o in c.get("options") or []],
                   "answer": {"via": "decide", "key": c["key"]}, "unblocks": "", "cost": c.get("cost") or "",
                   "options_from": c.get("options_from"), "source": c.get("source") or "",
                   "target": c.get("target"), "session": c.get("session"), "why": c.get("why"),
                   "context": c.get("context"), "last_answer": c.get("last_answer"), "re_ask": c.get("re_ask") or ""})
    titles = {t["n"]: t for t in tasks}
    out, clear = [], []
    for key, items in groups.items():
        t = titles.get(key) if key is not None else None
        out.append({"task": key, "title": (t or {}).get("title") or (_title(key) if key else "Not tied to one task"),
                    "k": (t or {}).get("k"), "downstream": down.get(key, []) if key else [], "items": items})
    out.sort(key=lambda g: (g["task"] is not None, -len(g["downstream"]), -len(g["items"]), g["task"] or 0))
    for t in tasks:
        if t.get("k") == "done" or t["n"] in groups:
            continue
        clear.append({"task": t["n"], "title": _plain(t.get("title") or "")[:160], "k": t.get("k"),
                      "status": _plain(t.get("status") or "")[:160], "downstream": down.get(t["n"], [])})
    clear.sort(key=lambda c: (c["k"] == "parked", -len(c["downstream"]), c["task"]))
    count = sum(len(g["items"]) for g in out)
    return {"groups": out, "clear": clear, "count": count, "idle_sessions": n.get("idle_sessions") or [], "waiting": waiting, "open_tasks": sum(1 for t in tasks if t.get("k") != "done"),
            "sources": sources + list(tj.get("sources") or [])}


def history(days: int = 14, now: datetime | None = None) -> dict:
    """History (clean-up 2026-12-15): the one home of Steven's answers and scores, newest first. Every reply in
    logs/steven-replies.jsonl (decisions, verdicts, questions, scores, replies) with who picked it up and the
    coordinator's answer, plus scores of game main, which have no reply. Undo as on the cards: 5 min, before pickup."""
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    out, sources = [], []
    try:
        recs = replies.entries()
        sources.append(_src("Steven's answers", replies.path(), True, ""))
    except (replies.RepliesError, OSError) as exc:
        recs = []
        sources.append(_src("Steven's answers", replies.path(), False, f"unreadable: {exc}"))
    for r in recs:
        ts = _ts(r.get("ts"))
        if not ts or ts < since or r.get("status") == "withdrawn":
            continue
        kind = r.get("kind") or ""
        score = kind == "score"
        choice = (f"Scored {r.get('fun')} · {r.get('look')}" if score else r.get("choice") or ("Reply" if kind == "reply" else kind.replace("_", " ").capitalize()))
        task = r.get("task") or (str(r.get("target") or "")[5:] if str(r.get("target") or "").startswith("task:") else "")
        out.append({"id": r["id"], "ts": r.get("ts"), "kind": kind, "task": str(task or ""), "decides": r.get("decides") or "",
                    "what": r.get("ask") or r.get("title") or "", "choice": choice, "text": r.get("text") or "",
                    "status": r.get("status"), "picked_up_by": r.get("answered_by") or r.get("read_by") or "",
                    "picked_up_at": r.get("answered_at") or r.get("read_at") or "", "answer": r.get("answer") or "",
                    "undo_left_s": max(0, int(replies.UNDO_S - (now - ts).total_seconds()))
                    if (r.get("status") == "open" and (kind == "decision" and not r.get("mechanical")
                                                       or score and not r.get("with_verdict"))) else 0})
    for e in _read_events(sources):
        p = e.get("payload") or {}
        ts = _ts(e.get("ts"))
        if e.get("type") == "score" and str(p.get("task")) == "main" and ts and ts >= since:
            out.append({"id": "score:" + (e.get("event_id") or ""), "ts": e.get("ts"), "kind": "score", "task": "main", "decides": "",
                        "what": f"game main {p.get('commit') or ''}".strip(), "choice": f"Scored {p.get('fun')} · {p.get('look')}",
                        "text": p.get("note") or "", "status": "saved", "picked_up_by": "", "picked_up_at": "", "answer": "",
                        "undo_left_s": 0 if p.get("with_verdict") else _score_undo_left(e.get("ts"), now)})
    out.sort(key=lambda x: _ts(x["ts"]) or since, reverse=True)
    return {"items": out, "days": days, "sources": sources}


def ask_answer(ask_id: str, choice: str, note: str = "") -> dict:
    """Steven's answer to one steven.ask question: a decision reply for the coordinator, logged."""
    a = next((x for x in _open_asks(_read_events([]), datetime.now(timezone.utc)) if x["id"] == ask_id), None)
    if a is None:
        raise ValueError("this question is no longer open (answered already or withdrawn): reload the page")
    note = dashactions._one_line(note or "", 2000)
    if choice == "Other":
        if not note:
            raise ValueError("write your answer in the notes box")
    elif choice == askguard.QUESTION_CHOICE:
        if not note:
            raise ValueError("write your question")
    elif choice not in a["options"]:
        raise ValueError(f"{choice!r} is not one of this question's options")
    text = note if choice in ("Other", askguard.QUESTION_CHOICE) else choice + (f": {note}" if note else "")
    task = a.get("task")
    rec = replies.add("decision", "coordinator", text, task=task, title=_title(task), decides="ask:" + ask_id,
                      choice=choice, ask=a["question"][:600], card_kind="ask:" + a["kind"], options=a["options"])
    dashactions.log("ask", {"reply_id": rec["id"], "ask": ask_id, "choice": choice, "task": task, "kind": a["kind"]})
    return {"reply_id": rec["id"], "ask": ask_id, "choice": choice, "text": text}
