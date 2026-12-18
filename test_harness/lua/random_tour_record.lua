-- Task 9, part B: the DRIVER of the random tour walks. It plays the legs of PLAN (prepended by test_harness/record_random_tour.py: one leg per Doorway or Door that the route uses, each with the
-- path that the host reachability model found) with controller input only, looking at the ROM's state every frame (Player position, state, velocity, transition mode), like a person with a
-- display. It writes nothing to the ROM's memory. The controller byte of every frame is logged; record_random_tour.py writes the recording from it.
-- Output (HARNESS INFO keys): pads<k> (frames 200k+1 to 200k+200, two hex digits each), marks (name:frames done before the mark;...), frames, trans (n:name:frame the transition began:tf_flags:tx_flags;...),
-- failed (empty, or the leg, the move, the positions and the reason of the leg that could not be walked: the route stops there). Variables set before this file: PLAN, MAX_LEG (frame limit of a leg).
local PAD = {RIGHT = 0x01, LEFT = 0x02, DOWN = 0x04, UP = 0x08, START = 0x10, SELECT = 0x20, B = 0x40, A = 0x80}
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function px() return s16(sym('ph_x') + 1) end
local function py() return s16(sym('ph_y') + 1) end
local function vy() return s16(sym('ph_vy')) end
local function state() return rd8('ph_state') end
local function room() return rd8('rl_index') end
local function tf() return rd8('tf_mode') end
local LOG, MARKS, TRANS, TRACE = {}, {}, {}, {}
local function step(pad) pad_now = pad; coroutine.yield() end
local function mark(name) MARKS[#MARKS + 1] = name .. ':' .. #LOG end
local leg_start, cur_leg, cur_move = 0, nil, nil
local FAILED = ''
local function where() return string.format('room %d, x %d, y %d, state %d, vy %d, tf %d, frame %d', room(), px(), py(), state(), vy(), tf(), #LOG) end
local function fail(msg)
  FAILED = string.format('leg %d (%s) move %s: %s [%s]', cur_leg.n, cur_leg.name, cur_move and table.concat(cur_move, ',') or '-', msg, where())
  error('walk failed')
end
local function check_limit()
  if #LOG - leg_start > MAX_LEG then fail('the leg took more than ' .. MAX_LEG .. ' frames') end
end
local function stepc(pad) step(pad); check_limit() end
local function cell() return (py() + 24) // 16 - 1, (px() + 8) // 16 end
local function sign(v) return v < 0 and -1 or (v > 0 and 1 or 0) end
local function dir_to(tx, dead)
  local dx = tx - px()
  if dx > dead then return PAD.RIGHT elseif dx < -dead then return PAD.LEFT end
  return 0
end
local ALLOW_TF = false             -- the last move of a side Doorway leg may end in the Doorway itself
local function intrans() return tf() ~= 0 or state() == 8 end
local function unexpected_transition() if intrans() and not ALLOW_TF then fail('a transition began in the middle of a move') end end
-- Walk toward x = tx until the Player stands within 1 pixel of it (or stops moving for 6 frames: a wall).
local function goto_x(tx)
  local last, stall = nil, 0
  while true do
    unexpected_transition()
    if intrans() then return end
    if state() == 6 then fail('the Player died') end
    local x = px()
    if state() == 0 and math.abs(x - tx) <= 1 then return end
    stall = (x == last and state() == 0) and stall + 1 or 0
    last = x
    if stall >= 6 then return end
    stepc(dir_to(tx, 1))
  end
end
-- Airborne: hold A while rising (a Full_Jump), steer toward tx (after the feet are above `surface` when given, so a ledge is cleared first) until the Player is not airborne.
local function fly(tx, surface)
  local n = 0
  while state() == 1 do
    unexpected_transition()
    local pad = (vy() < 0) and PAD.A or 0
    if surface == nil or py() + 24 <= surface then pad = pad | dir_to(tx, 1) end
    stepc(pad)
    n = n + 1
    if n > 200 then fail('airborne for more than 200 frames') end
  end
end
local function land() local n = 0; while state() ~= 0 do unexpected_transition(); if state() == 6 then fail('the Player died') end; stepc(0); n = n + 1; if n > 200 then fail('never grounded') end end end
-- Stand still for 6 frames in a row (after a landing or an arrival: the Player is airborne for one frame after a transition and a jump pressed then is buffered, not made).
local function settle()
  local n = 0
  while n < 6 do
    unexpected_transition()
    if state() == 6 then fail('the Player died') end
    n = (state() == 0) and n + 1 or 0
    stepc(0)
  end
end
local function exec_move(m)
  cur_move = m
  local kind, r, c, r2, c2 = m[1], m[2], m[3], m[4], m[5]
  local tx = 16 * c2
  if kind == 'walk' then
    goto_x(tx)               -- also steers a fall past an edge
  elseif kind == 'drop' then
    goto_x(16 * c); settle()
    stepc(PAD.DOWN | PAD.A)
    stepc(0)
    land()
  elseif kind == 'jump' then
    goto_x(16 * c); settle()
    stepc(PAD.A | dir_to(tx, 1))
    fly(tx, nil)
    land()
  elseif kind == 'rise' then
    goto_x(16 * c); settle()
    stepc(PAD.A)
    fly(tx, (c2 ~= c) and 16 * (r2 + 1) or nil)
    land()
  end
  goto_x(tx)
  if intrans() then return end
  local rr, cc = cell()
  if rr ~= r2 or cc ~= c2 or state() ~= 0 then fail(string.format('after the move the Player is at cell (%d,%d) state %d, not at (%d,%d)', rr, cc, state(), r2, c2)) end
end
local function begin_transition(limit)
  local n = 0
  while tf() == 0 do
    stepc(pad_now)
    n = n + 1
    if n > limit then fail('no transition within ' .. limit .. ' frames of the exit action') end
  end
end
local function exec_exit(leg)
  cur_move = {'exit', leg.dir}
  local r, c = leg.end_cell[1], leg.end_cell[2]
  if leg.dir == 'left' or leg.dir == 'right' then
    goto_x(16 * c)
    local pad = (leg.dir == 'left') and PAD.LEFT or PAD.RIGHT
    local n = 0
    while tf() == 0 do
      if state() == 6 then fail('the Player died') end
      stepc(pad); n = n + 1
      if n > 120 then fail('walked 120 frames into the Doorway without a transition') end
    end
  elseif leg.dir == 'up' then
    goto_x(16 * c); settle()
    stepc(PAD.A)
    local n = 0
    while tf() == 0 do
      stepc((vy() < 0) and PAD.A or 0); n = n + 1
      if state() == 0 and n > 3 then fail('the jump up ended without a transition') end
      if n > 150 then fail('no transition after the jump up') end
    end
  elseif leg.dir == 'down' then
    goto_x(16 * c); settle()
    stepc(PAD.DOWN | PAD.A)
    local n = 0
    while tf() == 0 do
      stepc(0); n = n + 1
      if n > 120 then fail('no transition after the drop-through') end
    end
  else   -- door
    goto_x(16 * c); settle()
    stepc(PAD.UP)
    local n = 0
    while tf() == 0 do
      stepc(0); n = n + 1
      if n > 10 then fail('Up at the Door began no transition') end
    end
  end
end
local function route()
  for _ = 1, 20 do step(0) end                                     -- the ROM boots, loads Room 0 and stands the Player at the Entry_Position
  mark('boot')
  for _, leg in ipairs(PLAN) do
    cur_leg, cur_move, leg_start = leg, nil, #LOG
    for i, m in ipairs(leg.moves) do
      ALLOW_TF = (i == #leg.moves) and (leg.dir == 'left' or leg.dir == 'right')
      exec_move(m)
      ALLOW_TF = false
      if intrans() then break end
    end
    if not intrans() then exec_exit(leg) end
    local w = 0
    while tf() == 0 do step(0); w = w + 1; if w > 10 then fail('the Player is in no transition') end end
    TRANS[#TRANS + 1] = string.format('%d:%s:%d:%d:%d', leg.n, leg.name, #LOG, rd8('tf_flags'), rd8('tx_flags'))
    while tf() ~= 0 do step(0); check_limit() end                  -- the transition runs by itself; the frame that ends with tf_mode 0 is its last frame
    mark(string.format('t%02d_%s', leg.n, leg.name))
  end
  for _ = 1, 10 do step(0) end
  mark('end')
end
local co = coroutine.create(route)
on_frame(function(f)
  LOG[#LOG + 1] = pad_now
  TRACE[#TRACE + 1] = string.format('%d,%d,%d,%d,%02x', px(), py(), state(), vy(), pad_now); if #TRACE > 90 then table.remove(TRACE, 1) end
  if coroutine.status(co) == 'dead' then return end
  local ok, err = coroutine.resume(co)
  if not ok and FAILED == '' then expect_true('driver: ' .. tostring(err), false); finish(); return true end
  if coroutine.status(co) == 'dead' then
    for k = 0, (#LOG - 1) // 200 do
      local t = {}
      for i = k * 200 + 1, math.min(#LOG, k * 200 + 200) do t[#t + 1] = string.format('%02x', LOG[i]) end
      info('pads' .. k, table.concat(t))
    end
    info('marks', table.concat(MARKS, ';'))
    info('trans', table.concat(TRANS, ';'))
    info('frames', #LOG)
    info('failed', FAILED)
    if FAILED ~= '' then info('trace', table.concat(TRACE, ' ')) end
    finish()
    return true
  end
end)
