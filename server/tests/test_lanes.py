"""Task 128 (Steven 2026-12-31): every job named "Task name (Agent)" from one table; no silent guess."""
from server import lanes

MS = [{"id": "jump-gym", "title": "The new jump in the gym, ready for Steven", "owner": "Ivar"},
      {"id": "run-end", "title": "Give the run an ending, a summary and a new start", "owner": "Task 110 session"},
      {"id": "clean-start", "title": "Clean up the first picture of the game", "owner": "Controls session"},
      {"id": "green-tests", "title": "All gameplay tests pass on the main game", "owner": "Daniel"},
      {"id": "health-check", "title": "A health check before every change to the main game", "owner": "Bengt"},
      {"id": "ground-textures", "title": "Real ground textures in the main game", "owner": "Textures session"}]
Q = [{"n": "118", "title": "Hero clips batch 2: landing, take-off and locomotion keyed in Blender"},
     {"n": "70", "title": "Terrain shader"}]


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
             ("design-110", "task 110: rehearsal rebuild 0699eeac", "run-end"),
             ("task-107", "task 110 run-end rehearsal", "run-end"),
             ("theo", "task 70: ground stills, main vs task/ground-textures", "ground-textures")]
    for by, why, key in cases:
        assert t.place(by, why)["key"] == "task:" + key, (by, why)


def test_a_job_no_rule_places_is_no_task_yet_never_a_guess():
    t = _t()
    for by, why in [("alva", ""), ("clean-start", "fullscreen-native build 8dcedade"), ("daniel", "build daniel-wellsw-1-playtest"),
                    ("newbie", "something new")]:
        p = t.place(by, why)
        assert p["task"] is None and p["key"].startswith("none:")
    assert lanes.label(None, ["Alva"]) == "No task yet (Alva)"


def test_the_jobs_own_task_comes_first_then_a_task_number_in_the_why():
    t = _t()
    assert t.place("alva", "anything", task="jump-gym")["task"].startswith("The new jump")
    assert t.place("someone", "task 118: more clips")["task"].startswith("Task 118: Hero clips")
    assert t.place("someone", "task 999: unknown")["task"] is None        # a number the queue doesn't have is no task


def test_one_lane_per_task_with_every_agent_and_the_owner_first():
    t = _t()
    rows = [{"by": "alva", "what": "Blender chain capture alva-jump-stand-r0 jump-stand-air"},
            {"by": "ivar", "what": "gym/instant-jump ij1 gym build"},
            {"by": "alva", "what": "Blender chain capture alva-vault-r0g tr-vault"},
            {"by": "alva", "what": ""}]
    lanes.annotate(t, rows)
    labels = lanes.lanes([rows], t.owners)
    assert sorted(labels.values()) == ["No task yet (Alva)",
                                       "Task 118: Hero clips batch 2: landing, take-off and locomotion keyed in Blender (Alva)",
                                       "The new jump in the gym, ready for Steven (Ivar, Alva)"]


def test_apply_names_the_timeline_the_locks_the_queue_and_finished_jobs_alike():
    pay = {"forecast": {"items": [{"agent": "ivar", "what": "ij29 films", "state": "running", "start": "2026-12-31T10:00:00+00:00"}],
                        "past": [{"agent": "alva", "what": "Blender chain capture alva-vault-r0 tr-vault", "start": "2026-12-31T09:00:00+00:00"},
                                 {"agent": "alva", "what": "", "start": "2026-12-31T08:00:00+00:00"}]},
           "resources": [{"name": "gpu", "held": True, "by": "ivar", "why": "ij29 films",
                          "queue": [{"by": "clean-start", "why": "fullscreen-native proof"}]}],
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
