"""Task 29.2 part B: freezing in the Build_Tool (R60 criteria 1, 7 and 8, design 5.26): the Schema (`freezes` on a ranged Weapon, `freeze: {seconds 1 to 60, frozen_palette 0 to 3}` on an Enemy) and its
Config_Errors, the flag byte of the weapon row (byte 8 of a ranged row), the 2-byte rows of `enemy_freeze_table`, the -D FREEZE switch (only the --game ROM of a project that uses freezing; a copy of the
fixture without it has no `frz_try` symbol and no freeze table, and games/fireball_world keeps its pinned bytes), two equal builds with a pin of the fixture ROM, the RAM, and the generator of
games/freeze_world. No emulator (test_harness/tests/test_freeze.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.enemies import emit_enemy_freeze_table, freeze_in_use
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import KIND_MELEE, decode_weapon_table, emit_weapon_table
from test_enemies import _models
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols

PROJECT = REPO_ROOT / "games" / "freeze_world"
FIREBALL_WORLD = REPO_ROOT / "games" / "fireball_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_freeze_world.py"
FREEZE_WORLD_GAME_SHA256_PREFIX = "93c5f2e4"       # task 29.2 part C: the game ROM of games/freeze_world; part B pinned 784d6897, part C moved it (the frozen boxes of the Player's collision: physics.s, freeze_a.s in bank 7, the ledge of the fixture)
FIREBALL_WORLD_GAME_SHA256_PREFIX = "4dec3870"       # task 29.2 part A: the game ROM of games/fireball_world, unchanged by part B
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "freeze_world"
    shutil.copytree(PROJECT, proj)
    return proj
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, (name, old)
    p.write_text(text.replace(old, new, 1))
# ------------------------------------------------------------------------------------------------ the Schema and the Config_Errors (R60.1, R60.7)
@pytest.mark.parametrize("freeze, ok", [
    ("{seconds: 1}", True), ("{seconds: 60}", True), ("{seconds: 0}", False), ("{seconds: 61}", False), ("{seconds: 2.5}", False),
    ("{frozen_palette: 0}", True), ("{frozen_palette: 3}", True), ("{frozen_palette: -1}", False), ("{frozen_palette: 4}", False),
    ("{}", True), ("{seconds: 60, frozen_palette: 3}", True), ("{duration: 5}", False),
])
def test_the_freeze_entry_is_checked_at_each_boundary(project, tmp_path, freeze, ok):
    edit(project, "enemies.yaml", "freeze: {seconds: 2, frozen_palette: 2}", f"freeze: {freeze}")
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/enemies.yaml" in err and "enemies[fireball].freeze" in err, err
def test_a_value_out_of_range_names_the_file_the_field_and_the_range(project, tmp_path):
    edit(project, "enemies.yaml", "seconds: 2, frozen_palette: 2", "seconds: 61, frozen_palette: 4")
    code, err = run(project, tmp_path / "out")
    assert code != 0, err
    assert "config/enemies.yaml:" in err and "enemies[fireball].freeze.seconds: expected an integer from 1 to 60, found 61" in err, err
    assert "enemies[fireball].freeze.frozen_palette: expected an integer from 0 to 3, found 4" in err, err
def test_freezes_on_a_melee_weapon_is_a_config_error(project, tmp_path):
    edit(project, "weapons.yaml", "{name: short_blade, kind: melee,", "{name: short_blade, kind: melee, freezes: true,")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "config/weapons.yaml:" in err and "main_weapons[short_blade].freezes" in err and "only when kind is ranged" in err, err
def test_freezes_must_be_a_boolean_and_false_is_the_default(project, tmp_path):
    edit(project, "weapons.yaml", "freezes: true", "freezes: 1")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "main_weapons[frost_gun].freezes" in err, err
    edit(project, "weapons.yaml", "freezes: 1", "freezes: false")
    edit(project, "enemies.yaml", "    freeze: {seconds: 2, frozen_palette: 2}\n", "")
    edit(project, "enemies.yaml", "    freeze: {}\n", "")
    code, err = run(project, tmp_path / "out2")
    assert code == 0, err
# ------------------------------------------------------------------------------------------------ the tables
def test_a_ranged_row_has_the_freezes_flag_in_byte_8_and_a_melee_row_keeps_its_width(project):
    models = _models(PROJECT)
    raw = emit_weapon_table(models, {})
    assert len(decode_weapon_table(raw)) == 3
    size = 20
    row = lambda i: raw[1 + i * size: 1 + (i + 1) * size]
    assert [row(i)[0] for i in range(3)] == [0, 0, KIND_MELEE]                       # frost_gun, pistol, short_blade (sorted names)
    assert row(0)[8] == 1 and row(1)[8] == 0 and row(2)[8] == 20, [row(i)[8] for i in range(3)]
def test_the_freeze_table_has_two_bytes_an_enemy(project):
    models = _models(PROJECT)
    table = emit_enemy_freeze_table(models)
    # fireball: 120 frames = $0078, freezable, palette 2 ($80 | $40 | 2 << 4); fireball_slow: 600 frames = $0258, freezable, the Enemy's own palette; patrol: none
    assert table == bytes([0x78, 0xE0, 0x58, 0x82, 0x00, 0x00]), table.hex()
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
    root = tmp_path_factory.mktemp("freeze_world_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "freeze_world-game", root / "b" / "freeze_world-game", outs[0]
def test_the_rom_is_the_same_in_two_builds_and_pinned(built):
    a, b, _ = built
    assert sha(a / "freeze_world-game.nes") == sha(b / "freeze_world-game.nes")
    assert sha(a / "freeze_world-game.nes").startswith(FREEZE_WORLD_GAME_SHA256_PREFIX)
def test_the_ram_fits_and_the_freeze_code_is_linked(built):
    s = segment_sizes(built[0] / "freeze_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "freeze_world-game.lbl")
    assert "frz_try" in syms and "_enemy_freeze_table" in syms and "_enemy_frz_lo" in syms
def test_a_project_that_does_not_freeze_links_no_freeze_code(project, tmp_path, built):
    edit(project, "weapons.yaml", ", freezes: true", "")
    edit(project, "enemies.yaml", "    freeze: {seconds: 2, frozen_palette: 2}\n", "")
    edit(project, "enemies.yaml", "    freeze: {}\n", "")
    code, err = run(project, tmp_path / "plain")
    assert code == 0, err
    d = tmp_path / "plain" / "freeze_world-game"
    syms = symbols(d / "freeze_world-game.lbl")
    assert not {"frz_try", "_enemy_freeze_table", "_enemy_frz_lo", "_enemy_frz_hi"} & set(syms)
    assert "fireball_update" in syms                                                   # -D FIREBALL is independent
    assert (d / "freeze_world-game.nes").read_bytes() != (built[0] / "freeze_world-game.nes").read_bytes()
def test_either_a_freezing_weapon_or_a_freezable_enemy_turns_the_code_on(project, tmp_path):
    edit(project, "weapons.yaml", ", freezes: true", "")                              # only the Enemies have a freeze entry
    code, err = run(project, tmp_path / "enemy_only")
    assert code == 0, err
    assert "frz_try" in symbols(tmp_path / "enemy_only" / "freeze_world-game" / "freeze_world-game.lbl")
    edit(project, "weapons.yaml", "projectile: bullet, max_projectiles: 3}", "projectile: bullet, max_projectiles: 3, freezes: true}")
    edit(project, "enemies.yaml", "    freeze: {seconds: 2, frozen_palette: 2}\n", "")
    edit(project, "enemies.yaml", "    freeze: {}\n", "")                             # only the first Weapon freezes
    code, err = run(project, tmp_path / "weapon_only")
    assert code == 0, err
    assert "frz_try" in symbols(tmp_path / "weapon_only" / "freeze_world-game" / "freeze_world-game.lbl")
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
def test_games_without_freezing_keep_their_bytes_and_link_no_freeze_code(tmp_path):
    code, err = run(FIREBALL_WORLD, tmp_path / "fb")
    assert code == 0, err
    d = tmp_path / "fb" / "fireball_world-game"
    assert sha(d / "fireball_world-game.nes").startswith(FIREBALL_WORLD_GAME_SHA256_PREFIX)
    assert not {"frz_try", "_enemy_freeze_table", "_enemy_frz_lo"} & set(symbols(d / "fireball_world-game.lbl"))
# ------------------------------------------------------------------------------------------------ the generator
def test_make_freeze_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True, cwd=MAKE.parent)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
