-- Task 14.2 fix: the HUD band of the game ROM. The route of dust_and_iron.lua (a New Game from the title, then right with a jump held), up to 1500 gameplay frames.
-- At gameplay frame 60 and 40 frames after every Room load (rl_loads changes) the lua reads the band: nametable rows 2 and 3 (hex, 32 bytes each) and a screenshot (hex PNG).
-- At gameplay frame 70 the Player is put at the east end of the Room (rl_cam_max + 230) and walks into the Doorway. Records: info band1 = rl_loads:row2:row3, band2 (the same after the first Room change), shot1, shot2; info loads = the number of Room loads seen.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function band()
  local s = {}
  for r = 2, 3 do for c = 0, 31 do s[#s + 1] = string.format('%02x', ppu_read(0x2000 + r * 32 + c)) end s[#s + 1] = ':' end
  return table.concat(s)
end
local function shot()
  local png = emu.takeScreenshot(); local h = {}
  for i = 1, #png do h[i] = string.format('%02x', png:byte(i)) end
  return table.concat(h)
end
local st, t, n, loads0, seen, wait = 'title', 0, 0, 0, 0, -1
on_frame(function(f)
  t = t + 1
  if f > 6000 then finish(); return true end
  local ph = rd8('fl_phase')
  if st == 'title' then
    if rd8('fl_mode') == 3 and ph == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ph == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'play'; t = 0; loads0 = rd8('rl_loads') end
  elseif st == 'play' then
    n = n + 1
    local m = 0x01
    if (n - 1) % 70 < 40 then m = m | 0x80 end
    pad_now = m
    if n == 60 then info('band1', band()); info('shot1', shot()) end
    if n == 70 then local x = rd16('rl_cam_max') + 230; wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end   -- next to the east end of the Room: the Doorway is walked through
    if wait < 0 and n > 60 and rd8('rl_loads') ~= loads0 then wait = 40; seen = seen + 1 end
    if wait > 0 then wait = wait - 1 end
    if wait == 0 and ph == 0 and rd8('tf_mode') == 0 then
      info('band2', band()); info('shot2', shot()); info('loads', tostring(rd8('rl_loads') - loads0)); finish(); return true
    end
    if n >= 1500 then info('loads', tostring(rd8('rl_loads') - loads0)); finish(); return true end
  end
end)
