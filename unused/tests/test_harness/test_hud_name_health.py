"""Task 13.1 part C2: the HUD Health bar of the --hud ROM (`nesbuild build games/hud_demo --hud`; engine/src/hud_a.s, hud.c, hud.h; R45.2, R45.3, R45.13). The player name that this part also drew
was removed with naming the Player (docs/spec-proposals/feature-removals.md decision 12); the file keeps its name because the other HUD tests import from it.
One emulator run (test_harness/lua/hud_name_health.lua, with scroll_check.lua before it) records the nametable Tiles of rows 2 and 3 after the Room load, after Health pokes, after real
damage (B) and heal (START, then B), after a change of the maximum Health, and after each Fade_Transition (and on every frame of it). The expected Tiles are computed here
from config/hud.yaml and starting_state.yaml by a model that does not use the Engine's method (it tests every segment against `i * segment_size`; the Engine counts with subtraction): row 2
holds the PLAYER label and the bar (since task 13A.12; the Main_Weapon's 2 x 2 icon and a blank Weapon_Meter in columns 1 to 4), row 3 holds the stripe Tiles $7E/$7F by column parity where nothing is drawn, the bar is one Tile per segment (full = `tile`,
empty = `tile + 1`, no segment = the space Tile). Also: the PPU buffer never holds more than its 125 bytes and the HUD never queues more than the 40 units that Streaming leaves, on every
frame of a 600+ frame session; the cycles of hud_update (design 3.4 HUD row, 800); a nearly full ring leaves the bar dirty; the writer hud_queue from a RAM and a ROM source.
Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import math
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from harness.hud_model import ABILITY_IDS, GAME_ID, HUD_DEMO, SPECIAL_ITEMS, expected, font, icon_extra     # noqa: F401  (the model moved to harness/hud_model.py in part G; the names stay here for the other HUD tests)
HARNESS_DIR = Path(__file__).resolve().parents[1]
emulator = pytest.mark.emulator
AREA_R0, AREA_R1 = 8, 10
HUD = yaml.safe_load((HUD_DEMO / "config" / "hud.yaml").read_text())
START = yaml.safe_load((HUD_DEMO / "config" / "starting_state.yaml").read_text())
MAX_HEALTH = START["max_health"]
STRIPE = 0x7E
HUD_ROW_CYCLES = 800            # design 02-runtime-and-video.md section 3.4, "HUD build"
RING_CAP = 125                  # PPU_BUF_SIZE 128 with one slot empty
HUD_UNITS_CAP = 40              # PPU_FLUSH_BUDGET 80 minus PPU_STREAM_COST 40
def full_segments(tiles):
    b = HUD["elements"]["health_bar"]
    row = tiles[(b["y"] - 2) * 32 + b["x"]: (b["y"] - 2) * 32 + b["x"] + b["width"]]
    return sum(1 for t in row if t == b["tile"])
def snapshot(run, key):
    head, tiles = run.info["s_" + key].split("|")
    health, max_health = (int(v) for v in head.split(","))
    return health, max_health, [int(t) for t in tiles.split(",")]
def build_and_run(root, project, lua, timeout_s):
    assert build_project(project, root / "build", hud=True) == 0
    out = root / "build" / f"{project.name}-hud"
    body = f"local AREA_R0, AREA_R1 = {AREA_R0}, {AREA_R1}\n" + (HARNESS_DIR / "lua" / "scroll_check.lua").read_text() + "\n" + lua
    result = run_rom(out / f"{GAME_ID}-hud.nes", load_symbols(out / f"{GAME_ID}-hud.lbl"), body, timeout_s=timeout_s, allow_lag=True)     # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return build_and_run(tmp_path_factory.mktemp("hud_nh"), HUD_DEMO, "local QUICK = false\n" + (HARNESS_DIR / "lua" / "hud_name_health.lua").read_text(), 280)
def check(run, key, health=None, max_health=MAX_HEALTH, extra=None):
    h, m, tiles = snapshot(run, key)
    if health is not None:
        assert h == health, (key, h)
    assert m == max_health
    assert tiles == expected(h, m, extra=extra), (key, h, m)
    assert int(run.info["b_" + key]) == 0, key                  # rows 0 and 1: only the stripes
    return h, tiles
@emulator
def test_the_room_load_draws_a_full_bar(run):
    h, tiles = check(run, "boot", health=MAX_HEALTH)
    assert full_segments(tiles) == MAX_HEALTH // HUD["elements"]["health_bar"]["segment_size"]
    assert run.info["boot_room"] == "0" and run.info["boot_dirty"] == "0"          # drawn by the Room load itself: nothing left to queue
@emulator
@pytest.mark.parametrize("health,full", [(22, 5), (21, 5), (20, 4), (1, 1), (0, 0), (50, 10)])
def test_a_segment_that_holds_any_health_counts_as_full(run, health, full):
    h, tiles = check(run, f"hp{health}", health=health)
    assert full == math.ceil(health / HUD["elements"]["health_bar"]["segment_size"])
    assert full_segments(tiles) == full
    b = HUD["elements"]["health_bar"]
    row = tiles[(b["y"] - 2) * 32 + b["x"]:][: b["width"]]
    assert row[full:] == [b["tile"] + 1] * (b["width"] - full)                   # the empty segment is the Tile after `tile`
@emulator
def test_damage_and_heal_with_the_controls_redraw_the_bar(run):
    assert check(run, "damage")[0] == MAX_HEALTH - 5                           # B: 5 damage
    assert check(run, "heal")[0] == MAX_HEALTH                                 # START then B: heal 5 (back to full)
    assert check(run, "heal_clamp")[0] == MAX_HEALTH                           # the heal action at full Health stays at the maximum
@emulator
def test_a_new_maximum_health_redraws_the_bar_with_fewer_segments(run):
    h, tiles = check(run, "max30", health=30, max_health=30)
    assert full_segments(tiles) == 6
    b = HUD["elements"]["health_bar"]
    row = tiles[(b["y"] - 2) * 32 + b["x"]:][: b["width"]]
    assert row[6:] == [0] * 4                                                  # no segment: the space Tile
    check(run, "max50", health=50)
@emulator
def test_the_hud_is_complete_on_every_frame_of_a_fade_and_after_it(run):
    assert int(run.info["fade_frames"]) > 30
    assert int(run.info["fade_distinct"]) == 1                                  # rows 2 and 3 never changed during either Fade_Transition (R45.2)
    fade = [int(t) for t in run.info["fade_rows"].split(",")]
    assert fade == expected(30, MAX_HEALTH)
    check(run, "cellar", health=30)
    check(run, "yard_back", health=30)
@emulator
def test_the_ppu_buffer_and_the_hud_units_stay_inside_their_caps_for_600_frames(run):
    assert int(run.info["frames"]) >= 600
    assert int(run.info["max_ring"]) <= RING_CAP
    assert 0 < int(run.info["max_units"]) <= HUD_UNITS_CAP                       # R45.13: the 40 units that a Streaming column leaves
    assert int(run.info["max_nmi_bytes"]) <= 80 - 6                              # the NMI flush budget
    frames, checked, intro = (int(run.info[k]) for k in ("frames", "sc_frames", "intro_frames"))
    assert checked + intro >= frames - 31                                        # the unscrolled HUD_Band check of part C1 on every frame
@emulator
def test_an_element_that_does_not_fit_the_ring_stays_dirty_for_the_next_frame(run):
    assert run.info["squeeze_dirty"] == "1" and run.info["squeeze_units"] == "0"   # the Health bit still set, no units spent, nothing queued
    check(run, "after_squeeze", health=25)                                      # the next frame drew the bar
@emulator
def test_entries_that_wrap_the_end_of_the_ring_are_drawn_whole(run):
    check(run, "wrap_delta", health=20)                     # 6 segments from index 127 on: through the ring index step
    check(run, "wrap_whole", health=40, max_health=40)      # the whole bar from index 123 on
    check(run, "wrap_restore", health=50)
@emulator
def test_the_writer_queues_from_a_ram_or_a_rom_pointer_and_returns_0_when_the_ring_has_no_room(run):
    b = HUD["elements"]["health_bar"]
    rom = [b["x"], b["y"], b["width"], b["segment_size"]]       # bytes 4 to 7 of the `hud` table (hud.py layout)
    check(run, "writer", extra={20: font("HERO"), 25: rom})  # row 2 columns 20 to 23 (RAM) and 25 to 28 (ROM); the third call (ring nearly full) drew nothing at column 28 + 32
    assert run.info["q_ram"] == "1" and run.info["q_rom"] == "1" and run.info["q_full"] == "0"
@emulator
def test_the_segments_that_change_are_the_only_ones_sent_and_the_bar_stays_exact(run):
    check(run, "seg_delta", health=35)
    check(run, "seg_inside", health=34)                 # 35 and 34 are both 7 segments: nothing was queued, the picture is the same
    check(run, "bar", health=45, max_health=45)
    check(run, "full", health=40)
@emulator
def test_the_redraw_cycles_are_inside_the_design_hud_row(run):
    cyc = {k: int(run.info["cyc_" + k]) for k in ("steady", "inside", "health", "bar", "full")}
    print("hud_update cycles (jsr and rts included):", cyc)
    for kind in ("health", "bar", "full"):
        assert cyc[kind] <= HUD_ROW_CYCLES, kind       # design 3.4 "HUD build": 800 cycles; "bar" and "full" are the whole bar after a new maximum
    assert cyc["steady"] <= 100 and cyc["inside"] <= 400
    assert cyc["steady"] < cyc["health"] < cyc["bar"] and cyc["health"] < cyc["full"]
