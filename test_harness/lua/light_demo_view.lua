-- The fireball of games/light_demo is freed on a surface or when its center leaves the Camera_View (projectiles.yaml free_outside_view; test_light_view_free.py). Prelude (written by the caller):
-- FACE = 'right' or 'left' (the way the Player faces when it fires), SETY = the Player y to teleport to before the shot (0 = stay), VX = a signed 4.4 vx to write into the new projectile after the
-- spawn (0 = keep the table's), VY = the vy written with it (only when VX is not 0).
-- The Player starts in the Horizontal_Scrolling Room `start`; the script walks to the middle of the Room (the Camera scrolls), selects the fireball and fires.
-- Info keys: n, f<i> = "kind,xlo,xhi,ylo,yhi,age,cam,vcam,lt1,lt2,lt_pt" for each frame from the shot (after the frame's logic; the slot that was live in the frame of the shot), lag.
local START, RIGHT, LEFT, A, B, SELECT = 0x10, 0x01, 0x02, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function select_to(sel)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 6 do pad_now = SELECT; tick(); pad_now = 0; wait(2); n = n + 1 end
end
local rows, logging, slot, lag = {}, false, -1, 0
local patched = false
local function sample()
  if slot < 0 then
    for i = 0, 3 do if rd8(sym('proj_kind') + i) ~= 0 then slot = i end end
    if slot < 0 then return end
    if VX ~= 0 and not patched then
      patched = true
      wr8(sym('proj_vx') + slot, VX & 255); wr8(sym('proj_vy') + slot, VY & 255)
    end
  end
  rows[#rows + 1] = string.format('%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d', rd8(sym('proj_kind') + slot), rd8(sym('proj_xlo') + slot), rd8(sym('proj_xhi') + slot), rd8(sym('proj_ylo') + slot),
    rd8(sym('proj_yhi') + slot), rd8(sym('proj_age') + slot), rd16('cam_x'), rd16('vcam_y'), rd8(sym('lt_cr') + 1), rd8(sym('lt_cr') + 2), rd8('lt_pt'))
end
local function route()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  if FACE == 'right' then
    while px() < 520 do pad_now = RIGHT; tick() end
  else
    while px() < 520 do pad_now = RIGHT; tick() end
    pad_now = LEFT; wait(6)
  end
  pad_now = 0; wait(20)
  local hold = (FACE == 'left') and LEFT or 0
  pad_now = hold; wait(4)
  select_to(3)
  pad_now = hold; wait(10)
  if SETY ~= 0 then wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, SETY); wait(3) end
  pad_now = hold | B; tick(); pad_now = hold
  logging = true
  for _ = 1, 150 do tick() end
  logging = false
  pad_now = 0
end
local co = coroutine.create(route)
local fin = false
local function done()
  if fin then return true end
  fin = true
  info('n', #rows)
  for i, r in ipairs(rows) do info('f' .. i, r) end
  info('lag', lag)
  finish()
  return true
end
on_frame(function(f)
  if logging then sample() end
  if f > 5000 then expect_true('route in time', false, 'frame'); return done() end
  if coroutine.status(co) == 'dead' then return done() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return done() end
  if coroutine.status(co) == 'dead' then return done() end
end)
