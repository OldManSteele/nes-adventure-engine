"""Task 2.6: the PPU scroll check (test_harness/lua/scroll_check.lua) is itself tested (R45.14, design 8 P36).
The check must pass on a correct ROM, and must fail, with a message that names the fault, when
  * the HUD is scrolled (during the NMI, or while the HUD is drawn),
  * the Playfield is left unscrolled (the Camera does not reach the PPU),
  * the second split of a Vertical_Scrolling Room is missing or one scanline off.
The ROM is the spike ROM; the faults are RAM writes (the latched split values of split.s) and PPU register writes
made from Lua at the end of the NMI, as in tasks 2.4 and 2.5. The check is attached with one call and reads the Camera
through the symbols camera_x, camera_y, camera_nt and spl_d.
"""
import re
from pathlib import Path
import pytest
pytestmark = pytest.mark.emulator
from harness import load_symbols, run_rom
from nesbuild.spike import build_spike

SCROLL_CHECK = (Path(__file__).resolve().parents[1] / "lua" / "scroll_check.lua").read_text()
CFG = "{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = 4, area_r1 = 6, camera = 'symbols', active = ACTIVE }"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("sccheck"))
    return out.rom, load_symbols(out.label_file)


BODY = r"""
@SCROLL@
local FRAMES, FAULT = @FRAMES@, "@FAULT@"
local lcg = 11
local function rnd(n) lcg = (lcg * 1103515245 + 12345) % 2147483648; return (lcg >> 8) % n end
local PPU_SCROLL = 0x2005
local function ppu_write(a, v) emu.write(a, v, emu.memType.nesMemory) end
@SETUP@
-- faults that act at the end of the NMI, before the check looks (NMI_FAULT) or after it (LATE_FAULT)
if FAULT == "hud_scrolled_nmi" then
  on_exec("split_nmi_done", function()
    if ACTIVE() then ppu_write(PPU_SCROLL, 5); ppu_write(PPU_SCROLL, 0x10) end
  end)
end
local SC = scroll_check(@CFG@)
on_exec("split_nmi_done", function()
  if not ACTIVE() then return end
  if FAULT == "hud_scrolled_irq" then ppu_write(PPU_SCROLL, 5); ppu_write(PPU_SCROLL, 0x10) end
  if FAULT == "playfield_unscrolled" then
    wr8("spl_x", 0); wr8("spl_y", 0); wr8("spl_lo", 0); wr8("spl_hi", 0)
  end
  if FAULT == "playfield_x_unscrolled" then wr8("spl_x", 0) end
  if FAULT == "second_missing" then wr8("spl_en", 0); wr8("spl_d1", 0) end
  if FAULT == "second_early" and rd8("spl_d") >= 2 then wr8("spl_n", rd8("spl_n") - 1) end
  if FAULT == "second_late" and rd8("spl_d") >= 2 then wr8("spl_n", rd8("spl_n") + 1) end
  if FAULT == "d1_late" and rd8("spl_d") == 1 then wr8("split_delay_d1", rd8("split_delay_d1") + 23) end
end)
at_frame(FRAMES, function()
  SC.report(expect_true)
  expect_true("the check looked at frames", SC.stats.frames > 100, "frames " .. SC.stats.frames)
  info("sc_frames", SC.stats.frames); info("sc_nerr", SC.nerr)
  info("sc_second_irq", SC.stats.second_irq); info("sc_second_d1", SC.stats.second_d1); info("sc_no_second", SC.stats.no_second)
  finish()
end)
"""

# the spike picture with a Camera chosen at random (task 2.3 mode): no Room, no second split
PLAIN = r"""
local function ACTIVE() return frame_number() >= 20 end
at_frame(10, function() wr8("t_split_mode", 1); wr8("t_frame_mode", 1) end)
on_exec("frame_begin", function()
  if frame_number() < 19 then return end
  wr8("camera_x", rnd(256)); wr8("camera_y", 32 + rnd(140)); wr8("camera_nt", rnd(2))
end)
"""
# Horizontal_Scrolling Room (task 2.4): the Player runs right, the Camera follows
HROOM = r"""
local function ACTIVE() return rd8("room_ready") == 1 and frame_number() >= 20 end
at_frame(10, function() wr16("t_room_start", 0); wr8("t_room_mode", 1); wr8("t_frame_mode", 1) end)
on_exec("frame_begin", function() if rd8("room_ready") == 1 then wr8("t_player_dx", 3) end end)
"""
# Vertical_Scrolling Room (task 2.5): the Camera is held where the window reaches the wrap point after D scanlines
VROOM = r"""
local function ACTIVE() return rd8("room_ready") == 1 and frame_number() >= 20 end
local D = @D@
-- ring pixel c = camera + 16 * origin = 448 - D, with the Camera in 160 to 175 (a 16-pixel step per origin)
local CAM = 160 + ((448 - D - 160) % 16)
local ORIGIN = (448 - D - CAM) // 16
at_frame(10, function() wr16("t_room_start", CAM + 128); wr8("t_ring_origin", ORIGIN); wr8("t_room_mode", 2); wr8("t_frame_mode", 1) end)
on_exec("frame_begin", function() if rd8("room_ready") == 1 then wr8("t_player_dx", 0) end end)
"""
# the same Room, Camera on the move
VMOVE = r"""
local function ACTIVE() return rd8("room_ready") == 1 and frame_number() >= 20 end
at_frame(10, function() wr16("t_room_start", 0); wr8("t_ring_origin", 9); wr8("t_room_mode", 2); wr8("t_frame_mode", 1) end)
on_exec("frame_begin", function() if rd8("room_ready") == 1 then wr8("t_player_dx", 5) end end)
"""


def run(built, setup, *, fault="", frames=200, d=0):
    rom, sym = built
    body = (BODY.replace("@SCROLL@", SCROLL_CHECK).replace("@SETUP@", setup.replace("@D@", str(d)))
            .replace("@CFG@", CFG).replace("@FRAMES@", str(frames)).replace("@FAULT@", fault))
    return run_rom(rom, sym, body, timeout_s=120)


def failures(result):
    """name -> (frames, first detail) of every failed scroll check line."""
    out = {}
    for f in result.failed:
        m = re.fullmatch(r"(.+): (\d+) frames, first: (.*)", f)
        if m:
            out[m.group(1)] = (int(m.group(2)), m.group(3))
    return out


# ---- positive runs: a correct ROM passes, on every Room type ----
@pytest.mark.parametrize("setup,name", [(PLAIN, "plain"), (HROOM, "horizontal")])
def test_check_passes_on_a_correct_rom_without_second_split(built, setup, name):
    result = run(built, setup)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["sc_no_second"]) > 100 and int(result.info["sc_second_irq"]) == 0


@pytest.mark.parametrize("d", [1, 2, 148, 207])
def test_check_passes_on_a_vertical_room_with_the_second_split(built, d):
    result = run(built, VROOM, d=d)
    assert result.ok, (d, result.failed, result.output[-1500:])
    seen = int(result.info["sc_second_d1" if d == 1 else "sc_second_irq"])
    assert seen > 100, (d, result.info)


def test_check_passes_on_a_moving_vertical_room_and_sees_both_kinds_of_frame(built):
    result = run(built, VMOVE, frames=300)
    assert result.ok, (result.failed, result.output[-1500:])
    assert int(result.info["sc_second_irq"]) > 0 and int(result.info["sc_no_second"]) > 0


# ---- negative runs: the check must fail, with the message of the fault ----
def test_scrolled_hud_after_the_nmi_is_detected(built):
    result = run(built, PLAIN, fault="hud_scrolled_nmi")
    f = failures(result)
    assert not result.ok
    assert re.fullmatch(r"\d+", str(f["HUD scroll is (0,0) after the NMI"][0]))
    assert f["HUD scroll is (0,0) after the NMI"][1] == "t=0040 x=5"
    assert f["HUD scroll is (0,0) while the HUD is drawn"][1] == "t=0040 x=5"


def test_scrolled_hud_while_it_is_drawn_is_detected(built):
    result = run(built, PLAIN, fault="hud_scrolled_irq")
    f = failures(result)
    assert not result.ok
    assert "HUD scroll is (0,0) after the NMI" not in f      # the check ran first: only the IRQ-time check sees it
    assert f["HUD scroll is (0,0) while the HUD is drawn"][1] == "t=0040 x=5"


@pytest.mark.parametrize("setup", [PLAIN, HROOM])
def test_unscrolled_playfield_is_detected(built, setup):
    result = run(built, setup, fault="playfield_unscrolled")
    f = failures(result)
    assert not result.ok
    first = f["Playfield scroll address equals the Camera"][1]
    assert re.fullmatch(r"v=0000 want [0-9A-F]{4}", first), first
    assert "Playfield temporary address equals the Camera" in f


def test_unscrolled_fine_x_is_detected(built):
    result = run(built, PLAIN, fault="playfield_x_unscrolled")
    f = failures(result)
    assert not result.ok
    assert re.fullmatch(r"x=0 want [1-7]", f["Playfield fine X equals the Camera"][1])


@pytest.mark.parametrize("d", [2, 148])
def test_missing_second_split_is_detected(built, d):
    result = run(built, VROOM, fault="second_missing", d=d)
    f = failures(result)
    assert not result.ok
    assert f["the second split runs once when the window reaches the wrap point"][1] == f"distance {d} events 0"


def test_missing_second_split_at_distance_one_is_detected(built):
    result = run(built, VROOM, fault="second_missing", d=1)
    f = failures(result)
    assert not result.ok
    assert f["the second split runs once when the window reaches the wrap point"][1] == "distance 1 events 0"


@pytest.mark.parametrize("fault,want", [("second_early", -1), ("second_late", 1)])
def test_second_split_one_scanline_off_is_detected(built, fault, want):
    result = run(built, VROOM, fault=fault, d=148)
    f = failures(result)
    assert not result.ok
    line = 30 + 148 + want
    assert f["second IRQ fires on scanline 30 + distance"][1] == f"scanline {line} want 178"
    assert f["second write on the last scanline before the wrap (31 + distance)"][1] == f"scanline {line + 1} want 179"


def test_second_write_one_scanline_late_at_distance_one_is_detected(built):
    result = run(built, VROOM, fault="d1_late", d=1)
    f = failures(result)
    assert not result.ok
    assert f["second write on the last scanline before the wrap (31 + distance)"][1] == "scanline 33 want 32"
