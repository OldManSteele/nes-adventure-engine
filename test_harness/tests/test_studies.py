"""Task 28.9: the Desk and the Teleport_Menu in the game ROM of games/study_world (R59.1 to R59.5; design 5.25, 5.9; decisions D12 to D16 of docs/spec-proposals/mage-game-engine-features.md).
lua/study_world.lua (MODE 'main') walks the real Doorways of the four Studies (study_a to study_d, Rooms 0 to 3, a Desk at x 128, y 136 in each) and uses the Desks in the real game loop (the title, the Room load and
the fades included). The tests check:
  - an Up press away from a Desk, or in the air at one, opens nothing; at a Desk the Player is frozen while the menu shows (its position does not move although RIGHT is held) and B closes it with no write;
  - SAVE (A on the first menu text) writes a Save_Record (the Sequence_Counter rises, the Saved flag of the Study is in it, Health and Mana are full in it and in RAM, the Respawn_Location is the Desk), directly,
    whatever the Save_Point keys say (study_world has every Save_Point off);
  - the TELEPORT list holds only the Studies with a Saved flag, in the order of `studies` (c was visited before a, the list is a, c), Up/Down (and Left/Right) cycle and wrap, B goes back, A with no Study visited
    stays in the menu;
  - a teleport lands on the Desk of the chosen Study by a Fade_Transition (fade-out, load, fade-in, never the Area_Intro, never FD_CHECK), asks for the music only when the Area changes, and leaves Health, Mana,
    Item_Ammo, the Temporary_Weapon, the Respawn_Location and the Save_Record as they were;
  - after the power cycle and CONTINUE the flags are back, the Player stands at the Desk of the last Save, and the list shows the same Studies;
  - nothing lags (since 2026-12 not even the first frame of a boot).
Long tests: none (about 1 minute for the one scenario run)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "study_world"
pytestmark = pytest.mark.emulator
FP_OUT, FP_INTRO, FP_LOAD, FP_IN = 1, 2, 4, 5
FADE_MASK = (1 << FP_OUT) | (1 << FP_LOAD) | (1 << FP_IN)          # the phases of a Fade_Transition without the Area_Intro
FD_INTRO, FD_MUSIC, FD_CHECK = 1, 2, 4
def build(tmp_path_factory, name="study_world"):
    root = tmp_path_factory.mktemp(name)
    assert build_project(PROJECT, root / "build", game=True) == 0
    return root / "build" / "study_world-game"
def constants(built):
    gen = built / "generated"
    c = {k: int(v) for k, v in re.findall(r"#define (\w+)\s+(-?\d+)", (gen / "config_generated.h").read_text())}
    c.update({k: int(v) for k, v in re.findall(r"#define (SAVE_\w+)\s+(\d+)", (gen / "save_record.h").read_text())})
    return c
def run(built, mode, plan=(), frames=30000, timeout_s=280):
    c = constants(built)
    prelude = (f"MODE = '{mode}'\nSLOT_SIZE = {c['SAVE_SLOT_SIZE']}\nTEXT_SAVE, TEXT_TELEPORT, TEXT_FIRST = {c['STUDY_TEXT_SAVE']}, {c['STUDY_TEXT_TELEPORT']}, {c['STUDY_TEXT_FIRST']}\n"
               f"PLAN = {{{','.join(map(str, plan))}}}\nMAX_FRAMES = {frames}\n")
    script = prelude + (HARNESS_DIR / "lua" / "study_world.lua").read_text()
    result = run_rom(built / "study_world-game.nes", load_symbols(built / "study_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=timeout_s, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info)
def records(built, slot_hex):
    """The two Save_Records of a Save_Slot dump as dicts (seq, flags, health max, mana, mana max, rs_room, rs_x, rs_y), newest first."""
    c = constants(built)
    raw = bytes.fromhex(slot_hex)
    n = c["SAVE_RECORD_SIZE"]
    out = []
    for k in range(2):
        r = raw[k * n:(k + 1) * n]
        out.append({"seq": int.from_bytes(r[:2], "little"), "flags": r[c["SAVE_OFF_FLAGS"]], "max_health": r[c["SAVE_OFF_MAX_HEALTH"]], "mana": r[c["SAVE_OFF_MANA"]],
                    "mana_max": r[c["SAVE_OFF_MANA_MAX"]], "rs": (r[c["SAVE_OFF_RS_ROOM"]], int.from_bytes(r[c["SAVE_OFF_RS_X"]:c["SAVE_OFF_RS_X"] + 2], "little"),
                                                                    int.from_bytes(r[c["SAVE_OFF_RS_Y"]:c["SAVE_OFF_RS_Y"] + 2], "little")), "ammo": tuple(r[c["SAVE_OFF_AMMO"]:c["SAVE_OFF_AMMO"] + 3])})
    return sorted(out, key=lambda r: -r["seq"])
def ints(text):
    return [int(v) for v in re.split(r"[,|]", text) if v != ""]
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build(tmp_path_factory)
@pytest.fixture(scope="module")
def main_run(built):
    return run(built, "main")
# ------------------------------------------------------------------------------------------------ R59.2: the Desk
def test_up_away_from_a_desk_and_in_the_air_opens_nothing(main_run):
    assert main_run["away_pos"] == "0,64,136" and main_run["away_busy"] == "0" and main_run["away_state"] == "0"
    assert main_run["air_state"] == "1" and main_run["air_busy"] == "0"           # airborne at the Desk: no menu
def test_up_at_a_desk_freezes_the_player_and_shows_the_save_text(main_run):
    assert main_run["open_text"] == "4" and main_run["open_state"] == "7"          # STUDY_TEXT_SAVE, PH_ST_FROZEN
    assert int(main_run["open_frozen_at"]) <= 4
def test_the_player_does_not_move_while_the_menu_shows(main_run):
    assert main_run["freeze_x"] == "124,124,136,136"                                # 40 frames with RIGHT held: x and y never change
def test_the_cursor_moves_between_save_and_teleport_and_b_closes_with_no_write(main_run):
    assert (main_run["down_text"], main_run["up_text"]) == ("5", "4")
    assert main_run["empty_a_text"] == "5" and main_run["empty_a_busy"] == "1" and main_run["empty_a_frames"] == "0"      # TELEPORT with no Study visited: nothing happens, the menu stays
    assert main_run["cancel_state"] == "0" and main_run["cancel_busy"] == "0" and main_run["cancel_pos"] == main_run["freeze_pre"] == main_run["after_cancel_pos"]
    assert main_run["cancel_slot_same"] == "1" and main_run["cancel_flags"] == "0"
def _font(word):
    """The Tiles of `word` in the HUD bank font (character code minus 32)."""
    return bytes(ord(c) - 32 for c in word)
def test_a_cursor_move_replaces_the_text_rows_and_leaves_no_duplicate(main_run):
    """Regression: the redraw drew one Tile row too low, so both texts showed at once. Each word is in the nametables exactly once in both states, and the two states differ in the 2 text rows only."""
    save, tele = bytes.fromhex(main_run["nt_save"])[:2048], bytes.fromhex(main_run["nt_tele"])[:2048]      # $2800 mirrors $2000
    for nt in (save, tele):
        assert nt.count(_font("SAVE")) == 1 and nt.count(_font("TELEPORT")) == 1
    rows = {i // 32 for i in range(len(save)) if save[i] != tele[i]}
    assert len(rows) == 2 and max(rows) - min(rows) == 2, sorted(rows)               # band rows 2 and 4
# ------------------------------------------------------------------------------------------------ R59.3: SAVE
def test_save_writes_the_record_with_the_flag_full_health_and_mana_and_the_desk(main_run, built):
    before = ints(main_run["c_before"])
    after = ints(main_run["c_after"])
    assert before[:2] == [20, 10] and after[:2] == [50, 50]                          # Health and Mana refilled (from 20 and 10)
    assert after[2:6] == before[2:6] and after[6] == 4                              # Item_Ammo and the Temporary_Weapon untouched, the Saved flag of study_c (bit 2)
    assert records(built, main_run["c_slot_before"])[0]["seq"] == 0
    rec = records(built, main_run["c_slot"])[0]
    assert rec["seq"] == 1 and rec["flags"] == 4
    assert (rec["mana"], rec["mana_max"], rec["max_health"]) == (50, 50, 50)
    assert rec["rs"] == (2, 128, 136) and main_run["c_rs"] == "2,128,136"
    assert rec["ammo"] == (7, 5, 3)
def test_a_second_save_raises_the_counter_and_keeps_the_first_flag(main_run, built):
    first, second = records(built, main_run["a_slot"])
    assert (first["seq"], first["flags"], first["rs"]) == (2, 5, (0, 128, 136))
    assert (second["seq"], second["flags"], second["rs"]) == (1, 4, (2, 128, 136))
    assert ints(main_run["a_after"])[:2] == [50, 50]
# ------------------------------------------------------------------------------------------------ R59.2, R59.6: the list
def test_the_list_holds_only_the_visited_studies_in_the_order_of_studies_and_wraps(main_run):
    assert main_run["list_c_only"] == "8" and main_run["back_text"] == "5" and main_run["save_text"] == "4"      # only c (text 6 + 2); B goes back to TELEPORT; Up to SAVE
    assert main_run["cycle"] == "6,8,6,8,6,8"         # a, then Right: c, Right: a (wrap), Left: c (wrap), Down: a, Up: c   (c was visited first, the order is that of `studies`)
# ------------------------------------------------------------------------------------------------ R59.4: the teleport
@pytest.mark.parametrize("key,area_changes", (("tele1", False), ("tele2", True), ("tele3", True)))
def test_a_teleport_is_a_fade_with_the_area_intro_and_the_music_only_on_an_area_change(main_run, key, area_changes):
    """R59.4 (amended in task 29.3): the destination Area's Area_Intro and music when the Area changes, a plain fade otherwise."""
    mu, sv, frames, phases, flags, tf, busy = ints(main_run[key])
    assert phases == (FADE_MASK | (1 << FP_INTRO) if area_changes else FADE_MASK)  # fade out, (the Area_Intro), load, fade in
    assert flags & FD_CHECK == 0 and flags == ((FD_MUSIC | FD_INTRO) if area_changes else 0)
    assert mu == (3 if area_changes else 0)                                          # MU_STOP, MU_JINGLE (the Area_Intro) and MU_AREA
    assert sv == 0 and tf == 2                                                       # no save request; the fade ran under transition_frame (TF_M_FADE)
    assert (240 <= frames <= 260) if area_changes else (60 <= frames <= 80), frames     # measured 250 (the Area_Intro adds 180) and 70
def test_a_teleport_lands_on_the_desk_of_the_chosen_study(main_run):
    assert main_run["tele1_target"] == "6"
    assert main_run["after_tele1"].split("|")[2] == "0,128,136"                     # a to a: the same Study still fades
    assert main_run["tele2_ok"] == "1" and main_run["after_tele2"].split("|")[2] == "2,128,136" and main_run["tele2_area"] == "1"
    assert main_run["after_tele3"] == "0,128,136"
def test_a_teleport_leaves_health_mana_ammo_the_respawn_location_and_the_save_record(main_run):
    for key in ("after_tele1", "after_tele2"):
        before = main_run["before_tele1"].split("|")
        after = main_run[key].split("|")
        assert after[0] == before[0] and after[1] == before[1] and after[3] == before[3], key       # state line, Respawn_Location, Save_Slot
# ------------------------------------------------------------------------------------------------ R59.3, R59.5: the reload
def test_the_flags_come_back_after_the_power_cycle_and_continue(main_run):
    assert main_run["title_rec_1"] == "1"
    state, rs, pos = main_run["cont_state"].split("|")
    assert ints(state)[-1] == 5 and ints(state)[:2] == [50, 50]
    assert rs == "0,128,136" and pos == "0,128,136"
    assert main_run["cont_list"] == "6,8"
# ------------------------------------------------------------------------------------------------ cost
def test_nothing_lags_and_the_figures_stay_in_their_budgets(main_run):
    assert int(main_run["lag"]) == 0                          # no lag frame: the boot load hands over with one wait_frame (2026-12; before, the first frame of each boot lagged)
    assert int(main_run["open_frames"]) <= 70 and int(main_run["down_frames"]) <= 16 and int(main_run["cancel_close_frames"]) <= 30
    assert max(ints(main_run["away_cost"])) < 1200            # cycles of desk_use on an Up press away from a Desk (one of 4 Studies is in this Room)
