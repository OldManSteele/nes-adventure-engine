-- Task 13A.12 part C1: the BOSS label and the Boss bar are drawn only while a Boss is active (games/hud_boss, the --hud --boss-probe ROM). The ROM starts in the annex (the Boss Room; the Room load spawns the Boss).
-- Records s_<name> = "boss_state,boss_health,ph_health,ph_max_health|rows 2 and 3 (64 Tiles)": the Boss fight, Boss Health pokes, the defeat (boss_state 0), the yard (no Boss), the annex again. lag_frames as hud_redesign.lua.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function rows()
  local t = {}
  for i = 0, 63 do t[#t + 1] = ppu_read(0x2040 + i) end
  return table.concat(t, ',')
end
local function snap(key) info('s_' .. key, table.concat({ rd8('boss_state'), rd8('boss_health'), rd8('ph_health'), rd8('ph_max_health') }, ',') .. '|' .. rows()) end
local lag_last, lag_frames = nil, {}
on_frame(function(f)
  local l = rd8('lag_count')
  if lag_last ~= nil and l ~= lag_last then lag_frames[#lag_frames + 1] = f end
  lag_last = l
end)
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function health(h) wr8('boss_health', h); wr8('boss_bar_value', h) end
add(120, function() snap('fight') end)
add(0, function() health(13) end); add(10, function() snap('h13') end)
add(0, function() health(1) end); add(10, function() snap('h1') end)
add(0, function() wr8('boss_state', 0); wr8('tr_sealed', 0) end); add(10, function() snap('defeated') end)
add(0, function() poke(12, 152); pad_now = 0x02 end, loaded(YARD))
add(0, function() pad_now = 0 end)
add(40, function() snap('yard') end)
add(0, function() info('lag_frames', table.concat(lag_frames, ',')); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
