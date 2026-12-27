"""Task 13A.5 part B: the automatic save points (R52.5, R52.7, R44.6, R44.30; design 5.9, 5.21). The Engine records a request (`sv_req`, engine/src/fade.c) where a Checkpoint changes the Respawn_Location
(checkpoint_load: a Room Checkpoint; fade_step: an Area-change entry) and where a Boss is defeated (boss_defeat, engine/src/boss.c); flow_frame (flow.c) makes the one save_write() call on the next PLAY frame, never in
the NMI nor inside the fade's banked calls. The same Checkpoint recorded again unchanged (a respawn, a Direct_Load of the Checkpoint Room) makes no request (a compare of room, x and y). The ROM is test_flow.py's
(`nesbuild build <copy of games/checkpoint_world> --flow`), with an erased PRG-RAM at the start.
The --flow ROM has no Boss update and no door probe (its probe operations are 3, 8, 31, 32): the Area-change entry is made by the harness setting fd_flags (FD_CHECK) and fd_ex of a New Game's fade, and the Boss
defeat is the request flag `sv_req` that boss_defeat sets, set by the harness together with the Defeated_Flag (the real Boss path with a save is test_save_boss.py, task 13A.14).
Checks: a Room Checkpoint, an Area-change entry and a Boss defeat each write exactly one record (the older one, counter + 1, contents equal to the reference encoding of the RAM state and the Respawn_Location);
the same Checkpoint again, a New Game, a death with its respawn and the Game Over CONTINUE write none; every write, with its flow_frame and the wait for the frame's NMI, fits in one frame of cycles (no frame added).
Long tests: none (about 900 probe frames)."""
from __future__ import annotations
import dataclasses
import pytest
from harness import run_rom
from nesbuild import save
from nesbuild.build import BuildContext, stage_load
from test_combat_world_probe import emulator
from test_flow import (Built, Run, START, START_POS, HUB, HUB_CP, FADE, NEW_GAME, TO_PLAY, TO_CHOICE, DEAD, PAD_START, ERASED_SLOT, FL_PLAY)
from test_save_engine import EXTRA, SLOT, FRAME_CYCLES, ram_state, reads as engine_reads
from test_world import Step, lua_steps, parse_records
FD_AREA_ENTRY = 0x02 | 0x04 | 0x08                      # FD_MUSIC | FD_CHECK | FD_READY: a New Game's fade (FD_MUSIC | FD_READY) that also records the entry (fade.h)
ENTRY = (40, 152)                                       # an Entry_Position that differs from the Starting_State's
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("savepoints")
    b = Built(root)
    ctx = BuildContext(project=(root / "checkpoint_world").resolve(), out_dir=root)
    stage_load(ctx)
    b.layout = save.layout_of(ctx.models, ctx.rooms)
    b.maxima = tuple(save.special_ammo_maxima(ctx.models))
    b.sym = {**b.sym, "sv_slot": SLOT}
    return b
def reads(b):
    return [*engine_reads(b.layout), ("sv_req", 0, 1), ("fl_phase", 0, 1), ("fd_phase", 0, 1)]
@pytest.fixture(scope="module")
def scenario(built):
    b, s, k = built, Run(built), {}
    s.load(START, *START_POS)
    k["new"] = s.new_game(START, *START_POS)[1]                                         # 1. a New Game at the Starting_State: the Respawn_Location is unchanged
    k["new_end"] = k["new"][-1]
    k["hub_before"] = s.load(HUB, 120, 152)                                             # 2. the Room Checkpoint of hub is recorded when the Room is opened
    k["hub"] = s.frames(4)
    k["hub_again_before"] = s.load(HUB, 100, 152)                                       # 3. the same Checkpoint again, unchanged
    k["hub_again"] = s.frames(4)
    s.write(("rs_room", 0, START, 1), ("rs_x", 0, START_POS[0], 2), ("rs_y", 0, START_POS[1], 2), ("ph_state", 0, 0, 1), ("wp_a", 0, 0xFF, 1))
    s.add(Step(31))                                                                     # 4. an Area-change entry: a New Game's fade whose flags and entry the harness changes
    s.write(("fd_flags", 0, FD_AREA_ENTRY, 1), ("fd_ex", 0, ENTRY[0], 2), ("fd_ey", 0, ENTRY[1], 2))
    k["area"] = s.frames(NEW_GAME)
    k["boss_before"] = len(s.steps) - 1                                                 # 5. a Boss defeat: the Defeated_Flag and the request of boss_defeat
    s.write(("defeated_flags", 0, 0x01, 1), ("sv_req", 0, 1, 1))
    k["boss"] = s.frames(4)
    k["death_before"] = len(s.steps) - 1                                                # 6. a death and the respawn (lives left)
    k["death"] = s.die(TO_PLAY)
    s.write(("lives", 0, 1, 1))                                                         # 7. the last life: Game Over, the choice, CONTINUE
    k["over"] = s.die(TO_CHOICE)
    k["cont"] = s.frames(1, pad=PAD_START)
    k["cont"] += s.frames(TO_PLAY)
    script = lua_steps(s.steps, reads(b))
    script = script.replace("local out = {}\n", "local out = {}\n" + EXTRA, 1)
    res = run_rom(b.rom, b.sym, script, timeout_s=300, allow_lag=True, save_ram=ERASED_SLOT)
    assert res.ok, (res.failed, res.output[-800:])
    recs = parse_records(res.info["records"], reads(b))
    cyc = [(int(c.split(":")[0]), c.split(":")[1] == "n") for c in res.info["save_cycles"].split(",") if c]
    log = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(e.split(":"))) for e in res.info["save_log"].split(",") if e]
    return k, recs, cyc, log
def write_steps(b, log):
    """The steps that wrote the PRG-RAM, with the bytes written: a save_write call writes the whole record (record_size bytes)."""
    out = {}
    for step, _a, _v in log:
        out[step] = out.get(step, 0) + 1
    return out
def only(b, log, idx):
    """The write bytes of the steps `idx`: a list of steps, each of one whole record."""
    ws = write_steps(b, log)
    return [(i, ws[i]) for i in idx if i in ws]
def rec_bytes(b, rec, i):
    n = b.layout.record_size
    return rec["sv_slot"].to_bytes(b.layout.slot_size, "little")[i * n:(i + 1) * n]
def check_write(b, recs, step, which, seq):
    """After `step` the record `which` has the counter `seq` and equals the reference encoding of the RAM state and the Respawn_Location."""
    rec = recs[step]
    v = dataclasses.replace(ram_state(b, rec), seq=seq)
    assert rec_bytes(b, rec, which) == save.encode(b.layout, v), (which, seq)
    return v
@emulator
def test_a_new_game_at_the_starting_state_writes_nothing(built, scenario):
    k, recs, _cyc, log = scenario
    assert not [e for e in log if e[0] <= k["new_end"]]
@emulator
def test_a_room_checkpoint_writes_one_record_with_the_state_and_the_respawn_location(built, scenario):
    k, recs, cyc, log = scenario
    w = only(built, log, k["hub"])
    assert len(w) == 1 and w[0][1] == built.layout.record_size and w[0][0] == k["hub"][0], w            # one record, on the first PLAY frame after the Room opened
    assert recs[k["hub_before"]]["sv_req"] == 1 and recs[w[0][0]]["sv_req"] == 0
    v = check_write(built, recs, w[0][0], 0, 1)                                                          # record 0, counter 1
    assert (v.rs_room, v.rs_x, v.rs_y) == (HUB, *HUB_CP)
    assert (recs[w[0][0]]["rs_room"], recs[w[0][0]]["rs_x"], recs[w[0][0]]["rs_y"]) == (HUB, *HUB_CP)
@emulator
def test_the_same_checkpoint_recorded_again_writes_nothing(built, scenario):
    k, recs, _cyc, log = scenario
    assert recs[k["hub_again_before"]]["sv_req"] == 0
    assert not only(built, log, k["hub_again"])
@emulator
def test_an_area_change_entry_writes_one_record_to_the_older_record(built, scenario):
    k, recs, _cyc, log = scenario
    w = only(built, log, k["area"])
    assert len(w) == 1 and w[0][1] == built.layout.record_size, w
    step = w[0][0]
    assert recs[step]["fl_phase"] == FL_PLAY and recs[step]["fd_phase"] == 0
    v = check_write(built, recs, step, 1, 2)                                                             # record 1, counter 2; record 0 is still the Room Checkpoint's
    assert (v.rs_room, v.rs_x, v.rs_y) == (START, *ENTRY)
    assert rec_bytes(built, recs[step], 0) == rec_bytes(built, recs[k["hub"][-1]], 0)
@emulator
def test_a_boss_defeat_request_writes_one_record_with_the_defeated_flag(built, scenario):
    k, recs, _cyc, log = scenario
    w = only(built, log, k["boss"])
    assert len(w) == 1 and w[0][1] == built.layout.record_size and w[0][0] == k["boss"][0], w
    v = check_write(built, recs, w[0][0], 0, 3)                                                          # record 0 again, counter 3
    assert v.flags[built.layout.collected_bytes] & 1 and (v.rs_room, v.rs_x, v.rs_y) == (START, *ENTRY)
    assert recs[w[0][0]]["sv_req"] == 0
@emulator
def test_a_death_with_its_respawn_and_the_game_over_continue_write_nothing(built, scenario):
    k, recs, _cyc, log = scenario
    assert not only(built, log, k["death"])
    assert not only(built, log, k["over"])
    assert not only(built, log, k["cont"])
    assert recs[k["cont"][-1]]["fl_phase"] == FL_PLAY and recs[k["over"][-1]]["fl_phase"] != FL_PLAY
    assert max(recs[i]["sv_req"] for i in k["death"] + k["over"] + k["cont"]) == 0                       # not even a request
@emulator
def test_a_write_adds_no_frame(built, scenario):
    k, recs, cyc, log = scenario
    assert len(cyc) == 3 and len(write_steps(built, log)) == 3, (cyc, write_steps(built, log))
    assert all(nmi for _c, nmi in cyc), cyc                                                              # the cycles run to wp_after, after wait_frame: the frame's own NMI is inside, so the write is in the main loop
    assert max(c for c, _n in cyc) < FRAME_CYCLES, cyc                                                   # R52.5: flow_frame, the write and wait_frame fit in one frame, so the write added no frame
def test_the_boss_site_sets_the_request_only_with_flow():
    from test_world import REPO
    src = (REPO / "engine" / "src" / "boss.c").read_text()
    i = src.index("flag_set(boss_flag_idx);")
    assert "#ifdef FLOW\n        sv_req = SV_BOSS;" in src[i:i + 120]                                    # a ROM without -D FLOW (no save.c) is byte-identical; task 15F.4: SV_BOSS is 1 unless a Boss has no save_on_defeat (save_points.h)
@emulator
def test_reset_then_continue_returns_to_the_saved_respawn_location_with_the_saved_state_and_a_new_game_yes_gives_the_start_state(built):
    """Task 13A.5 part D: play (state through the RAM paths of the tests above), an Area-change entry writes a record, RESET (a new run keeping the PRG-RAM read at the end of the first run), CONTINUE restores it."""
    from test_save_title import title, reads as title_reads, run_steps, TO_READY_PLAY
    from test_flow import DOWN, STARTING_LIVES, START_STATE
    b, lay = built, built.layout
    r1 = Run(b)
    r1.load(START, *START_POS)
    new = r1.new_game(START, *START_POS)[1][-1]
    r1.write(("rs_room", 0, START, 1), ("rs_x", 0, START_POS[0], 2), ("rs_y", 0, START_POS[1], 2), ("ph_state", 0, 0, 1), ("wp_a", 0, 0xFF, 1))
    r1.add(Step(31))
    r1.write(("collected_flags", 0, 0x05, 1), ("ability_mask", 0, 0x0003, 2), ("wpn_ammo", 0, 0x030201, 3), ("player_health_max", 0, 9, 1), ("wpn_main", 0, 0, 1))      # wpn_main 0: the other Main_Weapon row (task 13A.7: the start is row 1)
    r1.write(("fd_flags", 0, FD_AREA_ENTRY, 1), ("fd_ex", 0, ENTRY[0], 2), ("fd_ey", 0, ENTRY[1], 2))
    area = r1.frames(NEW_GAME)
    recs1 = run_steps(b, r1, ERASED_SLOT)
    last = recs1[-1]
    saved = ram_state(b, recs1[area[-1]])
    assert (saved.rs_room, saved.rs_x, saved.rs_y) == (START, *ENTRY) and saved.flags[0] == 0x05 and saved.max_health == 9 and saved.wpn_main == 0, saved
    saved_ammo_word = recs1[area[-1]]["wpn_ammo"]
    slot = last["sv_slot"].to_bytes(lay.slot_size, "little")
    assert any(slot)
    slot = slot + bytes(8192 - len(slot))
    r2 = Run(b)                                                                         # RESET: a fresh emulator with the PRG-RAM of the first run
    boot, _ = title(r2)
    sel = r2.add(Step(32))
    r2.add(Step(32, pad=PAD_START))                                                    # START on CONTINUE (selected)
    play2 = r2.frames(TO_READY_PLAY)
    recs2 = run_steps(b, r2, slot)
    assert recs2[sel]["fl_rec"] == 1 and recs2[sel]["fl_tsel"] == 0
    e = recs2[play2[-1]]
    v = ram_state(b, e)
    assert e["fl_phase"] == FL_PLAY and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (START, *ENTRY)
    assert dataclasses.replace(v, seq=0) == dataclasses.replace(saved, seq=0)         # Respawn_Location, flags, Abilities, Item_Ammo, maxima, wpn_main
    assert e["lives"] == STARTING_LIVES and e["ph_health"] == e["player_health_max"] == 9
    r3 = Run(b)                                                                         # a NEW GAME with YES in the run after the reset
    title(r3)
    r3.add(Step(32, pad=DOWN))
    r3.frames(8)
    r3.add(Step(32, pad=PAD_START))
    r3.frames(8)
    r3.add(Step(32, pad=DOWN))
    r3.frames(8)
    r3.add(Step(32, pad=PAD_START))
    play3 = r3.frames(TO_READY_PLAY)
    recs3 = run_steps(b, r3, slot)
    e = recs3[play3[-1]]
    assert e["fl_phase"] == FL_PLAY and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == START_STATE and e["lives"] == STARTING_LIVES
    assert e["collected_flags"] == 0 and e["defeated_flags"] == 0 and e["sv_slot"] == 0 and e["ability_mask"] == 0
    fresh = recs1[new]                                                                  # the Starting_State of the first run
    assert all(e[k] == fresh[k] for k in ("wpn_ammo", "player_health_max", "wpn_main")) and e["wpn_ammo"] != saved_ammo_word and e["player_health_max"] != 9 and e["wpn_main"] != 0
