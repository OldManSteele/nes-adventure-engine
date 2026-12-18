-- Task 13A.3 part C: the lasso rope of the arena ROM (engine/src/oam_build.s, effects category). Prepended by the test: LASSO_SEL (the lasso's SELECT position), POINTS_L1_X/Y (the first Grapple_Point of the lasso Room),
-- FAR_X (the Player x under the second point at the longest pull). The Player (Main_Weapon: a melee row) walks into the lasso Room (the route of arena_grapple_draw.lua), then four cases, each recorded once a pass at frame_end
-- (the OAM buffer and the Player state belong to the same pass there): `atk` the attack press under the first point with the Main_Weapon selected, `pull` SELECT then B under it, `miss` SELECT then B where no point is in
-- reach, `far` B from 85 pixels below the second point (more positions than the rope's 8 Tiles). A record is `state,swing_phase,lag,ph_x,ph_y,hbx,hby,hbw,hbh,cam` then the rope Tiles (Tile $5E) as `y/x` and the ring Tiles
-- (Tile $5D) as `R:y/x`, all from the OAM buffer. Info keys: `<case>` = the records, `;`-separated. Used by test_arena_rope.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local rec, recording = {}, nil
emu.addMemoryCallback(function()
  if not recording then return end
  local lag = (emu.read(sym('lag_flag'), CPUMEM) ~= 0) and 1 or 0
  local t = { rd8('ph_state'), rd8('wpn_swing_phase'), lag, rd16(sym('ph_x') + 1), rd16(sym('ph_y') + 1), rd8('ph_hbx'), rd8('ph_hby'), rd8('ph_hbw'), rd8('ph_hbh'), rd16('rl_cam') }
  local s = table.concat(t, ',')
  for n = 0, 63 do
    local a = sym('oam_buf') + n * 4
    local y, tile = emu.read(a, CPUMEM), emu.read(a + 1, CPUMEM)
    if y ~= 0xFF and tile == 0x5E then s = s .. ',' .. y .. '/' .. emu.read(a + 3, CPUMEM) end
    if y ~= 0xFF and tile == 0x5D then s = s .. ',R:' .. y .. '/' .. emu.read(a + 3, CPUMEM) end
  end
  rec[#rec + 1] = s
end, emu.callbackType.exec, sym('frame_end'))
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)
  add(0, function() poke(x, y); pad_now = 0 end)
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
local function settle_camera(x, y)
  local cam_last, still = -1, 0
  add(0, function() end, function()
    wr8('ph_health', 50); poke(x, y)
    local c = rd16('rl_cam')
    still = (c == cam_last) and still + 1 or 0
    cam_last = c
    return still >= 10
  end)
end
local function press(mask, frames) add(0, function() pad_now = mask end); add(frames, function() pad_now = 0 end) end
local function case(name, x, y, sel, mask, frames)
  add(0, function() wr8('wpn_sel', 0); wr8('ph_health', 50); poke(x, y); pad_now = 0 end)
  add(12, function() end)
  if sel then press(0x20, 2); add(4, function() info('sel_' .. name, rd8('wpn_sel')) end) end
  add(0, function() rec = {}; recording = name end)
  press(mask, 2)
  add(frames, function() end)
  add(0, function() recording = nil; info(name, table.concat(rec, ';')) end)
  add(0, function() pad_now = 0 end)
  add(20, function() end)
end
add(20, function() end, loaded(0))
go(3, 232, 152, 0x01)
add(10, function() end)
go(5, 232, 152, 0x01)
add(0, function() wr8('ability_mask', 0x10) end)
settle_camera(48, 152)
case('atk', POINTS_L1_X - 8, 152, false, 0x40, 40)
case('pull', POINTS_L1_X - 8, 152, true, 0x40, 40)
case('miss', 300, 152, true, 0x40, 40)
case('far', FAR_X, 152, true, 0x40, 60)
add(0, function() finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 3000 then expect_true('route finished in time', false, tostring(idx) .. ' room ' .. rd8('rl_index') .. ' tf ' .. rd8('tf_mode')); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
