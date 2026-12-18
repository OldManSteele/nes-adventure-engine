"""Task 11.4 part C: the locked Doorway and the locked Door of the world code, driven by the real gate_update (R11.11, R11.25, R39.5, R39.6).
The ROM is `nesbuild build games/gate_world --combat-world --boss-probe`: games/boss_world plus the Ability_Gate `lasso_gate` (Lasso, guards the Doorway `east` of hub, Room 1) and
`dynamite_gate` (Dynamite, guards the Door `vault` of hub, which leads to the Door `vault` of grapple, Room 3). The ROM has -D GATES, so item_room_load (every Room load) calls gate_update, which sets
tr_gates bit g (gate g is entry g of ov_list) while the Ability is missing; world.s triggers_test reads it. The combined ROM has no item_frame call (only the Items probe of the boss probe ROM has
one), so the pickup path itself is tested in test_gate.py; here the Ability_Mask is written and the Room is loaded again, which is the other call site of gate_update.
Long tests: none (about 20 steps)."""
from __future__ import annotations
import io
import pytest
from harness import load_symbols
from nesbuild.build import build_project
from test_combat_world_probe import emulator
from test_transition_enemies import Seq, UP, RIGHT
from test_world import Step, play
from test_world import REPO
PROJECT = REPO / "games" / "gate_world"
HUB = 1
TR_NONE, TR_DOORWAY, TR_DOOR, TR_LOCKED = 0, 1, 2, 3
LASSO, DYNAMITE = 4, 3
READS = [("wp_result", 0, 1), ("tr_kind", 0, 1), ("tr_gates", 0, 1), ("ability_mask", 0, 2), ("ph_state", 0, 1), ("ov_list", 0, 28)]
IN_TRANSITION = 8                      # PH_ST_IN_TRANSITION (physics.h); task 13A.10 fixed it (it was 7, PH_ST_FROZEN)
class Built:
    def __init__(self, root):
        assert build_project(PROJECT, root / "build", combat_world=True, boss=True, out=io.StringIO(), err=io.StringIO()) == 0
        out = root / "build" / "gate_world-boss"
        self.rom, self.sym = out / "gate_world-boss.nes", load_symbols(out / "gate_world-boss.lbl")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("gworld"))
@pytest.fixture(scope="module")
def run(built):
    s = Seq(built, HUB, 120, 152)
    keys = {}
    def mark(k, i):
        keys[k] = i
    s.add(Step(0, [("ability_mask", 0, 0, 2), ("tr_gates", 0, 0, 1)]))
    s.load(HUB, 120, 152)
    mark("loaded", len(s.steps) - 1)
    mark("doorway_locked", s.trigger(250, 152, RIGHT))
    mark("door_locked", s.trigger(148, 152, UP))
    s.add(Step(0, [("ability_mask", 0, 1 << LASSO, 2)]))
    s.load(HUB, 120, 152)
    mark("lasso_loaded", len(s.steps) - 1)
    mark("door_still_locked", s.trigger(148, 152, UP))
    s.add(Step(0, [("ability_mask", 0, (1 << LASSO) | (1 << DYNAMITE), 2)]))
    s.load(HUB, 120, 152)
    mark("both_loaded", len(s.steps) - 1)
    mark("door_open", s.trigger(148, 152, UP))
    s.load(HUB, 120, 152)
    mark("doorway_open", s.trigger(250, 152, RIGHT))
    s.recs, _ = play(built, s.steps, READS, timeout_s=300)
    return keys, s.recs
@emulator
def test_tr_gates_follows_the_ability_mask_at_each_room_load(run):
    k, recs = run
    assert recs[k["loaded"]]["tr_gates"] == 3
    assert recs[k["lasso_loaded"]]["tr_gates"] == 2           # gate 0 (Lasso) open, gate 1 (Dynamite) locked
    assert recs[k["both_loaded"]]["tr_gates"] == 0
@emulator
def test_a_locked_doorway_starts_no_transition_and_works_after_the_grant(run):
    k, recs = run
    assert recs[k["doorway_locked"]]["wp_result"] == TR_NONE and recs[k["doorway_locked"]]["ph_state"] != IN_TRANSITION
    assert recs[k["doorway_open"]]["wp_result"] == TR_DOORWAY
@emulator
def test_a_locked_door_gives_tr_locked_and_opens_after_the_grant(run):
    k, recs = run
    assert recs[k["door_locked"]]["wp_result"] == TR_LOCKED and recs[k["door_locked"]]["ph_state"] != IN_TRANSITION
    assert recs[k["door_still_locked"]]["wp_result"] == TR_LOCKED       # the Lasso does not open the Dynamite gate
    assert recs[k["door_open"]]["wp_result"] == TR_DOOR
