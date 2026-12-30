"""Task 13A.13 part C1: the Tile_Animation demo ROM (`nesbuild build games/anim_demo --anim-tiles`: the tour code base, whose main loop calls anim_tick; decision 5 of
docs/spec-proposals/anim-tiles-13a.md). Checks: the ROM builds under build/anim_demo-animtiles/, two builds are byte-identical and match the pin, the 4 byte rows of `area_chr_table`
(Harbor: 4 frames, frame_time 8; Forge: 3 frames, frame_time 20), the animation CHR bytes of the Build_Report, the symbols of the tick, the RAM, the Metatiles that use the animated Tiles
(128 to 255), the tour ROM of the same code base without the option keeps its pin, and build_tool/scripts/make_anim_demo.py writes the files of games/anim_demo. No emulator
(test_harness/tests/test_anim_demo.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import subprocess
import sys
import pytest
import yaml
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from build_helpers import RAM_LIMIT, segment_sizes, sha, symbols
from build_helpers import TOUR_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "anim_demo"
MAKE_ANIM_DEMO = REPO_ROOT / "build_tool" / "scripts" / "make_anim_demo.py"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the animation demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
ANIM_DEMO_SHA256_PREFIX = "9aab004f"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: e42d0e90; task 13A.13 part C1: the first pin of the ROM
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("anim_demo")
    out = []
    for name in ("a", "b"):
        o = io.StringIO()
        assert build_project(PROJECT, root / name, anim_tiles=True, out=o, err=io.StringIO()) == 0
        out.append(o.getvalue())
    return root / "a" / "anim_demo-animtiles", root / "b" / "anim_demo-animtiles", out[0]
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b, _ = built
    assert sha(a / "anim_demo-animtiles.nes") == sha(b / "anim_demo-animtiles.nes")
    assert sha(a / "anim_demo-animtiles.nes").startswith(ANIM_DEMO_SHA256_PREFIX)
def test_the_area_chr_table_has_the_frame_count_and_frame_time_of_each_area(built):
    table = (built[0] / "data" / "area_chr_table.bin").read_bytes()
    assert len(table) == 8
    assert (table[2], table[3]) == (4, 8)           # Harbor: the tileset's second bank and 3 files, one step every 8 passes
    assert (table[6], table[7]) == (3, 20)          # Forge: 2 files, one step every 20 passes
    assert table[0] == 8 and table[1] == table[0] + 4 + 2 * 3 and table[4] % 2 == 0 and table[4] > table[1]     # Harbor: 2 KB x 2 banks and 3 frame banks, then its sprite window; Forge follows, R0 even
def test_the_build_report_has_one_animation_line_per_area_and_the_tick_is_linked(built):
    a, _, text = built
    assert "Tile_Animation CHR bytes, Area Harbor" in text and "6144" in text.split("Area Harbor", 1)[1].splitlines()[0]
    assert "Tile_Animation CHR bytes, Area Forge" in text and "4096" in text.split("Area Forge", 1)[1].splitlines()[0]
    sym = symbols(a / "anim_demo-animtiles.lbl")
    assert {"_anim_tick", "_anim_timer", "_tour_run"} <= set(sym)
    s = segment_sizes(a / "anim_demo-animtiles.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_the_metatiles_use_animated_tiles_and_the_areas_have_other_frame_times():
    metatiles = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
    used = {t for m in metatiles for t in m["tiles"] if t >= 128}
    assert used == set(range(128, 136))
    areas = yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())["areas"]
    assert [a["tile_animation"]["frame_time"] for a in areas] == [8, 20] and [len(a["tile_animation"]["frames"]) for a in areas] == [3, 2]
    assert len(areas) == 2 and [len(a["rooms"]) for a in areas] == [2, 1]
def test_the_tour_rom_of_the_same_code_base_keeps_its_pin(tmp_path):
    assert build_project(REPO_ROOT / "games" / "tour", tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "tour-tour" / "tour-tour.nes").startswith(TOUR_SHA256_PREFIX)
def test_make_anim_demo_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE_ANIM_DEMO), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
