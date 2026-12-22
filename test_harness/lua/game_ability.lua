-- Task 14.2 part A: an Ability Item in the game ROM of a project with NO Ability_Gate (test_game_ability.py). Route: title, START, settle, RIGHT until the Player is frozen (the message of item.c
-- ability_message), release RIGHT, wait AFTER_WAIT frames after the last frozen frame. Prepended by the test: FROZEN, SETTLE, AFTER_WAIT.
-- Records (info): mask_before, mask_during (ability_mask bytes on the first frozen frame; the grant is done before the message), hook_n_during (hook calls while frozen), frozen (number of frozen frames),
-- still (1 if x and y did not change during the frozen frames), lag (lag frames while frozen), log (hook_log, 40 bytes hex), n (hook_n), mask_after.
local RIGHT, START = 0x01, 0x10
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local function mask() return rd8('ability_mask') .. ',' .. rd8(sym('ability_mask') + 1) end
local function pos() return rd8('ph_x') .. ':' .. rd8(sym('ph_x') + 1) .. ':' .. rd8(sym('ph_x') + 2) .. ':' .. rd8('ph_y') .. ':' .. rd8(sym('ph_y') + 1) .. ':' .. rd8(sym('ph_y') + 2) end
local st, t, grounded, fz, since, first, still, lag, mb = 'title', 0, 0, 0, 0, nil, 1, 0, nil
local function done()
  info('mask_after', mask()); info('n', rd8('hook_n')); info('frozen', fz); info('still', still); info('lag', lag)
  local s = {} for i = 0, 39 do s[#s + 1] = string.format('%02x', rd8(sym('hook_log') + i)) end
  info('log', table.concat(s)); finish(); return true
end
on_frame(function(f)
  t = t + 1
  if f > 3000 then expect_true('route finished in time', false, st); return done() end
  local frozen = rd8('ph_state') == FROZEN
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 60 then pad_now = START; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('fd_phase') == 0 and rd8('tf_mode') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    grounded = (rd8('ph_state') == 0) and grounded + 1 or 0
    if grounded >= SETTLE then pad_now = RIGHT; st = 'walk'; t = 0; mb = mask() end
  elseif st == 'walk' then
    if frozen then pad_now = 0; st = 'frozen'
    elseif t > 600 then expect_true('the Item was picked up', false, ''); return done() end
  end
  if st == 'frozen' then
    if frozen then
      fz = fz + 1
      if fz == 1 then info('mask_before', mb); info('mask_during', mask()); info('hook_n_during', rd8('hook_n')); first = pos() end
      if pos() ~= first then still = 0 end
      if rd8('lag_flag') ~= 0 then lag = lag + 1 end
    else
      since = since + 1
      if since == AFTER_WAIT then return done() end
    end
  end
end)
