-- Spell 4 (R64.4): the stun of a Boss (test_stun_boss.py). The ROM is a copy of games/dust_and_iron that starts in the Boss Room with the Ability Strike (a Special_Item with `stuns`, Item_Ammo 9, no Mana).
-- Title, START, the title card (120 frames), the Boss active, SELECT to the strike (wpn_sel 3: the third Special_Item; the first two are not held), the Player is moved 20 pixels left of the Boss, B. Records (info) for 30 frames after the cast: the Boss's
-- lifecycle state (boss_state >> 5: 2 active, 3 stunned), boss_hit (the frames left), boss_health; and the Item_Ammo of the strike before and after.
local START, B, SELECT = 0x10, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function bx() return rd8(sym('boss_x')) + 256 * rd8(sym('boss_x') + 1) end
local function put_x(x) wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, x >> 8) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while (rd8('boss_state') >> 5) ~= 2 and t < 900 do tick(); t = t + 1 end
  info('boss_active', (rd8('boss_state') >> 5) == 2 and 1 or 0)
  wait(20)
  press(SELECT, 2); wait(6)
  info('sel', rd8('wpn_sel'))
  info('health_before', rd8('boss_health'))
  put_x(bx() - 20)
  wait(2)
  info('ammo_before', rd8(sym('wpn_ammo') + rd8('wpn_sel') - 1))
  press(B, 1)
  local stunned, first_hit, states = 0, -1, {}
  for f = 1, 30 do
    tick()
    local s = rd8('boss_state') >> 5
    if s == 3 then stunned = stunned + 1; if first_hit < 0 then first_hit = rd8('boss_hit') end end
  end
  info('stunned_frames', stunned); info('first_hit', first_hit)
  info('health_after', rd8('boss_health')); info('ammo_after', rd8(sym('wpn_ammo') + rd8('wpn_sel') - 1))
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 3000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
