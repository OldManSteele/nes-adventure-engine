-- Task 10.7 part G1: the DRIVER that makes test_harness/recordings/arena.txt. It plays the route of the arena with controller input only, looking at the ROM's state to decide each button
-- (a closed loop, like a person with a display), and logs the controller byte of every frame and the marks. It writes nothing to the ROM's memory. test_harness/record_arena.py runs it
-- (prepending ENEMY_ARCH, ENEMY_NAME, TEMPS, SPECIALS, MAIN, ROOMS, UPTO, DEBUG) and writes the recording; test_arena_session.py replays the recording open loop.
-- Output (HARNESS INFO keys): pads<k> (the controller bytes of frames 200k+1 to 200k+200, two hex digits each), marks (name:frames done before the mark;...), frames.
local PAD = {RIGHT = 0x01, LEFT = 0x02, DOWN = 0x04, UP = 0x08, START = 0x10, SELECT = 0x20, B = 0x40, A = 0x80}
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function s8(v) if v >= 128 then return v - 256 end return v end
local function px() return s16(sym('ph_x') + 1) end
local function py() return s16(sym('ph_y') + 1) end
local function vy() return s16(sym('ph_vy')) end
local function state() return rd8('ph_state') end
local function room() return rd8('rl_index') end
local function tf() return rd8('tf_mode') end
local function cam() return rd16('rl_cam') end
local function hp() return rd8('ph_health') end
local function facing_left() return (rd8('ph_flags') & 1) ~= 0 end
local LOG, MARKS, SEEN = {}, {}, {}
local function dbg(...) if DEBUG then print('DBG f' .. #LOG .. ' ' .. string.format(...)) end end
local LASTPAD = 0
local function step(pad) LASTPAD = pad_now; pad_now = pad; coroutine.yield() end        -- the pad is read in the next frame; returns at the end of that frame
local function idle(n) for _ = 1, n do step(0) end end
local function mark(name) MARKS[#MARKS + 1] = name .. ':' .. #LOG; dbg('mark %s', name) end
local function mark_once(name) if not SEEN[name] then SEEN[name] = true; mark(name); return true end return false end
local function fail(msg) dbg('FAIL %s', msg); expect_true(msg, false); error(msg) end
-- ------------------------------------------------------------------------------------------------------------------------------------------ transitions
local function arrive(name)
  local n = 0
  while state() == 8 and tf() == 0 do step(0); n = n + 1; if n > 5 then fail(name .. ': IN_TRANSITION without a transition') end end
  while tf() ~= 0 do step(0) end
  if name then mark_once(name) end
end
local function until_transition(limit, what)
  local n = 0
  while tf() == 0 do
    step(0); n = n + 1
    if n > limit then fail(what .. ': no transition within ' .. limit .. ' frames') end
  end
end
local function stand() while state() ~= 0 and tf() == 0 do step(0) end; step(0) end
-- ------------------------------------------------------------------------------------------------------------------------------------------ the Player
local function pcx() return px() + rd8('ph_hbx') + rd8('ph_hbw') // 2 end
local function pcy() return py() + rd8('ph_hby') + rd8('ph_hbh') // 2 end
-- walk in a direction until done() or limit frames (a step of bricks in the way is not expected in the arena: the floors are flat)
local function walk(dir, done, limit, what)
  local n = 0
  while tf() == 0 and not (done and done()) do
    step(dir)
    n = n + 1
    if n > limit then fail(what .. ': not done within ' .. limit .. ' frames (x ' .. px() .. ', y ' .. py() .. ', room ' .. room() .. ')') end
  end
end
local function walk_to(x, limit, what, tol)
  tol = tol or 1
  local n = 0
  while tf() == 0 and math.abs(px() - x) > tol do
    step(px() < x and PAD.RIGHT or PAD.LEFT)
    n = n + 1
    if n > limit then fail(what .. ': not at x ' .. x .. ' within ' .. limit .. ' frames (x ' .. px() .. ', y ' .. py() .. ', room ' .. room() .. ')') end
  end
end
-- a jump with a direction held, A held while rising (a Full_Jump), until the Player is on a surface again (or a transition begins)
local function jump(dir)
  step(PAD.A | dir)
  local n = 0
  while state() == 1 and tf() == 0 do
    step((vy() < 0 and PAD.A or 0) | dir)
    n = n + 1
    if n > 120 then fail('a jump did not end') end
  end
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ the weapons
local function wname()
  local sel = rd8('wpn_sel')
  if sel == 0 then
    local t = rd8('wpn_tmp_type')
    if t ~= 255 then return TEMPS[t + 1] end
    return MAIN
  end
  return SPECIALS[sel]
end
local function tmp_left() return rd16('wpn_tmp_val') & 0x7FFF end
local function ammo(k) return rd8(sym('wpn_ammo') + k - 1) end
local function select_press() step(PAD.SELECT); step(0) end
-- SELECT until `name` is equipped (the first Special_Item reached after the Main_Weapon is the `select_cycle` mark)
local function equip(name)
  local n = 0
  while wname() ~= name do
    select_press(); n = n + 1
    if rd8('wpn_sel') ~= 0 then mark_once('select_cycle') end
    if n > 8 then fail('cannot equip ' .. name .. ' (equipped ' .. wname() .. ', ability_mask ' .. rd16('ability_mask') .. ')') end
  end
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ Enemies
local ENEMY_COUNT = 4
local ROOM_W = { 256, 768, 256, 256, 256, 512 }       -- the width of each Room in pixels (index order of areas.yaml)
local function etab(def, off) return rd8(sym('enemy_table') + 1 + def * 24 + off) end
local function enemy(i)
  local st = rd8(sym('enemy_state') + i)
  if st == 0 then return nil end
  local def = rd8(sym('enemy_def') + i)
  local hi = rd8(sym('enemy_xyhi') + i)
  local x = rd8(sym('enemy_xl') + i) | ((hi & 0x0F) << 8)
  local y = rd8(sym('enemy_yl') + i) | ((hi >> 4) << 8)
  local w, h, ox, oy = etab(def, 4), etab(def, 5), s8(etab(def, 6)), s8(etab(def, 7))
  local left = (rd8(sym('enemy_flags') + i) & 1) ~= 0
  local bx = left and (x - ox - w) or (x + ox)
  return { i = i, def = def, arch = ENEMY_ARCH[def + 1], name = ENEMY_NAME[def + 1], life = st >> 5, x = x, y = y, cx = bx + w // 2, cy = y + oy + h // 2, w = w, h = h,
           hp = rd8(sym('enemy_health') + i) }
end
local function live_count()
  local n = 0
  for i = 0, ENEMY_COUNT - 1 do if rd8(sym('enemy_state') + i) ~= 0 then n = n + 1 end end
  return n
end
-- the Enemies that can be hit: ACTIVE, STUNNED or KNOCKED_BACK (life 2 to 4)
local function targets(arch)
  local t = {}
  for i = 0, ENEMY_COUNT - 1 do
    local e = enemy(i)
    if e and e.life >= 2 and e.life <= 4 and (arch == nil or e.arch == arch) then t[#t + 1] = e end
  end
  return t
end
local function over_door(e)                      -- a flyer straight above a Door cannot be shot from below (UP at the Door opens it)
  local door = (room() == 4 and 120) or (room() == 0 and 200) or nil
  return false
end
local function nearest(arch, any_door)
  local best
  for _, e in ipairs(targets(arch)) do
    if (any_door or not over_door(e)) and (not best or math.abs(e.cx - pcx()) < math.abs(best.cx - pcx())) then best = e end
  end
  return best
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ the kills and the fire marks
local KILLED = {}
local last_life, last_def, last_room, last_loads, last_tf = {}, {}, -1, -1, 1
local function watch_kills()      -- called every frame: an entry that turns DYING (life 5), or is freed while no Room load runs, is a kill (the arena never despawns by distance)
  local now_room = room()
  for i = 0, ENEMY_COUNT - 1 do
    local st = rd8(sym('enemy_state') + i)
    local life = st >> 5
    local def = rd8(sym('enemy_def') + i)
    local killed = (life == 5 and last_life[i] ~= 5 and last_life[i] ~= nil and last_life[i] ~= 0)
                   or (life == 0 and (last_life[i] or 0) ~= 0 and (last_life[i] or 0) ~= 5 and tf() == 0 and last_tf == 0 and now_room == last_room and rd8('rl_loads') == last_loads)
    if killed then
      local d = (life == 5) and def or last_def[i]
      KILLED[#KILLED + 1] = ENEMY_NAME[d + 1]
      mark_once('kill_' .. ENEMY_ARCH[d + 1])
      dbg('kill %s with %s', ENEMY_NAME[d + 1], wname())
    end
    last_life[i] = life
    if life ~= 0 then last_def[i] = def end
  end
  last_room, last_loads, last_tf = now_room, rd8('rl_loads'), tf()
  if live_count() >= 4 then mark_once('cap_reached') end
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ the pickup, run-out, warning, grapple and death marks
local W = { type = 255, left = 0, mask = 0, warn = 0, pstate = 0, grapples = 0, dead = false }
local READY = false
local function watch_state()
  if not READY then return end
  local t, v = rd8('wpn_tmp_type'), rd16('wpn_tmp_val')
  if t ~= W.type then
    if t ~= 255 then mark_once('pickup_' .. TEMPS[t + 1])
    elseif W.type ~= 255 and state() ~= 6 and W.left <= 1 then
      mark_once(((W.timed) and 'expired_' or 'runout_') .. TEMPS[W.type + 1])
    end
  end
  W.type, W.left, W.timed = t, v & 0x7FFF, (v & 0x8000) ~= 0
  local m = rd16('ability_mask')
  for bit, name in pairs(SPECIAL_BIT) do
    if (m >> bit) & 1 == 1 and (W.mask >> bit) & 1 == 0 then mark_once('pickup_' .. name) end
  end
  W.mask = m
  local w = rd8('wpn_warn')
  if w > 0 and W.warn == 0 then mark_once('ammo_warning'); mark_once('ammo_warning_' .. (W.name or '?')) end
  W.warn = w
  W.name = wname()
  local st = state()
  if W.pstate == 9 and st ~= 9 then W.grapples = W.grapples + 1; mark('grapple_landed_' .. W.grapples) end
  W.pstate = st
  if tf() == 0 and st ~= 8 then mark_once('room_' .. ROOMS[room() + 1]) end
  if st == 6 then mark_once('death'); W.dead = true
  elseif W.dead and st ~= 6 and tf() == 0 then W.dead = false; mark_once('respawned') end
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ attack: walk to a distance, aim, press B
local since_prev, swing_prev, SHOTS = 255, 0, 0
local function track_shots()                     -- every frame: a shot (the fire timer was reset) or a Swing began in the last frame
  local s, sw = rd8('wpn_since_shot'), rd8('wpn_swing_phase')
  if (s < since_prev) or (sw ~= 0 and swing_prev == 0) then SHOTS = SHOTS + 1 end
  since_prev, swing_prev = s, sw
end
-- attack(arch, o): go for the nearest Enemy of the Archetype `arch` (nil: any) with the equipped weapon. o.dist: the distance in pixels to keep (ranged 64, melee 22), o.kill: until it is
-- dead, else until o.shots shots (default 1), o.limit frames. Returns true when done, 'gone' when there is no target, false at the limit.
local function proj_dump()
  local t = {}
  for i = 0, 11 do
    local k = rd8(sym('proj_kind') + i)
    if k ~= 0 then
      t[#t + 1] = string.format('%d:k%d(%d,%d v%d,%d)', i, k, (rd8(sym('proj_xlo') + i) | rd8(sym('proj_xhi') + i) << 8) // 16, (rd8(sym('proj_ylo') + i) | rd8(sym('proj_yhi') + i) << 8) // 16,
        s8(rd8(sym('proj_vx') + i)), s8(rd8(sym('proj_vy') + i)))
    end
  end
  return table.concat(t, ' ')
end
local CLASS = { thin_blade = 'melee', rapid_fire = 'straight', buckshot = 'straight', timed_burst = 'straight', zap_special = 'screen', dynamite_blast = 'arc',
                melee_special = 'melee' }
local MUZZLE_X, MUZZLE_DY = 7, 2          -- a bullet starts 7 pixels in front of the middle of the Player's box and 2 below its middle (measured: bullet at (67,167) from a Player at (60,165))
-- The place and the aim from which the equipped weapon can reach the Enemy t: (distance to keep, tolerance, aim bits, whether to jump first)
local function plan(t)       -- returns distance, tolerance, aim bits, jump first, ready (false: wait for a better moment)
  local cls = CLASS[wname()] or 'straight'
  local dy = t.cy - (pcy() + MUZZLE_DY)
  if cls == 'straight' then
    if t.arch == 'flyer' then return 0, 2, PAD.UP, false end            -- straight above it: the bullet climbs through the column of the flyer
    if math.abs(dy) <= 3 then return 40, 30, 0, false end
    if dy > 0 then return 40, 30, 0, false end                           -- task 13A.2: no downward aim; a forward shot, the Enemy walks into it
    return 0, 2, PAD.UP, false                                           -- task 13A.2: no up-forward; straight above it
  elseif cls == 'screen' then
    return 80, 70, 0, false                                                   -- no aiming: the zap detonates over the whole screen; a shot is fired at once while an Enemy is on its side (Minibosses and homing removed: zap_special flies straight)
  elseif cls == 'arc' then
    if t.arch == 'flyer' then return 32, 12, PAD.UP, false, t.cy >= 96 and t.cy <= 150 end   -- engine fix list item 13: thrown up and forward, the stick climbs through the flyer
    return 76, 10, 0, false                                                   -- ground Enemies: the stick comes down on them or beside them
  else
    return 16, 24, 0, false, math.abs(t.cy - pcy()) <= 48                       -- a Swing at an Enemy within 40 pixels, on the same plank level
  end
end
local function near_door()                       -- UP in front of a Door opens it: never aim up there
  local c = pcx()
  return (room() == 4 and c >= 98 and c <= 134) or (room() == 0 and c >= 184 and c <= 216)
end
local function attack(arch, o)
  o = o or {}
  local limit, shots, n = o.limit or 600, 0, 0
  local want = o.shots or 1
  local presses, stuck = 0, 0
  while true do
    n = n + 1
    if n > limit then dbg('attack %s with %s: limit', tostring(arch), wname()); return false end
    local t = nearest(arch)
    if not t then return (o.kill and shots > 0) and true or 'gone' end
    local dist, tol, vaim, hop, ready = plan(t)
    local dx = t.cx - pcx()
    local side = dx >= 0 and PAD.RIGHT or PAD.LEFT
    local d = math.abs(dx)
    local pad = 0
    if d > dist + tol then pad = side
    elseif d < dist - tol then pad = (side == PAD.RIGHT) and PAD.LEFT or PAD.RIGHT end
    local lo, hi = o.lo or (room() == 4 and 16 or 28), o.hi or (room() == 4 and 228 or ROOM_W[room() + 1] - 44)
    local blocked = false
    if (pad == PAD.LEFT and px() <= lo) or (pad == PAD.RIGHT and px() >= hi) then pad = 0; blocked = true end
    stuck = blocked and stuck + 1 or 0
    local aim = vaim
    local sd = (aim == PAD.UP and CLASS[wname()] ~= 'arc') and 0 or side          -- an arc throw aimed up goes up and forward (the arc's lift)
    local inband = d <= dist + tol and d >= dist - tol
    if ready == false then inband = false; pad = 0 end
    if stuck > 10 and d <= 24 then inband = true; aim = aim | side; sd = side end          -- the Enemy hugs a wall that the Player cannot reach: fire from the nearest place
    if near_door() and (aim & PAD.UP) ~= 0 and (pad_now & PAD.UP) == 0 then       -- UP newly pressed at the Door opens it; UP already held when stepping in does not
      inband = false; aim = 0; sd = 0
      pad = (pcx() < (room() == 4 and 120 or 200)) and PAD.LEFT or PAD.RIGHT          -- step off the Door first
    end
    if inband then
      presses = presses + 1
      if presses % 3 == 1 then
        if hop and state() == 0 then step(PAD.A | side); step(PAD.A | side); step(PAD.A | side); step(PAD.A | side); step(side) end
        local p = PAD.B | aim | sd
        local before = SHOTS
        step(p)
        if SHOTS > before then
          shots = shots + 1
          mark_once('fire_' .. wname() .. '_' .. t.arch)
          if CLASS[wname()] == 'screen' then                  -- a zap detonates over the whole screen: every Archetype alive on the screen is fired at
            for _, e in ipairs(targets(nil)) do
              if e.cx >= cam() - 8 and e.cx <= cam() + 264 then mark_once('fire_' .. wname() .. '_' .. e.arch) end
            end
          end
          dbg('fire %s at %s (%d,%d) from (%d,%d) shots %d | %s', wname(), t.name, t.cx, t.cy, pcx(), pcy(), shots, proj_dump())
          if not o.kill and shots >= want then return true end
        end
      else
        step(aim | sd)                                   -- keep facing
      end
    else
      step(pad | aim)
    end
  end
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ moving between the Rooms
local function door_up(x)                         -- UP (a fresh press) in front of a Door; the Player is walked back to the Door when an Enemy knocked it off
  for attempt = 1, 8 do
    walk_to(x, 400, 'to the Door')
    while state() ~= 0 and tf() == 0 do step(0) end
    idle(3)
    step(PAD.UP)
    for _ = 1, 12 do if tf() ~= 0 then break end step(0) end
    if tf() ~= 0 then arrive(nil); return end
    dbg('door attempt %d failed: x %d state %d', attempt, px(), state())
  end
  fail('the Door did not open')
end
local function cellar_to_yard() door_up(112) end
local function through(dir, what)                -- hold a direction until the Doorway starts a transition
  walk(dir, nil, 900, what)
  arrive(nil)
end
local function wait_spawn(n)                     -- the spawn scan fills the pool (about 12 frames in the cellar)
  local w = 0
  while live_count() < n and w < 60 do step(0); w = w + 1 end
end
-- the equipped weapon against one Enemy of each Archetype in the cellar (a fresh Room load fills the pool again): `shots` shots at each, `kill` until it is dead
local function cellar_round(o)
  o = o or {}
  wait_spawn(5)
  for _, a in ipairs(o.order or { 'patrol', 'shooter', 'flyer' }) do
    if nearest(a) then
      local r = attack(a, { shots = o.shots or 1, kill = o.kill, limit = o.limit or 350 })
      dbg('cellar round %s with %s: %s live %d hp %d', a, wname(), tostring(r), live_count(), hp())
    end
  end
end
local function hop_over(dir)                      -- a Full_Jump across a pickup on the floor
  step(PAD.A | dir)
  local n = 0
  while state() == 1 and tf() == 0 do step((vy() < 0 and PAD.A or 0) | dir); n = n + 1; if n > 120 then fail('hop did not end') end end
end
-- fire the equipped temporary weapon at anything until it is used up (a use limited one runs out)
local function burn(limit)
  local n = 0
  while rd8('wpn_tmp_type') ~= 255 and n < limit do
    local r = attack(nil, { shots = 1, limit = 200 })
    n = n + 1
    if r == 'gone' then step(0) end
  end
  dbg('burn: type %d left %d after %d attacks', rd8('wpn_tmp_type'), tmp_left(), n)
end
-- the yard's planks: floor -> A (x 48..95, row 9) -> B (x 128..175, row 7) -> C (x 160..191, row 5) -> D (x 112..175, row 3) -> the Doorway up in column 7
local function yard_up()                     -- from the yard floor to the tower
  -- the yard's planks: floor -> A (x 48..95, row 9) -> B (x 128..175, row 7) -> C (x 160..191, row 5) -> D (x 112..175, row 3) -> the Doorway up in column 7
  walk_to(70, 400, 'yard: under plank A')
  jump(0); stand()
  if py() ~= 120 then fail('plank A: y ' .. py()) end
  walk_to(86, 100, 'plank A: right end')
  jump(PAD.RIGHT); stand()
  if py() ~= 88 then fail('plank B: y ' .. py() .. ' x ' .. px()) end
  walk_to(162, 100, 'plank B: under plank C')
  jump(0); stand()
  if py() ~= 56 then fail('plank C: y ' .. py() .. ' x ' .. px()) end
  jump(0); stand()
  if py() ~= 24 then fail('plank D: y ' .. py() .. ' x ' .. px()) end
  walk_to(113, 100, 'plank D: under the Doorway')
  jump(0)
  arrive(nil)
end
-- ------------------------------------------------------------------------------------------------------------------------------------------ the route
local SEG = 0
local function segment(name, fn)
  SEG = SEG + 1
  if SEG > UPTO then return false end
  dbg('segment %d %s', SEG, name)
  fn()
  return true
end
local function route()
  idle(20)                                          -- the ROM boots, loads the yard and stands the Player at the Entry_Position
  W.type, W.left, W.timed, W.mask, W.warn, W.pstate = rd8('wpn_tmp_type'), 0, false, rd16('ability_mask'), 0, state()
  READY = true
  mark('boot')
  dbg('start x %d y %d hp %d room %d weapon %s', px(), py(), hp(), room(), wname())
  segment('yard: the Main_Weapon (a melee blade) kills the Patrol', function()
    idle(5)
    local e = nearest('patrol')
    dbg('walker at %d,%d box %d,%d w %d h %d; player %d,%d hb %d,%d', e.x, e.y, e.cx, e.cy, e.w, e.h, px(), py(), pcx(), pcy())
    local r = attack('patrol', { kill = true, limit = 600 })
    dbg('attack result %s', tostring(r))
    idle(40)
  end)
  segment('yard to the cellar behind the Door; the Main_Weapon against the Archetypes', function()
    door_up(186)
    mark('door_in')
    dbg('in the cellar: room %d x %d y %d live %d hp %d', room(), px(), py(), live_count(), hp())
    local w = 0
    while #targets(nil) < 4 and w < 60 do step(0); w = w + 1 end            -- the pool is full (cap of 4) and its Enemies are ACTIVE (task 10.8a: the Room load spawned them, still `spawning` on the first frame)
    dbg('cellar filled after %d frames: live %d', w, live_count())
    for round = 1, 6 do
      for _, a in ipairs({ 'shooter', 'patrol', 'flyer' }) do
        if nearest(a) then
          local r = attack(a, { kill = (a ~= 'flyer'), limit = 400 })
          dbg('cellar %s: %s live %d hp %d', a, tostring(r), live_count(), hp())
        end
      end
      if live_count() <= 2 then break end
    end
  end)
  segment('armory: rapid_fire; the cellar with it, until its rounds run out', function()
    cellar_to_yard()
    dbg('yard: x %d y %d room %d', px(), py(), room())
    through(PAD.RIGHT, 'yard to armory')
    dbg('armory: x %d y %d room %d', px(), py(), room())
    local before = rd8('wpn_tmp_type')
    walk(PAD.RIGHT, function() return rd8('wpn_tmp_type') ~= before end, 200, 'to rapid_fire')
    dbg('rapid_fire: type %d left %d x %d', rd8('wpn_tmp_type'), tmp_left(), px())
    through(PAD.LEFT, 'armory to yard')
    walk_to(186, 400, 'yard to the Door')
    door_up(186)
    equip('rapid_fire')
    cellar_round({ shots = 3 })
    local n = 0
    while rd8('wpn_tmp_type') ~= 255 do step(PAD.B | (facing_left() and PAD.LEFT or PAD.RIGHT)); step(0); n = n + 1; if n > 600 then fail('rapid_fire never ran out') end end      -- the rounds run out (task 13A.7: rapid_fire counts rounds)
    dbg('rapid_fire ran out after %d presses; hp %d', n, hp())
    cellar_to_yard()
    through(PAD.RIGHT, 'yard to armory')
  end)
  segment('armory: buckshot; the cellar until it runs out', function()
    walk_to(30, 100, 'armory: to rapid_fire')
    hop_over(PAD.RIGHT)
    if rd8('wpn_tmp_type') ~= 255 then fail('rapid_fire was collected again') end
    local before = rd8('wpn_tmp_type')
    walk(PAD.RIGHT, function() return rd8('wpn_tmp_type') ~= before end, 200, 'to buckshot')
    dbg('buckshot: type %d left %d x %d', rd8('wpn_tmp_type'), tmp_left(), px())
    walk_to(92, 100, 'armory: back to rapid_fire')
    hop_over(PAD.LEFT)
    if wname() ~= 'buckshot' then fail('rapid_fire was collected on the way back: ' .. wname()) end
    through(PAD.LEFT, 'armory to yard')
    door_up(186)
    cellar_round({ shots = 1 })
    burn(30)
    cellar_to_yard()
  end)
  segment('armory: the Lasso; the lasso Room: two grapples, zap_special', function()
    through(PAD.RIGHT, 'yard to armory')
    walk_to(30, 100, 'armory: to rapid_fire')
    hop_over(PAD.RIGHT)
    hop_over(PAD.RIGHT)
    if rd8('wpn_tmp_type') ~= 255 then fail('a Temporary_Weapon was collected on the way to the Lasso') end
    walk(PAD.RIGHT, function() return rd16('ability_mask') & 0x10 ~= 0 end, 200, 'to the lasso pickup')
    dbg('lasso collected at x %d, ability_mask %d', px(), rd16('ability_mask'))
    equip('lasso')
    through(PAD.RIGHT, 'armory to lasso')
    dbg('lasso room: x %d y %d room %d state %d', px(), py(), room(), state())
    walk_to(104, 200, 'lasso room: under the left end of L1 (to_ledge, x 112)')     -- engine fix list item 7: the hitbox centre within 16 px of the point in x
    idle(4)
    local function pull(name)
      step(PAD.B); step(0)
      mark_once('fire_lasso')
      local n = 0
      while state() ~= 9 and n < 10 do step(0); n = n + 1 end
      if state() ~= 9 then fail('no grapple for ' .. name) end
      n = 0
      while state() == 9 and n < 200 do step(0); n = n + 1 end
      stand()
      dbg('pulled (%s): x %d y %d state %d after %d frames', name, px(), py(), state(), n)
    end
    pull('to_ledge')
    walk_to(144, 100, 'L1: to its right end, under the left end of L2 (to_zap, x 160)')
    idle(4)
    pull('to_zap')
    local fl = rd16('ability_mask')
    walk(PAD.RIGHT, function() return rd16('ability_mask') ~= fl end, 200, 'to zap_special')
    dbg('zap_special collected: x %d ability_mask %d', px(), rd16('ability_mask'))
    equip('zap_special')
    walk(PAD.RIGHT, function() return state() == 1 end, 100, 'off the plank')                -- walk off the end of the plank
    walk(PAD.RIGHT, function() return state() == 0 end, 100, 'down to the floor')
    dbg('lasso room floor: x %d y %d live %d', px(), py(), live_count())
    local w = 0
    while not nearest('shooter') and w < 400 do walk_to(math.min(px() + 40, 360), 100, 'toward the zapper'); w = w + 40 end
    local r = attack('shooter', { shots = 2, limit = 400 })
    dbg('zap_special at the zapper: %s', tostring(r))
  end)
  segment('back through the armory and the yard with zap_special', function()
    through(PAD.LEFT, 'lasso to armory')
    walk_to(176, 300, 'armory: to the lasso pickup')
    hop_over(PAD.LEFT)
    walk(PAD.LEFT, function() return rd8('wpn_tmp_type') ~= 255 end, 100, 'to the buckshot pickup')     -- Minibosses and homing removed: the buckshot is kept (the wisp was the Temporary_Weapon of the death)
    dbg('buckshot: x %d tmp %d', px(), rd8('wpn_tmp_type'))
    walk_to(76, 300, 'armory: short of the rapid_fire pickup')
    hop_over(PAD.LEFT)
    dbg('armory west: x %d wpn %s tmp %d', px(), wname(), rd8('wpn_tmp_type'))
    through(PAD.LEFT, 'armory to yard')
    door_up(186)
    equip('zap_special')                                                                            -- the buckshot picked up above stays in the Temporary_Weapon slot until the death
    cellar_round({ shots = 1, order = { 'flyer' }, kill = not SEEN['kill_flyer'], limit = 600 })      -- task 10.8a: a flyer kill is made here when none was made before (the cellar no longer refills
                                                                                                   -- a killed Enemy on screen, so the earlier rounds meet fewer Enemies)
    dbg('cellar with zap_special done: hp %d live %d', hp(), live_count())
    cellar_to_yard()
  end)
  segment('range, first visit: dynamite_blast', function()
    through(PAD.LEFT, 'yard to range')
    dbg('range: x %d y %d cam %d live %d', px(), py(), cam(), live_count())
    walk_to(384, 400, 'range: under plank 9')                -- Minibosses and homing removed: the wisp pickup (x 560) is gone; the planks lead to dynamite_blast
    dbg('range: under plank x %d y %d live %d hp %d', px(), py(), live_count(), hp())
    jump(0); stand()
    dbg('on plank row 9? x %d y %d', px(), py())
    walk_to(356, 100, 'plank 9: to its left end')
    jump(PAD.LEFT); stand()
    dbg('after the jump to plank 7: x %d y %d state %d mask %d', px(), py(), state(), rd16('ability_mask'))
    if rd16('ability_mask') & 0x08 == 0 then walk(PAD.LEFT, function() return rd16('ability_mask') & 0x08 ~= 0 end, 100, 'to dynamite_blast') end
    dbg('dynamite at x %d y %d mask %d ammo %d', px(), py(), rd16('ability_mask'), ammo(1))
    walk(PAD.LEFT, function() return state() == 1 end, 100, 'off plank 7')
    walk(PAD.LEFT, function() return state() == 0 end, 100, 'down to the floor')
    walk_to(100, 400, 'range: west part')
    through(PAD.RIGHT, 'range to yard')
  end)
  segment('the cellar: dynamite_blast to the Ammo_Warning', function()
    door_up(186)
    wait_spawn(5)
    equip('dynamite_blast')
    for _turn = 1, 3 do                                                  -- Minibosses and homing removed: each of the 3 shots goes to an Archetype that has not been shot with dynamite_blast yet and is alive now
      idle(60)                                                          -- the blast of the shot before resolves first
      local a, w = nil, 0
      while not a and w < 900 do
        for _, c in ipairs({ 'flyer', 'shooter', 'patrol' }) do
          if not SEEN['fire_dynamite_blast_' .. c] and nearest(c) then a = c; break end
        end
        if not a then step(0); w = w + 1 end                            -- the blast before may have killed it: wait for the next placement of an Archetype
      end
      if a then
        local r2 = attack(a, { shots = 1, limit = 400 })
        dbg('dynamite at %s: %s ammo %d live %d hp %d', a, tostring(r2), ammo(1), live_count(), hp())
      end
    end
    dbg('ammo now %d', ammo(1))
    local n = 0
    while rd8('wpn_warn') == 0 and n < 10 do step(PAD.B); step(0); n = n + 1 end        -- B with no Item_Ammo left: the Ammo_Warning
    dbg('ammo warning after %d presses: warn %d', n, rd8('wpn_warn'))
    idle(40)
    cellar_to_yard()
  end)
  segment('death in the cellar and the respawn with SELECT', function()
    door_up(186)
    wait_spawn(5)
    local n = 0
    while state() ~= 6 do
      step(0); n = n + 1
      if n % 200 == 0 then dbg('waiting to die: hp %d live %d', hp(), live_count()) end
      if n > 4000 then fail('the Player did not die in 4000 frames') end
    end
    dbg('dead after %d frames: x %d y %d room %d', n, px(), py(), room())
    local ammo_before = {}
    for k = 1, #SPECIALS do ammo_before[k] = ammo(k) end
    local tmp_before = rd8('wpn_tmp_type')
    idle(30)
    step(PAD.SELECT)
    while tf() == 0 and state() == 6 do step(0) end
    arrive(nil)
    idle(5)
    dbg('respawned: room %d x %d y %d hp %d wpn %s mask %d', room(), px(), py(), hp(), wname(), rd16('ability_mask'))
    local kept = true
    for k = 1, #SPECIALS do if ammo(k) ~= ammo_before[k] then kept = false end end
    dbg('death: temporary type %d before, %d after; Item_Ammo kept %s', tmp_before, rd8('wpn_tmp_type'), tostring(kept))
    if tmp_before ~= 255 and rd8('wpn_tmp_type') == 255 and kept then mark_once('death_weapon_cleared') end
  end)
  -- engine fix list item 3: the zapper stands on its plank (row 11) instead of falling to the tower floor, so the Swings at it are made on the way down, at its level
  local function zapper_swings()
    local z = nearest('shooter')
    if not z or math.abs(z.cy - pcy()) > 24 then return false end
    for _, w in ipairs({ 'melee_special', 'timed_burst' }) do
      if nearest('shooter') and not SEEN['fire_' .. w .. '_shooter'] and (w ~= 'timed_burst' or tmp_left() > 0) then
        equip(w)
        local r = attack('shooter', { shots = 1, limit = 250, lo = 20, hi = 125 })
        dbg('%s at the zapper on its plank: %s', w, tostring(r))
      end
    end
    walk_to(113, 150, 'back to the drop column')
    return true
  end
  segment('yard planks to the up Doorway; the tower climb', function()
    walk_to(176, 300, 'armory: to the lasso pickup')
    hop_over(PAD.LEFT); hop_over(PAD.LEFT); hop_over(PAD.LEFT)
    through(PAD.LEFT, 'armory to yard')
    dbg('yard: x %d y %d wpn %s', px(), py(), wname())
    yard_up()
    dbg('tower: room %d x %d y %d state %d cam %d', room(), px(), py(), state(), cam())
    stand()
    local n = 0
    local got_timed, did_flyer = false, false
    while n < 20 do
      dbg('tower row: y %d x %d hp %d live %d', py(), px(), hp(), live_count())
      if py() == 216 and not got_timed then                                    -- plank row 15: timed_burst at x 40
        local before = rd8('wpn_tmp_type')
        walk(PAD.LEFT, function() return rd8('wpn_tmp_type') ~= before end, 150, 'to timed_burst')
        got_timed = true
        dbg('timed_burst: type %d left %d x %d', rd8('wpn_tmp_type'), tmp_left(), px())
        walk_to(113, 150, 'back to the climb column')
      elseif got_timed and not did_flyer and nearest('flyer') and math.abs(nearest('flyer').cy - pcy()) <= 48 and wname() == 'timed_burst' then
        local r = attack('flyer', { shots = 1, limit = 250, lo = 20, hi = 125 })
        did_flyer = true
        dbg('timed_burst at the flyer: %s', tostring(r))
        walk_to(113, 150, 'back to the climb column')
      end
      if py() <= 24 then break end
      jump(0); stand(); n = n + 1
    end
    dbg('tower top: y %d x %d timed_burst left %d', py(), px(), tmp_left())
    local mask = rd16('ability_mask')
    walk(PAD.LEFT, function() return rd16('ability_mask') ~= mask end, 150, 'to melee_special')
    dbg('melee_special: x %d mask %d ammo %d', px(), rd16('ability_mask'), ammo(2))
    walk_to(113, 150, 'back to the climb column')
    -- down again: Down plus A drops through each plank; the Swing is tried at the flyer on the way and at the zapper on the bottom plank
    local did_pick_flyer, did_zap = false, false
    stand()
    local drops = 0
    while tf() == 0 do
      if state() == 0 then
        if not did_zap then did_zap = zapper_swings() end
        local f = nearest('flyer')
        if not did_pick_flyer and f and math.abs(f.cy - pcy()) <= 48 then
          equip('melee_special')
          local r = attack('flyer', { shots = 1, limit = 200, lo = 20, hi = 125 })
          dbg('melee_special at the flyer: %s ammo %d', tostring(r), ammo(2))
          did_pick_flyer = true
          walk_to(113, 150, 'back to the drop column')
        end
        if py() == 440 then break end
        step(PAD.DOWN | PAD.A); step(0)
        drops = drops + 1
        if drops > 20 then fail('the descent needs more than 20 drops') end
      else
        step(0)
      end
    end
    dbg('tower bottom: y %d x %d state %d live %d', py(), px(), state(), live_count())
    for attempt = 1, 10 do                                                -- the zapper may knock the Player about: wait until it stands, centre it on the hole, drop
      while state() ~= 0 and tf() == 0 do step(0) end
      walk_to(113, 150, 'bottom: back to the Doorway column')
      idle(3)
      step(PAD.DOWN | PAD.A); step(0)
      for _ = 1, 40 do if tf() ~= 0 then break end step(0) end
      if tf() ~= 0 then break end
      dbg('drop attempt %d failed: x %d y %d state %d', attempt, px(), py(), state())
    end
    if tf() == 0 then fail('no way down from the tower bottom') end
    arrive(nil)
    dbg('yard again: room %d x %d y %d', room(), px(), py())
  end)
  segment('the tower again for melee_special; the yard with timed_burst and melee_special', function()
    yard_up()
    stand()
    local n = 0
    while py() > 24 and n < 20 do
      if py() == 216 then                                                      -- plank row 15: timed_burst again (the Room load drew it again; the same type adds 20 seconds); it covers the zapper and the Patrol below
        local left0 = tmp_left()
        walk(PAD.LEFT, function() return tmp_left() > left0 or px() <= 44 end, 150, 'to timed_burst again')
        dbg('timed_burst again: left %d x %d', tmp_left(), px())
        walk_to(113, 150, 'back to the climb column')
      end
      jump(0); stand(); n = n + 1
    end
    local mask = rd16('ability_mask')
    local ammo_before = ammo(2)
    walk(PAD.LEFT, function() return ammo(2) ~= ammo_before or px() <= 44 end, 150, 'to melee_special')
    dbg('melee_special again: x %d ammo %d', px(), ammo(2))
    walk_to(113, 150, 'back to the drop column')
    local drops = 0
    local did_zap = false
    stand()
    while tf() == 0 do
      if state() == 0 then
        if not did_zap and not (SEEN['fire_timed_burst_shooter'] and SEEN['fire_melee_special_shooter']) then did_zap = zapper_swings() end
        if py() == 440 then break end
        step(PAD.DOWN | PAD.A); step(0)
        drops = drops + 1
        if drops > 20 then fail('the descent needs more than 20 drops') end
      else
        step(0)
      end
    end
    for attempt = 1, 10 do
      while state() ~= 0 and tf() == 0 do step(0) end
      walk_to(113, 150, 'bottom: back to the Doorway column')
      idle(3)
      step(PAD.DOWN | PAD.A); step(0)
      for _ = 1, 40 do if tf() ~= 0 then break end step(0) end
      if tf() ~= 0 then break end
    end
    if tf() == 0 then fail('no way down from the tower bottom') end
    arrive(nil)
    dbg('yard: room %d x %d y %d hp %d timed_burst %d melee_special ammo %d', room(), px(), py(), hp(), tmp_left(), ammo(2))
    walk(PAD.RIGHT, function() return state() == 0 and py() == 152 end, 100, 'drop to the yard floor')      -- (the Player arrives on plank D and walks off its edge when needed)
    door_up(186)
    wait_spawn(5)
    equip('timed_burst')
    local r2 = attack('patrol', { shots = 1, limit = 300 })
    dbg('timed_burst at the Patrol: %s left %d', tostring(r2), tmp_left())
    equip('melee_special')
    local r1 = attack('patrol', { shots = 1, limit = 300 })
    dbg('melee_special at the Patrol: %s ammo %d', tostring(r1), ammo(2))
    local k = 0
    while rd8('wpn_sel') ~= 0 do select_press(); k = k + 1; if k > 8 then fail('SELECT did not come back to position 0') end end      -- the cycle back to the Temporary_Weapon (position 0)
    local n = 0
    while rd8('wpn_tmp_type') ~= 255 do step(0); n = n + 1; if n > 1500 then fail('timed_burst never expired') end end      -- the time limited weapon runs out (20 seconds)
    dbg('timed_burst expired after %d idle frames', n)
    idle(10)
  end)
  mark('final')
end
local co = coroutine.create(route)
on_frame(function(f)
  LOG[#LOG + 1] = pad_now
  watch_kills(); track_shots(); watch_state()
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
