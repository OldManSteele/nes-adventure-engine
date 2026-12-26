"""Task 28.5 part 1: the Lights in the Build_Tool (build_tool/nesbuild/lights.py; R58.1, R58.7; design 5.24; D9 to D11 of docs/spec-proposals/mage-game-engine-features.md).
Covers the exact Config_Errors of the `lights` entry at its boundaries (the Schema's), the defaults and the generated constants, the content symbol LIGHTS (a `lights` entry or an unlit Room: the --game ROM of
every other project builds no light code and keeps its bytes; a ROM that is not the game ROM ignores the entry), light_generated.h (the unlit Rooms, the first dim twin and the palette of each twin's source
Metatile, compared with a table built from the Tiled map and config/metatiles.yaml), the decision on Ability_Gates in unlit Rooms, the fixture games/light_world (two equal builds, the generator writes its files
byte for byte) and the RAM and bank bytes the code takes. No emulator (test_harness/tests/test_light_world.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import subprocess
import sys
import pytest
import yaml
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "light_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_light_world.py"
ENTRY = "lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "light_world"
    shutil.copytree(PROJECT, proj)
    return proj
def edit(proj, old, new):
    p = proj / "config" / "game.yaml"
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out", game=True)
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]
def generated(root, name):
    return (root / "light_world-game" / "generated" / name).read_text()
# ------------------------------------------------------------------------------------------------ the `lights` entry (R58.1)
@pytest.mark.parametrize("entry, ok", [
    (ENTRY, True), ("lights: {}", True), ("lights: {max: 1}", True), ("lights: {max: 3}", True), ("lights: {max_bytes_per_frame: 1}", True), ("lights: {max_bytes_per_frame: 5}", True),
    ("lights: {player_radius: 0}", True), ("lights: {player_radius: 2}", True), ("lights: {max: 1, max_bytes_per_frame: 5, player_radius: 2}", True),
    ("lights: {max: 0}", False), ("lights: {max: 4}", False), ("lights: {max: -1}", False), ("lights: {max: 1.5}", False),
    ("lights: {max_bytes_per_frame: 0}", False), ("lights: {max_bytes_per_frame: 6}", False), ("lights: {player_radius: -1}", False), ("lights: {player_radius: 3}", False),
    ("lights: {radius: 1}", False), ("lights: 3", False),
])
def test_the_lights_entry_is_checked_at_each_boundary(project, tmp_path, entry, ok):
    edit(project, ENTRY, entry)
    code, lines = run(project, tmp_path / "out", game=True)
    assert (code == 0) == ok, lines
@pytest.mark.parametrize("entry, line", [
    ("lights: {max: 0}", "config/game.yaml:6: lights.max: expected an integer from 1 to 3, found 0"),
    ("lights: {max: 4}", "config/game.yaml:6: lights.max: expected an integer from 1 to 3, found 4"),
    ("lights: {max_bytes_per_frame: 0}", "config/game.yaml:6: lights.max_bytes_per_frame: expected an integer from 1 to 5, found 0"),
    ("lights: {max_bytes_per_frame: 6}", "config/game.yaml:6: lights.max_bytes_per_frame: expected an integer from 1 to 5, found 6"),
    ("lights: {player_radius: -1}", "config/game.yaml:6: lights.player_radius: expected an integer from 0 to 2, found -1"),
    ("lights: {player_radius: 3}", "config/game.yaml:6: lights.player_radius: expected an integer from 0 to 2, found 3"),
    ("lights: {radius: 1}", 'config/game.yaml:6: lights.radius: expected a field that this record declares (max, max_bytes_per_frame, player_radius, fade), found the key "radius"'),
])
def test_the_exact_config_errors_of_the_lights_entry(project, tmp_path, entry, line):
    edit(project, ENTRY, entry)
    assert errors(project, tmp_path) == [line]
@pytest.mark.parametrize("entry, want", [
    (ENTRY, (3, 1, 1)), ("lights: {}", (3, 1, 0)), ("lights: {max: 2, max_bytes_per_frame: 5, player_radius: 2}", (2, 5, 2)),
])
def test_the_defaults_and_the_generated_constants(project, tmp_path, entry, want):
    edit(project, ENTRY, entry)
    assert run(project, tmp_path / "out", game=True)[0] == 0
    out = tmp_path / "out" / "light_world-game" / "generated"
    header = (out / "config_generated.h").read_text()
    inc = (out / "config_generated.inc").read_text()
    for name, value in zip(("LIGHTS_MAX", "LIGHTS_BYTES", "LIGHTS_PLAYER_R"), want):
        assert re.search(rf"#define {name}\s+{value}\b", header), (name, value)
        assert f"{name} = {value}\n" in inc, name
# ------------------------------------------------------------------------------------------------ the content symbol LIGHTS (R58.7)
def test_a_game_with_neither_a_lights_entry_nor_an_unlit_room_builds_no_light_code(tmp_path):
    game_env = REPO_ROOT / "games" / "game_env"
    for name in ("a", "b"):
        assert run(game_env, tmp_path / name, game=True)[0] == 0
    out = tmp_path / "a" / "game_env-game"
    lbl = symbols(out / "game_env-game.lbl")
    assert not [n for n in lbl if n.startswith(("lt_", "_lt_", "_light"))]
    assert not (out / "generated" / "light_generated.h").exists()
    assert "LIGHTS_MAX" not in (out / "generated" / "config_generated.h").read_text()
    assert "LIGHTS_MAX" not in (out / "generated" / "config_generated.inc").read_text()
    assert sha(out / "game_env-game.nes") == sha(tmp_path / "b" / "game_env-game" / "game_env-game.nes")
def test_a_lights_entry_alone_builds_the_light_code_with_no_twins(project, tmp_path):
    """No unlit Room: LIGHTS is on (the entry), lt_first is 255 and the table of palettes is empty."""
    p = project / "maps" / "dark.json"
    doc = json.loads(p.read_text())
    doc["properties"] = [pr for pr in doc["properties"] if pr["name"] != "environment"]
    p.write_text(json.dumps(doc, indent=1) + "\n")
    assert run(project, tmp_path / "out", game=True)[0] == 0
    out = tmp_path / "out" / "light_world-game"
    assert "_light_frame" in symbols(out / "light_world-game.lbl")
    text = generated(tmp_path / "out", "light_generated.h")
    assert "lt_rooms[LT_ROOMS] = { 0 }" in text and "lt_first = 255" in text and "lt_litpal[LT_TWINS] = { 0 }" in text
def test_an_unlit_room_alone_builds_the_light_code_with_the_defaults(project, tmp_path):
    (project / "config" / "game.yaml").write_text((project / "config" / "game.yaml").read_text().replace(ENTRY + "\n", ""))
    assert run(project, tmp_path / "out", game=True)[0] == 0
    out = tmp_path / "out" / "light_world-game"
    assert "_light_frame" in symbols(out / "light_world-game.lbl")
    assert re.search(r"#define LIGHTS_MAX\s+3\b", (out / "generated" / "config_generated.h").read_text())
@pytest.mark.parametrize("kw", [{}, {"world": True}])
def test_a_rom_that_is_not_the_game_rom_ignores_the_lights_entry(project, tmp_path, kw):
    """The `lights` entry and the unlit Room change no other ROM: the same project without the entry gives the same bytes."""
    assert run(project, tmp_path / "a", **kw)[0] == 0
    edit(project, ENTRY + "\n", "")
    assert run(project, tmp_path / "b", **kw)[0] == 0
    name = next(p.name for p in (tmp_path / "a").iterdir())
    rom = next((tmp_path / "a" / name).glob("*.nes"))
    assert sha(rom) == sha(tmp_path / "b" / name / rom.name)
    assert not (tmp_path / "a" / name / "generated" / "light_generated.h").exists()
# ------------------------------------------------------------------------------------------------ light_generated.h (the way back from a dim twin)
def model():
    """(the metatiles of the project, the Tiled rows of the Room `dark`) read from the files, not from the Build_Tool."""
    metatiles = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
    doc = json.loads((PROJECT / "maps" / "dark.json").read_text())
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    return metatiles, sorted({v - 1 for v in data})
def test_light_generated_h_holds_the_unlit_rooms_the_first_twin_and_the_palette_of_each_source(project, tmp_path):
    assert run(project, tmp_path / "out", game=True)[0] == 0
    text = generated(tmp_path / "out", "light_generated.h")
    metatiles, used = model()
    assert "lt_rooms[LT_ROOMS] = { 1 }" in text                       # the Room `dark` is Room 0 and unlit
    assert f"lt_first = {len(metatiles)}" in text                      # the twins come after the project's Metatiles (this project has no gate twins)
    palettes = [m.get("palette", 0) for m in (metatiles[i] for i in used)]
    assert f"lt_litpal[LT_TWINS] = {{ {', '.join(map(str, palettes))} }}" in text
    assert set(palettes) <= {0, 1} and len(set(palettes)) == 2          # the map palettes that a Light gives back: 0 and 1, never the Dim_Palette
def test_a_twin_index_minus_lt_first_is_the_position_of_its_source_in_the_sorted_list(project, tmp_path):
    """The rule that light_a.s relies on (lt_litpal[map byte - lt_first]): the Room map of the blob holds first + position of the source."""
    assert run(project, tmp_path / "out", game=True)[0] == 0
    from nesbuild.rooms import decode_room_blob
    metatiles, used = model()
    blob = decode_room_blob((tmp_path / "out" / "light_world-game" / "data" / "room_dark.bin").read_bytes())["map"]
    doc = json.loads((PROJECT / "maps" / "dark.json").read_text())
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    assert list(blob) == [len(metatiles) + used.index(v - 1) for v in data]
def test_an_ability_gate_in_an_unlit_room_stays_a_config_error(project, tmp_path):
    """Decision of task 28.5: the Config_Error of task 28.4 stays (no gates in dark Rooms), its text no longer says `yet`."""
    from nesbuild.unlit import check_unlit_rooms
    import inspect
    text = inspect.getsource(check_unlit_rooms)
    assert "cannot hold an Ability_Gate (decided in task 28.5" in text and "yet" not in text.split("Ability_Gate")[1].split("\n")[0]
# ------------------------------------------------------------------------------------------------ the fixture
def test_the_fixture_builds_twice_to_the_same_bytes(tmp_path):
    for name in ("a", "b"):
        assert run(PROJECT, tmp_path / name, game=True)[0] == 0
    a, b = (tmp_path / n / "light_world-game" for n in ("a", "b"))
    assert sha(a / "light_world-game.nes") == sha(b / "light_world-game.nes")
    assert (a / "generated" / "light_generated.h").read_bytes() == (b / "generated" / "light_generated.h").read_bytes()
def test_make_light_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
def test_the_light_code_takes_the_bytes_that_the_plan_records(tmp_path):
    """RAM: the Lights row of the Limit_Report (limits.py OPTIONAL_RAM) is the BSS of light_a.o (27 bytes in part 1, 30 from part 2B-1: the row window and the ring cursor of a Vertical_Scrolling Room); the code is
    in bank 6 (1,341 bytes in part 1, 1,828 from part 2B-1 with the row path and light_exit, with light.c 5 more); zero page does not grow (it uses the C scratch bytes)."""
    assert run(PROJECT, tmp_path / "a", game=True)[0] == 0
    out = tmp_path / "a" / "light_world-game"
    text = (out / "light_world-game.map").read_text()
    obj = re.search(r"^light_a\.o:\n((?:\s+\w+\s+Offs=.*\n)+)", text, re.M).group(1)
    sizes = {m.group(1): int(m.group(2), 16) for m in re.finditer(r"(\w+)\s+Offs=\w+\s+Size=(\w+)", obj)}
    assert sizes["BSS"] == 30 and "ZEROPAGE" not in sizes and sizes["BANK6"] <= 1850, sizes
    s = segment_sizes(out / "light_world-game.map")
    assert s["ZEROPAGE"] + s["TESTZP"] <= 254
