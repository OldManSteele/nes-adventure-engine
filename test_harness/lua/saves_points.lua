-- Task 15F.4: the Save_Points and optional saves in the game ROM of a copy of games/mana_world (test_saves.py). One coroutine that waits frame by frame; every value goes out with info(key, value).
-- Prelude from the test: ITEM_BIG, ITEM_POTION (the Item ids of items.yaml sorted by name), BAR_X, BAR_Y, BAR_W (unused here), MAX_FRAMES. The helpers up to select_next are those of mana_world.lua (task 28.6).
-- The run counts the calls of save_write (a ROM with `saves: false` has no such function: 0). Records: w_start (the New Game's own record: the Area entry), w_potion and w_big (the writes after an Item that has
-- save_on_collect, and after one that has not), title_rec_0 and title_rec_1 (fl_rec on the title at power on and after the power cycle: 1 when the Save_Slot holds a valid record), main_sel (the menu selection after the
-- cycle), hdr (the first bytes of the PRG-RAM, only with saves).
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
local writes = 0
if SYM['save_write'] then   -- save_write is in code bank 7 ($8000 window): other banks have code at the same address
  emu.addMemoryCallback(function() if emu.read(sym('bank_r6'), emu.memType.nesMemory) == 7 then writes = writes + 1 end end, emu.callbackType.exec, SYM['save_write'])
end
local function run()
  title_start(); settle(30); wait(20)
  rec('w_start', writes)
  rec('potion_taken', give(ITEM_POTION) and 1 or 0); wait(10); rec('w_potion', writes)
  rec('big_taken', give(ITEM_BIG) and 1 or 0); wait(10); rec('w_big', writes)
  rec('w_total', writes)
  pad_now = 0; REST = 1; emu.reset()
  title_start(); settle(10)
  rec('tsel1', rd8('fl_tsel'))
end
local co = coroutine.create(run)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  rec('lag', lag)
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
