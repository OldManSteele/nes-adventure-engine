"""Task 28.4 part B: the fixture games/unlit_world (an unlit Room, `nesbuild build games/unlit_world --game`). Checks: the ROM builds twice byte-identical (no pin: like every --game ROM it moves with each
Engine change), the map of the Room `unlit` holds dim twins only (palette 2) and the map of the Room `lit` none, and build_tool/scripts/make_unlit_world.py writes the files of games/unlit_world byte for
byte. No emulator (test_harness/tests/test_unlit_world.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.rooms import decode_room_blob
from nesbuild.tools import REPO_ROOT
from test_hud_build import sha
PROJECT = REPO_ROOT / "games" / "unlit_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_unlit_world.py"
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("unlit_world_build")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "unlit_world-game", root / "b" / "unlit_world-game"
def test_the_rom_is_the_same_in_two_builds(built):
    a, b = built
    assert sha(a / "unlit_world-game.nes") == sha(b / "unlit_world-game.nes")
def test_the_unlit_room_map_holds_dim_twins_only_and_the_lit_room_none(built):
    data = built[0] / "data"
    table = (data / "metatile_table.bin").read_bytes()
    pal = lambda m: (table[1024 + m] >> 3) & 3
    lit = decode_room_blob((data / "room_lit.bin").read_bytes())["map"]
    unlit = decode_room_blob((data / "room_unlit.bin").read_bytes())["map"]
    assert {pal(m) for m in unlit} == {2}
    assert {pal(m) for m in lit} == {0, 1}
def test_make_unlit_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
