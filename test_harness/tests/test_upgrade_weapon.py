"""Task 13A.3 part A: the Item effect `upgrade_main_weapon` (the Engine side: item.c IE_UPGRADE, flow.c START_MAIN_WEAPON).
The ROM is `nesbuild build <copy of games/checkpoint_world> --flow` as in test_flow.py, with the one Item `heart` (the name the Boss reward of the project uses) (upgrade_main_weapon, replacement `wide_blade`, a melee Main_Weapon that the test adds to the project; the
Starting_State's Main_Weapon is the melee `short_blade`, row 1). The state read is `wpn_main`, the weapon_table row of the equipped Main_Weapon (weapon.s `equipped` reads it when no Special_Item and no Temporary_Weapon is selected).
Checks: the Player starts with the Starting_State's Main_Weapon; collecting the Item replaces it; it stays after a death (Room start), a death at a Checkpoint (hub), a Game Over and CONTINUE; a New Game restores the
Starting_State's Main_Weapon; collecting the Item twice changes nothing more; the Temporary_Weapon, the Item_Ammo and the Ability_Mask are not touched by the upgrade.
Long tests: none (about 1,400 probe frames, a few seconds of emulator time)."""
from __future__ import annotations
import io
import shutil
import pytest
import yaml
from harness import load_symbols
from nesbuild.build import build_project
from test_flow import (DEAD, DOWN, FADE, HUB, NEW_GAME, PAD_START, START, START_POS, TO_CHOICE, TO_PLAY, READS as FLOW_READS, Run)
from test_combat_world_probe import emulator
from test_world import Step, play, REPO
PROJECT = REPO / "games" / "checkpoint_world"
READS = [*FLOW_READS, ("wpn_main", 0, 1), ("lives", 0, 1)]
UPGRADE_ITEM = 0
START_ROW, UPGRADED = 1, 2                                  # weapon_table rows (sorted names): pistol 0, short_blade 1 (the Starting_State), wide_blade 2 (the replacement, added below)
WIDE_BLADE = "  - {name: wide_blade, kind: melee, damage: 4, melee_hitbox: {width: 28, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}\n"
class Built:
    def __init__(self, root):
        game = root / "checkpoint_world"
        shutil.copytree(PROJECT, game)
        with (game / "config" / "physics.yaml").open("a") as f:
            f.write("\nready_frames: 60\ngame_over_frames: 70\n")
        weapons = (game / "config" / "weapons.yaml").read_text()
        (game / "config" / "weapons.yaml").write_text(weapons.replace("temporary_weapons:\n", WIDE_BLADE + "temporary_weapons:\n", 1))      # R23.43: the upgrade is wider than the start Main_Weapon (20 pixels)
        (game / "config" / "items.yaml").write_text("items:\n  - name: heart\n    effect: upgrade_main_weapon\n    main_weapon: wide_blade\n    sprite: spark\n")
        out_io, err_io = io.StringIO(), io.StringIO()
        assert build_project(game, root / "build", flow=True, out=out_io, err=err_io) == 0, err_io.getvalue()[-1500:]
        out = root / "build" / "checkpoint_world-flow"
        self.rom, self.sym = out / "checkpoint_world-flow.nes", load_symbols(out / "checkpoint_world-flow.lbl")
        self.text = yaml.safe_load((game / "config" / "text.yaml").read_text())
        hb = next(s for s in yaml.safe_load((game / "config" / "sprites.yaml").read_text())["sprites"] if s["name"] == "hero")["hitbox"]
        self.hitbox = (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
class Scenario(Run):
    def run(self):
        recs, self.result = play(self.b, self.steps, READS, timeout_s=300)
        self.recs = recs
        return recs
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("upgradeworld"))
def value(recs, idx, name):
    return recs[idx][name]
@pytest.fixture(scope="module")
def run(built):
    s, k = Scenario(built), {}
    s.load(START, *START_POS)
    s.write(("wpn_main", 0, 0x77, 1))                                   # a stale value: a New Game sets the Starting_State's Main_Weapon
    s.new_game(START, *START_POS)
    k["start"] = len(s.steps) - 1
    s.write(("wpn_ammo", 0, 4, 1), ("wpn_tmp_type", 0, 1, 1), ("ability_mask", 0, 0x0123, 2))
    k["before"] = len(s.steps) - 1
    s.add(Step(31, [("wp_a", 0, UPGRADE_ITEM, 1)]))
    k["upgraded"] = len(s.steps) - 1
    s.add(Step(31, [("wp_a", 0, UPGRADE_ITEM, 1)]))
    k["twice"] = len(s.steps) - 1
    k["death"] = s.die(TO_PLAY)                                          # the Room start, no Checkpoint: 3 -> 2 lives
    k["after_death"] = k["death"][-1]
    s.load(HUB, 120, 152)
    k["hub"] = s.die(TO_PLAY)                                            # the Checkpoint of the hub: 2 -> 1
    k["after_hub"] = k["hub"][-1]
    k["over"] = s.die(TO_CHOICE)                                         # 1 -> 0: Game Over, the choice with CONTINUE selected
    s.press(PAD_START)
    k["cont"] = s.frames(TO_PLAY)
    k["after_cont"] = k["cont"][-1]
    s.die(TO_PLAY)                                                       # a death after the Continue
    k["after_cont_death"] = len(s.steps) - 1
    s.die(TO_PLAY)
    s.die(TO_CHOICE)
    s.frames(10)
    s.press(DOWN)
    s.add(Step(32, pad=PAD_START))                                       # END: the title
    s.frames(30)
    k["new"] = s.new_game(START, *START_POS)
    k["new_end"] = len(s.steps) - 1
    return k, s.run(), s
@emulator
def test_the_player_starts_with_the_starting_states_main_weapon(run):
    k, recs, _s = run
    assert value(recs, k["start"], "wpn_main") == START_ROW
@emulator
def test_collecting_the_upgrade_item_replaces_the_main_weapon_and_touches_nothing_else(run):
    k, recs, _s = run
    assert value(recs, k["before"], "wpn_main") == START_ROW
    assert value(recs, k["upgraded"], "wpn_main") == UPGRADED
    for name in ("wpn_ammo", "wpn_tmp_type", "ability_mask", "player_health_max"):
        assert value(recs, k["upgraded"], name) == value(recs, k["before"], name), name
@emulator
def test_collecting_it_again_changes_nothing(run):
    k, recs, _s = run
    assert value(recs, k["twice"], "wpn_main") == UPGRADED
@emulator
def test_the_upgrade_survives_a_death_a_checkpoint_respawn_and_a_game_over_continue(run):
    k, recs, _s = run
    assert value(recs, k["after_death"], "lives") == 2 and value(recs, k["after_death"], "wpn_main") == UPGRADED
    assert value(recs, k["after_hub"], "lives") == 1 and value(recs, k["after_hub"], "wpn_main") == UPGRADED
    assert value(recs, k["over"][-1], "lives") == 0 and value(recs, k["over"][-1], "wpn_main") == UPGRADED
    assert value(recs, k["after_cont"], "lives") == 3 and value(recs, k["after_cont"], "wpn_main") == UPGRADED      # CONTINUE: the starting lives, the Main_Weapon from RAM
    assert value(recs, k["after_cont_death"], "wpn_main") == UPGRADED
@emulator
def test_a_new_game_restores_the_starting_states_main_weapon(run):
    k, recs, _s = run
    assert value(recs, k["new_end"], "wpn_main") == START_ROW
