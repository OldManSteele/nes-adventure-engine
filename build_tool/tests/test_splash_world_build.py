"""Task 30 part B2 (R62): splash damage in a build of a copy of games/mage (the fixture games/splash_world and its generator were removed 2026-12 because games/mage covers splash). Two equal builds,
the RAM budget, -D SPLASH linked (sp_dir, sp_dmg), and a copy of the game whose projectiles have neither splash field has no splash symbols and a different ROM. No emulator
(test_harness/tests/test_mage_fire.py and test_mage_splash.py run the ROM). Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "mage"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_splash_build")
    for name in ("a", "b"):
        proj = root / name / "mage"
        shutil.copytree(PROJECT, proj)
        assert build_project(proj, root / name / "out", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "out" / "mage-game", root / "b" / "out" / "mage-game"
def test_the_rom_is_the_same_in_two_builds(built):
    a, b = built
    assert sha(a / "mage-game.nes") == sha(b / "mage-game.nes")
def test_the_ram_fits_and_the_splash_code_is_linked(built):
    s = segment_sizes(built[0] / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "mage-game.lbl")
    assert "sp_dir" in syms and "sp_dmg" in syms
def test_without_the_two_fields_no_splash_code_is_linked(tmp_path, built):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    f = proj / "config" / "projectiles.yaml"
    new, n = re.subn(r"(sprite: fireball_shot\n    )detonation: \{[^}]*\}", r"\1detonation: {fuse: 120, radius: 1}", f.read_text(), count=1)
    assert n == 1
    f.write_text(new)
    code, err = run(proj, tmp_path / "out")
    assert code == 0, err
    d = tmp_path / "out" / "mage-game"
    assert "sp_dir" not in symbols(d / "mage-game.lbl")
    assert (d / "mage-game.nes").read_bytes() != (built[0] / "mage-game.nes").read_bytes()
