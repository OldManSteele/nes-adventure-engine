-- Task 7.9 parts A and C: check that the view-only ROM boots, reaches its main loop and shows the Area 0 backdrop colour and palettes
-- that the Build_Tool took from config/areas.yaml. Docs: docs/engineering-notes/task-07/7.9-view-only-rom.md.
-- Prepended before this script, in this order: lib.lua (by the runner), then the globals
--   VIEWER_FRAMES    the frame at which the run ends
--   EXPECT_BG        the 12 bytes of background palettes 0 to 2 as areas.yaml gives them (the backdrop first in each palette)
--   EXPECT_SPRITE    the 16 bytes of the four Sprite palettes
--   EXPECT_BACKDROP  the backdrop colour of Area 0
-- The script writes nothing to the ROM's RAM or the PPU.
local PPUMEM = emu.memType.nesPpuMemory
local SCREEN_W = 256

local function backdrop_pixel()   -- a pixel of the blank part of HUD tile row 2 (x 200, y 20): the backdrop colour shows there
  return emu.getScreenBuffer()[20 * SCREEN_W + 200 + 1]
end

local seen_frames, seen_lag = nil, nil
at_frame(VIEWER_FRAMES // 2, function()
  seen_frames, seen_lag = rd16("viewer_frames"), rd8("lag_count")
end)

at_frame(VIEWER_FRAMES, function()
  expect_eq("the picture is on (viewer_state)", rd8("viewer_state"), 1)
  local frames = rd16("viewer_frames")
  expect_true("the main loop keeps running", seen_frames ~= nil and seen_frames > 0 and frames > seen_frames,
              string.format("viewer_frames %s then %d", tostring(seen_frames), frames))
  expect_eq("no lag frame after the picture is on", rd8("lag_count"), seen_lag)
  local bg_ok, sp_ok = true, true
  for i = 1, 12 do if ppu_read(0x3F00 + i - 1) ~= EXPECT_BG[i] then bg_ok = false end end
  expect_true("background palettes 0 to 2 are the ones of areas.yaml", bg_ok)
  for i = 1, 16 do if ppu_read(0x3F10 + i - 1) ~= EXPECT_SPRITE[i] then sp_ok = false end end
  expect_true("the Sprite palettes are the ones of areas.yaml", sp_ok)
  expect_eq("the universal backdrop colour", ppu_read(0x3F00), EXPECT_BACKDROP)
  expect_eq("HUD stripe Tile in the first HUD row", ppu_read(0x2000), 0x7E)
  expect_eq("HUD stripe Tile 2", ppu_read(0x2001), 0x7F)
  expect_eq("the blank part of HUD tile row 2", ppu_read(0x2060 - 1), 0)
  info("backdrop_pixel", backdrop_pixel())
  finish()
end)
