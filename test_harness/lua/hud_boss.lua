-- Task 11.1 part F: the Boss bar of the --hud --boss-probe ROM (games/hud_boss). Prelude (test_hud_boss.py): BAR_X, BAR_Y, BAR_W (the boss_health_bar element) and the Rooms YARD and ANNEX (the annex holds the Boss).
-- The route: the ROM starts in the annex (the Room load spawns the Boss; only room_load calls boss_room_load), Health pokes (boss_health and boss_bar_value, as combat.s writes them), the defeat (boss_state 0, tr_sealed 0), the Doorway west to the yard (no Boss).
-- Records: <key> = boss_state,boss_health,boss_bar_value,boss_bar,tr_sealed|the Tiles of the bar's cells; units = the largest hud_units of the run; ring = the largest ring fill.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function snap(key)
  local t = {}
  for i = 0, BAR_W - 1 do t[#t + 1] = ppu_read(0x2000 + BAR_Y * 32 + BAR_X + i) end
  local outside = 0                                                      -- rows 0, 1 and 3: only the stripes, row 2 outside the elements: blank (the elements of the demo are in columns 0 to 20 of row 2 and 3)
  for r = 0, 1 do for c = 0, 31 do if ppu_read(0x2000 + r * 32 + c) ~= 0x7E + (c & 1) then outside = outside + 1 end end end
  info(key, table.concat({ rd8('boss_state'), rd8('boss_health'), rd8('boss_bar_value'), rd8('boss_bar'), rd8('tr_sealed') }, ',') .. '|' .. table.concat(t, ',') .. '|' .. outside)
end
local max_units, max_ring = 0, 0
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function health(h) wr8('boss_health', h); wr8('boss_bar_value', h) end
add(120, function() info('boot_room', rd8('rl_index')); snap('start') end)
add(0, function() health(13) end)
add(10, function() snap('h13') end)
add(0, function() health(1) end)
add(10, function() snap('h1') end)
add(0, function() health(0); wr8('boss_state', rd8('boss_state')) end)
add(10, function() snap('h0') end)
add(0, function() health(20) end)
add(10, function() snap('h20') end)
add(0, function() wr8('boss_state', 0); wr8('tr_sealed', 0) end)                                 -- the defeat: boss_defeat leaves the slot despawned (boss_state 0)
add(10, function() snap('defeated') end)
add(0, function() poke(12, 152); pad_now = 0x02 end, loaded(YARD))
add(0, function() pad_now = 0 end)
add(40, function() snap('yard_again') end)
add(0, function() info('units', max_units); info('ring', max_ring); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  local u = rd8('hud_units'); if u > max_units then max_units = u end
  local r = (rd8('ppu_tail') - rd8('ppu_head')) & 0x7F; if r > max_ring then max_ring = r end
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
