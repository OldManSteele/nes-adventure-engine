-- Task 10.7 part G1: replays test_harness/recordings/arena.txt (fed by run_rom's `recording`) and writes the per-frame state of the arena ROM. Used by test_arena_session.py.
-- Prepended before this script: lib.lua (by the runner), then the global RUN_FRAMES (the frame at which the run ends). It reads the ROM's state by symbol and writes nothing to it.
-- HARNESS INFO keys: session_fields and sf<frame> (the format of harness/statehash.py). Part G2 adds the cycle figures of every main-loop pass: passes (their number) and slow
-- (the passes whose frame figure, NMI that released the pass to frame_end, is above 29,780, or whose logic, frame_begin to frame_end, is above 23,980: frame;frame figure;logic;load;
-- Room;live Enemies;live Enemy projectiles;live Player projectiles;Swing phase;controller, separated by '/'). Which passes are load passes is decided by the test (the load column and the boot mark).
local FIELDS = { "pad", "room", "state", "x", "y", "vx", "vy", "cam", "hp", "tf", "sel", "tmptype", "tmpval", "ammo0", "ammo1", "ammo2", "abil", "e0", "e1", "e2", "e3", "ex", "pk", "lag" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function pos(name) return s16(sym(name) + 1) end
local function enemy(i)                                  -- Lifecycle_State, definition, health and X of an Enemy_Pool entry, as one number
  local st = rd8(sym('enemy_state') + i)
  if st == 0 then return 0 end
  return (st << 24) | (rd8(sym('enemy_def') + i) << 20) | (rd8(sym('enemy_health') + i) << 12) | (rd8(sym('enemy_xl') + i) << 4) | (rd8(sym('enemy_xyhi') + i) & 15)
end
local function fields()
  return { rd8('playtest_pad'), rd8('rl_index'), rd8('ph_state'), pos('ph_x'), pos('ph_y'), s16('ph_vx'), s16('ph_vy'), rd16('rl_cam'), rd8('ph_health'), rd8('tf_mode'),
           rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8(sym('wpn_ammo') + 2), rd16('ability_mask'),
           enemy(0), enemy(1), enemy(2), enemy(3), rd8('enemy_yl'), rd8('pk_mask'), rd8('lag_count') }
end
info('session_fields', table.concat(FIELDS, ','))
-- the cycles of every pass (the way arena_cycles.lua measures them): a pass in which the Room or tf_mode changed is a load pass
local FRAME_LIMIT, LOGIC_LIMIT = 29780, 23980
local began, room_began, mode_began, nmi_rel, passes, slow = 0, 0, 0, 0, 0, {}
local function count_kind(first, last) local n = 0 for i = first, last do if rd8(sym('proj_kind') + i) ~= 0 then n = n + 1 end end return n end
emu.addMemoryCallback(function() if rd8('main_waiting') == 1 then nmi_rel = cycles() end end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() began = cycles(); room_began = rd8('rl_index'); mode_began = rd8('tf_mode') end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  if began == 0 then return end
  local logic, tot = cycles() - began, cycles() - nmi_rel
  local load = (rd8('rl_index') ~= room_began or mode_began ~= 0 or rd8('tf_mode') ~= 0) and 1 or 0
  passes = passes + 1
  if tot > FRAME_LIMIT or logic > LOGIC_LIMIT then
    local live = 0
    for i = 0, 3 do if rd8(sym('enemy_state') + i) ~= 0 then live = live + 1 end end
    slow[#slow + 1] = table.concat({ frame_number() + 1, tot, logic, load, rd8('rl_index'), live, count_kind(4, 7), count_kind(0, 3), rd8('wpn_swing_phase'), rd8('playtest_pad') }, ';')
  end
end, emu.callbackType.exec, sym('frame_end'))
on_frame(function(f)
  info('sf' .. f, table.concat(fields(), ','))
  if f == RUN_FRAMES then
    info('passes', passes); info('slow', table.concat(slow, '/'))
    finish()
    return true
  end
end)
