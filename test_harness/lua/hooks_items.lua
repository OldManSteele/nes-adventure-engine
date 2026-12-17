-- Task 13.6 part C2: the hook calls of item_collected, ability_acquired and enemy_defeated (a Boss) in the hook demo ROM (`nesbuild build games/hook_demo --hooks`). Exec callbacks on the hook
-- functions record "event:a0:a1:frame" in call order (the last argument is in A, an earlier one at the top of the software stack, as hooks_events.lua). The route: boot in the annex (the Boss Room),
-- an Item (row 0, the Ability Item dynamite_item) put into pool entry 0 and item_collect(0) called from wait_frame through call_bank (as hud_item.lua), the pool emptied (255 = free), the Boss put into the dying state and boss_frame called once a frame (the hud loop does not) so that it
-- runs the defeat animation and boss_defeat, the reward Item of the Boss collected the same way. Marks: <name>:<records so far>:<frame>:<boss_state>:<ability_mask low byte>. Records: seq, marks, reward (the pool entry of the reward or 255).
local seq, marks = {}, {}
local function rec(ev, a0, a1) seq[#seq + 1] = ev .. ':' .. a0 .. ':' .. a1 .. ':' .. frame_number() end
local function in_hook_bank() return rd8('bank_r6') == 0 end
local function arg_a() return emu.getState()['cpu.a'] end
local function arg_top() return emu.read(rd16('sp'), emu.memType.nesMemory) end
on_exec('hook_enemy_defeated', function() if in_hook_bank() then rec(4, arg_top(), arg_a()) end end)
on_exec('hook_item_collected', function() if in_hook_bank() then rec(5, arg_top(), arg_a()) end end)
on_exec('hook_ability_acquired', function() if in_hook_bank() then rec(6, arg_a(), 0) end end)
local function mark(name) marks[#marks + 1] = name .. ':' .. #seq .. ':' .. frame_number() .. ':' .. rd8('boss_state') .. ':' .. (rd8('ability_mask') & 255) end
local pending, boss_calls = nil, 0
on_exec('wait_frame', function()
  if pending ~= nil then
    local slot = pending
    pending = nil
    wr16('ptr4', sym('item_collect')); wr8('tmp4', 6)
    emu.setState({ ['cpu.a'] = slot, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
  elseif boss_calls > 0 then                                     -- the hud ROM's loop does not call boss_frame: one call a frame through call_bank (bank 4), as the Boss ROMs do
    boss_calls = boss_calls - 1
    wr16('ptr4', sym('boss_frame')); wr8('tmp4', 4)
    emu.setState({ ['cpu.a'] = 0, ['cpu.x'] = 0, ['cpu.pc'] = sym('call_bank') })
  end
end)
local reward = 255
local steps = {}
local function add(wait, fn) steps[#steps + 1] = { wait = wait, fn = fn } end
add(120, function() mark('boot') end)
add(0, function() wr8('item_id', 0); wr8('item_fl', 6); wr8('item_cf', 1); pending = 0 end)
add(3, function() mark('item') end)
add(0, function() for i = 0, 5 do wr8(sym('item_id') + i, 255) end; wr8('boss_flags', 0); wr8('boss_state', 5 * 32); boss_calls = 80 end)                    -- LC_DYING: boss_frame starts the defeat animation (60 frames) and calls boss_defeat
add(90, function() mark('defeated')
  for i = 0, 5 do if reward == 255 and rd8(sym('item_id') + i) ~= 255 then reward = i end end
  if reward ~= 255 then pending = reward end end)
add(3, function() mark('reward') end)
add(30, function() info('seq', table.concat(seq, ';')); info('marks', table.concat(marks, ';')); info('reward', reward); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  idx = idx + 1; began = false
end)
