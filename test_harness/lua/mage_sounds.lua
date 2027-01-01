-- Task 29.2 sounds: the sounds of games/mage (test_mage_sounds.py). Every call of famistudio_sfx_play is recorded (effect index, frame) in `sfx` = "index@frame;..."; each step then writes `m_<name>` = the number of calls
-- so far. The copy starts in Room start at x 560 with 30 Mana and no regeneration; the gnome (walker, 2 Health) walks toward the mage.
--   damage: the mage stands still until the gnome touches him; arcane: a missile hits the gnome (2 to 1 Health); frost: the frost bolt freezes it; thaw: its freeze time is cut to 3 frames; fireball: a cast at it
--   (the detonation); lightning: a cast; kill: a missile kills it; no_mana: the fireball with 0 Mana; levitate: a jump and a second press held in the air.
local A, B, SELECT, START, RIGHT = 0x80, 0x40, 0x20, 0x10, 0x01
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = false, down = false, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local calls = {}
local frame_no = 0
emu.addMemoryCallback(function() calls[#calls + 1] = emu.getState()['cpu.a'] .. '@' .. frame_no end, emu.callbackType.exec, sym('famistudio_sfx_play'))
emu.addEventCallback(function() frame_no = frame_no + 1 end, emu.eventType.endFrame)
local function mark(name) info('m_' .. name, #calls) end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function settle(n) local g = 0; while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end end
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function ex(e) return rd8(sym('enemy_xl') + e) + 256 * (rd8(sym('enemy_xyhi') + e) & 15) end
local WALKER = 3                                                                  -- the Enemy definitions sort by name: book 0, fireball 1, goblin 2, walker 3
local function gnome() for e = 0, 3 do if rd8(sym('enemy_state') + e) ~= 0 and rd8(sym('enemy_def') + e) == WALKER then return e end end return nil end
local function put(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8); wr8(sym('ph_vx'), 0); wr8(sym('ph_vx') + 1, 0) end
local function face_right() press(RIGHT, 1); wait(2) end
local function place(g, x) wr8(sym('enemy_xl') + g, x & 255); wr8(sym('enemy_xf') + g, 0); wr8(sym('enemy_xyhi') + g, (rd8(sym('enemy_xyhi') + g) & 0xF0) | (x >> 8)) end
local function cast_at(g, dist)                 -- the gnome `dist` pixels right of the mage (who faces right), the fire timer ready; B
  place(g, px() + dist); face_right()
  place(g, px() + dist)
  while rd8('wpn_since_shot') < 30 do tick() end
  press(B, 2); wait(25)
end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  settle(10)
  wait(10)
  local g = gnome()
  info('gnome_found', g and 1 or 0)
  if not g then return end
  -- damage: the mage stands still; the gnome walks into him (contact damage, 1 Health)
  mark('start')
  local hp0 = rd8('ph_health')
  t = 0
  while rd8('ph_health') >= hp0 and t < 1500 do tick(); t = t + 1 end
  info('hurt', hp0 - rd8('ph_health'))
  wait(10); mark('damage')
  wr8('ph_inv', 0)
  wr8('ph_health', hp0)
  wait(90); g = gnome(); mark('settled')
  -- arcane: the arcane missile (selected at the start) hits the gnome: 2 to 1 Health
  wr8(sym('enemy_health') + g, 2)
  cast_at(g, 40)
  info('health_arcane', rd8(sym('enemy_health') + g)); mark('arcane')
  -- frost: SELECT (the frost bolt), a cast freezes it (no damage)
  press(SELECT, 1); wait(3)
  info('sel_frost', rd8('wpn_sel'))
  wr8(sym('enemy_health') + g, 2)
  cast_at(g, 40)
  info('frozen', (rd8(sym('enemy_flags') + g) & 0x80) ~= 0 and 1 or 0); mark('frost')
  -- thaw: the freeze time is cut to 3 frames
  wr8(sym('enemy_frz_lo') + g, 3); wr8(sym('enemy_frz_hi') + g, 0)
  wait(20); mark('thaw')
  -- fireball: SELECT, a cast from 88 pixels (the arc lands about 90 pixels away: a detonation, on the gnome or on the floor)
  press(SELECT, 1); wait(3)
  info('sel_fire', rd8('wpn_sel'))
  wr8(sym('enemy_health') + g, 20)
  cast_at(g, 84); wait(40); mark('fireball')
  -- lightning: SELECT, a cast (a stun, no damage)
  press(SELECT, 1); wait(3)
  info('sel_bolt', rd8('wpn_sel'))
  cast_at(g, 30); wait(20); mark('lightning')
  -- the kill: SELECT back to the arcane missile, the gnome has 1 Health
  press(SELECT, 1); wait(3)
  info('sel_back', rd8('wpn_sel'))
  g = gnome() or g
  wr8(sym('enemy_health') + g, 1)
  wr8(sym('enemy_flags') + g, rd8(sym('enemy_flags') + g) & 0x7F)
  wr8('ph_inv', 255)                                                            -- no contact damage while the stun runs out
  wait(100)                                                                     -- the stun ends
  cast_at(g, 40)
  info('health_kill', rd8(sym('enemy_health') + g)); wait(30); mark('kill')
  -- no Mana: the fireball (SELECT twice) with 0 Mana
  press(SELECT, 1); wait(3); press(SELECT, 1); wait(3)
  info('sel_nomana', rd8('wpn_sel'))
  wr8('wpn_mana', 0)
  while rd8('wpn_since_shot') < 30 do tick() end
  press(B, 2); wait(30); mark('no_mana')
  -- levitate: on the ground, A (a jump), released, A pressed and held in the air (the hover; the mage has no extra jump)
  put(100); settle(10)
  press(A, 6); wait(8)
  pad_now = A; wait(20); pad_now = 0
  info('hover_charge', rd8('ph_lev_charge')); wait(10); mark('levitate')
  info('sfx', table.concat(calls, ';'))
  finish()
end
local co = coroutine.create(run)
on_frame(function(f)
  if f > 20000 then expect_true('finished in time', false, 'timeout'); finish(); return true end
  if coroutine.status(co) ~= 'dead' then
    local ok, err = coroutine.resume(co)
    if not ok then expect_true('script error', false, tostring(err)); finish(); return true end
  end
  return coroutine.status(co) == 'dead'
end)
