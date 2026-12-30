-- Task 14.2 part B2: the Vertical Room `well` and the Environment Rooms `desert` (drain) and `mine_entrance` (dark) of games/dust_and_iron in the game ROM (test_dust_rooms_game.py). The project copy starts in
-- the Room under test. The route: title, START, 30 gameplay frames to settle, then MASK (0, 0x04 the Canteen or 0x08 the Lantern, byte 1 of ability_mask) is written and the Player acts for FRAMES gameplay frames:
-- MODE 'stand' (no input), 'climb' (jump with A held for 30 frames in 60 and walk right/left alternately, so the Camera of the Vertical Room moves). Records (info):
--   room = rl_index, h0 and h1 = ph_health at the write and at the end, pal = env_pal at the end, lag = gameplay frames (from the first) with lag_flag set, dead = frames in PH_ST_DEAD, y0 and y1 = ph_y low bytes.
local pad_now = 0
emu.addEventCallback(function()
  local m = pad_now
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)
local st, t, n, lag, dead, h0, y0, ymin = 'title', 0, 0, 0, 0, 0, 0, 65535
local function py() return rd8(sym('ph_y') + 1) + 256 * rd8(sym('ph_y') + 2) end
on_frame(function(f)
  t = t + 1
  if f > 4000 then expect_true('route finished in time', false, st); finish(); return true end
  if st == 'title' then
    if rd8('fl_mode') == 3 and rd8('fl_phase') == 2 and t > 90 then pad_now = 0x10; st = 'starting'; t = 0 end
  elseif st == 'starting' then
    if t == 3 then pad_now = 0 end
    if rd8('fl_phase') == 0 and rd8('tf_mode') == 0 and rd8('fd_phase') == 0 and t > 5 then st = 'settle'; t = 0 end
  elseif st == 'settle' then
    if t == 30 then
      if MASK ~= 0 then wr8(sym('ability_mask') + 1, MASK) end
      h0 = rd8('ph_health'); y0 = py(); st = 'act'; t = 0
    end
  elseif st == 'act' then
    n = n + 1
    if rd8('lag_flag') ~= 0 then lag = lag + 1 end
    if rd8('ph_state') == 6 then dead = dead + 1 end
    if py() < ymin then ymin = py() end
    if MODE == 'climb' then
      pad_now = ((n % 60) < 30 and 0x80 or 0) | ((n % 240) < 120 and 0x01 or 0x02)
    else
      pad_now = 0
    end
    if n == FRAMES then
      info('room', rd8('rl_index')); info('h0', h0); info('h1', rd8('ph_health')); info('pal', rd8('env_pal'))
      info('lag', lag); info('dead', dead); info('y0', y0); info('ymin', ymin)
      finish(); return true
    end
  end
end)
