"""Overscan test ROM (R49.19) in headless Mesen: it starts by itself with rendering on and shows the static ruler. No harness code
runs in the ROM. Checked: background rendering on and sprites off after 120 frames, the PPU's pattern table and nametable decode to
the intended bitmap, the palette is the intended one, and the rendered picture (Mesen's screen buffer) is the intended bitmap in four
distinct colours. The screenshot docs/task-guides/task-05/images/overscan-test.png is written once and then compared."""
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild import overscan as ov
from nesbuild.cli import main
from nesbuild.tools import REPO_ROOT

SCREENSHOT = REPO_ROOT / "docs" / "task-guides" / "task-05" / "images" / "overscan-test.png"
FRAMES = 120
emulator = pytest.mark.emulator

LUA = r"""
local FRAMES = @FRAMES@
local function hex(t) local o = {} for i = 1, #t do o[i] = string.format("%02x", t[i]) end return table.concat(o) end
on_frame(function(f)
  if f ~= FRAMES then return end
  local st = emu.getState()
  expect_true("background rendering is on", st["ppu.mask.backgroundEnabled"] == true)
  expect_true("sprites are off", st["ppu.mask.spritesEnabled"] == false)
  local chr, nt, pal = {}, {}, {}
  for a = 0, 0xFFF do chr[#chr + 1] = ppu_read(a) end
  for a = 0x2000, 0x23FF do nt[#nt + 1] = ppu_read(a) end
  for a = 0x3F00, 0x3F0F do pal[#pal + 1] = ppu_read(a) end
  info("chr", hex(chr)); info("nt", hex(nt)); info("pal", hex(pal))
  local sb = emu.getScreenBuffer()
  info("screen_len", #sb)
  local seen, order, out = {}, {}, {}
  for i = 1, 240 * 256 do
    local c = sb[i]
    if seen[c] == nil then seen[c] = #order; order[#order + 1] = c end
    out[i] = seen[c]
  end
  info("colours", #order)
  local first = {}
  for i = 1, #order do first[i] = string.format("%06x", order[i] & 0xFFFFFF) end
  info("colour_rgb", table.concat(first, ","))
  info("screen", table.concat(out))
  local png = emu.takeScreenshot()
  info("png", (png:gsub(".", function(c) return string.format("%02x", c:byte()) end)))
  finish()
  return true
end)
"""


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    out = tmp_path_factory.mktemp("overscan")
    assert main(["build-overscan", "--out", str(out)]) == 0
    r = run_rom(out / "overscan.nes", load_symbols(out / "overscan.lbl"), LUA.replace("@FRAMES@", str(FRAMES)), timeout_s=120)
    assert r.ok, (r.failed, r.output[-1500:])
    return r


@emulator
def test_rendering_on_and_ppu_data_decode_to_the_bitmap(result):
    chr_data = bytes.fromhex(result.info["chr"])
    nt = bytes.fromhex(result.info["nt"])
    assert len(chr_data) == 4096 and len(nt) == 1024
    assert nt[960:] == bytes(64)
    assert ov.tiles_to_bitmap(chr_data, nt[:960]) == ov.make_bitmap()
    assert list(bytes.fromhex(result.info["pal"])[:4]) == ov.PALETTE


@emulator
def test_rendered_picture_is_the_bitmap_in_four_colours(result):
    assert int(result.info["screen_len"]) == 240 * 256
    assert int(result.info["colours"]) == 4
    shown = result.info["screen"]
    bm = ov.make_bitmap()
    mapping = {}
    for y in range(240):
        for x in range(256):
            want, got = bm[y][x], shown[y * 256 + x]
            assert mapping.setdefault(want, got) == got, (x, y)
    assert len(set(mapping.values())) == 4                       # four values of the bitmap, four different colours


@emulator
def test_screenshot(result):
    png = bytes.fromhex(result.info["png"])
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    if not SCREENSHOT.exists():
        SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
        SCREENSHOT.write_bytes(png)
    assert SCREENSHOT.read_bytes() == png, "the stored overscan screenshot differs from the emulator's picture"
