-- Task 15 part C1: the combined scenario of the slice game ROM (test_dust_combined_game.py): boss_frame, item_frame and gate_update with real transitions, in one run.
-- Prelude from the test: ROOM_* indexes (STREET, STORE, STREAM, SQUARE, DESERT, MINE_ENTRANCE, MINE_TUNNEL, BOSS), RUN_FRAMES_MAX, DOORS (Room index -> {x low, x high}: up is pressed every other frame in the range).
-- The route: the title, START, then the Player walks the real Doorways and Doors with the pad (RIGHT, A pulsing 20 frames in 50 as dust_save.lua MODE 'walk', up in front of a Door): street, store, stream,
-- square (Item `canteen`), town_gate Door, desert (Item `dynamite`: gate_update opens the blast_gate in the frame after the pickup), mine_road Door, mine_entrance (Item `red_key`, taken with a
-- jump on the spot), mine_door Door, mine_tunnel (the Red_Key gate is open on arrival, Item `dynamite_box`), boss_door Door, the Boss Room: the Bandit Chief is fought with the pocketknife (walk to him, B every 8 frames).
-- The only writes: Health back to the maximum (below 8 in the fight), and in the street and in the stream the Player is put at x 960 once (the long walks of those two Rooms are walked by test_dust_arrivals_game.py);
-- the Doorway at their east end is then taken by walking. Nothing else is written. The run ends 30 frames after the Boss's defeat.
-- Records (info): sf<frame> (the per-frame state, harness/statehash.py; the names in `session_fields`), `steps` = events "name@frame:room:mask0:mask1:collected hex:defeated:gate0:lag" at every Room change and Item/Ability change,
-- `lag_frames` = frames in which lag_flag was set after the settle, `done` = 1 when the Boss was defeated.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local RIGHT, LEFT, UP, B, A, START = 0x01, 0x02, 0x08, 0x40, 0x80, 0x10
local CPUMEM = emu.memType.nesMemory
local FIELDS = { "room", "tf", "px", "py", "health", "maxhp", "bstate", "bhealth", "mask0", "mask1", "coll", "defeated", "gate0", "oam_n", "oam_hash", "lag", "cycles", "nmicycles", "phase" }
local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end
local function fnv(t)
  local h = 0x811C9DC5
  for _, v in ipairs(t) do h = ((h ~ (v & 0xFF)) * 0x01000193) & 0xFFFFFFFF end
  return h
end
local nmi_t, nmi_d, cb, d_loop = 0, 0, 0, 0
on_exec('nmi', function() nmi_t = cycles() end)
on_exec('nmi_end', function() nmi_d = cycles() - nmi_t end)
on_exec('frame_begin', function() cb = cycles() end)
on_exec('frame_end', function() if cb ~= 0 then d_loop = cycles() - cb; cb = 0 end end)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function bytes(name, n) local t = {} for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end return t end
local function hexs(name, n) local t = {} for _, v in ipairs(bytes(name, n)) do t[#t + 1] = string.format('%02x', v) end return table.concat(t) end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 end
local function coll_hash() return fnv(bytes('collected_flags', 32)) end
local function snap(name, f)
  return name .. '@' .. f .. ':' .. rd8('rl_index') .. ':' .. rd8('ability_mask') .. ':' .. rd8(sym('ability_mask') + 1) .. ':' .. hexs('collected_flags', 32) .. ':' .. hexs('defeated_flags', 4)
         .. ':' .. rd8(sym('ov_list') + 6) .. ':' .. rd8('lag_count')
end
local st, t, n = 'title', 0, 0
local steps, lag_frames = {}, {}
local last_room, last_mask, last_coll, in_room, put = -1, -1, -1, 0, {}
local defeat_f, cut = nil, false
info('session_fields', table.concat(FIELDS, ','))
local function pad_for(r)
  local x = px()
  local pad = RIGHT | (((n % 50) < 20) and A or 0)
  if (r == STREET or r == STREAM) and not put[r] and in_room > 20 then
    put[r] = true
    wr8(sym('ph_x') + 1, 960 & 255); wr8(sym('ph_x') + 2, 960 >> 8)
  end
  local ud = DOORS[r]
  if ud and x >= ud[1] and x <= ud[2] then return (n % 2 == 0) and UP or 0 end
  if r == MINE_ENTRANCE and (rd8(sym('ability_mask') + 1) & 0x10) == 0 and x >= 336 then return A end      -- the Red_Key lies at x 344, y 112: jump on the spot (Ability id 12 = bit 4 of byte 1)
  if r == DESERT and x >= 140 and x < 240 then return RIGHT end      -- the Dynamite lies on the ground at x 192: walked over, not jumped over
  if r == MINE_TUNNEL then      -- the lockbox alcove (x 320 to 368, 48 pixels high) is jumped over, not entered: no jump before x 266, then a full jump (A held) that lands on its roof
    if x < 266 then return RIGHT end
    if x < 360 then return RIGHT | A end
  end
  return pad
end
local function fight_pad()
  local bx = rd16('boss_x')
  local dx = (bx + 9) - (px() + 8)
  local dir = dx > 0 and RIGHT or LEFT
  if math.abs(dx) > 16 then return dir end
  if n % 8 == 0 then return B | dir end
  return 0
end
on_frame(function(f)
  t = t + 1
  local oam, cnt = {}, 0
  for k = 0, 255 do oam[#oam + 1] = emu.read(sym('oam_buf') + k, CPUMEM) end
  for k = 1, 256, 4 do if oam[k] < 0xEF then cnt = cnt + 1 end end
  info('sf' .. f, table.concat({ rd8('rl_index'), rd8('tf_mode'), s16(sym('ph_x') + 1), s16(sym('ph_y') + 1), rd8('ph_health'), rd8('ph_max_health'), rd8('boss_state'), rd8('boss_health'),
    rd8('ability_mask'), rd8(sym('ability_mask') + 1), coll_hash(), fnv(bytes('defeated_flags', 4)), rd8(sym('ov_list') + 6), cnt, fnv(oam), rd8('lag_count'), d_loop, nmi_d, rd8('fl_phase') }, ','))
  if f > RUN_FRAMES_MAX then expect_true('route finished in time', false, st .. ' room ' .. rd8('rl_index')); info('steps', table.concat(steps, ' ')); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if ready() and t > 5 then st = 'act'; t = 0; n = 0; steps[#steps + 1] = snap('start', f); last_room = rd8('rl_index'); last_mask = rd16('ability_mask'); last_coll = coll_hash() end
  elseif st == 'act' then
    n = n + 1
    if rd8('lag_flag') ~= 0 then lag_frames[#lag_frames + 1] = f .. ':' .. rd8('rl_index') .. ':' .. rd8('tf_mode') end
    local r = rd8('rl_index')
    if r ~= last_room then steps[#steps + 1] = snap('room', f); last_room = r; in_room = 0 else in_room = in_room + 1 end
    local m = rd16('ability_mask')
    if m ~= last_mask then steps[#steps + 1] = snap('ability', f); last_mask = m end
    local c = coll_hash()
    if c ~= last_coll then steps[#steps + 1] = snap('collect', f); last_coll = c end
    if defeat_f then
      pad_now = 0
      if f - defeat_f == 30 then steps[#steps + 1] = snap('end', f) end
      if f - defeat_f >= 30 then
        info('steps', table.concat(steps, ' ')); info('lag_frames', table.concat(lag_frames, ',')); info('done', 1); info('defeat_frame', defeat_f); finish(); return true
      end
      return
    end
    if r == BOSS then
      if rd8('ph_health') < 8 then wr8('ph_health', 20) end
      if not defeat_f and rd8('defeated_flags') ~= 0 then defeat_f = f; steps[#steps + 1] = snap('defeated', f); pad_now = 0; return end
      pad_now = fight_pad()
    else
      local h = rd8('ph_max_health'); if rd8('ph_health') < h then wr8('ph_health', h) end
      pad_now = pad_for(r)
    end
  end
end)
