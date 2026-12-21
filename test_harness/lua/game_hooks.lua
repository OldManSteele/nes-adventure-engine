-- Task 14.1 part D: the Game_Hooks of the game ROM (`nesbuild build games/game_hooks --game`, test_game_hooks.py). The route: the title, START (New Game: game_start), RIGHT with B pressed every 8th frame in Room
-- `start` until the Enemy `grunt` is killed (combat.s @kill: enemy_defeated at the killing hit), on to the east Doorway (a Transition_Scroll into `hub`: room_exit, room_enter), then RIGHT with B in `hub` until the
-- Boss `warden` is killed (combat.s apply_boss @kill: enemy_defeated at the killing hit), then 240 frames more (the defeat animation, boss_defeat at the despawn, the reward), when boss.c's own site must not fire again, then LEFT through the west Doorway of hub back to start (a second Transition_Scroll, no Boss to load).
-- Records (info):
--   log   = hook_log (40 bytes, hex), n = hook_n
--   defeat = items joined by ';': frame:slot:archetype:boss_state:boss_health:rl_index:enemy_state of the slot (0 for the Boss_Slot):boss_flags   read when hook_enemy_defeated runs (bank 0 mapped)
--   tx = items joined by ';': kind:cycles:frame:tf_mode, one per frame of the two Transition_Scrolls (start to hub, then hub to start), kind first / mid / last (the cycles of the main loop frame, frame_begin to frame_end, interrupts inside)
--   hookc = items joined by ';': name:calls:worst cycles, entry to return, of each hook function and of hook_call (the switch, with the function inside)
--   call = "first:<cycles>,<cycles>;last:<cycles>,<cycles>": transition_frame entry to return (bank 2 function; call_bank's return half is outside) of the first call and of the call that ends each of the two transitions
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, A, B, START = 0x01, 0x80, 0x40, 0x10
local defeats = {}
on_exec('hook_enemy_defeated', function()          -- hook_enemy_defeated(slot, archetype): the last argument is in A, the first at the top of the software stack (as hooks_items.lua)
  if rd8('bank_r6') == 0 then
    local slot, arch = emu.read(rd16('sp'), emu.memType.nesMemory), emu.getState()['cpu.a']
    local state = slot < 4 and rd8(sym('enemy_state') + slot) or 0
    defeats[#defeats + 1] = table.concat({ frame_number(), slot, arch, rd8('boss_state'), rd8('boss_health'), rd8('rl_index'), state, rd8('boss_flags') }, ':')
  end
end)
-- the cycles of each main loop frame, with the Transition_Scroll frames kept
local began, tx, prev_mode, tx_on = nil, {}, 0, false
local first_calls, last_calls = {}, {}
emu.addMemoryCallback(function() began = cycles() end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  if not began then return end
  local d, mode = cycles() - began, rd8('tf_mode')
  began = nil
  if mode == 1 and prev_mode == 0 then tx[#tx + 1] = 'first:' .. d .. ':' .. frame_number() .. ':' .. mode; tx_on = true
  elseif mode == 0 and prev_mode == 1 then tx[#tx + 1] = 'last:' .. d .. ':' .. frame_number() .. ':' .. mode; tx_on = false
  elseif mode == 1 then tx[#tx + 1] = 'mid:' .. d .. ':' .. frame_number() .. ':' .. mode end
  prev_mode = mode
end, emu.callbackType.exec, sym('frame_end'))
-- transition_frame (bank 2): entry to return, as hook_overrun.lua does for a hook function
local tf_from, tf_sp, tf_rets, calls_seen = nil, nil, {}, 0
emu.addMemoryCallback(function()
  if rd8('bank_r6') ~= 2 then return end
  local sp = emu.getState()['cpu.sp']
  local ret = emu.read(0x100 + ((sp + 1) & 255), emu.memType.nesMemory) + emu.read(0x100 + ((sp + 2) & 255), emu.memType.nesMemory) * 256 + 1
  tf_from, tf_sp = cycles(), sp
  tf_start_mode = rd8('tf_mode')
  if not tf_rets[ret] then
    tf_rets[ret] = true
    emu.addMemoryCallback(function()
      if tf_from and emu.getState()['cpu.sp'] == ((tf_sp + 2) & 255) then
        local d = cycles() - tf_from
        tf_from = nil
        local mode_after = rd8('tf_mode')
        if tf_start_mode == 0 and mode_after == 1 then first_calls[#first_calls + 1] = d
        elseif tf_start_mode == 1 and mode_after == 0 then last_calls[#last_calls + 1] = d end
      end
    end, emu.callbackType.exec, ret)
  end
end, emu.callbackType.exec, sym('transition_frame'))
-- the cycles of each hook function and of hook_call (entry to return, as hook_overrun.lua; an interrupt inside counts)
local hstat = {}
local function measure(name)
  local c = { calls = 0, max = 0, from = nil, sp = nil, rets = {} }
  hstat[name] = c
  emu.addMemoryCallback(function()
    if rd8('bank_r6') ~= 0 then return end
    local sp = emu.getState()['cpu.sp']
    local ret = emu.read(0x100 + ((sp + 1) & 255), emu.memType.nesMemory) + emu.read(0x100 + ((sp + 2) & 255), emu.memType.nesMemory) * 256 + 1
    c.from, c.sp = cycles(), sp
    if not c.rets[ret] then
      c.rets[ret] = true
      emu.addMemoryCallback(function()
        if c.from and emu.getState()['cpu.sp'] == ((c.sp + 2) & 255) then
          local d = cycles() - c.from
          c.calls, c.from = c.calls + 1, nil
          if d > c.max then c.max = d end
        end
      end, emu.callbackType.exec, ret)
    end
  end, emu.callbackType.exec, sym(name))
end
for _, n in ipairs({ 'hook_game_start', 'hook_room_enter', 'hook_room_exit', 'hook_enemy_defeated', 'hook_call' }) do measure(n) end
local st, t, killed_enemy, killed_boss = 'title', 0, false, false
local function kills() return #defeats end
local function done(extra)
  info('log', (function() local s = {} for i = 0, 39 do s[#s + 1] = string.format('%02x', rd8(sym('hook_log') + i)) end return table.concat(s) end)())
  info('n', rd8('hook_n'))
  info('defeat', table.concat(defeats, ';'))
  info('tx', table.concat(tx, ';'))
  info('call', 'first:' .. table.concat(first_calls, ',') .. ';last:' .. table.concat(last_calls, ','))
  local h = {}
  for _, n in ipairs({ 'hook_game_start', 'hook_room_enter', 'hook_room_exit', 'hook_enemy_defeated', 'hook_call' }) do h[#h + 1] = n .. ':' .. hstat[n].calls .. ':' .. hstat[n].max end
  info('hookc', table.concat(h, ';'))
  info('end', st)
  finish()
end
on_frame(function(f)
  t = t + 1
  if f > 6000 then expect_true('route finished in time', false, st .. ' ' .. t); done(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 'enemy'; t = 0 end
  elseif st == 'enemy' then
    pad_now = RIGHT | ((t % 8 < 2) and B or 0)
    if kills() >= 1 then pad_now = RIGHT; st = 'walk'; t = 0 end
  elseif st == 'walk' then
    pad_now = RIGHT | ((t % 40 < 12) and A or 0)                -- the step of Room start (columns 19 and 20) needs a jump
    if rd8('rl_index') == 2 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 30 then st = 'boss'; t = 0 end
  elseif st == 'boss' then
    local toward = (rd16(sym('ph_x') + 1) + 14 < rd16(sym('boss_x'))) and RIGHT or 0           -- walk right from the west Doorway to 14 pixels from the Boss, then stand facing it and swing
    if t > 40 then pad_now = toward | ((t % 8 < 2) and B or 0) else pad_now = 0 end
    if kills() >= 2 then pad_now = 0; st = 'after'; t = 0 end
  elseif st == 'after' then
    if t >= 240 then st = 'back'; t = 0 end
  elseif st == 'back' then                                       -- the west Doorway of hub: a Transition_Scroll into start (the Boss is defeated: no Boss to load there), arrival at the east end
    pad_now = 0x02
    if rd8('rl_index') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 30 then pad_now = 0; st = 'end'; t = 0 end
  elseif st == 'end' then
    if t >= 30 then st = 'after'; done(); return true end
  end
end)
