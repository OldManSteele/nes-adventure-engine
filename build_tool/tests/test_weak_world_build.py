"""Task 29 part C3 (R63): the fixture games/weak_world and its generator. Two equal builds with a pin of the game ROM, the RAM budget, -D WEAK linked (weak_hit, weak_by, weak_to), the Save_Record size
(the `abilities` field grows by one byte), a copy of the fixture without the `weak` entry (no weak code is linked, the Save_Record is one byte smaller), and the generator. No emulator
(test_harness/tests/test_weak.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "weak_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_weak_world.py"
WEAK_WORLD_GAME_SHA256_PREFIX = "0359973c"       # task 29 part C4 (OV_ENTRIES, the gate scratch in zero page, gate helpers and cov_x/cov_y in the $C000 code area); before: 0b1a07a2 (part C3)
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
def constant(built, name):
    return int(re.search(rf"#define {name}\s+(\d+)", (built / "generated" / "save_record.h").read_text()).group(1))
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("weak_world_build")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "weak_world-game", root / "b" / "weak_world-game"
def test_the_rom_is_the_same_in_two_builds_and_pinned(built):
    a, b = built
    assert sha(a / "weak_world-game.nes") == sha(b / "weak_world-game.nes")
    assert sha(a / "weak_world-game.nes").startswith(WEAK_WORLD_GAME_SHA256_PREFIX)
def test_the_ram_fits_and_the_weak_code_is_linked(built):
    s = segment_sizes(built[0] / "weak_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "weak_world-game.lbl")
    assert "weak_hit" in syms and "_weak_by" in syms and "_weak_to" in syms
def test_the_save_record_holds_one_more_ability_byte(built):
    assert constant(built[0], "WEAK_COUNT") == 1 and constant(built[0], "SAVE_SIZE_ABILITIES") == 3 and constant(built[0], "SAVE_RECORD_SIZE") == 14
def test_without_a_weak_metatile_no_weak_code_is_linked(tmp_path, built):
    proj = tmp_path / "weak_world"
    shutil.copytree(PROJECT, proj)
    path = proj / "config" / "metatiles.yaml"
    path.write_text(path.read_text().replace(", weak: {broken_to: wall, by: launcher}", ""))
    assert "weak:" not in path.read_text()
    code, err = run(proj, tmp_path / "out")
    assert code == 0, err
    d = tmp_path / "out" / "weak_world-game"
    syms = symbols(d / "weak_world-game.lbl")
    assert "weak_hit" not in syms and "_weak_by" not in syms and "_weak_to" not in syms
    assert constant(d, "SAVE_SIZE_ABILITIES") == 2 and constant(d, "SAVE_RECORD_SIZE") == 13
    assert "WEAK_COUNT" not in (d / "generated" / "save_record.h").read_text()
    assert (d / "weak_world-game.nes").read_bytes() != (built[0] / "weak_world-game.nes").read_bytes()
def test_make_weak_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
