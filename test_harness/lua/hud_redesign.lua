-- Task 13A.12 part C1: the redesigned HUD of the --hud ROM (games/hud_demo): the weapon icon (2 x 2) of the equipped weapon, the two digit Weapon_Meter (left aligned, blank for the Main_Weapon and for a Special_Item
-- without Item_Ammo), the PLAYER label and the key icon of the Canteen (Ability 10), which a real ability_grant(10) draws and a death and respawn keep. The route uses the test controls of the --hud ROM
-- (START steps hud_act, B does the action, SELECT is wpn_select) and records s_<name> = "health,max,sel,type,val,ammo0..ammo5,mask0,mask1,ph_state|rows 2 and 3 (64 Tiles)" at each point. Lag: lag_frames = the frames
-- in which the lag counter went up (a frame the main loop did not finish before the NMI), lag_total = its last value. No prelude.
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
local function wstate()
  local t = { rd8('ph_health'), rd8('ph_max_health'), rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val') }
  for i = 0, 5 do t[#t + 1] = rd8(sym('wpn_ammo') + i) end
  t[#t + 1] = rd8('ability_mask'); t[#t + 1] = rd8(sym('ability_mask') + 1); t[#t + 1] = rd8('ph_state')
  return table.concat(t, ',')
end
local function snap(key) info('s_' .. key, wstate() .. '|' .. rows()); info('n_' .. key, frame_number()) end
-- ---- the lag counter, every frame
local lag_last, lag_frames = nil, {}
on_frame(function(f)
  local l = rd8('lag_count')
  if lag_last ~= nil and l ~= lag_last then lag_frames[#lag_frames + 1] = f end
  lag_last = l
end)
-- ability_grant(id) in place of one hud_update (the rts returns to the main loop: no extra pass, no lag); weapon.s is in bank 0, so through call_bank (ptr4 = the function, tmp4 = the bank, A = the argument)
local grant_id = nil
on_exec('hud_update', function()
  if not grant_id then return end
  local id = grant_id; grant_id = nil
  wr16('ptr4', sym('ability_grant')); wr8('tmp4', 0)
  emu.setState({ ['cpu.a'] = id, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
end)
-- ---- the route
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local START, B, SELECT = 0x10, 0x40, 0x20
local function press(mask, after)
  add(0, function() pad_now = mask end)
  add(2, function() pad_now = 0 end)
  add(after or 3, function() end)
end
local cur_act, ACTS = 0, 9
local function to_act(n)
  for _ = 1, (n - cur_act) % ACTS do press(START) end
  cur_act = n
end
local ACT = { damage = 0, heal = 1, timed = 2, uses = 3, ammo = 4, noammo = 5, fire = 6 }
local SETTLE = 20
add(120, function() snap('boot') end)
-- a use-limited Temporary_Weapon (buckshot, 10 uses): the weapon icon and two digits; a shot; two digits poked; one digit; the last use removes it
to_act(ACT.uses); press(B, SETTLE); add(0, function() snap('uses10') end)
to_act(ACT.fire); press(B, 40); add(0, function() snap('shot1') end)
add(0, function() wr16('wpn_tmp_val', 25) end); add(8, function() snap('uses25') end)
add(0, function() wr16('wpn_tmp_val', 1) end); add(8, function() snap('uses1') end)
press(B, 40); add(0, function() snap('uses_gone') end)
-- a time-limited one (timed_burst, 20 seconds), then the time is up
to_act(ACT.timed); press(B, SETTLE); add(0, function() snap('timed') end)
add(0, function() wr16('wpn_tmp_val', 0x8000 | 3) end); add(10, function() snap('timed_gone') end)
-- a Special_Item with Item_Ammo (dynamite_blast, 3): picked up (not equipped), selected, three shots, the fourth is the Ammo_Warning that deselects it
to_act(ACT.ammo); press(B, SETTLE); add(0, function() snap('ammo_held') end)
press(SELECT, SETTLE); add(0, function() snap('ammo_sel') end)
to_act(ACT.fire)
for i = 2, 0, -1 do press(B, 70); add(0, function() snap('ammo' .. i) end) end
press(B, 70); add(0, function() snap('ammo_warn') end)
-- a Special_Item without Item_Ammo (lasso): selected, a blank meter, then back
to_act(ACT.noammo); press(B, SETTLE)
press(SELECT, SETTLE); add(0, function() snap('sel_a') end)
press(SELECT, SETTLE); add(0, function() snap('sel_b') end)
press(SELECT, SETTLE); add(0, function() snap('sel_c') end)
-- the Temporary_Weapon in the bag with a Special_Item selected: the Special_Item's icon wins; dropping the selection (SELECT back to 0) shows the Temporary_Weapon's again
to_act(ACT.uses); press(B, SETTLE)
press(SELECT, SETTLE); add(0, function() snap('bag_sel1') end)
press(SELECT, SETTLE); add(0, function() snap('bag_sel2') end)
press(SELECT, SETTLE); add(0, function() snap('bag_sel0') end)
-- the Canteen
add(0, function() grant_id = 10 end); add(SETTLE, function() snap('canteen') end)
-- a death: 5 Health left, 5 damage (the test action); the key icon stays while dead and after the respawn; the Temporary_Weapon is removed by the respawn (wpn_death)
add(0, function() wr8('ph_health', 5) end); add(4, function() end)
to_act(ACT.damage); press(B, 0)
add(0, function() end, function() return rd8('ph_state') == 6 end)
add(SETTLE, function() snap('dead') end)
press(SELECT, 0)                                                       -- in the DEAD state SELECT is the respawn button (tour.c)
add(0, function() end, function() return rd8('ph_state') ~= 6 and rd8('tf_mode') == 0 and rd8('ph_health') > 0 end)
add(60, function() snap('respawn') end)
add(0, function() info('lag_frames', table.concat(lag_frames, ',')); info('lag_total', rd8('lag_count')); info('frames', frame_number()); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 6000 then expect_true('route finished in time', false, tostring(idx)); info('stuck', table.concat({ rd8('ph_state'), rd8('ph_health'), rd8('tf_mode'), rd8('rl_index'), rd8('wpn_sel') }, ',')); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
