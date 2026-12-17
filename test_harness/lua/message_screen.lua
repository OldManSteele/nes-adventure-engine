-- Task 13.5 part F: the Message_Screen of the --message ROM (games/message_demo): the Boss title card of `warden` (shown on the first frames of annex, the start Room) and then the Ability message of the Dynamite,
-- which the loop's test action 10 acquires through item_apply (dynamite_item: ability_grant, gate_update, ability_message, the real pickup path).
-- The controller holds RIGHT for the whole run (and B for two frames to start the pickup): a frozen Player ignores it, a free one walks.
-- Recorded: series "s" = per frame "ph_state:ph_x(3 bytes):ph_y(3 bytes):lag_flag:boss_timer:boss_seen:ability_mask0:tr_gates" (the state after the frame); for each display d (card, ability) the nametables $2000 to $27FF
-- (hex) before it (the frame before the first frozen frame), during it (frozen frame DURING_AT), late in it (the frozen frame LATE_AT_CARD or LATE_AT_ABILITY) and after it (AFTER_WAIT frames after the last frozen frame),
-- each with "stream_cam_x,stream_cam_nt,rl_cam,rl_w,rl_area" (cam_<d>_<when>). Prepended by the test: FROZEN, DURING_AT, LATE_AT_CARD, LATE_AT_ABILITY, AFTER_WAIT, ABILITY_ID.
local RIGHT, B = 0x01, 0x40
local pad_now = RIGHT
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function nametables()
  local t = {}
  for i = 0, 2047 do t[#t + 1] = string.format('%02x', ppu_read(0x2000 + i)) end
  return table.concat(t)
end
local function cam() return table.concat({ rd8('stream_cam_x'), rd8('stream_cam_nt'), rd16('rl_cam'), rd8('rl_w'), rd8('rl_area') }, ',') end
local function bytes(name, n) local t = {}; for i = 0, n - 1 do t[#t + 1] = rd8(sym(name) + i) end; return table.concat(t, ',') end
local series = {}
local prev = nil                    -- nametables after the previous frame
local d, fz, since = 0, 0, 0        -- the display being (or last) shown (0 before the first), frozen frames so far in it, frames since it ended
local frozen_was, pickup_at = false, nil
local LATE = { LATE_AT_CARD, LATE_AT_ABILITY }
on_frame(function(f)
  local st = rd8('ph_state')
  series[#series + 1] = table.concat({ st, bytes('ph_x', 3), bytes('ph_y', 3), rd8('lag_flag'), rd8('boss_timer'), rd8('boss_seen'), rd8('ability_mask'), rd8('tr_gates') }, ':')
  local frozen = st == FROZEN
  if frozen and not frozen_was then
    d = d + 1; fz = 0
    info('nt_' .. d .. '_before', prev or nametables()); info('cam_' .. d .. '_before', cam())
  end
  if frozen then
    fz = fz + 1; since = 0
    if fz == DURING_AT then info('nt_' .. d .. '_during', nametables()); info('cam_' .. d .. '_during', cam()) end
    if fz == LATE[d] then info('nt_' .. d .. '_late', nametables()); info('cam_' .. d .. '_late', cam()) end
  elseif d > 0 then
    since = since + 1
    if since == AFTER_WAIT then info('nt_' .. d .. '_after', nametables()); info('cam_' .. d .. '_after', cam()) end
  end
  frozen_was = frozen
  prev = nametables()
  if d == 1 and since == AFTER_WAIT + 20 and not pickup_at then      -- the card is over and the Player walked: the Ability pickup through the test action 10
    pickup_at = f
    wr8('hud_msgn', ABILITY_ID); wr8('hud_act', 10); pad_now = RIGHT | B
  elseif pickup_at and f == pickup_at + 2 then
    pad_now = RIGHT
  end
  if d == 2 and since == AFTER_WAIT + 40 then
    info('s', table.concat(series, ';')); info('frames', f); finish(); return true
  end
  if f > 1500 then expect_true('the run finished in time', false, 'd=' .. d); info('s', table.concat(series, ';')); finish(); return true end
end)
