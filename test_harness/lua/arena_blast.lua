-- Engine fix list item 13: the dynamite of the arena ROM (thrown further, one at a time, an explosion drawn). Controller input only, except the Player's position, the Dynamite Ability,
-- the selection of dynamite_blast and its Item_Ammo (RAM writes, as arena_draw.lua gives the spear), and the Enemy_Pool kept empty so that nothing is hit. In the yard the Player stands
-- on the floor facing right and presses B; a second press 5 frames later must be refused. Every pass after the first press, `f_<n>` = Player slots 0 to 3 (kind:x,y), explosion entries (y/x/tile/attr), the Item_Ammo, cam_x, vcam_y, ph_paused. `brk` counts the IRQ entries made by a BRK (engine fix list item 13: cc65 had put data words at the start of explode_frame, and every shot ran them). Then a second throw, START (pause) on its 3rd explosion pass for 20 passes, START again: `p_<n>` lines.
-- DYN_SEL (the selection of dynamite_blast), DYN_ABILITY (its Ability bit) and KIND (its proj_kind) are prepended by test_arena_blast.py.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local CPUMEM = emu.memType.nesMemory
local function oam(n, k) return emu.read(sym('oam_buf') + n * 4 + k, CPUMEM) end
-- Task 13.3 part F2: the builder draws the explosion in the effects category, compact behind the other categories and in the order of the flicker start: its entries are the ones with the Tile $5B in
-- palette 1 (y/x/tile/attr, in OAM order).
local function ex_entries()
  local o = {}
  for k = 0, 63 do
    local a = sym('oam_buf') + k * 4
    if emu.read(a, CPUMEM) ~= 255 and emu.read(a + 1, CPUMEM) == 0x5B and (emu.read(a + 2, CPUMEM) & 3) == 1 then
      o[#o + 1] = emu.read(a, CPUMEM) .. '/' .. emu.read(a + 3, CPUMEM) .. '/' .. emu.read(a + 1, CPUMEM) .. '/' .. emu.read(a + 2, CPUMEM)
    end
  end
  return o
end
local function poke(x, y)
  wr8('ph_x', 0); wr16(sym('ph_x') + 1, x); wr8('ph_y', 0); wr16(sym('ph_y') + 1, y)
  wr16('ph_vx', 0); wr16('ph_vy', 0)
end
local function pcoord(name, i) return (rd8(sym(name .. 'lo') + i) | (rd8(sym(name .. 'hi') + i) << 8)) // 16 end
local function shot_line(tag, n)
  info(tag .. '_' .. n, table.concat({ rd8(sym('proj_kind')), pcoord('proj_x', 0), pcoord('proj_y', 0), rd16('cam_x'), rd16('vcam_y'),
    oam(8, 0), oam(8, 3), oam(8, 1), oam(8, 2), rd8(sym('enemy_state')), rd8(sym('enemy_health')), rd8('rl_index') }, ','))
end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
local function loaded(room) return function() return rd8('rl_index') == room and rd8('tf_mode') == 0 end end
local function go(room, x, y, pad)
  add(0, function() poke(x, y); pad_now = 0 end)
  add(6, function() pad_now = pad end, loaded(room))
  add(2, function() pad_now = 0 end)
end
local function fire_left(tag)
  add(0, function() pad_now = 0x02 end)
  add(2, function() pad_now = 0 end)
  add(1, function() pad_now = 0x40 end)
  local n = 0
  add(0, function() end, function()
    if n == 1 then pad_now = 0 end
    shot_line(tag, n)
    n = n + 1
    return n > 50
  end)
end

local brk = 0                                              -- IRQ entries with the B flag set: a BRK (an executed $00 byte); the split IRQ never has it
emu.addMemoryCallback(function()
  local st = emu.getState()
  if (emu.read(0x100 + ((st['cpu.sp'] + 1) & 255), emu.memType.nesMemory) & 0x10) ~= 0 then brk = brk + 1 end
end, emu.callbackType.exec, sym('irq'))
local function rec(key)
  local s = {}
  for k = 0, 3 do s[#s + 1] = rd8(sym('proj_kind') + k) .. ':' .. ((rd8(sym('proj_xhi') + k) << 4) | (rd8(sym('proj_xlo') + k) >> 4)) .. ',' .. ((rd8(sym('proj_yhi') + k) << 4) | (rd8(sym('proj_ylo') + k) >> 4)) end
  local o = ex_entries()
  info(key, table.concat(s, ' ') .. '|' .. table.concat(o, ' ') .. '|' .. rd8(sym('wpn_ammo') + DYN_SEL - 1) .. '|' .. rd16('cam_x') .. ',' .. rd16('vcam_y') .. ',' .. rd8('ph_paused'))
end
local function empty() for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end end
add(20, function() end, loaded(0))
add(0, function() poke(60, 152); wr16('ability_mask', DYN_ABILITY); wr8('wpn_sel', DYN_SEL); wr8(sym('wpn_ammo') + DYN_SEL - 1, 3); empty() end)
add(20, function() empty() end)
add(0, function() pad_now = 0x40 end)
local n = 0
add(0, function() end, function()
  n = n + 1
  empty()
  if n == 2 then pad_now = 0 end
  if n == 6 then pad_now = 0x40 end                          -- the second press, while the first stick flies
  if n == 7 then pad_now = 0 end
  rec('f_' .. n)
  return n >= 60
end)
add(0, function() poke(60, 152); empty() end)
add(10, function() empty() end)
add(0, function() pad_now = 0x40 end)
local m, started = 0, nil
add(0, function() end, function()
  m = m + 1
  empty()
  if m == 2 then pad_now = 0 end
  if not started and #ex_entries() > 0 then started = m end
  if started and m == started + 2 then pad_now = 0x10 end   -- START on the 3rd explosion pass
  if started and m == started + 3 then pad_now = 0 end
  if started and m == started + 22 then pad_now = 0x10 end  -- START again
  if started and m == started + 23 then pad_now = 0 end
  rec('p_' .. m)
  info('brk', brk)
  return m >= 90
end)
-- ===== forced detonations (the model test of the drawing: every ring radius, the blast at the Room edges, a scrolled Camera, a Vertical_Scrolling Room, a Room change). Driven per main-loop pass (frame_end),
-- so that lag does not repeat a record. A stick is thrown, moved to the chosen center (Room pixels; the functions read the Camera of the moment) with speed 0, and its slot freed one pass later: the
-- center copied by explode_frame is then the one read here (`<tag>_c` = x,y,Room), and the 13 passes after it are recorded (`<tag>_<n>` = the explosion entries y/x/tile/attr, cam_x, vcam_y, ph_paused, rl_index, tf_mode).
-- `<tag>_dead` is set when the stick was gone before it could be freed (the case is then not usable).
local fa, fi, f_active, forced_done, H0 = {}, 1, false, false, nil
local function fadd(fn) fa[#fa + 1] = fn end
local function fwait(n) local c = 0; fadd(function() c = c + 1; return c >= n end) end
local function fempty() for i = 0, 3 do wr8(sym('enemy_state') + i, 0) end; wr8('ph_health', H0) end
local function fgo(room, x, y, pad)
  fadd(function() fempty(); poke(x, y); pad_now = 0; return true end)
  fwait(6)
  fadd(function() pad_now = pad; return true end)
  fadd(function() fempty(); return rd8('rl_index') == room and rd8('tf_mode') == 0 end)     -- task 10.8a: the Room load spawns the entry wave; the pool is kept empty from the load on
  fadd(function() fempty(); pad_now = 0; return true end)
  fwait(2)
end
local function frec(tag, n, hook)
  local m = 0
  fadd(function()
    m = m + 1
    fempty()
    local o = ex_entries()
    info(tag .. '_' .. m, table.concat(o, ' ') .. '|' .. rd16('cam_x') .. ',' .. rd16('vcam_y') .. ',' .. rd8('ph_paused') .. ',' .. rd8('rl_index') .. ',' .. rd8('tf_mode'))
    if hook then hook(m) end
    return m >= n
  end)
end
local function fthrow(tag, fx, fy, after, n)
  local s, c = nil, 0
  fadd(function()
    fempty()
    wr8(sym('wpn_ammo') + DYN_SEL - 1, 3); wr8('wpn_sel', DYN_SEL); wr16('ability_mask', DYN_ABILITY)
    pad_now = 0x40; c = 0; s = nil
    return true
  end)
  fadd(function()
    fempty()
    c = c + 1
    if c == 2 then pad_now = 0 end
    for k = 0, 3 do if rd8(sym('proj_kind') + k) == KIND then s = k end end
    if s then
      pad_now = 0
      local x, y = fx(), fy()
      wr8(sym('proj_xlo') + s, (x & 15) << 4); wr8(sym('proj_xhi') + s, x >> 4)
      wr8(sym('proj_ylo') + s, (y & 15) << 4); wr8(sym('proj_yhi') + s, y >> 4)
      wr8(sym('proj_vx') + s, 0); wr8(sym('proj_vy') + s, 0)
      return true
    end
    if c > 40 then info(tag .. '_dead', 'nothrow'); s = -1; return true end
    return false
  end)
  fadd(function()
    fempty()
    if s == -1 then return true end
    if rd8(sym('proj_kind') + s) ~= KIND then info(tag .. '_dead', 'gone'); s = -1; return true end
    info(tag .. '_c', pcoord('proj_x', s) .. ',' .. pcoord('proj_y', s) .. ',' .. rd8('rl_index'))
    wr8(sym('proj_kind') + s, 0)
    return true
  end)
  frec(tag, n or 13, after)
  fwait(4)
end
local function cam() return rd16('cam_x') end
local function vcam() return rd16('vcam_y') end
local function k(v) return function() return v end end
fadd(function() H0 = rd8('ph_health'); return true end)
-- the yard (Non_Scrolling, Camera 0): the middle, the four edges, the corners
for i, c in ipairs({ { 128, 100 }, { 0, 100 }, { 5, 100 }, { 252, 100 }, { 255, 100 }, { 128, 3 }, { 128, 205 }, { 2, 2 }, { 253, 205 } }) do
  fthrow('y' .. i, k(c[1]), k(c[2]))
end
-- a Room change ends an explosion: a stick detonates in the yard, the Player takes the Door to the cellar on the 3rd explosion pass
fadd(function() fempty(); poke(60, 152); pad_now = 0; return true end)
fwait(6)
fthrow('rc', k(100), k(100), function(m) if m == 3 then poke(186, 152) end; if m == 7 then pad_now = 0x08 end; if rd8('rl_index') ~= 0 then pad_now = 0 end end, 90)
fadd(function() return rd8('rl_index') == 4 and rd8('tf_mode') == 0 end)
fwait(10)
-- back to the yard, the range (Horizontal_Scrolling; the Camera scrolled), the yard, the tower (Vertical_Scrolling)
fgo(0, 106, 152, 0x08)
fgo(1, 24, 152, 0x02)
fadd(function() poke(250, 152); return true end)
fwait(40)
for i, d in ipairs({ -6, 0, 4, 128, 250, 255 }) do fthrow('r' .. i, function() return cam() + d end, k(100)) end
fgo(0, 736, 152, 0x01)
fgo(2, 112, 24, 0x80)
fwait(20)
for i, d in ipairs({ -6, 0, 3, 100, 190, 205 }) do fthrow('t' .. i, k(128), function() return vcam() + d end) end
fgo(0, 112, 470, 0x00)
fadd(function() forced_done = true; return true end)
emu.addMemoryCallback(function()
  if not f_active or forced_done then return end
  if fa[fi] and fa[fi]() then fi = fi + 1 end
end, emu.callbackType.exec, sym('frame_end'))
add(0, function() f_active = true end, function() return forced_done end)
add(0, function() info('forced_cases', 'done'); finish() end)
local idx, left, began = 1, nil, false
on_frame(function(f)
  if f > 9000 then expect_true('route finished in time', false, tostring(idx)); finish(); return true end
  local s = steps[idx]
  if not s then return true end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end)
