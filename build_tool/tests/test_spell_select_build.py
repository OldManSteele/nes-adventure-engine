"""Task 28.7: eight Special_Items (spells) in the Build_Tool and the Engine (R23.1 as amended by D5, R56.8, R23.16; build_tool/nesbuild/mana.py, engine/schema/weapons.schema.yaml).
Covers the limit (8 spells build in a game with a `mana` entry; 7 and 8 without one are one exact Config_Error; 9 are the Schema's error), the RAM of the Item_Ammo bytes (8 with -D MANA, 6 without it),
the Save_Record layout with 8 Special_Items, the weapon_table and hud_wicons rows of a copy of games/mage with five more spells (nine weapons, nine icons) and two equal builds.
The fixture games/spell_world was removed 2026-12 because games/mage covers the spell selection; the tests use copies of games/mage (and games/template for a project without a `mana` entry).
No emulator (test_harness/tests/test_mage_start.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import WEAPON_ROW
from test_sprites import build as build_sprites_of
from build_helpers import sha, symbols
PROJECT = REPO_ROOT / "games" / "mage"      # 4 weapons: the arcane_missile and 3 spells, with a `mana` entry
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    return proj
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]
FREE_IDS = [7, 8, 9, 11, 12, 13]      # the Ability ids games/mage does not use
def add_spells(proj, count):
    """Give the copy of games/mage `count` more spells (spell_4, spell_5, ...), each with its Ability, its Mana cost and its icon in the spell bar."""
    c = proj / "config"
    abil = "".join(f"  - {{name: Extra{i}, id: {FREE_IDS[i - 4]}, effect: weapon_unlock, message: msg.frost_bolt}}\n" for i in range(4, 4 + count))
    (c / "abilities.yaml").write_text((c / "abilities.yaml").read_text() + abil)
    spells = "".join(f"  - name: spell_{i}\n    ability: Extra{i}\n    action: weapon\n    weapon: {{kind: ranged, damage: {i}, projectile: frost_bolt, max_projectiles: 2}}\n    pool: mana\n    cost: {i}\n"
                     for i in range(4, 4 + count))
    (c / "weapons.yaml").write_text((c / "weapons.yaml").read_text() + spells)
    icons = "".join(f"  - {{weapon: spell_{i}, tile: {30 + 6 * (i - 4)}, x: {2 * i - 7}}}\n" for i in range(4, 4 + count))
    (c / "hud.yaml").write_text((c / "hud.yaml").read_text() + icons)
def without_mana(proj):
    """The copy with no `mana` entry: no pool, cost or mana_bar (the spells are plain Special_Items)."""
    c = proj / "config"
    (c / "game.yaml").write_text("\n".join(ln for ln in (c / "game.yaml").read_text().splitlines() if not ln.startswith("mana:")) + "\n")
    (c / "weapons.yaml").write_text("\n".join(ln for ln in (c / "weapons.yaml").read_text().splitlines() if not re.match(r"\s+(pool|cost):", ln)) + "\n")
    (c / "hud.yaml").write_text("\n".join(ln for ln in (c / "hud.yaml").read_text().splitlines() if "mana_bar" not in ln) + "\n")
def test_eight_spells_and_a_mana_entry_build(project, tmp_path):
    add_spells(project, 5)
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
def test_eight_special_items_without_a_mana_entry_are_one_exact_config_error(project, tmp_path):
    add_spells(project, 5)
    without_mana(project)
    got = errors(project, tmp_path)
    assert len(got) == 1, got
    assert re.fullmatch(r"config/weapons\.yaml:\d+: special_items\[spell_7\]: expected at most 6 Special_Items \(7 and 8 need a `mana` entry in config/game\.yaml, task 28\.7\), "
                        r"found 8 Special_Items and no mana entry", got[0]), got
    assert "spell_7" in (project / "config" / "weapons.yaml").read_text().splitlines()[int(got[0].split(":")[1]) - 1]       # the line of the 7th Special_Item
def test_six_special_items_without_a_mana_entry_build(project, tmp_path):
    add_spells(project, 3)
    without_mana(project)
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
def test_a_ninth_special_item_is_the_schema_error(project, tmp_path):
    add_spells(project, 6)
    got = errors(project, tmp_path)
    assert got and "special_items" in got[0] and "8" in got[0], got
def test_the_item_ammo_array_has_8_bytes_with_mana_and_6_without(tmp_path):
    for game, want in (("mage", 8), ("template", 6)):
        out = tmp_path / game
        assert build_project(REPO_ROOT / "games" / game, out, out=io.StringIO(), err=io.StringIO(), game=True) == 0
        sym = symbols(out / f"{game}-game" / f"{game}-game.lbl")
        assert sym["_wpn_since_shot"] - sym["_wpn_ammo"] == want, game          # the next variable of weapon.s follows the array
def test_the_save_record_has_8_ammo_and_8_maximum_bytes(project, tmp_path):
    add_spells(project, 5)
    assert build_project(project, tmp_path / "out", out=io.StringIO(), err=io.StringIO(), game=True) == 0
    h = (tmp_path / "out" / "mage-game" / "generated" / "save_record.h").read_text()
    assert re.search(r"#define SAVE_SPECIAL_COUNT\s+8\b", h)
def test_the_weapon_table_has_nine_rows_and_the_hud_a_distinct_icon_for_each(project):
    add_spells(project, 5)
    sb, errs, ctx = build_sprites_of(project)
    assert not errs.errors
    assert sb.weapon_table[0] == 9 and len(sb.weapon_table) == 1 + 9 * WEAPON_ROW
    from nesbuild import hud as hudlib
    icons = hudlib.weapon_icon_table(ctx.models)
    assert len(icons) == 9 and len(set(icons)) == 9 and 0xFF not in icons
def test_two_builds_are_the_same_bytes(project, tmp_path):
    for n in ("one", "two"):
        assert build_project(project, tmp_path / n, out=io.StringIO(), err=io.StringIO(), game=True) == 0
    assert sha(tmp_path / "one" / "mage-game" / "mage-game.nes") == sha(tmp_path / "two" / "mage-game" / "mage-game.nes")
