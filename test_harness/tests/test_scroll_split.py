"""Task 2.3: the first Scroll_Split with the MMC3 IRQ (R45.10, R45.11, R45.12, design 4.2), in headless Mesen.

Layout under test: HUD in the top 32 scanlines (nametable rows 0-3, scroll (0, 0), HUD CHR bank pair), Playfield
below at the Camera position with the Area CHR bank pair. The IRQ fires on scanline 30 and its handler waits for
the horizontal blank of scanline 31 before it writes scroll and CHR banks (see docs/task-guides/task-02).

Every check runs on the real PPU state of Mesen (VRAM address, temporary address, fine X, mapper registers and
the rendered pixels), not on the ROM's own variables.
"""
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.emulator

from harness import load_symbols, run_rom
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

SCREENSHOT = REPO_ROOT / "docs" / "task-guides" / "task-02" / "images" / "2.3-split-line.png"

IRQ_LINE = 30           # the IRQ fires one scanline before the last HUD scanline (31)
LAST_HUD_LINE = 31


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("split"))
    return out.rom, load_symbols(out.label_file)


# One Lua body, configured by placeholders. It records what the PPU really received.
CHECK = r"""
local FRAMES, CAMERA, FAULT, SPLIT = @FRAMES@, "@CAMERA@", "@FAULT@", @SPLIT@
local LATCH_OV, DELAY_OV, PIXELS = @LATCH_OV@, @DELAY_OV@, @PIXELS@
local HUD_R0, AREA_R0, AREA_R1 = 0, 4, 6      -- R1 holds the Area bank all frame; only R0 is switched
local START = 20
local lcg = 7
local function rnd(n) lcg = (lcg * 1103515245 + 12345) % 2147483648; return (lcg >> 8) % n end

local exp = nil
local errs = {}
local function bad(name, detail)
  if not errs[name] then errs[name] = { n = 0, first = detail } end
  errs[name].n = errs[name].n + 1
end
local n_nmi, n_irq, n_win = 0, 0, 0
local first_min, first_max, last_max = 9999, -1, -1
local irq_cycles_max, nmi_split_max = 0, 0
local irq_at, nmi_at = 0, 0
local hash = 0
local function mix(v) hash = (hash * 31 + v) % 4294967296 end

at_frame(10, function() wr8("t_split_mode", SPLIT); wr8("t_frame_mode", 1) end)

on_exec("frame_begin", function()
  local f = frame_number()
  if f >= 14 and LATCH_OV >= 0 then wr8("split_latch", LATCH_OV) end
  if f >= 14 and DELAY_OV >= 0 then wr8("split_delay", DELAY_OV) end
  if f < START - 1 then return end
  if CAMERA == "random" then
    wr8("camera_x", rnd(256)); wr8("camera_y", rnd(240)); wr8("camera_nt", rnd(4))
  else   -- the checked rows 32 to 100 stay inside nametable rows 4 to 29: y from 32 to 171
    wr8("camera_x", rnd(256)); wr8("camera_y", 32 + rnd(140)); wr8("camera_nt", rnd(2))
  end
end)

local nmi_start, nmi_total_max = 0, 0
on_exec("nmi", function() nmi_start = cycles() end)
on_exec("split_nmi", function() nmi_at = cycles() end)

on_exec("split_nmi_done", function()
  if frame_number() < START then return end
  local d = cycles() - nmi_at
  if d > nmi_split_max then nmi_split_max = d end
  if cycles() - nmi_start > nmi_total_max then nmi_total_max = cycles() - nmi_start end
  local st = emu.getState()
  n_nmi = n_nmi + 1
  local x, y, nt = rd8("camera_x"), rd8("camera_y"), rd8("camera_nt")
  exp = { x = x, y = y, nt = nt, fx = x & 7,
          v = ((y & 7) << 12) | ((nt & 3) << 10) | ((y & 0xF8) << 2) | (x >> 3) }
  if FAULT == "spl_x" then wr8("spl_x", (x ~ 1) & 255) end   -- a corrupted Camera copy
  if st["ppu.tmpVideoRamAddr"] ~= 0 or st["ppu.xScroll"] ~= 0 then
    bad("HUD scroll is (0,0) after the NMI", string.format("t=%04X x=%d", st["ppu.tmpVideoRamAddr"], st["ppu.xScroll"]))
  end
  if st["mapper.registers0"] ~= HUD_R0 or st["mapper.registers1"] ~= AREA_R1 then
    bad("HUD CHR banks set by the NMI", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
  end
  if not st["mapper.irqEnabled"] then bad("IRQ enabled by the NMI", "irqEnabled false") end
end)

on_exec("irq", function()
  irq_at = cycles()
  if exp == nil then return end
  local st = emu.getState()
  n_irq = n_irq + 1
  if st["ppu.scanline"] ~= @IRQ_LINE@ then bad("IRQ fires on the expected scanline", "scanline " .. st["ppu.scanline"]) end
  if st["ppu.tmpVideoRamAddr"] ~= 0 or st["ppu.xScroll"] ~= 0 then
    bad("HUD scroll is (0,0) while the HUD is drawn", string.format("t=%04X x=%d", st["ppu.tmpVideoRamAddr"], st["ppu.xScroll"]))
  end
  if st["mapper.registers0"] ~= HUD_R0 or st["mapper.registers1"] ~= AREA_R1 then
    bad("HUD CHR banks while the HUD is drawn", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
  end
end)


on_exec("irq_window_start", function()
  if exp == nil then return end
  local st = emu.getState()
  n_win = n_win + 1
  local line, dot = st["ppu.scanline"], st["ppu.cycle"]
  if line ~= @LAST_HUD_LINE@ then bad("window starts on the last HUD scanline", "scanline " .. line) end
  if dot < first_min then first_min = dot end
  if dot > first_max then first_max = dot end
  -- the first write ($2005, fine X) takes effect on the 4th cycle of its instruction, 9 dots after this point;
  -- it must come after dot 256, the last pixel of the scanline
  if dot + 9 < 257 then bad("fine X is written after the last visible pixel (dot 256)", "instruction starts at dot " .. dot) end
  mix(line * 512 + dot)
end)

on_exec("irq_window_end", function()
  if exp == nil then return end
  local st = emu.getState()
  local dot = st["ppu.cycle"]
  if dot > last_max then last_max = dot end
  if st["ppu.scanline"] ~= @LAST_HUD_LINE@ then bad("window ends on the last HUD scanline", "scanline " .. st["ppu.scanline"]) end
  if dot >= 321 then bad("all writes land before the first tile fetch of the next line (dot 321)", "dot " .. dot) end
  if st["ppu.videoRamAddr"] ~= exp.v then
    bad("Playfield scroll address equals the Camera", string.format("v=%04X want %04X", st["ppu.videoRamAddr"], exp.v))
  end
  if st["ppu.tmpVideoRamAddr"] ~= exp.v then
    bad("Playfield temporary address equals the Camera", string.format("t=%04X want %04X", st["ppu.tmpVideoRamAddr"], exp.v))
  end
  if st["ppu.xScroll"] ~= exp.fx then
    bad("Playfield fine X equals the Camera", "x=" .. st["ppu.xScroll"] .. " want " .. exp.fx)
  end
  if st["mapper.registers0"] ~= AREA_R0 or st["mapper.registers1"] ~= AREA_R1 then
    bad("Area CHR banks after the split", st["mapper.registers0"] .. "," .. st["mapper.registers1"])
  end
  mix(exp.v * 8 + exp.fx)
end)

on_exec("irq_exit", function()
  local d = cycles() - irq_at
  if d > irq_cycles_max then irq_cycles_max = d end
end)

local function check_pixels(f)
  local sb = emu.getScreenBuffer()
  local function px(row, x) return sb[row * 256 + x + 1] end
  local hud = px(31, 0)
  for r = 0, 31 do
    for x = 0, 255 do
      if px(r, x) ~= px(0, x) then bad("HUD rows 0-31 are unscrolled and identical", "row " .. r .. " x " .. x); return end
    end
  end
  local cls0, cls1
  for _, r in ipairs({ 32, 33, 40, 100 }) do
    for x = 0, 255 do
      local cls = ((exp.x + x) >> 3) & 1
      local p = px(r, x)
      if cls == 0 then cls0 = cls0 or p else cls1 = cls1 or p end
      local want = (cls == 0) and cls0 or cls1
      if p ~= want then bad("Playfield pixels start at the Camera on the first Playfield row", "row " .. r .. " x " .. x .. " camera x " .. exp.x); return end
      if p == hud then bad("Playfield row 32 uses the Area CHR banks", "row " .. r .. " x " .. x .. " camera x " .. exp.x); return end
    end
  end
  if cls0 == cls1 then bad("Area bank tiles differ", "same colour") end
end

local shot_done = false
on_frame(function(f)
  if f >= START + 3 and PIXELS and exp ~= nil then
    check_pixels(f)
    if not shot_done and f >= START + 40 then
      shot_done = true
      local png = emu.takeScreenshot()
      info("png", (png:gsub(".", function(c) return string.format("%02x", c:byte()) end)))
      info("png_camera", exp.x .. "," .. exp.y .. "," .. exp.nt)
    end
  end
  if f == FRAMES then
    local expected_frames = FRAMES - START
    expect_true("NMI latched the split every frame", n_nmi >= expected_frames - 2, "n_nmi " .. n_nmi .. " of " .. expected_frames)
    expect_true("IRQ ran every frame", n_irq >= expected_frames - 2, "n_irq " .. n_irq .. " of " .. expected_frames)
    expect_true("handler window reached every frame", n_win >= expected_frames - 2, "n_win " .. n_win)
    expect_eq("no lag frames", rd8("lag_count"), 0)
    for name, e in pairs(errs) do expect_true(name, false, e.n .. " frames, first: " .. e.first) end
    expect_true("no unexplained check failures", true)
    info("irq_count", rd8("irq_count"))
    info("window_first_dot_min", first_min); info("window_first_dot_max", first_max)
    info("window_last_dot_max", last_max)
    info("irq_handler_cycles_max", irq_cycles_max)
    info("nmi_split_cycles_max", nmi_split_max)
    info("nmi_total_cycles_max", nmi_total_max)
    expect_true("whole NMI including the split fits vblank (2273 cycles)", nmi_total_max < 2273, "cycles " .. nmi_total_max)
    info("const_latch", rd8("split_const_latch")); info("const_delay", rd8("split_const_delay"))
    info("state_hash", hash)
    finish()
    return true
  end
end)
"""


def body(*, frames=3600, camera="random", fault="", split=1, latch=-1, delay=-1, pixels=False):
    return (CHECK.replace("@FRAMES@", str(frames)).replace("@CAMERA@", camera).replace("@FAULT@", fault)
            .replace("@SPLIT@", str(split)).replace("@LATCH_OV@", str(latch)).replace("@DELAY_OV@", str(delay))
            .replace("@PIXELS@", "true" if pixels else "false").replace("@IRQ_LINE@", str(IRQ_LINE))
            .replace("@LAST_HUD_LINE@", str(LAST_HUD_LINE)))


def run(built, **kw):
    rom, sym = built
    return run_rom(rom, sym, body(**kw), timeout_s=400)


# ---- the Verify line: 3600 frames, HUD (0,0), Playfield equals the Camera, replay is deterministic ----

def test_3600_frames_hud_scroll_zero_and_playfield_equals_camera(built):
    first = run(built, frames=3620, camera="random")
    assert first.ok, (first.failed, first.output[-1500:])
    second = run(built, frames=3620, camera="random")
    assert second.ok, (second.failed, second.output[-1500:])
    assert first.info["state_hash"] == second.info["state_hash"]
    print("split figures:", {k: v for k, v in first.info.items() if k != "state_hash"})


# ---- the split line itself, seen in the rendered picture ----

def test_split_line_in_pixels_and_screenshot(built):
    result = run(built, frames=140, camera="fixed", pixels=True)
    assert result.ok, (result.failed, result.output[-1500:])
    png = bytes.fromhex(result.info["png"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    if not SCREENSHOT.exists():
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        SCREENSHOT.write_bytes(png)
    assert SCREENSHOT.read_bytes() == png, "the stored split-line screenshot differs from the emulator's picture"


# ---- negative cases: the checks must notice a broken split ----

def test_split_disabled_is_detected(built):
    result = run(built, frames=60, split=0)
    assert not result.ok
    assert any("IRQ" in f or "NMI latched" in f for f in result.failed), result.failed


def test_latch_one_too_high_is_detected(built):
    const = int(run(built, frames=40).info["const_latch"])
    result = run(built, frames=60, latch=const + 1)
    assert not result.ok
    assert any("scanline" in f for f in result.failed), result.failed


def test_latch_one_too_low_is_detected(built):
    const = int(run(built, frames=40).info["const_latch"])
    result = run(built, frames=60, latch=const - 1)
    assert not result.ok
    assert any("scanline" in f for f in result.failed), result.failed


def test_corrupted_camera_copy_is_detected(built):
    result = run(built, frames=60, fault="spl_x")
    assert not result.ok
    assert any("equals the Camera" in f for f in result.failed), result.failed


def test_handler_that_waits_too_short_is_detected(built):
    """Two wait steps (30 dots) short: the fine X write lands before dot 257 and the last HUD line shifts."""
    const = int(run(built, frames=40).info["const_delay"])
    result = run(built, frames=80, camera="fixed", pixels=True, delay=const - 2)
    assert not result.ok
    assert any("fine X is written after the last visible pixel" in f for f in result.failed), result.failed


def test_handler_that_waits_too_long_is_detected(built):
    """Two wait steps long: the bank write lands after the first tile fetch of the Playfield (dot 321)."""
    const = int(run(built, frames=40).info["const_delay"])
    result = run(built, frames=80, camera="fixed", pixels=True, delay=const + 2)
    assert not result.ok
    assert any("before the first tile fetch" in f for f in result.failed), result.failed


# ---- finding the constants empirically ----

SWEEP = r"""
local used = {}
at_frame(10, function() wr8("t_split_mode", 1); wr8("t_frame_mode", 1) end)
local plan = {}                      -- one entry per frame: {latch, delay}
at_frame(12, function()
  for l = @LATCH_LO@, @LATCH_HI@ do plan[#plan + 1] = { l, rd8("split_const_delay") } end
  for d = @DELAY_LO@, @DELAY_HI@ do plan[#plan + 1] = { rd8("split_const_latch"), d } end
end)

on_exec("frame_begin", function()
  local f = frame_number() - 20
  if f >= 0 and plan[f + 1] then
    wr8("split_latch", plan[f + 1][1]); wr8("split_delay", plan[f + 1][2])
  end
end)

on_exec("irq", function()
  if frame_number() < 20 then return end
  local st = emu.getState()
  info("irq_line_latch_" .. st["mapper.irqReloadValue"], st["ppu.scanline"])
end)

on_exec("irq_window_start", function()
  if frame_number() < 20 then return end
  local st = emu.getState()
  info("window_delay_" .. rd8("split_delay") .. "_latch_" .. st["mapper.irqReloadValue"],
       st["ppu.scanline"] * 1000 + st["ppu.cycle"])
end)
at_frame(20 + (@LATCH_HI@ - @LATCH_LO@ + 1) + (@DELAY_HI@ - @DELAY_LO@ + 1) + 2,
         function() expect_true("sweep complete", true); finish() end)
"""


def test_latch_and_delay_constants_come_from_the_sweep(built):
    rom, sym = built
    script = (SWEEP.replace("@LATCH_LO@", "20").replace("@LATCH_HI@", "40")
              .replace("@DELAY_LO@", "0").replace("@DELAY_HI@", "40"))
    result = run_rom(rom, sym, script, timeout_s=120)
    assert result.ok, (result.failed, result.output[-1500:])
    const = run(built, frames=40).info
    latch, delay = int(const["const_latch"]), int(const["const_delay"])
    # Latch: the IRQ fires on scanline latch - 1.
    lines = {int(k.rsplit("_", 1)[1]): int(v) for k, v in result.info.items() if k.startswith("irq_line_latch_")}
    for l, line in lines.items():
        assert line == l - 1, (l, line)
    assert lines[latch] == IRQ_LINE
    # Delay: the window starts on scanline 31 for the committed constant and moves 15 dots per step.
    wins = {}
    for k, v in result.info.items():
        m = re.fullmatch(r"window_delay_(\d+)_latch_(\d+)", k)
        if m and int(m.group(2)) == latch:
            wins[int(m.group(1))] = int(v)
    def dot(d):
        return wins[d] // 1000 * 341 + wins[d] % 1000 - LAST_HUD_LINE * 341
    LOW, HIGH = 257 - 9, 321 - 37       # first write after dot 256; last write (36 dots later) before dot 321
    assert LOW <= dot(delay) <= HIGH, dot(delay)
    assert dot(delay - 2) < LOW and dot(delay + 2) > HIGH, (dot(delay - 2), dot(delay + 2))
    centre = (LOW + HIGH) / 2
    assert abs(dot(delay) - centre) <= 15, (dot(delay), centre)    # within one wait step of the middle of the band
    print("sweep:", {d: (v // 1000, v % 1000) for d, v in sorted(wins.items())})
