-- Task 14.1 part D: the Environment (R10.26, env.c, -D ENV) and the drifting Metatile (R54, -D DRIFT) in the game ROM (`nesbuild build games/game_env --game`, test_game_rom.py). Room start has a drain Environment
-- (2 Health every 60 frames, key item Canteen) and a belt (belt_right, 0.5 pixel a frame) under columns 1 to 7; Room hub holds the Item `canteen`. The route: the title, START, 120 frames standing on the belt (no input),
-- then RIGHT with a jump every 40 frames through the east Doorway into hub (a Transition_Scroll), RIGHT to the Item, its Ability message (task 14.2 part A), 300 frames more with the key item.
-- Records (info):
--   fr   = items joined by ';', one for each frame from the first Playfield frame: t:fl_phase:tf_mode:ph_state:ph_drift:x24:health:inv:flags:vis:env_t:calls:envcyc
--        x24 = ph_x as 24 bits (pixel * 256 + fraction), vis = 1 when OAM entry 0 (the Player) is on screen, calls = calls of env_frame in this frame, envcyc = its cycles from entry to return (0 with no call)
--   ev   = items joined by ';': frame:event  every sound_event call (the A register: the event id);  sfx = frame:effect  every famistudio_sfx_play
--   ids  = the ability_mask byte of the Canteen (byte 1, bit 2) is set at the end: 1 or 0
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, A, START = 0x01, 0x80, 0x10
local fr, ev, sfx = {}, {}, {}
local calls = 0
local env_from, env_sp, env_rets, env_cycles = nil, nil, {}, 0
emu.addMemoryCallback(function()                           -- env_frame entry to return (as hook_overrun.lua: the return address is on the hardware stack; an interrupt inside counts)
  if rd8('bank_r6') ~= 7 then return end
  calls = calls + 1
  local sp = emu.getState()['cpu.sp']
  local ret = emu.read(0x100 + ((sp + 1) & 255), emu.memType.nesMemory) + emu.read(0x100 + ((sp + 2) & 255), emu.memType.nesMemory) * 256 + 1
  env_from, env_sp = cycles(), sp
  if not env_rets[ret] then
    env_rets[ret] = true
    emu.addMemoryCallback(function()
      if env_from and emu.getState()['cpu.sp'] == ((env_sp + 2) & 255) then env_cycles = cycles() - env_from; env_from = nil end
    end, emu.callbackType.exec, ret)
  end
end, emu.callbackType.exec, sym('env_frame'))
on_exec('_sound_event', function() ev[#ev + 1] = frame_number() .. ':' .. emu.getState()['cpu.a'] end)
on_exec('famistudio_sfx_play', function() sfx[#sfx + 1] = frame_number() .. ':' .. emu.getState()['cpu.a'] end)
local function x24() return rd8('ph_x') + rd16(sym('ph_x') + 1) * 256 end
local function vis() return emu.read(0x200, emu.memType.nesMemory) ~= 0xFF and 1 or 0 end
local function key() return (rd8(sym('ability_mask') + 1) >> 2) & 1 end
local st, t, pt = 'title', 0, 0
local function done()
  info('fr', table.concat(fr, ';')); info('ev', table.concat(ev, ';')); info('sfx', table.concat(sfx, ';')); info('key', key()); info('end', st)
  finish()
end
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); done(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 'stand'; t = 0; pt = 0 end
  end
  if st ~= 'title' and st ~= 'starting' then
    pt = pt + 1
    if st == 'stand' then
      pad_now = 0
      if pt >= 120 then st = 'walk'; t = 0 end
    elseif st == 'walk' then
      pad_now = RIGHT | ((t % 40 < 12) and A or 0)
      if rd8('rl_index') == 2 and rd8('tf_mode') == 0 and t > 30 then st = 'item'; t = 0 end
    elseif st == 'item' then
      pad_now = RIGHT
      if key() == 1 then pad_now = 0; st = 'after'; t = 0 end
    elseif st == 'after' then
      pad_now = 0
      if rd8('ph_state') == 7 then t = 0 end                 -- task 14.2 part A: the Ability message of the canteen freezes the Player (PH_ST_FROZEN); the 300 frames count from its end
      if t >= 300 then done(); return true end
    end
  end
  if st ~= 'title' then                                        -- from the START on: the New Game's fade (fl_phase 2, no env_frame call) and then every Playfield frame
    fr[#fr + 1] = table.concat({ pt, rd8('fl_phase'), rd8('tf_mode'), rd8('ph_state'), rd8('ph_drift'), x24(), rd8('ph_health'), rd8('ph_inv'), rd8('ph_flags'), vis(), rd8('env_t'), calls, env_cycles }, ':')
  end
  calls, env_cycles = 0, 0
end)
