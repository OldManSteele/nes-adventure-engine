"""Task 12.2: Checkpoints and the respawn (R44.6, R44.17, R44.30; design 5.21, 5.19; docs/spec-proposals/game-flow.md section 1).
The ROM is `nesbuild build games/checkpoint_world --combat-world --boss-probe`: games/gate_world without the Enemy placements of hub and climb, plus a Checkpoint in hub (Room 1, at 64/152) and in
climb (Room 2, at 64/584). start (Room 0, Meadow, a Boss Room) and grapple (Room 3, Cave, a Boss Room) hold none. The ROM has -D CHECKPOINTS: room_load, a Transition_Scroll and a Fade_Transition
all open the Room through open_room (rload.c), which calls checkpoint_load (fade.c): a Room with a Checkpoint overwrites rs_room, rs_x, rs_y; a Room without one leaves them. fade.c does not
replace a Checkpoint by the Area entry of R13.8 (rl_cp); a Room without a Checkpoint that is entered across an Area border is still recorded as before (R13.8).
The death is the stand-in of task 12.2 (the lives and the death sequence are task 12.4): the harness sets ph_state to DEAD and ph_health to 0 and calls transition_respawn (probe operation 13), which
Direct_Loads the Respawn_Location (rs_room, rs_x, rs_y) as the engine recorded it; the harness does not write the record except for the Starting_State, which the game sets at New Game (tour.c does the same).
Checks: no Checkpoint ever recorded: the Player returns to the Starting_State; a Checkpoint recorded by a Direct_Load; a Room without Checkpoint keeps it; a later Checkpoint overwrites it (Fade_Transition
into another Area, where the Checkpoint wins over the Area entry); the Area entry is still recorded for a Room without Checkpoint (R13.8); the respawn Direct_Load of the Checkpoint's own Room records the same
value again; flags, Abilities and maxima are byte-equal before and after a death (R44.17).
Long tests: none (about 2,500 probe steps, a few minutes of emulator time)."""
from __future__ import annotations
import io
import pytest
from harness import load_symbols
from nesbuild.build import build_project
from nesbuild.rooms import decode_room_blob
from test_combat_world_probe import emulator
from test_transition_enemies import Seq, UP, RIGHT
from test_world import Step, play, REPO
PROJECT = REPO / "games" / "checkpoint_world"
START, HUB, CLIMB, GRAPPLE = 0, 1, 2, 3
HUB_CP, CLIMB_CP = (64, 152), (64, 584)
DEAD = 6
LASSO = 4
READS = [("rs_room", 0, 1), ("rs_x", 0, 2), ("rs_y", 0, 2), ("rl_index", 0, 1), ("rl_cp", 0, 1), ("ph_x", 1, 2), ("ph_y", 1, 2), ("ph_state", 0, 1), ("ph_health", 0, 1), ("fd_phase", 0, 1),
         ("collected_flags", 0, 32), ("defeated_flags", 0, 4), ("ability_mask", 0, 2), ("player_health_max", 0, 1), ("lives", 0, 1)]
FRAMES_RESPAWN, FRAMES_FADE = 220, 420
class Built:
    def __init__(self, root):
        assert build_project(PROJECT, root / "build", combat_world=True, boss=True, out=io.StringIO(), err=io.StringIO()) == 0
        out = root / "build" / "checkpoint_world-boss"
        self.rom, self.sym = out / "checkpoint_world-boss.nes", load_symbols(out / "checkpoint_world-boss.lbl")
        self.entry = {n: (lambda h: (h["entry_x"], h["entry_y"]))(decode_room_blob((out / "data" / f"room_{n}.bin").read_bytes())["header"]) for n in ("start", "hub", "climb", "grapple")}
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("cpworld"))
def record(r):
    return r["rs_room"], r["rs_x"], r["rs_y"]
def standing(r):
    return r["rl_index"], r[("ph_x", 1)], r[("ph_y", 1)]
@pytest.fixture(scope="module")
def run(built):
    start_x, start_y = 24, 152                                  # the Starting_State (games/checkpoint_world/config/starting_state.yaml: room start, entry 24/152)
    s = Seq(built, START, start_x, start_y)
    k = {}
    def mark(name):
        k[name] = len(s.steps) - 1
    def death():
        s.add(Step(0, [("ph_state", 0, DEAD, 1), ("ph_health", 0, 0, 1)]))
        k_before = len(s.steps) - 1
        s.add(Step(13))
        s.frames(FRAMES_RESPAWN)
        return k_before, len(s.steps) - 1
    # 1. the Starting_State is the record at New Game and no Room has a Checkpoint yet: a death returns to the Room entry position
    s.add(Step(0, [("rs_room", 0, START, 1), ("rs_x", 0, start_x, 2), ("rs_y", 0, start_y, 2)]))
    mark("new_game")
    s.load(START, start_x + 40, start_y)
    mark("start_loaded")
    k["death_none"] = death()
    # 2. a Direct_Load of hub records its Checkpoint; a Direct_Load of start (no Checkpoint) leaves it; a death returns to hub
    s.load(HUB, 120, 152)
    mark("hub_loaded")
    s.load(START, 100, 152)
    mark("start_loaded_again")
    k["death_hub"] = death()
    # 3. a Fade_Transition into climb (another Area, which has a Checkpoint): the Checkpoint wins over the Area entry; a death returns to it, and the respawn Direct_Load records it again
    s.load(HUB, 120, 100)
    s.frames(8)
    s.trigger(116, 0, UP, vy=0xFF00)
    s.frames(FRAMES_FADE)
    mark("climb_by_fade")
    s.add(Step(0, [*[("collected_flags", i, i + 1, 1) for i in range(32)], *[("defeated_flags", i, v, 1) for i, v in enumerate((0x03, 0x0C, 0x05, 0x0A))], ("ability_mask", 0, 0x0123, 2),
                   ("player_health_max", 0, 77, 1), ("lives", 0, 2, 1)]))
    mark("flags_set")
    k["death_climb"] = death()
    # 4. a Fade_Transition into grapple (another Area, no Checkpoint) records the Area entry (R13.8); a death returns there
    s.add(Step(0, [("ability_mask", 0, (1 << LASSO), 2)]))
    s.load(HUB, 120, 152)
    s.frames(8)
    s.trigger(250, 152, RIGHT)
    s.frames(FRAMES_FADE)
    mark("grapple_by_fade")
    k["death_grapple"] = death()
    s.recs, _ = play(built, s.steps, READS, timeout_s=300)
    return k, s.recs, built.entry
@emulator
def test_with_no_checkpoint_a_death_returns_to_the_starting_state(run):
    k, recs, entry = run
    assert record(recs[k["new_game"]]) == (START, 24, 152) and recs[k["start_loaded"]]["rl_cp"] == 0
    assert record(recs[k["start_loaded"]]) == (START, 24, 152)                      # a Room without a Checkpoint overwrites nothing
    before, end = k["death_none"]
    assert standing(recs[end]) == (START, 24, 152) and recs[end]["fd_phase"] == 0
    assert recs[end]["ph_state"] != DEAD
@emulator
def test_a_room_with_a_checkpoint_records_it_and_a_death_returns_to_it(run):
    k, recs, entry = run
    assert recs[k["hub_loaded"]]["rl_cp"] == 1 and record(recs[k["hub_loaded"]]) == (HUB, *HUB_CP)
    before, end = k["death_hub"]
    assert standing(recs[end]) == (HUB, *HUB_CP) and recs[end]["fd_phase"] == 0 and recs[end]["ph_state"] != DEAD
    assert record(recs[end]) == (HUB, *HUB_CP)                                      # re-entering the respawn Room writes the same value (harmless)
@emulator
def test_a_room_without_a_checkpoint_keeps_the_earlier_one(run):
    k, recs, entry = run
    assert recs[k["start_loaded_again"]]["rl_cp"] == 0 and recs[k["start_loaded_again"]]["rl_index"] == START
    assert record(recs[k["start_loaded_again"]]) == (HUB, *HUB_CP)
@emulator
def test_a_later_checkpoint_overwrites_the_earlier_one_and_wins_over_the_area_entry(run):
    k, recs, entry = run
    r = recs[k["climb_by_fade"]]
    assert r["fd_phase"] == 0 and r["rl_index"] == CLIMB and r["rl_cp"] == 1
    assert record(r) == (CLIMB, *CLIMB_CP) and record(r) != (CLIMB, *entry["climb"])
    before, end = k["death_climb"]
    assert standing(recs[end]) == (CLIMB, *CLIMB_CP) and record(recs[end]) == (CLIMB, *CLIMB_CP)
@emulator
def test_a_room_without_a_checkpoint_entered_across_an_area_is_still_recorded_as_the_area_entry(run):
    k, recs, entry = run
    r = recs[k["grapple_by_fade"]]
    assert r["fd_phase"] == 0 and r["rl_index"] == GRAPPLE and r["rl_cp"] == 0
    assert record(r) == (GRAPPLE, 16, 152)                                          # the Entry_Position of hub.east in grapple (R13.8)
    before, end = k["death_grapple"]
    assert standing(recs[end]) == (GRAPPLE, 16, 152)
@emulator
def test_a_death_leaves_the_flags_the_abilities_and_the_maxima_unchanged(run):
    k, recs, entry = run
    before, end = k["death_climb"]
    keep = ("collected_flags", "defeated_flags", "ability_mask", "player_health_max", "lives")
    assert recs[before]["collected_flags"] == int.from_bytes(bytes(range(1, 33)), "little") and recs[before]["player_health_max"] == 77      # the values were written
    assert recs[before]["defeated_flags"] == 0x0A050C03 and recs[before]["ability_mask"] == 0x0123 and recs[before]["lives"] == 2
    for name in keep:
        assert recs[end][name] == recs[before][name], name
    assert recs[end]["ph_state"] != DEAD                                            # the Player stands again (full Health is task 12.4)
    for name in ("death_none", "death_hub", "death_grapple"):
        b, e = k[name]
        for key in keep:
            assert recs[e][key] == recs[b][key], (name, key)
