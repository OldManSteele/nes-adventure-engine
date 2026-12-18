"""Task 13A.5 part A: the title menu NEW GAME and CONTINUE (R51.1, R51.5, R51.19 to R51.22, R52.2, R52.6, R52.7; design 5.21, 5.9). The Engine code is engine/src/flow_menu.c (code bank 7, with save.c) and
the title step of engine/src/flow.c; the menu rows are the generated flow_menu.s (data bank 1). The ROM is test_flow.py's (`nesbuild build <copy of games/checkpoint_world> --flow`).
Every run gives the PRG-RAM it starts with (run_rom save_ram): an erased slot, or a slot with one Save_Record written by the reference build_tool/nesbuild/save.py write_record.
Checks: no record gives the title text and PRESS START (no menu), Up and Down change nothing and START is a New Game at the Starting_State; with a record the menu is CONTINUE (row 18, selected, the cursor)
over NEW GAME (row 19), Up and Down move the cursor; CONTINUE restores the saved state (Flag_Bitfield, Ability_Mask, Item_Ammo, maximum Health, Main_Weapon) and does the Direct_Load of the saved
Respawn_Location with the starting lives, full Health, no Temporary_Weapon and no Area_Intro; the Save_Slot is not written; after that a Game Over CONTINUE keeps the RAM state (not the record).
Task 13A.5 part C: START on NEW GAME with a record asks "ERASE SAVED GAME" with YES over NO (NO selected, fl_mode FM_CONFIRM, Engine texts of codegen.py); the idle Story_Scroll does not begin while it is shown
(900 idle frames later it is still there, NO selected); NO, and START on the default, return to the menu with NEW GAME selected and the Save_Slot untouched (byte for byte, at every frame before YES); YES erases both records
and begins a New Game at the Starting_State, and the title after END offers NEW GAME only; without a record START begins at once; START on CONTINUE is as before (record_run).
Long tests: none (three runs of about 700 to 2200 probe frames)."""
from __future__ import annotations
import pytest
from nesbuild import save
from nesbuild.build import BuildContext, stage_load
from test_combat_world_probe import emulator
from test_fade import nametables
from test_flow import (Built, Run, READS, START, START_POS, HUB, HUB_CP, FADE, STARTING_LIVES, FL_PLAY, FL_FADE, FM_TITLE, FM_CHOICE, FP_INTRO, UP, DOWN, PAD_START, TO_CHOICE,
                       ERASED_SLOT, START_STATE, check_picture, row_of)
from test_world import Step, play
SLOT = 0x6000
CURSOR = 30                                             # the font Tile of ">" (codegen.FLOW_CURSOR_TILE)
WPN_NONE = 0xFF
TO_READY_PLAY = 60 + 1 + 17 + FADE + 6                  # START on the title to the first PLAY frames (test_flow: READY + 1 + 17 + FADE + 6)
NEW_GAME_LABEL = "NEW GAME"
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("savetitle")
    b = Built(root)
    ctx = BuildContext(project=(root / "checkpoint_world").resolve(), out_dir=root)
    stage_load(ctx)
    b.layout = save.layout_of(ctx.models, ctx.rooms)
    b.maxima = tuple(save.special_ammo_maxima(ctx.models))
    b.sym = {**b.sym, "sv_slot": SLOT}
    return b
def saved_values(b):
    """The state of the record: some Collected_Flags and a Defeated_Flag, Ability bits, Item_Ammo below the maxima, maximum Health 9, the other Main_Weapon (row 0), the Checkpoint of hub."""
    s, c = b.layout.sizes, b.layout.collected_bytes
    flags = bytes([0x05] + [0] * (c - 1)) + bytes([0x01] + [0] * (s["flags"] - c - 1))
    abilities = bytes([0x03] + [0] * (s["abilities"] - 1))
    ammo = tuple(min(2 + i, m) for i, m in enumerate(b.maxima))[:s["ammo"]]
    return save.SaveValues(0, flags, abilities, ammo, 9, b.maxima, 0, HUB, *HUB_CP)      # wpn_main 0 (task 13A.7: the start is row 1, so a restored 0 is told apart from a New Game)
def slot_with_record(b):
    image = save.write_record(b.layout, bytes(b.layout.slot_size), saved_values(b))
    return image + bytes(8192 - len(image))
def menu_rows(b):
    t = b.text
    col = (32 - max(len(t["continue"]), len(NEW_GAME_LABEL))) // 2
    def item(text, on):
        r = bytearray(32)
        for i, ch in enumerate(text):
            r[col + i] = ord(ch) - 32
        if on:
            r[col - 2] = CURSOR
        return bytes(r)
    return {"cont": (item(t["continue"], False), item(t["continue"], True)), "new": (item(NEW_GAME_LABEL, False), item(NEW_GAME_LABEL, True))}
def reads(b):
    return [*READS, ("fl_rec", 0, 1), ("fl_tsel", 0, 1), ("fl_yes", 0, 1), ("wpn_main", 0, 1), ("sv_slot", 0, b.layout.slot_size)]
def junk(s):
    """RAM values that neither the Starting_State nor the record has: CONTINUE must replace them."""
    return s.write(("lives", 0, 1, 1), ("ph_health", 0, 1, 1), ("player_health_max", 0, 3, 1), *[("collected_flags", i, 0xAA, 1) for i in range(32)], ("defeated_flags", 0, 0xAA, 4),
                   ("ability_mask", 0, 0xF0F0, 2), ("wpn_ammo", 0, 0x111111111111, 6), ("wpn_tmp_type", 0, 0, 1))
def title(s):
    s.load(START, *START_POS)
    junk(s)
    s.write(("wp_a", 0, 0xFE, 1))
    boot = s.add(Step(31))                                                                  # the title as after power on (flow_title)
    return boot, s.frames(FADE + 10, snap_at=FADE + 8)
def press_and_show(s, pad):
    """One press, then 8 frames for the calls 0 to 4 to redraw rows 16 to 19, a snapshot after the last."""
    s.add(Step(32, pad=pad))
    return s.frames(8, snap_at=8)
def run_steps(b, s, slot):
    recs, s.result = play(b, s.steps, reads(b), timeout_s=300, save_ram=slot)
    return recs
# ------------------------------------------------------------------------------------------------ no record
@pytest.fixture(scope="module")
def empty_run(built):
    s, k = Run(built), {}
    k["boot"], k["title"] = title(s)
    k["snap_title"] = s.snaps
    k["up"] = press_and_show(s, UP)
    k["snap_up"] = s.snaps
    k["down"] = press_and_show(s, DOWN)
    k["snap_down"] = s.snaps
    k["start"] = s.add(Step(32, pad=PAD_START))
    k["play"] = s.frames(TO_READY_PLAY)
    recs = run_steps(built, s, ERASED_SLOT)
    return k, recs, s
@emulator
def test_without_a_record_the_title_shows_new_game_only_with_press_start(built, empty_run):
    k, recs, s = empty_run
    t = recs[k["title"][-1]]
    assert recs[k["boot"]]["wp_result"] == 0 and t["fl_mode"] == FM_TITLE and t["fl_rec"] == 0 and t["fl_tsel"] == 1      # NEW GAME only, selected
    want = {17: row_of(built.text["title"]), 19: row_of("PRESS START")}
    for snap in (k["snap_title"], k["snap_up"], k["snap_down"]):                           # Up and Down change nothing: there is no menu
        nt, _ = nametables(s.result, snap)
        check_picture(nt, want)
    assert all(recs[i]["fl_tsel"] == 1 for i in [*k["up"], *k["down"]])
@emulator
def test_without_a_record_start_begins_a_new_game_at_the_starting_state(built, empty_run):
    k, recs, s = empty_run
    e = recs[k["play"][-1]]
    assert e["fl_phase"] == FL_PLAY and e["lives"] == STARTING_LIVES and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == START_STATE
    assert e["collected_flags"] == 0 and e["defeated_flags"] == 0 and e["sv_slot"] == 0                          # the Starting_State; nothing written to the Save_Slot
# ------------------------------------------------------------------------------------------------ with a record
@pytest.fixture(scope="module")
def record_run(built):
    s, k = Run(built), {}
    k["boot"], k["title"] = title(s)
    k["snap_title"] = s.snaps
    k["down"] = press_and_show(s, DOWN)
    k["snap_down"] = s.snaps
    k["up"] = press_and_show(s, UP)
    k["snap_up"] = s.snaps
    k["start"] = s.add(Step(32, pad=PAD_START))                                             # START on CONTINUE
    k["play"] = s.frames(TO_READY_PLAY)
    # then a Game Over and its CONTINUE: the RAM state stays (one flag changed after the load), the record is not read
    s.write(("collected_flags", 0, 0x07, 1), ("lives", 0, 1, 1))
    k["changed"] = len(s.steps) - 1
    s.write(("ph_state", 0, 6, 1), ("ph_health", 0, 0, 1))
    k["over"] = s.frames(TO_CHOICE)
    k["cont_press"] = s.add(Step(32, pad=PAD_START))
    k["cont"] = s.frames(17 + FADE + 6 + 60 + 1)
    recs = run_steps(built, s, slot_with_record(built))
    return k, recs, s
@emulator
def test_with_a_record_continue_is_first_and_selected(built, record_run):
    k, recs, s = record_run
    t = recs[k["title"][-1]]
    assert t["fl_mode"] == FM_TITLE and t["fl_rec"] == 1 and t["fl_tsel"] == 0
    m = menu_rows(built)
    nt, _ = nametables(s.result, k["snap_title"])
    check_picture(nt, {17: row_of(built.text["title"]), 18: m["cont"][1], 19: m["new"][0]})       # CONTINUE (cursor) over NEW GAME, inside the Title_Safe_Area; no PRESS START
@emulator
def test_with_a_record_up_and_down_move_the_selection(built, record_run):
    k, recs, s = record_run
    m = menu_rows(built)
    assert recs[k["down"][-1]]["fl_tsel"] == 1 and recs[k["up"][-1]]["fl_tsel"] == 0
    nt, _ = nametables(s.result, k["snap_down"])
    check_picture(nt, {17: row_of(built.text["title"]), 18: m["cont"][0], 19: m["new"][1]})
    nt, _ = nametables(s.result, k["snap_up"])
    check_picture(nt, {17: row_of(built.text["title"]), 18: m["cont"][1], 19: m["new"][0]})
@emulator
def test_continue_restores_the_saved_state_and_respawn_location_with_starting_lives_and_full_health(built, record_run):
    k, recs, s = record_run
    v, lay = saved_values(built), built.layout
    c = lay.collected_bytes
    e = recs[k["play"][-1]]
    assert e["fl_phase"] == FL_PLAY and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (HUB, *HUB_CP) and (e["rs_room"], e["rs_x"], e["rs_y"]) == (HUB, *HUB_CP)
    assert e["lives"] == STARTING_LIVES and e["player_health_max"] == v.max_health and e["ph_health"] == v.max_health and e["wpn_tmp_type"] == WPN_NONE
    assert e["collected_flags"].to_bytes(32, "little")[:c] == v.flags[:c] and e["defeated_flags"].to_bytes(4, "little")[:len(v.flags) - c] == v.flags[c:]
    assert e["ability_mask"].to_bytes(2, "little")[:len(v.abilities)] == v.abilities and tuple(e["wpn_ammo"].to_bytes(6, "little")[:len(v.ammo)]) == v.ammo
    assert e["wpn_main"] == v.wpn_main
    assert all(recs[i]["fd_phase"] != FP_INTRO for i in [k["start"], *k["play"]])                # no Area_Intro (R51.16)
    assert e["sv_slot"].to_bytes(lay.slot_size, "little") == slot_with_record(built)[:lay.slot_size]      # CONTINUE writes nothing
@emulator
def test_after_a_title_continue_the_game_over_continue_keeps_the_ram_state(built, record_run):
    k, recs, s = record_run
    lay = built.layout
    assert recs[k["over"][-1]]["fl_mode"] == FM_CHOICE and recs[k["over"][-1]]["fl_sel"] == 0
    e = recs[k["cont"][-1]]
    assert e["fl_phase"] == FL_PLAY and e["lives"] == STARTING_LIVES and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == (HUB, *HUB_CP)
    assert e["collected_flags"] & 0xFF == 0x07                                                     # the RAM state of the death, not the record's 0x05 (R51.22)
    assert e["sv_slot"].to_bytes(lay.slot_size, "little") == slot_with_record(built)[:lay.slot_size]

# ------------------------------------------------------------------------------------------------ task 13A.5 part C: the erase confirmation
FM_CONFIRM = 5
ASK_TEXT, YES_TEXT, NO_TEXT = "ERASE SAVED GAME", "YES", "NO"
IDLE_FRAMES = 900                                       # CFG_TITLE_IDLE_FRAMES, the default of physics.yaml
def ask_rows(yes):
    """Rows 17 to 19 of the confirmation: the question centred, YES and NO under each other with the cursor on the answer `yes` (1) or NO (0)."""
    col = (32 - len(YES_TEXT)) // 2
    def item(text, on):
        r = bytearray(32)
        for i, ch in enumerate(text):
            r[col + i] = ord(ch) - 32
        if on:
            r[col - 2] = CURSOR
        return bytes(r)
    return {17: row_of(ASK_TEXT), 18: item(YES_TEXT, yes == 1), 19: item(NO_TEXT, yes == 0)}
@pytest.fixture(scope="module")
def ask_run(built):
    s, k = Run(built), {}
    reads_before = len(s.steps)
    k["boot"], k["title"] = title(s)
    s.add(Step(32, pad=DOWN))                                                               # NEW GAME
    s.frames(8)
    s.add(Step(32, pad=PAD_START))                                                          # START on NEW GAME: the question
    k["ask"] = s.frames(8, snap_at=8)
    k["snap_ask"] = s.snaps
    k["idle"] = s.frames(IDLE_FRAMES + 60)                                                  # more than the idle time: no Story_Scroll
    k["down"] = press_and_show(s, DOWN)                                                     # YES
    k["snap_yes"] = s.snaps
    k["up"] = press_and_show(s, UP)                                                         # NO again
    k["start_no"] = s.add(Step(32, pad=PAD_START))                                          # START: NO
    k["menu"] = s.frames(8, snap_at=8)
    k["snap_menu"] = s.snaps
    s.add(Step(32, pad=PAD_START))                                                          # START on NEW GAME again: the question again, NO selected
    k["ask2"] = s.frames(8)
    k["before_yes"] = len(s.steps) - 1
    s.add(Step(32, pad=DOWN))                                                               # YES
    s.frames(8)
    k["start_yes"] = s.add(Step(32, pad=PAD_START))                                         # START: YES
    k["play"] = s.frames(TO_READY_PLAY)
    s.write(("ph_state", 0, 6, 1), ("ph_health", 0, 0, 1), ("lives", 0, 1, 1))              # Game Over, END, the title again
    s.frames(TO_CHOICE)
    s.press(DOWN)
    s.press(PAD_START)
    k["title2"] = s.frames(FADE + 20, snap_at=FADE + 18)
    k["snap_title2"] = s.snaps
    recs = run_steps(built, s, slot_with_record(built))
    return k, recs, s
@emulator
def test_new_game_with_a_record_asks_with_no_selected_and_no_story_scroll(built, ask_run):
    k, recs, s = ask_run
    e = recs[k["ask"][-1]]
    assert e["fl_mode"] == FM_CONFIRM and e["fl_yes"] == 0 and e["fl_tsel"] == 1
    nt, _ = nametables(s.result, k["snap_ask"])
    check_picture(nt, ask_rows(0))
    assert all(recs[i]["fl_mode"] == FM_CONFIRM for i in k["idle"]) and recs[k["idle"][-1]]["fl_yes"] == 0                    # 960 frames: no Story_Scroll
    assert recs[k["down"][-1]]["fl_yes"] == 1 and recs[k["up"][-1]]["fl_yes"] == 0
    nt, _ = nametables(s.result, k["snap_yes"])
    check_picture(nt, ask_rows(1))
@emulator
def test_no_returns_to_the_menu_with_new_game_selected_and_the_record_untouched(built, ask_run):
    k, recs, s = ask_run
    m = menu_rows(built)
    e = recs[k["menu"][-1]]
    assert e["fl_mode"] == FM_TITLE and e["fl_rec"] == 1 and e["fl_tsel"] == 1
    nt, _ = nametables(s.result, k["snap_menu"])
    check_picture(nt, {17: row_of(built.text["title"]), 18: m["cont"][0], 19: m["new"][1]})
    want = slot_with_record(built)[:built.layout.slot_size]
    assert all(recs[i]["sv_slot"].to_bytes(built.layout.slot_size, "little") == want for i in range(k["boot"], k["before_yes"] + 1))      # nothing written before YES
    assert recs[k["ask2"][-1]]["fl_mode"] == FM_CONFIRM and recs[k["ask2"][-1]]["fl_yes"] == 0                                    # the second question opens on NO
@emulator
def test_yes_erases_the_record_and_begins_a_new_game_and_the_title_then_offers_new_game_only(built, ask_run):
    k, recs, s = ask_run
    e = recs[k["play"][-1]]
    assert e["fl_phase"] == FL_PLAY and e["lives"] == STARTING_LIVES and (e["rl_index"], e[("ph_x", 1)], e[("ph_y", 1)]) == START_STATE
    assert e["collected_flags"] == 0 and e["defeated_flags"] == 0 and e["sv_slot"] == 0                                           # both records gone
    t = recs[k["title2"][-1]]
    assert t["fl_mode"] == FM_TITLE and t["fl_rec"] == 0 and t["fl_tsel"] == 1
    nt, _ = nametables(s.result, k["snap_title2"])
    check_picture(nt, {17: row_of(built.text["title"]), 19: row_of("PRESS START")})
@pytest.fixture(scope="module")
def default_run(built):
    s, k = Run(built), {}
    k["boot"], k["title"] = title(s)
    s.add(Step(32, pad=DOWN))
    s.frames(8)
    s.add(Step(32, pad=PAD_START))
    s.frames(8)
    k["start"] = s.add(Step(32, pad=PAD_START))                                             # START on the default (NO)
    k["menu"] = s.frames(10)
    recs = run_steps(built, s, slot_with_record(built))
    return k, recs, s
@emulator
def test_start_on_the_default_answer_keeps_the_record(built, default_run):
    k, recs, s = default_run
    e = recs[k["menu"][-1]]
    assert e["fl_mode"] == FM_TITLE and e["fl_rec"] == 1 and e["fl_tsel"] == 1 and e["fl_phase"] == FL_FADE
    assert e["sv_slot"].to_bytes(built.layout.slot_size, "little") == slot_with_record(built)[:built.layout.slot_size]
