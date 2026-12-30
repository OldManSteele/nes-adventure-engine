-- Task 13.5 part E: the locked Door of the --message ROM (games/message_demo): the Player walks into the Door of `yard` without the Dynamite Ability, then with it.
-- Recorded: nt_<name> = hex of the nametables $2000 to $27FF, s_<name> = "rl_index,rl_orig,tf_mode,ph_state,blocked_calls,ability_mask0,tr_gates,px" at points; series r_<name> = per frame
-- "tf_mode:rl_index:the 128 bytes of the HUD rows (Tile rows 0 to 3 of nametable $2000)" (DOOR_X, the x from which the Player stands in the Door, is prepended by the test).
-- blocked_calls counts the calls of gate_blocked (the Engine's blocked-sound hook, called on TR_LOCKED; this ROM has no Sound_Engine, so the sound itself is checked by the compile test of build_tool).
-- The ROM starts in annex (Room 0) and the Player walks left through the Doorway into yard (Room 1). The Player is the ROM's own (the tour loop of tour.c: transition_frame, physics_step, triggers_test, gate_blocked on TR_LOCKED); the grant is the loop's test action 7 (hud_act, B) which
-- grants the Abilities and calls gate_update as item_apply does. Nothing is written to the Engine's state except hud_act.
local LEFT, UP, B = 0x02, 0x08, 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd16(sym('ph_x') + 1) end
local blocked_calls = 0
on_exec('gate_blocked', function() blocked_calls = blocked_calls + 1 end)
local function hud_rows()
  local t = {}
  for i = 0, 127 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function state()
  return table.concat({ rd8('rl_index'), rd8('rl_orig'), rd8('tf_mode'), rd8('ph_state'), blocked_calls, rd8('ability_mask'), rd8('tr_gates'), px() }, ',')
end
local function snap(key)
  local t = {}
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  info('nt_' .. key, table.concat(t))
  info('s_' .. key, state())
end
local rec, series = false, {}
on_frame(function(f)
  if rec then series[#series + 1] = rd8('tf_mode') .. ':' .. rd8('rl_index') .. ':' .. hud_rows() end
end)
local function start_rec() rec = true; series = {} end
local function stop_rec(name) rec = false; info('r_' .. name, table.concat(series, ';')) end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
add(40, function() snap('boot') end)
add(0, function() wr8('tr_sealed', 0); pad_now = LEFT end, function() wr8('tr_sealed', 0); return rd8('rl_index') == 1 and rd8('tf_mode') == 0 end)    -- tr_sealed is cleared by the harness (annex is the Boss Room of warden: its exits are sealed until the Boss is defeated, R11.10); the ROM starts in annex (Room 0): west through the Doorway into yard (Room 1), which arrives at its east side
add(0, function() pad_now = LEFT end, function() return px() <= DOOR_X end)
add(0, function() pad_now = 0 end)
add(10, function() snap('at_door') end)
add(0, function() pad_now = UP; start_rec() end)
add(40, function() snap('locked') end)
add(0, function() pad_now = 0; stop_rec('locked') end)
add(5, function() snap('cleared') end)
add(0, function() wr8('hud_act', 7); pad_now = B end)
add(2, function() pad_now = 0 end)
add(10, function() snap('granted') end)
add(0, function() pad_now = UP; start_rec() end, function() return rd8('rl_index') == 2 and rd8('tf_mode') == 0 end)
add(0, function() pad_now = 0; stop_rec('open'); snap('entered') end)
add(0, function() info('frames', frame_number()); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then stop_rec('open'); expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
