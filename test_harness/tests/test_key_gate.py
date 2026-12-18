"""Task 13A.10 (R39.15, R39.5, R39.6, R11.11): an Ability_Gate that requires a key item. The ROM is `nesbuild build games/key_world --combat-world --boss-probe` (build/key_world-boss/), the combined
world ROM of test_gate_world.py built from games/key_world: the gate `lasso_gate` of hub (Room 1) requires the key item Red_Key (Ability_ID 12, effect `key`) and guards the Doorway `east`; `dynamite_gate`
(Dynamite) guards the Door `vault`. The Ability_Mask is written and the Room loaded again (the call site of gate_update at a Room load), as in test_gate_world.py; the pickup path of an Ability Item is
test_gate.py's and test_environment.py's (item_apply sets the bit).
Checks: without the Red_Key the Doorway starts no Room_Transition; the Lasso (another Ability) does not open it; with the Red_Key it opens and stays open at every later load (the key is not consumed);
the Red_Key does not open the Dynamite gate. Long tests: none (about 20 steps)."""
from __future__ import annotations
import io
import pytest
from harness import load_symbols
from nesbuild.build import build_project
from test_combat_world_probe import emulator
from test_transition_enemies import Seq, UP, RIGHT
from test_world import Step, play
from test_world import REPO
PROJECT = REPO / "games" / "key_world"
HUB = 1
TR_NONE, TR_DOORWAY, TR_DOOR, TR_LOCKED = 0, 1, 2, 3
LASSO, DYNAMITE, RED_KEY = 4, 3, 12
READS = [("wp_result", 0, 1), ("tr_kind", 0, 1), ("tr_gates", 0, 1), ("ability_mask", 0, 2), ("ph_state", 0, 1)]
IN_TRANSITION = 8
class Built:
    def __init__(self, root):
        err = io.StringIO()
        assert build_project(PROJECT, root / "build", combat_world=True, boss=True, out=io.StringIO(), err=err) == 0, err.getvalue()[-1500:]
        out = root / "build" / "key_world-boss"
        self.rom, self.sym = out / "key_world-boss.nes", load_symbols(out / "key_world-boss.lbl")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("keygate"))
def script(built):
    s = Seq(built, HUB, 120, 152)
    k = {}
    s.add(Step(0, [("ability_mask", 0, 0, 2), ("tr_gates", 0, 0, 1)]))
    s.load(HUB, 120, 152)
    k["loaded"] = len(s.steps) - 1
    k["locked"] = s.trigger(250, 152, RIGHT)
    s.add(Step(0, [("ability_mask", 0, 1 << LASSO, 2)]))
    s.load(HUB, 120, 152)
    k["lasso_loaded"] = len(s.steps) - 1
    k["lasso_locked"] = s.trigger(250, 152, RIGHT)
    s.add(Step(0, [("ability_mask", 0, 1 << RED_KEY, 2)]))
    s.load(HUB, 120, 152)
    k["key_loaded"] = len(s.steps) - 1
    k["door_still_locked"] = s.trigger(148, 152, UP)
    s.load(HUB, 120, 152)
    k["open"] = s.trigger(250, 152, RIGHT)
    s.load(HUB, 120, 152)
    k["again_loaded"] = len(s.steps) - 1
    k["open_again"] = s.trigger(250, 152, RIGHT)
    recs, _ = play(built, s.steps, READS, timeout_s=300)
    return k, recs
@pytest.fixture(scope="module")
def run(built):
    return script(built)
@emulator
def test_a_key_gate_blocks_without_the_key_item_and_another_ability_does_not_open_it(run):
    k, recs = run
    assert recs[k["loaded"]]["tr_gates"] & 1 and recs[k["lasso_loaded"]]["tr_gates"] & 1
    for key in ("locked", "lasso_locked"):
        assert recs[k[key]]["wp_result"] == TR_NONE and recs[k[key]]["ph_state"] != IN_TRANSITION, key
@emulator
def test_the_key_item_opens_its_gate_for_good_and_no_other(run):
    k, recs = run
    assert recs[k["key_loaded"]]["tr_gates"] == 2                    # gate 0 (Red_Key) open, gate 1 (Dynamite) locked
    assert recs[k["door_still_locked"]]["wp_result"] == TR_LOCKED     # the Red_Key does not open the Dynamite gate
    assert recs[k["open"]]["wp_result"] == TR_DOORWAY
    assert recs[k["again_loaded"]]["ability_mask"] == 1 << RED_KEY and recs[k["again_loaded"]]["tr_gates"] == 2      # not consumed: the bit stays, the gate stays open
    assert recs[k["open_again"]]["wp_result"] == TR_DOORWAY
@emulator
def test_the_key_gate_script_gives_the_same_records_twice(built, run):
    assert script(built) == run
