"""Task 28.7: the spell select and the weapon icons with eight spells (R56.8, R23.9, R23.16, D4, D5; games/spell_world, `nesbuild build games/spell_world --game`; lua/spell_select.lua).
The fixture has the Main_Weapon arcane_blast (melee) and eight spells in this file order: firebolt, frost_nova, thunder, gale, stone_spike, shadow_bolt, holy_light, meteor (positions 1 to 8 of wpn_sel), each
with its own Ability and its own 2 x 2 icon in the HUD (hud.yaml weapon_icons). One run in the real game loop (title, START, SELECT presses, a save, a power cycle, CONTINUE):
  a   all eight Abilities held: nine SELECT presses give 1 to 8 and then 0 (arcane blast), the icon Tiles in the HUD rows are those of the weapon at each stop
  sw  a SELECT during a Swing is ignored
  b   Frost and Stone taken away from the Ability_Mask: the cycle skips frost_nova and stone_spike; c: Frost given back, the next press stops on frost_nova again
  d   meteor (the 8th spell) is cast (10 Mana), the Save_Record is written; after the power cycle and CONTINUE the Main_Weapon is equipped with its icon, the Mana and the Ability_Mask are as saved
      (Stone is still away) and the cycle again skips stone_spike (R56.8, D4)
Long tests: none (about 1 minute: one build, one run)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "spell_world"
pytestmark = pytest.mark.emulator
ICON_X, ICON_Y = 1, 2
BIT_FROST, BIT_STONE = "0,16", "1,1"                       # Ability ids 4 (byte 0, bit 4) and 8 (byte 1, bit 0)
NAMES = ["arcane_blast", "firebolt", "frost_nova", "thunder", "gale", "stone_spike", "shadow_bolt", "holy_light", "meteor"]      # by wpn_sel
def icons():
    rows = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())["weapon_icons"]
    by_name = {r["weapon"]: r["tile"] for r in rows}
    return [(t, t + 1, t + 16, t + 17) for t in (by_name[n] for n in NAMES)]
ICON = icons()
def tiles(text):
    return tuple(int(v) for v in text.split(","))
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("spell_select")
    assert build_project(PROJECT, root / "build", game=True) == 0
    return root / "build" / "spell_world-game"
@pytest.fixture(scope="module")
def run(built):
    slot = int(re.search(r"#define SAVE_SLOT_SIZE\s+(\d+)", (built / "generated" / "save_record.h").read_text()).group(1))
    prelude = (f"SLOT_SIZE = {slot}\nBAR_X, BAR_Y, BAR_W = 16, 3, 10\nICON_X, ICON_Y = {ICON_X}, {ICON_Y}\nBIT_FROST, BIT_STONE = '{BIT_FROST}', '{BIT_STONE}'\nMAX_FRAMES = 6000\n")
    script = prelude + (HARNESS_DIR / "lua" / "spell_select.lua").read_text()
    result = run_rom(built / "spell_world-game.nes", load_symbols(built / "spell_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info)
def stops(run, labels):
    return [(int(run[f"{k}_sel"]), tiles(run[f"{k}_icon"])) for k in labels]
def want(positions):
    return [(p, ICON[p]) for p in positions]
def test_the_game_starts_with_arcane_blast_equipped_and_its_icon(run):
    assert int(run["sel0"]) == 0 and int(run["main0"]) == 0
    assert tiles(run["icon0"]) == ICON[0]
    assert (int(run["mana0"]), int(run["max0"])) == (30, 50)
def test_select_steps_through_eight_spells_in_file_order_and_back_to_arcane_blast(run):
    assert stops(run, [f"a{i}" for i in range(1, 10)]) == want([1, 2, 3, 4, 5, 6, 7, 8, 0])
def test_every_weapon_has_its_own_icon(run):
    assert len(set(ICON)) == 9
def test_a_select_during_a_swing_is_ignored(run):
    assert int(run["sw_phase"]) != 0, "the Swing had not started"
    assert int(run["sw_sel"]) == 0
    assert int(run["sw_after_phase"]) == 0
def test_select_skips_a_spell_whose_ability_is_not_held(run):
    assert run["mask_b"] != run["mask0"]
    assert stops(run, [f"b{i}" for i in range(1, 8)]) == want([1, 3, 4, 6, 7, 8, 0])
def test_an_ability_given_back_puts_its_spell_in_the_cycle_again(run):
    assert stops(run, ["c1", "c2"]) == want([1, 2])
    assert stops(run, ["d3", "d4", "d5", "d6", "d7"]) == want([3, 4, 6, 7, 8])
def test_the_eighth_spell_casts_and_spends_its_cost(run):
    assert (int(run["pre_mana"]), int(run["cast_mana"]), int(run["cast_sel"])) == (30, 20, 8)
def test_continue_equips_arcane_blast_and_keeps_the_mana_and_the_abilities(run):
    assert int(run["cont_sel"]) == 0 and int(run["cont_main"]) == 0                  # R56.8, D4: the selection is not saved
    assert tiles(run["cont_icon"]) == ICON[0]
    assert int(run["cont_mana"]) == 20
    assert run["cont_mask"] == run["mask_save"]
    assert run["ammo_cont"] == run["ammo_pre"] == "030405060708090a"                    # all eight Item_Ammo bytes (here the costs, 3 to 10) are in the record
    assert "030405060708090a" in run["slot"]
def test_the_cycle_after_continue_still_skips_the_ability_that_is_away(run):
    assert stops(run, [f"e{i}" for i in range(1, 7)]) == want([1, 2, 3, 4, 6, 7])
def test_no_lag_frame(run):
    assert int(run["lag"]) == 0
