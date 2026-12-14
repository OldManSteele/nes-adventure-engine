"""Task 13.1 part C1: the HUD demo ROM (`nesbuild build games/hud_demo --hud`) boots, keeps the HUD_Band unscrolled, draws the stripes without the "ROOM n" text of the other ROMs, and
fades between its two Rooms. One emulator run (test_harness/lua/hud_boot.lua, with scroll_check.lua before it): the PPU scroll check of the Playfield scroll split runs on every frame of the
first 600 and more (rows 0 to 3 at scroll (0, 0), the HUD bank in R0, the split on scanline 30), the nametable rows are read at the boot and after each Fade_Transition (the Door `gate`, yard to
cellar and back, Area_Intro included). Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from harness.hud_model import GAME_ID, HUD, HUD_DEMO
HARNESS_DIR = Path(__file__).resolve().parents[1]
emulator = pytest.mark.emulator
AREA_R0, AREA_R1 = 8, 10        # the CHR banks of the Area in the view-only code base (the tour and the HUD demo are built on it), as viewer_tour.lua
MIN_FRAMES = 600
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("hud_boot")
    assert build_project(HUD_DEMO, root / "build", hud=True) == 0
    out = root / "build" / f"{HUD_DEMO.name}-hud"
    cells = [row * 32 + e["x"] + c for k, e in [*HUD["elements"].items(), *[("icon", i) for i in HUD["icons"]]] if k != "message_line" for row in range(e["y"], e["y"] + e.get("height", 1)) for c in range(e.get("width", 1))]
    body = (f"local AREA_R0, AREA_R1 = {AREA_R0}, {AREA_R1}\nlocal ELEM = {{{','.join(f'[{c}]=true' for c in sorted(set(cells)))}}}\n" + (HARNESS_DIR / "lua" / "scroll_check.lua").read_text() + "\n" + (HARNESS_DIR / "lua" / "hud_boot.lua").read_text())
    result = run_rom(out / f"{GAME_ID}-hud.nes", load_symbols(out / f"{GAME_ID}-hud.lbl"), body, timeout_s=250, allow_lag=True)     # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def value(run, key):
    return [int(v) for v in run.info[key].split(",")]
@emulator
def test_the_rom_boots_into_room_0_and_runs_the_loop(run):
    state, frames, room, ph_state, x, y = value(run, "boot")
    assert state == 1 and frames > 60 and room == 0 and ph_state == 0
    assert (x, y) == (96, 152)           # the Entry_Position of starting_state.yaml
@emulator
def test_rows_0_to_3_are_unscrolled_in_the_split_for_at_least_600_frames(run):
    frames, checked, intro = (int(run.info[k]) for k in ("frames", "sc_frames", "intro_frames"))
    assert frames >= MIN_FRAMES and intro > 0                 # the run has both Fade_Transitions with their Area_Intro (the Playfield part of the check is off there: the intro shows the HUD bank)
    assert checked + intro >= frames - 31                     # every other frame from the 30th has the full check; SC.report fails the run on any error
@emulator
def test_the_band_has_the_stripes_and_no_room_text_at_the_boot_and_after_each_fade(run):
    for key in ("boot", "cellar", "yard_back"):
        assert value(run, "row2_" + key) == [0], key         # no "ROOM n" and no status line: row 2 holds only the HUD elements (part C2 on; test_hud_name_health.py checks them)
        assert value(run, "bad_" + key) == [0], key          # rows 0, 1 and 3: the two stripe Tiles (row 3 outside the Health bar)
@emulator
def test_the_door_fades_to_the_other_room_and_back(run):
    assert value(run, "room_after_door") == [2]
    assert value(run, "room_after_back") == [0]
