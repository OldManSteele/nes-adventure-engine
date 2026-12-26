-- Task 28.8: the hover in the game ROM of games/levitate_world (test_levitate_world.py). Route: the title, START, SETTLE standing frames in Room `field`, then walk right to the edge of the pit,
-- jump (A held HOLD1 frames), release for GAP frames, press A again and hold it (the hover of the Ability, when the ROM has it), RIGHT held throughout, until the Player stands on the ledge beyond
-- the pit or ROUTE_FRAMES frames have passed. HAS_HOVER is false for a ROM built without the Ability (it reads no hover byte).
-- Records (info): n = frames recorded; f<i> = "ph_x,ph_y,ph_state,ph_lev_t,ph_lev_used,ph_lev_ok,lag_flag" for every frame from the first jump press on, joined by ';' in `route`; lag = lag frames in the route.
local START, RIGHT, A = 0x10, 0x01, 0x80
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd8(sym('ph_x') + 1) + 256 * rd8(sym('ph_x') + 2) end
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
local st, t, grounded, k, lag = 'title', 0, 0, 0, 0
local route = {}
local function finish_all()
  info('n', #route); info('lag', lag); info('route', table.concat(route, ';'))
  finish()
  return true
end
on_frame(function(f)
  t = t + 1
  if f > 9000 then expect_true('route finished in time', false, st); return finish_all() end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then pad_now = RIGHT; st = 'walk'; t = 0 end
  elseif st == 'walk' then
    if px() >= EDGE_X then pad_now = RIGHT | A; st = 'route'; k = 0 end
  elseif st == 'route' then
    k = k + 1
    if k == HOLD1 + 1 then pad_now = RIGHT elseif k == HOLD1 + GAP + 1 then pad_now = RIGHT | A end
    local lt, lu, lo = 0, 0, 0
    if HAS_HOVER then lt, lu, lo = rd8('ph_lev_t'), rd8('ph_lev_used'), rd8('ph_lev_ok') end
    if rd8('lag_flag') ~= 0 then lag = lag + 1 end
    route[#route + 1] = string.format('%d,%d,%d,%d,%d,%d', px(), py(), rd8('ph_state'), lt, lu, lo)
    if k > 20 and rd8('ph_state') == 0 and px() > LEDGE_X + 8 then pad_now = 0; return finish_all() end
    if k >= ROUTE_FRAMES then return finish_all() end
  end
end)
