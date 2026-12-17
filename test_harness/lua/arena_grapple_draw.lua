-- Engine fix list item 6: the Grapple_Point rings of the arena ROM (task 13.3 part F2: the effects category of oam_build.s; grapple_draw of arena_draw_a.s until then). Route by Player position writes and the Doorways (as arena_shots.lua): the yard, the armory
-- (no Grapple_Point: `g_armory`), the lasso Room with the Player at x 48 (Camera at 0: `g_lasso_0`), then at x 400 (the Camera scrolled right: `g_lasso_far`). A `g_<name>` line is
-- cam;y/tile/attr/x of the OAM entries that are rings (Tile $5D, palette 1), in OAM order. Used by test_arena_grapple_draw.py.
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
local function snap(name)
  local t = {}
  for n = 0, 63 do
    local a = sym('oam_buf') + n * 4
    if emu.read(a, CPUMEM) ~= 0xFF and emu.read(a + 1, CPUMEM) == 0x5D then
      t[#t + 1] = emu.read(a, CPUMEM) .. '/' .. emu.read(a + 1, CPUMEM) .. '/' .. emu.read(a + 2, CPUMEM) .. '/' .. emu.read(a + 3, CPUMEM)
    end
  end
  info('g_' .. name, rd16('rl_cam') .. ';' .. table.concat(t, ' '))
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)                          -- next to a Doorway, the direction held until the Room is loaded
  add(0, function() poke(x, y); pad_now = 0 end)
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
add(20, function() end, loaded(0))
go(3, 232, 152, 0x01)                                        -- yard east -> armory
add(10, function() wr8('ph_health', 50); snap('armory') end)
go(5, 232, 152, 0x01)                                        -- armory east -> lasso (a Fade_Transition)
add(0, function() wr8('ph_health', 50); poke(48, 152) end)
add(40, function() wr8('ph_health', 50); poke(48, 152) end)
local cam_last, still = -1, 0
add(0, function() end, function()                            -- the Camera has settled
  wr8('ph_health', 50); poke(48, 152)
  local c = rd16('rl_cam')
  still = (c == cam_last) and still + 1 or 0
  cam_last = c
  return still >= 10
end)
add(0, function() snap('lasso_0') end)
add(0, function() poke(400, 152) end)
cam_last, still = -1, 0
add(0, function() end, function()
  wr8('ph_health', 50); poke(400, 152)
  local c = rd16('rl_cam')
  still = (c == cam_last) and still + 1 or 0
  cam_last = c
  return still >= 10
end)
add(0, function() snap('lasso_far') end)
add(0, function() finish() end)
local idx, left, began = 1, nil, false               -- the runner of arena_shots.lua: a step's function runs after its wait, then its condition is waited for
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
