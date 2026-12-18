-- Task 13.5 part F follow-up: the Ability message in a scrolled Room (games/message_demo, `cellar`: Horizontal_Scrolling, 32 Metatile columns). The route is the game's own: annex west into yard, the grant (test action 7) so that the
-- Door `gate` opens, up at the Door (Fade_Transition into cellar), then RIGHT until the Camera (rl_cam) is at SCROLL_MIN pixels or more (the Player walks, nothing is written to the Camera). Then the loop's test action 10 with
-- hud_msgn = LASSO_ID shows the Lasso message (message_ability; the Lasso has not been granted here, so the HUD does not change). RIGHT is held through the display (a frozen Player ignores it) and released on the first frame after it.
-- Recorded: series "s" = per frame "ph_state:ph_x(3 bytes):ph_y(3 bytes):lag_flag" from the start of the display on; nametables $2000 to $27FF (hex) before (the frame before the first frozen frame), during (frozen frame DURING_AT),
-- late (frozen frame LATE_AT) and after (AFTER_WAIT frames after the last frozen frame), each with "stream_cam_x,stream_cam_nt,rl_cam,rl_w,rl_area" (cam_<when>). Prepended by the test: FROZEN, DURING_AT, LATE_AT, AFTER_WAIT, LASSO_ID, DOOR_X, SCROLL_MIN.
local LEFT, RIGHT, UP, B = 0x02, 0x01, 0x08, 0x40
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function px() return rd16(sym('ph_x') + 1) end
local function nametables()
  local t = {}
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function cam() return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_nt'), rd16('rl_cam'), rd8('rl_w'), rd8('rl_area') }, ',') end
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local steps = {}
local function add(wait, fn, cond) steps[#steps + 1] = { wait = wait, fn = fn, cond = cond } end
add(40, function() end)
add(0, function() wr8('tr_sealed', 0); pad_now = LEFT end, function() wr8('tr_sealed', 0); return rd8('rl_index') == 1 and rd8('tf_mode') == 0 end)
add(0, function() pad_now = LEFT end, function() return px() <= DOOR_X end)
add(0, function() pad_now = 0 end)
add(10, function() wr8('hud_act', 7); pad_now = B end)
add(2, function() pad_now = 0 end)
add(10, function() pad_now = UP end, function() return rd8('rl_index') == 2 and rd8('tf_mode') == 0 end)
add(0, function() pad_now = RIGHT end, function() return rd16('rl_cam') >= SCROLL_MIN end)
add(0, function() pad_now = 0 end)
add(30, function() wr8('hud_msgn', LASSO_ID); wr8('hud_act', 10); pad_now = RIGHT | B; info('cam_start', cam()) end)
add(2, function() pad_now = RIGHT end)
local idx, left, began = 1, nil, false
local series, prev, fz, since, frozen_was, started = {}, nil, 0, 0, false, false
local function route(f)
  local s = steps[idx]
  if not s then return end
  if not began then left = s.wait; began = true end
  if left > 0 then left = left - 1; return end
  if left == 0 then left = -1; s.fn() end
  if s.cond and not s.cond() then return end
  idx = idx + 1; began = false
end
on_frame(function(f)
  if f > 2500 then expect_true('the run finished in time', false, 'idx=' .. idx); info('s', table.concat(series, ';')); finish(); return true end
  route(f)
  if idx < #steps then if idx >= #steps - 3 then prev = nametables() end; return end
  local st = rd8('ph_state')
  local frozen = st == FROZEN
  if frozen and not frozen_was then
    started = true; fz = 0
    info('nt_before', prev); info('cam_before', cam())
  end
  if started then series[#series + 1] = table.concat({ st, bytes('ph_x', 3), bytes('ph_y', 3), rd8('lag_flag') }, ':') end
  if frozen then
    fz = fz + 1
    if fz == DURING_AT then info('nt_during', nametables()); info('cam_during', cam()) end
    if fz == LATE_AT then info('nt_late', nametables()); info('cam_late', cam()) end
  elseif started then
    since = since + 1
    if since == 1 then pad_now = 0 end
    if since == AFTER_WAIT then info('nt_after', nametables()); info('cam_after', cam()) end
  end
  frozen_was = frozen
  prev = nametables()
  if started and since == AFTER_WAIT + 3 then info('s', table.concat(series, ';')); info('frames', f); finish(); return true end
end)
