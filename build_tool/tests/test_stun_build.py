"""Spell 4 of task 29.2 (R64, docs/spec-proposals/mage-spell-4-lightning.md): the stun Weapon in the Build_Tool. The Schema (`stuns` 1 to 255 and `stuns_bosses` on a ranged Weapon, damage 0 only with `stuns`,
the projectile motion `burst` with a detonation), the weapon_table bytes (byte 9 the stun frames, bit 0 of byte 10 `stuns_bosses`; a melee row keeps its height and offset), the motion id 2 of the projectile
tables, the -D STUN switch (the --game ROM of a project with a stun Weapon only) and its fixed-code reserve, and the symbols of the mage ROM and of a ROM without a stun Weapon. No emulator
(test_harness/tests/test_mage_lightning.py and test_stun_boss.py run the ROMs). Long tests: none."""
from __future__ import annotations
import io
import shutil
import pytest
import nesbuild.rom as romlib
from nesbuild.build import build_project, stun_in_use
from nesbuild.sprites import MOTIONS
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import decode_weapon_table, emit_weapon_table
from test_enemies import _models
from build_helpers import symbols
MAGE = REPO_ROOT / "games" / "mage"
TEMPLATE = REPO_ROOT / "games" / "template"
def run(project, root, game=True):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=game)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(MAGE, proj)
    return proj
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, (name, old)
    p.write_text(text.replace(old, new, 1))
# ------------------------------------------------------------------------------------------------ the Schema and the Config_Errors (R64.1, R64.6)
def test_the_mage_project_builds_with_the_strike(project, tmp_path):
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
def test_damage_0_is_refused_without_stuns_with_the_old_text(project, tmp_path):
    edit(project, "weapons.yaml", "damage: 0, projectile: lightning, max_projectiles: 1, stuns: 90, stuns_bosses: false", "damage: 0, projectile: lightning, max_projectiles: 1")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/weapons.yaml:" in err and "special_items[lightning_strike].weapon.damage: expected an integer from 1 to 255, found 0" in err, err
@pytest.mark.parametrize("stuns, ok", [("1", True), ("255", True), ("0", False), ("256", False), ("1.5", False)])
def test_stuns_is_checked_at_each_boundary(project, tmp_path, stuns, ok):
    edit(project, "weapons.yaml", "stuns: 90", f"stuns: {stuns}")
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/weapons.yaml" in err and "special_items[lightning_strike].weapon.stuns" in err and "an integer from 1 to 255" in err, err
def test_stuns_on_a_melee_weapon_is_a_config_error(project, tmp_path):
    edit(project, "weapons.yaml", "{kind: ranged, damage: 0, projectile: lightning,", "{kind: melee, melee_hitbox: {width: 16, height: 16, offset_x: 4, offset_y: -6}, damage: 1, projectile: lightning,")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "only when kind is ranged" in err, err
def test_stuns_bosses_without_stuns_is_a_config_error(project, tmp_path):
    edit(project, "weapons.yaml", ", stuns: 90, stuns_bosses: false", ", stuns_bosses: true")
    edit(project, "weapons.yaml", "damage: 0, projectile: lightning", "damage: 1, projectile: lightning")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "special_items[lightning_strike].weapon.stuns_bosses" in err and "no value unless the Weapon has `stuns`" in err, err
def test_a_burst_without_a_detonation_is_a_config_error(project, tmp_path):
    edit(project, "projectiles.yaml", "    detonation: {fuse: 1, radius: 3}\n", "")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "projectiles[lightning].detonation" in err and "a burst projectile only explodes" in err, err
def test_the_radius_of_the_burst_is_the_detonation_radius_1_to_4(project, tmp_path):
    edit(project, "projectiles.yaml", "radius: 3}", "radius: 5}")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "projectiles[lightning].detonation.radius" in err, err
# ------------------------------------------------------------------------------------------------ the tables
def rows():
    raw = emit_weapon_table(_models(MAGE), {})
    return [raw[1 + i * 20: 1 + (i + 1) * 20] for i in range(len(decode_weapon_table(raw)))]
def test_the_strike_row_has_the_stun_frames_in_byte_9_and_no_boss_flag():
    r = rows()
    assert len(r) == 4 and r[3][0] == 0 and r[3][1] == 0, [x.hex() for x in r]     # arcane_missile, frost_bolt, fireball, lightning_strike (file order after the Main_Weapon)
    assert r[3][9] == 90 and r[3][10] == 0 and r[3][19] == 5, r[3].hex()           # 90 frames, no Boss, 5 Mana
    assert [x[9] for x in r[:3]] == [0, 0, 0] and [x[10] for x in r[:3]] == [0, 0, 0]
def test_stuns_bosses_sets_bit_0_of_byte_10():
    models = _models(MAGE)
    weapon = models["weapons.yaml"]["special_items"][-1]["weapon"]
    weapon["stuns_bosses"] = True
    raw = emit_weapon_table(models, {})
    assert raw[1 + 3 * 20 + 10] == 1, raw[1 + 3 * 20: 1 + 4 * 20].hex()
def test_the_burst_motion_is_id_2_in_the_projectile_tables(project, tmp_path):
    assert MOTIONS["burst"] == 2
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    data = tmp_path / "out" / "mage-game" / "data"
    box = (data / "projectile_box_table.bin").read_bytes()
    names = sorted(["arcane_missile", "fireball", "frost_bolt", "lightning"])                      # the order of projectile_table
    i = names.index("lightning")
    row = box[1 + i * 16: 1 + (i + 1) * 16]
    assert row[8] == 2 and row[14] == 1 and row[15] == 3, row.hex()                                # motion burst, fuse 1, radius 3
    assert [box[1 + names.index(n) * 16 + 8] & 0x7F for n in ("arcane_missile", "fireball", "frost_bolt")] == [0, 1, 0]
# ------------------------------------------------------------------------------------------------ the switch and the code
def test_the_switch_reads_main_weapons_temporary_weapons_and_special_items_in_the_game_rom_only():
    class Ctx:
        def __init__(self, game, models):
            self.game, self.models = game, models
    ranged = {"name": "w", "kind": "ranged", "damage": 0, "projectile": "p", "max_projectiles": 1}
    for models in ({"weapons.yaml": {"main_weapons": [dict(ranged, stuns=5)]}},
                   {"weapons.yaml": {"temporary_weapons": [dict(ranged, stuns=5)]}},
                   {"weapons.yaml": {"special_items": [{"name": "s", "weapon": dict(ranged, stuns=5)}]}}):
        assert stun_in_use(Ctx(True, models)) and not stun_in_use(Ctx(False, models)), models
    assert not stun_in_use(Ctx(True, {"weapons.yaml": {"main_weapons": [dict(ranged, damage=1)]}}))
def test_the_mage_rom_links_the_stun_code_and_a_rom_without_a_stun_weapon_does_not(tmp_path):
    code, err = run(MAGE, tmp_path / "mage")
    assert code == 0, err
    syms = symbols(tmp_path / "mage" / "mage-game" / "mage-game.lbl")
    assert {"stun_side", "stun_try", "stun_boss"} <= set(syms)
    code, err = run(TEMPLATE, tmp_path / "template")
    assert code == 0, err
    assert not {"stun_side", "stun_try", "stun_boss"} & set(symbols(tmp_path / "template" / "template-game" / "template-game.lbl"))
def test_only_a_stun_rom_gets_the_extra_fixed_code():
    base = romlib.viewer_plan(16, game=True)
    stun = romlib.viewer_plan(16, game=True, stun=True)
    assert stun.fixed_code_bytes - base.fixed_code_bytes == romlib.STUN_FIXED_EXTRA > 0
# ------------------------------------------------------------------------------------------------ the strike's ring, flash and icon (the user's order, 2026-12)
def test_the_blast_header_names_the_strike_weapon_and_keeps_the_fireball_as_the_blast(tmp_path):
    from nesbuild.weapons import blast_header, strike_weapon
    models = _models(MAGE)
    assert strike_weapon(models) == (3, 48)                                   # weapon_table row 3, half the side of radius 3
    text = blast_header(models)
    assert "#define BLAST_KIND 2\n#define BLAST_HALF 16\n" in text and "#define STRIKE_WEAPON 3\n#define STRIKE_HALF 48\n" in text, text
def test_a_burst_is_never_the_followed_blast_and_a_project_without_a_strike_keeps_its_header():
    from nesbuild.weapons import blast_header
    models = _models(MAGE)
    models["projectiles.yaml"]["projectiles"] = [p for p in models["projectiles.yaml"]["projectiles"] if p["name"] != "fireball"]
    assert blast_header(models).startswith("/* Generated by the Build_Tool (nesbuild/weapons.py blast_header). Do not edit. */\n#define BLAST_KIND 0\n#define BLAST_HALF 0\n")
    assert "STRIKE" not in blast_header(_models(TEMPLATE))
def test_the_mage_rom_links_the_strike_ring_and_its_icon_is_tile_96(tmp_path):
    code, err = run(MAGE, tmp_path / "mage")
    assert code == 0, err
    syms = symbols(tmp_path / "mage" / "mage-game" / "mage-game.lbl")
    assert {"_strike_fx", "_ex_r2"} <= set(syms)
    assert "{weapon: lightning_strike, tile: 96, x: 27}" in (MAGE / "config" / "hud.yaml").read_text()      # the spell bar (2026-12)
    assert "sprite_budget: {bosses: 8, effects: 8}" in (MAGE / "config" / "physics.yaml").read_text()
