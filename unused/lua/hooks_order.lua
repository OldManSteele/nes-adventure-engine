-- Task 13.6 part D: one scripted run of the hook demo ROM (`nesbuild build games/hook_demo --hooks`) that records every hook call of all nine events in call order, with the frame and the
-- Player state / Room at the call ("event:a0:a1:frame:ph_state:rl_index"; the arguments are read as in hooks_events.lua: the last in A, an earlier one at the top of the software stack).
-- The route joins those of hooks_items.lua and hooks_events.lua: boot (game_start, frame_update every frame), an Ability Item collected (item_collected, ability_acquired), the Boss put into the
-- dying state and its reward collected (enemy_defeated, item_collected, ability_acquired), the west Doorway (room_exit, room_enter), a hit (player_damaged), a refused hit, a fatal hit
-- (player_damaged, player_death), SELECT: the respawn (room_enter after arrive, no room_exit). Marks: name:records so far:frame. Records: seq, marks, fu_frames, tf (per frame tf_mode, for the gaps in frame_update).
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local seq, fu, marks, tfs = {}, {}, {}, {}
local function rec(ev, a0, a1)
  seq[#seq + 1] = ev .. ':' .. a0 .. ':' .. a1 .. ':' .. frame_number() .. ':' .. rd8('ph_state') .. ':' .. rd8('rl_index')
  if ev == 3 then fu[#fu + 1] = frame_number() end
end
local function in_hook_bank() return rd8('bank_r6') == 0 end
local function arg_a() return emu.getState()['cpu.a'] end
local function arg_top() return emu.read(rd16('sp'), emu.memType.nesMemory) end
on_exec('hook_game_start', function() if in_hook_bank() then rec(0, 0, 0) end end)
on_exec('hook_room_enter', function() if in_hook_bank() then rec(1, arg_a(), 0) end end)
on_exec('hook_room_exit', function() if in_hook_bank() then rec(2, arg_a(), 0) end end)
on_exec('hook_frame_update', function() if in_hook_bank() then rec(3, 0, 0) end end)
on_exec('hook_enemy_defeated', function() if in_hook_bank() then rec(4, arg_top(), arg_a()) end end)
on_exec('hook_item_collected', function() if in_hook_bank() then rec(5, arg_top(), arg_a()) end end)
on_exec('hook_ability_acquired', function() if in_hook_bank() then rec(6, arg_a(), 0) end end)
on_exec('hook_player_damaged', function() if in_hook_bank() then rec(7, arg_top(), arg_a()) end end)
on_exec('hook_player_death', function() if in_hook_bank() then rec(8, 0, 0) end end)
local function mark(name) marks[#marks + 1] = name .. ':' .. #seq .. ':' .. frame_number() end
local pending, boss_calls = nil, 0
on_exec('wait_frame', function()
  if pending ~= nil then
    local slot = pending
    pending = nil
    wr16('ptr4', sym('item_collect')); wr8('tmp4', 6)
    emu.setState({ ['cpu.a'] = slot, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
  elseif boss_calls > 0 then
    boss_calls = boss_calls - 1
    wr16('ptr4', sym('boss_frame')); wr8('tmp4', 4)
    emu.setState({ ['cpu.a'] = 0, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
  end
end)
local reward = 255
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
add(120, function() mark('boot') end)
add(0, function() wr8('item_id', 0); wr8('item_fl', 6); wr8('item_cf', 1); pending = 0 end)
add(3, function() mark('item') end)
add(0, function() for i = 0, 5 do wr8(sym('item_id') + i, 255) end; wr8('boss_flags', 0); wr8('boss_state', 5 * 32); boss_calls = 80 end)
add(90, function() mark('defeated')
  for i = 0, 5 do if reward == 255 and rd8(sym('item_id') + i) ~= 255 then reward = i end end
  if reward ~= 255 then pending = reward end end)
add(3, function() mark('reward') end)
add(30, function() wr8('boss_state', 0); wr8('tr_sealed', 0); poke(12, 152); pad_now = 0x02 end, loaded(1))
add(0, function() pad_now = 0 end)
add(60, function() mark('yard') end)
add(0, function() pad_now = 0x40 end)
add(2, function() pad_now = 0 end)
add(6, function() mark('hit') end)
add(0, function() end, function() return rd8('ph_inv') == 0 end)
add(4, function() wr8('ph_health', 3); mark('before_fatal') end)
add(0, function() pad_now = 0x40 end)
add(2, function() pad_now = 0 end)
add(6, function() mark('fatal') end)
add(0, function() pad_now = 0x20 end)
add(2, function() pad_now = 0 end)
add(0, function() end, function() return rd8('tf_mode') == 0 and rd8('ph_state') ~= 6 and #fu > 0 and marks[#marks]:sub(1, 5) == 'fatal' end)
add(60, function() mark('respawned') end)
add(0, function()
  info('seq', table.concat(seq, ';')); info('marks', table.concat(marks, ';')); info('fu_frames', table.concat(fu, ',')); info('tf', table.concat(tfs, ','))
  info('reward', reward); info('rs_room', rd8('rs_room')); info('frames', frame_number())
  finish()
end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  tfs[#tfs + 1] = rd8('tf_mode')
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
