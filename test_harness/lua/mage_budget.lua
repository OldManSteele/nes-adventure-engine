-- Task 28.10 part B2, a MEASUREMENT route (test_harness/measure_mage_budget.py, test_mage_budget.py) for the --game ROM of games/mage_budget. Appended to lua/measure_slice_probe.lua, which gives the
-- per-routine cycles, the worst frame and its breakdown, the worst NMI and the passes over 29,780 (info keys pmax_*, frame, nmi, over, worst, loads, passes).
-- Prelude from the tool: MODE ('field', 'cellar', 'climb' or 'desk'), FRAMES (route frames after the settle), TEXT_FIRST (pop_text id of the first TELEPORT entry), MANA_LO and MANA_W (the low address byte
-- and the width of the mana_bar entry), ROUTINES (the probe), and the symbols.
-- Route of the three walk modes (every input is a function of the frame count and of the Player's own position, so two runs are equal): the Player walks between two x (Horizontal Rooms) or up and down the
-- ladder (Vertical Room), jumps and hovers (Levitate: A again in the air) every 120 frames, fires B every 21 frames (the spell's fire_interval is 20), presses SELECT every 150 frames (the eight spells and arcane_blast in turn).
-- Upkeep each frame: Health is topped up, the Enemies of the Room are kept alive (health 2), Mana is refilled to the maximum when it is under 12 (a mana_potion), and every 700 frames the Mana maximum
-- changes between 50 and 60 (a mana_crystal), which redraws the whole mana_bar.
-- Extra info keys: n (route frames), lag (frames with lag_flag set, the first frame of the boot included), lagf (the first 8 as frame:room), units_max (generic PPU buffer units at an NMI), units_stream (the same
-- while stream_pending is set), units_n (NMIs with a Streaming entry), hud_max / hud_max_pass (worst hud_update call), whole (the passes that queued the whole mana_bar entry:
-- count, min and max hud_update cycles, the frame cycles of the dearest and its spare, lag count), hud_nowhole (worst hud_update call that did not queue it), phys_hover (worst physics_step with the hover flag set), phys_other.
local START, UP, DOWN, LEFT, RIGHT, A, B, SELECT = 0x10, 0x08, 0x04, 0x02, 0x01, 0x80, 0x40, 0x20
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local function tick() coroutine.yield() end
local function wait(n) for _ = 1, n do tick() end end
local function press(mask, n) pad_now = mask; wait(n or 1); pad_now = 0 end
local function ready() return rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and rd8('ph_state') == 0 end
-- ---- the extra measurements
local xmin, xmax, ymin, ymax, mmin, mmax, casts, rooms, lastm, lastroom = 99999, -1, 99999, -1, 255, 0, 0, {}, nil, -1
local lag, lagf, n_route = 0, {}, 0
local routing, trace = false, {}
local units_max, units_stream, units_n, units_max_pass = 0, 0, 0, 0
local ring_base = sym('ppu_buf')
local function ring_units(head, tail)
  local u, i, guard = 0, head, 0
  while i ~= tail and guard < 40 do
    local len = emu.read(ring_base + i, PCPU)
    u = u + len + 6
    i = (i + len + 3) & 0x7F
    guard = guard + 1
  end
  return u
end
emu.addMemoryCallback(function()
  if not routing then return end
  local u = ring_units(rd8('ppu_head'), rd8('ppu_tail'))
  if u > units_max then units_max = u; units_max_pass = p_n end
  if rd8('stream_pending') ~= 0 then
    units_n = units_n + 1
    if u > units_stream then units_stream = u end
  end
end, emu.callbackType.exec, sym('nmi'))
local hud_addr, hud_bank = 0, 255
for _, r in ipairs(ROUTINES) do if r[1] == 'hud_update' then hud_addr, hud_bank = r[2], r[3] end end
local tail0 = nil
emu.addMemoryCallback(function()
  if hud_bank ~= 255 and rd8('bank_r6') ~= hud_bank then return end
  tail0 = rd8('ppu_tail')
end, emu.callbackType.exec, hud_addr)
emu.addMemoryCallback(function() tail0 = nil end, emu.callbackType.exec, sym('frame_begin'))
local hud_max, hud_max_pass, hud_nowhole, hud_max_spare = 0, 0, 0, 0
local w_list = {}
local w_n, w_min, w_max, w_frame, w_spare, w_lag, w_pass = 0, 1e9, 0, 0, 1e9, 0, ''
local phys_hover, phys_other = 0, 0
emu.addMemoryCallback(function()
  if p_n <= 3 then return end
  local tot = cycles() - p_nmi_rel
  if tot > 60000 then return end
  local hc = pcost['hud_update'] and pcost['hud_update'].sum or 0
  if hc > hud_max then hud_max = hc; hud_max_pass = p_n; hud_max_spare = 29780 - tot end
  local whole = false
  if tail0 then
    local i, tail, guard = tail0, rd8('ppu_tail'), 0
    while i ~= tail and guard < 40 do
      local len = emu.read(ring_base + i, PCPU)
      if len == MANA_W and emu.read(ring_base + ((i + 2) & 0x7F), PCPU) == MANA_LO then whole = true end
      i = (i + len + 3) & 0x7F
      guard = guard + 1
    end
  end
  if whole then
    w_n = w_n + 1
    if #w_list < 14 then w_list[#w_list + 1] = string.format('%d:%d:%d', p_n, hc, 29780 - tot) end
    if hc < w_min then w_min = hc end
    if hc > w_max then w_max = hc; w_frame = tot; w_pass = p_n .. ':room ' .. rd8('rl_index') end
    if 29780 - tot < w_spare then w_spare = 29780 - tot end
    if tot > 29780 then w_lag = w_lag + 1 end
  elseif hc > hud_nowhole then hud_nowhole = hc end
  local ps = pcost['physics_step'] and pcost['physics_step'].sum or 0
  if (rd8('ph_flags') // 16) % 2 == 1 then
    if ps > phys_hover then phys_hover = ps end
  elseif ps > phys_other then phys_other = ps end
end, emu.callbackType.exec, sym('frame_end'))
-- ---- the route
local function title_start()
  local t = 0
  while not (rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90) do tick(); t = t + 1 end
  press(START, 3)
  t = 0
  while not (ready() and t > 5) do tick(); t = t + 1 end
end
local function settle(n)
  local g = 0
  while g < n do tick(); if rd8('ph_state') == 0 then g = g + 1 else g = 0 end end
end
local function upkeep(k)
  wr8('ph_health', 50)
  for i = 0, 3 do
    if rd8(sym('enemy_state') + i) ~= 0 then wr8(sym('enemy_health') + i, 2) end
  end
  if rd8('wpn_mana') < 12 then wr8('wpn_mana', rd8('wpn_mana_max')) end
  if k % 700 == 699 then
    local mx = rd8('wpn_mana_max') == 50 and 60 or 50
    wr8('wpn_mana_max', mx)
    if rd8('wpn_mana') > mx then wr8('wpn_mana', mx) end
  end
end
local function fire_and_select(k, pad)
  if k % 21 == 0 then pad = pad | B end
  if k % 150 == 149 then pad = pad | SELECT end
  return pad
end
local function walk_route(lo, hi)
  local dir, k, lastx, stuck = 1, 0, -1, 0
  while k < FRAMES do
    local x = px()
    if dir == 1 and x >= hi then dir = -1 elseif dir == -1 and x <= lo then dir = 1 end
    if x == lastx then stuck = stuck + 1 else stuck = 0 end
    if stuck > 40 then dir = -dir; stuck = 0 end
    lastx = x
    local pad = (dir == 1) and RIGHT or LEFT
    local m = k % 120
    if m < 14 or (m >= 18 and m < 46) then pad = pad | A end
    pad_now = fire_and_select(k, pad)
    upkeep(k)
    tick(); k = k + 1; n_route = k
  end
end
local function climb_route()
  -- The engine has no ladder climbing yet (gate_vworld.lua): the Player is moved up and down the Room by writing ph_y, 2 pixels a frame, and walks and hovers in x as in the Horizontal run.
  local dir, k, cy, xdir = -1, 0, py(), 1
  while k < FRAMES do
    local x = px()
    if xdir == 1 and x >= 200 then xdir = -1 elseif xdir == -1 and x <= 48 then xdir = 1 end
    cy = cy + 2 * dir
    if dir == -1 and cy <= 48 then dir = 1 elseif dir == 1 and cy >= 560 then dir = -1 end
    wr8('ph_y', 0); wr16(sym('ph_y') + 1, cy); wr16('ph_vy', 0)
    local pad = (xdir == 1) and RIGHT or LEFT
    local m = k % 120
    if m < 14 or (m >= 18 and m < 46) then pad = pad | A end
    pad_now = fire_and_select(k, pad)
    upkeep(k)
    tick(); k = k + 1; n_route = k
  end
end
-- the Desk (copied from study_world.lua): walk to the Desk of Study j (x 124 to 132 for 8 frames), the menu, SAVE, TELEPORT
local function walk_to(j)
  local stable, guard = 0, 0
  while stable < 8 and guard < 4000 do
    guard = guard + 1
    if not ready() then
      pad_now = 0; stable = 0; tick()
    else
      local r, x = rd8('rl_index'), px()
      if r == j then
        if x < 124 then pad_now = RIGHT; stable = 0
        elseif x > 132 then pad_now = LEFT; stable = 0
        else pad_now = 0; stable = stable + 1 end
      elseif r < j then pad_now = RIGHT; stable = 0
      else pad_now = LEFT; stable = 0 end
      tick()
    end
  end
  pad_now = 0
end
local function open_menu()
  press(UP, 2)
  local f = 2
  while rd8('pp_state') ~= 2 and f < 300 do tick(); f = f + 1 end
  wait(1)
end
local function menu_press(mask)
  press(mask, 2)
  local f, seen = 2, false
  while f < 40 do
    local r = rd8('pp_r')
    if r >= 2 and r <= 4 then seen = true elseif seen and r == 5 then break end
    if not seen and f > 8 then break end
    tick(); f = f + 1
  end
  wait(1)
end
local function wait_closed()
  local f = 0
  while (rd8('popup_busy') ~= 0 or rd8('pp_state') ~= 0 or rd8('ph_state') == 7) and f < 400 do tick(); f = f + 1 end
end
local function wait_ready()
  local f = 0
  while not ready() and f < 800 do tick(); f = f + 1 end
  wait(2)
end
local function teleport_to(j)
  menu_press(DOWN); menu_press(A)
  local g = 0
  while rd8('pp_text') ~= TEXT_FIRST + j and g < 20 do menu_press(RIGHT); g = g + 1 end
  press(A, 2)
  wait_ready()
end
local function desk_route()
  for round = 1, ROUNDS do
    walk_to(0)
    open_menu(); press(B, 2); wait_closed(); wait(3)                -- open and cancel
    open_menu(); press(A, 2); wait_closed(); wait(3)                -- SAVE at a
    walk_to(1)                                                      -- Transition_Scroll to b
    open_menu(); press(A, 2); wait_closed(); wait(3)                -- SAVE at b
    open_menu(); teleport_to(0)                                     -- TELEPORT b to a
    open_menu(); teleport_to(1)                                     -- TELEPORT a to b
    open_menu(); menu_press(DOWN); menu_press(A); menu_press(RIGHT); menu_press(LEFT); menu_press(B); menu_press(UP); press(B, 2); wait_closed(); wait(3)   -- the list cycled and left
    n_route = n_route + 1
  end
end
local co = coroutine.create(function()
  title_start(); settle(20)
  routing = true
  if MODE == 'desk' then desk_route()
  elseif MODE == 'climb' then
    climb_route()
  else walk_route(LO_X, HI_X) end
end)
local finished = false
local function finish_all()
  if finished then return true end
  finished = true
  info('n', n_route); info('lag', lag); info('lagf', table.concat(lagf, ','))
  info('units_max', units_max); info('units_stream', units_stream); info('units_n', units_n)
  info('hud_max', hud_max); info('hud_max_spare', hud_max_spare); info('hud_max_pass', hud_max_pass); info('hud_nowhole', hud_nowhole)
  info('whole', string.format('%d,%d,%d,%d,%d,%d,%s', w_n, w_n > 0 and w_min or 0, w_max, w_frame, w_n > 0 and w_spare or 0, w_lag, w_pass))
  info('ptrace', table.concat(trace, ' ')); info('wlist', table.concat(w_list, ' ')); info('units_max_pass', units_max_pass)
  info('route', string.format('x %d..%d y %d..%d mana %d..%d casts %d rooms %s', xmin, xmax, ymin, ymax, mmin, mmax, casts, table.concat(rooms, ',')))
  info('phys_hover', phys_hover); info('phys_other', phys_other)
  PROBE_DUMP()
  finish()
  return true
end
local frames = 0
on_frame(function(f)
  frames = frames + 1
  if n_route > 0 or MODE == 'desk' then
    local x, y, m = px(), py(), rd8('wpn_mana')
    if x < xmin then xmin = x end
    if x > xmax then xmax = x end
    if y < ymin then ymin = y end
    if y > ymax then ymax = y end
    if m < mmin then mmin = m end
    if m > mmax then mmax = m end
    if lastm and m < lastm and m ~= rd8('wpn_mana_max') and lastm - m <= 10 then casts = casts + 1 end
    lastm = m
    local r = rd8('rl_index')
    if r ~= lastroom and #rooms < 40 then rooms[#rooms + 1] = r end
    lastroom = r
    if frames % (TRACE_EVERY or 100) == 0 and #trace < 90 then trace[#trace + 1] = r .. ':' .. x .. ':' .. y end
  end
  if rd8('lag_flag') ~= 0 then lag = lag + 1; if #lagf < 8 then lagf[#lagf + 1] = frames .. ':' .. rd8('rl_index') end end
  if f > MAX_FRAMES then expect_true('route finished in time', false, 'frame ' .. f); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
  local ok, err = coroutine.resume(co)
  if not ok then expect_true('script error', false, tostring(err)); return finish_all() end
  if coroutine.status(co) == 'dead' then return finish_all() end
end)
