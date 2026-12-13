-- Task 13.1 part C1: the --hud ROM boots and keeps rows 0 to 3 of the HUD_Band unscrolled for the whole run (the Playfield scroll split, scroll_check.lua prepended by test_hud_boot.py), draws
-- its stripes in rows 0, 1 and 3 and no "ROOM n" in row 2 (part C2 draws the name and the Health bar, outside these checks), and the Fade_Transition of the Door between the two Rooms still works in both directions.
-- Records: boot = state, frames, Room; row2_<k> = number of non-blank Tiles in tile row 2 and bad_<k> = Tiles of rows 0, 1 and 3 that are not the stripes, at the sample point k.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local SC = scroll_check{ irq_line = 30, last_hud_line = 31, hud_r0 = 0, area_r0 = AREA_R0, area_r1 = AREA_R1 }
-- The Camera is read at the end of every NMI. The Area_Intro (fd_phase 2) shows the HUD bank in the Playfield on purpose, so the Playfield part of the check is off then (SC.reset);
-- the HUD part (scroll (0, 0), the HUD bank in R0 at the NMI) is checked on every frame from the 30th.
local intro_frames = 0
on_exec("split_nmi_done", function()
  if frame_number() < 30 then SC.reset(); return end
  if rd8('fd_phase') == 2 then intro_frames = intro_frames + 1; SC.reset(); return end
  SC.expect{ x = rd8("camera_x"), y = rd8("camera_y"), nt = rd8("camera_nt"), second = rd8("spl_d") }
end)
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
-- Since part C2 the HUD elements are drawn. ELEM (prelude of the test) is the set of cells {row * 32 + column} that the elements and icons of config/hud.yaml occupy (part G: two layouts).
-- row2_<k> counts non-blank Tiles of row 2 outside those cells (no "ROOM n", no status line) and bad_<k> the Tiles of rows 0, 1 and 3 outside them that are not the stripes.
-- test_hud_name_health.py and the other HUD tests check the elements themselves.
local function band(key)
  local row2, bad = 0, 0
  for i = 0, 127 do
    local t = ppu_read(0x2000 + i)
    if not ELEM[i] then
      if i // 32 == 2 then
        if t ~= 0 then row2 = row2 + 1 end
      elseif t ~= 0x7E + (i & 1) then bad = bad + 1 end
    end
  end
  info('row2_' .. key, row2); info('bad_' .. key, bad)
end
local rendering_bad, fade_frames, fade_seen = 0, 0, 0
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
add(120, function()
  info('boot', table.concat({ rd8('playtest_state'), rd16('playtest_frames'), rd8('rl_index'), rd8('ph_state'), s16(sym('ph_x') + 1), s16(sym('ph_y') + 1) }, ','))
  band('boot')
end)
add(0, function() poke(186, 152); pad_now = 0x08 end, loaded(2))          -- the Door `gate` of the yard: up in front of it -> the cellar (Fade_Transition with the Area_Intro)
add(30, function() pad_now = 0; info('room_after_door', rd8('rl_index')); band('cellar') end)
add(0, function() poke(106, 152); pad_now = 0x08 end, loaded(0))          -- the cellar's Door -> the yard
add(30, function() pad_now = 0; info('room_after_back', rd8('rl_index')); band('yard_back') end)
add(0, function() end, function() return frame_number() >= 600 end)
add(0, function() info('frames', frame_number()); SC.report(expect_true); info('sc_frames', SC.stats.frames); info('intro_frames', intro_frames); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  if rd8('tf_mode') ~= 0 then fade_seen = fade_seen + 1 end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
at_frame(599, function() info('fade_frames', fade_seen) end)
