"""Task 28.10 part B1: the budget fixture games/mage_budget (`nesbuild build games/mage_budget --game`): every task-28 feature in one game ROM (Mana with eight spells and the mana_bar, the Levitate Ability,
an unlit Room, four Studies with a Desk each, `saves: true`, a Horizontal and a Vertical scrolling Room with one Patrol and one Sine_Flyer each), built so that its RAM, its banks and its worst-case frames can be measured.
Checks: the generator writes the project byte for byte, the build has no Config_Errors, two builds are byte-identical and match the pin, the RAM and bank limits, and the compile flags (-D MANA, -D STUDIES,
-D LEVITATE; the unlit Room has no define and no Engine code: a Build_Tool matter, so -D ENV is off). No emulator. Long tests: none."""
from __future__ import annotations
import io
import re
import subprocess
import sys
import pytest
import nesbuild.rom as romlib
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import sha, segment_sizes
PROJECT = REPO_ROOT / "games" / "mage_budget"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_mage_budget.py"
MAGE_BUDGET_SHA256_PREFIX = "39eed871"       # 2026-12 (task 31.8, popup.c: the open draws a whole Tile row a frame: the Engine change forces a new pin); before: 5ba442f9 2026-12 (oam_build.s span, -D ARENA: one walk of the Sprite list for x and y with biased compares, the lag frame of the mage Boss card closing: the Engine change forces a new pin); before: 7a9bed32 task 31.7 (enemy_a.s patrol_wall, -D PATROL_TURN: a Patrol with an asymmetric hitbox keeps its mirrored box flush with the wall at a turn: the Engine change forces a new pin); before: b7897689 task 31.3 (the Levitate_Charge in physics.s, flow.c, save.c: the Engine change forces a new pin); before: 4d7e7731 task 29.4: the gate patch of stream.s moved to code bank 6 with -D STUDIES (the mage game with the Boss filled bank 7): the Engine change forces a new pin; before: cff60ec6 2026-12 (task 29.3): popup.c, a Message_Popup in a Non_Scrolling Room writes 32 cells and 8 Attribute_Table bytes, not 33 and 9 (the extra cell and byte went into the other nametable and were never restored): the Engine change forces a new pin; before: 0f0670b9; task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: af93af03; 2026-12: task 30 (12-row Rooms; the generator now trims), the game-ROM Engine changes of the mage work; before: 11e62e68 task 28.10 part B1: the first pin of the game ROM of games/mage_budget
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_budget_fixture")
    mp = pytest.MonkeyPatch()
    flags: list[dict] = []
    real = romlib.compile_all
    def spy(*a, **kw):
        flags.append(kw)
        return real(*a, **kw)
    mp.setattr(romlib, "compile_all", spy)
    outs = []
    try:
        for name in ("a", "b"):
            out, err = io.StringIO(), io.StringIO()
            assert build_project(PROJECT, root / name, game=True, out=out, err=err) == 0, err.getvalue()
            assert "Config_Error" not in err.getvalue() and "error" not in err.getvalue().lower(), err.getvalue()
            outs.append(out.getvalue())
    finally:
        mp.undo()
    return root / "a" / "mage_budget-game", root / "b" / "mage_budget-game", outs[0], flags[0]
def test_make_mage_budget_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
def test_the_rom_is_the_same_in_two_builds_and_matches_the_pin(built):
    a, b, _, _ = built
    assert sha(a / "mage_budget-game.nes") == sha(b / "mage_budget-game.nes")
    assert sha(a / "mage_budget-game.nes").startswith(MAGE_BUDGET_SHA256_PREFIX)
def test_the_ram_leaves_16_bytes_and_zero_page_leaves_2(built):
    report = built[2]
    ram = re.search(r"Linker free RAM \$0300-\$077F \(bytes\)\s+(\d+) /", report)
    zp = re.search(r"Linker free zero page \(bytes\)\s+(\d+) /", report)
    assert ram and int(ram.group(1)) >= 16, ram and ram.group(0)
    assert zp and int(zp.group(1)) >= 2, zp and zp.group(0)
    s = segment_sizes(built[0] / "mage_budget-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= 1152 - 16
def test_no_prg_bank_is_more_than_98_percent_full(built):
    banks = re.findall(r"PRG bank (\d+)(?: \([^)]*\))?: (\d+) used, (\d+) free", built[2])
    assert len(banks) == 16
    for n, used, free in banks:
        assert int(used) <= 0.98 * (int(used) + int(free)), (n, used, free)
def test_the_rom_is_built_with_mana_studies_and_levitate_and_the_unlit_room_has_its_dim_twins(built):
    flags = built[3]
    assert flags.get("mana") and flags.get("studies") and flags.get("levitate") and flags.get("game"), flags
    assert not flags.get("env"), flags                      # unlit has no define (environment.has_environments); its twins are in the Room data
    assert "dim twins of the Metatiles of unlit Rooms" in built[2]
def test_the_rooms_and_the_features_are_in_the_report_and_the_symbols(built):
    report = built[2]
    for room in ("study_a", "study_b", "study_c", "study_d", "field", "cellar", "hub", "climb"):
        assert f"  {room}:" in report
    assert "Levitate (physics.s)" in report and "Mana (weapon.s, hud_a.s)" in report
    lbl = (built[0] / "mage_budget-game.lbl").read_text()
    for sym in ("_desk_use", "_ph_lev_ok", "_wpn_mana", "_save_write"):
        assert f"._{sym.lstrip('_')}\n" in lbl, sym
