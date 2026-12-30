-- Task 10.8 part 3d: per-pass hashes of a replay of test_harness/recordings/arena.txt with the input fed per main-loop pass (so lag does not move the game): OAM, the bytes queued for the PPU, the HUD
-- nametable row, and the state (Player, Weapons, Enemy pool, projectile pool, Health). Used by test_harness/replay_compare.py.
-- per-pass capture: input keyed by main-loop pass (frame_begin count), so lag does not move the game. Per pass: hash of OAM, of the bytes queued in ppu_buf, of the HUD nametable row, of the state.
local pass = 0
emu.addEventCallback(function()
  local m = PREC[pass + 1] or 0
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPU = emu.memType.nesMemory
local function h(acc, b) return ((acc ~ b) * 16777619) & 0xFFFFFFFF end
local tail0 = 0
local out = {}
local nt = {}
local OAM = sym('oam_buf'); local BUF = sym('ppu_buf'); local TAIL = sym('ppu_tail')
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function state()
  local a = 2166136261
  for _, v in ipairs({ rd8('rl_index'), rd8('ph_state'), rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd16('ph_vx'), rd16('ph_vy'), rd16('rl_cam'), rd8('ph_health'), rd8('tf_mode'),
           rd8('wpn_sel'), rd8('wpn_tmp_type'), rd16('wpn_tmp_val'), rd8(sym('wpn_ammo')), rd8(sym('wpn_ammo') + 1), rd8(sym('wpn_ammo') + 2), rd16('ability_mask'), rd8('wpn_swing_phase'), rd8('pk_mask') }) do
    a = h(a, v & 255); a = h(a, (v >> 8) & 255)
  end
  for i = 0, 3 do for _, n in ipairs({ 'enemy_state', 'enemy_def', 'enemy_health', 'enemy_xl', 'enemy_xyhi', 'enemy_yl', 'enemy_timer', 'enemy_hit', 'enemy_flags' }) do a = h(a, rd8(sym(n) + i)) end end
  for i = 0, 3 do a = h(a, rd8(sym('proj_owner') + i)) end
  for i = 0, 7 do for _, n in ipairs({ 'proj_kind', 'proj_xlo', 'proj_xhi', 'proj_ylo', 'proj_yhi', 'proj_age', 'proj_vx', 'proj_vy' }) do a = h(a, rd8(sym(n) + i)) end end
  return a
end
emu.addMemoryCallback(function()
  pass = pass + 1
  tail0 = emu.read(TAIL, CPU)
  local a = 2166136261
  for i = 0, 31 do a = h(a, ppu_read(0x2040 + i)) end
  nt[pass] = a
end, emu.callbackType.exec, sym('frame_begin'))
emu.addMemoryCallback(function()
  local o = 2166136261
  for i = 0, 255 do o = h(o, emu.read(OAM + i, CPU)) end
  local q = 2166136261
  local t = emu.read(TAIL, CPU)
  local i = tail0
  while i ~= t do q = h(q, emu.read(BUF + i, CPU)); i = (i + 1) & 127 end
  out[#out + 1] = string.format('%x:%x:%x:%x', o, q, nt[pass] or 0, state())
  if pass >= NPASS then
    local chunk, k = {}, 0
    for j = 1, #out do
      chunk[#chunk + 1] = out[j]
      if #chunk == 500 then k = k + 1; info('c' .. k, table.concat(chunk, ',')); chunk = {} end
    end
    if #chunk > 0 then k = k + 1; info('c' .. k, table.concat(chunk, ',')) end
    info('nchunks', k)
    finish()
  end
end, emu.callbackType.exec, sym('frame_end'))
