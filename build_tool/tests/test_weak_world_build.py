"""Task 29 part C3 (R63), reworked 2026-12: weak walls in a full --game build of a copy of games/mage (named `mage`; its `cracked` Metatile is weak, broken_to wall by fireball, and stands in Room start).
The fixtures games/weak_world and games/fireball_world were removed because games/mage covers weak walls, so the ROM pin of weak_world and the test of its generator are gone. Covers: two equal builds
of the copy, the RAM budget, -D WEAK linked (weak_hit, weak_by, weak_to), the Save_Record size (the `abilities` field grows with the weak regions), and a copy without the `weak` entry (no weak code is
linked, the Save_Record is smaller). No emulator (test_harness/tests/test_mage_wall.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "mage"
WEAK = ", weak: {broken_to: wall, by: fireball}"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
def constant(built, name):
    return int(re.search(rf"#define {name}\s+(\d+)", (built / "generated" / "save_record.h").read_text()).group(1))
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("weak_mage_build")
    for name in ("a", "b"):
        proj = root / name / "src" / "mage"
        shutil.copytree(PROJECT, proj)
        assert build_project(proj, root / name / "out", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "out" / "mage-game", root / "b" / "out" / "mage-game"
def test_the_rom_is_the_same_in_two_builds(built):
    a, b = built
    assert sha(a / "mage-game.nes") == sha(b / "mage-game.nes")
def test_the_ram_fits_and_the_weak_code_is_linked(built):
    s = segment_sizes(built[0] / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    syms = symbols(built[0] / "mage-game.lbl")
    assert "weak_hit" in syms and "_weak_by" in syms and "_weak_to" in syms
def test_the_save_record_holds_the_weak_regions_in_the_abilities_field(built):
    assert constant(built[0], "WEAK_COUNT") == 1 and constant(built[0], "SAVE_SIZE_ABILITIES") >= 3
def test_without_a_weak_metatile_no_weak_code_is_linked(tmp_path, built):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    path = proj / "config" / "metatiles.yaml"
    assert WEAK in path.read_text()
    path.write_text(path.read_text().replace(WEAK, ""))
    assert "weak:" not in path.read_text()
    code, err = run(proj, tmp_path / "out")
    assert code == 0, err
    d = tmp_path / "out" / "mage-game"
    syms = symbols(d / "mage-game.lbl")
    assert "weak_hit" not in syms and "_weak_by" not in syms and "_weak_to" not in syms
    assert constant(d, "SAVE_SIZE_ABILITIES") < constant(built[0], "SAVE_SIZE_ABILITIES") and constant(d, "SAVE_RECORD_SIZE") < constant(built[0], "SAVE_RECORD_SIZE")
    assert "WEAK_COUNT" not in (d / "generated" / "save_record.h").read_text()
    assert (d / "mage-game.nes").read_bytes() != (built[0] / "mage-game.nes").read_bytes()
