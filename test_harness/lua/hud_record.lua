-- Task 13.1 part G: the DRIVER that makes test_harness/recordings/hud.txt. It plays a session of the --hud ROM with controller input only (the test controls: START steps the test action, B does it,
-- SELECT is wpn_select, A jumps, the direction pad moves), looking at the ROM's state to decide each button (a closed loop, like a person with a display), and logs the controller byte of every frame
-- and the marks. It writes nothing to the ROM's memory. test_harness/record_hud.py runs it and writes the recording; test_hud_session.py replays it open loop on both layouts.
-- The session: damage, heal, the timed and the use-limited Temporary_Weapon, the three Abilities (icons), a Special_Item with Item_Ammo and one without, SELECT through the weapons, fires down to the
-- Ammo_Warning of the Item_Ammo and to the flash threshold of the uses, both messages (one while the Player walks), the Door (Fade_Transition with the Area_Intro, there and back), the Doorway
-- (Transition_Scroll, there and back), a death at 0 Health with a Temporary_Weapon and the respawn.
-- Output (HARNESS INFO keys): pads<k> (the controller bytes of frames 200k+1 to 200k+200, two hex digits each), marks (name:frames done before the mark;...), frames.
local PAD = {RIGHT = 0x01, LEFT = 0x02, DOWN = 0x04, UP = 0x08, START = 0x10, SELECT = 0x20, B = 0x40, A = 0x80}
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function px() return s16(sym('ph_x') + 1) end
local function state() return rd8('ph_state') end
local function room() return rd8('rl_index') end
local function tf() return rd8('tf_mode') end
local LOG, MARKS = {}, {}
local function step(pad) pad_now = pad; coroutine.yield() end        -- the pad is read in the next frame; returns at the end of that frame
local function idle(n) for _ = 1, n do step(0) end end
local function mark(name) MARKS[#MARKS + 1] = name .. ':' .. #LOG end
local function fail(msg)
  info('dbg', table.concat({ 'f' .. #LOG, 'sel' .. rd8('wpn_sel'), 'type' .. rd8('wpn_tmp_type'), 'val' .. rd16('wpn_tmp_val'), 'ammo' .. rd8('wpn_ammo'), 'act' .. rd8('hud_act'), 'hp' .. rd8('ph_health'), 'st' .. rd8('ph_state'), 'room' .. rd8('rl_index') }, ' '))
  expect_true(msg, false); error(msg)
end
local function press(btn, after) step(btn); step(0); idle(after or 12) end            -- one press (two frames: down, up) and a wait for the HUD to draw
local ACTS = 10
local ACT = { damage = 0, heal = 1, timed = 2, uses = 3, ammo = 4, noammo = 5, fire = 6, grant = 7, revoke = 8, message = 9 }
local function to_act(n)
  local k = 0
  while rd8('hud_act') ~= n do
    press(PAD.START, 2)
    k = k + 1
    if k > ACTS then fail('the test action ' .. n .. ' is not reached') end
  end
end
local function do_act(n, after) to_act(n); press(PAD.B, after) end
local function arrive(name)
  local n = 0
  while tf() == 0 and state() == 8 do step(0); n = n + 1; if n > 5 then fail(name .. ': IN_TRANSITION without a transition') end end
  while tf() ~= 0 do step(0) end
  idle(8)
  mark(name)
end
local function walk(dir, done, limit, what)
  local n = 0
  while tf() == 0 and not done() do
    step(dir)
    n = n + 1
    if n > limit then fail(what .. ': not done within ' .. limit .. ' frames (x ' .. px() .. ', room ' .. room() .. ')') end
  end
end
local function route()
  idle(60)                                                         -- the ROM boots, loads Room 0 and stands the Player at the Entry_Position; the HUD is drawn by the Room load
  mark('boot')
  -- damage, heal
  do_act(ACT.damage, 90); do_act(ACT.damage, 90)                     -- 45, then 40 (the second press waits until the Player is vulnerable again)
  mark('damage')
  do_act(ACT.heal, 20)
  mark('heal')
  -- the Temporary_Weapons and the Abilities
  do_act(ACT.timed, 24)
  mark('pick_timed')
  do_act(ACT.uses, 24)                                             -- replaces the timed one
  mark('pick_uses')
  do_act(ACT.grant, 40)
  mark('grant')
  do_act(ACT.ammo, 40)
  mark('pick_ammo')
  do_act(ACT.noammo, 40)
  mark('pick_noammo')
  -- SELECT through the weapons: Main_Weapon (0) -> Special_Item 1 (dynamite, Item_Ammo) -> Special_Item 2 (noammo, no Item_Ammo) -> back to 0
  local n = 0
  while rd8('wpn_sel') ~= 2 do press(PAD.SELECT, 24); n = n + 1; if n > 4 then fail('wpn_sel 2 not reached') end end
  mark('sel_noammo')
  n = 0
  while rd8('wpn_sel') ~= 1 do press(PAD.SELECT, 24); n = n + 1; if n > 4 then fail('wpn_sel 1 not reached') end end
  mark('sel_dynamite')
  -- fire the Item_Ammo down: 3 shots, then the fourth fire is the Ammo_Warning (R23.14): the flash
  to_act(ACT.fire)
  n = 0
  while rd8('wpn_sel') == 1 do                                     -- the Ammo_Warning deselects the Special_Item (weapon.s)
    press(PAD.B, 40)
    n = n + 1
    if n > 8 then fail('no Ammo_Warning') end
  end
  idle(60)
  mark('ammo_warning')
  -- the use-limited Temporary_Weapon (sel 0): fire to the flash threshold (3 uses), then two more
  n = 0
  while rd8('wpn_tmp_type') ~= 0xFF and rd16('wpn_tmp_val') > 1 do
    press(PAD.B, 36)
    n = n + 1
    if n > 14 then fail('the uses do not run down') end
  end
  idle(20)
  mark('uses_low')
  -- messages: the short one, then the 28 Tile one while the Player walks to the Door
  do_act(ACT.message, 160)
  mark('message_1')
  do_act(ACT.message, 2)                                           -- message 1 (the one that fills the line)
  mark('message_2')
  walk(PAD.RIGHT, function() return px() >= 186 end, 200, 'to the Door')
  step(0)
  mark('at_door')
  -- the Door: Fade_Transition with the Area_Intro (the Areas differ), there and back
  step(PAD.UP); step(0)
  arrive('door_in')
  do_act(ACT.damage, 20)
  walk(PAD.LEFT, function() return px() <= 106 end, 40, 'to the cellar Door')   -- the Door is entered at x 106 (as hud_boot.lua), the arrival is 112
  step(0); step(PAD.UP); step(0)
  arrive('door_out')
  if room() ~= 0 then fail('the Door did not lead back to the yard') end
  -- the Doorway: Transition_Scroll to the annex (the same Area), and back
  walk(PAD.RIGHT, function() return false end, 400, 'to the east Doorway')
  arrive('to_annex')
  idle(30)
  walk(PAD.LEFT, function() return false end, 400, 'to the west Doorway')
  arrive('to_yard')
  -- a death at 0 Health with a Temporary_Weapon (R23.31): the Special_Items and their Abilities stay
  do_act(ACT.timed, 24)
  n = 0
  to_act(ACT.damage)
  while state() ~= 6 do
    press(PAD.B, 24)
    n = n + 1
    if n > 30 then fail('the Player does not die (health ' .. rd8('ph_health') .. ')') end
  end
  idle(40)
  mark('dead')
  step(PAD.SELECT); step(0)                                        -- SELECT respawns (Fade_Transition)
  arrive('respawn')
  idle(60)
  mark('end')
end
local co = coroutine.create(route)
on_frame(function(f)
  LOG[#LOG + 1] = pad_now
  if coroutine.status(co) == 'dead' then return end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('driver: ' .. tostring(err), false); finish(); return true end
  if coroutine.status(co) == 'dead' then
    for k = 0, (#LOG - 1) // 200 do
      local t = {}
      for i = k * 200 + 1, math.min(#LOG, k * 200 + 200) do t[#t + 1] = string.format('%02x', LOG[i]) end
      info('pads' .. k, table.concat(t))
    end
    info('marks', table.concat(MARKS, ';'))
    info('frames', #LOG)
    finish()
    return true
  end
end)
