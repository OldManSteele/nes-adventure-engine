-- Task 7.9 part C: the tour of the view-only ROM. Docs: docs/engineering-notes/task-07/7.9-view-only-rom.md.
-- Prepended before this script, in this order: lib.lua (by the runner), scroll_check.lua, then the globals
--   TOUR_FRAMES   the frame at which the run ends
-- The script reads the ROM's state by symbol and writes nothing to it. It prints, as `HARNESS INFO` keys that test_viewer_tour.py reads:
--   load<N>     "frame|viewer_frames|room index|room type|width|height|lag_count": the N-th Direct_Load (N = rl_loads)
--   first<N>    "camera:nametables:palettes": 10 frames after load N, the Camera at the start of the Room
--   last<N>     the same, 10 frames after the Camera reached the end of a scrolling Room
--   (nametables: the 4,096 PPU bytes $2000 to $2FFF as hex; palettes: the 32 bytes $3F00 to $3F1F)
-- and it fails on its own: a frame in which the Camera is not +1 pixel in the scrolling phase, a Camera in the PPU registers that differs from
-- rl_cam, any lag frame, and any error of the PPU scroll check (HUD unscrolled, Playfield scroll = Camera, CHR banks, IRQ timing).
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = rom_area_r0, area_r1 = rom_area_r1, camera = "symbols",
                         active = function() return rd8("viewer_state") == 1 end }
on_exec("room_load", function() SC.reset() end)       -- a Direct_Load runs with the NMI off: the frame in progress has no split to check

local function nametables()
  local t = {}
  for a = 0x2000, 0x2FFF do t[#t + 1] = string.format("%02x", ppu_read(a)) end
  return table.concat(t)
end
local function palettes()
  local t = {}
  for a = 0x3F00, 0x3F1F do t[#t + 1] = string.format("%02x", ppu_read(a)) end
  return table.concat(t)
end
local function snapshot(kind, loads)
  info(kind .. loads, rd16("rl_cam") .. ":" .. nametables() .. ":" .. palettes())
end

local loads_seen, first_due, end_frames, last_done = 0, nil, 0, false
local last_cam = nil
-- viewer_frames at the write of rl_loads (the write callback runs before the Engine's own write): the Room load can finish after the
-- end-of-frame read and before the NMI that adds 1, so the value read at the end of the frame can be 1 short.
local frames_at_write = {}
emu.addMemoryCallback(function(_, value)
  frames_at_write[value] = rd16("viewer_frames")      -- keyed by the value written: rl_loads is also cleared at boot
end, emu.callbackType.write, sym("rl_loads"))
local speed_bad, speed_first, cam_bad, cam_first = 0, "", 0, ""
local scroll_frames, scroll_frames_paused = 0, 0

on_frame(function(f)
  local loads = rd8("rl_loads")
  if loads ~= loads_seen then
    loads_seen = loads
    info("load" .. loads, table.concat({ f, frames_at_write[loads] or rd16("viewer_frames"), rd8("rl_index"), rd8("rl_type"), rd16("rl_w"), rd16("rl_h"), rd8("lag_count") }, "|"))
    first_due, end_frames, last_done, last_cam = f + 10, 0, false, nil
  end
  if first_due and f >= first_due then
    snapshot("first", loads_seen)
    first_due = nil
  end
  local phase, paused = rd8("viewer_phase"), rd8("viewer_paused")
  if rd8("rl_type") ~= 0 and rd16("rl_cam") == rd16("rl_cam_max") and not last_done then
    end_frames = end_frames + 1
    if end_frames == 10 then snapshot("last", loads_seen); last_done = true end
  end
  local cam = rd16("rl_cam")
  if rd8("rl_type") ~= 0 and phase == 1 and paused == 0 and last_cam ~= nil then
    scroll_frames = scroll_frames + 1
    if cam - last_cam ~= 1 then
      speed_bad = speed_bad + 1
      if speed_first == "" then speed_first = "frame " .. f .. " camera " .. last_cam .. " to " .. cam end
    end
  end
  last_cam = (phase == 1) and cam or nil      -- the first sample of a scrolling phase has no earlier one to compare with
end)

-- The Camera that the NMI put into the PPU registers is the Camera of the Room (rl_cam), for every Room_Type.
on_exec("split_nmi_done", function()
  if rd8("viewer_state") ~= 1 or rd8("lag_flag") ~= 0 then return end
  local t, cam = rd8("rl_type"), rd16("rl_cam")
  local want_x, want_y, want_nt
  if t == 2 then
    local ring = cam % 448                         -- the ring starts with Room row 0 in slot 0 (origin 0)
    want_x = 0
    if ring < 208 then want_y, want_nt = 32 + ring, 0 else want_y, want_nt = ring - 208, 2 end
  else
    want_x, want_y, want_nt = cam % 256, 32, (cam // 256) % 2
  end
  if rd8("camera_x") ~= want_x or rd8("camera_y") ~= want_y or rd8("camera_nt") ~= want_nt then
    cam_bad = cam_bad + 1
    if cam_first == "" then
      cam_first = string.format("cam %d type %d: registers (%d,%d,%d) want (%d,%d,%d)", cam, t, rd8("camera_x"), rd8("camera_y"), rd8("camera_nt"),
                                want_x, want_y, want_nt)
    end
  end
end)

-- Cycles of the main loop's logic in the frames of the scrolling phase (no Direct_Load in them): with and without a Streaming entry published,
-- and the NMI's vblank work (cycles from nmi to nmi_ppu_done) with and without an entry flushed.
local began, logic_max_entry, logic_max_plain, vb_start, vb_max_entry, vb_max_plain = nil, 0, 0, nil, 0, 0
local loads_at_begin = 0
on_exec("frame_begin", function() began, loads_at_begin = cycles(), rd8("rl_loads") end)
on_exec("frame_end", function()
  if not began or loads_at_begin ~= rd8("rl_loads") or rd8("viewer_phase") ~= 1 then began = nil; return end
  local d = cycles() - began
  if rd8("stream_pending") == 1 then logic_max_entry = math.max(logic_max_entry, d) else logic_max_plain = math.max(logic_max_plain, d) end
  began = nil
end)
local flushed_before = 0
on_exec("nmi", function() vb_start, flushed_before = cycles(), rd8("stream_flushed") end)
on_exec("nmi_ppu_done", function()
  if not vb_start or rd8("viewer_phase") ~= 1 then return end
  local d = cycles() - vb_start
  if rd8("stream_flushed") ~= flushed_before then vb_max_entry = math.max(vb_max_entry, d) else vb_max_plain = math.max(vb_max_plain, d) end
end)

at_frame(TOUR_FRAMES, function()
  SC.report(expect_true)
  expect_eq("no frame of the tour lags", rd8("lag_count"), 0)
  expect_eq("the Camera moves exactly 1 pixel in every frame of the scrolling phase", speed_bad, 0)
  expect_true("scrolling frames were seen", scroll_frames > 100, tostring(scroll_frames))
  expect_true("the Camera in the PPU registers is the Camera of the Room (" .. cam_first .. ")", cam_bad == 0, cam_bad .. " frames")
  expect_true("the scroll check saw frames", SC.stats.frames > 100, tostring(SC.stats.frames))
  info("speed_first_error", speed_first)
  info("total_loads", rd8("rl_loads"))
  info("logic_max_entry", logic_max_entry); info("logic_max_plain", logic_max_plain)
  info("vblank_max_entry", vb_max_entry); info("vblank_max_plain", vb_max_plain)
  info("irq_count", rd8("irq_count"))
  finish()
end)
