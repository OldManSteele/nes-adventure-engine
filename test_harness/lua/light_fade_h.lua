local START, RIGHT, LEFT = 0x10, 0x01, 0x02
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function nametables()
  local t = {}
  for i = 0, 4095 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function list(name, n)
  local t = {}
  for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end
  return table.concat(t, ',')
end
local ns, lag, st, t, grounded = 0, 0, 'title', 0, 0
local keep_on = false
local cy, since, stop, dir, mark = 0, 0, 0, -1, 0
local function snap(name)
  ns = ns + 1
  info('s' .. ns, table.concat({ name, rd8('rl_index'), rd8('rl_orig'), rd16('rl_cam'), px(), py(), lag, (rd8('ppu_head') ~= rd8('ppu_tail')) and 1 or 0,
    rd8('stream_cam_x'), rd8('stream_cam_nt'), rd8('stream_cam_y'), rd8('stream_mirror'), rd8('lt_r'), rd8('lt_force'), rd8('lt_w0'), rd8('lt_v0'), rd8('tf_mode'), rd16('tx_s'), rd8('camera_x'), rd8('camera_nt'), rd8('camera_y'),
    list('lt_cx', 3), list('lt_cy', 3), list('lt_cr', 3), list('lt_ax', 3), list('lt_ay', 3), list('lt_ar', 3), rd8('lt_pt'), nametables() }, ','))
end
local function finish_all()
  info('n', ns); info('lag', lag)
  info('hit', table.concat({ rd8('ph_hbx'), rd8('ph_hbw'), rd8('ph_hby'), rd8('ph_hbh') }, ','))
  finish()
  return true
end
local function setpos(x, y) wr8(sym('ph_x'), 0); wr16(sym('ph_x') + 1, x); wr8(sym('ph_y'), 0); wr16(sym('ph_y') + 1, y) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function slot1(c, r, rad) wr8(sym('lt_cx') + 1, c); wr8(sym('lt_cy') + 1, r); wr8(sym('lt_cr') + 1, rad) end
-- Fade experiment (test_light_fade.py), the horizontal ring: games/light_demo (lights.fade on) started in the Horizontal_Scrolling Room `start` (48 x 13). The Player's Light is switched on by writing lt_pt
-- (keep_on). Route: the title, START, settle (`h_off`), the Light on (`h_stand`), the Player runs right to the east end of the Room (`h_run` every 6 frames, `h_stop` at the end of a stop), stops, runs left
-- (`h_run`), stops (`h_stop`), fires the fireball standing (`h_fire` every 3 frames of the flight, then `h_stop`), fires it while running (`h_fire`), stops (`h_stop`). Records as light_vworld.lua.
local SELECT, B = 0x20, 0x40
local function select_to(sel)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 6 do pad_now = SELECT; coroutine.yield(); pad_now = 0; for _ = 1, 2 do coroutine.yield() end; n = n + 1 end
end
local function route()
  local function tick() coroutine.yield() end
  local function wait(n) for _ = 1, n do tick() end end
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local g = 0
  while g < 30 do g = (rd8('ph_state') == 0) and g + 1 or 0; tick() end
  snap('h_off'); keep_on = true; wait(45); snap('h_stand')
  local function run(dir, stop_x, going_right)
    local n = 0
    while ((going_right and px() < stop_x) or (not going_right and px() > stop_x)) and n < 900 do
      pad_now = dir; tick(); n = n + 1
      if n % 6 == 0 then snap('h_run') end
    end
    pad_now = 0
    local k = 0
    while k < 40 or rd8('ph_state') ~= 0 do tick(); k = k + 1; if k > 400 then break end end
    wait(60); snap('h_stop')
  end
  run(RIGHT, 690, true)
  run(LEFT, 260, false)
  -- the fireball standing
  select_to(3); wait(8)
  pad_now = RIGHT; wait(2); pad_now = 0; wait(6)
  pad_now = B; tick(); pad_now = 0
  for i = 1, 40 do tick(); if i % 3 == 0 then snap('h_fire') end end
  wait(60); snap('h_stop')
  -- the fireball while running right
  local n = 0
  pad_now = RIGHT; wait(8)
  pad_now = RIGHT | B; tick(); pad_now = RIGHT
  for i = 1, 60 do tick(); if i % 3 == 0 then snap('h_fire') end end
  pad_now = 0; wait(90); snap('h_stop')
end
local co = coroutine.create(route)
on_frame(function(f)
  t = t + 1
  if rd8('lag_flag') ~= 0 and ns > 0 then lag = lag + 1 end
  if keep_on then wr8('lt_pt', 255) end
  if f > 9000 then expect_true('route finished in time', false, f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
