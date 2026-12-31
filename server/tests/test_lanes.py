"""Task 128 (Steven 2026-12-31): every job named "Task name (Agent)" from one table; no silent guess."""
from server import lanes

MS = [{"id": "jump-gym", "title": "The new jump in the gym, ready for Steven", "owner": "Ivar"},
      {"id": "run-end", "title": "Give the run an ending, a summary and a new start", "owner": "Task 110 session"},
      {"id": "clean-start", "title": "Clean up the first picture of the game", "owner": "Controls session"},
      {"id": "green-tests", "title": "All gameplay tests pass on the main game", "owner": "Daniel"},
      {"id": "health-check", "title": "A health check before every change to the main game", "owner": "Bengt"},
      {"id": "ground-textures", "title": "Real ground textures in the main game", "owner": "Textures session"},
      {"id": "stuck-bot", "title": "Stop getting stuck at walls in the main game", "owner": "Daniel"},
      {"id": "steer-out", "title": "Fast jumps, turns and stops in the main game", "owner": "Daniel"},
      {"id": "wake-up", "title": "Waking and getting up on the beach", "owner": "Alva"},
      {"id": "edge-fall", "title": "A proper fall off an edge, then a smooth change from walking", "owner": "Ivar"}]
Q = [{"n": "118", "title": "Hero clips batch 2: landing, take-off and locomotion keyed in Blender"},
     {"n": "129", "title": "The game opens at the screen's full size after a windowed run"},
     {"n": "70", "title": "Terrain material sets built in-house (PBR)"},
     {"n": "110", "title": "Next fishing, gathering and trade slice"},
     {"n": "125", "title": "Check the Episode 01 ledges against the grab window"},
     {"n": "128", "title": "Timeline lanes named by task, with the agent in brackets"}]


def _t():
    return lanes.Table(MS, Q)


def test_agents_are_people_never_branches_sessions_or_shas():
    assert lanes.agent("clean-start") == "Controls"
    assert lanes.agent("design-110") == "Run end"
    assert lanes.agent("task-107") == "Dashboard"
    assert lanes.agent("bengt health 1a38b52ac5") == "Bengt"
    assert lanes.agent("ivar") == "Ivar"
    assert lanes.agent("Claude Code as Daniel (controller)") == "Daniel"


def test_the_coordinators_names_for_the_day():
    t = _t()
    cases = [("ivar", "ij24 remaining checks + edge film", "jump-gym"),
             ("ivar", "off-landing baseline on ij24", "jump-gym"),
             ("alva", "Blender chain capture alva-climb-r1-run tr-jump-mantle-run", "jump-gym"),
             ("alva", "Blender chain capture alva-settle-s2c wall-settle-step", "jump-gym"),
             ("alva", "Blender chain capture alva-vault-r0l tr-vault", "118"),
             ("alva", "Blender chain capture alva-t180-r1 turn-180-L", "118"),
             ("alva", "Blender chain capture alva-launch-l2 tr-idle-jog-launch", "118"),
             ("tilda", "Kimodo walk-180 seeds: 12 takes at 2 s", "118"),
             ("bengt", "TimingTest repeats: Daniel's 266b5014 and b217790e players", "health-check"),
             ("bengt health 1a38b52ac5", "build health: route player of 1a38b52ac5", "health-check"),
             ("clean-start", "timescale ControlsTest build 041fb392 (coordinator's go)", "green-tests"),
             ("clean-start", "clean-start build 3d0fe81f (coordinator's go)", "clean-start"),
             ("clean-start", "batch HUD probe: build 3397448a, ~30 s, no window (coordinator's go)", "clean-start"),
             ("clean-start", "fullscreen-native build 8dcedade (coordinator's go)", "129"),
             ("daniel", "build daniel-wellsw-144131e4-playtest", "stuck-bot"),
             ("daniel", "build daniel-gymfilm-12266b2a-playtest", "stuck-bot"),
             ("daniel", "build daniel-turn-64311b52-playtest", "steer-out"),
             ("daniel", "route player line on task 110 build (coordinator)", "run-end"),
             ("ivar", "instant jump take-off gate (6 states x 20)", "jump-gym"),
             ("design-110", "task 110: rehearsal build 91fc8a71 (the rest hold rules)", "run-end"),
             ("clean-start", "batch HUD probe: -batchmode -force-d3d11, build 3397448a, ~30 s, no window", "clean-start"),
             ("bengt health 1a38b52ac5", "build health 1a38b52ac5: gameplay tests, route, Play launch", "health-check"),
             ("alva", "Blender chain capture alva-wu-r0f-b wake-up-b", "wake-up"),
             ("design-110", "task 110: rehearsal rebuild 0699eeac", "run-end"),
             ("task-107", "task 110 run-end rehearsal on the isolated 8774 dashboard: cards a and b", "run-end"),
             ("theo", "task 70: ground stills, main vs task/ground-textures", "ground-textures")]
    for by, why, key in cases:
        assert t.place(by, why)["key"] == "task:" + key, (by, why)


def test_a_job_no_rule_places_is_no_task_yet_never_a_guess():
    t = _t()
    for by, why in [("alva", ""), ("newbie", "something new")]:
        p = t.place(by, why)
        assert p["task"] is None and p["key"].startswith("none:")
    assert lanes.label(None, ["Alva"]) == "No task yet (Alva)"


def test_the_jobs_own_task_comes_first_then_a_task_number_in_the_why():
    t = _t()
    assert t.place("alva", "anything", task="jump-gym")["task"].startswith("The new jump")
    p = t.place("someone", "task 118: more clips")
    assert p["task"].startswith("Hero clips") and p["num"] == "118"     # the number is kept, but not in the name
    assert t.place("someone", "task 999: unknown")["task"] is None        # a number the queue doesn't have is no task


def test_one_lane_per_task_with_every_agent_and_the_owner_first():
    t = _t()
    rows = [{"by": "alva", "what": "Blender chain capture alva-jump-stand-r0 jump-stand-air"},
            {"by": "ivar", "what": "gym/instant-jump ij1 gym build"},
            {"by": "alva", "what": "Blender chain capture alva-vault-r0g tr-vault"},
            {"by": "alva", "what": ""}]
    lanes.annotate(t, rows)
    labels = lanes.lanes([rows], t.owners)
    assert sorted(labels.values()) == ["Hero clips batch 2: landing, take-off and locomotion keyed in Blender (Alva)",
                                       "No task yet (Alva)",
                                       "The new jump in the gym, ready for Steven (Ivar, Alva)"]


def test_apply_names_the_timeline_the_locks_the_queue_and_finished_jobs_alike():
    pay = {"forecast": {"items": [{"agent": "ivar", "what": "ij29 films", "state": "running", "start": "2026-12-31T10:00:00+00:00"}],
                        "past": [{"agent": "alva", "what": "Blender chain capture alva-vault-r0 tr-vault", "start": "2026-12-31T09:00:00+00:00"},
                                 {"agent": "alva", "what": "", "start": "2026-12-31T08:00:00+00:00"}]},
           "resources": [{"name": "gpu", "held": True, "by": "ivar", "why": "ij29 films",
                          "queue": [{"by": "clean-start", "why": "new HUD build"}]}],
           "completed": {"items": [{"by": "theo", "what": "task 70: path fix round 1"}]},
           "pending": {"items": [{"owner": "ivar", "what": "ij29 films", "task": None, "source": "the shared locks", "state": "running"},
                                 {"owner": "Claude Code as Daniel (controller)", "what": "Check the ledges", "task": 125, "state": "ready"}]}}
    lanes.apply(pay, MS, Q)
    jump = "The new jump in the gym, ready for Steven (Ivar)"
    assert pay["forecast"]["items"][0]["lane"] == jump
    assert pay["resources"][0]["lane"] == jump and pay["pending"]["items"][0]["lane"] == jump
    assert pay["resources"][0]["queue"][0]["lane"] == "No task yet (Controls)"
    assert pay["completed"]["items"][0]["lane"] == "Real ground textures in the main game (Theo)"
    assert "lane" not in pay["pending"]["items"][1] and pay["pending"]["items"][1]["lane_agent"] == "Daniel"
    assert [u["agent"] for u in pay["forecast"]["unplaced"]] == ["Alva"]


def test_a_job_name_nobody_listed_never_falls_through_to_a_neighbouring_task():
    """The rules name the jobs they were given, not their families: new names stay "No task yet" until named."""
    t = _t()
    for by, why in [("alva", "Blender chain capture alva-jump-spin-r0 jump-spin-air"),        # a new jump clip
                    ("alva", "Blender chain capture alva-vault-r9 tr-vault-high"),             # a new vault clip
                    ("alva", "Blender chain capture alva-brakestop-r0 tr-run-wallstop"),
                    ("daniel", "build daniel-wells-1234-playtest"), ("daniel", "wall run film"),
                    ("daniel", "build daniel-turning-1234-playtest"),
                    ("ivar", "edge gym first build"), ("ivar", "jump films for Albin"),
                    ("theo", "ground stills for task 71"), ("clean-start", "new HUD build"),
                    ("bengt", "build gate repeats"), ("tilda", "Kimodo walk-90 seeds"),


                    ("ivar", "take-off film for the new ledge task")]:
        assert t.place(by, why)["task"] is None, (by, why)


def test_lane_numbers_show_on_hover_not_in_the_name():
    pay = {"forecast": {"items": [], "past": [{"agent": "alva", "what": "Blender chain capture alva-vault-r0 tr-vault",
                                               "start": "2026-12-31T09:00:00+00:00"}]}}
    lanes.apply(pay, MS, Q)
    lab = pay["forecast"]["past"][0]["lane"]
    assert lab == "Hero clips batch 2: landing, take-off and locomotion keyed in Blender (Alva)"
    assert pay["forecast"]["lane_nums"] == {lab: "118"} and pay["forecast"]["past"][0]["lane_num"] == "118"


def test_a_task_named_in_the_why_wins_over_a_rule():
    """Tor 2026-12-31: a rule's words with another task named in the why must not land in the rule's task."""
    t = _t()
    assert t.place("ivar", "edge-fall gym on ij30 base")["key"] == "task:edge-fall"
    assert t.place("daniel", "FarmTest well for task 125")["key"] == "task:125"
    assert t.place("daniel", "wall proof for task 130")["task"] is None          # a task the queue doesn't have
    assert t.place("clean-start", "batch HUD probe: build abc1234 for task 131")["task"] is None
    assert t.place("design-110", "task 110: rehearsal rebuild 0699eeac")["key"] == "task:run-end"   # 110 is the rule's own
    assert t.place("daniel", "wall proof for task 110")["key"] == "task:run-end"                   # 110 -> run-end (map)
    assert t.place("theo", "task 70: ground stills, main vs task/ground-textures")["key"] == "task:ground-textures"


def test_a_session_jobs_own_task_names_it_alike_everywhere():
    """tools/job.py --task: the timeline (running and finished), the queue board and Recent activity agree."""
    pay = {"forecast": {"items": [{"agent": "task-107", "what": "lanes fix", "state": "running", "task": "128"}],
                        "past": [{"agent": "task-107", "what": "lanes fix", "task": "128", "start": "2026-12-31T09:00:00+00:00"}]},
           "completed": {"items": [{"by": "task-107", "what": "lanes fix", "task": "128"}]},
           "pending": {"items": [{"owner": "task-107", "what": "lanes fix", "task": 128, "own_task": "128", "source": "tools/job.py",
                                  "state": "running"},
                                 {"owner": "alva", "what": "Blender chain capture alva-vault-r0 tr-vault", "task": 125,
                                  "source": "the shared locks", "state": "ready"}]}}
    lanes.apply(pay, MS, Q)
    want = "Timeline lanes named by task, with the agent in brackets (Dashboard)"
    assert {pay["forecast"]["items"][0]["lane"], pay["forecast"]["past"][0]["lane"], pay["completed"]["items"][0]["lane"],
            pay["pending"]["items"][0]["lane"]} == {want}
    assert pay["pending"]["items"][1]["lane"].startswith("Hero clips")          # a lock's number from its why doesn't win
    assert pay["forecast"]["unplaced"] == []


def test_queue_numbers_that_are_milestone_work_land_in_the_milestone_lane():
    """The coordinator 2026-12-31: queue 70 is ground-textures, queue 110 is run-end; rules still come first."""
    t = _t()
    assert t.place("theo", "task 70: pair of TEST builds for batch-mode stills")["key"] == "task:ground-textures"
    assert t.place("design-110", "task 110 windowed run-end trader")["key"] == "task:run-end"
    assert t.place("someone", "anything", task="110")["key"] == "task:run-end"
    assert t.place("someone", "anything", task="70")["num"] is None                  # a milestone lane has no number
    assert t.place("ivar", "edge-fall check for task 110")["task"] is None            # two tasks named: no guess


def test_the_coordinators_later_names_for_the_day():
    t = _t()
    assert t.place("bengt", "20 gameplay tests headless, one at a time, on Daniel's old-main player daniel-small")["key"] == "task:health-check"
    assert t.place("alva", "Blender chain capture alva-launch-w2 tr-idle-walk-launch")["key"] == "task:118"
    assert t.place("ivar", "old main reference: run head-on into the wall (ws-run-00's place)")["key"] == "task:jump-gym"
    assert t.place("ivar", "old main reference: SlopeFallTest filmed (slides on the 18 deg ramp)")["key"] == "task:jump-gym"
    assert t.place("ivar", "old main reference: a new film")["task"] is None
