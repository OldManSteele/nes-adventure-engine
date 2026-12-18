"""Task 13A.8 (R51.11, R52.3, R23.31): an ammo upgrade (a Temporary_Weapon) is not in the Save_Record and a load removes it.
The ROM and the helpers are test_save_engine.py's (`nesbuild build <copy of games/checkpoint_world> --flow`, the Save_Slot code through flow_probe operation 31). Steps: a New Game, an erase, the saved
state of the reference layout written into the RAM together with a held ammo upgrade (type 0, 17 rounds) and a write; the record the Engine wrote is the record that the reference writer makes from
the saved values alone (the layout of build_tool/nesbuild/save.py has no field for a Temporary_Weapon), so the held ammo changed no byte; then another write with no ammo upgrade writes the same
bytes after its counter; a load with an ammo upgrade held removes it (wpn_tmp_type 255) and restores the saved values.
Long tests: none (a few hundred probe frames)."""
from __future__ import annotations
import random
import pytest
from nesbuild import save
from test_combat_world_probe import emulator
from test_flow import Run, START, START_POS
from test_save_engine import ERASE, LOAD, READ, WPN_NONE, WRITE, built, call, no_seq, ram_state, ram_writes, run, slot_of, values      # noqa: F401  (built: the fixture of that file)
HELD_TYPE, HELD_ROUNDS = 0, 17


@pytest.fixture(scope="module")
def script(built):
    b, rnd = built, random.Random(1308)
    k, s = {}, Run(b)
    s.load(START, *START_POS)
    s.new_game(START, *START_POS)
    k["erase"] = call(s, ERASE)
    k["blank"] = call(s, READ)
    k["v"] = values(b, rnd)
    s.write(*ram_writes(b, k["v"]), ("wpn_tmp_type", 0, HELD_TYPE, 1), ("wpn_tmp_val", 0, HELD_ROUNDS, 2))
    k["held"] = call(s, WRITE)                                              # a write while an ammo upgrade is held
    s.write(("wpn_tmp_type", 0, WPN_NONE, 1), ("wpn_tmp_val", 0, 0, 2))
    k["none"] = call(s, WRITE)                                              # the same state with no ammo upgrade (the other record)
    s.write(*ram_writes(b, values(b, rnd)), ("wpn_tmp_type", 0, HELD_TYPE, 1), ("wpn_tmp_val", 0, HELD_ROUNDS, 2))     # other values, and an ammo upgrade held again
    k["load"] = call(s, LOAD)
    recs, _cyc, _log = run(b, s.steps)
    return k, recs


def test_the_saved_layout_has_no_field_for_a_temporary_weapon():
    assert save.FIELD_ORDER == ("seq", "flags", "abilities", "ammo", "max_health", "max_ammo", "wpn_main", "rs_room", "rs_x", "rs_y", "checksum")


@emulator
def test_a_write_while_an_ammo_upgrade_is_held_writes_the_bytes_of_the_reference_record(built, script):
    k, recs = script
    blank = slot_of(built, recs[k["blank"]])
    held = slot_of(built, recs[k["held"]])
    assert held == save.write_record(built.layout, blank, k["v"])                  # the reference writer knows no Temporary_Weapon: not one byte depends on it
    assert recs[k["held"]]["wpn_tmp_type"] == HELD_TYPE                            # the write itself leaves the held ammo alone


@emulator
def test_the_same_saved_state_without_an_ammo_upgrade_writes_the_same_record_bytes(built, script):
    k, recs = script
    first = save.read_slot(built.layout, slot_of(built, recs[k["held"]]))
    second = save.read_slot(built.layout, slot_of(built, recs[k["none"]]))
    assert no_seq(first[1]) == no_seq(second[1]) == no_seq(k["v"])
    assert recs[k["none"]]["wpn_tmp_type"] == WPN_NONE


@emulator
def test_a_load_removes_a_held_ammo_upgrade_and_restores_the_saved_values(built, script):
    k, recs = script
    r = recs[k["load"]]
    assert r["wp_result"] == 1 and r["wpn_tmp_type"] == WPN_NONE
    assert ram_state(built, r) == no_seq(k["v"])
