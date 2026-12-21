"""Task 13A.14 (carried from 13A.5): the real Boss defeat path with a save (R52.5, R32.3; design 5.9). 13A.5 set the request flag `sv_req` by hand because the --flow ROM had no Boss update. The probe operation
31 with wp_a 0xE0 (flow_probe, engine/src/flow.c) now runs one boss_frame, so the chain is the Engine's own: a New Game opens the Boss Room `start` of checkpoint_world and boss_room_load spawns the Boss (title card
timer of 30 frames); boss_frame counts it down to ACTIVE; the harness sets the Lifecycle_State DYING (the damage that kills a Boss is tested in test_boss.py, not here); boss_frame runs the defeat animation
(BOSS_DEFEAT_FRAMES) and calls boss_defeat, which sets the Defeated_Flag and `sv_req`; the next flow_frame writes the Save_Record. The ROM is test_flow.py's (`nesbuild build <copy of games/checkpoint_world> --flow`).
Checks: the Boss exists after the New Game; no write while it spawns, is active and dies; the defeat call sets the flag and the request and writes nothing yet; the next PLAY frame writes exactly one record,
equal to the reference encoding of the RAM state with the Defeated_Flag set, and clears the request; the write fits in the frame; a further boss_frame does nothing.
Long tests: none (about 200 probe frames)."""
from __future__ import annotations
import pytest
from harness import run_rom
from test_combat_world_probe import emulator
from test_flow import START, START_POS, NEW_GAME, ERASED_SLOT, FL_PLAY, Run
from test_save_engine import EXTRA, FRAME_CYCLES
from test_save_points import built, reads as sp_reads, only, check_write   # noqa: F401  (built is the module fixture)
from test_world import Step, lua_steps, parse_records
LC_SPAWNING, LC_ACTIVE, LC_DYING, LC_SHIFT = 1, 2, 5, 5
BOSS_FRAMES = 0xE0                                      # the flow_probe code of one boss_frame
CARD_FRAMES = 30                                        # title_card_frames of the warden (bosses.yaml)
DEFEAT_FRAMES = 60                                      # BOSS_DEFEAT_FRAMES (boss.h)
def reads(b):
    return [*sp_reads(b), ("boss_state", 0, 1), ("boss_timer", 0, 1), ("boss_flags", 0, 1), ("tr_sealed", 0, 1)]
@pytest.fixture(scope="module")
def scenario(built):
    b, s, k = built, Run(built), {}
    s.load(START, *START_POS)
    k["new"] = s.new_game(START, *START_POS)[1]                                         # 1. a New Game opens Room start: boss_room_load spawns the Boss
    k["new_end"] = k["new"][-1]
    k["spawn"], k["dying"] = [], []
    for _ in range(CARD_FRAMES):                                                    # 2. the title card counts down, then the Boss is active
        k["spawn"].append(s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)])))
    s.write(("boss_state", 0, LC_DYING << LC_SHIFT, 1))                                 # 3. the Boss dies (the hit that kills it is tested elsewhere)
    k["kill"] = len(s.steps) - 1
    for _ in range(DEFEAT_FRAMES):                                                  # 4. the defeat animation, then boss_defeat on the last call
        k["dying"].append(s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)])))
    k["after_defeat"] = k["dying"][-1]
    k["more"] = s.add(Step(31, [("wp_a", 0, BOSS_FRAMES, 1)]))                          # 5. one more call: the slot is free, nothing happens
    k["frames"] = s.frames(4)                                                           # 6. the next PLAY frames write the record
    script = lua_steps(s.steps, reads(b)).replace("local out = {}\n", "local out = {}\n" + EXTRA, 1)
    res = run_rom(b.rom, b.sym, script, timeout_s=300, allow_lag=True, save_ram=ERASED_SLOT)
    assert res.ok, (res.failed, res.output[-800:])
    recs = parse_records(res.info["records"], reads(b))
    cyc = [(int(c.split(":")[0]), c.split(":")[1] == "n") for c in res.info["save_cycles"].split(",") if c]
    log = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(e.split(":"))) for e in res.info["save_log"].split(",") if e]
    return k, recs, cyc, log
@emulator
def test_a_new_game_in_the_boss_room_spawns_the_boss_and_writes_nothing(built, scenario):
    k, recs, _cyc, log = scenario
    r = recs[k["new_end"]]
    assert r["fl_phase"] == FL_PLAY and r["boss_state"] >> LC_SHIFT == LC_SPAWNING and r["boss_timer"] == CARD_FRAMES
    assert not [e for e in log if e[0] <= k["new_end"]]
@emulator
def test_the_boss_counts_its_title_card_down_to_active_and_nothing_is_written(built, scenario):
    k, recs, _cyc, log = scenario
    assert recs[k["spawn"][-1]]["boss_state"] >> LC_SHIFT == LC_ACTIVE
    assert recs[k["spawn"][-2]]["boss_state"] >> LC_SHIFT == LC_SPAWNING
    assert not only(built, log, k["spawn"])
    assert max(recs[i]["sv_req"] for i in k["spawn"]) == 0
@emulator
def test_the_defeat_call_sets_the_flag_and_the_request_and_the_write_waits_for_the_next_play_frame(built, scenario):
    k, recs, _cyc, log = scenario
    before = recs[k["dying"][-2]]
    assert before["boss_state"] >> LC_SHIFT == LC_DYING and before["boss_timer"] == 1 and before["sv_req"] == 0
    after = recs[k["after_defeat"]]
    assert after["boss_state"] == 0 and after["sv_req"] == 1 and after["defeated_flags"] & 1                  # boss_defeat ran once: despawned, Defeated_Flag 0, the request
    assert not only(built, log, k["dying"])                                                                   # no write inside boss_frame
    assert recs[k["more"]]["sv_req"] == 1 and recs[k["more"]]["boss_state"] == 0                              # a further boss_frame changes nothing
@emulator
def test_the_next_play_frame_writes_one_record_with_the_defeated_flag(built, scenario):
    k, recs, _cyc, log = scenario
    w = only(built, log, k["frames"])
    assert len(w) == 1 and w[0][1] == built.layout.record_size and w[0][0] == k["frames"][0], w
    step = w[0][0]
    v = check_write(built, recs, step, 0, 1)                                                                  # the first write of this run: record 0, counter 1
    assert v.flags[built.layout.collected_bytes] & 1
    assert (v.rs_room, v.rs_x, v.rs_y) == (START, *START_POS)
    assert recs[step]["sv_req"] == 0 and recs[k["frames"][-1]]["sv_req"] == 0
@emulator
def test_the_boss_write_adds_no_frame(built, scenario):
    k, recs, cyc, log = scenario
    assert len(cyc) == 1 and cyc[0][1] and cyc[0][0] < FRAME_CYCLES, cyc
