"""Task 30 part B2 (R62): the fixture games/splash_world and its generator. Two equal builds with a pin of the game ROM, the RAM budget, -D SPLASH linked (sp_dir, sp_player), the other ROMs without it
(a copy of the fixture without the two fields has no splash symbols and a different ROM), and the generator. No emulator (test_harness/tests/test_splash.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "splash_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_splash_world.py"
SPLASH_WORLD_GAME_SHA256_PREFIX = "9eb2a912"       # task 30 part B2: the game ROM of games/splash_world
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("splash_world_build")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "splash_world-game", root / "b" / "splash_world-game"
def test_the_rom_is_the_same_in_two_builds_and_pinned(built):
    a, b = built
    assert sha(a / "splash_world-game.nes") == sha(b / "splash_world-game.nes")
    assert sha(a / "splash_world-game.nes").startswith(SPLASH_WORLD_GAME_SHA256_PREFIX)
def test_the_ram_fits_and_the_splash_code_is_linked(built):
    s = segment_sizes(built[0] / "splash_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "splash_world-game.lbl")
    assert "sp_dir" in syms and "sp_dmg" in syms
def test_without_the_two_fields_no_splash_code_is_linked(tmp_path, built):
    proj = tmp_path / "splash_world"
    shutil.copytree(PROJECT, proj)
    (proj / "config" / "projectiles.yaml").write_text("projectiles:\n  - {name: boom, motion: straight, speed: 48, sprite: spark, detonation: {radius: 1}}\n")
    code, err = run(proj, tmp_path / "out")
    assert code == 0, err
    d = tmp_path / "out" / "splash_world-game"
    assert "sp_dir" not in symbols(d / "splash_world-game.lbl")
    assert (d / "splash_world-game.nes").read_bytes() != (built[0] / "splash_world-game.nes").read_bytes()
def test_make_splash_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
