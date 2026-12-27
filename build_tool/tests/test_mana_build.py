"""Task 28.6: the shared Mana pool in the Build_Tool (build_tool/nesbuild/mana.py; R56.1, R56.3, R56.6, R56.7; design 5.22; D1 to D5 of docs/spec-proposals/mage-game-engine-features.md).
Covers the exact Config_Errors (the `mana` entry at its boundaries, `pool` and `cost`, the Item effects, the mana_bar), the generated constants, the weapon_table row of a spell, the item_table
effects, the Save_Record layout with Mana, the -D MANA switch (a game without a `mana` entry builds no mana code and keeps its bytes: the pin of games/levitate_world, a game ROM that was built before
this task, and the symbols of a copy of the fixture without Mana), the fixture games/mana_world (two equal builds, the generator writes its files byte for byte) and the RAM it links.
No emulator (test_harness/tests/test_mana.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import subprocess
import sys
import pytest
from nesbuild import save
from nesbuild.build import build_project
from nesbuild.items import NONE, decode_item_table, emit_item_table, item_names
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import WEAPON_ROW
from test_sprites import build as build_sprites_of
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols

PROJECT = REPO_ROOT / "games" / "mana_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_mana_world.py"
LEVITATE_WORLD_GAME_SHA256_PREFIX = "e529c6c6"       # task 28.6: the first pin of the game ROM of games/levitate_world (it has no `mana` entry); this value is the ROM that task 28.8 built, before any mana code existed
MANA = "mana: {max: 50, start: 30}"
POOL = "    pool: mana\n    cost: 5\n"


def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]


@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mana_world"
    shutil.copytree(PROJECT, proj)
    return proj


def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))


def drop_placed(proj, names):
    """Take the placements of the named Items out of Room hub."""
    p = proj / "maps" / "hub.json"
    doc = json.loads(p.read_text())
    for layer in doc["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"] = [o for o in layer["objects"] if o.get("name") not in names]
    p.write_text(json.dumps(doc, indent=1) + "\n")


def no_crystal(proj):
    """The fixture without its raise_max_mana Item, so that a maximum of 255 is allowed."""
    items = (proj / "config" / "items.yaml").read_text()
    (proj / "config" / "items.yaml").write_text(items[:items.index("  - name: mana_crystal")])
    drop_placed(proj, {"mana_crystal"})


def costs(proj, value):
    w = (proj / "config" / "weapons.yaml").read_text()
    (proj / "config" / "weapons.yaml").write_text(re.sub(r"cost: \d+", f"cost: {value}", w))


def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]


# ------------------------------------------------------------------------------------------------ the `mana` entry (R56.1)
@pytest.mark.parametrize("entry, ok", [
    ("mana: {max: 1}", True), ("mana: {max: 255, start: 0}", True), ("mana: {max: 255, start: 255, regen_frames: 255}", True), ("mana: {max: 50, start: 50, regen_frames: 0}", True),
    ("mana: {max: 0}", False), ("mana: {max: 256}", False), ("mana: {max: -1}", False), ("mana: {max: 50, start: 51}", False), ("mana: {max: 50, start: -1}", False),
    ("mana: {max: 50, regen_frames: 256}", False), ("mana: {max: 50, regen_frames: -1}", False), ("mana: {start: 3}", False), ("mana: {max: 50, color: 3}", False), ("mana: {max: 1.5}", False),
])
def test_the_mana_entry_is_checked_at_each_boundary(project, tmp_path, entry, ok):
    edit(project, "game.yaml", MANA, entry)
    edit(project, "hud.yaml", "segment_size: 6", "segment_size: 255")       # a one segment bar fits every maximum; the bar is not under test here
    no_crystal(project)
    costs(project, 1)
    code, lines = run(project, tmp_path / "out")
    assert (code == 0) == ok, lines


@pytest.mark.parametrize("entry, line", [
    ("mana: {max: 0}", "config/game.yaml:7: mana.max: expected an integer from 1 to 255, found 0"),
    ("mana: {max: 256}", "config/game.yaml:7: mana.max: expected an integer from 1 to 255, found 256"),
    ("mana: {start: 3}", "config/game.yaml:7: mana.max: expected an integer from 1 to 255, found missing"),
    ("mana: {max: 50, start: 51}", "config/game.yaml:7: mana.start: expected an integer from 0 to 50 (max), found 51"),
    ("mana: {max: 50, regen_frames: 256}", "config/game.yaml:7: mana.regen_frames: expected an integer from 0 to 255, found 256"),
    ("mana: {max: 50, color: 3}", 'config/game.yaml:7: mana.color: expected a field that this record declares (max, start, regen_frames), found the key "color"'),
])
def test_the_exact_config_errors_of_the_mana_entry(project, tmp_path, entry, line):
    edit(project, "game.yaml", MANA, entry)
    assert errors(project, tmp_path) == [line]


# ------------------------------------------------------------------------------------------------ pool and cost (R56.3)
@pytest.mark.parametrize("cost, ok", [(1, True), (255, True), (0, False), (256, False)])
def test_ammo_cost_is_1_to_255(project, tmp_path, cost, ok):
    edit(project, "game.yaml", MANA, "mana: {max: 255, start: 30}")
    edit(project, "hud.yaml", "segment_size: 6", "segment_size: 255")
    no_crystal(project)
    edit(project, "weapons.yaml", POOL, f"    pool: mana\n    cost: {cost}\n")
    assert (run(project, tmp_path / "out")[0] == 0) == ok


def test_ammo_cost_range_is_a_schema_error_with_its_field(project, tmp_path):
    edit(project, "weapons.yaml", POOL, "    pool: mana\n    cost: 256\n")
    assert errors(project, tmp_path) == ["config/weapons.yaml:10: special_items[firebolt].cost: expected an integer from 1 to 255, found 256"]


def test_ammo_pool_names_only_mana(project, tmp_path):
    edit(project, "weapons.yaml", POOL, "    pool: rage\n    cost: 5\n")
    assert errors(project, tmp_path) == ["config/weapons.yaml:9: special_items[firebolt].pool: expected one of mana, found \"rage\""]


def test_a_spell_with_ammo_pool_mana_and_no_mana_entry_is_a_config_error(project, tmp_path):
    edit(project, "game.yaml", MANA, "")
    lines = errors(project, tmp_path)
    assert ("config/weapons.yaml:9: special_items[firebolt].pool: expected a `mana` entry in config/game.yaml (the pool that the spell firebolt spends from, R56.3), "
            "found pool: mana and no mana entry") in lines
    assert sum(".pool: expected a `mana` entry" in ln for ln in lines) == 3, lines           # one for each spell


def test_ammo_pool_without_ammo_cost_and_ammo_cost_without_ammo_pool(project, tmp_path):
    edit(project, "weapons.yaml", POOL, "    pool: mana\n")
    assert errors(project, tmp_path) == ["config/weapons.yaml:9: special_items[firebolt].cost: expected a cost from 1 to 255 (a spell that spends from the Mana needs its cost, R56.3), found missing"]
    edit(project, "weapons.yaml", "    pool: mana\n", "")                                    # firebolt: neither field now
    edit(project, "weapons.yaml", "    pool: mana\n    cost: 12\n", "    cost: 12\n")    # frost_nova: a cost and no pool
    assert errors(project, tmp_path) == ["config/weapons.yaml:13: special_items[frost_nova].pool: expected pool: mana (a cost is the cost from the Mana pool), found missing"]


def test_a_spell_has_no_item_ammo_of_its_own(project, tmp_path):
    edit(project, "weapons.yaml", POOL, POOL + "    item_ammo_max: 9\n")
    assert errors(project, tmp_path) == ["config/weapons.yaml:11: special_items[firebolt].item_ammo_max: expected no item_ammo_max (a spell spends from the Mana pool, not from Item_Ammo of its own), found 9"]


def test_a_utility_special_item_spends_no_mana(project, tmp_path):
    """A utility Special_Item (the Grapple) with `pool: mana` is a Config_Error (the light spell, the one utility row that spent Mana, was removed with the Lights)."""
    edit(project, "weapons.yaml", "    action: weapon\n    weapon: {kind: ranged, damage: 4, projectile: bullet, max_projectiles: 2, fire_interval: 20}\n", "    action: utility\n    utility: {archetype: grapple}\n")
    code, lines = run(project, tmp_path / "out")
    assert code != 0
    assert [ln for ln in lines if ln.startswith("config/")] == ["config/weapons.yaml:9: special_items[firebolt].pool: expected no pool on a utility Special_Item (only a weapon spell spends Mana), found pool: mana"], lines
def test_a_spell_dearer_than_the_highest_mana_is_a_config_error(project, tmp_path):
    edit(project, "weapons.yaml", "cost: 20", "cost: 61")
    assert errors(project, tmp_path) == ["config/weapons.yaml:22: special_items[thunder].cost: expected a cost of at most 60 (mana.max 50 plus every raise_max_mana Item; the spell would never fire), found 61"]


# ------------------------------------------------------------------------------------------------ the Item effects (R56.6, R39.9)
def test_an_item_of_a_mana_effect_without_a_mana_entry_is_a_config_error(project, tmp_path):
    edit(project, "game.yaml", MANA, "")
    w = (project / "config" / "weapons.yaml").read_text()
    (project / "config" / "weapons.yaml").write_text(re.sub(r"    pool: mana\n    cost: \d+\n", "    item_ammo_max: 9\n", w))
    lines = errors(project, tmp_path)
    assert "config/items.yaml:11: items[mana_potion].effect: expected a `mana` entry in config/game.yaml (the effect mana changes the Mana pool), found \"mana\" and no mana entry" in lines
    assert "config/items.yaml:19: items[mana_crystal].effect: expected a `mana` entry in config/game.yaml (the effect raise_max_mana changes the Mana pool), found \"raise_max_mana\" and no mana entry" in lines


@pytest.mark.parametrize("amount, ok", [(1, True), (255, True), (0, False), (256, False)])
def test_the_amount_of_a_mana_item_is_1_to_255(project, tmp_path, amount, ok):
    edit(project, "items.yaml", "    effect: mana\n    amount: 20\n", f"    effect: mana\n    amount: {amount}\n")
    assert (run(project, tmp_path / "out")[0] == 0) == ok


def test_the_maximum_plus_every_raise_is_at_most_255(project, tmp_path):
    edit(project, "game.yaml", MANA, "mana: {max: 246, start: 30}")
    edit(project, "hud.yaml", "segment_size: 6", "segment_size: 255")
    assert errors(project, tmp_path) == ["config/game.yaml:7: mana.max: expected a Mana maximum that, with every raise_max_mana amount, is at most 255 (R39.9), found 246 + 10 = 256"]
    edit(project, "game.yaml", "mana: {max: 246, start: 30}", "mana: {max: 245, start: 30}")
    assert run(project, tmp_path / "out2")[0] == 0


# ------------------------------------------------------------------------------------------------ the mana_bar (R56.7)
def test_a_mana_bar_without_a_mana_entry_is_a_config_error(project, tmp_path):
    edit(project, "game.yaml", MANA, "")
    assert "config/hud.yaml:9: elements.mana_bar: expected a `mana` entry in config/game.yaml (the element mana_bar draws the Mana), found mana_bar and no mana entry" in errors(project, tmp_path)


def test_a_mana_bar_must_hold_one_tile_for_each_segment_of_the_highest_mana(project, tmp_path):
    edit(project, "hud.yaml", "width: 10, height: 1, segment_size: 6", "width: 9, height: 1, segment_size: 6")
    assert errors(project, tmp_path) == ["config/hud.yaml:9: elements.mana_bar.width: expected a width of at least 10 Tiles (the highest Mana 60 divided by segment_size 6, rounded up, one Tile for each segment), found width 9"]


def test_the_mana_bar_needs_its_tile_and_segment_size(project, tmp_path):
    edit(project, "hud.yaml", ", segment_size: 6, tile: 60}", ", tile: 60}")
    assert errors(project, tmp_path)[0].endswith("elements.mana_bar.segment_size: expected an integer from 1 to 255, found missing")


# ------------------------------------------------------------------------------------------------ the built fixture
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mana_world_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "mana_world-game", root / "b" / "mana_world-game", outs[0]


def test_the_rom_is_the_same_in_two_builds(built):
    a, b, _ = built
    assert sha(a / "mana_world-game.nes") == sha(b / "mana_world-game.nes")


def test_the_constants_symbols_and_ram_are_in_the_fixture(built):
    out = built[0]
    header = (out / "generated" / "config_generated.h").read_text()
    assert re.search(r"#define MANA_MAX\s+50 ", header) and re.search(r"#define MANA_START\s+30 ", header) and re.search(r"#define MANA_REGEN\s+0 ", header), header
    inc = (out / "generated" / "config_generated.inc").read_text()
    assert "MANA_MAX = 50" in inc and "MANA_START = 30" in inc and "MANA_REGEN = 0" in inc
    sym = symbols(out / "mana_world-game.lbl")
    assert {"_wpn_mana", "_wpn_mana_max", "_wpn_mana_t", "_hud_mn", "_hud_mm", "_hud_mana_table"} <= set(sym)
    s = segment_sizes(out / "mana_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT


def test_the_limit_report_counts_the_mana_bytes(built):
    assert "Mana (weapon.s, hud_a.s)" in built[2]


def test_the_weapon_table_row_of_a_spell_has_no_ammo_maximum_and_its_cost_in_byte_19(project):
    sb, errs, _ctx = build_sprites_of(project)
    assert not errs.errors
    blob = sb.weapon_table
    assert [(blob[1 + i * WEAPON_ROW + 18], blob[1 + i * WEAPON_ROW + 19]) for i in range(blob[0])] == [(0, 0), (0, 5), (0, 12), (0, 20)]      # arcane_blast, firebolt, frost_nova, thunder


def test_the_item_table_has_the_effects_7_and_8_and_protects_the_raise(project):
    sb, errs, ctx = build_sprites_of(project)
    assert not errs.errors
    rows = decode_item_table(emit_item_table(ctx.models, sb.sprite_index))
    by = {name: row for name, row in zip(item_names(ctx.models), rows)}
    assert [(n, r[0], r[1], r[2], r[5]) for n, r in by.items()] == [("big_potion", 7, 255, NONE, 0), ("canteen", 4, 10, NONE, 1), ("heart", 5, 1, NONE, 0), ("mana_crystal", 8, 10, NONE, 1), ("mana_potion", 7, 20, NONE, 0)]


def test_the_hud_mana_table_is_the_five_bytes_of_the_element():
    from nesbuild.mana import hud_table
    models = {"hud.yaml": {"elements": {"mana_bar": {"x": 12, "y": 3, "width": 10, "height": 1, "segment_size": 6, "tile": 60}}}}
    assert hud_table(models) == bytes([12, 3, 10, 6, 60]) and hud_table({"hud.yaml": {"elements": {}}}) == bytes(5)


# ------------------------------------------------------------------------------------------------ the Save_Record (D1)
def small(mana):
    return save.SaveLayout(3, 0, 11, 3, mana)


def test_the_record_grows_by_two_bytes_with_mana_and_not_otherwise():
    assert small(True).record_size == small(False).record_size + 2
    assert [n for n, _o, _s in small(True).table()].index("mana") == [n for n, _o, _s in small(True).table()].index("max_ammo") + 1
    assert [n for n, _o, _s in small(False).table()] == list(save.FIELD_ORDER) and "mana" not in [n for n, _o, _s in small(False).table()]


def test_a_record_with_mana_round_trips_and_a_record_without_mana_keeps_its_bytes():
    lay = small(True)
    values = save.SaveValues(7, bytes(lay.sizes["flags"]), b"\x18\x00", (1, 2, 3), 50, (9, 0, 0), 2, 1, 100, 200, mana=48, mana_max=60)
    rec = save.encode(lay, values)
    assert len(rec) == lay.record_size and save.decode(lay, rec) == values
    assert rec[lay.offsets["mana"]] == 48 and rec[lay.offsets["mana_max"]] == 60
    plain = small(False)
    v0 = save.SaveValues(7, bytes(plain.sizes["flags"]), b"\x18\x00", (1, 2, 3), 50, (9, 0, 0), 2, 1, 100, 200)
    assert len(save.encode(plain, v0)) == plain.record_size and save.decode(plain, save.encode(plain, v0)) == v0


def test_the_header_of_a_game_with_mana_names_the_two_fields(built):
    header = (built[0] / "generated" / "save_record.h").read_text()
    assert re.search(r"#define SAVE_MANA\s+1 ", header) and "SAVE_OFF_MANA " in header and "SAVE_OFF_MANA_MAX " in header and "SAVE_SIZE_MANA_MAX" in header


# ------------------------------------------------------------------------------------------------ no mana entry: no mana code, the same bytes (R56.1)
def test_a_project_without_a_mana_entry_builds_no_mana_code(tmp_path):
    proj = tmp_path / "mana_world"
    shutil.copytree(PROJECT, proj)
    edit(proj, "game.yaml", MANA, "")
    w = (proj / "config" / "weapons.yaml").read_text()
    (proj / "config" / "weapons.yaml").write_text(re.sub(r"    pool: mana\n    cost: \d+\n", "    item_ammo_max: 9\n", w))
    items = (proj / "config" / "items.yaml").read_text()
    (proj / "config" / "items.yaml").write_text(items[:items.index("  - name: mana_potion")])
    drop_placed(proj, {"mana_potion", "mana_crystal", "big_potion"})
    edit(proj, "hud.yaml", "  mana_bar: {x: 12, y: 3, width: 10, height: 1, segment_size: 6, tile: 60}\n", "")
    out = io.StringIO()
    assert build_project(proj, tmp_path / "out", game=True, out=out, err=io.StringIO()) == 0
    d = tmp_path / "out" / "mana_world-game"
    assert "MANA" not in (d / "generated" / "config_generated.h").read_text() and "MANA" not in (d / "generated" / "config_generated.inc").read_text()
    assert "SAVE_MANA" not in (d / "generated" / "save_record.h").read_text() and "Mana (" not in out.getvalue()
    assert not [k for k in symbols(d / "mana_world-game.lbl") if "mana" in k]
    plain = (d / "mana_world-game.nes").read_bytes()
    assert build_project(PROJECT, tmp_path / "out2", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert (tmp_path / "out2" / "mana_world-game" / "mana_world-game.nes").read_bytes() != plain


def test_the_game_rom_of_a_project_without_mana_keeps_its_bytes(tmp_path):
    """games/levitate_world has no `mana` entry: its game ROM is the one that task 28.8 built."""
    game = "levitate_world"
    assert build_project(REPO_ROOT / "games" / game, tmp_path / game, out=io.StringIO(), err=io.StringIO(), game=True) == 0
    assert sha(tmp_path / game / f"{game}-game" / f"{game}-game.nes").startswith(LEVITATE_WORLD_GAME_SHA256_PREFIX)


# ------------------------------------------------------------------------------------------------ the generator
def test_make_mana_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
