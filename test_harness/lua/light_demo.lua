-- Task 28.5 part 2B-2: the playable demo games/light_demo (test_light_demo.py), played with the buttons only (no RAM write): the title, START; the Player falls from the top of the Vertical_Scrolling Room
-- `climb` down its bricks (walking right and left off each brick) to the floor; SELECT to the torch, B (the Player's Light); SELECT to the fireball, B (a shot with a Light); walk to the gap of the Doorway
-- down (column 7) and drop through it: the vertical Transition_Scroll to `hub`.
-- Info keys: top_y (ph_y after the start), floor_y, floor_frames, rows_streamed (the distinct rl_cam / 16 values seen in climb), torch_pt (lt_pt after the cast), torch_r0 (lt_cr slot 0), fire_lit (frames with
-- a projectile Light in slot 1 or 2), room_end, scrolled (1: a frame with ph_state IN_TRANSITION was seen), lag (lag frames from the start of the play), png_<name> (screenshots, hex: torch, fire, hub).
local START, RIGHT, LEFT, A, B, SELECT = 0x10, 0x01, 0x02, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function hex(s) local t = {}; for i = 1, #s do t[#t + 1] = string.format('%02x', s:byte(i)) end; return table.concat(t) end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local playing, lag, scrolled, fire_lit = false, 0, 0, 0
local rows = {}
local function shot(name) tick(); info('png_' .. name, hex(emu.takeScreenshot())) end
local function select_to(sel)
  local n = 0
  while rd8('wpn_sel') ~= sel and n < 6 do pad_now = SELECT; tick(); pad_now = 0; wait(2); n = n + 1 end
end
local function route()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  pad_now = START; wait(3); pad_now = 0
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
  playing = true
  info('top_y', py())
  -- down the bricks: walk right, then left, then right ... until the Player stands on the floor (row 38: y + hitbox bottom at 608)
  local dir, n = RIGHT, 0
  while py() < 560 and n < 1800 do
    pad_now = dir; tick(); n = n + 1
    if px() > 200 then dir = LEFT elseif px() < 24 then dir = RIGHT end
  end
  pad_now = 0
  n = 0
  while rd8('ph_state') ~= 0 and n < 300 do tick(); n = n + 1 end
  wait(20)
  info('floor_y', py()); info('floor_frames', n)
  -- the torch
  select_to(2); pad_now = B; tick(); pad_now = 0; wait(30)
  info('torch_pt', rd8('lt_pt')); info('torch_r0', rd8(sym('lt_cr')))
  shot('torch')
  -- the fireball, facing right
  pad_now = RIGHT; wait(2); pad_now = 0
  select_to(3); pad_now = B; tick(); pad_now = 0
  for i = 1, 30 do
    tick()
    if rd8(sym('lt_cr') + 1) ~= 255 or rd8(sym('lt_cr') + 2) ~= 255 then fire_lit = fire_lit + 1 end
    if i == 12 then info('png_fire', hex(emu.takeScreenshot())) end
  end
  -- to the gap (x 112 to 127) and through it
  n = 0
  while rd8('rl_index') == 2 and n < 900 do
    local x = px()
    pad_now = (x < 113) and RIGHT or ((x > 116) and LEFT or 0)
    tick(); n = n + 1
    if rd8('ph_state') == 8 then scrolled = 1 end
  end
  pad_now = 0
  n = 0
  while not (ready() and rd8('ph_state') == 0) and n < 600 do tick(); n = n + 1; if rd8('ph_state') == 8 then scrolled = 1 end end
  wait(30)
  info('room_end', rd8('rl_index')); info('scrolled', scrolled)
  shot('hub')
end
local co = coroutine.create(route)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  local k = 0
  for _ in pairs(rows) do k = k + 1 end
  info('rows_streamed', k); info('fire_lit', fire_lit); info('lag', lag)
  finish()
  return true
end
on_frame(function(f)
  if playing and rd8('lag_flag') ~= 0 then lag = lag + 1 end
  if playing and rd8('rl_index') == 2 then rows[rd16('rl_cam') // 16] = true end
  if f > 6000 then expect_true('route finished in time', false, 'frame'); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('route error: ' .. tostring(err), false, ''); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
