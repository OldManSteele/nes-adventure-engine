"""Task 2.2: OAM_Shadow_Buffer DMA and the 8x8 sprite / pattern table setup (R9.27), in headless Mesen."""
import pytest

pytestmark = pytest.mark.emulator

from harness import load_symbols, run_rom
from nesbuild.spike import build_spike


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("oam"))
    return out.rom, load_symbols(out.label_file)


# Boot clears RAM, so the test enters the frame loop at frame 10, as in test_frame_loop.py.
BODY = """
at_frame(10, function() wr8("t_frame_mode", 1) end)
local SPR = emu.memType.nesSpriteRam
local function oam(i) return emu.read(i, SPR) end
local base = sym("oam_buf")
on_frame(function(f)
  if f == 8 then
    -- Sprites start hidden (Y = $FF) after reset.
    local hidden = true
    for i = 0, 63 do if rd8(base + i * 4) ~= 0xFF then hidden = false end end
    expect_true("boot leaves all 64 sprites hidden", hidden)
    expect_eq("PPUCTRL shadow: NMI on, BG $0000, sprites $1000, 8x8", rd8("ppu_ctrl"), 0x88)
  end
  if f == 20 then
    for i = 0, 255 do wr8(base + i, (i * 7 + 3) % 256) end   -- fill the shadow buffer with a pattern
  end
  if f == 24 then
    local same = true
    for i = 0, 255 do
      local want = (i * 7 + 3) % 256
      if i % 4 == 2 then want = want & 0xE3 end   -- attribute bits 2-4 do not exist in the PPU
      if oam(i) ~= want then same = false end
    end
    expect_true("OAM DMA copied all 256 bytes of the shadow buffer", same)
    wr8("t_oam_clear", 1)
  end
  if f == 28 then
    local hidden = true
    for i = 0, 63 do if oam(i * 4) ~= 0xFF then hidden = false end end
    expect_true("oam_clear hides every sprite", hidden)
    local tiles_kept = true
    for i = 0, 63 do if rd8(base + i * 4 + 1) ~= (i * 4 * 7 + 7 + 3) % 256 then tiles_kept = false end end
    expect_true("oam_clear leaves the tile bytes alone", tiles_kept)
    local st = emu.getState()
    expect_eq("sprite size is 8x8", st["ppu.control.largeSprites"], false)
    expect_eq("sprite pattern table is $1000", st["ppu.control.spritePatternAddr"], 0x1000)
    expect_eq("background pattern table is $0000", st["ppu.control.backgroundPatternAddr"], 0)
    finish()
    return true
  end
end)
"""


def test_oam_dma_and_sprite_configuration(built):
    rom, sym = built
    result = run_rom(rom, sym, BODY, timeout_s=60)
    assert result.ok, (result.failed, result.output[-800:])
    second = run_rom(rom, sym, BODY, timeout_s=60)
    assert second.ok, (second.failed, second.output[-800:])
