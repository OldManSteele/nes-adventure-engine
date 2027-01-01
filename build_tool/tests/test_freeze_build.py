"""Task 29.2 part B: freezing in the Build_Tool (R60 criteria 1, 7 and 8, design 5.26): the Schema (`freezes` on a ranged Weapon, `freeze: {seconds 1 to 60, frozen_palette 0 to 3}` on an Enemy) and its
Config_Errors, the flag byte of the weapon row (byte 8 of a ranged row), the 2-byte rows of `enemy_freeze_table`, the -D FREEZE switch (only the --game ROM of a project that uses freezing; a copy of
games/mage without it has no `frz_try` symbol and no freeze table), two equal builds, and the RAM. Every project test runs on a copy of games/mage (the frost_bolt Special_Item with `freezes: true`, the
Enemies walker and fireball with `freeze:`), edited as the test needs. The fixtures games/freeze_world and games/fireball_world were removed (2026-12) because games/mage covers the feature, so the ROM pins of the
fixtures and the test of the fixture generator were deleted with them. No emulator (test_harness/tests/test_mage_fireball.py and test_mage_freeze_goblin.py run the ROM). Long tests: none."""
from __future__ import annotations
import io
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.enemies import emit_enemy_freeze_table, freeze_in_use
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import KIND_MELEE, decode_weapon_table, emit_weapon_table
from test_enemies import _models
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols

PROJECT = REPO_ROOT / "games" / "mage"
FREEZE = "freeze: {seconds: 10, frozen_palette: 3}"
MELEE = "  - {name: short_blade, kind: melee, damage: 3, melee_hitbox: {width: 20, height: 16, offset_x: 8, offset_y: 4}, startup_frames: 2, active_frames: 6, recovery_frames: 8}\n"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    return proj
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, (name, old)
    p.write_text(text.replace(old, new, 1))
def strip_enemy_freeze(proj):                                                          # every freeze entry (2026-12: the gnome, the book, the goblin and the fireball)
    p = proj / "config" / "enemies.yaml"
    text = p.read_text()
    assert f", {FREEZE}}}" in text and f"    {FREEZE}\n" in text
    p.write_text(text.replace(f", {FREEZE}}}", "}").replace(f"    {FREEZE}\n", ""))
def strip_weapon_freeze(proj):
    edit(proj, "weapons.yaml", ", freezes: true", "")
def add_melee(proj):
    edit(proj, "weapons.yaml", "main_weapons:\n", "main_weapons:\n" + MELEE)
    edit(proj, "hud.yaml", "weapon_icons:\n", "weapon_icons:\n  - {weapon: short_blade, tile: 10, x: 11}\n")
# ------------------------------------------------------------------------------------------------ the Schema and the Config_Errors (R60.1, R60.7)
@pytest.mark.parametrize("freeze, ok", [
    ("{seconds: 1}", True), ("{seconds: 60}", True), ("{seconds: 0}", False), ("{seconds: 61}", False), ("{seconds: 2.5}", False),
    ("{frozen_palette: 0}", True), ("{frozen_palette: 3}", True), ("{frozen_palette: -1}", False), ("{frozen_palette: 4}", False),
    ("{}", True), ("{seconds: 60, frozen_palette: 3}", True), ("{duration: 5}", False),
])
def test_the_freeze_entry_is_checked_at_each_boundary(project, tmp_path, freeze, ok):
    edit(project, "enemies.yaml", f"    {FREEZE}\n", f"    freeze: {freeze}\n")
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/enemies.yaml" in err and "enemies[fireball].freeze" in err, err
def test_a_value_out_of_range_names_the_file_the_field_and_the_range(project, tmp_path):
    edit(project, "enemies.yaml", f"    {FREEZE}\n", "    freeze: {seconds: 61, frozen_palette: 4}\n")
    code, err = run(project, tmp_path / "out")
    assert code != 0, err
    assert "config/enemies.yaml:" in err and "enemies[fireball].freeze.seconds: expected an integer from 1 to 60, found 61" in err, err
    assert "enemies[fireball].freeze.frozen_palette: expected an integer from 0 to 3, found 4" in err, err
def test_freezes_on_a_melee_weapon_is_a_config_error(project, tmp_path):
    add_melee(project)
    edit(project, "weapons.yaml", "{name: short_blade, kind: melee,", "{name: short_blade, kind: melee, freezes: true,")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/weapons.yaml:" in err and "main_weapons[short_blade].freezes" in err and "only when kind is ranged" in err, err
def test_freezes_must_be_a_boolean_and_false_is_the_default(project, tmp_path):
    edit(project, "weapons.yaml", "freezes: true", "freezes: 1")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "special_items[frost_bolt].weapon.freezes" in err, err
    edit(project, "weapons.yaml", "freezes: 1", "freezes: false")
    strip_enemy_freeze(project)
    code, err = run(project, tmp_path / "out2")
    assert code == 0, err
# ------------------------------------------------------------------------------------------------ the tables
def test_a_ranged_row_has_the_freezes_flag_in_byte_8_and_a_melee_row_keeps_its_width(project):
    add_melee(project)
    models = _models(project)
    raw = emit_weapon_table(models, {})
    assert len(decode_weapon_table(raw)) == 5
    size = 20
    row = lambda i: raw[1 + i * size: 1 + (i + 1) * size]
    # the main weapons by sorted name (arcane_missile, short_blade), then the Special_Items (frost_bolt, fireball, lightning_strike)
    assert [row(i)[0] for i in range(5)] == [0, KIND_MELEE, 0, 0, 0]
    assert [row(i)[8] for i in range(5)] == [0, 20, 1, 0, 0]
def test_the_freeze_table_has_two_bytes_an_enemy(project):
    models = _models(project)
    table = emit_enemy_freeze_table(models)
    # book, fireball, goblin and walker (sorted names, 2026-12): 600 frames = $0258, freezable, palette 3 ($80 | $40 | 3 << 4 | 2); then the two lifts of R65 (not freezable: 0, 0)
    assert table == bytes([0x58, 0xF2] * 4 + [0, 0] * 2), table.hex()
def test_the_freeze_table_covers_every_second_count_and_palette():
    for seconds in (1, 10, 60):
        for palette in (None, 0, 1, 2, 3):
            f = {"seconds": seconds}
            if palette is not None:
                f["frozen_palette"] = palette
            models = {"enemies.yaml": {"enemies": [{"name": "a", "freeze": f}]}}
            lo, hi = emit_enemy_freeze_table(models)
            assert (lo | (hi & 15) << 8) == seconds * 60 and hi & 0x80
            assert (hi & 0x40 != 0) == (palette is not None) and (hi >> 4) & 3 == (palette or 0)
# ------------------------------------------------------------------------------------------------ -D FREEZE (R60.8)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "mage-game", root / "b" / "mage-game", outs[0]
def test_the_rom_is_the_same_in_two_builds(built):
    a, b, _ = built
    assert sha(a / "mage-game.nes") == sha(b / "mage-game.nes")
def test_the_ram_fits_and_the_freeze_code_is_linked(built):
    s = segment_sizes(built[0] / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "mage-game.lbl")
    assert "frz_try" in syms and "_enemy_freeze_table" in syms and "_enemy_frz_lo" in syms
def test_a_project_that_does_not_freeze_links_no_freeze_code(project, tmp_path, built):
    strip_weapon_freeze(project)
    strip_enemy_freeze(project)
    code, err = run(project, tmp_path / "plain")
    assert code == 0, err
    d = tmp_path / "plain" / "mage-game"
    syms = symbols(d / "mage-game.lbl")
    assert not {"frz_try", "_enemy_freeze_table", "_enemy_frz_lo", "_enemy_frz_hi"} & set(syms)
    assert "fireball_update" in syms                                                   # -D FIREBALL is independent
    assert (d / "mage-game.nes").read_bytes() != (built[0] / "mage-game.nes").read_bytes()
def test_either_a_freezing_weapon_or_a_freezable_enemy_turns_the_code_on(project, tmp_path):
    strip_weapon_freeze(project)                                                       # only the Enemies have a freeze entry
    code, err = run(project, tmp_path / "enemy_only")
    assert code == 0, err
    assert "frz_try" in symbols(tmp_path / "enemy_only" / "mage-game" / "mage-game.lbl")
    edit(project, "weapons.yaml", "max_projectiles: 2, fire_sound: player_frost_fire", "max_projectiles: 2, freezes: true, fire_sound: player_frost_fire")
    strip_enemy_freeze(project)                                                        # only the frost bolt freezes
    code, err = run(project, tmp_path / "weapon_only")
    assert code == 0, err
    assert "frz_try" in symbols(tmp_path / "weapon_only" / "mage-game" / "mage-game.lbl")
def test_the_switch_reads_main_weapons_temporary_weapons_special_items_and_enemies_in_the_game_rom_only():
    from nesbuild.build import freeze_in_use as switch
    class Ctx:
        def __init__(self, game, models):
            self.game, self.models = game, models
    ranged = {"name": "w", "kind": "ranged", "damage": 1, "projectile": "p", "max_projectiles": 1}
    assert not freeze_in_use({}) and not freeze_in_use({"weapons.yaml": {"main_weapons": [ranged]}})
    for models in ({"weapons.yaml": {"main_weapons": [dict(ranged, freezes=True)]}},
                   {"weapons.yaml": {"temporary_weapons": [dict(ranged, freezes=True)]}},
                   {"weapons.yaml": {"special_items": [{"name": "s", "weapon": dict(ranged, freezes=True)}]}},
                   {"enemies.yaml": {"enemies": [{"name": "e", "freeze": {}}]}}):
        assert freeze_in_use(models) and switch(Ctx(True, models)) and not switch(Ctx(False, models)), models
    assert not freeze_in_use({"weapons.yaml": {"main_weapons": [dict(ranged, freezes=False)]}})
