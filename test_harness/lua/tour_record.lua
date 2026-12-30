-- Task 9.6, part 4: the DRIVER that makes test_harness/recordings/tour.txt. It plays the whole route of the tour (Room 0 to Room 5 and back to Room 0) with controller input only,
-- looking at the ROM's state to decide each button (a closed loop, like a person with a display), and logs the controller byte of every frame and the marks. It writes nothing to the
-- ROM's memory. test_harness/record_tour.py runs it and writes the recording; the recording is then replayed open loop by test_tour_session.py (the replay needs no driver).
-- Output (HARNESS INFO keys): pads<k> (the controller bytes of frames 200k+1 to 200k+200, two hex digits each), marks (name:frames done before the mark;...), frames.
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
local function cam() return rd16('rl_cam') end

local LOG, MARKS = {}, {}
local function step(pad) pad_now = pad; coroutine.yield() end        -- the pad is read in the next frame; returns at the end of that frame
local function idle(n) for _ = 1, n do step(0) end end
local function mark(name) MARKS[#MARKS + 1] = name .. ':' .. #LOG end
local function fail(msg) expect_true(msg, false); error(msg) end
-- A transition runs by itself: idle until it completes (the frame that ends with tf_mode 0 is its last frame), then the mark.
local function arrive(name)
  local n = 0
  while state() == 8 and tf() == 0 do step(0); n = n + 1; if n > 5 then fail(name .. ': IN_TRANSITION without a transition') end end
  while tf() ~= 0 do step(0) end
  mark(name)
end
local function until_transition(limit, what)
  local n = 0
  while tf() == 0 do
    step(0); n = n + 1
    if n > limit then fail(what .. ': no transition within ' .. limit .. ' frames') end
  end
end

-- Walk in a direction until `done()` is true or a transition has begun. A step of bricks in the way (the Player stands and has not moved for 2 frames) is jumped: A is held while rising.
local last_x, stall, jumping = nil, 0, false
local function walk(dir, done, limit, what, plain)
  local n = 0
  last_x, stall, jumping = nil, 0, false
  while tf() == 0 and not (done and done()) do
    local x, st = px(), state()
    stall = (x == last_x) and stall + 1 or 0
    last_x = x
    local pad = dir
    if plain then stall = 0 end
    if st == 0 and stall >= 2 then jumping = true end
    if st == 1 and jumping and vy() < 0 then pad = pad | PAD.A elseif st ~= 1 and not (st == 0 and stall >= 2) then jumping = false end
    if st == 0 and stall >= 2 then pad = pad | PAD.A end
    step(pad)
    n = n + 1
    if n > limit then fail(what .. ': not done within ' .. limit .. ' frames (x ' .. px() .. ', y ' .. py() .. ', room ' .. room() .. ')') end
  end
end
-- A jump with a direction held, A held while rising (a Full_Jump), until the Player is on a surface again (or a transition begins).
local function jump(dir)
  step(PAD.A | dir)
  local n = 0
  while state() == 1 and tf() == 0 do
    step((vy() < 0 and PAD.A or 0) | dir)
    n = n + 1
    if n > 120 then fail('a jump did not end') end
  end
end
local function stand() while state() ~= 0 and tf() == 0 do step(0) end; step(0) end

-- Stand on the spikes: walk to x = xc and stay (after each Knockback walk back) until the Player is dead.
local function hold_at(xc, limit, what)
  local n = 0
  while state() ~= 6 do
    local x = px()
    local pad = 0
    if state() == 0 or state() == 1 then pad = (x < xc - 1) and PAD.RIGHT or ((x > xc + 1) and PAD.LEFT or 0) end
    step(pad)
    n = n + 1
    if n > limit then fail(what .. ': not dead within ' .. limit .. ' frames (x ' .. px() .. ', hp ' .. rd8('ph_health') .. ')') end
  end
end

local function route()
  idle(20)                                                         -- the ROM boots, loads Room 0 and stands the Player at the Entry_Position
  mark('boot')
  -- 1 Room 0 -> hub (Transition_Scroll sideways). The Camera reaches its right bound (512) on the way.
  local seen = false
  walk(PAD.RIGHT, function()
    if cam() == 512 and not seen then seen = true; mark('cam_start_right') end
    return false
  end, 900, 'start to hub')
  arrive('to_hub')
  -- 2 the spikes kill the Player in the hub (50 Health, 10 a hit, a hit every 60 frames); SELECT respawns at the Starting_State (Room 0, no Area_Intro)
  walk(PAD.RIGHT, function() return px() >= 134 end, 300, 'to the hub spikes', true)
  hold_at(150, 600, 'on the hub spikes')
  mark('dead_meadow')
  idle(30)
  step(PAD.SELECT)
  if tf() == 0 then step(0) end
  arrive('respawn_meadow')
  walk(PAD.RIGHT, nil, 900, 'start to hub again')
  arrive('to_hub_2')
  -- 3 the hub: floor -> plank A (jump straight up under it) -> B (jump right from the end of A) -> C and D (straight up) -> the Doorway up (a Full_Jump from D under the opening)
  walk(PAD.RIGHT, function() return px() >= 56 end, 200, 'to plank A')
  jump(0); stand()
  if py() ~= 104 then fail('on plank A: y ' .. py()) end
  walk(PAD.RIGHT, function() return px() >= 90 end, 100, 'along plank A')
  jump(PAD.RIGHT); stand()
  if py() ~= 72 then fail('on plank B: y ' .. py() .. ', x ' .. px()) end
  walk(PAD.RIGHT, function() return px() >= 162 end, 100, 'along plank B')
  jump(0); stand()
  if py() ~= 40 then fail('on plank C: y ' .. py() .. ', x ' .. px()) end
  jump(0); stand()
  if py() ~= 8 then fail('on plank D: y ' .. py() .. ', x ' .. px()) end
  walk(PAD.LEFT, function() return px() <= 114 end, 100, 'along plank D')
  jump(0)
  arrive('to_climb')
  -- 4 the climb: twelve Full_Jumps from plank to plank, straight up in the columns the planks share (7 and 8)
  local planks = 0
  while room() == 1 and tf() == 0 do
    stand()
    if tf() ~= 0 then break end
    if py() <= 24 then break end                                   -- the top plank (row 3): standing at y 24
    jump(0)
    planks = planks + 1
    if planks > 20 then fail('the climb needs more than 20 jumps') end
  end
  if py() ~= 24 or room() ~= 1 then fail('top of the climb: y ' .. py() .. ' room ' .. room()) end
  mark('climb_top')
  jump(0)                                                          -- up through the hole in the top row into the Doorway
  arrive('to_canyon')
  -- 5 the arrival Room: the spikes (left of the entry) kill the Player; SELECT respawns at the entry of this Area (no Area_Intro)
  walk(PAD.LEFT, function() return px() <= 76 end, 300, 'to the arrival spikes', true)
  hold_at(66, 600, 'on the arrival spikes')
  mark('dead_canyon')
  idle(30)
  step(PAD.SELECT)
  if tf() == 0 then step(0) end
  arrive('respawn_canyon')
  walk(PAD.RIGHT, nil, 300, 'arrival to corridor')
  arrive('to_corridor')
  -- 6 the corridor: walk to the Door; the Camera reaches its right bound (768); Up opens the Door both ways
  walk(PAD.RIGHT, function() return cam() == 768 end, 1500, 'to the right Camera bound')    -- past the Door to the end of the Camera
  mark('cam_corridor_right')
  if px() < 928 then                                              -- task 30: the Camera now reaches its bound before the Player is at the gate: walk right to it
    walk(PAD.RIGHT, function() return px() >= 928 end, 200, 'on to the gate')
  else
    walk(PAD.LEFT, function() return px() <= 930 end, 200, 'back to the gate')
  end
  idle(2)
  step(PAD.UP)
  until_transition(10, 'the Door')
  arrive('door_in')
  idle(10)
  step(PAD.UP)
  until_transition(10, 'the Door back')
  arrive('door_out')
  seen = false
  walk(PAD.LEFT, function()
    if cam() == 0 and not seen then seen = true; mark('cam_corridor_left') end
    return false
  end, 1500, 'corridor to arrival')
  arrive('to_arrival')
  -- 7 the arrival Room: left along the floor onto the plank over the hole of the down Doorway (flush with the floor), then Down plus A drops through it
  walk(PAD.LEFT, function() return px() <= 114 end, 200, 'to the hole')
  stand()
  step(PAD.DOWN | PAD.A)
  step(0)
  until_transition(60, 'the way down')
  arrive('to_climb_down')
  -- 8 down the climb: Down plus A drops through each plank; the last one is above the Doorway down
  stand()
  local drops = 0
  while tf() == 0 do
    if state() == 0 then
      step(PAD.DOWN | PAD.A)
      drops = drops + 1
      if drops > 20 then fail('the descent needs more than 20 drops') end
      step(0)
    else
      step(0)
    end
  end
  arrive('to_hub_down')
  -- 9 the hub: down through plank D, left along the floor to the Doorway west. The entry stands on plank D; the first step after the arrival is airborne for one frame,
  -- so wait until the Player stands again before Down plus A (pressed in the air it would become a jump back up into the Doorway)
  stand()
  while state() ~= 0 do stand() end
  step(PAD.DOWN | PAD.A)
  stand()
  walk(PAD.LEFT, nil, 400, 'hub to start')
  arrive('home')
  idle(10)
  mark('end')
end

local co = coroutine.create(route)
local started = false
on_frame(function(f)
  LOG[#LOG + 1] = pad_now
  if coroutine.status(co) == 'dead' then return end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('driver: ' .. tostring(err), false); finish(); return true end
  if coroutine.status(co) == 'dead' then
    for k = 0, (#LOG - 1) // 200 do
      local t = {}
      for i = k * 200 + 1, math.min(#LOG, k * 200 + 200) do t[#t + 1] = string.format('%02x', LOG[i]) end
      info('pads' .. k, table.concat(t))
    end
    info('marks', table.concat(MARKS, ';'))
    info('frames', #LOG)
    finish()
    return true
  end
end)
