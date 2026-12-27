"""Task 28.7: eight Special_Items (spells) in the Build_Tool and the Engine (R23.1 as amended by D5, R56.8, R23.16; build_tool/nesbuild/mana.py, engine/schema/weapons.schema.yaml).
Covers the limit (8 spells build in a game with a `mana` entry; 7 and 8 without one are one exact Config_Error; 9 are the Schema's error), the RAM of the Item_Ammo bytes (8 with -D MANA, 6 without it),
the Save_Record layout with 8 Special_Items, the weapon_table and hud_wicons rows of the fixture games/spell_world (nine weapons, nine icons), the generator and two equal builds.
No emulator (test_harness/tests/test_spell_select.py runs the ROM). Games without a `mana` entry keep their bytes: the pin of games/levitate_world in test_mana_build.py. Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import WEAPON_ROW
from test_sprites import build as build_sprites_of
from test_hud_build import sha, symbols
PROJECT = REPO_ROOT / "games" / "spell_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_spell_world.py"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "spell_world"
    shutil.copytree(PROJECT, proj)
    return proj
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]
def without_mana(proj):
    """The fixture with no `mana` entry: no pool, cost, Mana Item or mana_bar (8 plain Special_Items)."""
    c = proj / "config"
    (c / "game.yaml").write_text("\n".join(ln for ln in (c / "game.yaml").read_text().splitlines() if not ln.startswith("mana:")) + "\n")
    (c / "weapons.yaml").write_text("\n".join(ln for ln in (c / "weapons.yaml").read_text().splitlines() if not re.match(r"\s+(pool|cost):", ln)) + "\n")
    items = (c / "items.yaml").read_text()
    (c / "items.yaml").write_text(items[:items.index("  - name: mana_potion")])
    (c / "hud.yaml").write_text("\n".join(ln for ln in (c / "hud.yaml").read_text().splitlines() if "mana_bar" not in ln) + "\n")
    import json
    hub = proj / "maps" / "hub.json"
    doc = json.loads(hub.read_text())
    for layer in doc["layers"]:
        if layer["type"] == "objectgroup":
            layer["objects"] = [o for o in layer["objects"] if o.get("name") not in ("mana_potion", "mana_crystal", "big_potion")]
    hub.write_text(json.dumps(doc, indent=1) + "\n")
def test_the_fixture_with_eight_spells_and_a_mana_entry_builds(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
def test_eight_special_items_without_a_mana_entry_are_one_exact_config_error(project, tmp_path):
    without_mana(project)
    got = errors(project, tmp_path)
    assert len(got) == 1, got
    assert re.fullmatch(r"config/weapons\.yaml:\d+: special_items\[holy_light\]: expected at most 6 Special_Items \(7 and 8 need a `mana` entry in config/game\.yaml, task 28\.7\), "
                        r"found 8 Special_Items and no mana entry", got[0]), got
    assert "holy_light" in (project / "config" / "weapons.yaml").read_text().splitlines()[int(got[0].split(":")[1]) - 1]       # the line of the 7th Special_Item
def test_six_special_items_without_a_mana_entry_build(project, tmp_path):
    without_mana(project)
    w = project / "config" / "weapons.yaml"
    text = w.read_text()
    w.write_text(text[:text.index("  - name: holy_light")])       # the last two spells (holy_light, meteor) go; the Abilities stay defined
    h = project / "config" / "hud.yaml"
    h.write_text("\n".join(ln for ln in h.read_text().splitlines() if "holy_light" not in ln and "meteor" not in ln) + "\n")
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
def test_a_ninth_special_item_is_the_schema_error(project, tmp_path):
    w = project / "config" / "weapons.yaml"
    w.write_text(w.read_text() + "  - name: ninth\n    ability: Canteen\n    action: weapon\n    weapon: {kind: ranged, damage: 4, projectile: bullet, max_projectiles: 2, fire_interval: 20}\n    pool: mana\n    cost: 3\n")
    got = errors(project, tmp_path)
    assert got and "special_items" in got[0] and "8" in got[0], got
def test_the_item_ammo_array_has_8_bytes_with_mana_and_6_without(tmp_path):
    for game, want in (("spell_world", 8), ("levitate_world", 6)):
        out = tmp_path / game
        assert build_project(REPO_ROOT / "games" / game, out, out=io.StringIO(), err=io.StringIO(), game=True) == 0
        sym = symbols(out / f"{game}-game" / f"{game}-game.lbl")
        assert sym["_wpn_since_shot"] - sym["_wpn_ammo"] == want, game          # the next variable of weapon.s follows the array
def test_the_save_record_has_8_ammo_and_8_maximum_bytes(project, tmp_path):
    assert build_project(project, tmp_path / "out", out=io.StringIO(), err=io.StringIO(), game=True) == 0
    h = (tmp_path / "out" / "spell_world-game" / "generated" / "save_record.h").read_text()
    assert re.search(r"#define SAVE_SPECIAL_COUNT\s+8\b", h)
def test_the_weapon_table_has_nine_rows_and_the_hud_a_distinct_icon_for_each(project):
    sb, errs, ctx = build_sprites_of(project)
    assert not errs.errors
    assert sb.weapon_table[0] == 9 and len(sb.weapon_table) == 1 + 9 * WEAPON_ROW
    from nesbuild import hud as hudlib
    icons = hudlib.weapon_icon_table(ctx.models)
    assert len(icons) == 9 and len(set(icons)) == 9 and 0xFF not in icons
def test_two_builds_are_the_same_bytes(project, tmp_path):
    for n in ("one", "two"):
        assert build_project(project, tmp_path / n, out=io.StringIO(), err=io.StringIO(), game=True) == 0
    assert sha(tmp_path / "one" / "spell_world-game" / "spell_world-game.nes") == sha(tmp_path / "two" / "spell_world-game" / "spell_world-game.nes")
def test_make_spell_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
