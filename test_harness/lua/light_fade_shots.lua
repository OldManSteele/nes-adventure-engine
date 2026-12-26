-- Fade experiment screenshots (test_harness/take_light_fade_shots.py): the route of light_run_lag.lua (a copy) with emu.takeScreenshot() at the frames of SHOTS (a table, written by the caller: frame of the flight -> true) and once before the shot (png_torch).
-- Task 28.5 fix: the fireball's Light while the Player runs (test_light_run_lag.py). Prelude (written by the caller): MODE = 'stand', 'right' or 'left', TORCH = 1 to cast the torch first (the Player's
-- Light in slot 0), EXTRA = frames of the flight to log. The Player walks to the middle of the Room `start` (Horizontal_Scrolling, the Camera scrolls), stops (stand) or keeps running (right/left), selects the
-- fireball and fires. Per frame from the shot (after the frame's logic): the projectile cell (proj_xhi of the live shot, or -1), slot 1 current and applied cell and radius, lt_r, lt_c, lt_force, lt_w0,
-- the bytes pending in the generic PPU buffer.
-- Info keys: n, f<i> = "pcell,cx1,ax1,cr1,ar1,lt_r,lt_c,force,w0,pending,cam" ; lag_max (the most cells that the applied Light of slot 1 was behind the projectile, over the frames of the shot where the slot is on),
-- lag_first (frames from the shot to the first frame with slot 1 on and applied within 1 cell), lag (lag frames).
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
local function select_to(sel, hold)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 6 do pad_now = SELECT | hold; tick(); pad_now = hold; wait(2); n = n + 1 end
end
local lag, rows, logging = 0, {}, false
local lag_max, lag_first, nshot = 0, -1, 0
local function hex(b) local t = {}; for i = 1, #b do t[#t + 1] = string.format('%02x', b:byte(i)) end; return table.concat(t) end
local function sample()
  local pc = -1
  for i = 0, 3 do if rd8(sym('proj_kind') + i) ~= 0 then pc = rd8(sym('proj_xhi') + i) end end
  local sl = 1
  if rd8(sym('lt_cr') + 1) == 255 and rd8(sym('lt_cr') + 2) ~= 255 then sl = 2 end      -- lt_proj takes the highest free slot first
  local cx, ar, cr, ax = rd8(sym('lt_cx') + sl), rd8(sym('lt_ar') + sl), rd8(sym('lt_cr') + sl), rd8(sym('lt_ax') + sl)
  local pend = (rd8('ppu_head') - rd8('ppu_tail')) & 255
  rows[#rows + 1] = string.format('%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d', sl, pc, cx, ax, cr, ar, rd8('lt_r'), rd8('lt_c'), rd8('lt_force'), rd8('lt_w0'), pend, rd16('rl_cam'))
  nshot = nshot + 1
  if SHOTS[nshot] then info('png_' .. nshot, hex(emu.takeScreenshot())) end
  if pc >= 0 and ar ~= 255 then
    local d = pc - ax; if d < 0 then d = -d end
    if d > lag_max then lag_max = d end
    if lag_first < 0 and d <= 1 then lag_first = nshot end
  end
end
local function route()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  local dir = (MODE == 'left') and LEFT or RIGHT
  while px() < 520 do pad_now = RIGHT; tick() end
  pad_now = 0; wait(20)
  if TORCH == 1 then select_to(2, 0); pad_now = B; tick(); pad_now = 0; wait(2) end
  local hold = (MODE == 'stand') and 0 or dir
  if MODE == 'left' then pad_now = LEFT; wait(10) end
  pad_now = hold; wait(6)
  select_to(3, hold)
  info('png_torch', hex(emu.takeScreenshot()))
  pad_now = hold; wait(10 + (PRE or 0))
  if MODE == 'left' then pad_now = LEFT end
  pad_now = hold | B; tick(); pad_now = hold
  -- the shot faces the direction of the Player; in 'left' it flies left
  logging = true
  for _ = 1, EXTRA do tick() end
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
  info('lag_max', lag_max); info('lag_first', lag_first); info('lag', lag)
  finish()
  return true
end
on_frame(function(f)
  if logging then sample() end
  if rd8('lag_flag') ~= 0 and logging then lag = lag + 1 end
  if f > 5000 then expect_true('route in time', false, 'frame'); return done() end
  if coroutine.status(co) == 'dead' then return done() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return done() end
  if coroutine.status(co) == 'dead' then return done() end
end)
