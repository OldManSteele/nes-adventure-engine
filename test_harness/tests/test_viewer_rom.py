"""Task 7.9, part A: the ROM that `nesbuild build <project>` writes boots in headless Mesen (R2.3, R9.1; design 2.2, 2.4).
The ROM is built from a complete fixture game (the `valid_game` fixture with Rooms of legal size, see build_tool/tests/test_determinism.py)
because games/template cannot build a ROM before part B. The Lua check (lua/viewer_check.lua) writes nothing to the ROM: it checks that the
main loop runs, that the HUD_Band is drawn (the stripe Tiles of the HUD bank), and that the palettes in the PPU are the ones of
config/areas.yaml. A second ROM with another backdrop colour must show another backdrop colour in the blank part of the HUD_Band.
Part C: the Rooms are drawn and the tour runs; test_viewer_tour.py checks that. This file keeps the boot checks.
Part B: the same boot check also runs on the ROM of games/template (palettes equal its areas.yaml).
Needs cc65 and Mesen like the other harness tests."""
import re
import sys
from pathlib import Path

import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HARNESS_DIR.parent / "build_tool" / "tests"))
from test_determinism import FIXED, write_project          # noqa: E402  (the fixture project writer of the build tests)

VIEWER_CHECK = (HARNESS_DIR / "lua" / "viewer_check.lua").read_text()
FRAMES = 90
emulator = pytest.mark.emulator


def build_rom(root: Path, **spec):
    project = write_project(root / "game", {**FIXED, **spec}, 0, scramble=False)
    assert build_project(project, root / "build") == 0
    out = root / "build" / "game"
    return out / "sample_game.nes", load_symbols(out / "sample_game.lbl"), project


def expected_palettes(project: Path):
    area = yaml.safe_load((project / "config" / "areas.yaml").read_text())["areas"][0]
    background = [b for pal in area["background_palettes"] for b in (area["backdrop"], *pal)]
    sprite = [b for pal in area["sprite_palettes"] for b in (area["backdrop"], *pal)]
    return area["backdrop"], background, sprite


def lua_body(project: Path) -> str:
    backdrop, background, sprite = expected_palettes(project)
    lists = lambda xs: "{" + ",".join(str(x) for x in xs) + "}"      # noqa: E731
    return (f"VIEWER_FRAMES = {FRAMES}\nEXPECT_BACKDROP = {backdrop}\nEXPECT_BG = {lists(background)}\nEXPECT_SPRITE = {lists(sprite)}\n"
            + VIEWER_CHECK)


def run_viewer(rom, sym, project):
    # allow_lag: the boot frames that fill the nametables lag by design; viewer_check.lua checks that no lag frame follows.
    return run_rom(rom, sym, lua_body(project), timeout_s=120, allow_lag=True)


@emulator
def test_the_rom_boots_reaches_the_main_loop_and_shows_the_backdrop_and_palettes_of_areas_yaml(tmp_path):
    rom, sym, project = build_rom(tmp_path)
    result = run_viewer(rom, sym, project)
    assert result.ok, (result.failed, result.output[-800:])
    assert {"viewer_state", "viewer_frames", "area_table", "room_dir", "metatile_table"} <= sym.keys()


@emulator
def test_another_backdrop_colour_in_areas_yaml_shows_another_backdrop_colour_in_the_HUD_band(tmp_path):
    first = build_rom(tmp_path / "a", backdrop=15, color=1)
    second = build_rom(tmp_path / "b", backdrop=33, color=1)
    a, b = run_viewer(*first), run_viewer(*second)
    assert a.ok and b.ok, (a.failed, b.failed)
    assert re.fullmatch(r"\d+", a.info["backdrop_pixel"]) and a.info["backdrop_pixel"] != b.info["backdrop_pixel"]


@emulator
def test_the_template_rom_boots_reaches_the_main_loop_and_has_the_palettes_of_its_areas_yaml(tmp_path):
    template = HARNESS_DIR.parent / "games" / "template"
    assert build_project(template, tmp_path / "build") == 0
    out = tmp_path / "build" / "template"
    result = run_viewer(out / "template.nes", load_symbols(out / "template.lbl"), template)
    assert result.ok, (result.failed, result.output[-800:])
