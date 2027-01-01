"""Task 29.3: room palette sets in the Build_Tool (build_tool/nesbuild/room_palettes.py; R10.32, approved by the user in task 29.3).
Covers the tables (area_table holds the Areas' records and then one record per (set, Area) pair; room_palette_table one byte per Room), a set with and without its own Sprite_Palettes, the
Config_Errors of R10.32 (an unknown set, a Room with a `palette` that a Transition_Scroll enters or leaves, a `palette` with an unlit or dark Environment, a colour out of range), the round trip of the
map property through the Tiled writer, and that a project without `room_palettes` gets no -D ROOM_PALETTES and no table. The project is a copy of games/mage (its two studies use the set study_wood).
No emulator. Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import pytest
import nesbuild.rom as romlib
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
MAGE = REPO_ROOT / "games" / "mage"
CASTLE_SPRITES = [[2, 34, 54], [22, 55, 48], [22, 39, 56], [17, 33, 48]]       # sprite palette 0 is the 16 x 32 mage's since 2026-12 (was 18, 54, 48)
FIRE_SPRITES = [[2, 34, 54], [42, 23, 56], [22, 39, 56], [17, 33, 48]]
WOOD_BG = [[7, 23, 39], [23, 22, 26], [23, 33, 40]]
def run(project, root, game=True):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=game)
    return code, err.getvalue()
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
def set_property(proj, room, name, value):
    p = proj / "maps" / f"{room}.json"
    doc = json.loads(p.read_text())
    props = [q for q in doc["properties"] if q["name"] != name]
    if value is not None:
        props.append({"name": name, "type": "string", "value": value})
    doc["properties"] = props
    p.write_text(json.dumps(doc, indent=1))
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(MAGE, proj)
    return proj
def fails(project, tmp_path):
    code, err = run(project, tmp_path / "out")
    assert code != 0, "the build should fail"
    return err
def record(pal_backdrop, bg, sprite):
    return bytes(b for p in (*bg, *sprite) for b in (pal_backdrop, *p))
# ------------------------------------------------------------------------------------------------ the tables
def test_the_area_table_holds_the_areas_then_one_record_per_set_and_area_and_each_room_names_its_record(project, tmp_path):
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    data = tmp_path / "out" / "mage-game" / "data"
    table = (data / "area_table.bin").read_bytes()
    assert len(table) == 4 * 28                                       # Castle, Fire, study_wood with the Castle's sprites, study_wood with the Fire's
    assert table[56:84] == record(15, WOOD_BG, CASTLE_SPRITES)
    assert table[84:112] == record(15, WOOD_BG, FIRE_SPRITES)
    assert (data / "room_palette_table.bin").read_bytes() == bytes([0, 0, 0, 0, 2, 1, 3, 1, 1, 1])      # start climb hub hall study_castle | cave study_fire boss_fire tome_room lava_lifts (task 29.4, R65)
def test_a_set_with_its_own_sprite_palettes_uses_them_in_every_area(project, tmp_path):
    edit(project, "areas.yaml", "      - [23, 33, 40]              # palette 2: shelves and clutter: brown, blue, yellow\n",
         "      - [23, 33, 40]              # palette 2: shelves and clutter: brown, blue, yellow\n    sprite_palettes: [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]]\n")
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    data = tmp_path / "out" / "mage-game" / "data"
    table = (data / "area_table.bin").read_bytes()
    own = record(15, WOOD_BG, [[1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12]])
    assert len(table) == 4 * 28 and table[56:84] == own and table[84:112] == own
def test_the_game_and_the_plain_rom_build_with_room_palettes(project, tmp_path, monkeypatch):
    seen = []
    real = romlib.compile_all
    monkeypatch.setattr(romlib, "compile_all", lambda *a, **kw: seen.append(kw.get("room_palettes")) or real(*a, **kw))
    assert run(project, tmp_path / "g")[0] == 0 and run(project, tmp_path / "p", game=False)[0] == 0
    assert seen == [True, True]
    lbl = (tmp_path / "g" / "mage-game" / "mage-game.lbl").read_text()
    assert "._room_palette_table\n" in lbl
def test_a_project_without_room_palettes_has_no_flag_and_no_table(tmp_path, monkeypatch):
    seen = []
    real = romlib.compile_all
    monkeypatch.setattr(romlib, "compile_all", lambda *a, **kw: seen.append(kw.get("room_palettes")) or real(*a, **kw))
    code, err = run(REPO_ROOT / "games" / "template", tmp_path / "t")
    assert code == 0, err
    assert seen == [False]
    assert not (tmp_path / "t" / "template-game" / "data" / "room_palette_table.bin").exists()
# ------------------------------------------------------------------------------------------------ the Config_Errors (R10.32)
def test_an_unknown_set_names_the_map_and_the_field(project, tmp_path):
    set_property(project, "study_fire", "palette", "oak")
    err = fails(project, tmp_path)
    assert "maps/study_fire.json" in err and "properties.palette" in err and "study_wood" in err and '"oak"' in err, err
def test_a_room_with_a_palette_that_a_transition_scroll_enters_is_a_config_error(project, tmp_path):
    set_property(project, "hub", "palette", "study_wood")                  # the hub's west Doorway scrolls to the hall, its up Doorway to the climb
    err = fails(project, tmp_path)
    assert "maps/hub.json" in err and "properties.palette" in err and "no Transition_Scroll into or out of a Room with a `palette`" in err, err
    assert "Doorway east of Room hall scrolls between Rooms hall and hub" in err, err
def test_a_palette_in_an_unlit_room_is_a_config_error(project, tmp_path):
    edit(project, "areas.yaml", "room_palettes:\n", "environments:\n  - {name: night, kind: unlit}\nroom_palettes:\n")
    set_property(project, "study_fire", "environment", "night")
    err = fails(project, tmp_path)
    assert "maps/study_fire.json" in err and "properties.palette" in err and "with a unlit Environment" in err, err
def test_a_colour_out_of_range_names_the_set(project, tmp_path):
    edit(project, "areas.yaml", "      - [23, 22, 26]              # palette 1", "      - [23, 22, 99]              # palette 1")
    err = fails(project, tmp_path)
    assert "config/areas.yaml" in err and re.search(r"room_palettes\[study_wood\]\.background_palettes\[1\]\[2\]|background_palettes", err), err
# ------------------------------------------------------------------------------------------------ the Tiled round trip (R3.8)
def test_the_palette_property_survives_the_tiled_writer(project):
    from nesbuild.diagnostics import ErrorList
    from nesbuild.tiledload import load_tiled_map, write_tiled_map
    errors = ErrorList()
    path = project / "maps" / "study_castle.json"
    room = load_tiled_map(path, project, errors)
    assert room is not None and room.palette == "study_wood", errors.errors
    again = project / "maps" / "again.json"
    again.write_text(write_tiled_map(room))
    assert load_tiled_map(again, project, ErrorList()).palette == "study_wood"
