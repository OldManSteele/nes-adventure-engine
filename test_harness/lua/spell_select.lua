-- Task 28.7: the spell select and the weapon icons in the game ROM of games/spell_world (test_spell_select.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Prelude from the test: SLOT_SIZE (two Save_Records, bytes), BAR_X, BAR_Y, BAR_W (the mana_bar), ICON_X, ICON_Y (the weapon_icon, 2 x 2 Tiles), BIT_FROST, BIT_STONE (the Ability_Mask bytes and bits of the two Abilities
-- that the run takes away: "byte,mask"), MAX_FRAMES (the run limit). The helpers up to select_next are those of mana_world.lua (task 28.6).
-- Records: after every SELECT the position `wpn_sel` and the four icon Tiles drawn (read 12 frames later, the HUD draws an icon in at most 4 passes);
--   a: all eight spells held, 9 presses (eight spells, then back to arcane blast); sw: a SELECT during a Swing; b: Frost and Stone taken away, 7 presses; c: Frost given back with the cursor on firebolt;
--   d: cast the last spell (meteor: Mana before and after), the save request, a power cycle, CONTINUE: wpn_sel, wpn_main, the icon, the Ability_Mask and the next 6 presses (Stone is still away).
local START, RIGHT, A, B, SELECT = 0x10, 0x01, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function mana() return rd8('wpn_mana') end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function hex(addr, n) local t = {} for i = 0, n - 1 do t[#t + 1] = string.format('%02x', rd8(addr + i)) end return table.concat(t) end
local function bar()
  local t = {}
  for i = 0, BAR_W - 1 do t[#t + 1] = ppu_read(0x2000 + BAR_Y * 32 + BAR_X + i) end
  return table.concat(t, ',')
end
local function rec(k, v) info(k, v) end
local lag, frames = 0, 0
local hud_max, hud_mana_max, hud_t0, hud_mn0, hud_mm0 = 0, 0, nil, 0, 0
local hud_costs = {}
local trace = {}
emu.addMemoryCallback(function() hud_t0 = cycles(); hud_mn0 = rd8('hud_mn'); hud_mm0 = rd8('hud_mm') end, emu.callbackType.exec, sym('hud_update'))
emu.addMemoryCallback(function()
  if not hud_t0 then return end
  local c = cycles() - hud_t0
  if c > hud_max then hud_max = c end
  if rd8('hud_mn') ~= hud_mn0 or rd8('hud_mm') ~= hud_mm0 then
    if c > hud_mana_max then hud_mana_max = c end                 -- a pass in which the Mana bar was queued
    local whole = rd8('hud_mm') ~= hud_mm0                          -- the maximum changed: the whole bar (the first draw after a load, a raised maximum)
    hud_costs[#hud_costs + 1] = c .. (whole and 'W' or 'P') .. '@' .. frames
  end
  hud_t0 = nil
end, emu.callbackType.exec, sym('hud_update_end'))
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function title_start()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  rec('title_rec_' .. (REST or 0), rd8('fl_rec'))
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
end
local function settle(n)
  local g = 0
  while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function give(id)
  local s = 0
  while s < 6 and rd8(sym('item_id') + s) ~= 0xFF do s = s + 1 end
  local x, y = px() + 4, py() + 8
  wr8(sym('item_id') + s, id); wr8(sym('item_fl') + s, 2); wr8(sym('item_cf') + s, 0xFF)
  wr8(sym('item_xlo') + s, x & 255); wr8(sym('item_xhi') + s, x >> 8); wr8(sym('item_ylo') + s, y & 255); wr8(sym('item_yhi') + s, y >> 8)
  wr8(sym('item_tlo') + s, 0); wr8(sym('item_thi') + s, 0)
  wait(4)
  return rd8(sym('item_id') + s) == 0xFF
end
local function fire(label)
  local before = mana()
  press(B, 1); wait(2)
  rec(label .. '_before', before); rec(label .. '_after', mana()); rec(label .. '_since', rd8('wpn_since_shot'))
  rec(label .. '_sel', rd8('wpn_sel')); rec(label .. '_warn', rd8('wpn_warn')); rec(label .. '_swing', rd8('wpn_swing_phase'))
  wait(3); rec(label .. '_bar', bar())
  wait(30)
end
local function select_next(label)
  press(SELECT, 1); wait(2); rec(label, rd8('wpn_sel'))
end
local function icon()
  local t = {}
  for r = 0, 1 do for c = 0, 1 do t[#t + 1] = ppu_read(0x2000 + (ICON_Y + r) * 32 + ICON_X + c) end end
  return table.concat(t, ',')
end
local function step(label)                                  -- SELECT, then the position at once and the icon after the HUD had its passes
  press(SELECT, 1); wait(2); rec(label .. '_sel', rd8('wpn_sel'))
  wait(12); rec(label .. '_icon', icon())
end
local function mask_clear(spec) local a, m = spec:match('(%d+),(%d+)'); a = sym('ability_mask') + tonumber(a); wr8(a, rd8(a) & ~tonumber(m)) end
local function mask_set(spec) local a, m = spec:match('(%d+),(%d+)'); a = sym('ability_mask') + tonumber(a); wr8(a, rd8(a) | tonumber(m)) end
local function run()
  title_start(); settle(30)
  rec('mana0', mana()); rec('max0', rd8('wpn_mana_max')); rec('sel0', rd8('wpn_sel')); rec('main0', rd8('wpn_main')); wait(12); rec('icon0', icon()); rec('mask0', hex(sym('ability_mask'), 2))
  for i = 1, 9 do step('a' .. i) end
  press(B, 1); wait(1); press(SELECT, 1); wait(2); rec('sw_sel', rd8('wpn_sel')); rec('sw_phase', rd8('wpn_swing_phase'))        -- a SELECT in a Swing is ignored (R23.9)
  wait(40); settle(10); rec('sw_after_phase', rd8('wpn_swing_phase'))
  mask_clear(BIT_FROST); mask_clear(BIT_STONE); rec('mask_b', hex(sym('ability_mask'), 2))
  for i = 1, 7 do step('b' .. i) end
  step('c1'); mask_set(BIT_FROST); step('c2')                  -- the cursor on firebolt, Frost given back: the next position is frost_nova
  step('d3'); step('d4'); step('d5'); step('d6')              -- thunder, gale, shadow_bolt (stone is away), holy_light
  step('d7'); rec('pre_mana', mana())                         -- meteor
  press(B, 1); wait(3); rec('cast_mana', mana()); rec('cast_sel', rd8('wpn_sel')); wait(40)
  rec('mask_save', hex(sym('ability_mask'), 2)); rec('ammo_pre', hex(sym('wpn_ammo'), 8))
  wr8('sv_req', 1); wait(6)
  rec('slot', hex(0x6000, SLOT_SIZE))
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(20); wait(12)
  rec('cont_sel', rd8('wpn_sel')); rec('cont_main', rd8('wpn_main')); rec('cont_icon', icon()); rec('cont_mask', hex(sym('ability_mask'), 2)); rec('cont_mana', mana()); rec('ammo_cont', hex(sym('wpn_ammo'), 8))
  for i = 1, 6 do step('e' .. i) end
end
local co = coroutine.create(run)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  rec('lag', lag); rec('hud_max', hud_max)
  finish()
  return true
end
on_frame(function(f)
  frames = frames + 1
  if rd8('lag_flag') ~= 0 then lag = lag + 1 end
  if f > MAX_FRAMES then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
