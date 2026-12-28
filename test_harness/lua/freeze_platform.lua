-- Task 29.2 part C (R60 criterion 4, design 5.26): a frozen Enemy is a solid box for the Player (games/freeze_world --game; test_freeze_platform.py).
-- The Enemies of the pool are the `fireball` (entry e0, the box), the `fireball_slow` (e1, a second box) and the `patrol` (e2). A box is made by writing the pool entry: EF_FROZEN ($80) in enemy_flags, the timer
-- in enemy_frz_lo/hi, the position, the Fireball's phase flying (so that a thaw lets it fall on: it flies, it ignores every Metatile). The other Enemies wait hidden for 65,535 frames. The Player is placed by writing
-- ph_x, ph_y, ph_vx, ph_vy, ph_flags (PH_STANDING = 1) and ph_state; the pad is driven by the script. Every number goes out with info(key, value); the records are "state:vx:vy:x:y:standing:coyote" per frame.
-- Geometry (from the enemy_table row of the Fireball and the hitbox of the Player) is reported too: box left, top, width, height, and hbx, hby, hbw, hbh.
--   A  lands on the box (placed in the air), stands on it for 200 frames; B jumps from it (and the same jump from the floor);
--   C  walks into its left and right sides on the floor;  D  jumps up under a box in the air (head bump);
--   E  walks off its edge, with a press of A K frames after leaving (K = 1, 3, 6), and the same on the edge of the brick ledge (a Metatile);
--   F  stands on it when its time ends;  G  the brick ledge (top y 128) from the floor, and from the box;  H  a Player that overlaps a box moves through it, nothing pushes him.
--   T  physics_step cycles (NMIs taken out) with no frozen Enemy, with two far from the Player, and with the Player standing on one.
local START, UP, DOWN, LEFT, RIGHT, A, B = 0x10, 0x08, 0x04, 0x02, 0x01, 0x80, 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function ent(k, e) return sym(k) + e end
local function s8(v) if v >= 128 then return v - 256 end return v end
local function s16(name) local v = rd16(sym(name)); if v >= 32768 then v = v - 65536 end return v end
local function plx() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function ply() local v = rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2); if v >= 32768 then v = v - 65536 end return v end
local function set_pos(e, x, y)
  wr8(ent('enemy_xl', e), x & 255); wr8(ent('enemy_xf', e), 0); wr8(ent('enemy_yl', e), y & 255); wr8(ent('enemy_yf', e), 0)
  wr8(ent('enemy_xyhi', e), (((y >> 8) & 15) << 4) | ((x >> 8) & 15))
end
local function set_astate(e, k, v) wr8(sym('enemy_astate') + e * 8 + k, v) end
local function find(def)
  for e = 0, 3 do if rd8(ent('enemy_def', e)) == def and rd8(ent('enemy_state', e)) ~= 0 then return e end end
  return -1
end
local function park(e)                                                    -- a Fireball that waits hidden for 65,535 frames, far from everything
  wr8(ent('enemy_flags', e), 0x40)
  set_astate(e, 4, 0); set_astate(e, 2, 255); set_astate(e, 3, 255)
  set_pos(e, 112, 160)
end
local row = { W = 0, H = 0, OX = 0, OY = 0 }
local function freeze(e, x, y, frames)                                    -- frozen at the entry origin (x, y); the box is the row's hitbox
  wr8(ent('enemy_flags', e), 0x80)
  wr8(ent('enemy_frz_lo', e), frames & 255); wr8(ent('enemy_frz_hi', e), frames >> 8)
  set_astate(e, 4, 1); set_astate(e, 0, 230); set_astate(e, 1, 0)
  wr8(ent('enemy_vyl', e), 0); wr8(ent('enemy_vyh', e), 0)
  set_pos(e, x, y)
end
local function box(x, y) return x + row.OX, y + row.OY end                -- left, top of a box whose entry origin is (x, y), facing right
local function put_player(x, y, standing)
  wr8(sym('ph_x'), 0); wr8(sym('ph_x') + 1, x & 255); wr8(sym('ph_x') + 2, (x >> 8) & 255)
  wr8(sym('ph_y'), 0); wr8(sym('ph_y') + 1, y & 255); wr8(sym('ph_y') + 2, (y >> 8) & 255)
  wr8(sym('ph_vx'), 0); wr8(sym('ph_vx') + 1, 0); wr8(sym('ph_vy'), 0); wr8(sym('ph_vy') + 1, 0)
  wr8(sym('ph_flags'), standing and 1 or 0)
  wr8(sym('ph_state'), standing and 0 or 1)
  wr8(sym('ph_coyote'), 0); wr8(sym('ph_buffer'), 0); wr8(sym('ph_land'), 0); wr8(sym('ph_drop'), 0); wr8(sym('ph_inv'), 0); wr8(sym('ph_kb'), 0)
  wr8('ph_health', 50)
end
local function sample()
  return rd8('ph_state') .. ':' .. s16('ph_vx') .. ':' .. s16('ph_vy') .. ':' .. plx() .. ':' .. ply() .. ':' .. (rd8('ph_flags') & 1) .. ':' .. rd8('ph_coyote')
end
local function record(n, out, pad) for _ = 1, n do pad_now = pad or 0; tick(); out[#out + 1] = sample() end; pad_now = 0 end
local function hb() return rd8('ph_hbx'), rd8('ph_hby'), rd8('ph_hbw'), rd8('ph_hbh') end
local function settle(n) pad_now = 0; wait(n or 3) end
local e0, e1, e2
local FLOOR = 176                                                         -- the top of the floor (row 11)
local function reset_world()
  park(e1)
  wr8(ent('enemy_flags', e0), 0x40); set_astate(e0, 4, 0); set_astate(e0, 2, 255); set_astate(e0, 3, 255)
  set_pos(e0, 112, 160)
  wait(2)
end
-- one scripted route for the cycle count: the Player walks, jumps, falls; the same input in every part
local function route(n, pads)
  local out = {}
  for i = 1, n do
    local k = (i - 1) % #pads
    pad_now = pads[k + 1]
    tick()
    out[#out + 1] = sample()
  end
  pad_now = 0
  return out
end
-- the cycles of one physics_step call (the banked code of bank 0 at _physics_step to ph_step_rts), with the cycles of the NMIs inside it taken out
local nmi_t0, nmi_acc, ps_t0, ps_nmi0, ps_on = 0, 0, 0, 0, false
local ps_n, ps_sum, ps_max, ps_min = 0, 0, 0, 1e9
emu.addMemoryCallback(function() nmi_t0 = cycles() end, emu.callbackType.exec, sym('nmi'))
emu.addMemoryCallback(function() nmi_acc = nmi_acc + (cycles() - nmi_t0) + 6 end, emu.callbackType.exec, sym('nmi_end'))
emu.addMemoryCallback(function()
  if rd8('bank_r6') ~= 0 then return end
  ps_t0, ps_nmi0, ps_on = cycles(), nmi_acc, true
end, emu.callbackType.exec, sym('physics_step'))
emu.addMemoryCallback(function()
  if not ps_on or rd8('bank_r6') ~= 0 then return end
  ps_on = false
  local d = (cycles() - ps_t0) - (nmi_acc - ps_nmi0)
  ps_n = ps_n + 1; ps_sum = ps_sum + d
  if d > ps_max then ps_max = d end
  if d < ps_min then ps_min = d end
end, emu.callbackType.exec, sym('ph_step_rts'))
local function ps_reset() ps_n, ps_sum, ps_max, ps_min = 0, 0, 0, 1e9 end
local function ps_report(key) info(key, ps_n .. ' ' .. (ps_n > 0 and ps_sum // ps_n or 0) .. ' ' .. ps_min .. ' ' .. ps_max .. ' ' .. ps_sum) end
local function run()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5) do tick(); t = t + 1 end
  wait(10)
  e0, e1, e2 = find(0), find(1), find(2)
  info('entries', e0 .. ' ' .. e1 .. ' ' .. e2)
  local ra = sym('enemy_table') + 1 + 24 * 0
  row.W, row.H, row.OX, row.OY = rd8(ra + 4), rd8(ra + 5), s8(rd8(ra + 6)), s8(rd8(ra + 7))
  local hx, hy, hw, hh = hb()
  info('row', row.W .. ' ' .. row.H .. ' ' .. row.OX .. ' ' .. row.OY); info('hb', hx .. ' ' .. hy .. ' ' .. hw .. ' ' .. hh)
  -- T: cycles of physics_step. The same route (walk right and left, jumps) on the floor at x 16 to 90, and the Player is kept alive: with no frozen Enemy; with two frozen far from him
  -- (every step calls frz_phys, nothing is hit); standing on a box (the standing check finds it every step, 200 frames); walking into a box's side.
  local pads = {}
  for i = 1, 40 do pads[#pads + 1] = RIGHT end
  for i = 1, 4 do pads[#pads + 1] = RIGHT | A end
  for i = 1, 20 do pads[#pads + 1] = RIGHT end
  for i = 1, 40 do pads[#pads + 1] = LEFT end
  for i = 1, 4 do pads[#pads + 1] = LEFT | A end
  for i = 1, 20 do pads[#pads + 1] = LEFT end
  reset_world()
  put_player(20 - hx, FLOOR - hy - hh, true)
  wait(3)
  ps_reset()
  local r0 = route(256, pads)
  ps_report('T_none')
  info('T_none_track', table.concat(r0, ' '))
  if SYM['enemy_frz_lo'] == nil then info('twin', 1); return end              -- the ROM without freezing: the route above only
  reset_world()
  -- A: the box in the air at origin (120, 100); the Player falls onto it from 30 pixels above, with no input
  freeze(e0, 50, 100, 20000)
  local bl, bt = box(50, 100)
  info('A_box', bl .. ' ' .. bt)
  put_player(bl + (row.W - hw) // 2 - hx, bt - hy - hh - 30, false)
  local recA = {}
  record(40, recA)
  record(200, recA)
  info('A_rec', table.concat(recA, ' '))
  -- B: jump from the box (A held for 20 frames), and the same jump from the floor
  local recB = {}
  record(24, recB, A)
  record(70, recB, 0)
  info('B_rec', table.concat(recB, ' '))
  reset_world()
  put_player(40, FLOOR - hy - hh, true)
  wait(3)
  local recF = {}
  record(24, recF, A)
  record(70, recF, 0)
  info('B_floor_rec', table.concat(recF, ' '))
  -- C: a box resting on the floor at x 120; the Player walks into its left side from the left, into its right side from the right
  reset_world()
  local cy = FLOOR - row.H - row.OY
  freeze(e0, 60, cy, 20000)
  bl, bt = box(60, cy)
  info('C_box', bl .. ' ' .. bt)
  put_player(16, FLOOR - hy - hh, true)
  local recC = {}
  record(100, recC, RIGHT)
  info('C_left_rec', table.concat(recC, ' '))
  put_player(80, FLOOR - hy - hh, true)
  recC = {}
  record(100, recC, LEFT)
  info('C_right_rec', table.concat(recC, ' '))
  -- D: a box in the air above the Player: its bottom row is 20 pixels above the Player's head; the Player jumps with A held
  reset_world()
  local head = FLOOR - hh                                                  -- the top row of the hitbox of a Player on the floor
  local bottom = head - 20
  local dy = bottom - row.H + 1 - row.OY
  freeze(e0, 50, dy, 20000)
  bl, bt = box(50, dy)
  info('D_box', bl .. ' ' .. bt .. ' ' .. (bt + row.H - 1))
  put_player(bl + (row.W - hw) // 2 - hx, FLOOR - hy - hh, true)
  wait(3)
  local recD = {}
  record(60, recD, A)
  record(60, recD, 0)
  info('D_rec', table.concat(recD, ' '))
  -- E: stand on a box in the air and walk right off its edge; press A K frames after the support is lost. The same on the left edge of the brick ledge.
  local function walk_off_press(K, setup)
    setup()
    wait(2)
    local dir = setup_dir
    local rec = {}
    local frames = 0
    while (rd8('ph_flags') & 1) == 1 and frames < 80 do pad_now = setup_dir; tick(); rec[#rec + 1] = sample(); frames = frames + 1 end
    for _ = 1, K - 1 do pad_now = setup_dir; tick(); rec[#rec + 1] = sample() end
    pad_now = setup_dir | A; tick(); rec[#rec + 1] = sample()
    local jumped = s16('ph_vy') < 0
    pad_now = 0
    return jumped, rec
  end
  local res = {}
  for _, K in ipairs({ 1, 3, 6 }) do
    reset_world()
    freeze(e0, 50, 100, 20000)
    bl, bt = box(50, 100)
    setup_dir = RIGHT
    local j, rec = walk_off_press(K, function() put_player(bl - 4 - hx, bt - hy - hh, true) end)
    res[#res + 1] = 'box' .. K .. '=' .. (j and 1 or 0)
    if K == 1 then info('E_rec', table.concat(rec, ' ')) end
    reset_world()
    setup_dir = LEFT
    local j2, rec2 = walk_off_press(K, function() put_player(176 - hx + 4, 128 - hy - hh, true) end)
    res[#res + 1] = 'ledge' .. K .. '=' .. (j2 and 1 or 0)
    if K == 1 then info('E_ledge_rec', table.concat(rec2, ' ')) end
  end
  info('E_press', table.concat(res, ' '))
  -- F: stand on a box whose time ends in 30 frames
  reset_world()
  freeze(e0, 50, 100, 30)
  bl, bt = box(50, 100)
  put_player(bl + (row.W - hw) // 2 - hx, bt - hy - hh, true)
  local recG = {}
  for _ = 1, 80 do
    pad_now = 0; tick()
    recG[#recG + 1] = sample() .. ':' .. (rd8(ent('enemy_flags', e0)) & 0x80 ~= 0 and 1 or 0)
  end
  info('F_rec', table.concat(recG, ' '))
  -- G: the brick ledge (top y 128, x 176 to 239): a jump from the floor (rise 36 pixels: feet at about 140) cannot reach it; from a frozen Fireball in the air next to it (top y 150) it can
  reset_world()
  put_player(160 - hx, FLOOR - hy - hh, true)
  wait(3)
  local recL = {}
  record(60, recL, A | RIGHT)
  record(60, recL, RIGHT)
  info('G_floor_rec', table.concat(recL, ' '))
  reset_world()
  local gx, gy = 158, 148
  freeze(e0, gx, gy, 20000)
  bl, bt = box(gx, gy)
  info('G_box', bl .. ' ' .. bt)
  put_player(bl - 2 - hx, bt - hy - hh, true)
  wait(3)
  recL = {}
  record(60, recL, A | RIGHT)
  record(60, recL, RIGHT)
  info('G_box_rec', table.concat(recL, ' '))
  -- H: the Player overlaps the box (a hit froze an Enemy on him): he is not pushed and falls through it
  reset_world()
  freeze(e0, 50, 100, 20000)
  bl, bt = box(50, 100)
  put_player(bl + 1 - hx, bt + 2 - hy - hh, false)                              -- the hitbox overlaps the box's top left corner area, feet inside the box
  local recH = {}
  record(90, recH, 0)
  info('H_rec', table.concat(recH, ' '))
  -- T: cycles of physics_step
  -- T (continued): two frozen far from the Player, standing on a box, walking into a box's side
  reset_world()
  freeze(e0, 200, 60, 20000); freeze(e1, 220, 60, 20000)
  put_player(20 - hx, FLOOR - hy - hh, true)
  wait(3)
  ps_reset()
  local r2 = route(256, pads)
  ps_report('T_two')
  info('T_two_track', table.concat(r2, ' '))
  reset_world()
  freeze(e0, 50, 100, 20000); freeze(e1, 220, 60, 20000)
  bl, bt = box(50, 100)
  put_player(bl + (row.W - hw) // 2 - hx, bt - hy - hh, true)
  wait(3)
  ps_reset()
  wait(200)
  ps_report('T_stand')
  reset_world()
  freeze(e0, 60, cy, 20000); freeze(e1, 220, 60, 20000)
  put_player(16, FLOOR - hy - hh, true)
  wait(3)
  ps_reset()
  wait(60)
  pad_now = RIGHT
  wait(60)
  pad_now = 0
  ps_report('T_side')
  info('T_ok', 1)
end
local co = coroutine.create(run)
local finished = false
local function finish_all() if finished then return true end finished = true; finish(); return true end
on_frame(function(f)
  if f > 12000 then expect_true('script finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
