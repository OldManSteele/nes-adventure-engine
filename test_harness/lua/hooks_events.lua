-- Task 13.6 part C1: the call sites of game_start, frame_update, player_damaged and player_death in the hook demo ROM (`nesbuild build games/hook_demo --hooks`). An exec callback on each hook
-- function (the hook bank is mapped: bank_r6 = 0 at the entry) records "event:a0:a1:frame" in the order of the calls; a0 and a1 are read the way cc65 passes them (the last argument in A, an earlier
-- one at the top of the software stack). The route: boot in the annex, a steady stretch of frames, the Doorway west to the yard (room_enter), a damage hit (B = the test action, 5 damage), a second hit
-- while the invincibility runs (refused), a fatal hit (Health 3), then more frames. Marks: <name> = the number of records so far. Records: seq, fu_frames (the frames of the frame_update calls), marks.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local seq, fu = {}, {}
local function rec(ev, a0, a1)
  seq[#seq + 1] = ev .. ':' .. a0 .. ':' .. a1 .. ':' .. frame_number()
  if ev == 3 then fu[#fu + 1] = frame_number() end
end
local function in_hook_bank() return rd8('bank_r6') == 0 end
local function arg_a() return emu.getState()['cpu.a'] end
local function arg_top() return emu.read(rd16('sp'), emu.memType.nesMemory) end
on_exec('hook_game_start', function() if in_hook_bank() then rec(0, 0, 0) end end)
on_exec('hook_room_enter', function() if in_hook_bank() then rec(1, arg_a(), 0) end end)
on_exec('hook_room_exit', function() if in_hook_bank() then rec(2, arg_a(), 0) end end)
on_exec('hook_frame_update', function() if in_hook_bank() then rec(3, 0, 0) end end)
on_exec('hook_player_damaged', function() if in_hook_bank() then rec(7, arg_top(), arg_a()) end end)
on_exec('hook_player_death', function() if in_hook_bank() then rec(8, 0, 0) end end)
local marks = {}
local function mark(name) marks[#marks + 1] = name .. ':' .. #seq .. ':' .. frame_number() .. ':' .. rd8('ph_health') .. ':' .. rd8('ph_state') .. ':' .. rd8('ph_inv') .. ':' .. rd8('rl_index') end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
add(120, function() mark('boot') end)
add(60, function() mark('steady') end)
add(0, function() wr8('boss_state', 0); wr8('tr_sealed', 0); poke(12, 152); pad_now = 0x02 end, loaded(1))   -- the Boss Room is sealed until the Boss is defeated (as hud_boss.lua)
add(0, function() pad_now = 0 end)
add(60, function() mark('yard') end)
add(0, function() pad_now = 0x40 end)
add(2, function() pad_now = 0 end)
add(6, function() mark('hit') end)
add(0, function() pad_now = 0x40 end)
add(2, function() pad_now = 0 end)
add(6, function() mark('refused') end)
add(0, function() end, function() return rd8('ph_inv') == 0 end)
add(4, function() wr8('ph_health', 3); mark('before_fatal') end)
add(0, function() pad_now = 0x40 end)
add(2, function() pad_now = 0 end)
add(6, function() mark('fatal') end)
add(60, function() mark('dead_later') end)
add(0, function()
  info('seq', table.concat(seq, ';')); info('marks', table.concat(marks, ';')); info('fu_frames', table.concat(fu, ','))
  info('hook_n', rd8('hook_n')); info('hook_frames', rd8('hook_frames')); info('frames', frame_number())
  finish()
end)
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
