"""Task 29.3: the two study rooms of games/mage in the game ROM (R59; the Desk and the Teleport_Menu of task 28.9, the Doors of R11; the room palette set of R10.32).
lua/mage_studies.lua plays a copy of games/mage that starts in the hub at the Door (x 24, y 136) through the real Doors and Doorways:
  hub Door -> study_castle (Room 4, the Castle) -> Save at its Desk (x 128, y 136) -> back to the hub -> west Doorway -> hall -> the hall's Door -> cave -> the cave's Door (cave is Room 5) -> study_fire (Room 6, the Fire Area) -> Save at its Desk
  -> TELEPORT to the castle desk and back -> power cycle and CONTINUE.
The tests check:
  - each study belongs to its Area (castle study: Castle, fire study: Fire): the Door into it and out of it is a Fade_Transition with no Area_Intro and no music request, and the Player stands at the
    study's Door; the PPU palettes in the study are the set study_wood (R10.32), and back in the hub they are the Castle's again;
  - a Save at a Desk writes a Save_Record with the Saved flag of that study (the flags are bits 1 and 2: bit 0 is the Defeated_Flag of the pyromancer since task 29.4), the Respawn_Location is the Desk, and the two Desks are the only saves:
    walking through the two Areas' Doors and Doorways wrote no Save_Record before the first Desk (the Sequence_Counter is 0 there);
  - the TELEPORT list shows the visited studies in the order of `studies`; a teleport between the two studies is a Fade_Transition with the destination Area's Area_Intro (R59.4 as amended), no save, and asks for the music (the Area changes:
    Castle and Fire), lands on the chosen Desk in the study palettes and leaves Health, Mana, Item_Ammo, the Respawn_Location and the Save_Record as they were;
  - after the power cycle and CONTINUE the Player stands at the last Desk, in the study palettes, and the list still shows both studies;
  - the Desk menu leaves the other nametable as it was (the stale palette 3 block of the cave's black load, 2026-12);
  - nothing lags.
Long tests: none (about 1 minute for the one scenario run)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
pytestmark = pytest.mark.emulator
FP_INTRO = 2
FADE_MASK = (1 << 1) | (1 << 4) | (1 << 5)                      # FP_OUT, FP_LOAD, FP_IN: a Fade_Transition without the Area_Intro
FD_MUSIC, FD_INTRO, FD_CHECK = 2, 1, 4
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_studies")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "hub", 24, 136)
    assert build_project(project, root / "build", game=True) == 0
    return root / "build" / "mage-game"
def constants(built):
    gen = built / "generated"
    c = {k: int(v) for k, v in re.findall(r"#define (\w+)\s+(-?\d+)", (gen / "config_generated.h").read_text())}
    c.update({k: int(v) for k, v in re.findall(r"#define (SAVE_\w+)\s+(\d+)", (gen / "save_record.h").read_text())})
    return c
@pytest.fixture(scope="module")
def run(built):
    c = constants(built)
    prelude = (f"SLOT_SIZE = {c['SAVE_SLOT_SIZE']}\nTEXT_SAVE, TEXT_TELEPORT, TEXT_FIRST = {c['STUDY_TEXT_SAVE']}, {c['STUDY_TEXT_TELEPORT']}, {c['STUDY_TEXT_FIRST']}\nMAX_FRAMES = 30000\n")
    script = prelude + (HARNESS_DIR / "lua" / "mage_studies.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    out = dict(result.info)
    out["first"] = c["STUDY_TEXT_FIRST"]
    out["save_text"] = c["STUDY_TEXT_SAVE"]
    out["slot_size"] = c["SAVE_SLOT_SIZE"]
    out["record_size"] = c["SAVE_RECORD_SIZE"]
    out["off_flags"] = c["SAVE_OFF_FLAGS"]
    return out
def seq(slot_hex, run):
    """The highest Sequence_Counter of the two Save_Records of a Save_Slot dump."""
    raw = bytes.fromhex(slot_hex)
    n = run["record_size"]
    return max(int.from_bytes(raw[k * n:k * n + 2], "little") for k in range(2))
def ints(text):
    return [int(v) for v in re.split(r"[,|]", text) if v != ""]
# ------------------------------------------------------------------------------------------------ the Doors
STUDY_WOOD = "0f071727" "0f17161a" "0f172128"          # $3F00 to $3F0B: background palettes 0 to 2 of the set study_wood (areas.yaml room_palettes)
CASTLE_BG = "0f1c3120" "0f0c1c3c" "0f0c2738"           # the Castle's background palettes
def test_the_hub_door_leads_into_the_castle_study_with_no_area_intro(run):
    assert run["start_pos"] == "2,24,136"
    room, x, y, area = ints(run["in_castle"])
    assert (room, x, y, area) == (4, 32, 136, 0)                          # study_castle, at its Door; still the Castle
    phases = int(run["in_castle_phases"])
    assert phases == FADE_MASK and not phases & (1 << FP_INTRO)
    assert int(run["in_castle_flags"]) & (FD_INTRO | FD_MUSIC) == 0
def test_the_castle_study_shows_the_study_palettes_and_the_hub_its_own_again(run):
    assert run["pal_castle_study"] == STUDY_WOOD
    assert run["pal_hub"] == CASTLE_BG
def test_the_castle_study_door_leads_back_to_the_hub_with_no_area_intro(run):
    room, x, y, area = ints(run["out_castle"])
    assert (room, x, y, area) == (2, 24, 136, 0)
    assert int(run["out_castle_phases"]) == FADE_MASK
def test_the_cave_door_leads_into_the_fire_study(run):
    assert ints(run["in_cave"])[0] == 5 and ints(run["in_cave"])[3] == 1       # the cave of the Fire Area (Room 5 since the castle study joined the Castle), reached through the hall's Door
    room, x, y, area = ints(run["in_fire"])
    assert (room, x, y, area) == (6, 208, 136, 1)                         # study_fire, still the Fire Area
    assert int(run["in_fire_phases"]) == FADE_MASK
    assert run["pal_fire_study"] == STUDY_WOOD
# ------------------------------------------------------------------------------------------------ the Desks save
def test_no_save_happens_before_the_first_desk(run):
    assert seq(run["slot_before"], run) == 0                      # the Doors, the Doorways and the Area entries of both Areas wrote no Save_Record
def test_the_castle_desk_saves_with_its_flag_and_the_desk_as_respawn_location(run):
    room, x, y = ints(run["castle_desk_pos"])
    assert room == 4 and 120 <= x <= 136 and y == 136 and run["menu_text"] == str(run["save_text"])           # standing within 8 pixels of the Desk opens the menu (on SAVE: pop_text id STUDY_TEXT_SAVE, 4 before the msg.slide string of 2026-12 made it 5)
    assert seq(run["castle_save_slot"], run) == 1 and int(run["castle_save_flags"]) == 2
    assert run["castle_save_rs"] == "4,128,136"
    assert run["list_castle_only"] == str(run["first"])               # only the castle study is listed
def test_the_fire_desk_saves_a_second_record_with_both_flags(run):
    room, x, y = ints(run["fire_desk_pos"])
    assert room == 6 and 120 <= x <= 136 and y == 136
    assert seq(run["fire_save_slot"], run) == 2 and int(run["fire_save_flags"]) == 6
    assert run["fire_save_rs"] == "6,128,136"
    assert run["list_both"] == f"{run['first']},{run['first'] + 1}"    # in the order of `studies`: CASTLE STUDY, FIRE STUDY
# ------------------------------------------------------------------------------------------------ the teleport
@pytest.mark.parametrize("key,target", (("tele_to_castle", "4,128,136,0"), ("tele_to_fire", "6,128,136,1")))
def test_a_teleport_between_the_studies_shows_the_area_intro_asks_for_the_music_and_does_not_save(run, key, target):
    """R59.4 (amended in task 29.3): Castle to Fire and back is an Area change: the destination Area's Area_Intro (CASTLE, FIRE CAVE) and its music."""
    mu, sv, frames, phases, flags, tf, busy = ints(run[key])
    assert phases == FADE_MASK | (1 << FP_INTRO)
    assert flags & FD_CHECK == 0 and flags == FD_MUSIC | FD_INTRO
    assert mu == 3 and sv == 0 and tf == 2                              # MU_STOP, MU_JINGLE and MU_AREA
    assert run["pal_" + key] == STUDY_WOOD
    assert 240 <= frames <= 260, frames                                # measured 250: the fade of 70 and the Area_Intro of 180
    assert run[key + "_ok"] == "1"
    assert run["after_tele1" if key == "tele_to_castle" else "after_tele2"].split("|")[0] == target
def test_a_teleport_leaves_health_mana_ammo_the_respawn_location_and_the_save_record(run):
    before = run["before_tele1"].split("|")
    after = run["after_tele1"].split("|")
    assert after[1] == before[0] and after[2] == before[1] and after[3] == before[2]       # state line, Respawn_Location, Save_Slot
# ------------------------------------------------------------------------------------------------ the reload
def test_after_the_power_cycle_the_player_stands_at_the_last_desk_and_both_studies_are_listed(run):
    pos, rs, flags = run["cont_pos"].split("|")
    assert pos == "6,128,136" and rs == "6,128,136" and int(flags) == 6
    assert run["pal_continue"] == STUDY_WOOD
    assert run["cont_list"] == f"{run['first']},{run['first'] + 1}"
def test_the_desk_menu_leaves_the_other_nametable_as_it_was(run):
    """Regression (2026-12): the Message_Popup of a Non_Scrolling Room wrote a 33rd cell and a 9th Attribute_Table byte (palette 3) into the other nametable and never restored them, so the cave showed a
    block of bricks in the HUD colours during its black load after the fire study's Desk was used. Now the band is 32 cells and 8 bytes there: $2400 to $27FF is unchanged by the menu."""
    assert run["nt1_same"] == "1"
def test_nothing_lags(run):
    assert int(run["lag"]) == 0
